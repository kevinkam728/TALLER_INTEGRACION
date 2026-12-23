import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select, or_, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.integrations.llm import LLMClient, LLMMessage
from app.models.match import Partido, Juega
from app.models.team import Equipo
from app.models.event import Evento
from app.models.historial import Historial
from app.models.standing import Posicion
from app.models.competition import Competicion

logger = logging.getLogger(__name__)

# Tokens demasiado genéricos para identificar un equipo por sí solos.
GENERIC_TEAM_NAME_TOKENS = frozenset(
    {
        "club",
        "atletico",
        "deportivo",
        "futbol",
        "united",
        "city",
        "real",
        "sporting",
    }
)
TEAM_NAME_TOKEN_MIN_LENGTH = 4
_TEAM_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9áéíóúüñ]+")


class ChatbotContext:
    """Contexto recuperado de la BD para el chatbot."""

    def __init__(self):
        self.matches: list[dict] = []
        self.standings: list[dict] = []
        self.probabilities: list[dict] = []
        self.events: list[dict] = []
        self.sources: list[str] = []

    def to_dict(self) -> dict[str, Any]:
        return {
            "matches": self.matches,
            "standings": self.standings,
            "probabilities": self.probabilities,
            "events": self.events,
            "sources": self.sources,
        }

    def is_empty(self) -> bool:
        return not (self.matches or self.standings or self.probabilities or self.events)


class ChatbotService:
    """
    Chatbot con grounding en PostgreSQL y fallback determinístico.
    
    - Detecta entidades (equipos, competiciones, partidos) en la consulta
    - Recupera contexto actualizado de la BD
    - Usa LLM si está disponible, sino fallback analítico
    """

    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def _get_session(self) -> AsyncSession:
        return self.session_factory()

    async def process_query(
        self,
        message: str,
        id_partido: int | None = None,
        history: list[dict] | None = None,
    ) -> dict[str, Any]:
        """
        Procesa una consulta del usuario.
        
        Returns:
            dict con: reply (str), sources (list[str]), used_llm (bool)
        """
        session = await self._get_session()
        
        try:
            # 1. Extraer contexto de la BD
            context = await self._extract_context(session, message, id_partido)
            
            # 2. Intentar con LLM si está disponible
            llm_client = LLMClient()
            used_llm = False
            reply = ""
            
            if llm_client.is_configured:
                try:
                    async with llm_client:
                        reply = await self._query_llm(llm_client, message, context, history)
                    used_llm = True
                except Exception as e:
                    logger.warning(f"LLM query failed, using fallback: {e}")
                    reply = self._generate_fallback_response(message, context)
            else:
                reply = self._generate_fallback_response(message, context)
            
            return {
                "reply": reply,
                "sources": context.sources,
                "used_llm": used_llm,
                "context": context.to_dict(),
            }
            
        finally:
            await session.close()

    async def _extract_context(
        self,
        session: AsyncSession,
        message: str,
        id_partido: int | None = None,
    ) -> ChatbotContext:
        """Extrae contexto relevante de la BD basado en la consulta."""
        context = ChatbotContext()
        
        # Si se especifica un partido, obtener datos de ese partido
        if id_partido:
            await self._add_match_context(session, context, id_partido)
            return context
        
        # Detectar equipos mencionados
        teams = await self._detect_teams(session, message)
        for team in teams:
            await self._add_team_context(session, context, team.id_equipo)
            context.sources.append(f"team:{team.nombre}")
        
        # Detectar competiciones mencionadas
        competitions = await self._detect_competitions(session, message)
        for comp in competitions:
            await self._add_competition_context(session, context, comp.id_competicion)
            context.sources.append(f"competition:{comp.nombre}")
        
        # Detectar IDs de partido
        match_ids = self._extract_match_ids(message)
        for match_id in match_ids:
            await self._add_match_context(session, context, match_id)
            context.sources.append(f"match:{match_id}")
        
        # Si no hay contexto específico, dar datos generales
        if context.is_empty():
            await self._add_general_context(session, context)
            context.sources.append("general")
        
        return context

    async def _detect_teams(self, session: AsyncSession, message: str) -> list[Equipo]:
        """Detecta equipos mencionados en el mensaje.

        Coincide por nombre completo y también por palabras significativas del
        nombre del equipo (tokens de >= 4 caracteres que no sean genéricos como
        "club", "real", "united", etc.). Así "cuando juega river" detecta a
        "River Plate" y "como va boca" detecta a "Boca Juniors".
        """
        stmt = select(Equipo)
        result = await session.execute(stmt)
        all_teams = list(result.scalars().all())

        message_lower = message.lower()
        scored_teams: list[tuple[int, Equipo]] = []

        for team in all_teams:
            nombre_lower = (team.nombre or "").lower().strip()
            if not nombre_lower:
                continue

            score = 0
            if nombre_lower in message_lower:
                score += 100

            for token in self._significant_team_tokens(nombre_lower):
                if self._contains_word(message_lower, token):
                    score += 10 + len(token)

            if score > 0:
                scored_teams.append((score, team))

        # Priorizar coincidencias más fuertes (nombre completo / más tokens)
        scored_teams.sort(key=lambda item: item[0], reverse=True)
        return [team for _, team in scored_teams[:5]]  # Límite para no sobrecargar

    @staticmethod
    def _significant_team_tokens(nombre_lower: str) -> list[str]:
        """Devuelve tokens distintivos del nombre de un equipo."""
        tokens = _TEAM_TOKEN_SPLIT_RE.split(nombre_lower)
        return [
            token
            for token in tokens
            if len(token) >= TEAM_NAME_TOKEN_MIN_LENGTH
            and token not in GENERIC_TEAM_NAME_TOKENS
        ]

    @staticmethod
    def _contains_word(text_lower: str, word: str) -> bool:
        """True si `word` aparece en `text_lower` como palabra completa."""
        pattern = rf"(?<![a-z0-9áéíóúüñ]){re.escape(word)}(?![a-z0-9áéíóúüñ])"
        return re.search(pattern, text_lower) is not None

    async def _detect_competitions(self, session: AsyncSession, message: str) -> list[Competicion]:
        """Detecta competiciones mencionadas en el mensaje."""
        stmt = select(Competicion)
        result = await session.execute(stmt)
        all_comps = list(result.scalars().all())
        
        detected = []
        message_lower = message.lower()
        for comp in all_comps:
            if comp.nombre.lower() in message_lower:
                detected.append(comp)
            if comp.espn_slug.replace(".", " ") in message_lower:
                detected.append(comp)
        
        return detected[:3]

    def _extract_match_ids(self, message: str) -> list[int]:
        """Extrae IDs de partido del mensaje (formato #123 o ID: 123)."""
        # Buscar patrones como #123, ID 123, partido 123
        patterns = [
            r"#(\d+)",
            r"ID[:\s]+(\d+)",
            r"partido[:\s]+(\d+)",
            r"match[:\s]+(\d+)",
        ]
        ids = set()
        for pattern in patterns:
            matches = re.findall(pattern, message, re.IGNORECASE)
            for m in matches:
                try:
                    ids.add(int(m))
                except ValueError:
                    pass
        return list(ids)[:5]

    async def _add_match_context(self, session: AsyncSession, context: ChatbotContext, match_id: int):
        """Añade contexto de un partido específico."""
        stmt = (
            select(Partido)
            .options(
                selectinload(Partido.juega).selectinload(Juega.equipo),
                selectinload(Partido.eventos),
                selectinload(Partido.historial),
            )
            .where(Partido.id_partido == match_id)
        )
        result = await session.execute(stmt)
        partido = result.scalar_one_or_none()
        
        if not partido:
            return
        
        # Equipos
        local = next((j.equipo for j in partido.juega if j.tipo == "local"), None)
        visitante = next((j.equipo for j in partido.juega if j.tipo == "visitante"), None)
        
        # Eventos
        events = [
            {
                "minuto": e.minuto,
                "tipo": e.tipo,
                "descripcion": e.descripcion,
                "origen": e.origen,
            }
            for e in sorted(partido.eventos, key=lambda x: x.nro_evento)
        ]
        
        # Última probabilidad
        prob = None
        if partido.historial:
            latest = max(partido.historial, key=lambda x: x.timestamp)
            prob = {
                "prob_local": latest.prob_local,
                "prob_empate": latest.prob_empate,
                "prob_visitante": latest.prob_visitante,
                "timestamp": latest.timestamp.isoformat(),
            }
        
        context.matches.append({
            "id_partido": partido.id_partido,
            "espn_id": partido.espn_id,
            "estado": partido.estado,
            "resultado_local": partido.resultado_local,
            "resultado_visitante": partido.resultado_visitante,
            "minuto_juego": partido.minuto_juego,
            "local": {"nombre": local.nombre, "escudo": local.escudo_url} if local else None,
            "visitante": {"nombre": visitante.nombre, "escudo": visitante.escudo_url} if visitante else None,
            "eventos": events,
            "probabilidades": prob,
        })

    async def _add_team_context(self, session: AsyncSession, context: ChatbotContext, team_id: int):
        """Añade contexto de un equipo."""
        stmt = (
            select(Equipo)
            .options(selectinload(Equipo.jugadores))
            .where(Equipo.id_equipo == team_id)
        )
        result = await session.execute(stmt)
        team = result.scalar_one_or_none()
        
        if not team:
            return
        
        # Últimos partidos
        stmt = (
            select(Partido)
            .options(selectinload(Partido.juega).selectinload(Juega.equipo))
            .join(Juega)
            .where(
                and_(
                    Juega.id_equipo == team_id,
                    Partido.estado == "finalizado",
                )
            )
            .order_by(desc(Partido.hora_inicio))
            .limit(5)
        )
        result = await session.execute(stmt)
        recent_matches = list(result.scalars().all())
        
        # Próximos partidos
        stmt = (
            select(Partido)
            .options(selectinload(Partido.juega).selectinload(Juega.equipo))
            .join(Juega)
            .where(
                and_(
                    Juega.id_equipo == team_id,
                    Partido.estado == "programado",
                )
            )
            .order_by(Partido.hora_inicio)
            .limit(3)
        )
        result = await session.execute(stmt)
        upcoming_matches = list(result.scalars().all())
        
        # Plantel
        plantel = [
            {
                "nombre": j.nombre,
                "posicion": j.posicion,
                "nacionalidad": j.nacionalidad,
            }
            for j in team.jugadores[:25]
        ]
        
        context.matches.append({
            "type": "team_profile",
            "equipo": {
                "id_equipo": team.id_equipo,
                "nombre": team.nombre,
                "escudo": team.escudo_url,
                "pais": team.pais,
                "estadio": team.estadio,
                "dt": team.director_tecnico,
                "plantel": plantel,
                "ultimos_partidos": [
                    {
                        "id": m.id_partido,
                        "fecha": m.hora_inicio.isoformat(),
                        "estado": m.estado,
                        "resultado": f"{m.resultado_local}-{m.resultado_visitante}",
                    }
                    for m in recent_matches
                ],
                "proximos_partidos": [
                    {
                        "id": m.id_partido,
                        "fecha": m.hora_inicio.isoformat(),
                        "estado": m.estado,
                    }
                    for m in upcoming_matches
                ],
            }
        })

    async def _add_competition_context(self, session: AsyncSession, context: ChatbotContext, comp_id: int):
        """Añade contexto de una competición (tabla de posiciones)."""
        stmt = (
            select(Posicion)
            .options(selectinload(Posicion.equipo))
            .where(
                and_(
                    Posicion.id_competicion == comp_id,
                    Posicion.temporada == datetime.now().year,
                )
            )
            .order_by(Posicion.posicion)
        )
        result = await session.execute(stmt)
        standings = list(result.scalars().all())
        
        if standings:
            context.standings.append({
                "competicion_id": comp_id,
                "tabla": [
                    {
                        "posicion": s.posicion,
                        "equipo": s.equipo.nombre,
                        "escudo": s.equipo.escudo_url,
                        "puntos": s.puntos,
                        "pj": s.jugados,
                        "pg": s.ganados,
                        "pe": s.empatados,
                        "pp": s.perdidos,
                        "gf": s.goles_favor,
                        "gc": s.goles_contra,
                        "dif": s.diferencia_gol,
                        "forma": s.forma,
                    }
                    for s in standings
                ],
            })

    async def _add_general_context(self, session: AsyncSession, context: ChatbotContext):
        """Añade contexto general (partidos en vivo y próximos)."""
        # Partidos en vivo
        stmt = (
            select(Partido)
            .options(selectinload(Partido.juega).selectinload(Juega.equipo))
            .where(Partido.estado.in_(["en_juego", "medio_tiempo"]))
            .order_by(Partido.hora_inicio)
            .limit(10)
        )
        result = await session.execute(stmt)
        live_matches = list(result.scalars().all())
        
        if live_matches:
            context.matches.append({
                "type": "live_matches",
                "matches": [
                    {
                        "id": m.id_partido,
                        "estado": m.estado,
                        "minuto": m.minuto_juego,
                        "local": next((j.equipo.nombre for j in m.juega if j.tipo == "local"), ""),
                        "visitante": next((j.equipo.nombre for j in m.juega if j.tipo == "visitante"), ""),
                        "resultado": f"{m.resultado_local}-{m.resultado_visitante}",
                    }
                    for m in live_matches
                ],
            })

    def _generate_fallback_response(self, message: str, context: ChatbotContext) -> str:
        """Genera respuesta analítica sin LLM usando datos reales de la BD."""
        if context.is_empty():
            return (
                "No tengo información actualizada en este momento. "
                "¿Podrías ser más específico sobre qué equipo, competición o partido te interesa?"
            )
        
        parts = []
        
        # Responder sobre partidos en vivo
        for match_data in context.matches:
            if match_data.get("type") == "live_matches":
                matches = match_data.get("matches", [])
                if matches:
                    parts.append("**Partidos en vivo ahora:**")
                    for m in matches[:5]:
                        parts.append(
                            f"• {m['local']} {m['resultado']} {m['visitante']} "
                            f"({m['estado']} {m['minuto']}')"
                        )
        
        # Responder sobre partidos específicos
        for match_data in context.matches:
            if match_data.get("type") != "live_matches" and match_data.get("type") != "team_profile":
                estado = match_data.get("estado", "")
                if estado in ["en_juego", "medio_tiempo"]:
                    parts.append(
                        f"\n**{match_data['local']['nombre']} {match_data['resultado_local']}-{match_data['resultado_visitante']} {match_data['visitante']['nombre']}** "
                        f"({estado} {match_data['minuto_juego']}')"
                    )
                    if match_data.get("probabilidades"):
                        p = match_data["probabilidades"]
                        parts.append(
                            f"Probabilidades: Local {p['prob_local']:.1%} | "
                            f"Empate {p['prob_empate']:.1%} | "
                            f"Visitante {p['prob_visitante']:.1%}"
                        )
                    if match_data.get("eventos"):
                        parts.append("Eventos recientes:")
                        for e in match_data["eventos"][-3:]:
                            parts.append(f"  {e['minuto']}': {e['descripcion']}")
        
        # Responder sobre tablas de posiciones
        for standing in context.standings:
            tabla = standing.get("tabla", [])
            if tabla:
                parts.append("\n**Tabla de posiciones:**")
                for row in tabla[:10]:
                    parts.append(
                        f"{row['posicion']}. {row['equipo']} - {row['puntos']} pts "
                        f"({row['pg']}G {row['pe']}E {row['pp']}P) "
                        f"GF:{row['gf']} GC:{row['gc']} Dif:{row['dif']:+d}"
                    )
        
        # Responder sobre perfil de equipo
        for match_data in context.matches:
            if match_data.get("type") == "team_profile":
                eq = match_data["equipo"]
                parts.append(f"\n**{eq['nombre']}** ({eq['pais']})")
                parts.append(f"Estadio: {eq['estadio'] or 'N/A'} | DT: {eq['dt'] or 'N/A'}")
                if eq.get("ultimos_partidos"):
                    parts.append("Últimos partidos:")
                    for m in eq["ultimos_partidos"][:3]:
                        parts.append(f"  {m['fecha'][:10]}: {m['resultado']} ({m['estado']})")
                if eq.get("proximos_partidos"):
                    parts.append("Próximos partidos:")
                    for m in eq["proximos_partidos"][:3]:
                        parts.append(f"  {m['fecha'][:10]} vs {m['estado']}")
        
        if not parts:
            return "No tengo información específica para esa consulta. Intenta mencionar un equipo, competición o ID de partido."
        
        return "\n".join(parts)

    async def _query_llm(
        self,
        client: LLMClient,
        message: str,
        context: ChatbotContext,
        history: list[dict] | None = None,
    ) -> str:
        """Consulta al LLM con el contexto de la BD."""
        # Construir prompt del sistema
        system_prompt = (
            "Sos Cacique, un asistente experto en fútbol argentino e internacional. "
            "Respondé en español, de forma natural y concisa. "
            "Usá SOLO la información del contexto provisto (datos reales de la BD). "
            "Si no tenés la info, decí que no la tenés. "
            "Nunca inventes resultados, probabilidades ni estadísticas."
        )
        
        # Serializar contexto
        context_json = json.dumps(context.to_dict(), ensure_ascii=False, default=str)
        
        messages = [
            LLMMessage(role="system", content=system_prompt),
            LLMMessage(role="system", content=f"Contexto de la BD:\n{context_json}"),
        ]
        
        # Añadir historial si existe
        if history:
            for h in history[-5:]:  # Últimos 5 mensajes
                role = h.get("role", "user")
                content = h.get("content", "")
                messages.append(LLMMessage(role=role, content=content))
        
        # Mensaje actual
        messages.append(LLMMessage(role="user", content=message))
        
        # Consultar LLM
        response = await client.chat_completion(
            messages=messages,
            temperature=0.3,
            max_tokens=800,
        )
        
        return response.content