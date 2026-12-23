from app.api.routes.admin import router as admin_router
from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.competitions import router as competitions_router
from app.api.routes.content import router as content_router
from app.api.routes.favorites import router as favorites_router
from app.api.routes.health import router as health_router
from app.api.routes.matches import router as matches_router
from app.api.routes.news import router as news_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.probabilities import router as probabilities_router
from app.api.routes.reports import router as reports_router
from app.api.routes.simulator import router as simulator_router
from app.api.routes.sync import router as sync_router
from app.api.routes.teams import router as teams_router

__all__ = [
    "health_router",
    "competitions_router",
    "matches_router",
    "news_router",
    "notifications_router",
    "sync_router",
    "probabilities_router",
    "simulator_router",
    "auth_router",
    "teams_router",
    "favorites_router",
    "content_router",
    "chat_router",
    "reports_router",
    "admin_router",
]
