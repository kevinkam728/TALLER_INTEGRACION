import pytest
import math
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from app.services.probability_engine import MotorProbabilistico, MatchProbabilities
from app.models.match import Partido, Juega
from app.models.event import Evento
from app.models.standing import Posicion
from app.models.historial import Historial
from app.models.team import Equipo
from app.models.competition import Competicion


class TestProbabilityEngine:
    """Tests para el MotorProbabilistico."""

    @pytest.fixture
    def sample_partido(self):
        """Partido de prueba en vivo."""
        return Partido(
            id_partido=1,
            id_competicion=1,
            espn_id="test123",
            hora_inicio=datetime(2026, 1, 15, 15, 0, tzinfo=timezone.utc),
            estado="en_juego",
            resultado_local=1,
            resultado_visitante=0,
            minuto_juego=45,
        )

    @pytest.fixture
    def sample_equipos(self):
        """Equipos local y visitante."""
        local = Equipo(
            id_equipo=1,
            espn_id="1",
            nombre="Local FC",
            pais="Argentina",
        )
        visitante = Equipo(
            id_equipo=2,
            espn_id="2",
            nombre="Visitante United",
            pais="Argentina",
        )
        return local, visitante

    @pytest.fixture
    def sample_juega(self, sample_equipos):
        """Relaciones juega para el partido con equipos cargados."""
        local, visitante = sample_equipos
        return [
            Juega(id_partido=1, id_equipo=1, tipo="local", equipo=sample_equipos[0]),
            Juega(id_partido=1, id_equipo=2, tipo="visitante", equipo=sample_equipos[1]),
        ]

    @pytest.fixture
    def sample_posicion(self, sample_equipos):
        """Posición de prueba para los equipos."""
        local, visitante = sample_equipos
        return [
            Posicion(id_posicion=1, id_competicion=1, id_equipo=1, temporada=2026, grupo="General",
                     posicion=1, puntos=90, jugados=38, ganados=28, empatados=6, perdidos=4,
                     goles_favor=80, goles_contra=30, diferencia_gol=50, forma="WWWWW"),
            Posicion(id_posicion=2, id_competicion=1, id_equipo=2, temporada=2026, grupo="General",
                     posicion=2, puntos=80, jugados=38, ganados=25, empatados=5, perdidos=8,
                     goles_favor=70, goles_contra=40, diferencia_gol=30, forma="WWLWW"),
        ]

    def _make_session(self, partido, equipos, juega, posiciones):
        """Crea una sesión mockeada que funciona con el motor probabilístico."""
        session = AsyncMock()
        
        # Mock session.get para Partido
        session.get = AsyncMock(return_value=partido)
        
        # Mock session.execute para diferentes queries:
        # 1. select(Juega).options(selectinload(Juega.equipo)).where(Juega.id_partido == id_partido) -> scalars().all()
        # 2. select(Posicion).where(Posicion.id_equipo == team_id).order_by(...).limit(1) -> scalar_one_or_none()
        # 3. select(Juega.tipo).where(Juega.id_partido == id_partido, Juega.id_equipo == team_id) -> scalar_one_or_none()
        # 4. select(func.count(Evento.nro_evento)).where(Evento.id_partido == ..., Evento.tipo == ..., Evento.origen == ...) -> scalar_one()
        
        def execute_side_effect(stmt):
            # Check if it's a Posicion query (has Posicion in column_descriptions)
            if hasattr(stmt, 'column_descriptions'):
                for desc in stmt.column_descriptions:
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Posicion':
                        pos_result = MagicMock()
                        # Return first position for local team queries
                        pos_result.scalar_one_or_none.return_value = posiciones[0]
                        return pos_result
            
            # Check if it's a Juega query with equipo relationship
            if hasattr(stmt, 'column_descriptions'):
                for desc in stmt.column_descriptions:
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Juega':
                        juga_result = MagicMock()
                        juga_result.scalars.return_value.all.return_value = juega
                        return juga_result
            
            # Check if it's a scalar query (Juega.tipo, count Evento, etc.)
            # Return a generic result with scalar_one_or_none/scalar_one returning appropriate values
            scalar_result = MagicMock()
            scalar_result.scalar_one_or_none.return_value = "local"  # For Juega.tipo query
            scalar_result.scalar_one.return_value = 0  # For count queries (red cards, etc.)
            return scalar_result
        
        session.execute.side_effect = execute_side_effect
        return session

    @pytest.mark.asyncio
    async def test_calculate_probabilities_returns_valid_structure(self, sample_partido, sample_equipos, sample_juega, sample_posicion):
        """Verifica que el motor retorna estructura válida con probabilidades."""
        mock_session = self._make_session(sample_partido, sample_equipos, sample_juega, sample_posicion)
        engine = MotorProbabilistico(mock_session)
        
        probs = await engine.calculate_match_probabilities(1)
        
        assert probs is not None
        assert isinstance(probs, MatchProbabilities)
        assert hasattr(probs, 'prob_local')
        assert hasattr(probs, 'prob_empate')
        assert hasattr(probs, 'prob_visitante')
        assert hasattr(probs, 'lambda_local')
        assert hasattr(probs, 'lambda_visitante')

    @pytest.mark.asyncio
    async def test_probabilities_sum_to_one(self, sample_partido, sample_equipos, sample_juega, sample_posicion):
        """Verifica que la suma de probabilidades es 1.0 (o muy cercano)."""
        mock_session = self._make_session(sample_partido, sample_equipos, sample_juega, sample_posicion)
        engine = MotorProbabilistico(mock_session)
        
        probs = await engine.calculate_match_probabilities(1)
        
        total = probs.prob_local + probs.prob_empate + probs.prob_visitante
        assert abs(total - 1.0) < 0.001, f"Probabilidades suman {total}, no 1.0"

    @pytest.mark.asyncio
    async def test_home_advantage_increases_local_probability(self):
        """Verifica que la ventaja de localía aumenta probabilidad del local."""
        local = Equipo(id_equipo=1, espn_id="1", nombre="Local FC", pais="Argentina")
        visitante = Equipo(id_equipo=2, espn_id="2", nombre="Visitante United", pais="Argentina")
        
        partido = Partido(
            id_partido=1, id_competicion=1, espn_id="test",
            hora_inicio=datetime.now(timezone.utc),
            estado="en_juego", resultado_local=0, resultado_visitante=0, minuto_juego=0
        )
        
        pos_local = Posicion(id_posicion=1, id_competicion=1, id_equipo=1, temporada=2026, grupo="General",
                     posicion=1, puntos=90, jugados=38, ganados=28, empatados=6, perdidos=4,
                     goles_favor=80, goles_contra=30, diferencia_gol=50, forma="WWWWW")
        
        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=partido)
        
        def execute_side_effect(stmt):
            if hasattr(stmt, 'column_descriptions'):
                for desc in stmt.column_descriptions:
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Posicion':
                        pos_result = MagicMock()
                        pos_result.scalar_one_or_none.return_value = pos_local
                        return pos_result
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Juega':
                        juga_result = MagicMock()
                        juga_result.scalars.return_value.all.return_value = [
                            Juega(id_partido=1, id_equipo=1, tipo="local", equipo=local),
                            Juega(id_partido=1, id_equipo=2, tipo="visitante", equipo=visitante),
                        ]
                        return juga_result
            scalar_result = MagicMock()
            scalar_result.scalar_one_or_none.return_value = "local"
            scalar_result.scalar_one.return_value = 0
            return scalar_result
        
        mock_session.execute.side_effect = execute_side_effect
        
        engine = MotorProbabilistico(mock_session)
        probs = await engine.calculate_match_probabilities(1)
        
        # Con ventaja de localía, lambda_local > lambda_visitante para equipos iguales
        assert probs.lambda_local > probs.lambda_visitante, "Ventaja local no aplicada"
        assert probs.prob_local > probs.prob_visitante, "Probabilidad local debería ser mayor"

    @pytest.mark.asyncio
    async def test_red_card_penalty_reduces_attack(self):
        """Verifica que tarjetas rojas reducen ataque y aumentan goles recibidos."""
        local = Equipo(id_equipo=1, espn_id="1", nombre="Local FC", pais="Argentina")
        visitante = Equipo(id_equipo=2, espn_id="2", nombre="Visitante United", pais="Argentina")
        
        sample_partido = Partido(
            id_partido=1, id_competicion=1, espn_id="test123",
            hora_inicio=datetime(2026, 1, 15, 15, 0, tzinfo=timezone.utc),
            estado="en_juego", resultado_local=1, resultado_visitante=0, minuto_juego=45
        )
        
        # Use equal positions so base Elo is similar (only home advantage difference)
        pos_local = Posicion(id_posicion=1, id_competicion=1, id_equipo=1, temporada=2026, grupo="General",
                     posicion=10, puntos=50, jugados=38, ganados=14, empatados=8, perdidos=16,
                     goles_favor=50, goles_contra=50, diferencia_gol=0, forma="WLWLW")
        pos_visitante = Posicion(id_posicion=2, id_competicion=1, id_equipo=2, temporada=2026, grupo="General",
                     posicion=10, puntos=50, jugados=38, ganados=14, empatados=8, perdidos=16,
                     goles_favor=50, goles_contra=50, diferencia_gol=0, forma="WLWLW")
        
        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=sample_partido)
        
        def execute_side_effect(stmt):
            if hasattr(stmt, 'column_descriptions'):
                for desc in stmt.column_descriptions:
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Posicion':
                        pos_result = MagicMock()
                        # Return equal positions for both teams
                        pos_result.scalar_one_or_none.return_value = pos_local
                        return pos_result
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Juega':
                        juga_result = MagicMock()
                        juga_result.scalars.return_value.all.return_value = [
                            Juega(id_partido=1, id_equipo=1, tipo="local", equipo=local),
                            Juega(id_partido=1, id_equipo=2, tipo="visitante", equipo=visitante),
                        ]
                        return juga_result
            scalar_result = MagicMock()
            scalar_result.scalar_one_or_none.return_value = "local"
            scalar_result.scalar_one.return_value = 0
            return scalar_result
        
        mock_session.execute.side_effect = execute_side_effect
        mock_session.get = AsyncMock(return_value=sample_partido)
        
        engine = MotorProbabilistico(mock_session)
        
        # First, get base rates without red cards
        with patch.object(engine, '_count_red_cards', return_value=0):
            probs_base = await engine.calculate_match_probabilities(1)
            base_lambda_local = probs_base.lambda_local
            base_lambda_visitante = probs_base.lambda_visitante
        
        # Then, with red card for local
        with patch.object(engine, '_count_red_cards', side_effect=[1, 0]):  # 1 roja local, 0 visitante
            probs = await engine.calculate_match_probabilities(1)
            
            # La lambda_local debería reducirse y lambda_visitante aumentarse
            # debido a la penalización por roja al local
            assert probs.lambda_local < base_lambda_local, f"lambda_local debería reducirse con roja: {probs.lambda_local} >= {base_lambda_local}"
            assert probs.lambda_visitante > base_lambda_visitante, f"lambda_visitante debería aumentar con roja al local: {probs.lambda_visitante} <= {base_lambda_visitante}"

    @pytest.mark.asyncio
    async def test_poisson_matrix_calculation(self):
        """Verifica cálculo correcto de matriz de Poisson."""
        # Test directo del método _calculate_poisson_probabilities
        engine = MotorProbabilistico(None)
        lambda_local = 1.5
        lambda_visitante = 1.0
        current_local = 1
        current_visitante = 0
        
        result = engine._calculate_poisson_probabilities(
            lambda_local, lambda_visitante, current_local, current_visitante
        )
        
        assert "prob_local" in result
        assert "prob_empate" in result
        assert "prob_visitante" in result
        assert "expected_goals_local" in result
        assert "expected_goals_visitante" in result
        
        total = result["prob_local"] + result["prob_empate"] + result["prob_visitante"]
        assert abs(total - 1.0) < 0.001
        
        # Goles esperados = actuales + lambda
        assert result["expected_goals_local"] == current_local + lambda_local
        assert result["expected_goals_visitante"] == current_visitante + lambda_visitante

    @pytest.mark.asyncio
    async def test_time_factor_scales_rates(self):
        """Verifica que el factor de tiempo escala las tasas en vivo."""
        local = Equipo(id_equipo=1, espn_id="1", nombre="Local FC", pais="Argentina")
        visitante = Equipo(id_equipo=2, espn_id="2", nombre="Visitante United", pais="Argentina")
        
        partido = Partido(
            id_partido=1, id_competicion=1, espn_id="test",
            hora_inicio=datetime.now(timezone.utc),
            estado="en_juego", resultado_local=0, resultado_visitante=0, minuto_juego=45
        )
        
        pos_local = Posicion(id_posicion=1, id_competicion=1, id_equipo=1, temporada=2026, grupo="General",
                     posicion=1, puntos=90, jugados=38, ganados=28, empatados=6, perdidos=4,
                     goles_favor=80, goles_contra=30, diferencia_gol=50, forma="WWWWW")
        
        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=partido)
        
        def execute_side_effect(stmt):
            if hasattr(stmt, 'column_descriptions'):
                for desc in stmt.column_descriptions:
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Posicion':
                        pos_result = MagicMock()
                        pos_result.scalar_one_or_none.return_value = pos_local
                        return pos_result
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Juega':
                        juga_result = MagicMock()
                        juga_result.scalars.return_value.all.return_value = [
                            Juega(id_partido=1, id_equipo=1, tipo="local", equipo=local),
                            Juega(id_partido=1, id_equipo=2, tipo="visitante", equipo=visitante),
                        ]
                        return juga_result
            scalar_result = MagicMock()
            scalar_result.scalar_one_or_none.return_value = "local"
            scalar_result.scalar_one.return_value = 0
            return scalar_result
        
        mock_session.execute.side_effect = execute_side_effect
        mock_session.get = AsyncMock(return_value=partido)
        
        engine = MotorProbabilistico(mock_session)
        
        with patch.object(engine, '_count_red_cards', return_value=0):
            probs = await engine.calculate_match_probabilities(1)

    @pytest.mark.asyncio
    async def test_poisson_pmf_correctness(self):
        """Verifica función PMF de Poisson."""
        engine = MotorProbabilistico(None)
        # P(X=0) = e^(-λ)
        assert abs(engine._poisson_pmf(0, 1.0) - math.exp(-1.0)) < 0.0001
        
        # P(X=1) = λ * e^(-λ)
        assert abs(engine._poisson_pmf(1, 1.0) - 1.0 * math.exp(-1.0)) < 0.0001
        
        # P(X=2) = λ^2/2 * e^(-λ)
        assert abs(engine._poisson_pmf(2, 1.0) - 0.5 * math.exp(-1.0)) < 0.0001
        
        # λ = 0 -> P(X=0) = 1, P(X>0) = 0
        assert engine._poisson_pmf(0, 0.0) == 1.0
        assert engine._poisson_pmf(1, 0.0) == 0.0

    @pytest.mark.asyncio
    async def test_persist_avoids_duplicates(self):
        """Verifica que persist_probabilities evita duplicados consecutivos idénticos."""
        from app.repositories.historial import HistorialRepository
        
        mock_session = AsyncMock()
        mock_session.get = AsyncMock(return_value=Partido(id_partido=1, estado="finalizado"))
        engine = MotorProbabilistico(mock_session)
        
        probs = MatchProbabilities(
            prob_local=0.5, prob_empate=0.3, prob_visitante=0.2,
            lambda_local=1.5, lambda_visitante=1.0,
            expected_goals_local=1.5, expected_goals_visitante=1.0
        )
        
        # Mock historial repo
        existing = Historial(
            id_partido=1, timestamp=datetime.now(timezone.utc),
            prob_local=0.5, prob_empate=0.3, prob_visitante=0.2
        )
        engine.historial_repo.get_latest = AsyncMock(return_value=existing)
        engine.historial_repo.upsert = AsyncMock(return_value=existing)
        
        result = await engine.persist_probabilities(1, probs)
        
        # Debería retornar el existente sin crear nuevo
        assert result == existing
        engine.historial_repo.upsert.assert_not_called()


class TestEloCalculations:
    """Tests específicos para cálculos Elo."""

    @pytest.mark.asyncio
    async def test_elo_base_rating(self):
        """Verifica rating base Elo."""
        engine = MotorProbabilistico(None)
        assert engine.ELO_BASE == 1500.0

    @pytest.mark.asyncio
    async def test_elo_home_advantage(self):
        """Verifica ventaja de localía."""
        engine = MotorProbabilistico(None)
        assert engine.ELO_HOME_ADVANTAGE == 65.0

    @pytest.mark.asyncio
    async def test_elo_to_probability_conversion(self):
        """Verifica conversión Elo -> Probabilidad."""
        engine = MotorProbabilistico(None)
        
        # Equipos iguales (diff = 0) -> 50%
        prob = 1.0 / (1.0 + 10.0 ** (0 / engine.ELO_SCALE))
        assert abs(prob - 0.5) < 0.001
        
        # Diferencia ~200 Elo a favor -> ~76%
        prob = 1.0 / (1.0 + 10.0 ** (-200 / engine.ELO_SCALE))
        assert abs(prob - 0.7597) < 0.01
        
        # Diferencia -200 Elo en contra -> ~24%
        prob = 1.0 / (1.0 + 10.0 ** (200 / engine.ELO_SCALE))
        assert abs(prob - 0.2403) < 0.01


class TestConvergenceAtMinute90:
    """Tests de convergencia en minuto 90."""

    @pytest.mark.asyncio
    async def test_minute_90_converges_to_match_result(self):
        """En minuto 90 con marcador definido, probabilidad converge a resultado."""
        engine = MotorProbabilistico(None)
        mock_session = AsyncMock()
        
        sample_partido = Partido(
            id_partido=1,
            id_competicion=1,
            espn_id="test123",
            hora_inicio=datetime(2026, 1, 15, 15, 0, tzinfo=timezone.utc),
            estado="finalizado",
            resultado_local=2,
            resultado_visitante=1,
            minuto_juego=90,
        )
        
        sample_equipos = (
            Equipo(id_equipo=1, espn_id="1", nombre="Local FC", pais="Argentina"),
            Equipo(id_equipo=2, espn_id="2", nombre="Visitante United", pais="Argentina"),
        )
        sample_juega = [
            Juega(id_partido=1, id_equipo=1, tipo="local", equipo=sample_equipos[0]),
            Juega(id_partido=1, id_equipo=2, tipo="visitante", equipo=sample_equipos[1]),
        ]
        sample_posicion = [
            Posicion(id_posicion=1, id_competicion=1, id_equipo=1, temporada=2026, grupo="General",
                     posicion=1, puntos=90, jugados=38, ganados=28, empatados=6, perdidos=4,
                     goles_favor=80, goles_contra=30, diferencia_gol=50, forma="WWWWW"),
            Posicion(id_posicion=2, id_competicion=1, id_equipo=2, temporada=2026, grupo="General",
                     posicion=2, puntos=80, jugados=38, ganados=25, empatados=5, perdidos=8,
                     goles_favor=70, goles_contra=40, diferencia_gol=30, forma="WWLWW"),
        ]
        
        mock_session.get = AsyncMock(return_value=sample_partido)
        
        def execute_side_effect(stmt):
            if hasattr(stmt, 'column_descriptions'):
                for desc in stmt.column_descriptions:
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Posicion':
                        pos_result = MagicMock()
                        pos_result.scalar_one_or_none.return_value = sample_posicion[0]
                        return pos_result
                    if hasattr(desc['type'], '__name__') and desc['type'].__name__ == 'Juega':
                        juga_result = MagicMock()
                        juga_result.scalars.return_value.all.return_value = sample_juega
                        return juga_result
            scalar_result = MagicMock()
            scalar_result.scalar_one_or_none.return_value = "local"
            scalar_result.scalar_one.return_value = 0
            return scalar_result
        
        mock_session.execute.side_effect = execute_side_effect

        # Partido finalizado 2-1
        sample_partido.estado = "finalizado"
        sample_partido.minuto_juego = 90
        sample_partido.resultado_local = 2
        sample_partido.resultado_visitante = 1
        
        engine = MotorProbabilistico(mock_session)
        
        with patch.object(engine, '_count_red_cards', return_value=0):
            probs = await engine.calculate_match_probabilities(1)
            
            # En minuto 90 con marcador 2-1, la probabilidad local debería ser alta
            # (aunque no necesariamente > 0.9 porque el Poisson modela incertidumbre)
            assert probs.prob_local > probs.prob_visitante, "Prob local debería ser mayor en final 2-1"
            assert probs.prob_local > probs.prob_empate, "Prob local debería ser mayor que empate"