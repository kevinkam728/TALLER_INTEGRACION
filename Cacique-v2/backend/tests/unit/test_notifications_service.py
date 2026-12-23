"""Tests unitarios para NotificationsService (sin DB real ni red)."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.schemas.news import NewsItemDTO
from app.services.notifications_service import NotificationsService


def _make_equipo(id_equipo: int, nombre: str, escudo_url: str | None = None) -> MagicMock:
    equipo = MagicMock()
    equipo.id_equipo = id_equipo
    equipo.nombre = nombre
    equipo.escudo_url = escudo_url
    return equipo


def _make_partido(
    id_partido: int,
    espn_id: str,
    estado: str,
    hora_inicio: datetime,
    local: MagicMock,
    visitante: MagicMock,
    resultado_local: int | None = None,
    resultado_visitante: int | None = None,
    minuto_juego: int | None = None,
    liga: str = "Liga Profesional",
) -> MagicMock:
    partido = MagicMock()
    partido.id_partido = id_partido
    partido.espn_id = espn_id
    partido.estado = estado
    partido.hora_inicio = hora_inicio
    partido.resultado_local = resultado_local
    partido.resultado_visitante = resultado_visitante
    partido.minuto_juego = minuto_juego
    competicion = MagicMock()
    competicion.nombre = liga
    partido.competicion = competicion

    juega_local = MagicMock()
    juega_local.tipo = "local"
    juega_local.equipo = local
    juega_visitante = MagicMock()
    juega_visitante.tipo = "visitante"
    juega_visitante.equipo = visitante
    partido.juega = [juega_local, juega_visitante]
    return partido


def _make_news(
    news_id: str,
    titulo: str,
    resumen: str | None,
    fecha: datetime,
    liga_nombre: str = "Liga Profesional",
    imagen_url: str | None = "https://a.espncdn.com/photo/test.png",
) -> NewsItemDTO:
    return NewsItemDTO(
        id=news_id,
        titulo=titulo,
        resumen=resumen,
        imagen_url=imagen_url,
        url=f"https://www.espn.com.ar/nota/_/id/{news_id}",
        fuente="ESPN",
        liga_slug="arg.1",
        liga_nombre=liga_nombre,
        fecha_publicacion=fecha,
        idioma="es",
    )


@pytest.fixture
def service(mock_session):
    with (
        patch("app.services.notifications_service.UsuarioEquipoSubRepository") as sub_cls,
        patch("app.services.notifications_service.EquipoRepository") as equipo_cls,
        patch("app.services.notifications_service.PartidoRepository") as partido_cls,
    ):
        sub_repo = MagicMock()
        sub_repo.get_by_usuario = AsyncMock(return_value=[])
        equipo_repo = MagicMock()
        equipo_repo.get_by_ids = AsyncMock(return_value=[])
        partido_repo = MagicMock()
        partido_repo.get_notification_candidates = AsyncMock(return_value=[])
        sub_cls.return_value = sub_repo
        equipo_cls.return_value = equipo_repo
        partido_cls.return_value = partido_repo

        news_service = MagicMock()
        news_service.get_noticias = AsyncMock(return_value=[])

        svc = NotificationsService(mock_session, news_service=news_service)
        svc.sub_repo = sub_repo
        svc.equipo_repo = equipo_repo
        svc.partido_repo = partido_repo
        svc.news_service = news_service
        yield svc


@pytest.mark.asyncio
async def test_usuario_sin_favoritos_devuelve_lista_vacia(service):
    now = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    service.sub_repo.get_by_usuario = AsyncMock(return_value=[])

    respuesta = await service.get_notifications(id_usuario=1, now=now)

    assert respuesta.items == []
    assert respuesta.total == 0
    assert respuesta.live_count == 0
    assert respuesta.favoritos_count == 0
    assert respuesta.actualizado_en == now
    service.partido_repo.get_notification_candidates.assert_not_awaited()
    service.news_service.get_noticias.assert_not_awaited()


@pytest.mark.asyncio
async def test_partido_en_vivo_de_favorito_aparece_primero(service):
    now = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    river = _make_equipo(1, "River Plate", "https://river.png")
    boca = _make_equipo(2, "Boca Juniors", "https://boca.png")
    rival = _make_equipo(3, "Talleres", "https://talleres.png")

    partido_en_vivo = _make_partido(
        100,
        "espn_100",
        "en_juego",
        now - timedelta(minutes=70),
        river,
        boca,
        resultado_local=2,
        resultado_visitante=1,
        minuto_juego=67,
    )
    partido_finalizado = _make_partido(
        101,
        "espn_101",
        "finalizado",
        now - timedelta(hours=2),
        rival,
        river,
        resultado_local=0,
        resultado_visitante=1,
    )
    partido_proximo = _make_partido(
        102,
        "espn_102",
        "programado",
        now + timedelta(hours=3),
        river,
        rival,
    )
    partido_no_favorito = _make_partido(
        103,
        "espn_103",
        "en_juego",
        now - timedelta(minutes=20),
        boca,
        rival,
    )
    partido_simulado = _make_partido(
        104,
        "sim_104",
        "en_juego",
        now - timedelta(minutes=10),
        river,
        rival,
    )
    partido_viejo = _make_partido(
        105,
        "espn_105",
        "finalizado",
        now - timedelta(hours=30),
        river,
        rival,
        resultado_local=3,
        resultado_visitante=0,
    )

    service.sub_repo.get_by_usuario = AsyncMock(return_value=[MagicMock(id_equipo=1)])
    service.equipo_repo.get_by_ids = AsyncMock(return_value=[river])
    service.partido_repo.get_notification_candidates = AsyncMock(
        return_value=[
            partido_finalizado,
            partido_no_favorito,
            partido_proximo,
            partido_simulado,
            partido_viejo,
            partido_en_vivo,
        ]
    )

    respuesta = await service.get_notifications(id_usuario=1, now=now)

    assert respuesta.favoritos_count == 1
    assert respuesta.live_count == 1
    assert respuesta.items[0].id == "match:100:en_juego"
    assert respuesta.items[0].tipo == "match"
    assert respuesta.items[0].categoria == "live"
    assert respuesta.items[0].es_en_vivo is True
    assert respuesta.items[0].equipo_favorito.id_equipo == 1
    assert "EN VIVO" in respuesta.items[0].titulo
    assert respuesta.items[0].url_destino == "/matches/100"
    assert respuesta.items[0].metadata["resultado_local"] == 2
    assert respuesta.items[0].metadata["resultado_visitante"] == 1
    assert respuesta.items[0].metadata["minuto_juego"] == 67

    ids = {item.id for item in respuesta.items}
    assert "match:103:en_juego" not in ids  # equipo no favorito
    assert "match:104:en_juego" not in ids  # simulado sim_*
    assert "match:105:finalizado" not in ids  # finalizado hace > 24h
    assert "match:101:finalizado" in ids
    assert "match:102:programado" in ids

    # El resto queda ordenado por timestamp descendente.
    no_live = [item for item in respuesta.items if item.categoria != "live"]
    timestamps = [item.timestamp for item in no_live]
    assert timestamps == sorted(timestamps, reverse=True)


@pytest.mark.asyncio
async def test_noticias_filtradas_por_favorito_evitando_genericos(service):
    now = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    river = _make_equipo(1, "Club Atlético River Plate", "https://river.png")
    service.sub_repo.get_by_usuario = AsyncMock(return_value=[MagicMock(id_equipo=1)])
    service.equipo_repo.get_by_ids = AsyncMock(return_value=[river])
    service.news_service.get_noticias = AsyncMock(
        return_value=[
            _make_news(
                "n1",
                "RIVER PLATE goleó en el Monumental",
                "Gran actuación del equipo de Núñez.",
                now - timedelta(hours=1),
            ),
            _make_news(
                "n2",
                "El club anunció refuerzos para la próxima temporada",
                "Sin mención al equipo favorito.",
                now - timedelta(hours=2),
            ),
            _make_news(
                "n3",
                "Boca Juniors entrenó pensando en el superclásico",
                "River Plate visitará la Bombonera.",
                now - timedelta(hours=3),
            ),
        ]
    )

    respuesta = await service.get_notifications(id_usuario=1, now=now)

    noticias = [item for item in respuesta.items if item.tipo == "news"]
    ids = [item.news_id for item in noticias]
    assert "n1" in ids
    assert "n3" in ids
    assert "n2" not in ids

    n1 = next(item for item in noticias if item.news_id == "n1")
    assert n1.id == "news:n1"
    assert n1.categoria == "news"
    assert n1.es_externo is True
    assert n1.url_destino.startswith("https://www.espn.com.ar/")
    assert n1.imagen_url == "https://a.espncdn.com/photo/test.png"
    assert "Liga Profesional" in n1.subtitulo
    assert "ESPN" in n1.subtitulo
    assert n1.equipo_favorito.id_equipo == 1


def test_matching_noticias_tildes_mayusculas_y_palabras_genericas():
    assert NotificationsService._menciona_equipo(
        "RIVER PLATE goleó 3-0 en el Monumental", "Club Atlético River Plate"
    )
    assert NotificationsService._menciona_equipo(
        "River ganó sobre el final", "Club Atlético River Plate"
    )
    assert not NotificationsService._menciona_equipo(
        "El club anunció nuevas incorporaciones", "Club Atlético River Plate"
    )

    assert NotificationsService._menciona_equipo(
        "Barcelona remontó en la Champions", "FC Barcelona"
    )
    assert not NotificationsService._menciona_equipo(
        "FC presentó su nueva camiseta", "FC Barcelona"
    )

    assert NotificationsService._menciona_equipo(
        "ATLETICO MADRID sumó tres puntos", "Atlético Madrid"
    )
    assert NotificationsService._menciona_equipo("Real Madrid ganó el clásico", "Real Madrid")
    assert not NotificationsService._menciona_equipo(
        "Real golazo de media distancia", "Real Madrid"
    )

    assert NotificationsService._menciona_equipo("Manchester City goleó en casa", "Manchester City")
    assert not NotificationsService._menciona_equipo("Manchester United empató", "Manchester City")

    # Un nombre compuesto solo por palabras genéricas no debe matchear.
    assert not NotificationsService._menciona_equipo("El club de la ciudad ganó", "Club")
    assert not NotificationsService._menciona_equipo("FC anunció", "FC")


@pytest.mark.asyncio
async def test_noticias_fallan_y_partidos_siguen_saliendo(service):
    now = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    river = _make_equipo(1, "River Plate", "https://river.png")
    rival = _make_equipo(2, "Boca Juniors", "https://boca.png")

    partido = _make_partido(
        200,
        "espn_200",
        "en_juego",
        now - timedelta(minutes=30),
        river,
        rival,
        resultado_local=1,
        resultado_visitante=0,
        minuto_juego=25,
    )
    service.sub_repo.get_by_usuario = AsyncMock(return_value=[MagicMock(id_equipo=1)])
    service.equipo_repo.get_by_ids = AsyncMock(return_value=[river])
    service.partido_repo.get_notification_candidates = AsyncMock(return_value=[partido])
    service.news_service.get_noticias = AsyncMock(side_effect=RuntimeError("ESPN no responde"))

    respuesta = await service.get_notifications(id_usuario=1, now=now)

    assert len(respuesta.items) == 1
    assert respuesta.items[0].tipo == "match"
    assert respuesta.items[0].match_id == 200
    assert respuesta.items[0].es_en_vivo is True
    assert respuesta.live_count == 1
    assert respuesta.favoritos_count == 1
