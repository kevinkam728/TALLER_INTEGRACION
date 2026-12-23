import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.api.ws.matches_ws import (
    broadcast_live_summary,
    notify_match_update,
    notify_probability_update,
)
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.integrations.espn import ESPNClient, ScoreboardDTO, StandingsDTO
from app.integrations.espn.mapper import (
    COMPETITIONS_CATALOG,
    StandingEntryDTO,
    extract_logo,
    map_match,
    map_standings_dto,
    map_team,
)
from app.models.standing import Posicion
from app.repositories.admin import AuditoriaRepository
from app.repositories.competition import CompeticionRepository, CopaRepository, LigaRepository
from app.repositories.historial import HistorialRepository
from app.repositories.match import JuegaRepository, PartidoRepository
from app.repositories.player import JugadorRepository
from app.repositories.standing import PosicionRepository
from app.repositories.team import EquipoRepository
from app.services.probability_engine import MotorProbabilistico
from app.services.telegram_notifier import NotificadorTelegram
from app.services.telegram_transitions import (
    MatchTransition,
    PREFIJO_PROB,
    PREFIJO_TARJETA,
    detectar_transiciones,
    es_partido_simulado,
)

logger = logging.getLogger(__name__)

# Umbrales de alerta de probabilidad (escala 0.0-1.0).
PROB_DELTA_UMBRAL = 0.10
PROB_CAMBIO_FAVORITO_MARGEN = 0.05
# marcador/estado disparan enriquecimiento inmediato sin esperar el cooldown.
LIVE_ENRICH_COOLDOWN_SECONDS = 150
LIVE_ENRICH_CONCURRENCY = 3


class SyncService:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def _get_repos(self):
        """Helper para obtener repositorios con sesión fresca."""
        session = self.session_factory()
        return {
            "session": session,
            "comp": CompeticionRepository(session),
            "liga": LigaRepository(session),
            "copa": CopaRepository(session),
            "equipo": EquipoRepository(session),
            "jugador": JugadorRepository(session),
            "partido": PartidoRepository(session),
            "juega": JuegaRepository(session),
            "posicion": PosicionRepository(session),
            "historial": HistorialRepository(session),
            "auditoria": AuditoriaRepository(session),
        }

    async def _audit(
        self,
        repos,
        servicio: str,
        operacion: str,
        estado: str,
        latencia_ms: int | None = None,
        detalle: str | None = None,
    ):
        await repos["auditoria"].log(servicio, operacion, estado, latencia_ms, detalle)
        await repos["session"].commit()

    @staticmethod
    def _coerce_standings_dto(
        value: StandingsDTO | dict[str, Any] | None, slug: str | None = None
    ) -> StandingsDTO:
        """Normaliza la respuesta de standings a DTO (compatibilidad con mocks/raw)."""
        if isinstance(value, StandingsDTO):
            return value
        if isinstance(value, dict):
            return map_standings_dto(value, slug)
        return StandingsDTO(slug=slug)

    @staticmethod
    def _standing_to_posicion_data(
        id_competicion: int,
        id_equipo: int,
        temporada: int,
        entry: StandingEntryDTO,
    ) -> dict[str, Any]:
        """Convierte un StandingEntryDTO en el payload de upsert de Posicion."""
        return {
            "id_competicion": id_competicion,
            "id_equipo": id_equipo,
            "temporada": temporada,
            "grupo": entry.grupo,
            "posicion": entry.posicion,
            "puntos": entry.puntos,
            "jugados": entry.pj,
            "ganados": entry.pg,
            "empatados": entry.pe,
            "perdidos": entry.pp,
            "goles_favor": entry.gf,
            "goles_contra": entry.gc,
            "diferencia_gol": entry.dif,
            "forma": entry.forma,
        }

    async def sync_catalog_and_fixtures(self, season_year: int = 2026) -> dict[str, Any]:
        """Sincroniza catálogo de competiciones, equipos, partidos y posiciones."""
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]

        try:
            stats = {
                "competiciones": 0,
                "equipos": 0,
                "partidos": 0,
                "posiciones": 0,
                "errores": [],
            }

            async with ESPNClient() as client:
                for slug, catalog_info in COMPETITIONS_CATALOG.items():
                    try:
                        # 1. Obtener scoreboard de la temporada
                        scoreboard = await client.fetch_season_scoreboard(slug, season_year)

                        # 2. Mapear y upsert competición (logo de ESPN si está disponible)
                        league_info = (scoreboard.get("leagues") or [{}])[0]
                        comp_data = {
                            "espn_slug": slug,
                            "nombre": catalog_info["nombre"],
                            "temporada": season_year,
                            "pais": catalog_info["pais"],
                            "logo_url": (
                                extract_logo(league_info)
                                or catalog_info.get("logo")
                                or catalog_info.get("logo_espn_cdn")
                            ),
                        }
                        comp = await repos["comp"].upsert_by_espn_slug(comp_data)
                        await session.flush()

                        # 3. Especialización liga/copa
                        if catalog_info["tipo"] == "liga":
                            await repos["liga"].upsert(
                                comp.id_competicion, catalog_info.get("cantidad_fechas"), None
                            )
                        else:
                            await repos["copa"].upsert(
                                comp.id_competicion, catalog_info.get("existen_vueltas", False)
                            )

                        stats["competiciones"] += 1

                        # 4. Procesar eventos (partidos) del scoreboard
                        events = scoreboard.get("events", [])
                        equipo_map: dict[str, int] = {}

                        for event in events:
                            try:
                                # Equipos
                                competitors = event.get("competitions", [{}])[0].get(
                                    "competitors", []
                                )
                                for comp_entry in competitors:
                                    team_raw = comp_entry.get("team", {})
                                    team_data = map_team(team_raw)
                                    team = await repos["equipo"].upsert_by_espn_id(team_data)
                                    equipo_map[team_raw.get("id")] = team.id_equipo
                                    stats["equipos"] += 1

                                # Partido
                                match_data = map_match(event, comp.id_competicion)
                                match = await repos["partido"].upsert_by_espn_id(match_data)
                                await session.flush()
                                stats["partidos"] += 1

                                # Juega (local/visitante)
                                for comp_entry in competitors:
                                    team_raw = comp_entry.get("team", {})
                                    espn_team_id = team_raw.get("id")
                                    tipo = (
                                        "local"
                                        if comp_entry.get("homeAway") == "home"
                                        else "visitante"
                                    )
                                    if espn_team_id in equipo_map:
                                        await repos["juega"].upsert(
                                            match.id_partido, equipo_map[espn_team_id], tipo
                                        )

                            except Exception as e:
                                stats["errores"].append(f"Evento {event.get('id')}: {str(e)}")
                                continue

                        # 5. Posiciones (standings)
                        try:
                            standings_dto = self._coerce_standings_dto(
                                await client.fetch_standings(slug, season_year), slug
                            )

                            synced_equipo_ids: list[int] = []
                            for entry in standings_dto.equipos:
                                # 1) Primero buscá en equipo_map (equipos de esta corrida).
                                id_equipo = equipo_map.get(entry.espn_team_id)
                                if not id_equipo:
                                    # 2) Si no está, buscalo en la base de datos.
                                    equipo_db = await repos["equipo"].get_by_espn_id(
                                        entry.espn_team_id
                                    )
                                    if equipo_db:
                                        id_equipo = equipo_db.id_equipo
                                        equipo_map[entry.espn_team_id] = id_equipo
                                    else:
                                        # 3) Si tampoco existe en la base, crealo y guardalo en equipo_map.
                                        equipo_db = await repos["equipo"].upsert_by_espn_id(
                                            {
                                                "espn_id": entry.espn_team_id,
                                                "nombre": entry.nombre,
                                                "escudo_url": entry.escudo_url,
                                                "pais": "Desconocido",
                                                "estadio": None,
                                                "director_tecnico": None,
                                            }
                                        )
                                        id_equipo = equipo_db.id_equipo
                                        equipo_map[entry.espn_team_id] = id_equipo
                                data = self._standing_to_posicion_data(
                                    comp.id_competicion, id_equipo, season_year, entry
                                )
                                await repos["posicion"].upsert(data)
                                synced_equipo_ids.append(id_equipo)
                                stats["posiciones"] += 1

                            # Limpiar filas viejas/huérfanas solo si se sincronizaron equipos.
                            # Si ESPN devuelve 0 posiciones, conservar las existentes.
                            if synced_equipo_ids:
                                from sqlalchemy import delete

                                await repos["session"].execute(
                                    delete(Posicion).where(
                                        Posicion.id_competicion == comp.id_competicion,
                                        ~Posicion.id_equipo.in_(synced_equipo_ids),
                                    )
                                )
                            await repos["session"].flush()
                        except Exception as e:
                            stats["errores"].append(f"Standings {slug}: {str(e)}")

                    except Exception as e:
                        stats["errores"].append(f"Competición {slug}: {str(e)}")
                        continue

            # Asignar jornadas (Fecha 1..N) a los partidos que aún no las tienen,
            # antes del commit, para cada competición procesada.
            for slug_processed in COMPETITIONS_CATALOG:
                try:
                    comp_db = await repos["comp"].get_by_espn_slug(slug_processed)
                    if comp_db:
                        await self.assign_missing_jornadas(session, comp_db.id_competicion)
                except Exception as e:  # noqa: BLE001 - no abortar el sync por fallo de jornada
                    stats["errores"].append(f"Jornadas {slug_processed}: {str(e)}")

            await session.commit()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(
                repos,
                "sync_service",
                "sync_catalog_and_fixtures",
                "ok",
                latency,
                f"Season {season_year}",
            )
            return stats

        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(
                repos, "sync_service", "sync_catalog_and_fixtures", "error", latency, str(e)
            )
            raise
        finally:
            await session.close()

    async def assign_missing_jornadas(self, session, id_competicion: int) -> dict[str, Any]:
        """Asigna jornada (Fecha 1..N) a los partidos de una competición.

        Soporta dos casos:
        - Caso A (doble round-robin: bra.1, eng.1, esp.1, ita.1, ger.1, fra.1):
          exactamente `max_fechas = (num_equipos - 1) * 2` jornadas (38 o 34), cada una con
          `num_equipos // 2` partidos (10 o 9). Elimina cruces duplicados sobrantes y coloca
          partidos postergados sueltos en la jornada base más cercana donde quepan.
        - Caso B (resto de torneos, p. ej. arg.1 y copas): agrupado por ventana de hasta 4 días
          sin repetir equipo en la misma jornada.
        """
        from sqlalchemy import func, select, text

        from app.models.competition import Competicion
        from app.models.match import Juega, Partido
        from app.models.standing import Posicion

        comp = await session.get(Competicion, id_competicion)
        slug = comp.espn_slug if comp else ""

        LIGAS_DOBLE_RR = {"bra.1", "eng.1", "esp.1", "ita.1", "ger.1", "fra.1"}
        es_doble_rr = slug in LIGAS_DOBLE_RR

        # Número de equipos (posicion, o participantes en partido si no hay posicion).
        num_equipos = await session.scalar(
            select(func.count(Posicion.id_equipo)).where(Posicion.id_competicion == id_competicion)
        )
        if not num_equipos:
            res = await session.execute(
                text("""
                    SELECT COUNT(DISTINCT id_equipo) FROM (
                        SELECT j.id_equipo FROM juega j
                        JOIN partido p ON p.id_partido = j.id_partido
                        WHERE p.id_competicion = :cid
                        UNION
                        SELECT j.id_equipo FROM juega j
                        JOIN partido p ON p.id_partido = j.id_partido
                        WHERE p.id_competicion = :cid
                    ) t
                """),
                {"cid": id_competicion},
            )
            num_equipos = res.scalar() or 0
        num_equipos = int(num_equipos)

        # Partidos con sus equipos local/visitante, ordenados cronológicamente.
        rows = await session.execute(
            text("""
                SELECT p.id_partido, p.hora_inicio, p.estado, p.resultado_local, p.resultado_visitante,
                       MAX(CASE WHEN j.tipo = 'local' THEN j.id_equipo END) AS id_local,
                       MAX(CASE WHEN j.tipo = 'visitante' THEN j.id_equipo END) AS id_visitante
                FROM partido p
                LEFT JOIN juega j ON j.id_partido = p.id_partido
                WHERE p.id_competicion = :cid
                  AND p.jornada IS NULL
                GROUP BY p.id_partido, p.hora_inicio, p.estado, p.resultado_local, p.resultado_visitante
                ORDER BY p.hora_inicio ASC, p.id_partido ASC
            """),
            {"cid": id_competicion},
        )
        partidos = [
            {
                "id_partido": r[0],
                "hora_inicio": r[1],
                "estado": r[2],
                "resultado_local": r[3],
                "resultado_visitante": r[4],
                "id_local": r[5],
                "id_visitante": r[6],
            }
            for r in rows.fetchall()
        ]

        if not partidos:
            return {"asignados": 0, "fecha_maxima": 0, "num_equipos": num_equipos}

        if es_doble_rr and num_equipos >= 2:
            return await self._asignar_doble_round_robin(
                session, id_competicion, slug, num_equipos, partidos
            )
        return await self._asignar_copa(session, id_competicion, partidos)

    async def _asignar_doble_round_robin(
        self,
        session,
        id_competicion: int,
        slug: str,
        num_equipos: int,
        partidos: list[dict],
    ) -> dict[str, Any]:
        """Caso A: doble round-robin con exactamente max_fechas jornadas."""
        from sqlalchemy import func, select

        from app.models.match import Partido

        max_fechas = (num_equipos - 1) * 2  # 38 (20 eq) o 34 (18 eq)
        partidos_por_fecha = num_equipos // 2  # 10 o 9
        min_partidos_bloque = partidos_por_fecha // 2
        total_esperado = max_fechas * partidos_por_fecha  # 380 o 306

        # 1) Eliminar cruces duplicados (mismo id_local -> id_visitante), dejando el
        #    jugado/más reciente (estado != programado, sino el mayor id_partido).
        cruces: dict[tuple[int, int], list[dict]] = {}
        for p in partidos:
            if p["id_local"] is not None and p["id_visitante"] is not None:
                cruces.setdefault((p["id_local"], p["id_visitante"]), []).append(p)

        ids_a_eliminar: set[int] = set()
        for cruce, lst in cruces.items():
            if len(lst) <= 1:
                continue

            # Elegir el que se conserva: jugado (no programado) y, entre iguales, el más reciente.
            def orden(p: dict) -> tuple:
                jugado = p["estado"] != "programado"
                return (jugado, p["id_partido"], p["hora_inicio"] or p["id_partido"])

            lst.sort(key=orden, reverse=True)
            conservar = lst[0]
            for sobrante in lst[1:]:
                ids_a_eliminar.add(sobrante["id_partido"])

        if ids_a_eliminar:
            for id_partido in sorted(ids_a_eliminar):
                partido_obj = await session.get(Partido, id_partido)
                if partido_obj is not None:
                    await session.delete(partido_obj)
            await session.flush()
            partidos = [p for p in partidos if p["id_partido"] not in ids_a_eliminar]

        # 2) Formar bloques principales de jornada.
        bloques: list[list[dict]] = []
        bloque_actual: list[dict] = []
        equipos_actual: set[int] = set()

        for p in partidos:
            eqs = {e for e in (p["id_local"], p["id_visitante"]) if e is not None}
            repetido = bool(eqs & equipos_actual)
            cupo_lleno = len(bloque_actual) >= partidos_por_fecha

            if repetido or cupo_lleno:
                if len(bloque_actual) >= min_partidos_bloque:
                    bloques.append(bloque_actual)
                bloque_actual = [p]
                equipos_actual = set(eqs)
            else:
                bloque_actual.append(p)
                equipos_actual |= eqs

        if bloque_actual and len(bloque_actual) >= min_partidos_bloque:
            bloques.append(bloque_actual)
        else:
            # El último bloque sobrante se agrega a los postergados sueltos.
            pass

        # Partidos que no entraron en un bloque principal (postergados sueltos).
        ids_en_bloques = {p["id_partido"] for b in bloques for p in b}
        postergados = [p for p in partidos if p["id_partido"] not in ids_en_bloques]

        # 3) Asignar jornadas base 1..max_fechas a los bloques principales.
        jornada_por_partido: dict[int, str] = {}
        partidos_por_jornada: dict[int, list[dict]] = {r: [] for r in range(1, max_fechas + 1)}
        equipos_por_jornada: dict[int, set[int]] = {r: set() for r in range(1, max_fechas + 1)}

        jornada_actual = 1
        for bloque in bloques:
            if jornada_actual > max_fechas:
                break
            for p in bloque:
                jornada_por_partido[p["id_partido"]] = f"Fecha {jornada_actual}"
                partidos_por_jornada[jornada_actual].append(p)
                for e in {p["id_local"], p["id_visitante"]}:
                    if e is not None:
                        equipos_por_jornada[jornada_actual].add(e)
            jornada_actual += 1

        # 4) Colocar postergados sueltos en la jornada base más cercana donde quepan.
        from datetime import timedelta

        for p in postergados:
            fecha_p = p["hora_inicio"]
            eqs_p = {e for e in (p["id_local"], p["id_visitante"]) if e is not None}
            mejor_r = None
            mejor_dist = None
            for r in range(1, max_fechas + 1):
                if eqs_p & equipos_por_jornada[r]:
                    continue  # algún equipo ya juega en esta jornada
                if len(partidos_por_jornada[r]) >= partidos_por_fecha:
                    continue  # cupo completo
                # Distancia en días a los partidos ya asignados en la jornada r.
                dist = (
                    min(abs((fecha_p - q["hora_inicio"]).days) for q in partidos_por_jornada[r])
                    if partidos_por_jornada[r]
                    else 0
                )
                if mejor_dist is None or dist < mejor_dist:
                    mejor_dist = dist
                    mejor_r = r
            if mejor_r is not None:
                jornada_por_partido[p["id_partido"]] = f"Fecha {mejor_r}"
                partidos_por_jornada[mejor_r].append(p)
                for e in eqs_p:
                    equipos_por_jornada[mejor_r].add(e)

        # 5) Persistir jornadas en BD.
        asignados = 0
        for p in partidos:
            j = jornada_por_partido.get(p["id_partido"])
            if j is None:
                continue
            partido_obj = await session.get(Partido, p["id_partido"])
            if partido_obj is not None and partido_obj.jornada != j:
                partido_obj.jornada = j
                asignados += 1

        await session.flush()
        return {
            "asignados": asignados,
            "fecha_maxima": max_fechas,
            "num_equipos": num_equipos,
        }

    async def _asignar_copa(
        self,
        session,
        id_competicion: int,
        partidos: list[dict],
    ) -> dict[str, Any]:
        """Caso B: resto de torneos (arg.1 y copas).

        Agrupa partidos consecutivos dentro de una ventana de hasta 4 días sin repetir
        equipo en la misma jornada, ubicando partidos aislados en una jornada abierta donde
        esos equipos no hayan jugado.
        """
        from sqlalchemy import select

        from app.models.match import Partido

        fecha = 1
        equipos_fecha: set[int] = set()
        partidos_fecha = 0
        partidos_fecha_ultima_hora = None
        asignados = 0

        for p in partidos:
            eqs = {e for e in (p["id_local"], p["id_visitante"]) if e is not None}

            repetido = bool(eqs & equipos_fecha)
            ventana_abierta = (
                partidos_fecha > 0
                and partidos_fecha_ultima_hora is not None
                and (p["hora_inicio"] - partidos_fecha_ultima_hora).days > 4
            )

            if repetido or ventana_abierta:
                fecha += 1
                equipos_fecha = set()
                partidos_fecha = 0

            # Persistir
            partido_obj = await session.get(Partido, p["id_partido"])
            if partido_obj is not None:
                partido_obj.jornada = f"Fecha {fecha}"
                asignados += 1

            equipos_fecha |= eqs
            partidos_fecha += 1
            partidos_fecha_ultima_hora = p["hora_inicio"]

        await session.flush()
        return {"asignados": asignados, "fecha_maxima": fecha}

    async def sync_competition_by_slug(self, slug: str, season_year: int = 2026) -> dict[str, Any]:
        """Sincroniza una sola competición desde ESPN: catálogo, partidos y posiciones.

        Limpia las posiciones viejas/semilla que no correspondan a equipos de ESPN.
        """
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]

        try:
            stats = {
                "competiciones": 0,
                "equipos": 0,
                "partidos": 0,
                "posiciones": 0,
                "errores": [],
            }

            catalog = COMPETITIONS_CATALOG.get(slug, {})
            if not catalog:
                raise ValueError(f"Competición {slug} no está en el catálogo")

            async with ESPNClient() as client:
                # 1. Scoreboard de la temporada para la competición
                scoreboard = await client.fetch_season_scoreboard(slug, season_year)

                # 2. Upsert competición
                league_info = (scoreboard.get("leagues") or [{}])[0]
                comp_data = {
                    "espn_slug": slug,
                    "nombre": catalog.get("nombre") or league_info.get("name", slug),
                    "temporada": season_year,
                    "pais": catalog.get("pais", "Desconocido"),
                    "logo_url": (
                        extract_logo(league_info)
                        or catalog.get("logo")
                        or catalog.get("logo_espn_cdn")
                    ),
                }
                comp = await repos["comp"].upsert_by_espn_slug(comp_data)
                await session.flush()

                # 3. Especialización
                if catalog.get("tipo") == "liga":
                    await repos["liga"].upsert(
                        comp.id_competicion, catalog.get("cantidad_fechas"), None
                    )
                else:
                    await repos["copa"].upsert(
                        comp.id_competicion, catalog.get("existen_vueltas", False)
                    )
                stats["competiciones"] += 1

                # 4. Procesar eventos (partidos)
                events = scoreboard.get("events", [])
                equipo_map: dict[str, int] = {}

                for event in events:
                    try:
                        competitors = event.get("competitions", [{}])[0].get("competitors", [])
                        for comp_entry in competitors:
                            team_raw = comp_entry.get("team", {})
                            team_data = map_team(team_raw)
                            team = await repos["equipo"].upsert_by_espn_id(team_data)
                            equipo_map[team_raw.get("id")] = team.id_equipo
                            stats["equipos"] += 1

                        match_data = map_match(event, comp.id_competicion)
                        match = await repos["partido"].upsert_by_espn_id(match_data)
                        await session.flush()
                        stats["partidos"] += 1

                        for comp_entry in competitors:
                            team_raw = comp_entry.get("team", {})
                            espn_team_id = team_raw.get("id")
                            tipo = "local" if comp_entry.get("homeAway") == "home" else "visitante"
                            if espn_team_id in equipo_map:
                                await repos["juega"].upsert(
                                    match.id_partido, equipo_map[espn_team_id], tipo
                                )
                    except Exception as e:
                        stats["errores"].append(f"Evento {event.get('id')}: {str(e)}")
                        continue

                # 5. Posiciones (standings) con limpieza de filas viejas
                try:
                    standings_dto = self._coerce_standings_dto(
                        await client.fetch_standings(slug, season_year), slug
                    )

                    synced_equipo_ids: list[int] = []
                    for entry in standings_dto.equipos:
                        # 1) Primero buscá en equipo_map (equipos de esta corrida).
                        id_equipo = equipo_map.get(entry.espn_team_id)
                        if not id_equipo:
                            # 2) Si no está, buscalo en la base de datos.
                            equipo_db = await repos["equipo"].get_by_espn_id(entry.espn_team_id)
                            if equipo_db:
                                id_equipo = equipo_db.id_equipo
                                equipo_map[entry.espn_team_id] = id_equipo
                            else:
                                # 3) Si tampoco existe en la base, crealo y guardalo en equipo_map.
                                equipo_db = await repos["equipo"].upsert_by_espn_id(
                                    {
                                        "espn_id": entry.espn_team_id,
                                        "nombre": entry.nombre,
                                        "escudo_url": entry.escudo_url,
                                        "pais": "Desconocido",
                                        "estadio": None,
                                        "director_tecnico": None,
                                    }
                                )
                                id_equipo = equipo_db.id_equipo
                                equipo_map[entry.espn_team_id] = id_equipo
                        data = self._standing_to_posicion_data(
                            comp.id_competicion, id_equipo, season_year, entry
                        )
                        await repos["posicion"].upsert(data)
                        synced_equipo_ids.append(id_equipo)
                        stats["posiciones"] += 1

                    from sqlalchemy import delete

                    # Limpiar filas viejas/semilla que no correspondan a equipos de ESPN.
                    # Sin restringir temporada para purgar registros huérfanos de temporadas pasadas.
                    if synced_equipo_ids:
                        from sqlalchemy import delete

                        await repos["session"].execute(
                            delete(Posicion).where(
                                Posicion.id_competicion == comp.id_competicion,
                                ~Posicion.id_equipo.in_(synced_equipo_ids),
                            )
                        )
                    await repos["session"].flush()
                except Exception as e:
                    stats["errores"].append(f"Standings {slug}: {str(e)}")

            # Asignar jornadas (Fecha 1..N) a los partidos que aún no las tienen, antes del commit.
            try:
                await self.assign_missing_jornadas(session, comp.id_competicion)
            except Exception as e:  # noqa: BLE001 - no abortar el sync por fallo de jornada
                stats["errores"].append(f"Jornadas {slug}: {str(e)}")

            await session.commit()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(
                repos,
                "sync_service",
                "sync_competition_by_slug",
                "ok",
                latency,
                f"{slug} season {season_year}",
            )
            stats["duracion_ms"] = latency
            stats["message"] = f"Competición {slug} sincronizada"
            return stats

        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(
                repos, "sync_service", "sync_competition_by_slug", "error", latency, str(e)
            )
            raise
        finally:
            await session.close()

    async def sync_today_matches(self, target_date: date | None = None) -> dict[str, Any]:
        """
        Sincroniza los partidos de un día desde ESPN para todas las ligas del catálogo.

        - Consulta ESPN para `target_date` y `target_date + 1 día` (YYYYMMDD), porque los
          partidos nocturnos de Argentina caen en el día siguiente en UTC.
        - Filtra estrictamente los eventos cuya fecha local (America/Argentina/Buenos_Aires,
          UTC-3) coincide con `target_date`. Sin fallback a otras fechas.
        - Hace upsert de Competicion, Equipo, Partido y Juega.
        - Calcula probabilidades (MotorProbabilistico) para partidos programados/en vivo
          que todavía no tengan historial de probabilidades.
        """
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]

        try:
            tz_ar = ZoneInfo("America/Argentina/Buenos_Aires")
            if target_date is None:
                target_date = datetime.now(tz_ar).date()

            query_dates = [
                target_date.strftime("%Y%m%d"),
                (target_date + timedelta(days=1)).strftime("%Y%m%d"),
            ]

            stats: dict[str, Any] = {
                "fecha": target_date.strftime("%Y%m%d"),
                "competiciones": 0,
                "equipos": 0,
                "partidos": 0,
                "partidos_procesados": 0,
                "partidos_actualizados": 0,
                "partidos_enriquecidos": 0,
                "posiciones_actualizadas": 0,
                "probabilidades_calculadas": 0,
                "usado_fallback_proximos": False,
                "errores": [],
            }
            slugs = list(COMPETITIONS_CATALOG.keys())

            async with ESPNClient() as client:

                async def fetch_league(slug: str) -> ScoreboardDTO | None:
                    comp_dto = None
                    partidos: list = []
                    seen_ids: set[str] = set()
                    for date_str in query_dates:
                        try:
                            scoreboard = await client.fetch_day_scoreboard(slug, date_str)
                        except Exception as e:  # noqa: BLE001 - se reporta por liga
                            stats["errores"].append(f"Scoreboard {slug} {date_str}: {e}")
                            continue
                        if comp_dto is None:
                            comp_dto = scoreboard.competicion
                        for partido in scoreboard.partidos:
                            if partido.espn_id in seen_ids:
                                continue
                            hora_inicio = partido.hora_inicio
                            if hora_inicio.tzinfo is None:
                                hora_inicio = hora_inicio.replace(tzinfo=ZoneInfo("UTC"))
                            if hora_inicio.astimezone(tz_ar).date() != target_date:
                                continue
                            seen_ids.add(partido.espn_id)
                            partidos.append(partido)
                    if comp_dto is None or not partidos:
                        return None
                    return ScoreboardDTO(competicion=comp_dto, partidos=partidos)

                scoreboards = await asyncio.gather(*(fetch_league(slug) for slug in slugs))
                by_slug: dict[str, ScoreboardDTO] = {
                    slug: sb for slug, sb in zip(slugs, scoreboards, strict=True) if sb is not None
                }

                # Tablas de posiciones reales de las ligas activas (las que tienen partidos)
                active_slugs = list(by_slug.keys())
                standings_by_slug: dict[str, StandingsDTO] = {}
                if active_slugs:
                    standings_results = await asyncio.gather(
                        *(
                            self._fetch_standings_safe(
                                client, slug, by_slug[slug].competicion.temporada, stats
                            )
                            for slug in active_slugs
                        )
                    )
                    for slug, standings in zip(active_slugs, standings_results, strict=True):
                        if standings is not None and standings.equipos:
                            standings_by_slug[slug] = standings

            # Race condition: duplicate espn_id across competitions? Deduplicate globally.
            seen_match_espn_ids: set[str] = set()
            seen_team_espn_ids: set[str] = set()
            pending_probability_ids: list[int] = []

            for slug in slugs:
                scoreboard = by_slug.get(slug)
                if scoreboard is None:
                    continue
                comp_dto = scoreboard.competicion
                catalog = COMPETITIONS_CATALOG.get(slug, {})

                comp = await repos["comp"].upsert_by_espn_slug(
                    {
                        "espn_slug": slug,
                        "nombre": comp_dto.nombre,
                        "temporada": comp_dto.temporada,
                        "pais": comp_dto.pais,
                        "logo_url": comp_dto.logo_url,
                    }
                )
                await session.flush()

                if catalog.get("tipo") == "copa" or comp_dto.tipo == "copa":
                    existen_vueltas = bool(catalog.get("existen_vueltas", comp_dto.existen_vueltas))
                    await repos["copa"].upsert(comp.id_competicion, existen_vueltas)
                else:
                    await repos["liga"].upsert(
                        comp.id_competicion, catalog.get("cantidad_fechas"), None
                    )
                stats["competiciones"] += 1

                standings_dto = standings_by_slug.get(slug)
                if standings_dto is not None:
                    try:
                        stats["posiciones_actualizadas"] += await self._sync_standings(
                            repos,
                            comp.id_competicion,
                            comp_dto.temporada,
                            standings_dto,
                        )
                    except Exception as e:  # noqa: BLE001 - standings no debe abortar el sync
                        stats["errores"].append(f"Posiciones {slug}: {e}")

                for match in scoreboard.partidos:
                    if match.espn_id in seen_match_espn_ids:
                        continue
                    seen_match_espn_ids.add(match.espn_id)

                    local = await repos["equipo"].upsert_by_espn_id(
                        {
                            "espn_id": match.local.espn_id,
                            "nombre": match.local.nombre,
                            "escudo_url": match.local.escudo_url,
                            "pais": match.local.pais,
                            "estadio": None,
                            "director_tecnico": None,
                        }
                    )
                    visitante = await repos["equipo"].upsert_by_espn_id(
                        {
                            "espn_id": match.visitante.espn_id,
                            "nombre": match.visitante.nombre,
                            "escudo_url": match.visitante.escudo_url,
                            "pais": match.visitante.pais,
                            "estadio": None,
                            "director_tecnico": None,
                        }
                    )
                    for team_id in (match.local.espn_id, match.visitante.espn_id):
                        if team_id not in seen_team_espn_ids:
                            seen_team_espn_ids.add(team_id)
                            stats["equipos"] += 1

                    partido = await repos["partido"].upsert_by_espn_id(
                        {
                            "id_competicion": comp.id_competicion,
                            "espn_id": match.espn_id,
                            "hora_inicio": match.hora_inicio,
                            "estado": match.estado,
                            "resultado_local": match.resultado_local,
                            "resultado_visitante": match.resultado_visitante,
                            "minuto_juego": match.minuto_juego,
                            "arbitro": match.arbitro,
                            "jornada": match.jornada,
                            "detalles_avanzados": None,
                            "enriquecido_at": None,
                        }
                    )
                    await session.flush()

                    await repos["juega"].upsert(partido.id_partido, local.id_equipo, "local")
                    await repos["juega"].upsert(
                        partido.id_partido, visitante.id_equipo, "visitante"
                    )

                    stats["partidos"] += 1
                    stats["partidos_procesados"] += 1
                    stats["partidos_actualizados"] += 1
                    if match.estado in ("programado", "en_juego", "medio_tiempo"):
                        pending_probability_ids.append(partido.id_partido)

            await session.commit()

            # Recalcular probabilidades (Elo + Poisson) con las posiciones ya actualizadas
            # para los partidos programados/en juego del día.
            engine = MotorProbabilistico(session)
            for id_partido in pending_probability_ids:
                try:
                    probs = await engine.recalculate_and_persist(id_partido)
                    if probs is not None:
                        stats["probabilidades_calculadas"] += 1
                except Exception as e:  # noqa: BLE001 - un partido no debe abortar el sync
                    await session.rollback()
                    stats["errores"].append(f"Probabilidades partido {id_partido}: {e}")

            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            stats["duracion_ms"] = latency
            await self._audit(
                repos,
                "sync_service",
                "sync_today_matches",
                "ok",
                latency,
                f"Fecha {stats['fecha']} - {stats['partidos']} partidos",
            )
            return stats

        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(repos, "sync_service", "sync_today_matches", "error", latency, str(e))
            raise
        finally:
            await session.close()

    async def _fetch_standings_safe(
        self, client: ESPNClient, slug: str, season_year: int, stats: dict[str, Any]
    ) -> StandingsDTO | None:
        """Obtiene standings de una liga y los normaliza a DTO; reporta errores sin abortar."""
        try:
            raw_or_dto = await client.fetch_standings(slug, season_year)
            return self._coerce_standings_dto(raw_or_dto, slug)
        except Exception as e:  # noqa: BLE001 - un fallo de standings no debe abortar el sync
            stats["errores"].append(f"Standings {slug}: {e}")
            return None

    async def _sync_standings(
        self,
        repos,
        id_competicion: int,
        temporada: int,
        standings: StandingsDTO,
    ) -> int:
        """Hace upsert de las posiciones reales de una competición y devuelve cuántas actualizó.

        Además limpia filas viejas/semilla de Posicion de esa competición/temporada que no
        pertenezcan a los equipos sincronizados desde ESPN (evita registros huérfanos como el
        Arsenal de seed mezclado en Copa Sudamericana).
        """
        from sqlalchemy import delete

        synced_equipo_ids: list[int] = []
        for entry in standings.equipos:
            if not entry.espn_team_id:
                continue
            equipo = await repos["equipo"].get_by_espn_id(entry.espn_team_id)
            if equipo is None:
                if not entry.nombre:
                    continue
                equipo = await repos["equipo"].upsert_by_espn_id(
                    {
                        "espn_id": entry.espn_team_id,
                        "nombre": entry.nombre,
                        "escudo_url": entry.escudo_url,
                        "pais": "Desconocido",
                        "estadio": None,
                        "director_tecnico": None,
                    }
                )
            synced_equipo_ids.append(equipo.id_equipo)

            data = self._standing_to_posicion_data(
                id_competicion, equipo.id_equipo, temporada, entry
            )
            await repos["posicion"].upsert(data)

        # Eliminar posiciones viejas/huérfanas solo si se sincronizaron equipos.
        # Si ESPN devuelve 0 posiciones, conservar las existentes.
        if synced_equipo_ids:
            await repos["session"].execute(
                delete(Posicion).where(
                    Posicion.id_competicion == id_competicion,
                    ~Posicion.id_equipo.in_(synced_equipo_ids),
                )
            )

        await repos["session"].flush()
        return len(synced_equipo_ids)

    async def sync_live_matches(self) -> dict[str, Any]:
        """Sincroniza partidos en vivo: actualiza marcadores, estados, probabilidades y notifica WebSocket."""
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]

        try:
            stats = {
                "partidos_procesados": 0,
                "partidos_actualizados": 0,
                "partidos_enriquecidos": 0,
                "probabilidades_calculadas": 0,
                "notificaciones_enviadas": 0,
                "errores": [],
            }

            enrich_targets: list[int] = []
            enrich_vistos: set[int] = set()
            transitions: list[MatchTransition] = []
            # id_partido -> estado/marcador/minuto/enriquecido_at previos
            partido_previo: dict[int, dict] = {}
            # id_partido -> eventos recién insertados por el enrich (para tarjetas/goles nuevos)
            eventos_nuevos_por_partido: dict[int, list[dict[str, Any]]] = {}

            # 1. Obtener candidatos para sync en vivo
            candidatos = await repos["partido"].get_live_candidates()

            # Filtrar simulaciones (espn_id empieza con 'sim_')
            candidatos = [p for p in candidatos if not (p.espn_id and p.espn_id.startswith("sim_"))]

            if not candidatos:
                await self._audit(
                    repos,
                    "sync_service",
                    "sync_live_matches",
                    "ok",
                    0,
                    "No hay partidos candidatos",
                )
                return stats

            # 2. Agrupar por competición y recolectar fechas únicas (UTC y AR)
            from collections import defaultdict

            comp_dates_utc: dict[int, set[str]] = defaultdict(set)
            comp_dates_ar: dict[int, set[str]] = defaultdict(set)
            tz_ar = ZoneInfo("America/Argentina/Buenos_Aires")

            for partido in candidatos:
                comp_id = partido.id_competicion
                # Fecha en UTC
                date_utc = partido.hora_inicio.strftime("%Y%m%d")
                comp_dates_utc[comp_id].add(date_utc)
                # Fecha en AR (UTC-3)
                date_ar = partido.hora_inicio.astimezone(tz_ar).strftime("%Y%m%d")
                comp_dates_ar[comp_id].add(date_ar)

            # 3. Consultar scoreboard por fecha para cada competición
            async with ESPNClient() as client:
                for comp_id, dates_utc in comp_dates_utc.items():
                    # Obtener slug de la competición
                    comp = await repos["comp"].get(comp_id)
                    if not comp:
                        continue
                    slug = comp.espn_slug

                    all_dates = dates_utc.union(comp_dates_ar.get(comp_id, set()))

                    for date_str in all_dates:
                        try:
                            scoreboard = await client.fetch_scoreboard_by_date(slug, date_str)
                            events = scoreboard.get("events", [])

                            for event in events:
                                espn_id = event.get("id")
                                # Buscar partido en nuestros candidatos
                                match = next((p for p in candidatos if p.espn_id == espn_id), None)
                                if not match:
                                    continue

                                # Capturar estado previo antes de sobrescribir en BD
                                partido_previo[match.id_partido] = {
                                    "estado": match.estado,
                                    "resultado_local": match.resultado_local,
                                    "resultado_visitante": match.resultado_visitante,
                                    "minuto_juego": match.minuto_juego,
                                    "enriquecido_at": match.enriquecido_at,
                                }

                                # Actualizar datos del partido
                                competition = event.get("competitions", [{}])[0]
                                competitors = competition.get("competitors", [])
                                local = next(
                                    (c for c in competitors if c.get("homeAway") == "home"), {}
                                )
                                visitante = next(
                                    (c for c in competitors if c.get("homeAway") == "away"), {}
                                )

                                estado = map_match(event, comp_id)["estado"]
                                resultado_local = (
                                    int(local.get("score", 0)) if local.get("score") else None
                                )
                                resultado_visitante = (
                                    int(visitante.get("score", 0))
                                    if visitante.get("score")
                                    else None
                                )
                                minuto = normalize_minute_from_status(event.get("status", {}))

                                # Detectar cambios para notificar WebSocket
                                prev = partido_previo[match.id_partido]
                                score_changed = (
                                    prev["resultado_local"] != resultado_local
                                    or prev["resultado_visitante"] != resultado_visitante
                                )
                                state_changed = prev["estado"] != estado
                                minute_changed = prev["minuto_juego"] != minuto

                                # Detectar transiciones reales (estado/marcador)
                                transitions.extend(
                                    detectar_transiciones(
                                        id_partido=match.id_partido,
                                        espn_id=match.espn_id,
                                        prev_estado=prev["estado"],
                                        nuevo_estado=estado,
                                        prev_local=prev["resultado_local"],
                                        prev_visitante=prev["resultado_visitante"],
                                        nuevo_local=resultado_local,
                                        nuevo_visitante=resultado_visitante,
                                    )
                                )

                                # Actualizar partido
                                await repos["partido"].update(
                                    match.id_partido,
                                    {
                                        "estado": estado,
                                        "resultado_local": resultado_local,
                                        "resultado_visitante": resultado_visitante,
                                        "minuto_juego": minuto,
                                    },
                                )
                                stats["partidos_actualizados"] += 1

                                # Notificar actualización de partido por WebSocket
                                if score_changed or state_changed or minute_changed:
                                    await notify_match_update(
                                        session,
                                        match.id_partido,
                                        {
                                            "id_partido": match.id_partido,
                                            "estado": estado,
                                            "resultado_local": resultado_local,
                                            "resultado_visitante": resultado_visitante,
                                            "minuto_juego": minuto,
                                        },
                                    )

                                # Enriquecer si está en vivo o recién finalizado.
                                # Cooldown por partido (150s) salvo cambio de marcador/estado.
                                transicion_a_finalizado = (
                                    estado == "finalizado" and prev["estado"] != "finalizado"
                                )
                                if estado in ["en_juego", "medio_tiempo", "finalizado"]:
                                    needs_enrich = False
                                    inmediato = score_changed or state_changed
                                    enriquecido_at = match.enriquecido_at
                                    if enriquecido_at is not None and enriquecido_at.tzinfo is None:
                                        enriquecido_at = enriquecido_at.replace(
                                            tzinfo=ZoneInfo("UTC")
                                        )

                                    if estado in ["en_juego", "medio_tiempo"]:
                                        if inmediato or enriquecido_at is None:
                                            needs_enrich = True
                                        else:
                                            elapsed = (
                                                datetime.now(ZoneInfo("UTC")) - enriquecido_at
                                            ).total_seconds()
                                            if elapsed >= LIVE_ENRICH_COOLDOWN_SECONDS:
                                                needs_enrich = True
                                    elif (
                                        transicion_a_finalizado
                                        or inmediato
                                        or enriquecido_at is None
                                    ) and estado == "finalizado":
                                        needs_enrich = True

                                    if needs_enrich and match.id_partido not in enrich_vistos:
                                        enrich_vistos.add(match.id_partido)
                                        enrich_targets.append(match.id_partido)

                                # Calcular y persistir probabilidades para partidos en vivo
                                if estado in ["en_juego", "medio_tiempo"]:
                                    try:
                                        engine = MotorProbabilistico(session)
                                        probs = await engine.recalculate_and_persist(
                                            match.id_partido
                                        )
                                        if probs:
                                            stats["probabilidades_calculadas"] += 1
                                            await notify_probability_update(
                                                session,
                                                match.id_partido,
                                                {
                                                    "prob_local": probs.prob_local,
                                                    "prob_empate": probs.prob_empate,
                                                    "prob_visitante": probs.prob_visitante,
                                                    "lambda_local": probs.lambda_local,
                                                    "lambda_visitante": probs.lambda_visitante,
                                                    "minute": minuto,
                                                },
                                            )
                                    except Exception as e:
                                        stats["errores"].append(
                                            f"Probabilidades {espn_id}: {str(e)}"
                                        )

                                stats["partidos_procesados"] += 1

                        except Exception as e:
                            stats["errores"].append(f"Scoreboard {slug} {date_str}: {str(e)}")
                            continue

            # Persistir primero marcadores/estados para liberar locks de fila y que
            # los enriquecimientos concurrentes (sesiones propias) vean datos frescos.
            await session.commit()

            # Enriquecer partidos en vivo (descubre eventos nuevos: tarjetas/goles).
            # enrichment_service ya filtra a eventos realmente nuevos
            # (exists_by_key == False), por lo que no se re-emiten eventos
            # históricos; la deduplicación final la hace notificacion_enviada
            # por (usuario, partido, clave_evento).
            if enrich_targets:
                semaphore = asyncio.Semaphore(LIVE_ENRICH_CONCURRENCY)

                async def _enrich_uno(id_partido: int) -> dict[str, Any] | None:
                    async with semaphore:
                        return await self._enrich_match_internal(
                            repos, id_partido, "", "", force=True
                        )

                resultados = await asyncio.gather(
                    *(_enrich_uno(pid) for pid in enrich_targets),
                    return_exceptions=True,
                )
                for pid, resultado in zip(enrich_targets, resultados, strict=True):
                    if isinstance(resultado, Exception):
                        stats["errores"].append(f"Enrich partido {pid}: {resultado}")
                    else:
                        stats["partidos_enriquecidos"] += 1
                        eventos_nuevos_por_partido[pid] = (resultado or {}).get(
                            "eventos_nuevos_con_detalle"
                        ) or []

            # Construir transiciones de tarjeta para los eventos recién insertados.
            TARJETAS_REALES = frozenset({"tarjeta_amarilla", "tarjeta_roja"})
            for id_partido, nuevos in eventos_nuevos_por_partido.items():
                prev = partido_previo.get(id_partido, {})
                prev_estado = prev.get("estado")
                if prev_estado == "finalizado":
                    continue
                for ev in nuevos:
                    if (ev.get("tipo") or "").lower() not in TARJETAS_REALES:
                        continue
                    clave = (
                        f"{PREFIJO_TARJETA}|{ev.get('minuto') or 0}|"
                        f"{(ev.get('tipo') or '').lower()}|{(ev.get('origen') or 'local')}"
                    )
                    transitions.append(
                        MatchTransition(
                            id_partido=id_partido,
                            espn_id=None,
                            clave_evento=clave,
                        )
                    )

            # Transiciones de probabilidad (umbral >= 10 pp o cambio de favorito con >= 5 pp)
            for id_partido, prev in partido_previo.items():
                if prev.get("estado") not in ("en_juego", "medio_tiempo"):
                    continue
                probs_prev = prev.get("probs")
                if probs_prev is None:
                    continue
                # Leer probs actuales desde historial (último registro)
                try:
                    from app.repositories.historial import HistorialRepository

                    async with self.session_factory() as s_prob:
                        hist = await HistorialRepository(s_prob).get_latest(id_partido)
                    if not hist:
                        continue
                    probs_nuevos = {
                        "prob_local": hist.prob_local,
                        "prob_empate": hist.prob_empate,
                        "prob_visitante": hist.prob_visitante,
                    }
                except Exception:
                    continue
                delta_max = max(
                    abs(probs_nuevos["prob_local"] - probs_prev["prob_local"]),
                    abs(probs_nuevos["prob_empate"] - probs_prev["prob_empate"]),
                    abs(probs_nuevos["prob_visitante"] - probs_prev["prob_visitante"]),
                )
                fav_prev = _favorito(probs_prev)
                fav_nuevo = _favorito(probs_nuevos)
                cambio_favorito = fav_prev != fav_nuevo and delta_max >= PROB_CAMBIO_FAVORITO_MARGEN
                if delta_max >= PROB_DELTA_UMBRAL or cambio_favorito:
                    fav = fav_nuevo
                    clave = (
                        f"{PREFIJO_PROB}{fav}_"
                        f"{int(probs_nuevos['prob_local'] // 10 * 10)}_"
                        f"{int(probs_nuevos['prob_visitante'] // 10 * 10)}"
                    )
                    transitions.append(
                        MatchTransition(
                            id_partido=id_partido,
                            espn_id=None,
                            clave_evento=clave,
                        )
                    )

            # Alertas Telegram: solo tras el commit y el enrich, y nunca deben romper el worker.
            if (
                transitions
                and settings.telegram_alerts_enabled
                and (settings.telegram_bot_token or "").strip()
            ):
                try:
                    notificador = NotificadorTelegram(self.session_factory)
                    resultado_notif = await notificador.notify_transitions(transitions)
                    stats["notificaciones_enviadas"] = resultado_notif.get("enviadas", 0)
                except Exception as exc:  # noqa: BLE001 - aislamiento defensivo del worker
                    logger.warning(
                        "sync_live_matches.telegram_notify_failed error=%s",
                        type(exc).__name__,
                    )

            # Emitir resumen global de partidos en vivo
            await broadcast_live_summary(session)

            await session.commit()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(repos, "sync_service", "sync_live_matches", "ok", latency, str(stats))
            return stats

        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(repos, "sync_service", "sync_live_matches", "error", latency, str(e))
            raise
        finally:
            await session.close()

    async def sync_pending_enrichments(self, limit: int | None = None) -> dict[str, Any]:
        """Enriquece un lote chico del backlog de partidos pendientes (worker/POST)."""
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]
        stats: dict[str, Any] = {
            "candidatos": 0,
            "enriquecidos": 0,
            "cacheados": 0,
            "errores": [],
        }

        try:
            batch_size = max(1, limit or settings.pending_enrichment_batch_size)
            candidatos = await repos["partido"].get_pending_enrichment_candidates(
                limit=batch_size,
                finalizado_days=settings.pending_enrichment_finalizado_days,
                programado_window_hours=settings.pending_enrichment_programado_window_hours,
                retry_cooldown_seconds=settings.enrichment_incomplete_retry_cooldown_seconds,
                max_attempts=settings.enrichment_incomplete_max_attempts,
            )
            ids = [p.id_partido for p in candidatos if _es_partido_real(p.espn_id)]
            stats["candidatos"] = len(ids)
            await session.rollback()

            semaphore = asyncio.Semaphore(max(1, settings.pending_enrichment_concurrency))

            async def _uno(id_partido: int) -> dict[str, Any]:
                async with semaphore:
                    try:
                        resultado = await self._enrich_match_internal(
                            repos, id_partido, "", "", force=False
                        )
                        return {
                            "id_partido": id_partido,
                            "resultado": resultado,
                        }
                    except Exception as exc:  # noqa: BLE001 - aislamiento por partido
                        logger.warning(
                            "sync_pending_enrichments.match_failed partido=%s error=%s",
                            id_partido,
                            type(exc).__name__,
                        )
                        return {
                            "id_partido": id_partido,
                            "error": f"{type(exc).__name__}: {exc}",
                        }

            resultados = await asyncio.gather(*(_uno(pid) for pid in ids))
            for res in resultados:
                if "error" in res:
                    stats["errores"].append(f"Partido {res['id_partido']}: {res['error']}")
                    continue
                if res["resultado"].get("cached"):
                    stats["cacheados"] += 1
                    continue
                stats["enriquecidos"] += 1
                # Disparar alertas Telegram para eventos nuevos (tarjetas) de partidos en vivo,
                # para no tragarlos si este worker enriquece antes que sync_live_matches.
                await self._notificar_nuevos_eventos(
                    res["id_partido"], res["resultado"].get("eventos_nuevos_con_detalle") or []
                )

            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            stats["duracion_ms"] = latency
            await self._audit(
                repos,
                "sync_service",
                "sync_pending_enrichments",
                "ok",
                latency,
                f"lote={len(ids)} enriquecidos={stats['enriquecidos']} "
                f"cacheados={stats['cacheados']} errores={len(stats['errores'])}",
            )
            return stats  # noqa: TRY300
        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(
                repos,
                "sync_service",
                "sync_pending_enrichments",
                "error",
                latency,
                str(e),
            )
            raise
        finally:
            await session.close()

    async def _enrich_match_internal(
        self, repos, id_partido: int, slug: str, espn_event_id: str, force: bool = False
    ):
        """Enriquecimiento interno (reutilizado por service y worker)."""
        from app.services.enrichment_service import EnrichmentService

        enrich_svc = EnrichmentService(self.session_factory)
        return await enrich_svc.enrich_match(id_partido, force=force)

    async def enrich_match(self, id_partido: int, force: bool = False) -> dict[str, Any]:
        """Enriquecimiento público (para POST /enrich)."""
        start_time = datetime.now()
        repos = await self._get_repos()
        session = repos["session"]

        try:
            partido = await repos["partido"].get(id_partido)
            if not partido:
                raise NotFoundError("Partido", id_partido)

            comp = await repos["comp"].get(partido.id_competicion)
            if not comp:
                raise NotFoundError("Competición", partido.id_competicion)

            from app.services.enrichment_service import EnrichmentService

            enrich_svc = EnrichmentService(self.session_factory)
            result = await enrich_svc.enrich_match(id_partido, force=force)

            await session.commit()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(
                repos, "sync_service", "enrich_match", "ok", latency, f"Partido {id_partido}"
            )
            return result

        except Exception as e:
            await session.rollback()
            latency = int((datetime.now() - start_time).total_seconds() * 1000)
            await self._audit(repos, "sync_service", "enrich_match", "error", latency, str(e))
            raise
        finally:
            await session.close()

    async def _notificar_nuevos_eventos(
        self, id_partido: int, eventos_nuevos: list[dict[str, Any]]
    ) -> None:
        """Dispara alertas Telegram para eventos nuevos (tarjetas) de un partido en vivo.

        Se usa desde sync_pending_enrichments para no tragar eventos nuevos
        (tarjetas) cuando este worker enriquece un partido antes que
        sync_live_matches. La deduplicación final la hace notificacion_enviada.
        """
        if not settings.telegram_alerts_enabled or not (settings.telegram_bot_token or "").strip():
            return
        # Si no hay eventos de tarjeta nuevos, no hay nada que notificar (evita
        # acceder a la BD innecesariamente).
        TARJETAS_REALES = frozenset({"tarjeta_amarilla", "tarjeta_roja"})
        if not any((ev.get("tipo") or "").lower() in TARJETAS_REALES for ev in eventos_nuevos):
            return
        async with self.session_factory() as session:
            partido = await PartidoRepository(session).get_with_details(id_partido)
        if not partido or es_partido_simulado(partido.espn_id):
            return
        if partido.estado not in ("en_juego", "medio_tiempo"):
            return
        transitions: list[MatchTransition] = []
        for ev in eventos_nuevos:
            if (ev.get("tipo") or "").lower() not in TARJETAS_REALES:
                continue
            clave = (
                f"{PREFIJO_TARJETA}|{ev.get('minuto') or 0}|"
                f"{(ev.get('tipo') or '').lower()}|{(ev.get('origen') or 'local')}"
            )
            transitions.append(
                MatchTransition(
                    id_partido=id_partido,
                    espn_id=partido.espn_id,
                    clave_evento=clave,
                )
            )
        if not transitions:
            return
        try:
            notificador = NotificadorTelegram(self.session_factory)
            await notificador.notify_transitions(transitions)
        except Exception as exc:  # noqa: BLE001 - no romper el worker por notificaciones
            logger.warning(
                "sync_pending_enrichments.telegram_notify_failed partido=%s error=%s",
                id_partido,
                type(exc).__name__,
            )


def _es_partido_real(espn_id: str | None) -> bool:
    """Excluye partidos sin espn_id y simulaciones (`sim_*`)."""
    return bool(espn_id) and not str(espn_id).startswith("sim_")


def _favorito(probs: dict[str, float]) -> str:
    """Devuelve el equipo favorito: 'local', 'empate' o 'visitante'."""
    if (
        probs["prob_local"] >= probs["prob_empate"]
        and probs["prob_local"] >= probs["prob_visitante"]
    ):
        return "local"
    if probs["prob_empate"] >= probs["prob_visitante"]:
        return "empate"
    return "visitante"


def normalize_minute_from_status(status: dict) -> int | None:
    """Extrae minuto normalizado del status de ESPN (formatos reales y legacy)."""
    if not isinstance(status, dict):
        return None

    display_clock = status.get("displayClock")
    if isinstance(display_clock, str) and display_clock.strip():
        import re

        cleaned = display_clock.strip()
        if cleaned.upper() == "HT":
            return 45
        if cleaned.upper() in ("FT", "AET", "PEN"):
            return 90
        match = re.match(r"(\d+)", cleaned)
        if match:
            return int(match.group(1))

    clock = status.get("clock")
    if clock is None:
        return None
    if isinstance(clock, (int, float)):
        return int(clock) // 60 if clock > 0 else None
    if isinstance(clock, dict):
        display = clock.get("displayValue", "")
        if not display:
            return None
        if display.isdigit():
            return int(display) // 60
        import re

        match = re.match(r"(\d+)", display)
        if match:
            return int(match.group(1))
    return None
