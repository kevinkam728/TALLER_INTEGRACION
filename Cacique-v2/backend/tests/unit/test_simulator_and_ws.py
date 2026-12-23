import pytest
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from app.services.simulator_service import GestorSimulador, SimulatorState, SimulatorConfig
from app.services.simulator_details import ALLOWED_FORMATIONS, increment_stats_for_event
from app.models.match import Partido, Juega
from app.models.team import Equipo
from app.models.event import Evento
from app.models.historial import Historial
from app.core.ws_manager import ConnectionManager


@pytest.fixture
def mock_session():
    """Sesión mockeada básica con respuestas genéricas para todas las queries."""
    session = AsyncMock()
    session.get = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    return session


@pytest.fixture
def mock_session_factory(mock_session):
    """Factory de sesiones mockeadas.
    
    IMPORTANTE: _get_session() en GestorSimulador hace `return self.session_factory()` 
    (SIN await), así que el factory debe ser una función SÍNCRONA que retorne la sesión.
    """
    def factory():
        return mock_session
    return factory


@pytest.fixture
def simulator(mock_session_factory):
    return GestorSimulador(mock_session_factory)


def setup_start_mocks(mock_session, partido_id=1):
    """Configura todos los mocks necesarios para el método start()."""
    demo_partido = Partido(
        id_partido=partido_id, id_competicion=1, espn_id=f"sim_test{partido_id}",
        hora_inicio=datetime.now(timezone.utc), estado="programado", minuto_juego=0,
        resultado_local=0, resultado_visitante=0
    )
    
    # Mock session.get to return the partido
    mock_session.get = AsyncMock(return_value=demo_partido)
    
    # Mock session.execute to handle all queries in start():
    # 1. _create_demo_match queries (if match_id is None):
    #    - comp_repo.upsert_by_espn_slug -> scalar_one -> comp
    #    - equipo_repo.upsert_by_espn_id (local) -> scalar_one -> local_team
    #    - equipo_repo.upsert_by_espn_id (visitante) -> scalar_one -> visitante_team
    #    - copa_repo.upsert -> scalar_one -> None
    #    - partido_repo.upsert_by_espn_id -> scalar_one -> partido
    #    - juega_repo.upsert (local) -> scalar_one -> None
    #    - juega_repo.upsert (visitante) -> scalar_one -> None
    # 2. After _create_demo_match (or if match_id provided):
    #    - session.get(Partido, match_id) -> partido (already mocked above)
    #    - count eventos: select(func.count(Evento.nro_evento)).where(...) -> scalar_one -> 0
    #    - _count_events (4 calls): red_local, red_visitante, yellow_local, yellow_visitante -> scalar_one -> 0
    #    - _update_partido_state -> partido_repo.update -> execute
    #    - _notify_state_change -> session.get(Partido, match_id) -> partido
    
    comp_mock = MagicMock()
    comp_mock.id_competicion = 1
    
    local_team_mock = MagicMock()
    local_team_mock.id_equipo = 1
    visitante_team_mock = MagicMock()
    visitante_team_mock.id_equipo = 2
    
    # Create a side_effect that handles many calls
    execute_calls = []
    
    # For _create_demo_match (7 calls)
    for _ in range(7):
        execute_calls.append(MagicMock(scalar_one=MagicMock(return_value=comp_mock)))
    
    # For count eventos + 4 _count_events calls (5 calls)
    for _ in range(5):
        execute_calls.append(MagicMock(scalar_one=MagicMock(return_value=0)))
    
    # For _update_partido_state and any other updates (2 calls)
    for _ in range(2):
        execute_calls.append(MagicMock(scalar_one=MagicMock(return_value=None)))
    
    # Add a catch-all for any additional calls
    for _ in range(12):
        execute_calls.append(MagicMock(scalar_one=MagicMock(return_value=0)))
    
    mock_session.execute = AsyncMock(side_effect=execute_calls)
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.close = AsyncMock()
    
    return demo_partido


class TestSimulator:
    """Tests para el GestorSimulador."""

    @pytest.mark.asyncio
    async def test_start_creates_demo_match_if_no_id(self, simulator, mock_session):
        """Verifica que start() crea partido demo si no se pasa match_id."""
        demo_partido = setup_start_mocks(mock_session)
        
        ctx = await simulator.start(match_id=None, auto_play=False)
        
        assert ctx is not None
        assert ctx.config.match_id is not None
        assert ctx.state == SimulatorState.PAUSED  # auto_play=False

    @pytest.mark.asyncio
    async def test_start_auto_play_starts_background_task(self, simulator, mock_session):
        """Verifica que auto_play=True inicia task en background."""
        demo_partido = setup_start_mocks(mock_session)
        
        ctx = await simulator.start(match_id=None, auto_play=True, interval_seconds=0.01)
        
        assert ctx.state == SimulatorState.RUNNING
        assert ctx.task is not None
        assert not ctx.task.done()
        
        # Cleanup
        ctx.task.cancel()
        try:
            await ctx.task
        except asyncio.CancelledError:
            pass

    @pytest.mark.asyncio
    async def test_tick_advances_minute_and_generates_events(self, simulator, mock_session):
        """Verifica que tick() avanza minuto y genera eventos."""
        with patch.object(simulator, '_get_session', return_value=mock_session):
            # Setup partido existente (demo/sim para pruebas del simulador)
            partido = Partido(
                id_partido=1, id_competicion=1, espn_id="sim_test123",
                hora_inicio=datetime.now(timezone.utc),
                estado="en_juego", resultado_local=0, resultado_visitante=0, minuto_juego=0
            )
            mock_session.get.return_value = partido
            mock_session.execute.return_value = MagicMock(
                scalar_one=MagicMock(return_value=0)  # count eventos
            )
            mock_session.flush = AsyncMock()
            mock_session.commit = AsyncMock()
            
            # Mock probability engine
            with patch('app.services.simulator_service.MotorProbabilistico') as mock_engine_class:
                mock_engine = AsyncMock()
                mock_engine.calculate_match_probabilities = AsyncMock(return_value=MagicMock(
                    prob_local=0.5, prob_empate=0.3, prob_visitante=0.2,
                    lambda_local=1.5, lambda_visitante=1.0
                ))
                mock_engine.persist_probabilities = AsyncMock(return_value=MagicMock())
                mock_engine_class.return_value = mock_engine
                
                ctx = await simulator.start(match_id=1, auto_play=False)
                
                # Ejecutar tick manual
                result = await simulator.tick(1, steps=1)
                
                assert result["match_id"] == 1
                assert result["minute"] == 1
                assert "events" in result

    @pytest.mark.asyncio
    async def test_tick_respects_max_minutes(self, simulator, mock_session):
        """Verifica que tick no avanza más allá del minuto 90."""
        with patch.object(simulator, '_get_session', return_value=mock_session):
            partido = Partido(
                id_partido=1, id_competicion=1, espn_id="sim_test",
                hora_inicio=datetime.now(timezone.utc),
                estado="en_juego", resultado_local=1, resultado_visitante=1, minuto_juego=89
            )
            mock_session.get.return_value = partido
            mock_session.execute.return_value = MagicMock(scalar_one=MagicMock(return_value=0))
            mock_session.flush = AsyncMock()
            mock_session.commit = AsyncMock()
            
            with patch('app.services.simulator_service.MotorProbabilistico') as mock_engine_class:
                mock_engine = AsyncMock()
                mock_engine.calculate_match_probabilities = AsyncMock(return_value=MagicMock(
                    prob_local=0.4, prob_empate=0.3, prob_visitante=0.3,
                    lambda_local=1.0, lambda_visitante=1.0
                ))
                mock_engine.persist_probabilities = AsyncMock(return_value=MagicMock())
                mock_engine_class.return_value = mock_engine
                
                ctx = await simulator.start(match_id=1, auto_play=False)
                
                # Primer tick: minuto 90
                result1 = await simulator.tick(1, steps=1)
                assert result1["minute"] == 90
                
                # Segundo tick: no debería avanzar más
                result2 = await simulator.tick(1, steps=1)
                assert result2["minute"] == 90

    @pytest.mark.asyncio
    async def test_stop_pauses_simulation(self, simulator, mock_session):
        """Verifica que stop() pausa la simulación."""
        with patch.object(simulator, '_get_session', return_value=mock_session):
            demo_partido = setup_start_mocks(mock_session)
            
            ctx = await simulator.start(match_id=None, auto_play=True, interval_seconds=0.01)
            assert ctx.state == SimulatorState.RUNNING
            
            result = await simulator.stop(ctx.config.match_id)
            
            assert result["state"] == SimulatorState.PAUSED.value
            assert ctx.state == SimulatorState.PAUSED

    @pytest.mark.asyncio
    async def test_reset_clears_simulation(self, simulator, mock_session):
        """Verifica que reset() limpia la simulación."""
        with patch.object(simulator, '_get_session', return_value=mock_session):
            demo_partido = setup_start_mocks(mock_session)
            
            ctx = await simulator.start(match_id=None, auto_play=False)
            match_id = ctx.config.match_id
            
            # Mock the session for reset() - it creates its own session
            reset_session = AsyncMock()
            reset_session.execute = AsyncMock()
            reset_session.commit = AsyncMock()
            reset_session.close = AsyncMock()
            
            with patch.object(simulator, '_get_session', return_value=reset_session):
                result = await simulator.reset(match_id)
            
            assert result["state"] == "reset"
            assert match_id not in simulator._simulations

    @pytest.mark.asyncio
    async def test_get_status_returns_correct_info(self, simulator, mock_session):
        """Verifica que get_status() retorna información correcta."""
        with patch.object(simulator, '_get_session', return_value=mock_session):
            demo_partido = setup_start_mocks(mock_session)
            
            ctx = await simulator.start(match_id=None, auto_play=True, interval_seconds=2.0)
            match_id = ctx.config.match_id
            
            status = await simulator.get_status(match_id)
            
            assert status["exists"] is True
            assert status["match_id"] == match_id
            assert status["state"] == SimulatorState.RUNNING.value
            assert status["auto_play"] is True
            assert status["interval_seconds"] == 2.0

    @pytest.mark.asyncio
    async def test_list_active_simulations(self, simulator, mock_session):
        """Verifica list_active_simulations()."""
        with patch.object(simulator, '_get_session', return_value=mock_session):
            # First simulation
            demo_partido1 = setup_start_mocks(mock_session, partido_id=1)
            ctx1 = await simulator.start(match_id=None, auto_play=True)
            
            # Second simulation - need to reset mock for second call
            demo_partido2 = setup_start_mocks(mock_session, partido_id=2)
            ctx2 = await simulator.start(match_id=None, auto_play=False)
            
            simulations = await simulator.list_active_simulations()
            
            assert len(simulations) == 2
            match_ids = {s["match_id"] for s in simulations}
            assert ctx1.config.match_id in match_ids
            assert ctx2.config.match_id in match_ids


class TestConnectionManager:
    """Tests para el ConnectionManager de WebSocket."""

    @pytest.fixture
    def manager(self):
        return ConnectionManager()

    @pytest.fixture
    def mock_websocket(self):
        ws = AsyncMock()
        ws.accept = AsyncMock()
        ws.send_json = AsyncMock()
        ws.receive_text = AsyncMock()
        return ws

    @pytest.mark.asyncio
    async def test_connect_and_subscribe(self, manager, mock_websocket):
        """Verifica conexión y suscripción a canales."""
        channels = ["match:1", "live:all"]
        info = await manager.connect(mock_websocket, channels)
        
        assert info.websocket == mock_websocket
        assert info.subscribed_channels == set(channels)
        mock_websocket.accept.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnect_cleans_up(self, manager, mock_websocket):
        """Verifica que disconnect limpia suscripciones."""
        await manager.connect(mock_websocket, ["match:1"])
        assert manager.get_total_connections() == 1
        
        await manager.disconnect(mock_websocket)
        
        assert manager.get_total_connections() == 0
        assert manager.get_channel_subscribers("match:1") == 0

    @pytest.mark.asyncio
    async def test_broadcast_to_channel(self, manager, mock_websocket):
        """Verifica broadcast a canal."""
        await manager.connect(mock_websocket, ["match:1"])
        
        message = {"type": "test", "data": "hello"}
        await manager.broadcast("match:1", message)
        
        mock_websocket.send_json.assert_called_once_with(message)

    @pytest.mark.asyncio
    async def test_broadcast_excludes_sender(self, manager, mock_websocket):
        """Verifica que broadcast puede excluir al emisor."""
        ws2 = AsyncMock()
        ws2.accept = AsyncMock()
        ws2.send_json = AsyncMock()
        
        await manager.connect(mock_websocket, ["match:1"])
        await manager.connect(ws2, ["match:1"])
        
        await manager.broadcast("match:1", {"type": "test"}, exclude=mock_websocket)
        
        mock_websocket.send_json.assert_not_called()
        ws2.send_json.assert_called_once()

    @pytest.mark.asyncio
    async def test_send_personal(self, manager, mock_websocket):
        """Verifica envío personal."""
        await manager.connect(mock_websocket)
        
        await manager.send_personal(mock_websocket, {"type": "personal"})
        
        mock_websocket.send_json.assert_called_with({"type": "personal"})

    @pytest.mark.asyncio
    async def test_subscribe_unsubscribe(self, manager, mock_websocket):
        """Verifica suscripción/desuscripción dinámica."""
        await manager.connect(mock_websocket, ["match:1"])
        
        # Suscribir a nuevo canal
        await manager.subscribe(mock_websocket, "match:2")
        assert "match:2" in manager._connections[mock_websocket].subscribed_channels
        
        # Desuscribir
        await manager.unsubscribe(mock_websocket, "match:1")
        assert "match:1" not in manager._connections[mock_websocket].subscribed_channels
        assert manager.get_channel_subscribers("match:1") == 0


class TestWebSocketMessages:
    """Tests para estructura de mensajes WebSocket."""

    @pytest.mark.asyncio
    async def test_snapshot_message_structure(self):
        """Verifica estructura de mensaje snapshot."""
        from app.core.ws_manager import create_snapshot_message
        
        msg = create_snapshot_message(
            match_data={"id_partido": 1, "estado": "en_juego"},
            probabilities={"prob_local": 0.5},
            events=[{"tipo": "gol"}]
        )
        
        assert msg["type"] == "snapshot"
        assert "timestamp" in msg
        assert msg["match"]["id_partido"] == 1
        assert msg["probabilities"]["prob_local"] == 0.5
        assert len(msg["events"]) == 1

    @pytest.mark.asyncio
    async def test_match_update_message_structure(self):
        """Verifica estructura de mensaje match_update."""
        from app.core.ws_manager import create_match_update_message
        
        msg = create_match_update_message({
            "id_partido": 1, "estado": "en_juego", "resultado_local": 1
        })
        
        assert msg["type"] == "match_update"
        assert msg["match"]["estado"] == "en_juego"

    @pytest.mark.asyncio
    async def test_match_event_message_structure(self):
        """Verifica estructura de mensaje match_event."""
        from app.core.ws_manager import create_match_event_message
        
        msg = create_match_event_message({
            "nro_evento": 1, "tipo": "gol", "minuto": 45
        })
        
        assert msg["type"] == "match_event"
        assert msg["event"]["tipo"] == "gol"

    @pytest.mark.asyncio
    async def test_probability_update_message_structure(self):
        """Verifica estructura de mensaje probability_update."""
        from app.core.ws_manager import create_probability_update_message
        
        msg = create_probability_update_message({
            "prob_local": 0.6, "prob_empate": 0.2, "prob_visitante": 0.2
        })
        
        assert msg["type"] == "probability_update"
        assert msg["probabilities"]["prob_local"] == 0.6
# ---------------------------------------------------------------------------
# Tests de estadísticas y alineaciones persistidas del simulador
# ---------------------------------------------------------------------------


class FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def scalar_one_or_none(self):
        if not self._rows:
            return None
        row = self._rows[0]
        if isinstance(row, tuple):
            return row[-1]
        return row


class FakeSession:
    """Sesión mínima en memoria para probar persistencia sin BD real."""

    def __init__(self, partido, team_rows=None, events=None):
        self.partido = partido
        self.team_rows = list(team_rows or [])
        self.events = list(events or [])
        self.committed = False

    async def get(self, model, obj_id):
        if model is Partido:
            if self.partido is not None and self.partido.id_partido == obj_id:
                return self.partido
            return None
        return None

    async def execute(self, stmt):
        text = str(stmt).lower()
        if "juega" in text:
            return FakeResult(self.team_rows)
        if "evento" in text:
            return FakeResult(self.events)
        return FakeResult([])

    async def flush(self):
        return None

    async def commit(self):
        self.committed = True

    async def close(self):
        return None


def _fake_partido(match_id=1, espn_id="sim_demo123", detalles=None):
    return Partido(
        id_partido=match_id,
        id_competicion=1,
        espn_id=espn_id,
        hora_inicio=datetime.now(timezone.utc),
        estado="programado",
        resultado_local=0,
        resultado_visitante=0,
        minuto_juego=0,
        detalles_avanzados=detalles,
    )


class TestSimulatorStatsAndLineups:
    @pytest.mark.asyncio
    async def test_update_stats_persists_precision_and_possession(self):
        partido = _fake_partido()
        session = FakeSession(
            partido,
            team_rows=[("local", 10), ("visitante", 20)],
        )
        simulator = GestorSimulador(lambda: session)

        with patch(
            "app.services.simulator_service.notify_match_stats",
            new=AsyncMock(),
        ) as notify:
            result = await simulator.update_stats(
                1,
                local={
                    "posesion": 60.5,
                    "remates_totales": 10,
                    "remates_al_arco": 4,
                    "pases": 400,
                    "pases_precisos": 350,
                },
                visitante={"posesion": 39.5, "pases": 300, "pases_precisos": 240},
            )

        assert session.committed is True
        stats = partido.detalles_avanzados["estadisticas"]
        assert stats["10"]["posesion"] == 60.5
        assert stats["20"]["posesion"] == 39.5
        assert stats["10"]["precision_pases"] == 87.5
        assert stats["20"]["precision_pases"] == 80.0
        assert result["stats"]["local"]["pases_precisos"] == 350

        precision_dto = next(
            item for item in result["estadisticas"] if item["nombre"] == "Precisión de pases"
        )
        assert precision_dto["valor_local"] == 87.5
        assert precision_dto["valor_local_display"] == "87.5%"
        assert precision_dto["valor_visitante_display"] == "80.0%"
        notify.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_update_stats_autocompletes_visitor_possession_and_zero_passes(self):
        partido = _fake_partido()
        session = FakeSession(partido, team_rows=[("local", 10), ("visitante", 20)])
        simulator = GestorSimulador(lambda: session)

        result = await simulator.update_stats(1, local={"posesion": 63.2})

        stats = result["stats"]
        assert stats["local"]["posesion"] == 63.2
        assert stats["visitante"]["posesion"] == 36.8
        assert stats["local"]["precision_pases"] == 0.0
        # Una actualización parcial conserva el valor enviado y el resto en cero
        assert stats["local"]["pases"] == 0

    @pytest.mark.asyncio
    async def test_update_stats_rejects_incoherent_values(self):
        partido = _fake_partido()
        session = FakeSession(partido, team_rows=[("local", 10), ("visitante", 20)])
        simulator = GestorSimulador(lambda: session)

        with pytest.raises(ValueError, match="posesión"):
            await simulator.update_stats(
                1, local={"posesion": 70.0}, visitante={"posesion": 20.0}
            )

        with pytest.raises(ValueError, match="Tiros al arco"):
            await simulator.update_stats(
                1,
                local={"remates_totales": 2, "remates_al_arco": 3},
            )

        with pytest.raises(ValueError, match="Pases precisos"):
            await simulator.update_stats(
                1,
                local={"pases": 10, "pases_precisos": 11},
            )

        with pytest.raises(ValueError, match="negativo"):
            await simulator.update_stats(1, local={"faltas": -1})

    @pytest.mark.asyncio
    async def test_rejects_real_espn_match_in_stats_and_lineups(self):
        partido = _fake_partido(match_id=5, espn_id="espn_real_123")
        session = FakeSession(partido, team_rows=[("local", 10), ("visitante", 20)])
        simulator = GestorSimulador(lambda: session)

        with pytest.raises(ValueError, match="sim_"):
            await simulator.update_stats(5, local={"posesion": 50.0})
        with pytest.raises(ValueError, match="sim_"):
            await simulator.generate_random_lineups(5)

    @pytest.mark.asyncio
    async def test_routes_map_real_match_rejection_to_4xx(self):
        from fastapi import HTTPException

        from app.api.routes import simulator as simulator_routes

        with patch.object(
            simulator_routes.simulator,
            "update_stats",
            new=AsyncMock(side_effect=ValueError("Solo partidos demo sim_*")),
        ):
            with pytest.raises(HTTPException) as exc_stats:
                await simulator_routes.update_simulation_stats(
                    99,
                    simulator_routes.SimulatorStatsUpdateRequest(
                        local=simulator_routes.TeamStatsUpdateDTO(posesion=50.0)
                    ),
                )
        assert 400 <= exc_stats.value.status_code < 500

        with patch.object(
            simulator_routes.simulator,
            "generate_random_lineups",
            new=AsyncMock(side_effect=ValueError("Solo partidos demo sim_*")),
        ):
            with pytest.raises(HTTPException) as exc_lineups:
                await simulator_routes.generate_random_simulator_lineups(99)
        assert 400 <= exc_lineups.value.status_code < 500

    @pytest.mark.asyncio
    async def test_generate_random_lineups_persists_valid_squads(self):
        partido = _fake_partido()
        session = FakeSession(partido, team_rows=[("local", 10), ("visitante", 20)])
        simulator = GestorSimulador(lambda: session)

        with patch(
            "app.services.simulator_service.notify_match_lineups",
            new=AsyncMock(),
        ) as notify:
            result = await simulator.generate_random_lineups(1)

        formaciones = partido.detalles_avanzados["formaciones"]
        assert set(formaciones.keys()) == {"10", "20"}
        for side, key in (("local", "10"), ("visitante", "20")):
            lineup = formaciones[key]
            assert lineup["esquema"] in ALLOWED_FORMATIONS
            assert len(lineup["titulares"]) == 11
            assert len(lineup["suplentes"]) >= 5
            assert sum(1 for p in lineup["titulares"] if p["posicion"] == "Portero") == 1
            assert sum(1 for p in lineup["titulares"] if p["posicion"] == "Defensa") == 4
            dorsales = [p["dorsal"] for p in lineup["titulares"] + lineup["suplentes"]]
            assert len(dorsales) == len(set(dorsales))
            nombres = [p["nombre"] for p in lineup["titulares"] + lineup["suplentes"]]
            assert len(nombres) == len(set(nombres))
            dto_side = result["alineaciones"][side]
            assert dto_side["esquema"] == lineup["esquema"]
            assert len(dto_side["titulares"]) == 11
        notify.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_ensure_sim_details_auto_generates_lineups_and_stats(self):
        partido = _fake_partido(detalles=None)
        session = FakeSession(partido, team_rows=[("local", 10), ("visitante", 20)])
        simulator = GestorSimulador(lambda: session)

        await simulator._ensure_sim_details(session, partido)

        detalles = partido.detalles_avanzados
        assert set(detalles["formaciones"].keys()) == {"10", "20"}
        assert len(detalles["formaciones"]["10"]["titulares"]) == 11
        assert detalles["estadisticas"]["10"]["posesion"] == 50.0
        assert detalles["estadisticas"]["20"]["posesion"] == 50.0

    @pytest.mark.asyncio
    async def test_event_increments_persisted_stats_coherently(self):
        partido = _fake_partido(
            detalles={
                "estadisticas": {
                    "10": {"posesion": 55, "faltas": 1, "tarjetas_amarillas": 0},
                    "20": {"posesion": 45, "faltas": 0, "tarjetas_rojas": 0},
                }
            }
        )
        session = FakeSession(partido, team_rows=[("local", 10), ("visitante", 20)])
        simulator = GestorSimulador(lambda: session)

        await simulator._apply_event_to_persisted_stats(session, 1, "tarjeta_amarilla", "local")
        await simulator._apply_event_to_persisted_stats(session, 1, "tarjeta_roja", "visitante")
        await simulator._apply_event_to_persisted_stats(session, 1, "gol", "local")

        stats = partido.detalles_avanzados["estadisticas"]
        assert stats["10"]["tarjetas_amarillas"] == 1
        assert stats["10"]["faltas"] == 2
        assert stats["20"]["tarjetas_rojas"] == 1
        assert stats["10"]["remates_totales"] == 1
        assert stats["10"]["remates_al_arco"] == 1

        # Helper puro: un gol no rompe la coherencia tiros al arco <= tiros totales
        raw = {"local": {"remates_totales": 1, "remates_al_arco": 1, "pases": 10, "pases_precisos": 5}}
        increment_stats_for_event(raw, "gol", "local")
        assert raw["local"]["remates_totales"] == 2
        assert raw["local"]["remates_al_arco"] == 2
        assert raw["local"]["precision_pases"] == 50.0

    @pytest.mark.asyncio
    async def test_get_status_includes_persisted_stats_lineups_and_events(self):
        evento = Evento(
            id_partido=1,
            nro_evento=1,
            espn_event_key="k1",
            tipo="gol",
            descripcion="Gol local",
            minuto=12,
            origen="local",
            fecha_registro=datetime.now(timezone.utc),
        )
        lineups = {
            "10": {"esquema": "4-3-3", "titulares": [], "suplentes": []},
            "20": {"esquema": "4-4-2", "titulares": [], "suplentes": []},
        }
        partido = _fake_partido(
            detalles={
                "estadisticas": {
                    "10": {"posesion": 50, "pases": 100, "pases_precisos": 80},
                    "20": {"posesion": 50},
                },
                "formaciones": lineups,
            }
        )
        session = FakeSession(
            partido,
            team_rows=[("local", 10), ("visitante", 20)],
            events=[evento],
        )
        simulator = GestorSimulador(lambda: session)

        status = await simulator.get_status(1)

        assert status["match_id"] == 1
        assert any(item["nombre"] == "Precisión de pases" for item in status["estadisticas"])
        assert status["alineaciones"]["local"]["esquema"] == "4-3-3"
        assert status["events"][0]["tipo"] == "gol"
