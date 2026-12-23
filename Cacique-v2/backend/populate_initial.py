#!/usr/bin/env python
"""
Script de poblado inicial para Cacique v2.
Ejecuta sync_catalog_and_fixtures(2026) y sync_live_matches() contra la BD.
Verifica en consola cuántas competiciones, equipos y partidos reales quedaron cargados.
Prueba enrich_match_summary sobre un partido finalizado reciente.
"""
import asyncio
import os
import sys

# Windows event loop policy
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_maker
from app.models.match import Partido
from app.models.standing import Posicion
from app.models.team import Equipo
from app.repositories.competition import CompeticionRepository
from app.repositories.match import PartidoRepository
from app.repositories.team import EquipoRepository
from app.services.sync_service import SyncService


async def main():
    print("=" * 60)
    print("CACIQUE v2 - POBLADO INICIAL")
    print("=" * 60)

    service = SyncService(async_session_maker)

    # 1. Sincronizar catálogo y fixtures
    print("\n[1/3] Sincronizando catalogo de competiciones y fixtures (temporada 2026)...")
    try:
        result = await service.sync_catalog_and_fixtures(2026)
        print(f"  [OK] Competiciones: {result['competiciones']}")
        print(f"  [OK] Equipos: {result['equipos']}")
        print(f"  [OK] Partidos: {result['partidos']}")
        print(f"  [OK] Posiciones: {result['posiciones']}")
        if result['errores']:
            print(f"  [WARN] Errores: {len(result['errores'])}")
            for err in result['errores'][:5]:
                print(f"    - {err}")
    except Exception as e:
        print(f"  [ERROR] Error en sync_catalog_and_fixtures: {e}")
        return 1

    # 2. Sincronizar partidos en vivo
    print("\n[2/3] Sincronizando partidos en vivo...")
    try:
        result = await service.sync_live_matches()
        print(f"  [OK] Partidos procesados: {result['partidos_procesados']}")
        print(f"  [OK] Partidos actualizados: {result['partidos_actualizados']}")
        print(f"  [OK] Partidos enriquecidos: {result['partidos_enriquecidos']}")
        if result['errores']:
            print(f"  [WARN] Errores: {len(result['errores'])}")
            for err in result['errores'][:5]:
                print(f"    - {err}")
    except Exception as e:
        print(f"  [ERROR] Error en sync_live_matches: {e}")
        return 1

    # 3. Verificar datos en BD
    print("\n[3/3] Verificando datos en base de datos...")
    async with async_session_maker() as session:
        comp_repo = CompeticionRepository(session)
        equipo_repo = EquipoRepository(session)
        partido_repo = PartidoRepository(session)

        competiciones = await comp_repo.get_all(limit=100)
        print(f"  Total competiciones en BD: {len(competiciones)}")

        for comp in competiciones:
            print(f"    - {comp.nombre} ({comp.espn_slug}) - {comp.pais} - {comp.temporada}")

        # Contar equipos
        from sqlalchemy import func, select
        total_equipos = await session.execute(select(func.count(Equipo.id_equipo)))
        print(f"  Total equipos en BD: {total_equipos.scalar()}")

        # Partidos por estado
        total_partidos = await session.execute(select(func.count(Partido.id_partido)))
        total_partidos_count = total_partidos.scalar()
        print(f"  Total partidos en BD: {total_partidos_count}")

        for estado in ["programado", "en_juego", "medio_tiempo", "finalizado", "postergado", "cancelado"]:
            count_result = await session.execute(
                select(func.count(Partido.id_partido)).where(Partido.estado == estado)
            )
            count_val = count_result.scalar()
            if count_val > 0:
                print(f"    - {estado}: {count_val}")

        # 4. Probar enriquecimiento en un partido finalizado
        print("\n[4/4] Probando enriquecimiento en partido finalizado...")
        from sqlalchemy import select
        stmt = select(Partido).where(Partido.estado == "finalizado").limit(1)
        result = await session.execute(stmt)
        partido_finalizado = result.scalar_one_or_none()

        if partido_finalizado:
            print(f"  Partido encontrado: {partido_finalizado.espn_id} (ID: {partido_finalizado.id_partido})")
            try:
                enrich_result = await service.enrich_match(partido_finalizado.id_partido, force=True)
                print("  [OK] Enriquecimiento completado:")
                print(f"    - Cache: {enrich_result.get('cached', 'N/A')}")
                print(f"    - Eventos nuevos: {enrich_result.get('eventos_nuevos', 'N/A')}")
                print(f"    - Tiene estadisticas: {enrich_result.get('tiene_estadisticas', 'N/A')}")
                print(f"    - Tiene formaciones: {enrich_result.get('tiene_formaciones', 'N/A')}")
            except Exception as e:
                print(f"  [ERROR] Error en enriquecimiento: {e}")
        else:
            print("  [WARN] No hay partidos finalizados para probar enriquecimiento")

    print("\n" + "=" * 60)
    print("POBLADO INICIAL COMPLETADO")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)