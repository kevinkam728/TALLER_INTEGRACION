import math
from datetime import datetime, timezone
from typing import Any
from dataclasses import dataclass

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.match import Partido
from app.models.event import Evento
from app.models.standing import Posicion
from app.models.historial import Historial
from app.repositories.historial import HistorialRepository
from app.repositories.match import PartidoRepository
from app.repositories.event import EventoRepository
from app.repositories.standing import PosicionRepository


@dataclass
class EloRating:
    """Elo rating for a team."""
    team_id: int
    rating: float


@dataclass
class PoissonRates:
    """Poisson rates for a match."""
    lambda_local: float
    lambda_visitante: float


@dataclass
class MatchProbabilities:
    """Calculated probabilities for a match."""
    prob_local: float
    prob_empate: float
    prob_visitante: float
    lambda_local: float
    lambda_visitante: float
    expected_goals_local: float
    expected_goals_visitante: float


class MotorProbabilistico:
    """
    Motor probabilístico que combina Elo pre-partido + Poisson en vivo.
    
    - Elo base: 1500.0 por equipo, ajustado dinámicamente
    - Ventaja localía: +65.0 Elo al equipo local
    - Poisson en vivo: escala tasas según tiempo restante y tarjetas rojas
    """

    # Constantes Elo
    ELO_BASE = 1500.0
    ELO_HOME_ADVANTAGE = 65.0
    ELO_K_FACTOR = 20.0  # Factor de actualización Elo
    ELO_SCALE = 400.0    # Escala para conversión a probabilidad
    
    # Constantes Poisson
    MAX_GOALS = 8        # Máximo de goles a considerar en matriz
    RED_CARD_ATTACK_PENALTY = 0.18   # -18% ataque por expulsión
    RED_CARD_DEFENSE_PENALTY = 0.15  # +15% goles recibidos por expulsión
    
    # Goles esperados promedio por partido (calibración)
    AVG_GOALS_PER_MATCH = 2.6
    HOME_GOALS_ADVANTAGE = 0.3

    def __init__(self, session: AsyncSession):
        self.session = session
        self.historial_repo = HistorialRepository(session)
        self.partido_repo = PartidoRepository(session)
        self.evento_repo = EventoRepository(session)
        self.posicion_repo = PosicionRepository(session)

    async def calculate_match_probabilities(self, id_partido: int) -> MatchProbabilities | None:
        """
        Calcula probabilidades completas para un partido.
        Combina Elo pre-partido + Poisson en vivo.
        """
        partido = await self.session.get(Partido, id_partido)
        if not partido:
            return None

        # Obtener equipos (local/visitante)
        from app.models.match import Juega
        from sqlalchemy.orm import selectinload
        from sqlalchemy import select as sql_select
        
        stmt = (
            sql_select(Juega)
            .options(selectinload(Juega.equipo))
            .where(Juega.id_partido == id_partido)
        )
        result = await self.session.execute(stmt)
        juega_list = list(result.scalars().all())
        
        if len(juega_list) != 2:
            return None
            
        local_juega = next(j for j in juega_list if j.tipo == "local")
        visitante_juega = next(j for j in juega_list if j.tipo == "visitante")
        
        local_team = local_juega.equipo
        visitante_team = visitante_juega.equipo

        # 1. Calcular Elo actual de ambos equipos
        elo_local = await self._calculate_team_elo(
            local_team.id_equipo, is_home=True, id_competicion=partido.id_competicion
        )
        elo_visitante = await self._calculate_team_elo(
            visitante_team.id_equipo, is_home=False, id_competicion=partido.id_competicion
        )

        # 2. Calcular tasas Poisson base desde Elo
        base_rates = self._elo_to_poisson_rates(elo_local, elo_visitante)

        # 3. Ajustar en vivo si el partido está en juego
        if partido.estado in ["en_juego", "medio_tiempo"]:
            adjusted_rates = await self._adjust_rates_live(
                base_rates, 
                partido, 
                local_team.id_equipo, 
                visitante_team.id_equipo
            )
        else:
            adjusted_rates = base_rates

        # 4. Calcular matriz de probabilidades
        probs = self._calculate_poisson_probabilities(
            adjusted_rates.lambda_local,
            adjusted_rates.lambda_visitante,
            partido.resultado_local or 0,
            partido.resultado_visitante or 0
        )

        return MatchProbabilities(
            prob_local=probs["prob_local"],
            prob_empate=probs["prob_empate"],
            prob_visitante=probs["prob_visitante"],
            lambda_local=adjusted_rates.lambda_local,
            lambda_visitante=adjusted_rates.lambda_visitante,
            expected_goals_local=probs["expected_goals_local"],
            expected_goals_visitante=probs["expected_goals_visitante"]
        )

    async def _calculate_team_elo(
        self, team_id: int, is_home: bool, id_competicion: int | None = None
    ) -> float:
        """
        Calcula el Elo actual de un equipo.
        Base: 1500 + ventaja localía si aplica + ajuste por historial/posición.
        """
        elo = self.ELO_BASE
        
        if is_home:
            elo += self.ELO_HOME_ADVANTAGE

        # Ajuste por posición en tabla (puntos y diferencia de gol)
        # Prioriza la posición del equipo en la competición del partido; si no existe,
        # usa la posición más reciente de cualquier competición.
        from sqlalchemy import select as sql_select
        from sqlalchemy import desc
        
        base_stmt = (
            sql_select(Posicion)
            .where(Posicion.id_equipo == team_id)
            .order_by(desc(Posicion.temporada), desc(Posicion.updated_at))
            .limit(1)
        )
        posicion = None
        if id_competicion is not None:
            result = await self.session.execute(
                base_stmt.where(Posicion.id_competicion == id_competicion)
            )
            posicion = result.scalar_one_or_none()
        if posicion is None:
            result = await self.session.execute(base_stmt)
            posicion = result.scalar_one_or_none()
        
        if posicion:
            # Ajuste basado en puntos (máx ~38 partidos * 3 = 114 pts)
            # Normalizar: 0-114 pts -> -200 a +200 Elo
            max_points = 114
            points_ratio = min(posicion.puntos / max_points, 1.0) if max_points > 0 else 0.5
            elo += (points_ratio - 0.5) * 400
            
            # Ajuste por diferencia de gol
            elo += min(max(posicion.diferencia_gol * 5, -100), 100)

        return elo

    def _elo_to_poisson_rates(self, elo_local: float, elo_visitante: float) -> PoissonRates:
        """
        Convierte diferencia Elo a tasas Poisson (goles esperados).
        Usa la fórmula estándar: P(win) = 1 / (1 + 10^(-diff/400))
        """
        elo_diff = elo_local - elo_visitante
        
        # Probabilidad de victoria local según Elo
        prob_win_local = 1.0 / (1.0 + 10.0 ** (-elo_diff / self.ELO_SCALE))
        
        # Calibrar goles esperados totales
        # Usar promedio de 2.6 goles por partido
        total_goals = self.AVG_GOALS_PER_MATCH
        
        # Distribuir goles según probabilidad Elo + ventaja local
        # Si prob_win_local = 0.5 (equipos iguales), local ~1.45, visitante ~1.15 (ventaja local)
        home_advantage_factor = 1.0 + (self.HOME_GOALS_ADVANTAGE / total_goals)
        
        lambda_local = total_goals * prob_win_local * home_advantage_factor
        lambda_visitante = total_goals * (1.0 - prob_win_local) / home_advantage_factor
        
        # Asegurar valores mínimos razonables
        lambda_local = max(lambda_local, 0.1)
        lambda_visitante = max(lambda_visitante, 0.1)
        
        return PoissonRates(lambda_local=lambda_local, lambda_visitante=lambda_visitante)

    async def _adjust_rates_live(
        self, 
        base_rates: PoissonRates, 
        partido: Partido, 
        local_team_id: int, 
        visitante_team_id: int
    ) -> PoissonRates:
        """
        Ajusta tasas Poisson en vivo según:
        - Tiempo restante (escala lineal)
        - Tarjetas rojas (penalización ataque + aumento goles recibidos)
        """
        minuto = partido.minuto_juego or 0
        if minuto > 90:
            minuto = 90
            
        # Factor de tiempo restante (lineal)
        time_factor = max(0.0, (90 - minuto) / 90.0)
        
        # Obtener tarjetas rojas por equipo
        red_cards_local = await self._count_red_cards(partido.id_partido, local_team_id)
        red_cards_visitante = await self._count_red_cards(partido.id_partido, visitante_team_id)
        
        # Aplicar penalizaciones
        lambda_local = base_rates.lambda_local * time_factor
        lambda_visitante = base_rates.lambda_visitante * time_factor
        
        # Penalización por tarjetas rojas
        for _ in range(red_cards_local):
            lambda_local *= (1.0 - self.RED_CARD_ATTACK_PENALTY)
            lambda_visitante *= (1.0 + self.RED_CARD_DEFENSE_PENALTY)
            
        for _ in range(red_cards_visitante):
            lambda_visitante *= (1.0 - self.RED_CARD_ATTACK_PENALTY)
            lambda_local *= (1.0 + self.RED_CARD_DEFENSE_PENALTY)
        
        return PoissonRates(
            lambda_local=max(lambda_local, 0.01),
            lambda_visitante=max(lambda_visitante, 0.01)
        )

    async def _count_red_cards(self, id_partido: int, team_id: int) -> int:
        """Cuenta tarjetas rojas de un equipo en un partido."""
        from sqlalchemy import select as sql_select
        stmt = sql_select(func.count(Evento.nro_evento)).where(
            Evento.id_partido == id_partido,
            Evento.tipo == "tarjeta_roja",
            Evento.origen == ("local" if team_id == (await self._get_local_team_id(id_partido)) else "visitante")
        )
        # Necesitamos saber si el team_id es local o visitante
        # Simplificación: consultar todos y filtrar en Python
        from sqlalchemy import select as sql_select2
        from sqlalchemy.orm import selectinload
        from app.models.match import Juega
        
        # Obtener tipo (local/visitante) del equipo en este partido
        stmt = sql_select2(Juega.tipo).where(
            Juega.id_partido == id_partido,
            Juega.id_equipo == team_id
        )
        result = await self.session.execute(stmt)
        tipo = result.scalar_one_or_none()
        
        if not tipo:
            return 0
            
        stmt = sql_select(func.count(Evento.nro_evento)).where(
            Evento.id_partido == id_partido,
            Evento.tipo == "tarjeta_roja",
            Evento.origen == tipo
        )
        result = await self.session.execute(stmt)
        return result.scalar_one() or 0

    async def _get_local_team_id(self, id_partido: int) -> int | None:
        """Obtiene el ID del equipo local."""
        from sqlalchemy import select as sql_select
        from app.models.match import Juega
        stmt = sql_select(Juega.id_equipo).where(
            Juega.id_partido == id_partido,
            Juega.tipo == "local"
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    def _calculate_poisson_probabilities(
        self, 
        lambda_local: float, 
        lambda_visitante: float,
        current_goals_local: int,
        current_goals_visitante: int
    ) -> dict[str, float]:
        """
        Calcula matriz de Poisson bivariada independiente para goles restantes.
        Suma goles actuales + goles restantes para obtener resultado final.
        """
        prob_local = 0.0
        prob_empate = 0.0
        prob_visitante = 0.0
        
        expected_goals_local = current_goals_local + lambda_local
        expected_goals_visitante = current_goals_visitante + lambda_visitante
        
        # Pre-calcular probabilidades de Poisson para cada equipo
        max_goals = self.MAX_GOALS
        poisson_local = [self._poisson_pmf(i, lambda_local) for i in range(max_goals + 1)]
        poisson_visitante = [self._poisson_pmf(i, lambda_visitante) for i in range(max_goals + 1)]
        
        # Normalizar (truncamiento en max_goals)
        sum_local = sum(poisson_local)
        sum_visitante = sum(poisson_visitante)
        if sum_local > 0:
            poisson_local = [p / sum_local for p in poisson_local]
        if sum_visitante > 0:
            poisson_visitante = [p / sum_visitante for p in poisson_visitante]
        
        # Matriz conjunta (independiente)
        for i in range(max_goals + 1):
            for j in range(max_goals + 1):
                prob = poisson_local[i] * poisson_visitante[j]
                final_local = current_goals_local + i
                final_visitante = current_goals_visitante + j
                
                if final_local > final_visitante:
                    prob_local += prob
                elif final_local == final_visitante:
                    prob_empate += prob
                else:
                    prob_visitante += prob
        
        # Normalizar para asegurar suma = 1.0
        total = prob_local + prob_empate + prob_visitante
        if total > 0:
            prob_local /= total
            prob_empate /= total
            prob_visitante /= total
        
        return {
            "prob_local": prob_local,
            "prob_empate": prob_empate,
            "prob_visitante": prob_visitante,
            "expected_goals_local": expected_goals_local,
            "expected_goals_visitante": expected_goals_visitante
        }

    def _poisson_pmf(self, k: int, lam: float) -> float:
        """Probabilidad de masa de Poisson P(X=k) = e^(-λ) * λ^k / k!"""
        if lam <= 0:
            return 1.0 if k == 0 else 0.0
        return math.exp(-lam) * (lam ** k) / math.factorial(k)

    async def persist_probabilities(self, id_partido: int, probs: MatchProbabilities) -> Historial:
        """
        Persiste las probabilidades en la tabla historial.
        Evita duplicados consecutivos idénticos (mismo minuto y marcador).
        """
        # Verificar último registro
        latest = await self.historial_repo.get_latest(id_partido)
        
        if latest:
            # Obtener partido actual para comparar marcador y minuto
            partido = await self.session.get(Partido, id_partido)
            if partido:
                # Si el marcador y minuto no cambiaron, no duplicar
                # (usamos una tolerancia pequeña en probabilidades)
                prob_diff = (
                    abs(latest.prob_local - probs.prob_local) +
                    abs(latest.prob_empate - probs.prob_empate) +
                    abs(latest.prob_visitante - probs.prob_visitante)
                )
                if (prob_diff < 0.001 and 
                    latest.timestamp.minute == datetime.now(timezone.utc).minute):
                    return latest
        
        # Insertar nuevo registro
        timestamp = datetime.now(timezone.utc)
        return await self.historial_repo.upsert(
            id_partido=id_partido,
            timestamp=timestamp,
            prob_local=probs.prob_local,
            prob_visitante=probs.prob_visitante,
            prob_empate=probs.prob_empate
        )

    async def recalculate_and_persist(self, id_partido: int) -> MatchProbabilities | None:
        """Recalcula y persiste probabilidades para un partido."""
        probs = await self.calculate_match_probabilities(id_partido)
        if probs:
            await self.persist_probabilities(id_partido, probs)
            await self.session.commit()
        return probs