from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import ValidationError as PydanticValidationError

from app.core.config import settings
from app.core.exceptions import EnrichmentError, ExternalAPIError, NotFoundError
from app.integrations.espn import ESPNClient
from app.integrations.espn.mapper import ESPNSummaryDTO, map_h2h, map_summary
from app.repositories.admin import AuditoriaRepository
from app.repositories.competition import CompeticionRepository
from app.repositories.event import EventoRepository
from app.repositories.match import PartidoRepository
from app.repositories.team import EquipoRepository
from app.services.enrichment_merge import merge_detalles, motivo_cache


class EnrichmentService:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def _get_repos(self):
        session = self.session_factory()
        return {
            "session": session,
            "partido": PartidoRepository(session),
            "evento": EventoRepository(session),
            "equipo": EquipoRepository(session),
            "comp": CompeticionRepository(session),
            "auditoria": AuditoriaRepository(session),
        }

    async def enrich_match(self, id_partido: int, force: bool = False) -> dict[str, Any]:  # noqa: PLR0912, PLR0915
        """Enriquece un partido con eventos, estadísticas y formaciones."""
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]

        try:
            partido = await repos["partido"].get_with_details(id_partido)
            if not partido:
                raise NotFoundError("Partido", id_partido)  # noqa: TRY301

            # Obtener el slug de la competición para llamar a ESPN correctamente.
            comp = await repos["comp"].get(partido.id_competicion)
            if not comp:
                raise NotFoundError("Competición", partido.id_competicion)  # noqa: TRY301
            slug = comp.espn_slug

            # Verificar caché inteligente (finalizado completo o incompleto con cooldown/tope)
            if not force:
                mensaje_cache = motivo_cache(
                    estado=partido.estado,
                    enriquecido_at=partido.enriquecido_at,
                    detalles=partido.detalles_avanzados,
                    live_ttl_seconds=settings.enrichment_cache_ttl_live,
                    retry_cooldown_seconds=settings.enrichment_incomplete_retry_cooldown_seconds,
                    max_attempts=settings.enrichment_incomplete_max_attempts,
                )
                if mensaje_cache:
                    return {"cached": True, "message": mensaje_cache}

            # Obtener datos de ESPN
            try:
                async with ESPNClient() as client:
                    summary_raw = await client.fetch_match_summary(slug, partido.espn_id)
            except Exception as exc:
                raise ExternalAPIError("ESPN", str(exc)) from exc

            if not isinstance(summary_raw, dict):
                raise EnrichmentError(  # noqa: TRY003, TRY301
                    "Respuesta inválida de ESPN (se esperaba un objeto JSON)"
                )

            # Validar siempre el crudo de ESPN en el DTO tipado (nunca pasar dict crudo)
            try:
                summary_dto = ESPNSummaryDTO.model_validate(summary_raw)
            except PydanticValidationError as exc:
                raise ExternalAPIError("ESPN", f"respuesta inválida: {exc}") from exc

            # Mapear equipos para resolver IDs internos (claves str consistentes con JSONB)
            # y también el lado (local/visitante) + nombres para clasificar eventos.
            equipo_map: dict[str, int] = {}
            equipo_lados: dict[str, str] = {}
            nombres_equipos: dict[str, str] = {}
            for juega in partido.juega or []:
                equipo = getattr(juega, "equipo", None)
                if equipo is None:
                    continue
                if equipo.espn_id is not None:
                    espn_id = str(equipo.espn_id)
                    equipo_map[espn_id] = juega.id_equipo
                    if juega.tipo in ("local", "visitante"):
                        equipo_lados[espn_id] = juega.tipo
                if getattr(equipo, "nombre", None) and juega.tipo in ("local", "visitante"):
                    nombres_equipos[str(equipo.nombre)] = juega.tipo

            # Mapear summary
            summary_data = map_summary(
                summary_dto,
                id_partido,
                equipo_map,
                equipo_lados=equipo_lados,
                nombres_equipos=nombres_equipos,
            )

            # H2H desde ESPN seasonseries (head-to-head entre ambos equipos)
            h2h_data = map_h2h(summary_dto)

            # 1. Sincronizar eventos (idempotente por (id_partido, espn_event_key),
            #    incluyendo eventos sin id_equipo/team como kickoff).
            eventos_guardados = 0
            eventos_nuevos: list[dict[str, Any]] = []
            es_primer_enrich = partido.enriquecido_at is None
            claves_vistas: set[str] = set()
            for ev in summary_data.get("eventos", []):
                evento_data = dict(ev)
                espn_event_key = evento_data["espn_event_key"]
                if espn_event_key in claves_vistas:
                    continue
                claves_vistas.add(espn_event_key)
                exists = await repos["evento"].exists_by_key(id_partido, espn_event_key)
                if not exists:
                    nro = await repos["evento"].get_next_nro_evento(id_partido)
                    evento_data["nro_evento"] = nro
                    await repos["evento"].upsert_by_event_key(evento_data)
                    eventos_guardados += 1
                    # Solo eventos de gol/tarjeta son relevantes para alertas; se
                    # devuelven con su minuto para que el notificador los filtre.
                    eventos_nuevos.append(evento_data)

            # 2. Guardar detalles avanzados (copia nueva + merge no destructivo)
            detalles, completo = merge_detalles(
                partido.detalles_avanzados,
                summary_data,
                h2h_data,
                contar_intento=not force,
            )

            await repos["partido"].update(
                id_partido,
                {
                    "detalles_avanzados": detalles if detalles else None,
                    "enriquecido_at": datetime.now(ZoneInfo("UTC")),
                },
            )

            await session.commit()

            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await repos["auditoria"].log(
                "enrichment_service",
                "enrich_match",
                "ok",
                latency,
                f"Partido {id_partido}: {eventos_guardados} eventos",
            )
            await session.commit()

            return {  # noqa: TRY300 - retorno normal tras auditoría
                "cached": False,
                "eventos_nuevos": eventos_guardados,
                "eventos_nuevos_con_detalle": eventos_nuevos,
                "es_primer_enrich": es_primer_enrich,
                "tiene_estadisticas": "estadisticas" in detalles,
                "tiene_formaciones": "formaciones" in detalles,
                "tiene_h2h": "h2h" in detalles,
                "completo": completo,
            }

        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await repos["auditoria"].log(
                "enrichment_service",
                "enrich_match",
                "error",
                latency,
                f"Partido {id_partido}: {str(e)}",
            )
            await session.commit()
            raise  # noqa: TRY300
        finally:
            await session.close()
