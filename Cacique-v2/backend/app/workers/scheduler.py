import asyncio
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.core.database import async_session_maker
from app.services.sync_service import SyncService

logger = logging.getLogger(__name__)

scheduler: AsyncIOScheduler | None = None


def create_sync_service():
    """Factory para crear SyncService con session factory."""
    return SyncService(async_session_maker)


async def sync_live_matches_job():
    """Job que ejecuta sync_live_matches cada 45 segundos."""
    logger.info("Iniciando sync_live_matches job")
    service = create_sync_service()
    try:
        result = await service.sync_live_matches()
        logger.info(f"sync_live_matches completado: {result}")
    except Exception as e:
        logger.error(f"Error en sync_live_matches: {e}", exc_info=True)


async def sync_pending_enrichments_job():
    """Job que enriquece un lote chico del backlog de partidos pendientes."""
    service = create_sync_service()
    try:
        result = await service.sync_pending_enrichments()
        logger.info(f"sync_pending_enrichments completado: {result}")
    except Exception as e:
        logger.error(f"Error en sync_pending_enrichments: {e}", exc_info=True)


async def sync_catalog_fixtures_job():
    """Job que ejecuta sync_catalog_and_fixtures cada 6 horas."""
    logger.info("Iniciando sync_catalog_and_fixtures job")
    service = create_sync_service()
    try:
        # Usar año actual para la temporada
        from datetime import datetime
        season_year = datetime.now().year
        result = await service.sync_catalog_and_fixtures(season_year)
        logger.info(f"sync_catalog_and_fixtures completado: {result}")
    except Exception as e:
        logger.error(f"Error en sync_catalog_and_fixtures: {e}", exc_info=True)


def start_scheduler():
    """Inicia el scheduler APScheduler con los jobs configurados."""
    global scheduler

    if not settings.enable_background_workers:
        logger.info("Background workers deshabilitados (ENABLE_BACKGROUND_WORKERS=false)")
        return

    scheduler = AsyncIOScheduler(timezone="UTC")

    # Job sync en vivo: cada 45 segundos
    scheduler.add_job(
        sync_live_matches_job,
        trigger=IntervalTrigger(seconds=45),
        id="sync_live_matches",
        name="Sync partidos en vivo",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    # Job barrido de enriquecimiento pendiente: lote chico cada ~3 min
    if settings.pending_enrichment_enabled:
        scheduler.add_job(
            sync_pending_enrichments_job,
            trigger=IntervalTrigger(seconds=settings.pending_enrichment_interval_seconds),
            id="sync_pending_enrichments",
            name="Enriquecimiento automático de pendientes",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    # Job sync catálogo + fixtures: cada 6 horas
    scheduler.add_job(
        sync_catalog_fixtures_job,
        trigger=IntervalTrigger(hours=6),
        id="sync_catalog_fixtures",
        name="Sync catálogo y fixtures",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    scheduler.start()
    logger.info(
        "APScheduler iniciado con jobs: sync_live_matches (45s), "
        "sync_pending_enrichments (%ss, enabled=%s), sync_catalog_fixtures (6h)",
        settings.pending_enrichment_interval_seconds,
        settings.pending_enrichment_enabled,
    )


async def shutdown_scheduler():
    """Detiene el scheduler gracefully."""
    global scheduler
    if scheduler:
        scheduler.shutdown(wait=True)
        logger.info("APScheduler detenido")
        scheduler = None


@asynccontextmanager
async def lifespan_scheduler(app):
    """Context manager para integrar con lifespan de FastAPI."""
    # Configurar event loop policy para Windows
    import sys
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    start_scheduler()
    try:
        yield
    finally:
        await shutdown_scheduler()