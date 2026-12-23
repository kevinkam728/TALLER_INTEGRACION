"""Tests unitarios para MatchDetailService (sin DB ni red)."""

import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.exceptions import NotFoundError
from app.integrations.espn.mapper import ESPNSummaryDTO, map_h2h, map_summary
from app.schemas.match import H2HItemDTO
from app.services.enrichment_merge import (
    METADATA_KEY,
    detalles_completos,
    intentos_incompletos,
    merge_detalles,
    motivo_cache,
)
from app.services.enrichment_service import EnrichmentService
from app.services.match_detail_service import MatchDetailService
from app.services.sync_service import SyncService, _es_partido_real


@pytest.fixture
def service(mock_session):
    mock_session_ctx = AsyncMock()
    mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_ctx.__aexit__ = AsyncMock(return_value=False)
    session_factory = MagicMock(return_value=mock_session_ctx)
    with (
        patch("app.services.match_detail_service.PartidoRepository") as mock_partido_repo,
        patch("app.services.match_detail_service.PosicionRepository") as mock_posicion_repo,
    ):
        svc = MatchDetailService(session_factory)
        pr = mock_partido_repo.return_value
        po = mock_posicion_repo.return_value
        pr.get_with_details = AsyncMock(return_value=None)
        pr.get_partidos_finalizados_por_equipo = AsyncMock(return_value=[])
        pr.get_partidos_h2h = AsyncMock(return_value=[])
        po.get_by_competicion_equipo = AsyncMock(return_value=None)
        svc._partido_repo = pr
        svc._posicion_repo = po
        yield svc, pr, po


def _partido_mock(id_partido=1, detalles=None, estado="finalizado"):
    local = MagicMock(id_equipo=1, tipo="local")
    local.equipo = MagicMock(
        id_equipo=1, espn_id="e1", nombre="Local", escudo_url="https://l.png", pais="Arg"
    )
    visitante = MagicMock(id_equipo=2, tipo="visitante")
    visitante.equipo = MagicMock(
        id_equipo=2, espn_id="e2", nombre="Visitante", escudo_url="https://v.png", pais="Arg"
    )

    ev = MagicMock()
    ev.nro_evento = 1
    ev.espn_event_key = "45_gol_local_saka"
    ev.tipo = "gol"
    ev.descripcion = "Gol de Saka"
    ev.minuto = 45
    ev.origen = "local"
    ev.fecha_registro = datetime.datetime(2026, 1, 15, 15, 45, tzinfo=datetime.UTC)

    hist = MagicMock()
    hist.timestamp = datetime.datetime(2026, 1, 15, 16, 0, tzinfo=datetime.UTC)
    hist.prob_local = 0.5
    hist.prob_visitante = 0.3
    hist.prob_empate = 0.2

    comp = MagicMock()
    comp.id_competicion = 10
    comp.espn_slug = "eng.1"
    comp.nombre = "Premier League"
    comp.temporada = 2026
    comp.pais = "Inglaterra"
    comp.logo_url = "https://logo.png"

    p = MagicMock()
    p.id_partido = id_partido
    p.id_competicion = 10
    p.espn_id = "espn_123"
    p.hora_inicio = datetime.datetime(2026, 1, 15, 15, 0, tzinfo=datetime.UTC)
    p.estado = estado
    p.resultado_local = 2
    p.resultado_visitante = 1
    p.minuto_juego = 90
    p.arbitro = "Arbitro"
    p.jornada = "Fecha 5"
    p.detalles_avanzados = detalles or {}
    p.juega = [local, visitante]
    p.eventos = [ev]
    p.historial = [hist]
    p.competicion = comp
    return p


def _posiciones_equipos(pos_local=None, pos_visitante=None):
    if pos_local is not None:
        pl = MagicMock()
        pl.posicion = pos_local
    else:
        pl = None
    if pos_visitante is not None:
        pv = MagicMock()
        pv.posicion = pos_visitante
    else:
        pv = None
    return pl, pv


@pytest.mark.asyncio
async def test_detalle_completo_con_estadisticas_y_alineaciones(service):
    svc, repo_partido, repo_posicion = service
    pl, pv = _posiciones_equipos(1, 4)
    repo_partido.get_with_details = AsyncMock(
        return_value=_partido_mock(
            detalles={
                "estadisticas": {
                    "1": {
                        "posesion": "55",
                        "remates_totales": "12",
                        "remates_al_arco": "5",
                        "pases_precisos": "420",
                        "faltas": 0,
                    },
                    "2": {"posesion": "45", "remates_totales": "8", "remates_al_arco": "3"},
                },
                "formaciones": {
                    "1": {
                        "esquema": "4-3-3",
                        "titulares": [
                            {"nombre": "Ramsdale", "dorsal": "1", "posicion": "GK"},
                            {"nombre": "Saka", "dorsal": "7", "posicion": "RW"},
                        ],
                        "suplentes": [
                            {"nombre": "Nketiah", "dorsal": "14", "posicion": "FW"},
                        ],
                    },
                    "2": {
                        "esquema": "4-2-3-1",
                        "titulares": [
                            {"nombre": "Kepa", "dorsal": "1", "posicion": "GK"},
                        ],
                        "suplentes": [],
                    },
                },
            }
        )
    )
    repo_posicion.get_by_competicion_equipo = AsyncMock(side_effect=[pl, pv])

    detalle = await svc.get_detail(1)

    assert detalle is not None
    assert detalle.id_partido == 1
    assert detalle.estado == "finalizado"
    assert detalle.resultado_local == 2
    assert detalle.resultado_visitante == 1
    assert detalle.arbitro == "Arbitro"
    assert len(detalle.juega) == 2
    assert len(detalle.eventos) == 1
    assert detalle.eventos[0].tipo == "gol"
    assert detalle.eventos[0].minuto == 45
    # Estadísticas
    assert len(detalle.estadisticas) == 12
    posesion = next(s for s in detalle.estadisticas if s.nombre == "Posesión")
    assert posesion.valor_local == "55"
    assert posesion.valor_visitante == "45"
    pases_precisos = next(s for s in detalle.estadisticas if s.nombre == "Pases precisos")
    assert pases_precisos.valor_local == "420"
    faltas = next(s for s in detalle.estadisticas if s.nombre == "Faltas")
    assert faltas.valor_local == 0  # el 0 real no se pierde
    # Alineaciones
    assert "local" in detalle.alineaciones
    assert detalle.alineaciones["local"].esquema == "4-3-3"
    assert len(detalle.alineaciones["local"].titulares) == 2
    assert detalle.alineaciones["local"].titulares[0].nombre == "Ramsdale"
    assert len(detalle.alineaciones["local"].suplentes) == 1
    assert "visitante" in detalle.alineaciones
    assert detalle.alineaciones["visitante"].esquema == "4-2-3-1"
    # Contexto
    assert detalle.contexto.posicion_local == 1
    assert detalle.contexto.posicion_visitante == 4


@pytest.mark.asyncio
async def test_detalle_sin_estadisticas_ni_alineaciones(service):
    svc, repo_partido, repo_posicion = service
    repo_partido.get_with_details = AsyncMock(return_value=_partido_mock(detalles=None))
    repo_posicion.get_by_competicion_equipo = AsyncMock(return_value=None)

    detalle = await svc.get_detail(1)

    assert detalle is not None
    assert detalle.estadisticas == []
    assert detalle.alineaciones == {}
    assert detalle.contexto is not None
    assert detalle.contexto.posicion_local is None
    assert detalle.contexto.posicion_visitante is None


@pytest.mark.asyncio
async def test_partido_inexistente_retorna_none(service):
    svc, repo_partido, repo_posicion = service
    repo_partido.get_with_details = AsyncMock(return_value=None)

    detalle = await svc.get_detail(999)
    assert detalle is None


@pytest.mark.asyncio
async def test_racha_gep_desde_partidos_mockeados(service):
    svc, repo_partido, repo_posicion = service
    repo_posicion.get_by_competicion_equipo = AsyncMock(return_value=None)

    # Partido local gana 2-1
    p1 = _partido_mock(id_partido=1, estado="finalizado")
    p1.resultado_local = 2
    p1.resultado_visitante = 1
    # Partido visitante pierde 0-1 (el equipo es visitante, goles_equipo=0, rival=1 -> P)
    p2 = _partido_mock(id_partido=2, estado="finalizado")
    p2.resultado_local = 1
    p2.resultado_visitante = 0
    # Partido empatado 1-1
    p3 = _partido_mock(id_partido=3, estado="finalizado")
    p3.resultado_local = 1
    p3.resultado_visitante = 1

    repo_partido.get_partidos_finalizados_por_equipo = AsyncMock(return_value=[p1, p2, p3])
    racha = await svc._racha_equipo(repo_partido, 1)
    assert racha == "G-G-E"


@pytest.mark.asyncio
async def test_h2h_desde_partidos_mockeados(service):
    svc, repo_partido, repo_posicion = service
    repo_posicion.get_by_competicion_equipo = AsyncMock(return_value=None)
    repo_partido.get_with_details = AsyncMock(return_value=_partido_mock(id_partido=1))
    p1 = _partido_mock(id_partido=1)
    repo_partido.get_partidos_h2h = AsyncMock(return_value=[p1])

    detalle = await svc.get_detail(1)
    assert detalle is not None
    assert len(detalle.contexto.h2h) == 1
    assert detalle.contexto.h2h[0].id_partido == 1


def test_mapeo_summary_espn_sin_dicts_crudos():
    """Verifica que map_summary del mapper no propaga dicts crudos de ESPN.

    Valida valores reales (p. ej. "55" para posesión) y que las claves de
    estadística se normalicen a minúscula + mapeo de dominio.
    """
    raw = {
        "keyEvents": [
            {
                "id": "evt-1",
                "type": {"text": "Goal", "type": "goal"},
                "text": "Gol de Saka",
                "clock": {"value": 2700.0, "displayValue": "45'"},
                "athletes": [{"displayName": "Saka"}],
            }
        ],
        "plays": {
            "items": [
                {
                    "type": {"text": "Yellow card"},
                    "text": "Tarjeta amarilla",
                    "clock": {"displayValue": "67'"},
                    "team": {"id": "1"},
                    "athletes": [{"displayName": "Saliba"}],
                }
            ]
        },
        "boxscore": {
            "teams": [
                {
                    "team": {"id": "1"},
                    "statistics": [
                        {"name": "possessionPct", "value": None, "displayValue": "55"},
                        {"name": "totalShots", "value": "12", "displayValue": None},
                        {"name": "shotsOnTarget", "value": 5, "displayValue": "5"},
                        {"name": "foulsCommitted", "value": 0, "displayValue": "0"},
                        {"name": "accuratePasses", "value": "420"},
                    ],
                },
                {
                    "team": {"id": "2"},
                    "statistics": [
                        {"name": "possessionPct", "value": None, "displayValue": "45"},
                        {"name": "totalShots", "value": "8"},
                        {"name": "shotsOnTarget", "value": "0"},
                    ],
                },
            ]
        },
        "rosters": [
            {
                "team": {"id": "1"},
                "formation": "4-3-3",
                "athletes": [
                    {
                        "displayName": "Ramsdale",
                        "jersey": "1",
                        "position": {"abbreviation": "GK"},
                        "starter": True,
                    },
                    {
                        "displayName": "Saka",
                        "jersey": "7",
                        "position": {"abbreviation": "RW"},
                        "starter": True,
                    },
                ],
            }
        ],
    }
    dto = ESPNSummaryDTO(**raw)
    equipo_map = {"1": 1, "2": 2}
    resultado = map_summary(dto, 1, equipo_map)

    # Estructura tipada, no dict crudo de ESPN
    assert set(resultado.keys()) == {"eventos", "estadisticas", "formaciones"}

    # Eventos: keyEvents tiene prioridad sobre plays (1 evento de keyEvents)
    assert len(resultado["eventos"]) == 1
    ev = resultado["eventos"][0]
    assert ev["tipo"] == "gol"
    assert ev["minuto"] == 45
    assert ev["descripcion"] == "Gol de Saka"
    assert "saka" in ev["espn_event_key"]

    # Estadísticas: clave str(id_equipo) (consistente con JSONB), valor real no None
    assert "1" in resultado["estadisticas"]
    stats = resultado["estadisticas"]["1"]
    assert isinstance(stats, dict)
    assert stats["posesion"] == "55"
    assert stats["remates_totales"] == "12"
    assert stats["remates_al_arco"] == 5
    assert stats["pases_precisos"] == "420"
    # Un 0 real no se descarta (value=0)
    assert stats["faltas"] == 0
    assert "2" in resultado["estadisticas"]
    assert resultado["estadisticas"]["2"]["posesion"] == "45"
    assert resultado["estadisticas"]["2"]["remates_al_arco"] == "0"

    # Formaciones: roster parseado con titulares y esquema
    assert "1" in resultado["formaciones"]
    formacion = resultado["formaciones"]["1"]
    assert formacion["esquema"] == "4-3-3"
    assert len(formacion["titulares"]) == 2
    assert formacion["titulares"][0]["nombre"] == "Ramsdale"
    assert formacion["titulares"][0]["dorsal"] == "1"
    assert formacion["titulares"][0]["posicion"] == "GK"
    assert formacion["suplentes"] == []

    # Equipo sin roster -> no aparece en formaciones
    assert "2" not in resultado["formaciones"]


def test_map_summary_key_events_sin_text_ni_team_y_con_participants():
    raw = {
        "keyEvents": [
            {"type": {"text": "Kickoff"}, "clock": {"displayValue": ""}},
            {
                "type": {"text": "Goal"},
                "text": None,
                "team": {"id": "1"},
                "participants": [{"athlete": {"displayName": "Saka"}}],
                "clock": {"value": 2700.0, "displayValue": ""},
            },
        ]
    }
    dto = ESPNSummaryDTO(**raw)
    resultado = map_summary(dto, 1, {"1": 1, "2": 2})

    eventos = resultado["eventos"]
    assert len(eventos) == 2
    assert eventos[0]["tipo"] == "inicio"
    assert eventos[0]["minuto"] == 0
    assert eventos[0]["descripcion"] == "Kickoff"
    assert eventos[0]["origen"] == "neutral"
    assert eventos[0]["espn_event_key"] == "0_inicio_neutral_desconocido"

    assert eventos[1]["tipo"] == "gol"
    assert eventos[1]["minuto"] == 45
    assert eventos[1]["descripcion"] == "Goal"
    assert "saka" in eventos[1]["espn_event_key"]


def test_map_summary_key_events_clasifica_visitante_y_tipo_compuesto():
    raw = {
        "keyEvents": [
            {
                "type": {"text": "Goal - Header"},
                "text": "Alysson (Aston Villa) Goal - Header at 9'",
                "clock": {"value": 540.0, "displayValue": "9'"},
                "athletes": [{"displayName": "Alysson"}],
            },
            {
                "type": {"text": "Yellow Card"},
                "text": "Yellow card for Palmer",
                "team": {"id": "10"},
                "clock": {"displayValue": "21'"},
            },
            {
                "type": {"text": "Kickoff"},
                "text": "Kickoff",
                "clock": {"displayValue": "0'"},
            },
        ]
    }
    dto = ESPNSummaryDTO(**raw)
    resultado = map_summary(
        dto,
        1,
        {"10": 1, "20": 2},
        equipo_lados={"10": "local", "20": "visitante"},
        nombres_equipos={"Chelsea": "local", "Aston Villa": "visitante"},
    )
    eventos = resultado["eventos"]

    assert eventos[0]["tipo"] == "gol"
    assert eventos[0]["origen"] == "visitante"
    assert eventos[0]["minuto"] == 9
    assert eventos[1]["tipo"] == "tarjeta_amarilla"
    assert eventos[1]["origen"] == "local"
    assert eventos[2]["tipo"] == "inicio"
    assert eventos[2]["origen"] == "neutral"


def test_map_summary_fallback_a_plays_si_key_events_no_aporta():
    raw = {
        "keyEvents": [None, "basura"],
        "plays": {
            "items": [
                {
                    "type": {"text": "Yellow card"},
                    "text": "Amarilla",
                    "clock": {"displayValue": "67'"},
                    "team": {"id": "1"},
                    "athletes": [{"displayName": "Saliba"}],
                }
            ]
        },
    }
    dto = ESPNSummaryDTO(**raw)
    resultado = map_summary(dto, 1, {"1": 1})
    assert len(resultado["eventos"]) == 1
    assert resultado["eventos"][0]["tipo"] == "tarjeta_amarilla"
    assert resultado["eventos"][0]["minuto"] == 67


def test_map_summary_rosters_solo_con_formation():
    raw = {
        "rosters": [
            {"team": {"id": "1"}, "formation": "4-2-3-1", "athletes": []},
        ]
    }
    dto = ESPNSummaryDTO(**raw)
    resultado = map_summary(dto, 1, {"1": 1})
    assert resultado["formaciones"]["1"] == {
        "esquema": "4-2-3-1",
        "titulares": [],
        "suplentes": [],
    }


def test_map_summary_rosters_formato_real_roster_anidado():
    raw = {
        "rosters": [
            {
                "team": {"id": "1"},
                "formation": "4-2-3-1",
                "roster": [
                    {
                        "starter": True,
                        "jersey": "1",
                        "athlete": {"displayName": "Donnarumma"},
                        "position": {"abbreviation": "G"},
                    },
                    {
                        "starter": False,
                        "jersey": "9",
                        "athlete": {"displayName": "Ramos"},
                        "position": {"abbreviation": "FWD"},
                    },
                ],
            }
        ]
    }
    dto = ESPNSummaryDTO(**raw)
    resultado = map_summary(dto, 1, {"1": 1})
    formacion = resultado["formaciones"]["1"]
    assert formacion["esquema"] == "4-2-3-1"
    assert formacion["titulares"] == [{"nombre": "Donnarumma", "dorsal": "1", "posicion": "G"}]
    assert formacion["suplentes"] == [{"nombre": "Ramos", "dorsal": "9", "posicion": "FWD"}]


def test_map_summary_shotsontarget_y_valor_cero():
    raw = {
        "boxscore": {
            "teams": [
                {
                    "team": {"id": "1"},
                    "statistics": [{"name": "shotsOnTarget", "value": "0"}],
                }
            ]
        }
    }
    dto = ESPNSummaryDTO(**raw)
    resultado = map_summary(dto, 1, {"1": 1})
    assert resultado["estadisticas"]["1"]["remates_al_arco"] == "0"


@pytest.mark.asyncio
async def test_detalle_lee_claves_int_y_valores_cero():
    detalles = {
        "estadisticas": {
            1: {"posesion": 0, "remates_al_arco": "0"},
            2: {"posesion": "0"},
        },
        "formaciones": {
            1: {"esquema": "4-3-3", "titulares": [], "suplentes": []},
        },
    }
    stats = MatchDetailService._map_estadisticas(detalles, 1, 2)
    posesion = next(s for s in stats if s.nombre == "Posesión")
    assert posesion.valor_local == 0
    assert posesion.valor_visitante == "0"
    remates = next(s for s in stats if s.nombre == "Tiros al arco")
    assert remates.valor_local == "0"

    alineaciones = MatchDetailService._map_alineaciones(detalles, 1, 2)
    assert alineaciones["local"].esquema == "4-3-3"
    assert "visitante" not in alineaciones


@pytest.mark.asyncio
async def test_enrichment_merge_no_destructivo_e_idempotente():
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session_factory = MagicMock(return_value=session)

    juega_local = MagicMock(id_equipo=1)
    juega_local.equipo = MagicMock(espn_id="10")
    juega_visitante = MagicMock(id_equipo=2)
    juega_visitante.equipo = MagicMock(espn_id="20")

    partido = MagicMock()
    partido.id_partido = 1
    partido.id_competicion = 10
    partido.espn_id = "espn_1"
    partido.estado = "en_juego"
    partido.enriquecido_at = None
    partido.juega = [juega_local, juega_visitante]
    partido.detalles_avanzados = {
        "estadisticas": {
            "1": {"posesion": "60", "remates_al_arco": "4"},
            2: {"posesion": "40"},
        },
        "formaciones": {
            "1": {
                "esquema": "4-3-3",
                "titulares": [{"nombre": "Ramsdale"}],
                "suplentes": [],
            }
        },
        "otra": {"x": 1},
    }

    payload = {
        "boxscore": {
            "teams": [
                {"team": {"id": "10"}, "statistics": []},
                {
                    "team": {"id": "20"},
                    "statistics": [{"name": "shotsOnTarget", "value": 0}],
                },
            ]
        },
        "rosters": [
            {"team": {"id": "10"}, "formation": "3-5-2", "athletes": []},
        ],
        "keyEvents": [
            {"type": {"text": "Kickoff"}, "clock": {"displayValue": ""}},
        ],
    }

    async def _fake_update(pid, data):
        partido.detalles_avanzados = data.get("detalles_avanzados")
        partido.enriquecido_at = data.get("enriquecido_at")

    with (
        patch("app.services.enrichment_service.PartidoRepository") as pr_cls,
        patch("app.services.enrichment_service.CompeticionRepository") as comp_cls,
        patch("app.services.enrichment_service.EventoRepository") as ev_cls,
        patch("app.services.enrichment_service.EquipoRepository"),
        patch("app.services.enrichment_service.AuditoriaRepository") as aud_cls,
        patch("app.services.enrichment_service.ESPNClient") as espn_cls,
    ):
        pr = pr_cls.return_value
        pr.get_with_details = AsyncMock(return_value=partido)
        pr.update = AsyncMock(side_effect=_fake_update)

        comp_cls.return_value.get = AsyncMock(return_value=MagicMock(espn_slug="eng.1"))

        ev = ev_cls.return_value
        ev.exists_by_key = AsyncMock(side_effect=[False, True])
        ev.get_next_nro_evento = AsyncMock(return_value=1)
        ev.upsert_by_event_key = AsyncMock()

        aud_cls.return_value.log = AsyncMock()

        client = AsyncMock()
        client.fetch_match_summary = AsyncMock(return_value=payload)
        espn_cls.return_value.__aenter__ = AsyncMock(return_value=client)
        espn_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        svc = EnrichmentService(session_factory)
        primera = await svc.enrich_match(1, force=True)
        segunda = await svc.enrich_match(1, force=True)

    assert primera["eventos_nuevos"] == 1
    assert segunda["eventos_nuevos"] == 0
    assert ev.upsert_by_event_key.await_count == 1

    detalles = partido.detalles_avanzados
    # Stats previas del equipo 1 se conservan (el boxscore vino vacío)
    assert detalles["estadisticas"]["1"] == {"posesion": "60", "remates_al_arco": "4"}
    # El 0 real del equipo 2 se guarda con clave str y conserva métricas previas
    assert detalles["estadisticas"]["2"] == {"posesion": "40", "remates_al_arco": 0}
    assert all(isinstance(k, str) for k in detalles["estadisticas"])
    # Formación con solo esquema actualiza esquema pero conserva titulares previos
    assert detalles["formaciones"]["1"]["esquema"] == "3-5-2"
    assert detalles["formaciones"]["1"]["titulares"] == [{"nombre": "Ramsdale"}]
    assert all(isinstance(k, str) for k in detalles["formaciones"])
    # Otras claves del JSONB se preservan
    assert detalles["otra"] == {"x": 1}


@pytest.mark.asyncio
async def test_enrichment_partido_inexistente_lanza_not_found():
    session = MagicMock()
    session.rollback = AsyncMock()
    session.commit = AsyncMock()
    session.close = AsyncMock()
    with (
        patch("app.services.enrichment_service.PartidoRepository") as pr_cls,
        patch("app.services.enrichment_service.AuditoriaRepository") as aud_cls,
    ):
        pr_cls.return_value.get_with_details = AsyncMock(return_value=None)
        aud_cls.return_value.log = AsyncMock()
        svc = EnrichmentService(MagicMock(return_value=session))
        with pytest.raises(NotFoundError):
            await svc.enrich_match(999, force=True)


# ---------------------------------------------------------------------------
# H2H desde ESPN seasonseries
# ---------------------------------------------------------------------------
def test_map_h2h_desde_seasonseries():
    raw = {
        "seasonseries": [
            {
                "type": "head-to-head",
                "title": "Hull City vs. Tottenham Hotspur",
                "summary": "TOT leads series 4-0-1",
                "seriesScore": "0-1-4",
                "events": [
                    {
                        "id": "450635",
                        "date": "2017-05-21T14:00:00Z",
                        "status": "post",
                        "statusType": {
                            "name": "STATUS_FULL_TIME",
                            "state": "post",
                            "completed": True,
                        },
                        "competitors": [
                            {
                                "homeAway": "home",
                                "team": {
                                    "id": "306",
                                    "displayName": "Hull City",
                                    "shortDisplayName": "HULL",
                                },
                                "score": "1",
                            },
                            {
                                "homeAway": "away",
                                "team": {
                                    "id": "367",
                                    "displayName": "Tottenham Hotspur",
                                    "shortDisplayName": "TOT",
                                },
                                "score": "7",
                            },
                        ],
                    },
                    {
                        "id": "450848",
                        "date": "2016-12-14T20:00:00Z",
                        "status": "post",
                        "statusType": {
                            "name": "STATUS_FULL_TIME",
                            "state": "post",
                            "completed": True,
                        },
                        "competitors": [
                            {
                                "homeAway": "home",
                                "team": {"id": "306", "displayName": "Hull City"},
                                "score": "2",
                            },
                            {
                                "homeAway": "away",
                                "team": {"id": "367", "displayName": "Tottenham Hotspur"},
                                "score": "2",
                            },
                        ],
                    },
                    {
                        "id": "evt-no-completado",
                        "date": "2020-01-01T00:00:00Z",
                        "status": "pre",
                        "statusType": {
                            "name": "STATUS_SCHEDULED",
                            "state": "pre",
                            "completed": False,
                        },
                        "competitors": [
                            {
                                "homeAway": "home",
                                "team": {"id": "306", "displayName": "Hull City"},
                                "score": None,
                            },
                            {
                                "homeAway": "away",
                                "team": {"id": "367", "displayName": "Tottenham Hotspur"},
                                "score": None,
                            },
                        ],
                    },
                ],
            }
        ]
    }
    dto = ESPNSummaryDTO(**raw)
    h2h = map_h2h(dto)

    # Solo eventos completados (2 de 3)
    assert len(h2h) == 2

    primero = h2h[0]
    assert primero["espn_id"] == "450635"
    assert primero["fecha_hora"] == "2017-05-21T14:00:00Z"
    assert primero["estado"] == "post"
    assert primero["competidores"][0]["home_away"] == "home"
    assert primero["competidores"][0]["team_id"] == "306"
    assert primero["competidores"][0]["team_name"] == "Hull City"
    assert primero["competidores"][0]["score"] == 1
    assert primero["competidores"][1]["home_away"] == "away"
    assert primero["competidores"][1]["team_id"] == "367"
    assert primero["competidores"][1]["team_name"] == "Tottenham Hotspur"
    assert primero["competidores"][1]["score"] == 7

    segundo = h2h[1]
    assert segundo["espn_id"] == "450848"
    assert segundo["competidores"][0]["score"] == 2
    assert segundo["competidores"][1]["score"] == 2


def test_h2h_merge_no_destructivo_y_dedup_bd_vs_espn():
    """Verifica que el merge de h2h no destruye datos previos y deduplica BD vs ESPN."""
    svc = MatchDetailService  # solo usamos estáticos

    # Partido de BD (id_partido=1, fecha 2026-02-14, 1-1)
    bd = H2HItemDTO(
        id_partido=1,
        fecha_hora=datetime.datetime(2026, 2, 14, 13, 0, tzinfo=datetime.UTC),
        resultado_local=1,
        resultado_visitante=1,
        estado="finalizado",
        origen="bd",
        equipo_local="Espanyol",
        equipo_visitante="Celta Vigo",
    )
    # Partido de ESPN con misma fecha/marcador (debe dedupearse con el de BD)
    espn_duplicado = H2HItemDTO(
        id_partido=None,
        espn_id="748377",
        fecha_hora=datetime.datetime(2026, 2, 14, 13, 0, tzinfo=datetime.UTC),
        resultado_local=1,
        resultado_visitante=1,
        estado="finalizado",
        origen="espn",
        equipo_local="Espanyol",
        equipo_visitante="Celta Vigo",
    )
    # Partido de ESPN distinto (fecha 2025-11-30, 2-1) -> se agrega
    espn_nuevo = H2HItemDTO(
        id_partido=None,
        espn_id="748281",
        fecha_hora=datetime.datetime(2025, 11, 30, 17, 30, tzinfo=datetime.UTC),
        resultado_local=2,
        resultado_visitante=1,
        estado="finalizado",
        origen="espn",
        equipo_local="Espanyol",
        equipo_visitante="Celta Vigo",
    )

    combinado = svc._combinar_h2h([bd], [espn_duplicado, espn_nuevo], limit=5)
    # BD tiene prioridad; el duplicado de ESPN se descarta; el nuevo se agrega
    assert len(combinado) == 2
    assert combinado[0].id_partido == 1  # BD primero (más reciente)
    assert combinado[0].origen == "bd"
    espn_ids = [h.espn_id for h in combinado if h.origen == "espn"]
    assert "748281" in espn_ids
    assert "748377" not in espn_ids  # dedupeado por fecha/marcador


# ---------------------------------------------------------------------------
# Precisión de pases
# ---------------------------------------------------------------------------
def test_precision_pases_desde_pases_y_precisos():
    """213/289 -> 73.7%."""
    detalles = {
        "estadisticas": {
            1: {"pases": 289, "pases_precisos": 213, "posesion": 55},
            2: {"pases": 320, "pases_precisos": 289, "posesion": 45},
        }
    }
    stats = MatchDetailService._map_estadisticas(detalles, 1, 2)
    p_local = next(s for s in stats if s.nombre == "Precisión de pases")
    assert p_local.formato == "porcentaje"
    assert p_local.valor_local_display == "73.7%"
    stats_por_nombre = {s.nombre: s for s in stats}
    assert stats_por_nombre["Precisión de pases"].valor_visitante_display == "90.3%"


def test_precision_pases_fallback_ratio():
    """Ratio 0.7 -> 70.0% (ESPN fallback)."""
    detalles = {
        "estadisticas": {
            1: {"precision_pases": 0.7, "posesion": 55},
            2: {"precision_pases": 0.9, "posesion": 45},
        }
    }
    stats = MatchDetailService._map_estadisticas(detalles, 1, 2)
    stats_por_nombre = {s.nombre: s for s in stats}
    assert stats_por_nombre["Precisión de pases"].valor_local_display == "70.0%"
    assert stats_por_nombre["Precisión de pases"].valor_visitante_display == "90.0%"


# ---------------------------------------------------------------------------
# 0 real no se pierde; destacar_* no marca metricas negativas
# ---------------------------------------------------------------------------
def test_valor_cero_no_se_pierde_y_destacar_no_marca_negativas():
    detalles = {
        "estadisticas": {
            1: {
                "posesion": 55,
                "remates_totales": 12,
                "faltas": 0,
                "tarjetas_amarillas": 0,
                "offsides": 0,
                "tarjetas_rojas": 0,
            },
            2: {
                "posesion": 45,
                "remates_totales": 8,
                "faltas": 2,
                "tarjetas_amarillas": 1,
                "offsides": 1,
                "tarjetas_rojas": 0,
            },
        }
    }
    stats = MatchDetailService._map_estadisticas(detalles, 1, 2)
    por_nombre = {s.nombre: s for s in stats}

    # 0 real se conserva
    faltas = por_nombre["Faltas"]
    assert faltas.valor_local == 0
    assert faltas.valor_visitante == 2
    amarillas = por_nombre["Tarjetas amarillas"]
    assert amarillas.valor_local == 0
    assert amarillas.valor_visitante == 1

    # Metrica positiva: local tiene más posesión -> destacar_local
    posesion = por_nombre["Posesión"]
    assert posesion.destacar_local is True
    assert posesion.destacar_visita is False

    # Metricas negativas: NUNCA se destacan aunque uno tenga más
    assert faltas.destacar_local is False
    assert faltas.destacar_visita is False
    assert amarillas.destacar_local is False
    assert amarillas.destacar_visita is False
    assert por_nombre["Fueras de juego"].destacar_local is False
    assert por_nombre["Tarjetas rojas"].destacar_local is False


# ---------------------------------------------------------------------------
# H2H con nombres de equipo (BD y ESPN)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_h2h_puebla_equipos_local_visitante(service):
    svc, repo_partido, repo_posicion = service
    repo_posicion.get_by_competicion_equipo = AsyncMock(return_value=None)
    repo_partido.get_with_details = AsyncMock(
        return_value=_partido_mock(id_partido=1, detalles={"h2h": []})
    )
    # Partido de BD con equipos local/visitante cargados
    p_h2h = _partido_mock(id_partido=5, estado="finalizado")
    p_h2h.resultado_local = 2
    p_h2h.resultado_visitante = 1
    repo_partido.get_partidos_h2h = AsyncMock(return_value=[p_h2h])

    detalle = await svc.get_detail(1)
    h2h_bd = [h for h in detalle.contexto.h2h if h.origen == "bd"]
    assert len(h2h_bd) == 1
    assert h2h_bd[0].equipo_local == "Local"
    assert h2h_bd[0].equipo_visitante == "Visitante"


def test_h2h_desde_detalles_puebla_equipos_local_visitante():
    """El H2H de ESPN (detalles_avanzados.h2h) lleva nombres de equipo."""
    detalles = {
        "h2h": [
            {
                "espn_id": "450635",
                "fecha_hora": "2017-05-21T14:00:00Z",
                "estado": "post",
                "competidores": [
                    {"home_away": "home", "team_name": "Hull City", "score": 1},
                    {"home_away": "away", "team_name": "Tottenham Hotspur", "score": 7},
                ],
            }
        ]
    }
    h2h = MatchDetailService._h2h_desde_detalles(detalles)
    assert len(h2h) == 1
    assert h2h[0].origen == "espn"
    assert h2h[0].equipo_local == "Hull City"
    assert h2h[0].equipo_visitante == "Tottenham Hotspur"
    assert h2h[0].resultado_local == 1
    assert h2h[0].resultado_visitante == 7


# ---------------------------------------------------------------------------
# Auto-enriquecimiento: merge seguro, caché inteligente y barrido de pendientes
# ---------------------------------------------------------------------------
def test_merge_detalles_no_destructivo_y_copia_nueva():
    previos = {
        "estadisticas": {"1": {"posesion": "60", "remates_totales": "12"}},
        "formaciones": {
            "1": {
                "esquema": "4-3-3",
                "titulares": [{"nombre": "Ramsdale"}],
                "suplentes": [],
            }
        },
        "h2h": [{"espn_id": "h1", "fecha_hora": "2025-01-01T00:00:00Z"}],
        "otra": {"x": 1},
        METADATA_KEY: {"intentos_incompletos": 2},
    }
    snapshot = {
        "stats": dict(previos["estadisticas"]["1"]),
        "titulares": list(previos["formaciones"]["1"]["titulares"]),
        "h2h_ids": [h["espn_id"] for h in previos["h2h"]],
    }
    summary_data = {
        "estadisticas": {
            "1": {"posesion": "55"},
            "2": {"remates_al_arco": 0},
        },
        "formaciones": {"1": {"esquema": "3-5-2", "titulares": [], "suplentes": []}},
    }
    h2h_data = [
        {"espn_id": "h1", "fecha_hora": "2025-01-01T00:00:00Z"},
        {"espn_id": "h2", "fecha_hora": "2025-02-01T00:00:00Z"},
    ]

    detalles, completo = merge_detalles(previos, summary_data, h2h_data, contar_intento=True)

    # Copia nueva: el dict previo no se mutó
    assert previos["estadisticas"]["1"] == snapshot["stats"]
    assert previos["formaciones"]["1"]["titulares"] == snapshot["titulares"]
    assert [h["espn_id"] for h in previos["h2h"]] == snapshot["h2h_ids"]
    assert METADATA_KEY in previos

    # Merge de stats: actualiza posesión y conserva remates previos no informados
    assert detalles["estadisticas"]["1"] == {"posesion": "55", "remates_totales": "12"}
    assert detalles["estadisticas"]["2"] == {"remates_al_arco": 0}
    # Formación: cambia esquema sin perder titulares previos
    assert detalles["formaciones"]["1"]["esquema"] == "3-5-2"
    assert detalles["formaciones"]["1"]["titulares"] == [{"nombre": "Ramsdale"}]
    # H2H deduplicado por espn_id
    assert [h["espn_id"] for h in detalles["h2h"]] == ["h1", "h2"]
    # Otras claves preservadas y metadata limpia al quedar completo
    assert detalles["otra"] == {"x": 1}
    assert METADATA_KEY not in detalles
    assert completo is True
    assert detalles_completos(detalles) is True


def test_merge_incompleto_cuenta_intentos_y_respeta_force():
    previos = {
        "estadisticas": {"1": {"posesion": "50"}},
        METADATA_KEY: {"intentos_incompletos": 1},
    }
    summary_data = {"estadisticas": {"1": {"posesion": "52"}}, "formaciones": {}}

    uno, completo_uno = merge_detalles(previos, summary_data, [], contar_intento=True)
    assert completo_uno is False
    assert intentos_incompletos(uno) == 2
    assert uno[METADATA_KEY]["intentos_incompletos"] == 2

    dos, _ = merge_detalles(previos, summary_data, [], contar_intento=False)
    assert intentos_incompletos(dos) == 1  # force=True no incrementa el tope automático


def test_cache_reintento_permitido_si_incompleto_y_cooldown_vencido():
    ahora = datetime.datetime(2026, 12, 18, 12, 0, tzinfo=datetime.UTC)
    incompleto = {
        "estadisticas": {"1": {"posesion": "55"}},
        "formaciones": {},
        "h2h": [],
    }
    # Finalizado incompleto con cooldown vencido -> reintenta (None)
    assert (
        motivo_cache(
            estado="finalizado",
            enriquecido_at=ahora - datetime.timedelta(seconds=700),
            detalles=incompleto,
            live_ttl_seconds=60,
            retry_cooldown_seconds=600,
            max_attempts=3,
            ahora=ahora,
        )
        is None
    )
    # Cooldown aún vigente -> se devuelve caché
    msg_cooldown = motivo_cache(
        estado="finalizado",
        enriquecido_at=ahora - datetime.timedelta(seconds=120),
        detalles=incompleto,
        live_ttl_seconds=60,
        retry_cooldown_seconds=600,
        max_attempts=3,
        ahora=ahora,
    )
    assert msg_cooldown is not None
    assert "reintento en" in msg_cooldown

    # Tope de intentos alcanzado -> no reintenta más
    agotado = {**incompleto, METADATA_KEY: {"intentos_incompletos": 3}}
    msg_agotado = motivo_cache(
        estado="finalizado",
        enriquecido_at=ahora - datetime.timedelta(hours=5),
        detalles=agotado,
        live_ttl_seconds=60,
        retry_cooldown_seconds=600,
        max_attempts=3,
        ahora=ahora,
    )
    assert msg_agotado is not None
    assert "agotados" in msg_agotado

    # En juego: TTL de 60s se respeta y luego reintenta
    assert (
        motivo_cache(
            estado="en_juego",
            enriquecido_at=ahora - datetime.timedelta(seconds=30),
            detalles=incompleto,
            live_ttl_seconds=60,
            retry_cooldown_seconds=600,
            max_attempts=3,
            ahora=ahora,
        )
        is not None
    )
    assert (
        motivo_cache(
            estado="en_juego",
            enriquecido_at=ahora - datetime.timedelta(seconds=90),
            detalles=incompleto,
            live_ttl_seconds=60,
            retry_cooldown_seconds=600,
            max_attempts=3,
            ahora=ahora,
        )
        is None
    )


def test_es_partido_real_excluye_sim_y_vacios():
    assert _es_partido_real("401915615") is True
    assert _es_partido_real("sim_123") is False
    assert _es_partido_real("") is False
    assert _es_partido_real(None) is False


@pytest.mark.asyncio
async def test_sync_pending_enrichments_filtra_sim_y_aisla_errores():
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()

    def _cand(id_partido, espn_id):
        p = MagicMock()
        p.id_partido = id_partido
        p.espn_id = espn_id
        return p

    repo_partido = MagicMock()
    repo_partido.get_pending_enrichment_candidates = AsyncMock(
        return_value=[
            _cand(1, "sim_99"),
            _cand(2, "401"),  # ok
            _cand(3, "402"),  # error aislado
            _cand(4, ""),  # excluido
        ]
    )
    auditoria = MagicMock()
    auditoria.log = AsyncMock()
    repos = {
        "session": session,
        "partido": repo_partido,
        "auditoria": auditoria,
    }

    svc = SyncService(MagicMock())
    svc._get_repos = AsyncMock(return_value=repos)

    async def _fake_enrich(_repos, id_partido, *_args, **_kwargs):
        if id_partido == 3:
            raise RuntimeError
        return {"cached": False, "eventos_nuevos": 1}

    svc._enrich_match_internal = AsyncMock(side_effect=_fake_enrich)

    resultado = await svc.sync_pending_enrichments()

    # Sólo se intentaron los partidos reales (2 y 3); sim_* y vacío quedaron fuera
    llamados = [call.args[1] for call in svc._enrich_match_internal.await_args_list]
    assert sorted(llamados) == [2, 3]
    assert repo_partido.get_pending_enrichment_candidates.await_count == 1
    assert resultado["candidatos"] == 2
    assert resultado["enriquecidos"] == 1
    assert len(resultado["errores"]) == 1
    assert "Partido 3" in resultado["errores"][0]
    auditoria.log.assert_awaited()
    assert auditoria.log.await_args.args[1] == "sync_pending_enrichments"
    session.close.assert_awaited()
