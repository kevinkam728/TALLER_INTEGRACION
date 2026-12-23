from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.match import Partido, Juega
from app.models.team import Equipo
from app.models.historial import Historial
from app.models.standing import Posicion
from app.models.competition import Competicion
from app.models.user import Usuario
from app.models.admin import Auditoria


class ReportService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_overview(self) -> dict:
        """Métricas globales de la plataforma."""
        # Total partidos
        total_partidos = await self.session.scalar(select(func.count(Partido.id_partido)))
        
        # Partidos en vivo
        partidos_en_vivo = await self.session.scalar(
            select(func.count(Partido.id_partido)).where(
                Partido.estado.in_(["en_juego", "medio_tiempo"])
            )
        )
        
        # Partidos finalizados
        partidos_finalizados = await self.session.scalar(
            select(func.count(Partido.id_partido)).where(
                Partido.estado == "finalizado"
            )
        )
        
        # Competiciones activas (con partidos en la temporada actual)
        current_year = datetime.now().year
        competiciones_activas = await self.session.scalar(
            select(func.count(Competicion.id_competicion.distinct())).where(
                Competicion.temporada == current_year
            )
        )
        
        # Total equipos
        total_equipos = await self.session.scalar(select(func.count(Equipo.id_equipo)))
        
        # Total usuarios
        total_usuarios = await self.session.scalar(select(func.count(Usuario.id_usuario)))
        
        # Registros en historial probabilístico
        registros_historial = await self.session.scalar(select(func.count(Historial.id_partido)))
        
        return {
            "total_partidos": total_partidos or 0,
            "partidos_en_vivo": partidos_en_vivo or 0,
            "partidos_finalizados": partidos_finalizados or 0,
            "competiciones_activas": competiciones_activas or 0,
            "total_equipos": total_equipos or 0,
            "total_usuarios": total_usuarios or 0,
            "registros_historial": registros_historial or 0,
        }

    async def get_elo_ranking(self, limit: int = 50) -> dict:
        """Top equipos por rating Elo calculado desde posiciones y resultados."""
        # Obtener posiciones más recientes por equipo
        current_year = datetime.now().year
        
        stmt = (
            select(Posicion)
            .options(selectinload(Posicion.equipo))
            .where(Posicion.temporada == current_year)
            .order_by(Posicion.posicion)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        posiciones = list(result.scalars().all())
        
        ranking = []
        for i, pos in enumerate(posiciones, 1):
            # Calcular Elo aproximado
            base_elo = 1500.0
            puntos_max = 114  # 38 partidos * 3
            puntos_ratio = pos.puntos / puntos_max if puntos_max > 0 else 0.5
            elo = base_elo + (puntos_ratio - 0.5) * 400 + pos.diferencia_gol * 5
            
            ranking.append({
                "posicion": i,
                "equipo_id": pos.equipo.id_equipo,
                "equipo_nombre": pos.equipo.nombre,
                "equipo_escudo": pos.equipo.escudo_url,
                "elo_rating": round(elo, 1),
                "puntos": pos.puntos,
                "diferencia_gol": pos.diferencia_gol,
            })
        
        return {"ranking": ranking, "total": len(ranking)}

    async def get_probability_accuracy(self, limit: int = 100) -> dict:
        """Compara probabilidades predichas vs resultados reales (Brier score)."""
        # Obtener partidos finalizados con historial
        stmt = (
            select(Partido)
            .options(
                selectinload(Partido.historial),
                selectinload(Partido.juega).selectinload(Juega.equipo),
            )
            .where(Partido.estado == "finalizado")
            .order_by(desc(Partido.hora_inicio))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        partidos = list(result.scalars().all())
        
        detalles = []
        aciertos = 0
        brier_scores = []
        
        for partido in partidos:
            if not partido.historial:
                continue
            
            # Última probabilidad registrada
            latest = max(partido.historial, key=lambda x: x.timestamp)
            
            # Determinar resultado real
            if partido.resultado_local > partido.resultado_visitante:
                resultado_real = "local"
            elif partido.resultado_local < partido.resultado_visitante:
                resultado_real = "visitante"
            else:
                resultado_real = "empate"
            
            # Predicción (mayor probabilidad)
            probs = {
                "local": latest.prob_local,
                "empate": latest.prob_empate,
                "visitante": latest.prob_visitante,
            }
            predicho = max(probs, key=probs.get)
            acierto = predicho == resultado_real
            if acierto:
                aciertos += 1
            
            # Brier score: sum((pred - actual)^2) para cada clase
            actual = {"local": 0.0, "empate": 0.0, "visitante": 0.0}
            actual[resultado_real] = 1.0
            
            brier = sum((probs[k] - actual[k]) ** 2 for k in probs)
            brier_scores.append(brier)
            
            # Equipos
            local = next((j.equipo for j in partido.juega if j.tipo == "local"), None)
            visitante = next((j.equipo for j in partido.juega if j.tipo == "visitante"), None)
            
            detalles.append({
                "id_partido": partido.id_partido,
                "match_id": partido.espn_id,
                "local": local.nombre if local else "",
                "visitante": visitante.nombre if visitante else "",
                "resultado_real": resultado_real,
                "prob_local": round(latest.prob_local, 4),
                "prob_empate": round(latest.prob_empate, 4),
                "prob_visitante": round(latest.prob_visitante, 4),
                "acierto": acierto,
                "brier_score": round(brier, 4),
            })
        
        precision = aciertos / len(detalles) if detalles else 0
        brier_promedio = sum(brier_scores) / len(brier_scores) if brier_scores else 0
        
        return {
            "total_partidos": len(detalles),
            "aciertos": aciertos,
            "precision": round(precision, 4),
            "brier_score_promedio": round(brier_promedio, 4),
            "detalles": detalles,
        }

    async def get_audit_logs(
        self,
        limit: int = 50,
        offset: int = 0,
        servicio: Optional[str] = None,
        estado: Optional[str] = None,
    ) -> dict:
        """Consulta logs de auditoría con filtros."""
        stmt = select(Auditoria).order_by(desc(Auditoria.fecha)).limit(limit).offset(offset)
        
        if servicio:
            stmt = stmt.where(Auditoria.servicio == servicio)
        if estado:
            stmt = stmt.where(Auditoria.estado == estado)
        
        result = await self.session.execute(stmt)
        logs = list(result.scalars().all())
        
        # Count total
        count_stmt = select(func.count(Auditoria.id_auditoria))
        if servicio:
            count_stmt = count_stmt.where(Auditoria.servicio == servicio)
        if estado:
            count_stmt = count_stmt.where(Auditoria.estado == estado)
        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar_one()
        
        return {
            "logs": [
                {
                    "id_auditoria": log.id_auditoria,
                    "fecha": log.fecha.isoformat(),
                    "servicio": log.servicio,
                    "operacion": log.operacion,
                    "estado": log.estado,
                    "latencia_ms": log.latencia_ms,
                    "detalle": log.detalle,
                }
                for log in logs
            ],
            "total": total,
            "limit": limit,
            "offset": offset,
        }