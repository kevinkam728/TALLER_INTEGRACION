from datetime import datetime
from typing import Any

from app.core.database import async_session_maker
from app.models.match import Partido
from app.repositories.match import PartidoRepository
from app.repositories.standing import PosicionRepository
from app.schemas.match import (
    H2HItemDTO,
    LineupDTO,
    LineupPlayerDTO,
    MatchContextDTO,
    MatchDetailResponse,
    MatchStatisticDTO,
)

# Estadísticas reales que ESPN puede entregar (desde detalles_avanzados.estadisticas)
_STAT_LABELS: dict[str, str] = {
    "posesion": "Posesión",
    "remates_totales": "Tiros totales",
    "remates_al_arco": "Tiros al arco",
    "corners": "Córners",
    "faltas": "Faltas",
    "offsides": "Fueras de juego",
    "tarjetas_amarillas": "Tarjetas amarillas",
    "tarjetas_rojas": "Tarjetas rojas",
    "atajadas": "Atajadas",
    "pases": "Pases",
    "pases_precisos": "Pases precisos",
    "precision_pases": "Precisión de pases",
}


class MatchDetailService:
    """Servicio de solo lectura para armar el detalle completo de un partido."""

    def __init__(self, session_factory=async_session_maker):
        self.session_factory = session_factory

    async def get_detail(self, id_partido: int) -> MatchDetailResponse | None:
        """Devuelve el detalle completo del partido o None si no existe."""
        async with self.session_factory() as session:
            repo_partido = PartidoRepository(session)
            repo_posicion = PosicionRepository(session)

            partido: Partido | None = await repo_partido.get_with_details(id_partido)
            if not partido:
                return None

            # Equipos local/visitante
            juega_list = list(partido.juega or [])
            local_juega = next((j for j in juega_list if j.tipo == "local"), None)
            visitante_juega = next((j for j in juega_list if j.tipo == "visitante"), None)
            id_local = local_juega.id_equipo if local_juega else None
            id_visitante = visitante_juega.id_equipo if visitante_juega else None

            # Temporada de la competicion
            temporada = partido.competicion.temporada if partido.competicion else None

            # Estadísticas comparativas (desde detalles_avanzados.estadisticas)
            estadisticas = self._map_estadisticas(
                partido.detalles_avanzados, id_local, id_visitante
            )

            # Alineaciones (desde detalles_avanzados.formaciones)
            alineaciones = self._map_alineaciones(
                partido.detalles_avanzados, id_local, id_visitante
            )

            # Contexto: posición, racha, H2H (BD + fallback ESPN desde detalles_avanzados)
            contexto = await self._build_contexto(
                repo_posicion,
                partido.id_competicion,
                temporada,
                (id_local, id_visitante),
                repo_partido,
                partido.detalles_avanzados,
            )

            return self._build_response(partido, estadisticas, alineaciones, contexto)

    # ------------------------------------------------------------------
    # Mapeo desde detalles_avanzados (JSON guardado en BD) a DTOs tipados
    # ------------------------------------------------------------------
    @staticmethod
    def _get_por_equipo(mapa: dict[str, Any], id_equipo: int | None) -> Any:
        """Resuelve un equipo tolerando claves str(id_equipo) o int."""
        if id_equipo is None:
            return None
        if str(id_equipo) in mapa:
            return mapa[str(id_equipo)]
        return mapa.get(id_equipo)

    # Secciones de estadísticas (solo se muestran las que tengan al menos una métrica con datos)
    _SECCIONES: list[tuple[str, list[str]]] = [
        ("Juego y posesión", ["posesion"]),
        ("Ataque", ["remates_totales", "remates_al_arco", "corners"]),
        ("Pases", ["pases", "pases_precisos", "precision_pases"]),
        (
            "Defensa y disciplina",
            ["atajadas", "faltas", "offsides", "tarjetas_amarillas", "tarjetas_rojas"],
        ),
    ]

    # Métricas donde el valor MAYOR NO se destaca (disciplina, son "negativas").
    _METRICAS_NEGATIVAS = {"faltas", "offsides", "tarjetas_amarillas", "tarjetas_rojas"}

    @staticmethod
    def _map_estadisticas(  # noqa: PLR0912 - lógica de formato y cálculo de varias métricas
        detalles: dict[str, Any] | None, id_local: int | None, id_visitante: int | None
    ) -> list[MatchStatisticDTO]:
        if not detalles or not isinstance(detalles, dict):
            return []
        stats_por_equipo = detalles.get("estadisticas")
        if not isinstance(stats_por_equipo, dict):
            return []
        stats_local = MatchDetailService._get_por_equipo(stats_por_equipo, id_local)
        stats_visitante = MatchDetailService._get_por_equipo(stats_por_equipo, id_visitante)
        if not isinstance(stats_local, dict):
            stats_local = {}
        if not isinstance(stats_visitante, dict):
            stats_visitante = {}

        # Recopilar valores crudos por clave para ambos equipos.
        valores: dict[str, dict[str, Any]] = {}
        for clave in _STAT_LABELS:
            valores[clave] = {
                "local": stats_local.get(clave),
                "visita": stats_visitante.get(clave),
            }

        # --- Precisión de pases: calcular exacto si hay Pases y Pases precisos ---
        # Si Pases > 0 y Pases precisos existe -> round((precisos/totales)*100, 1)
        # Si llega como ratio 0 < v <= 1 -> convertir a porcentaje (v * 100).
        # ESPN se mantiene como fallback.
        for lado in ("local", "visita"):
            pases = valores["pases"][lado]
            precisos = valores["pases_precisos"][lado]
            try:
                pases_n = float(pases) if pases is not None else None
                precisos_n = float(precisos) if precisos is not None else None
            except (TypeError, ValueError):
                pases_n = None
                precisos_n = None

            if pases_n and pases_n > 0 and precisos_n is not None:
                valor_calc = round((precisos_n / pases_n) * 100, 1)
                valores["precision_pases"][lado] = valor_calc
            elif isinstance(valores["precision_pases"][lado], int | float):
                ratio = float(valores["precision_pases"][lado])
                if 0 < ratio <= 1:
                    valores["precision_pases"][lado] = round(ratio * 100, 1)

        resultado: list[MatchStatisticDTO] = []
        for clave, etiqueta in _STAT_LABELS.items():
            v_local = valores[clave]["local"]
            v_visita = valores[clave]["visita"]

            es_porcentaje = clave in ("posesion", "precision_pases")
            formato = "porcentaje" if es_porcentaje else "numero"

            # Determinar si destacar el valor mayor (solo metricas positivas).
            destacar_local = False
            destacar_visita = False
            if clave not in MatchDetailService._METRICAS_NEGATIVAS:
                try:
                    nl = float(v_local) if v_local is not None else None
                    nv = float(v_visita) if v_visita is not None else None
                except (TypeError, ValueError):
                    nl = nv = None
                if nl is not None and nv is not None:
                    if nl > nv:
                        destacar_local = True
                    elif nv > nl:
                        destacar_visita = True

            resultado.append(
                MatchStatisticDTO(
                    nombre=etiqueta,
                    seccion=MatchDetailService._seccion_de(clave),
                    valor_local=v_local,
                    valor_visitante=v_visita,
                    formato=formato,
                    valor_local_display=MatchDetailService._formato_valor(v_local, es_porcentaje),
                    valor_visitante_display=MatchDetailService._formato_valor(
                        v_visita, es_porcentaje
                    ),
                    destacar_local=destacar_local,
                    destacar_visita=destacar_visita,
                )
            )
        return resultado

    @staticmethod
    def _seccion_de(clave: str) -> str | None:
        for seccion, claves in MatchDetailService._SECCIONES:
            if clave in claves:
                return seccion
        return None

    @staticmethod
    def _formato_valor(valor: Any, es_porcentaje: bool) -> str | None:
        if valor is None:
            return None
        try:
            n = float(valor)
        except (TypeError, ValueError):
            return str(valor)
        if es_porcentaje:
            # Si ya es porcentaje (p. ej. 70.9) mostrar con 1 decimal; si es 0 mostrar "0%".
            return f"{n:.1f}%"
        return str(int(n)) if float(n).is_integer() else str(n)

    @staticmethod
    def _map_alineaciones(
        detalles: dict[str, Any] | None, id_local: int | None, id_visitante: int | None
    ) -> dict[str, LineupDTO]:
        """Devuelve {'local': LineupDTO, 'visitante': LineupDTO} o {} si no hay."""
        if not detalles or not isinstance(detalles, dict):
            return {}
        formaciones = detalles.get("formaciones")
        if not isinstance(formaciones, dict):
            return {}

        resultado: dict[str, LineupDTO] = {}
        for lado, id_equipo in (("local", id_local), ("visitante", id_visitante)):
            raw = MatchDetailService._get_por_equipo(formaciones, id_equipo)
            if not isinstance(raw, dict):
                continue
            resultado[lado] = MatchDetailService._map_lineup_equipo(raw)
        return resultado

    @staticmethod
    def _map_lineup_equipo(raw: dict[str, Any]) -> LineupDTO:
        """Mapea {'esquema', 'titulares':[{...}], 'suplentes':[{...}]} a LineupDTO."""
        titulares_raw = raw.get("titulares") or []
        suplentes_raw = raw.get("suplentes") or []
        if not isinstance(titulares_raw, list):
            titulares_raw = []
        if not isinstance(suplentes_raw, list):
            suplentes_raw = []

        titulares = [
            LineupPlayerDTO(
                dorsal=p.get("dorsal") or p.get("jersey"),
                nombre=p.get("nombre") or p.get("displayName") or "Jugador",
                posicion=p.get("posicion"),
                es_titular=True,
                evento=p.get("evento"),
            )
            for p in titulares_raw
            if isinstance(p, dict)
        ]
        suplentes = [
            LineupPlayerDTO(
                dorsal=p.get("dorsal") or p.get("jersey"),
                nombre=p.get("nombre") or p.get("displayName") or "Jugador",
                posicion=p.get("posicion"),
                es_titular=False,
                evento=p.get("evento"),
            )
            for p in suplentes_raw
            if isinstance(p, dict)
        ]
        return LineupDTO(
            esquema=raw.get("esquema") or raw.get("formation"),
            titulares=titulares,
            suplentes=suplentes,
        )

    # ------------------------------------------------------------------
    # Contexto desde BD: posición, racha, H2H
    # ------------------------------------------------------------------
    async def _build_contexto(  # noqa: PLR0913 - servicios de contexto requieren varias dependencias
        self,
        repo_posicion: PosicionRepository,
        id_competicion: int,
        temporada: int | None,
        ids_equipos: tuple[int | None, int | None],
        repo_partido: PartidoRepository,
        detalles_avanzados: dict[str, Any] | None = None,
    ) -> MatchContextDTO | None:
        id_local, id_visitante = ids_equipos
        if id_local is None or id_visitante is None:
            return None

        # Posición actual en la liga (solo ligas, no copas sin tabla)
        posicion_local = None
        posicion_visitante = None
        if temporada is not None:
            pos_local = await repo_posicion.get_by_competicion_equipo(
                id_competicion, id_local, temporada
            )
            pos_visitante = await repo_posicion.get_by_competicion_equipo(
                id_competicion, id_visitante, temporada
            )
            if pos_local:
                posicion_local = pos_local.posicion
            if pos_visitante:
                posicion_visitante = pos_visitante.posicion

        # Racha de últimos 5 resultados (G/E/P) de cada equipo
        racha_local = await self._racha_equipo(repo_partido, id_local)
        racha_visitante = await self._racha_equipo(repo_partido, id_visitante)

        # H2H entre ambos equipos: BD primero, luego complemento desde ESPN (detalles_avanzados.h2h)
        partidos_h2h = await repo_partido.get_partidos_h2h(id_local, id_visitante, limit=5)
        h2h_bd = []
        for p in partidos_h2h:
            nom_local, nom_visita = MatchDetailService._nombres_equipos_partido(p)
            h2h_bd.append(
                H2HItemDTO(
                    id_partido=p.id_partido,
                    fecha_hora=p.hora_inicio,
                    resultado_local=p.resultado_local,
                    resultado_visitante=p.resultado_visitante,
                    estado=p.estado,
                    origen="bd",
                    equipo_local=nom_local,
                    equipo_visitante=nom_visita,
                )
            )

        h2h_espn = MatchDetailService._h2h_desde_detalles(detalles_avanzados)
        h2h = MatchDetailService._combinar_h2h(h2h_bd, h2h_espn, limit=5)

        return MatchContextDTO(
            posicion_local=posicion_local,
            posicion_visitante=posicion_visitante,
            racha_local=racha_local,
            racha_visitante=racha_visitante,
            h2h=h2h,
        )

    # ------------------------------------------------------------------
    # H2H desde ESPN (detalles_avanzados) y combinado con BD
    # ------------------------------------------------------------------
    _EQUIPOS_PARTIDO = 2  # un partido tiene exactamente 2 competidores

    @staticmethod
    def _h2h_desde_detalles(detalles: dict[str, Any] | None) -> list[H2HItemDTO]:
        """Extrae partidos H2H de detalles_avanzados.h2h (ESPN seasonseries)."""
        if not detalles or not isinstance(detalles, dict):
            return []
        h2h_raw = detalles.get("h2h")
        if not isinstance(h2h_raw, list):
            return []

        resultado: list[H2HItemDTO] = []
        for h in h2h_raw:
            if not isinstance(h, dict):
                continue
            competidores = h.get("competidores")
            if (
                not isinstance(competidores, list)
                or len(competidores) < MatchDetailService._EQUIPOS_PARTIDO
            ):
                continue
            fecha_texto = h.get("fecha_hora")
            fecha_dt = MatchDetailService._parsear_fecha_espn(fecha_texto)
            if fecha_dt is None:
                continue

            # home -> resultado_local, away -> resultado_visitante
            local = next((c for c in competidores if c.get("home_away") == "home"), competidores[0])
            visitante = next(
                (c for c in competidores if c.get("home_away") == "away"),
                competidores[1] if len(competidores) > 1 else None,
            )
            if visitante is None:
                continue

            nombre_local = local.get("team_name") or local.get("team_short") or None
            nombre_visita = visitante.get("team_name") or visitante.get("team_short") or None
            resultado.append(
                H2HItemDTO(
                    id_partido=None,
                    espn_id=h.get("espn_id"),
                    fecha_hora=fecha_dt,
                    resultado_local=MatchDetailService._to_int_opcional(local.get("score")),
                    resultado_visitante=MatchDetailService._to_int_opcional(visitante.get("score")),
                    estado=h.get("estado") or "finalizado",
                    origen="espn",
                    equipo_local=nombre_local,
                    equipo_visitante=nombre_visita,
                )
            )
        return resultado

    @staticmethod
    def _parsear_fecha_espn(valor: Any) -> datetime | None:
        """Parsea una fecha ISO de ESPN (ej. '2017-05-21T14:00:00Z') a datetime aware UTC."""
        if not valor or not isinstance(valor, str):
            return None
        try:
            return datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _to_int_opcional(valor: Any) -> int | None:
        if valor is None or isinstance(valor, bool):
            return None
        if isinstance(value := valor, int | float):
            return int(value)
        text = str(value).strip()
        if not text:
            return None
        try:
            return int(float(text))
        except ValueError:
            return None

    @staticmethod
    def _firma_h2h(h: H2HItemDTO) -> tuple[str, int | None, int | None] | None:
        """Firma para dedup: (fecha dia, score menor, score mayor).

        Dos partidos son el mismo cruce si coinciden fecha (dia) y marcador (sin importar orden),
        independientemente de si vinieron de BD o de ESPN.
        """
        if h.fecha_hora is None:
            return None
        fecha_dia = h.fecha_hora.strftime("%Y-%m-%d")
        scores = sorted([s for s in (h.resultado_local, h.resultado_visitante) if s is not None])
        return (
            fecha_dia,
            scores[0] if len(scores) > 0 else None,
            scores[1] if len(scores) > 1 else None,
        )

    @staticmethod
    def _combinar_h2h(
        h2h_bd: list[H2HItemDTO], h2h_espn: list[H2HItemDTO], limit: int = 5
    ) -> list[H2HItemDTO]:
        """Combina H2H de BD y ESPN deduplicando por fecha/marcador.

        Los de BD tienen prioridad. Los de ESPN se agregan solo si su firma
        (fecha + marcador) no coincide con ninguno ya presente.
        """
        combinados: list[H2HItemDTO] = list(h2h_bd)
        firmas_bd = {
            MatchDetailService._firma_h2h(h)
            for h in h2h_bd
            if MatchDetailService._firma_h2h(h) is not None
        }
        for h in h2h_espn:
            firma = MatchDetailService._firma_h2h(h)
            if firma is None or firma in firmas_bd:
                continue
            combinados.append(h)
            firmas_bd.add(firma)
        # Ordenar por fecha descendente y limitar
        combinados.sort(
            key=lambda h: h.fecha_hora or datetime.min.replace(tzinfo=datetime.UTC), reverse=True
        )
        return combinados[:limit]

    @staticmethod
    def _nombres_equipos_partido(partido: Any) -> tuple[str | None, str | None]:
        """Devuelve (nombre_local, nombre_visitante) de un Partido con `juega` cargado."""
        nombre_local = None
        nombre_visita = None
        for j in list(getattr(partido, "juega", None) or []):
            eq = getattr(j, "equipo", None)
            if eq is None:
                continue
            if j.tipo == "local":
                nombre_local = eq.nombre
            elif j.tipo == "visitante":
                nombre_visita = eq.nombre
        return nombre_local, nombre_visita

    @staticmethod
    async def _racha_equipo(repo_partido: PartidoRepository, id_equipo: int) -> str | None:
        """Calcula racha G/E/P de los últimos 5 partidos finalizados del equipo."""
        partidos = await repo_partido.get_partidos_finalizados_por_equipo(id_equipo, limit=5)
        if not partidos:
            return None
        letras: list[str] = []
        for p in partidos:
            es_local = any(j.id_equipo == id_equipo and j.tipo == "local" for j in p.juega)
            if es_local:
                goles_equipo = p.resultado_local
                goles_rival = p.resultado_visitante
            else:
                goles_equipo = p.resultado_visitante
                goles_rival = p.resultado_local
            if goles_equipo is None or goles_rival is None:
                continue
            if goles_equipo > goles_rival:
                letras.append("G")
            elif goles_equipo == goles_rival:
                letras.append("E")
            else:
                letras.append("P")
        return "-".join(letras) if letras else None

    # ------------------------------------------------------------------
    # Ensamblado de respuesta
    # ------------------------------------------------------------------
    @staticmethod
    def _build_response(
        partido: Partido,
        estadisticas: list[MatchStatisticDTO],
        alineaciones: dict[str, LineupDTO],
        contexto: MatchContextDTO | None,
    ) -> MatchDetailResponse:
        from app.schemas.match import (
            CompetitionBasic,
            EventResponse,
            HistorialResponse,
            JuegaResponse,
            MatchProbabilityBasic,
            TeamBasic,
        )

        juega_list = []
        for j in list(partido.juega or []):
            eq = j.equipo
            juega_list.append(
                JuegaResponse(
                    id_equipo=j.id_equipo,
                    tipo=j.tipo,
                    equipo=TeamBasic(
                        id_equipo=eq.id_equipo,
                        espn_id=eq.espn_id,
                        nombre=eq.nombre,
                        escudo_url=eq.escudo_url,
                        pais=eq.pais,
                    ),
                )
            )

        eventos = [
            EventResponse(
                nro_evento=e.nro_evento,
                espn_event_key=e.espn_event_key,
                tipo=e.tipo,
                descripcion=e.descripcion,
                minuto=e.minuto,
                origen=e.origen,
                fecha_registro=e.fecha_registro,
            )
            for e in sorted(partido.eventos or [], key=lambda x: x.nro_evento)
        ]

        historial = None
        if partido.historial:
            latest = max(partido.historial, key=lambda x: x.timestamp)
            historial = HistorialResponse(
                timestamp=latest.timestamp,
                prob_local=latest.prob_local,
                prob_visitante=latest.prob_visitante,
                prob_empate=latest.prob_empate,
            )

        competicion = None
        if partido.competicion is not None:
            comp = partido.competicion
            competicion = CompetitionBasic(
                id_competicion=comp.id_competicion,
                espn_slug=comp.espn_slug,
                nombre=comp.nombre,
                temporada=comp.temporada,
                pais=comp.pais,
                logo_url=comp.logo_url,
            )

        # Última probabilidad
        probabilities = None
        if historial:
            probabilities = MatchProbabilityBasic(
                prob_local=historial.prob_local,
                prob_empate=historial.prob_empate,
                prob_visitante=historial.prob_visitante,
            )

        return MatchDetailResponse(
            id_partido=partido.id_partido,
            id_competicion=partido.id_competicion,
            espn_id=partido.espn_id,
            hora_inicio=partido.hora_inicio,
            estado=partido.estado,
            resultado_local=partido.resultado_local,
            resultado_visitante=partido.resultado_visitante,
            minuto_juego=partido.minuto_juego,
            arbitro=partido.arbitro,
            jornada=partido.jornada,
            juega=juega_list,
            competicion=competicion,
            probabilities=probabilities,
            eventos=eventos,
            estadisticas=estadisticas,
            alineaciones=alineaciones,
            contexto=contexto,
            detalles_avanzados=partido.detalles_avanzados,
            historial=historial,
        )
