"""Tests unitarios para TeamService.get_team_overview (sin DB ni red)."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.services.team_service import TeamService

TZ_AR = ZoneInfo("America/Argentina/Buenos_Aires")


def _make_equipo(id_equipo=1, nombre="Club X", escudo=None, pais="Argentina", estadio=None):
    equipo = MagicMock()
    equipo.id_equipo = id_equipo
    equipo.espn_id = "espn-1"
    equipo.nombre = nombre
    equipo.escudo_url = escudo
    equipo.pais = pais
    equipo.estadio = estadio
    equipo.director_tecnico = "DT"
    return equipo


def _make_posicion(
    posicion=3,
    puntos=10,
    jugados=6,
    ganados=3,
    empatados=1,
    perdidos=2,
    gf=8,
    gc=5,
    dg=3,
    forma="WDL",
    comp_nombre="Liga Profesional",
):
    pos = MagicMock()
    pos.posicion = posicion
    pos.puntos = puntos
    pos.jugados = jugados
    pos.ganados = ganados
    pos.empatados = empatados
    pos.perdidos = perdidos
    pos.goles_favor = gf
    pos.goles_contra = gc
    pos.diferencia_gol = dg
    pos.forma = forma
    comp = MagicMock()
    comp.nombre = comp_nombre
    pos.competicion = comp
    return pos


def _make_partido(
    id_partido,
    hora,
    estado,
    es_local,
    rival_nombre,
    rival_escudo,
    res_eq=None,
    res_riv=None,
    comp_nombre="Copa",
    equipo_id=1,
):
    m = MagicMock()
    m.id_partido = id_partido
    m.hora_inicio = hora
    m.estado = estado
    m.competicion = MagicMock()
    m.competicion.nombre = comp_nombre

    local = MagicMock()
    local.id_equipo = equipo_id if es_local else 99
    local.nombre = "Club X" if es_local else rival_nombre
    local.escudo_url = "https://local.png" if es_local else rival_escudo

    visitante = MagicMock()
    visitante.id_equipo = 99 if es_local else equipo_id
    visitante.nombre = rival_nombre if es_local else "Club X"
    visitante.escudo_url = rival_escudo if es_local else "https://local.png"

    j1 = MagicMock()
    j1.tipo = "local"
    j1.equipo = local
    j2 = MagicMock()
    j2.tipo = "visitante"
    j2.equipo = visitante
    m.juega = [j1, j2]

    m.resultado_local = res_eq if es_local else res_riv
    m.resultado_visitante = res_riv if es_local else res_eq
    return m


@pytest.fixture
def service(mock_session):
    with (
        patch("app.services.team_service.EquipoRepository") as mock_equipo_repo,
        patch("app.services.team_service.PosicionRepository") as mock_posicion_repo,
    ):
        mock_equipo_repo.return_value.get = AsyncMock()
        mock_posicion_repo.return_value.get_latest_by_equipo = AsyncMock()
        svc = TeamService(mock_session)
        svc.equipo_repo = mock_equipo_repo.return_value
        svc.posicion_repo = mock_posicion_repo.return_value
        yield svc


@pytest.mark.asyncio
async def test_get_team_overview_equipo_inexistente(service):
    """Equipo no encontrado -> None."""
    service.equipo_repo.get = AsyncMock(return_value=None)
    data = await service.get_team_overview(999)
    assert data is None


@pytest.mark.asyncio
async def test_get_team_overview_sin_tabla_ni_partidos(service):
    """Equipo sin posicion ni partidos -> no falla, devuelve None / []."""
    equipo = _make_equipo()
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.posicion_repo.get_latest_by_equipo = AsyncMock(return_value=None)

    # _jugadores, _recent_matches, _upcoming_matches, _noticias usan session.execute
    mock_result = MagicMock()
    mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    service.session.execute = AsyncMock(return_value=mock_result)

    data = await service.get_team_overview(1)
    assert data is not None
    assert data["id_equipo"] == 1
    assert data["nombre"] == "Club X"
    assert data["posicion_actual"] is None
    assert data["proximos_partidos"] == []
    assert data["ultimos_resultados"] == []
    assert data["noticias"] == []
    assert data["tiene_jugadores"] is False


@pytest.mark.asyncio
async def test_get_team_overview_con_posicion_y_partidos(service):
    """Mapeo real de posicion_actual y partidos (proximos + ultimos con resultado)."""
    equipo = _make_equipo(estadio="Estadio X")
    posicion = _make_posicion()
    service.equipo_repo.get = AsyncMock(return_value=equipo)
    service.posicion_repo.get_latest_by_equipo = AsyncMock(return_value=posicion)

    ahora = datetime(2026, 1, 20, 20, 0, 0, tzinfo=TZ_AR)
    pasado = datetime(2026, 1, 15, 18, 0, 0, tzinfo=TZ_AR)

    proximos_list = [
        _make_partido(100, ahora, "programado", True, "Rival A", "https://rival-a.png"),
    ]
    ultimos_list = [
        _make_partido(
            101,
            pasado,
            "finalizado",
            False,
            "Rival B",
            "https://rival-b.png",
            res_eq=2,
            res_riv=1,
        ),
        _make_partido(
            102,
            pasado,
            "finalizado",
            True,
            "Rival C",
            "https://rival-c.png",
            res_eq=0,
            res_riv=2,
        ),
        _make_partido(
            103,
            pasado,
            "finalizado",
            False,
            "Rival D",
            "https://rival-d.png",
            res_eq=1,
            res_riv=1,
        ),
    ]

    service._recent_matches = AsyncMock(
        return_value=[service._format_match(m, 1) for m in ultimos_list]
    )
    service._upcoming_matches = AsyncMock(
        return_value=[service._format_match(m, 1) for m in proximos_list]
    )

    # _jugadores y _noticias usan session.execute -> devolver vacio
    mock_result = MagicMock()
    mock_result.scalars = MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    service.session.execute = AsyncMock(return_value=mock_result)

    data = await service.get_team_overview(1)

    assert data["posicion_actual"] is not None
    pa = data["posicion_actual"]
    assert pa["posicion"] == 3
    assert pa["competicion"] == "Liga Profesional"
    assert pa["pj"] == 6
    assert pa["g"] == 3
    assert pa["e"] == 1
    assert pa["p"] == 2
    assert pa["gf"] == 8
    assert pa["gc"] == 5
    assert pa["dg"] == 3
    assert pa["pts"] == 10

    proximos = data["proximos_partidos"]
    assert len(proximos) == 1
    assert proximos[0]["id_partido"] == 100
    assert proximos[0]["es_local"] is True
    assert proximos[0]["rival_nombre"] == "Rival A"
    assert proximos[0]["estado"] == "programado"
    assert proximos[0]["resultado"] is None

    ultimos = data["ultimos_resultados"]
    assert len(ultimos) == 3
    resultados = {u["id_partido"]: u for u in ultimos}
    assert resultados[101]["resultado"] == "G"  # visitante gano 2-1
    assert resultados[101]["es_local"] is False
    assert resultados[102]["resultado"] == "P"  # local perdio 0-2
    assert resultados[102]["es_local"] is True
    assert resultados[103]["resultado"] == "E"  # visitante empate 1-1
    assert resultados[103]["es_local"] is False


def test_resultado_desde_perspectiva_local_y_visitante():
    """Calculo de resultado G/E/P desde la perspectiva del team_id consultado."""
    svc = TeamService.__new__(TeamService)

    # Local gana 3-0, equipo consultado es local (id 1) -> G
    m = _make_partido(
        1,
        datetime(2026, 1, 1, tzinfo=TZ_AR),
        "finalizado",
        True,
        "R",
        None,
        res_eq=3,
        res_riv=0,
        equipo_id=1,
    )
    assert svc._format_match(m, 1)["resultado"] == "G"
    assert svc._format_match(m, 1)["es_local"] is True

    # Visitante pierde 0-3 (equipo consultado es visitante id 20, hizo 0 goles, rival hizo 3) -> P
    m2 = _make_partido(
        2,
        datetime(2026, 1, 1, tzinfo=TZ_AR),
        "finalizado",
        False,
        "R",
        None,
        res_eq=0,
        res_riv=3,
        equipo_id=20,
    )
    r = svc._format_match(m2, 20)
    assert r["resultado"] == "P"
    assert r["es_local"] is False
    assert r["goles_equipo"] == 0
    assert r["goles_rival"] == 3

    # Visitante gana 3-0 (equipo consultado es visitante id 20, hizo 3 goles) -> G
    m5 = _make_partido(
        5,
        datetime(2026, 1, 1, tzinfo=TZ_AR),
        "finalizado",
        False,
        "R",
        None,
        res_eq=3,
        res_riv=0,
        equipo_id=20,
    )
    assert svc._format_match(m5, 20)["resultado"] == "G"
    assert svc._format_match(m5, 20)["es_local"] is False

    # Empate 2-2
    m3 = _make_partido(
        3,
        datetime(2026, 1, 1, tzinfo=TZ_AR),
        "finalizado",
        True,
        "R",
        None,
        res_eq=2,
        res_riv=2,
        equipo_id=1,
    )
    assert svc._format_match(m3, 1)["resultado"] == "E"

    # Partido programado (sin resultado) -> None
    m4 = _make_partido(
        4,
        datetime(2026, 1, 1, tzinfo=TZ_AR),
        "programado",
        True,
        "R",
        None,
        equipo_id=1,
    )
    assert svc._format_match(m4, 1)["resultado"] is None
