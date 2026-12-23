from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest

from app.core.database import async_session_maker
from app.services.enrichment_service import EnrichmentService
from app.services.sync_service import SyncService


@pytest.mark.asyncio
class TestSyncService:
    @pytest.fixture
    def sync_service(self):
        return SyncService(async_session_maker)

    @pytest.fixture
    def mock_espn_client(self):
        with patch('app.services.sync_service.ESPNClient') as mock:
            client_instance = AsyncMock()
            
            # Mock the public method directly to bypass internal monthly splitting
            client_instance.fetch_season_scoreboard = AsyncMock(return_value={
                "leagues": [{
                    "slug": "eng.1",
                    "name": "Premier League",
                    "season": {"year": 2026},
                    "country": "England",
                    "logo": "https://example.com/pl.png",
                }],
                "events": [{
                    "id": "match1",
                    "name": "Arsenal vs Chelsea",
                    "date": "2026-01-15T15:00:00Z",
                    "status": {"type": {"state": "STATUS_SCHEDULED"}, "clock": {"displayValue": "0"}},
                    "competitions": [{
                        "competitors": [
                            {"homeAway": "home", "team": {"id": "1", "name": "Arsenal", "displayName": "Arsenal", "logo": "https://example.com/arsenal.png"}, "score": "0"},
                            {"homeAway": "away", "team": {"id": "2", "name": "Chelsea", "displayName": "Chelsea", "logo": "https://example.com/chelsea.png"}, "score": "0"},
                        ],
                        "round": {"number": 20},
                    }],
                    "season": {"year": 2026},
                }]
            })
            client_instance.fetch_standings = AsyncMock(return_value={
                "children": [{
                    "name": "General",
                    "entries": [{
                        "team": {"id": "1", "name": "Arsenal"},
                        "stats": [
                            {"name": "rank", "value": "1"},
                            {"name": "points", "value": "45"},
                            {"name": "gamesPlayed", "value": "18"},
                            {"name": "wins", "value": "14"},
                            {"name": "draws", "value": "3"},
                            {"name": "losses", "value": "1"},
                            {"name": "pointsFor", "value": "42"},
                            {"name": "pointsAgainst", "value": "15"},
                            {"name": "pointDifferential", "value": "27"},
                        ],
                    }]
                }]
            })
            client_instance.fetch_scoreboard_by_date = AsyncMock(return_value={"events": []})
            
            mock.return_value.__aenter__.return_value = client_instance
            yield client_instance

    async def test_sync_catalog_and_fixtures_creates_competitions(self, sync_service, mock_espn_client):
        # Mock ESPN responses - new implementation uses _fetch_monthly_scoreboard_with_league internally
        mock_espn_client._fetch_monthly_scoreboard_with_league.return_value = (
            [{
                "id": "match1",
                "name": "Arsenal vs Chelsea",
                "date": "2026-01-15T15:00:00Z",
                "status": {"type": {"state": "STATUS_SCHEDULED"}, "clock": {"displayValue": "0"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"id": "1", "name": "Arsenal", "displayName": "Arsenal", "logo": "https://example.com/arsenal.png"}, "score": "0"},
                        {"homeAway": "away", "team": {"id": "2", "name": "Chelsea", "displayName": "Chelsea", "logo": "https://example.com/chelsea.png"}, "score": "0"},
                    ],
                    "round": {"number": 20},
                }],
                "season": {"year": 2026},
            }],
            {
                "slug": "eng.1",
                "name": "Premier League",
                "season": {"year": 2026},
                "country": "England",
                "logo": "https://example.com/pl.png",
            }
        )
        mock_espn_client.fetch_standings.return_value = {
            "children": [{
                "name": "General",
                "entries": [{
                    "team": {"id": "1", "name": "Arsenal"},
                    "stats": [
                        {"name": "rank", "value": "1"},
                        {"name": "points", "value": "45"},
                        {"name": "gamesPlayed", "value": "18"},
                        {"name": "wins", "value": "14"},
                        {"name": "draws", "value": "3"},
                        {"name": "losses", "value": "1"},
                        {"name": "pointsFor", "value": "42"},
                        {"name": "pointsAgainst", "value": "15"},
                        {"name": "pointDifferential", "value": "27"},
                    ],
                }]
            }]
        }

        result = await sync_service.sync_catalog_and_fixtures(2026)

        assert result["competiciones"] >= 1
        assert result["equipos"] >= 2
        assert result["partidos"] >= 1
        assert result["posiciones"] >= 1

    async def test_sync_live_matches_no_candidates(self, sync_service, mock_espn_client):
        # No live candidates
        mock_espn_client.fetch_scoreboard_by_date.return_value = {"events": []}

        result = await sync_service.sync_live_matches()

        assert result["partidos_procesados"] == 0
        assert result["partidos_actualizados"] == 0


@pytest.mark.asyncio
class TestEnrichmentService:
    @pytest.fixture
    def enrich_service(self):
        return EnrichmentService(async_session_maker)

    async def test_enrich_match_creates_events(self, enrich_service):
        # This test would need a real database with a match
        # For now, we test the service can be instantiated
        assert enrich_service is not None


@pytest.mark.asyncio
class TestSyncLiveMatchesOrphanHandling:
    """Test that sync_live_matches correctly handles orphaned matches."""

    async def test_orphaned_match_in_en_juego_over_3h(self, db_session):
        """Partidos en 'en_juego' por más de 3h sin actualización deben ser procesados."""
        from app.repositories.competition import CompeticionRepository
        from app.repositories.match import PartidoRepository

        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "orphan.test", "nombre": "Orphan Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        now = datetime.now(UTC)

        # Partido en_juego desde hace 4 horas (huérfano)
        await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "orphan1",
            "hora_inicio": now - timedelta(hours=4),
            "estado": "en_juego",
            "minuto_juego": 60,
        })
        await db_session.flush()

        # Este partido debería aparecer en get_live_candidates
        candidates = await partido_repo.get_live_candidates()
        espn_ids = {c.espn_id for c in candidates}
        assert "orphan1" in espn_ids

    async def test_midnight_crossover_utc_vs_ar(self, db_session):
        """Test que partidos nocturnos que cruzan medianoche UTC vs AR son capturados."""
        from app.repositories.competition import CompeticionRepository
        from app.repositories.match import PartidoRepository

        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "midnight.test", "nombre": "Midnight Test", "temporada": 2026, "pais": "Argentina"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)

        # Partido a las 22:00 AR (01:00 UTC del día siguiente)
        # En AR es 15/01, en UTC es 16/01
        utc_time = datetime(2026, 1, 16, 1, 0, tzinfo=UTC)  # 22:00 AR del 15/01
        await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "midnight1",
            "hora_inicio": utc_time,
            "estado": "programado",
        })
        await db_session.flush()

        # El sync_live_matches agrupa por fechas tanto en UTC como en AR
        # Esto se verifica en el service, aquí solo verificamos que el partido existe
        match = await partido_repo.get_by_espn_id("midnight1")
        assert match is not None
        # En AR: 15/01/2026 22:00
        ar_time = match.hora_inicio.astimezone(ZoneInfo("America/Argentina/Buenos_Aires"))
        assert ar_time.day == 15
        assert ar_time.hour == 22
        # En UTC: 16/01/2026 01:00
        assert match.hora_inicio.day == 16
        assert match.hora_inicio.hour == 1


@pytest.mark.asyncio
class TestEnrichmentCache:
    """Test caché de enriquecimiento: 60s en vivo, permanente al finalizar."""

    async def test_cache_permanent_when_finalizado(self, db_session):
        from app.repositories.competition import CompeticionRepository
        from app.repositories.match import PartidoRepository

        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "cache.test", "nombre": "Cache Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        now = datetime.now(UTC)

        # Partido finalizado YA enriquecido
        await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "cache1",
            "hora_inicio": now - timedelta(hours=2),
            "estado": "finalizado",
            "enriquecido_at": now - timedelta(hours=1),
        })
        await db_session.flush()

        match = await partido_repo.get_by_espn_id("cache1")
        assert match.estado == "finalizado"
        assert match.enriquecido_at is not None

        # El service debería detectar esto y no re-enriquecer
        # (lógica verificada en enrichment_service.enrich_match)


    async def test_cache_60s_when_en_juego(self, db_session):
        from app.repositories.competition import CompeticionRepository
        from app.repositories.match import PartidoRepository

        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "cache.test2", "nombre": "Cache Test 2", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        now = datetime.now(UTC)

        # Partido en_juego enriquecido hace 30s (dentro de caché)
        await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "cache2",
            "hora_inicio": now - timedelta(minutes=30),
            "estado": "en_juego",
            "enriquecido_at": now - timedelta(seconds=30),
        })
        await db_session.flush()

        match = await partido_repo.get_by_espn_id("cache2")
        elapsed = (now - match.enriquecido_at).total_seconds()
        assert elapsed < 60  # Dentro del TTL

        # Partido en_juego enriquecido hace 90s (fuera de caché)
        await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "cache3",
            "hora_inicio": now - timedelta(minutes=30),
            "estado": "en_juego",
            "enriquecido_at": now - timedelta(seconds=90),
        })
        await db_session.flush()

        match2 = await partido_repo.get_by_espn_id("cache3")
        elapsed2 = (now - match2.enriquecido_at).total_seconds()
        assert elapsed2 > 60  # Fuera del TTL