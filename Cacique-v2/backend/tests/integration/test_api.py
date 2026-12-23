from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient

from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def setup_test_data(db_session):
    """Set up test data for API tests."""
    from app.repositories.competition import CompeticionRepository, LigaRepository
    from app.repositories.event import EventoRepository
    from app.repositories.historial import HistorialRepository
    from app.repositories.match import JuegaRepository, PartidoRepository
    from app.repositories.standing import PosicionRepository
    from app.repositories.team import EquipoRepository

    comp_repo = CompeticionRepository(db_session)
    liga_repo = LigaRepository(db_session)
    equipo_repo = EquipoRepository(db_session)
    partido_repo = PartidoRepository(db_session)
    juega_repo = JuegaRepository(db_session)
    evento_repo = EventoRepository(db_session)
    historial_repo = HistorialRepository(db_session)
    posicion_repo = PosicionRepository(db_session)

    # Competition
    comp = await comp_repo.upsert_by_espn_slug({
        "espn_slug": "api.test", "nombre": "API Test League", "temporada": 2026, "pais": "Testland"
    })
    await liga_repo.upsert(comp.id_competicion, 38, None)
    await db_session.flush()

    # Teams
    team1 = await equipo_repo.upsert_by_espn_id({
        "espn_id": "api_team1", "nombre": "Team Alpha", "pais": "Testland", "escudo_url": "https://example.com/a.png"
    })
    team2 = await equipo_repo.upsert_by_espn_id({
        "espn_id": "api_team2", "nombre": "Team Beta", "pais": "Testland", "escudo_url": "https://example.com/b.png"
    })
    await db_session.flush()

    # Match - scheduled
    now = datetime.now(UTC)
    match1 = await partido_repo.upsert_by_espn_id({
        "id_competicion": comp.id_competicion,
        "espn_id": "api_match1",
        "hora_inicio": now + timedelta(days=1),
        "estado": "programado",
    })
    await juega_repo.upsert(match1.id_partido, team1.id_equipo, "local")
    await juega_repo.upsert(match1.id_partido, team2.id_equipo, "visitante")
    await db_session.flush()

    # Match - live
    match2 = await partido_repo.upsert_by_espn_id({
        "id_competicion": comp.id_competicion,
        "espn_id": "api_match2",
        "hora_inicio": now - timedelta(hours=1),
        "estado": "en_juego",
        "resultado_local": 1,
        "resultado_visitante": 0,
        "minuto_juego": 45,
    })
    await juega_repo.upsert(match2.id_partido, team1.id_equipo, "local")
    await juega_repo.upsert(match2.id_partido, team2.id_equipo, "visitante")
    await db_session.flush()

    # Event for live match
    await evento_repo.upsert_by_event_key({
        "id_partido": match2.id_partido,
        "nro_evento": 1,
        "espn_event_key": "45_gol_local_player1",
        "tipo": "gol",
        "descripcion": "Goal by Player 1",
        "minuto": 45,
        "origen": "local",
    })
    await db_session.flush()

    # Historial for live match
    await historial_repo.upsert(match2.id_partido, now, 0.55, 0.25, 0.20)
    await db_session.flush()

    # Standings
    await posicion_repo.upsert({
        "id_competicion": comp.id_competicion,
        "id_equipo": team1.id_equipo,
        "temporada": 2026,
        "grupo": "General",
        "posicion": 1,
        "puntos": 40,
        "jugados": 15,
        "ganados": 12,
        "empatados": 4,
        "perdidos": 0,
        "goles_favor": 35,
        "goles_contra": 10,
        "diferencia_gol": 25,
        "forma": "WWWDL",
    })
    await db_session.flush()

    return {
        "comp": comp,
        "team1": team1,
        "team2": team2,
        "match1": match1,
        "match2": match2,
    }


@pytest.mark.asyncio
class TestHealthEndpoint:
    async def test_health_check(self, client: AsyncClient):
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ["ok", "degraded"]
        assert data["database"] in ["ok", "error"]


@pytest.mark.asyncio
class TestCompetitionsAPI:
    async def test_list_competitions(self, client: AsyncClient, setup_test_data):
        response = await client.get("/api/competitions")
        assert response.status_code == 200
        data = response.json()
        assert "competiciones" in data
        assert "total" in data
        assert data["total"] >= 1

        comp = data["competiciones"][0]
        assert "id_competicion" in comp
        assert "espn_slug" in comp
        assert "nombre" in comp
        assert "especializacion" in comp

    async def test_get_standings(self, client: AsyncClient, setup_test_data):
        comp_id = setup_test_data["comp"].id_competicion
        response = await client.get(f"/api/competitions/{comp_id}/standings")
        assert response.status_code == 200
        data = response.json()
        assert "posiciones" in data
        assert len(data["posiciones"]) >= 1

        pos = data["posiciones"][0]
        assert "posicion" in pos
        assert "puntos" in pos
        assert "equipo_nombre" in pos


@pytest.mark.asyncio
class TestMatchesAPI:
    async def test_list_matches_no_filters(self, client: AsyncClient, setup_test_data):
        response = await client.get("/api/matches")
        assert response.status_code == 200
        data = response.json()
        assert "partidos" in data
        assert "total" in data
        assert data["total"] >= 2

    async def test_list_matches_filter_by_fecha(self, client: AsyncClient, setup_test_data):
        # Fecha en zona horaria Argentina (mañana)
        tz_ar = ZoneInfo("America/Argentina/Buenos_Aires")
        tomorrow = (datetime.now(tz_ar) + timedelta(days=1)).strftime("%Y-%m-%d")
        response = await client.get(f"/api/matches?fecha={tomorrow}")
        assert response.status_code == 200
        data = response.json()
        # Should find match1 (scheduled for tomorrow)
        assert data["total"] >= 1

    async def test_list_matches_filter_by_competicion(self, client: AsyncClient, setup_test_data):
        comp_id = setup_test_data["comp"].id_competicion
        response = await client.get(f"/api/matches?competicion_id={comp_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 2

    async def test_list_matches_filter_by_estado(self, client: AsyncClient, setup_test_data):
        response = await client.get("/api/matches?estado=en_juego")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        for match in data["partidos"]:
            assert match["estado"] == "en_juego"

    async def test_get_match_detail(self, client: AsyncClient, setup_test_data):
        match_id = setup_test_data["match2"].id_partido
        response = await client.get(f"/api/matches/{match_id}")
        assert response.status_code == 200
        data = response.json()

        assert data["id_partido"] == match_id
        assert data["estado"] == "en_juego"
        assert data["resultado_local"] == 1
        assert data["resultado_visitante"] == 0
        assert len(data["juega"]) == 2
        assert len(data["eventos"]) >= 1
        assert data["historial"] is not None

        # Verificar estructura de juega
        for j in data["juega"]:
            assert "tipo" in j
            assert "equipo" in j
            assert j["tipo"] in ["local", "visitante"]

    async def test_get_match_detail_not_found(self, client: AsyncClient):
        response = await client.get("/api/matches/999999")
        assert response.status_code == 404

    async def test_enrich_match_endpoint(self, client: AsyncClient, setup_test_data):
        match_id = setup_test_data["match1"].id_partido  # scheduled match

        with patch('app.api.routes.matches.SyncService') as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service
            mock_service.enrich_match.return_value = {
                "cached": False,
                "eventos_nuevos": 0,
                "tiene_estadisticas": False,
                "tiene_formaciones": False,
            }

            response = await client.post(f"/api/matches/{match_id}/enrich", json={"force": False})
            assert response.status_code == 200
            data = response.json()
            assert data["cached"] is False


@pytest.mark.asyncio
class TestSyncAPI:
    async def test_sync_fixtures_endpoint(self, client: AsyncClient):
        with patch('app.api.routes.sync.SyncService') as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service
            mock_service.sync_catalog_and_fixtures.return_value = {
                "competiciones": 11,
                "equipos": 200,
                "partidos": 500,
                "posiciones": 220,
                "errores": [],
            }

            response = await client.post("/api/sync/fixtures", json={"season_year": 2026})
            assert response.status_code == 200
            data = response.json()
            assert data["competiciones"] == 11
            assert data["equipos"] == 200

    async def test_sync_live_endpoint(self, client: AsyncClient):
        with patch('app.api.routes.sync.SyncService') as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service
            mock_service.sync_live_matches.return_value = {
                "partidos_procesados": 10,
                "partidos_actualizados": 8,
                "partidos_enriquecidos": 3,
                "errores": [],
            }

            response = await client.post("/api/sync/live")
            assert response.status_code == 200
            data = response.json()
            assert data["partidos_procesados"] == 10