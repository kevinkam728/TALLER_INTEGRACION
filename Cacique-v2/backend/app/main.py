import asyncio
import logging
import sys
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    admin_router,
    auth_router,
    chat_router,
    competitions_router,
    content_router,
    favorites_router,
    health_router,
    matches_router,
    news_router,
    notifications_router,
    probabilities_router,
    reports_router,
    simulator_router,
    sync_router,
    teams_router,
)
from app.api.ws import matches_ws
from app.core.config import settings
from app.core.database import async_session_maker, close_db, init_db
from app.services.simulator_service import GestorSimulador
from app.services.sync_service import SyncService
from app.workers.scheduler import lifespan_scheduler

# Windows event loop policy
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

logger = logging.getLogger(__name__)

# Instancia global del simulador para cleanup en shutdown
simulator_instance: GestorSimulador | None = None


async def _initial_sync_today() -> None:
    """Sincronización inicial de partidos reales del día (no bloquea el arranque)."""
    try:
        service = SyncService(async_session_maker)
        result = await service.sync_today_matches()
        logger.info(
            "startup.sync_today ok: fecha=%s partidos=%s competiciones=%s probabilidades=%s",
            result.get("fecha"),
            result.get("partidos"),
            result.get("competiciones"),
            result.get("probabilidades_calculadas"),
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("startup.sync_today failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    global simulator_instance  # noqa: PLW0603
    await init_db()
    simulator_instance = GestorSimulador(async_session_maker)
    startup_sync_task = asyncio.create_task(_initial_sync_today())
    try:
        async with lifespan_scheduler(app):
            yield
    finally:
        # Shutdown
        if not startup_sync_task.done():
            startup_sync_task.cancel()
            with suppress(asyncio.CancelledError):
                await startup_sync_task
        if simulator_instance:
            await simulator_instance.cleanup()
        await close_db()


app = FastAPI(
    title="Cacique v2 API",
    description="Plataforma de resultados de fútbol en vivo, motor probabilístico y chatbot RAG",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers REST
app.include_router(health_router)
app.include_router(competitions_router)
app.include_router(matches_router)
app.include_router(news_router)
app.include_router(notifications_router)
app.include_router(sync_router)
app.include_router(probabilities_router)
app.include_router(simulator_router)
app.include_router(auth_router)
app.include_router(teams_router)
app.include_router(favorites_router)
app.include_router(content_router)
app.include_router(chat_router)
app.include_router(reports_router)
app.include_router(admin_router)

# WebSocket routes
app.include_router(matches_ws.router)


@app.get("/")
async def root():
    return {
        "name": "Cacique v2 API",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
    }
