from app.repositories.admin import AuditoriaRepository, BackupRepository
from app.repositories.competition import CompeticionRepository, CopaRepository, LigaRepository
from app.repositories.content import (
    NoticiaEquipoSobreRepository,
    NoticiaRepository,
    ReporteRepository,
)
from app.repositories.event import EventoRepository
from app.repositories.historial import HistorialRepository
from app.repositories.match import JuegaRepository, PartidoRepository
from app.repositories.player import JugadorRepository
from app.repositories.standing import PosicionRepository
from app.repositories.team import EquipoRepository
from app.repositories.user import UsuarioEquipoSubRepository, UsuarioRepository

__all__ = [
    "CompeticionRepository",
    "LigaRepository",
    "CopaRepository",
    "EquipoRepository",
    "JugadorRepository",
    "PartidoRepository",
    "JuegaRepository",
    "EventoRepository",
    "HistorialRepository",
    "PosicionRepository",
    "UsuarioRepository",
    "UsuarioEquipoSubRepository",
    "ReporteRepository",
    "NoticiaRepository",
    "NoticiaEquipoSobreRepository",
    "BackupRepository",
    "AuditoriaRepository",
]