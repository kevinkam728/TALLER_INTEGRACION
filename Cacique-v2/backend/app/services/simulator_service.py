import asyncio
import logging
import random
import math
from datetime import datetime, timezone
from typing import Any, Optional
from dataclasses import dataclass, field
from enum import Enum

from sqlalchemy import select as sql_select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.match import Partido, Juega
from app.models.event import Evento
from app.models.historial import Historial
from app.services.probability_engine import MotorProbabilistico
from app.core.ws_manager import (
    ws_manager,
    match_channel,
    live_all_channel,
)
from app.api.ws.matches_ws import (
    notify_match_update,
    notify_match_event,
    notify_probability_update,
    notify_match_stats,
    notify_match_lineups,
    broadcast_live_summary,
)
from app.repositories.historial import HistorialRepository
from app.repositories.event import EventoRepository
from app.repositories.match import PartidoRepository, JuegaRepository
from app.services.match_detail_service import MatchDetailService
from app.services.simulator_details import (
    empty_team_stats,
    generate_random_lineups as build_random_lineups,
    increment_stats_for_event,
    merge_and_validate_stats,
    normalize_team_stats,
)

logger = logging.getLogger(__name__)


class SimulatorState(str, Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"


@dataclass
class SimulatorConfig:
    """Configuración del simulador."""
    match_id: int
    auto_play: bool = True
    interval_seconds: float = 2.0  # segundos reales por minuto simulado
    initial_minute: int = 0


@dataclass
class SimulatorContext:
    """Contexto de ejecución de una simulación."""
    config: SimulatorConfig
    state: SimulatorState = SimulatorState.STOPPED
    task: Optional[asyncio.Task] = None
    current_minute: int = 0
    goals_local: int = 0
    goals_visitante: int = 0
    red_cards_local: int = 0
    red_cards_visitante: int = 0
    yellow_cards_local: int = 0
    yellow_cards_visitante: int = 0
    substitutions_local: int = 0
    substitutions_visitante: int = 0
    evento_counter: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class GestorSimulador:
    """
    Gestor de simulaciones de partidos en vivo para demostración y testing.
    
    - Ignora partidos con espn_id prefijado 'sim_' en sync_live_matches()
    - Genera eventos realistas basados en tasas Poisson
    - Soporta modo automático (background task) y paso a paso manual
    - Transmite todo por WebSocket
    """
    
    # Probabilidades base de eventos por minuto (ajustadas por lambda)
    BASE_GOAL_RATE = 0.025      # ~2.25 goles/90min por equipo
    BASE_YELLOW_CARD_RATE = 0.035
    BASE_RED_CARD_RATE = 0.002
    BASE_SUBSTITUTION_RATE = 0.04
    
    # Minutos típicos para eventos
    SUBSTITUTION_MINUTES = [60, 65, 70, 75, 80, 85]
    HALFTIME_MINUTE = 45
    FULLTIME_MINUTE = 90
    
    def __init__(self, session_factory):
        self.session_factory = session_factory
        self._simulations: dict[int, SimulatorContext] = {}
        self._lock = asyncio.Lock()

    async def _get_session(self) -> AsyncSession:
        return self.session_factory()

    # ------------------------------------------------------------------
    # Helpers de detalles persistidos (estadísticas / alineaciones)
    # ------------------------------------------------------------------
    @staticmethod
    def _details_dict(partido: Any) -> dict[str, Any]:
        raw = getattr(partido, "detalles_avanzados", None)
        return dict(raw) if isinstance(raw, dict) else {}

    @staticmethod
    def _match_dynamic(partido: Any) -> dict[str, Any]:
        return {
            "id_partido": getattr(partido, "id_partido", None),
            "estado": getattr(partido, "estado", None),
            "resultado_local": getattr(partido, "resultado_local", None),
            "resultado_visitante": getattr(partido, "resultado_visitante", None),
            "minuto_juego": getattr(partido, "minuto_juego", None),
        }

    async def _get_team_ids(
        self, session: AsyncSession, match_id: int
    ) -> tuple[int | None, int | None]:
        stmt = sql_select(Juega.tipo, Juega.id_equipo).where(Juega.id_partido == match_id)
        result = await session.execute(stmt)
        rows = result.all() if hasattr(result, "all") else []
        id_local: int | None = None
        id_visitante: int | None = None
        for row in rows or []:
            try:
                tipo = row[0]
                id_equipo = row[1]
            except (TypeError, IndexError, KeyError):
                continue
            if tipo == "local":
                id_local = id_equipo
            elif tipo == "visitante":
                id_visitante = id_equipo
        return id_local, id_visitante

    @staticmethod
    def _extract_stats(
        detalles: dict[str, Any], id_local: int, id_visitante: int
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        stats_map = detalles.get("estadisticas")
        if not isinstance(stats_map, dict):
            stats_map = {}
        raw_local = MatchDetailService._get_por_equipo(stats_map, id_local)
        raw_visitante = MatchDetailService._get_por_equipo(stats_map, id_visitante)
        local = normalize_team_stats(raw_local, default_possession=50.0)
        visitante = normalize_team_stats(raw_visitante, default_possession=50.0)
        return local, visitante

    @staticmethod
    def _serialize_details(
        detalles: dict[str, Any], id_local: int | None, id_visitante: int | None
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        estadisticas = [
            stat.model_dump(mode="json")
            for stat in MatchDetailService._map_estadisticas(detalles, id_local, id_visitante)
        ]
        alineaciones = {
            lado: lineup.model_dump(mode="json")
            for lado, lineup in MatchDetailService._map_alineaciones(
                detalles, id_local, id_visitante
            ).items()
        }
        return estadisticas, alineaciones

    async def _ensure_sim_match(
        self, session: AsyncSession, match_id: int
    ) -> Any:
        partido = await session.get(Partido, match_id)
        if not partido:
            raise ValueError(f"Partido {match_id} no encontrado")
        espn_id = str(getattr(partido, "espn_id", "") or "")
        if not espn_id.startswith("sim_"):
            raise ValueError(
                "Solo se pueden editar estadísticas/alineaciones de partidos demo "
                f"(espn_id 'sim_*'). Partido {match_id} tiene espn_id={espn_id or 'vacío'}."
            )
        return partido

    async def _stats_payload_for_match(
        self, session: AsyncSession, match_id: int
    ) -> dict[str, Any] | None:
        """Arma el payload de estadísticas persistido para WS/status."""
        partido = await session.get(Partido, match_id)
        if not partido:
            return None
        id_local, id_visitante = await self._get_team_ids(session, match_id)
        detalles = self._details_dict(partido)
        if id_local is not None and id_visitante is not None:
            stats_local, stats_visitante = self._extract_stats(detalles, id_local, id_visitante)
        else:
            stats_local = empty_team_stats()
            stats_visitante = empty_team_stats()
        estadisticas, _ = self._serialize_details(detalles, id_local, id_visitante)
        return {
            "estadisticas": estadisticas,
            "stats": {"local": stats_local, "visitante": stats_visitante},
            "match": self._match_dynamic(partido),
        }

    async def _apply_event_to_persisted_stats(
        self,
        session: AsyncSession,
        match_id: int,
        tipo: str,
        origen: str,
    ) -> bool:
        if tipo not in ("gol", "tarjeta_amarilla", "tarjeta_roja"):
            return False
        partido = await session.get(Partido, match_id)
        if not partido:
            return False
        espn_id = str(getattr(partido, "espn_id", "") or "")
        if not espn_id.startswith("sim_"):
            return False
        id_local, id_visitante = await self._get_team_ids(session, match_id)
        if id_local is None or id_visitante is None:
            return False
        detalles = self._details_dict(partido)
        stats_local, stats_visitante = self._extract_stats(detalles, id_local, id_visitante)
        changed = increment_stats_for_event(
            {"local": stats_local, "visitante": stats_visitante}, tipo, origen
        )
        if not changed:
            return False
        detalles["estadisticas"] = {
            str(id_local): stats_local,
            str(id_visitante): stats_visitante,
        }
        partido.detalles_avanzados = detalles
        await session.flush()
        return True

    async def _ensure_sim_details(self, session: AsyncSession, partido: Any) -> None:
        """Garantiza estadísticas iniciales y alineaciones en un partido demo."""
        id_local, id_visitante = await self._get_team_ids(session, partido.id_partido)
        if id_local is None or id_visitante is None:
            return
        detalles = self._details_dict(partido)
        changed = False
        if not isinstance(detalles.get("estadisticas"), dict):
            detalles["estadisticas"] = {
                str(id_local): empty_team_stats(50.0),
                str(id_visitante): empty_team_stats(50.0),
            }
            changed = True
        if not isinstance(detalles.get("formaciones"), dict):
            lineups = build_random_lineups()
            detalles["formaciones"] = {
                str(id_local): lineups["local"],
                str(id_visitante): lineups["visitante"],
            }
            changed = True
        if changed:
            partido.detalles_avanzados = detalles
            await session.flush()

    async def start(
        self, 
        match_id: Optional[int] = None, 
        auto_play: bool = True, 
        interval_seconds: float = 2.0
    ) -> SimulatorContext:
        """
        Inicia una simulación.
        Si match_id es None, crea un partido de demostración con espn_id 'sim_...'.
        """
        session = await self._get_session()
        
        try:
            if match_id is None:
                # Crear partido de demostración
                match_id = await self._create_demo_match(session)
            
            # Verificar que no sea un partido real de ESPN
            partido = await session.get(Partido, match_id)
            if not partido:
                raise ValueError(f"Partido {match_id} no encontrado")
            
            # Nunca iniciar simulador sobre un partido real de ESPN (espn_id real
            # sin prefijo 'sim_'). El simulador muta minuto/marcador en BD y
            # pisaría los datos reales que sincroniza sync_live_matches.
            if partido.espn_id and not partido.espn_id.startswith("sim_"):
                raise ValueError(
                    f"No se puede iniciar simulador sobre partido real de ESPN "
                    f"(espn_id={partido.espn_id}). Usá un partido de demo (espn_id 'sim_...')."
                )
            
            if partido.espn_id and partido.espn_id.startswith("sim_"):
                # Asegurar stats iniciales y alineaciones para partidos demo viejos
                await self._ensure_sim_details(session, partido)

            if partido.espn_id and partido.espn_id.startswith("sim_"):
                # Ya es simulación, verificar si hay una activa
                async with self._lock:
                    if match_id in self._simulations:
                        ctx = self._simulations[match_id]
                        if ctx.state == SimulatorState.RUNNING:
                            return ctx
            
            # Obtener estado actual del partido
            current_minute = partido.minuto_juego or 0
            goals_local = partido.resultado_local or 0
            goals_visitante = partido.resultado_visitante or 0
            
            # Contar eventos existentes
            stmt = sql_select(func.count(Evento.nro_evento)).where(Evento.id_partido == match_id)
            result = await session.execute(stmt)
            evento_counter = result.scalar_one() or 0
            
            # Contar tarjetas
            red_cards_local = await self._count_events(session, match_id, "tarjeta_roja", "local")
            red_cards_visitante = await self._count_events(session, match_id, "tarjeta_roja", "visitante")
            yellow_cards_local = await self._count_events(session, match_id, "tarjeta_amarilla", "local")
            yellow_cards_visitante = await self._count_events(session, match_id, "tarjeta_amarilla", "visitante")
            
            # Crear contexto
            config = SimulatorConfig(
                match_id=match_id,
                auto_play=auto_play,
                interval_seconds=interval_seconds,
                initial_minute=current_minute
            )
            
            ctx = SimulatorContext(
                config=config,
                state=SimulatorState.RUNNING if auto_play else SimulatorState.PAUSED,
                current_minute=current_minute,
                goals_local=goals_local,
                goals_visitante=goals_visitante,
                red_cards_local=red_cards_local,
                red_cards_visitante=red_cards_visitante,
                yellow_cards_local=yellow_cards_local,
                yellow_cards_visitante=yellow_cards_visitante,
                substitutions_local=0,
                substitutions_visitante=0,
                evento_counter=evento_counter
            )
            
            async with self._lock:
                self._simulations[match_id] = ctx
            
            # Actualizar estado del partido en BD
            await self._update_partido_state(
                session, match_id, "en_juego", current_minute, goals_local, goals_visitante
            )
            await session.commit()
            
            # Iniciar task automático si auto_play
            if auto_play:
                ctx.task = asyncio.create_task(self._run_auto_simulation(ctx))
            
            # Notificar inicio
            await self._notify_state_change(session, match_id)
            try:
                await broadcast_live_summary(session)
            except Exception:
                logger.exception("No se pudo emitir live_summary al iniciar simulación")
            
            return ctx
            
        finally:
            await session.close()

    async def _create_demo_match(self, session: AsyncSession) -> int:
        """Crea un partido de demostración con equipos genéricos."""
        import uuid
        
        # Verificar/crear equipos demo
        from app.models.team import Equipo
        from app.repositories.team import EquipoRepository
        
        equipo_repo = EquipoRepository(session)
        
        # Equipo local
        local_team = await equipo_repo.upsert_by_espn_id({
            "espn_id": "sim_local_demo",
            "nombre": "Local FC",
            "escudo_url": None,
            "pais": "Demo",
            "estadio": "Estadio Demo",
            "director_tecnico": "DT Local"
        })
        
        # Equipo visitante
        visitante_team = await equipo_repo.upsert_by_espn_id({
            "espn_id": "sim_visitante_demo",
            "nombre": "Visitante United",
            "escudo_url": None,
            "pais": "Demo",
            "estadio": None,
            "director_tecnico": "DT Visitante"
        })
        
        await session.flush()
        
        # Crear competición demo si no existe
        from app.models.competition import Competicion, Copa
        from app.repositories.competition import CompeticionRepository, CopaRepository
        
        comp_repo = CompeticionRepository(session)
        copa_repo = CopaRepository(session)
        
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "sim.demo",
            "nombre": "Copa Simulador",
            "temporada": 2026,
            "pais": "Demo",
            "logo_url": None,
        })
        await session.flush()
        
        await copa_repo.upsert(comp.id_competicion, existen_vueltas=False)
        await session.flush()
        
        # Crear partido
        sim_espn_id = f"sim_{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc)
        
        partido_repo = PartidoRepository(session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": sim_espn_id,
            "hora_inicio": now,
            "estado": "programado",
            "resultado_local": None,
            "resultado_visitante": None,
            "minuto_juego": 0,
        })
        await session.flush()
        
        # Relación juega
        juega_repo = JuegaRepository(session)
        await juega_repo.upsert(partido.id_partido, local_team.id_equipo, "local")
        await juega_repo.upsert(partido.id_partido, visitante_team.id_equipo, "visitante")
        
        # Generar alineaciones aleatorias y estadísticas iniciales persistentes
        lineups = build_random_lineups()
        partido.detalles_avanzados = {
            "estadisticas": {
                str(local_team.id_equipo): empty_team_stats(50.0),
                str(visitante_team.id_equipo): empty_team_stats(50.0),
            },
            "formaciones": {
                str(local_team.id_equipo): lineups["local"],
                str(visitante_team.id_equipo): lineups["visitante"],
            },
        }
        await session.flush()
        
        await session.commit()
        
        return partido.id_partido

    async def _count_events(
        self, 
        session: AsyncSession, 
        match_id: int, 
        tipo: str, 
        origen: str
    ) -> int:
        stmt = sql_select(func.count(Evento.nro_evento)).where(
            Evento.id_partido == match_id,
            Evento.tipo == tipo,
            Evento.origen == origen
        )
        result = await session.execute(stmt)
        return result.scalar_one() or 0

    async def _run_auto_simulation(self, ctx: SimulatorContext):
        """Ejecuta la simulación automática minuto a minuto."""
        try:
            while ctx.state == SimulatorState.RUNNING:
                await asyncio.sleep(ctx.config.interval_seconds)
                
                async with ctx._lock:
                    if ctx.state != SimulatorState.RUNNING:
                        break
                    
                    # Avanzar un minuto
                    await self._tick(ctx)
                    
        except asyncio.CancelledError:
            pass
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Error en simulación automática: {e}")

    async def tick(self, match_id: int, steps: int = 1) -> dict[str, Any]:
        """
        Avanza la simulación manualmente 'steps' minutos.
        Retorna eventos generados en este tick.
        """
        async with self._lock:
            ctx = self._simulations.get(match_id)
            if not ctx:
                raise ValueError(f"Simulación {match_id} no encontrada")
        
        all_events = []
        for _ in range(steps):
            async with ctx._lock:
                if ctx.current_minute >= self.FULLTIME_MINUTE:
                    break
                events = await self._tick(ctx)
                all_events.extend(events)
        
        return {
            "match_id": match_id,
            "minute": ctx.current_minute,
            "goals_local": ctx.goals_local,
            "goals_visitante": ctx.goals_visitante,
            "events": all_events,
            "state": ctx.state.value
        }

    async def _tick(self, ctx: SimulatorContext) -> list[dict[str, Any]]:
        """Ejecuta un minuto de simulación."""
        session = await self._get_session()
        
        try:
            ctx.current_minute += 1
            minute = ctx.current_minute
            events_this_minute = []
            
            # Obtener tasas Poisson actuales
            prob_engine = MotorProbabilistico(session)
            probs = await prob_engine.calculate_match_probabilities(ctx.config.match_id)
            
            if not probs:
                lambda_local = self.BASE_GOAL_RATE
                lambda_visitante = self.BASE_GOAL_RATE
            else:
                lambda_local = probs.lambda_local / 90.0  # por minuto
                lambda_visitante = probs.lambda_visitante / 90.0
            
            # Ajustar por tarjetas rojas
            lambda_local *= (1.0 - ctx.red_cards_local * 0.18) * (1.0 + ctx.red_cards_visitante * 0.15)
            lambda_visitante *= (1.0 - ctx.red_cards_visitante * 0.18) * (1.0 + ctx.red_cards_local * 0.15)
            
            # 1. Verificar eventos de minuto fijo
            if minute == self.HALFTIME_MINUTE:
                # Medio tiempo - solo notificar
                pass
            elif minute == self.FULLTIME_MINUTE:
                # Final del partido
                await self._finish_simulation(session, ctx)
                return events_this_minute
            
            # 2. Generar eventos aleatorios basados en tasas
            # Goles
            if random.random() < lambda_local:
                ctx.goals_local += 1
                events_this_minute.append(await self._create_event(
                    session, ctx, "gol", "local", minute,
                    f"Gol de Local FC (min {minute})"
                ))
            
            if random.random() < lambda_visitante:
                ctx.goals_visitante += 1
                events_this_minute.append(await self._create_event(
                    session, ctx, "gol", "visitante", minute,
                    f"Gol de Visitante United (min {minute})"
                ))
            
            # Tarjetas amarillas
            if random.random() < self.BASE_YELLOW_CARD_RATE:
                origen = "local" if random.random() < 0.5 else "visitante"
                if origen == "local":
                    ctx.yellow_cards_local += 1
                else:
                    ctx.yellow_cards_visitante += 1
                events_this_minute.append(await self._create_event(
                    session, ctx, "tarjeta_amarilla", origen, minute,
                    f"Tarjeta amarilla para {origen} (min {minute})"
                ))
            
            # Tarjetas rojas (muy raro)
            if random.random() < self.BASE_RED_CARD_RATE:
                origen = "local" if random.random() < 0.5 else "visitante"
                if origen == "local":
                    ctx.red_cards_local += 1
                else:
                    ctx.red_cards_visitante += 1
                events_this_minute.append(await self._create_event(
                    session, ctx, "tarjeta_roja", origen, minute,
                    f"Tarjeta roja para {origen} (min {minute})"
                ))
            
            # Cambios (solo en minutos típicos)
            if minute in self.SUBSTITUTION_MINUTES:
                if random.random() < self.BASE_SUBSTITUTION_RATE:
                    origen = "local" if random.random() < 0.5 else "visitante"
                    if origen == "local":
                        ctx.substitutions_local += 1
                    else:
                        ctx.substitutions_visitante += 1
                    events_this_minute.append(await self._create_event(
                        session, ctx, "cambio", origen, minute,
                        f"Cambio en {origen} (min {minute})"
                    ))
            
            # 3. Actualizar partido en BD
            await self._update_partido_state(
                session, ctx.config.match_id, "en_juego", minute, 
                ctx.goals_local, ctx.goals_visitante
            )

            stats_changed = any(
                ev.get("tipo") in ("gol", "tarjeta_amarilla", "tarjeta_roja")
                for ev in events_this_minute
            )
            stats_payload = (
                await self._stats_payload_for_match(session, ctx.config.match_id)
                if stats_changed
                else None
            )
            
            # 4. Recalcular y persistir probabilidades
            probs = await prob_engine.calculate_match_probabilities(ctx.config.match_id)
            if probs:
                await prob_engine.persist_probabilities(ctx.config.match_id, probs)

            await session.commit()
            
            if probs:
                await notify_probability_update(session, ctx.config.match_id, {
                    "prob_local": probs.prob_local,
                    "prob_empate": probs.prob_empate,
                    "prob_visitante": probs.prob_visitante,
                    "lambda_local": probs.lambda_local,
                    "lambda_visitante": probs.lambda_visitante,
                    "minute": minute
                })
            
            # 5. Notificar eventos por WebSocket
            for event in events_this_minute:
                await notify_match_event(session, ctx.config.match_id, event)

            if stats_payload:
                await notify_match_stats(
                    session,
                    ctx.config.match_id,
                    estadisticas=stats_payload["estadisticas"],
                    stats=stats_payload["stats"],
                    match_data=stats_payload["match"],
                )
            
            # Notificar actualización de partido
            await notify_match_update(session, ctx.config.match_id, {
                "id_partido": ctx.config.match_id,
                "estado": "en_juego",
                "resultado_local": ctx.goals_local,
                "resultado_visitante": ctx.goals_visitante,
                "minuto_juego": minute
            })
            
            return events_this_minute
            
        finally:
            await session.close()

    async def _create_event(
        self, 
        session: AsyncSession, 
        ctx: SimulatorContext,
        tipo: str, 
        origen: str, 
        minuto: int,
        descripcion: str
    ) -> dict[str, Any]:
        """Crea y persiste un evento."""
        ctx.evento_counter += 1
        
        # Generar clave determinista
        from app.integrations.espn.mapper import generate_event_key
        player_name = "Local FC" if origen == "local" else "Visitante United"
        espn_event_key = generate_event_key(minuto, tipo, origen, player_name)
        
        evento_repo = EventoRepository(session)
        evento = await evento_repo.upsert_by_event_key({
            "id_partido": ctx.config.match_id,
            "nro_evento": ctx.evento_counter,
            "espn_event_key": espn_event_key,
            "tipo": tipo,
            "descripcion": descripcion,
            "minuto": minuto,
            "origen": origen,
        })
        await session.flush()

        # Mantener estadísticas persistidas coherentes con el evento
        await self._apply_event_to_persisted_stats(
            session, ctx.config.match_id, tipo, origen
        )
        
        return {
            "nro_evento": evento.nro_evento,
            "espn_event_key": evento.espn_event_key,
            "tipo": evento.tipo,
            "descripcion": evento.descripcion,
            "minuto": evento.minuto,
            "origen": evento.origen,
            "fecha_registro": evento.fecha_registro.isoformat() if evento.fecha_registro else None
        }

    async def _finish_simulation(self, session: AsyncSession, ctx: SimulatorContext):
        """Finaliza la simulación."""
        ctx.state = SimulatorState.STOPPED
        
        await self._update_partido_state(
            session, ctx.config.match_id, "finalizado", 
            self.FULLTIME_MINUTE, ctx.goals_local, ctx.goals_visitante
        )
        
        # Probabilidades finales
        prob_engine = MotorProbabilistico(session)
        if probs := await prob_engine.calculate_match_probabilities(ctx.config.match_id):
            await prob_engine.persist_probabilities(ctx.config.match_id, probs)
            await notify_probability_update(session, ctx.config.match_id, {
                "prob_local": probs.prob_local,
                "prob_empate": probs.prob_empate,
                "prob_visitante": probs.prob_visitante,
                "final": True
            })
        
        await session.commit()
        
        # Notificar final
        await notify_match_update(session, ctx.config.match_id, {
            "id_partido": ctx.config.match_id,
            "estado": "finalizado",
            "resultado_local": ctx.goals_local,
            "resultado_visitante": ctx.goals_visitante,
            "minuto_juego": self.FULLTIME_MINUTE
        })
        
        await broadcast_live_summary(session)
        
        # Cancelar task automático
        if ctx.task and not ctx.task.done():
            ctx.task.cancel()
            try:
                await ctx.task
            except asyncio.CancelledError:
                pass

    async def _update_partido_state(
        self, 
        session: AsyncSession, 
        match_id: int, 
        estado: str,
        minuto: int,
        goals_local: int,
        goals_visitante: int
    ):
        """Actualiza estado del partido en BD."""
        partido_repo = PartidoRepository(session)
        await partido_repo.update(match_id, {
            "estado": estado,
            "minuto_juego": minuto,
            "resultado_local": goals_local,
            "resultado_visitante": goals_visitante,
        })
        await session.flush()

    async def _notify_state_change(self, session: AsyncSession, match_id: int):
        """Notifica cambio de estado por WebSocket."""
        partido = await session.get(Partido, match_id)
        if partido:
            await notify_match_update(session, match_id, {
                "id_partido": match_id,
                "estado": partido.estado,
                "resultado_local": partido.resultado_local,
                "resultado_visitante": partido.resultado_visitante,
                "minuto_juego": partido.minuto_juego
            })

    async def stop(self, match_id: int) -> dict[str, Any]:
        """Detiene una simulación (pausa)."""
        async with self._lock:
            ctx = self._simulations.get(match_id)
            if not ctx:
                raise ValueError(f"Simulación {match_id} no encontrada")
            
            if ctx.state == SimulatorState.RUNNING:
                ctx.state = SimulatorState.PAUSED
                if ctx.task and not ctx.task.done():
                    ctx.task.cancel()
                    try:
                        await ctx.task
                    except asyncio.CancelledError:
                        pass
        
        return {"match_id": match_id, "state": ctx.state.value, "minute": ctx.current_minute}

    async def reset(self, match_id: int) -> dict[str, Any]:
        """Reinicia una simulación desde cero."""
        async with self._lock:
            ctx = self._simulations.get(match_id)
            if not ctx:
                raise ValueError(f"Simulación {match_id} no encontrada")
            
            if ctx.task and not ctx.task.done():
                ctx.task.cancel()
                try:
                    await ctx.task
                except asyncio.CancelledError:
                    pass
            
            # Eliminar eventos de la simulación
            session = await self._get_session()
            try:
                # Eliminar eventos
                from sqlalchemy import delete
                await session.execute(
                    delete(Evento).where(Evento.id_partido == match_id)
                )
                # Resetear partido
                await self._update_partido_state(
                    session, match_id, "programado", 0, None, None
                )
                # Eliminar historial
                await session.execute(
                    delete(Historial).where(Historial.id_partido == match_id)
                )
                # Resetear estadísticas persistidas (conservar alineaciones)
                partido = await session.get(Partido, match_id)
                if partido is not None and str(getattr(partido, "espn_id", "") or "").startswith("sim_"):
                    id_local, id_visitante = await self._get_team_ids(session, match_id)
                    if id_local is not None and id_visitante is not None:
                        detalles = self._details_dict(partido)
                        detalles["estadisticas"] = {
                            str(id_local): empty_team_stats(50.0),
                            str(id_visitante): empty_team_stats(50.0),
                        }
                        partido.detalles_avanzados = detalles
                        await session.flush()
                await session.commit()

                await notify_match_update(
                    session,
                    match_id,
                    {
                        "id_partido": match_id,
                        "estado": "programado",
                        "resultado_local": None,
                        "resultado_visitante": None,
                        "minuto_juego": 0,
                    },
                )
            finally:
                await session.close()
            
            # Eliminar contexto
            del self._simulations[match_id]
            
            return {"match_id": match_id, "state": "reset"}

    async def _pause_auto_task(self, ctx: SimulatorContext) -> None:
        """Detiene la tarea auto-play (si existe) y deja la simulación en pausa."""
        if ctx.task and not ctx.task.done():
            ctx.task.cancel()
            try:
                await ctx.task
            except asyncio.CancelledError:
                pass
        if ctx.state == SimulatorState.RUNNING:
            ctx.state = SimulatorState.PAUSED

    async def _ensure_context(self, match_id: int) -> SimulatorContext:
        """Devuelve el contexto activo o lo inicializa en modo pausado."""
        async with self._lock:
            ctx = self._simulations.get(match_id)
        if ctx:
            return ctx
        return await self.start(match_id=match_id, auto_play=False, interval_seconds=2.0)

    async def inject_event(
        self,
        match_id: int,
        tipo: str,
        origen: str,
        minuto: Optional[int] = None,
    ) -> dict[str, Any]:
        """Inyecta un evento controlado (gol, amarilla o roja) en una simulación."""
        if tipo not in ("gol", "tarjeta_amarilla", "tarjeta_roja"):
            raise ValueError(f"Tipo de evento no soportado: {tipo}")
        if origen not in ("local", "visitante"):
            raise ValueError(f"Origen invalido: {origen}")

        ctx = await self._ensure_context(match_id)
        await self._pause_auto_task(ctx)

        session = await self._get_session()
        try:
            async with ctx._lock:
                from app.models.team import Equipo

                team_name = "Local FC" if origen == "local" else "Visitante United"
                juega_equipo_id = (
                    await session.execute(
                        sql_select(Juega.id_equipo).where(
                            Juega.id_partido == match_id,
                            Juega.tipo == origen,
                        )
                    )
                ).scalar_one_or_none()
                if juega_equipo_id is not None:
                    equipo = await session.get(Equipo, juega_equipo_id)
                    if equipo and equipo.nombre:
                        team_name = equipo.nombre

                minute = ctx.current_minute if ctx.current_minute > 0 else 1
                if minuto is not None:
                    minute = max(1, min(self.FULLTIME_MINUTE, minuto))
                minute = max(ctx.current_minute, minute)
                ctx.current_minute = minute

                if tipo == "gol":
                    if origen == "local":
                        ctx.goals_local += 1
                    else:
                        ctx.goals_visitante += 1
                elif tipo == "tarjeta_amarilla":
                    if origen == "local":
                        ctx.yellow_cards_local += 1
                    else:
                        ctx.yellow_cards_visitante += 1
                else:
                    if origen == "local":
                        ctx.red_cards_local += 1
                    else:
                        ctx.red_cards_visitante += 1

                labels = {
                    "gol": "Gol",
                    "tarjeta_amarilla": "Tarjeta amarilla",
                    "tarjeta_roja": "Tarjeta roja",
                }
                descripcion = f"{labels[tipo]} inyectado para {team_name} (min {minute})"
                event = await self._create_event(
                    session, ctx, tipo, origen, minute, descripcion
                )
                await self._update_partido_state(
                    session,
                    match_id,
                    "en_juego",
                    minute,
                    ctx.goals_local,
                    ctx.goals_visitante,
                )

                prob_engine = MotorProbabilistico(session)
                probs = await prob_engine.calculate_match_probabilities(match_id)
                if probs:
                    await prob_engine.persist_probabilities(match_id, probs)

                stats_payload = await self._stats_payload_for_match(session, match_id)
                await session.commit()

                if probs:
                    await notify_probability_update(
                        session,
                        match_id,
                        {
                            "prob_local": probs.prob_local,
                            "prob_empate": probs.prob_empate,
                            "prob_visitante": probs.prob_visitante,
                            "lambda_local": probs.lambda_local,
                            "lambda_visitante": probs.lambda_visitante,
                            "minute": minute,
                        },
                    )

                await notify_match_event(session, match_id, event)
                if stats_payload:
                    await notify_match_stats(
                        session,
                        match_id,
                        estadisticas=stats_payload["estadisticas"],
                        stats=stats_payload["stats"],
                        match_data=stats_payload["match"],
                    )
                await notify_match_update(
                    session,
                    match_id,
                    {
                        "id_partido": match_id,
                        "estado": "en_juego",
                        "resultado_local": ctx.goals_local,
                        "resultado_visitante": ctx.goals_visitante,
                        "minuto_juego": minute,
                    },
                )
                return {
                    "match_id": match_id,
                    "state": ctx.state.value,
                    "minute": ctx.current_minute,
                    "goals_local": ctx.goals_local,
                    "goals_visitante": ctx.goals_visitante,
                    "events": [event],
                }
        finally:
            await session.close()

    async def set_halftime(self, match_id: int) -> dict[str, Any]:
        """Fuerza el entretiempo de una simulación (minuto 45)."""
        ctx = await self._ensure_context(match_id)
        await self._pause_auto_task(ctx)
        session = await self._get_session()
        try:
            async with ctx._lock:
                ctx.current_minute = self.HALFTIME_MINUTE
                await self._update_partido_state(
                    session,
                    match_id,
                    "medio_tiempo",
                    self.HALFTIME_MINUTE,
                    ctx.goals_local,
                    ctx.goals_visitante,
                )
                prob_engine = MotorProbabilistico(session)
                if probs := await prob_engine.calculate_match_probabilities(match_id):
                    await prob_engine.persist_probabilities(match_id, probs)
                await session.commit()
                await notify_match_update(
                    session,
                    match_id,
                    {
                        "id_partido": match_id,
                        "estado": "medio_tiempo",
                        "resultado_local": ctx.goals_local,
                        "resultado_visitante": ctx.goals_visitante,
                        "minuto_juego": self.HALFTIME_MINUTE,
                    },
                )
                return {
                    "match_id": match_id,
                    "state": ctx.state.value,
                    "minute": ctx.current_minute,
                    "goals_local": ctx.goals_local,
                    "goals_visitante": ctx.goals_visitante,
                    "events": [],
                }
        finally:
            await session.close()

    async def finish(self, match_id: int) -> dict[str, Any]:
        """Finaliza forzosamente una simulación (minuto 90)."""
        ctx = await self._ensure_context(match_id)
        await self._pause_auto_task(ctx)
        session = await self._get_session()
        try:
            async with ctx._lock:
                ctx.current_minute = self.FULLTIME_MINUTE
                await self._finish_simulation(session, ctx)
                return {
                    "match_id": match_id,
                    "state": ctx.state.value,
                    "minute": ctx.current_minute,
                    "goals_local": ctx.goals_local,
                    "goals_visitante": ctx.goals_visitante,
                    "events": [],
                }
        finally:
            await session.close()

    async def update_stats(
        self,
        match_id: int,
        local: dict[str, Any] | None = None,
        visitante: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Actualiza estadísticas persistidas de un partido demo (`sim_*`)."""
        session = await self._get_session()
        try:
            partido = await self._ensure_sim_match(session, match_id)
            id_local, id_visitante = await self._get_team_ids(session, match_id)
            if id_local is None or id_visitante is None:
                raise ValueError("El partido demo no tiene equipos local/visitante")

            detalles = self._details_dict(partido)
            current_local, current_visitante = self._extract_stats(
                detalles, id_local, id_visitante
            )
            new_local, new_visitante = merge_and_validate_stats(
                current_local, current_visitante, local, visitante
            )
            detalles["estadisticas"] = {
                str(id_local): new_local,
                str(id_visitante): new_visitante,
            }
            partido.detalles_avanzados = detalles
            match_data = self._match_dynamic(partido)
            await session.flush()
            await session.commit()

            estadisticas, _ = self._serialize_details(detalles, id_local, id_visitante)
            stats = {"local": new_local, "visitante": new_visitante}
            await notify_match_stats(
                session,
                match_id,
                estadisticas=estadisticas,
                stats=stats,
                match_data=match_data,
            )
            return {
                "match_id": match_id,
                "stats": stats,
                "estadisticas": estadisticas,
            }
        finally:
            await session.close()

    async def generate_random_lineups(self, match_id: int) -> dict[str, Any]:
        """Genera y persiste alineaciones aleatorias para un partido demo (`sim_*`)."""
        session = await self._get_session()
        try:
            partido = await self._ensure_sim_match(session, match_id)
            id_local, id_visitante = await self._get_team_ids(session, match_id)
            if id_local is None or id_visitante is None:
                raise ValueError("El partido demo no tiene equipos local/visitante")

            lineups = build_random_lineups()
            detalles = self._details_dict(partido)
            detalles["formaciones"] = {
                str(id_local): lineups["local"],
                str(id_visitante): lineups["visitante"],
            }
            partido.detalles_avanzados = detalles
            match_data = self._match_dynamic(partido)
            await session.flush()
            await session.commit()

            _, alineaciones = self._serialize_details(detalles, id_local, id_visitante)
            await notify_match_lineups(
                session, match_id, alineaciones=alineaciones, match_data=match_data
            )
            return {
                "match_id": match_id,
                "alineaciones": alineaciones,
                "esquemas": {
                    "local": lineups["local"]["esquema"],
                    "visitante": lineups["visitante"]["esquema"],
                },
            }
        finally:
            await session.close()

    async def get_status(self, match_id: int) -> dict[str, Any]:
        """Obtiene estado actual de una simulación y sus detalles persistidos."""
        async with self._lock:
            ctx = self._simulations.get(match_id)
            ctx_snapshot: dict[str, Any] | None = None
            if ctx:
                ctx_snapshot = {
                    "match_id": match_id,
                    "exists": True,
                    "state": ctx.state.value,
                    "auto_play": ctx.config.auto_play,
                    "interval_seconds": ctx.config.interval_seconds,
                    "current_minute": ctx.current_minute,
                    "goals_local": ctx.goals_local,
                    "goals_visitante": ctx.goals_visitante,
                    "red_cards_local": ctx.red_cards_local,
                    "red_cards_visitante": ctx.red_cards_visitante,
                    "yellow_cards_local": ctx.yellow_cards_local,
                    "yellow_cards_visitante": ctx.yellow_cards_visitante,
                }

        session = await self._get_session()
        try:
            partido = await session.get(Partido, match_id)
            if not partido:
                return ctx_snapshot or {"match_id": match_id, "exists": False}

            if ctx_snapshot is not None:
                result = dict(ctx_snapshot)
            else:
                result = {
                    "match_id": match_id,
                    "exists": False,
                    "state": None,
                    "auto_play": False,
                    "interval_seconds": None,
                    "current_minute": getattr(partido, "minuto_juego", None),
                    "goals_local": getattr(partido, "resultado_local", None),
                    "goals_visitante": getattr(partido, "resultado_visitante", None),
                    "red_cards_local": 0,
                    "red_cards_visitante": 0,
                    "yellow_cards_local": 0,
                    "yellow_cards_visitante": 0,
                }

            id_local, id_visitante = await self._get_team_ids(session, match_id)
            detalles = self._details_dict(partido)
            estadisticas, alineaciones = self._serialize_details(
                detalles, id_local, id_visitante
            )
            result["estadisticas"] = estadisticas
            result["alineaciones"] = alineaciones
            if id_local is not None and id_visitante is not None:
                stats_local, stats_visitante = self._extract_stats(
                    detalles, id_local, id_visitante
                )
                result["stats"] = {
                    "local": stats_local,
                    "visitante": stats_visitante,
                }
            else:
                result["stats"] = {
                    "local": empty_team_stats(),
                    "visitante": empty_team_stats(),
                }

            # Eventos persistidos para que el estado no quede desactualizado.
            events_result = await session.execute(
                sql_select(Evento)
                .where(Evento.id_partido == match_id)
                .order_by(Evento.nro_evento)
            )
            events_rows = events_result.scalars().all() if hasattr(events_result, "scalars") else []
            result["events"] = [
                {
                    "nro_evento": ev.nro_evento,
                    "espn_event_key": ev.espn_event_key,
                    "tipo": ev.tipo,
                    "descripcion": ev.descripcion,
                    "minuto": ev.minuto,
                    "origen": ev.origen,
                    "fecha_registro": ev.fecha_registro.isoformat() if ev.fecha_registro else None,
                }
                for ev in list(events_rows or [])
                if hasattr(ev, "nro_evento")
            ]
            return result
        finally:
            await session.close()

    async def list_active_simulations(self) -> list[dict[str, Any]]:
        """Lista todas las simulaciones activas."""
        async with self._lock:
            return [
                {
                    "match_id": ctx.config.match_id,
                    "state": ctx.state.value,
                    "auto_play": ctx.config.auto_play,
                    "interval_seconds": ctx.config.interval_seconds,
                    "current_minute": ctx.current_minute,
                    "goals_local": ctx.goals_local,
                    "goals_visitante": ctx.goals_visitante,
                }
                for ctx in self._simulations.values()
            ]

    async def cleanup(self):
        """Limpia todas las simulaciones al apagar la app."""
        async with self._lock:
            for ctx in self._simulations.values():
                if ctx.task and not ctx.task.done():
                    ctx.task.cancel()
                    try:
                        await ctx.task
                    except asyncio.CancelledError:
                        pass
            self._simulations.clear()