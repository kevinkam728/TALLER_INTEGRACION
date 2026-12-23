import asyncio
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

# Configurar event loop policy para Windows
if hasattr(asyncio, 'WindowsSelectorEventLoopPolicy'):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture
async def db_session():
    """Real database session for integration tests. Skips if DB not available."""
    from app.core.database import async_session_maker
    session = async_session_maker()
    try:
        # Test connection
        await session.execute("SELECT 1")
        yield session
    except Exception as e:
        pytest.skip(f"Database not available: {e}")
    finally:
        await session.close()


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def tz_ar():
    return ZoneInfo("America/Argentina/Buenos_Aires")


@pytest.fixture
def sample_espn_competition():
    return {
        "id": "eng.1",
        "slug": "eng.1",
        "name": "Premier League",
        "season": {"year": 2026, "type": 1},
        "country": "England",
        "logo": "https://example.com/premier.png",
    }


@pytest.fixture
def sample_espn_match():
    return {
        "id": "12345",
        "name": "Arsenal vs Chelsea",
        "shortName": "ARS vs CHE",
        "date": "2026-01-15T15:00:00Z",
        "status": {
            "type": {
                "state": "STATUS_SCHEDULED",
                "name": "Scheduled",
            },
            "clock": {"displayValue": "0"},
        },
        "competitions": [{
            "id": "12345",
            "competitors": [
                {"id": "1", "homeAway": "home", "team": {"id": "1", "name": "Arsenal", "displayName": "Arsenal", "logo": "https://example.com/arsenal.png"}, "score": "0"},
                {"id": "2", "homeAway": "away", "team": {"id": "2", "name": "Chelsea", "displayName": "Chelsea", "logo": "https://example.com/chelsea.png"}, "score": "0"},
            ],
            "round": {"number": 20},
            "officials": [{"type": "referee", "name": "Michael Oliver"}],
        }],
        "season": {"year": 2026},
    }


@pytest.fixture
def sample_espn_match_live():
    return {
        "id": "12346",
        "name": "Real Madrid vs Barcelona",
        "shortName": "RMA vs BAR",
        "date": "2026-01-15T16:00:00Z",
        "status": {
            "type": {
                "state": "STATUS_IN_PROGRESS",
                "name": "In Progress",
            },
            "clock": {"displayValue": "2700"},  # 45 minutes in seconds
        },
        "competitions": [{
            "id": "12346",
            "competitors": [
                {"id": "3", "homeAway": "home", "team": {"id": "3", "name": "Real Madrid", "displayName": "Real Madrid", "logo": "https://example.com/rmadrid.png"}, "score": "1"},
                {"id": "4", "homeAway": "away", "team": {"id": "4", "name": "Barcelona", "displayName": "Barcelona", "logo": "https://example.com/barca.png"}, "score": "1"},
            ],
            "round": {"number": 18},
        }],
        "season": {"year": 2026},
    }


@pytest.fixture
def sample_espn_standings():
    return {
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
                    {"name": "form", "value": "WWWDL"},
                ],
            }]
        }]
    }


@pytest.fixture
def sample_espn_summary():
    return {
        "header": {"id": "12345"},
        "boxscore": {
            "teams": [{
                "team": {"id": "1"},
                "statistics": [
                    {"name": "possessionPct", "value": "55"},
                    {"name": "totalShots", "value": "12"},
                    {"name": "shotsOnTarget", "value": "5"},
                    {"name": "cornerKicks", "value": "6"},
                    {"name": "fouls", "value": "10"},
                    {"name": "offsides", "value": "2"},
                    {"name": "yellowCards", "value": "1"},
                    {"name": "redCards", "value": "0"},
                    {"name": "goalkeeperSaves", "value": "3"},
                    {"name": "totalPasses", "value": "450"},
                ],
            }, {
                "team": {"id": "2"},
                "statistics": [
                    {"name": "possessionPct", "value": "45"},
                    {"name": "totalShots", "value": "8"},
                    {"name": "shotsOnTarget", "value": "3"},
                    {"name": "cornerKicks", "value": "3"},
                    {"name": "fouls", "value": "12"},
                    {"name": "offsides", "value": "1"},
                    {"name": "yellowCards", "value": "2"},
                    {"name": "redCards", "value": "0"},
                    {"name": "goalkeeperSaves", "value": "4"},
                    {"name": "totalPasses", "value": "380"},
                ],
            }],
        },
        "plays": {
            "items": [{
                "id": "play1",
                "type": {"text": "Goal"},
                "text": "Goal by Saka (Arsenal)",
                "clock": {"displayValue": "2700"},
                "team": {"id": "1"},
                "athletes": [{"displayName": "Bukayo Saka"}],
            }]
        },
        "rosters": [{
            "team": {"id": "1"},
            "formation": "4-3-3",
            "athletes": [
                {"displayName": "Ramsdale", "jersey": "1", "position": {"abbreviation": "GK"}, "starter": True},
                {"displayName": "Saka", "jersey": "7", "position": {"abbreviation": "RW"}, "starter": True},
            ],
        }, {
            "team": {"id": "2"},
            "formation": "4-2-3-1",
            "athletes": [
                {"displayName": "Kepa", "jersey": "1", "position": {"abbreviation": "GK"}, "starter": True},
                {"displayName": "Mount", "jersey": "19", "position": {"abbreviation": "CAM"}, "starter": True},
            ],
        }],
    }


@pytest.fixture
def mock_session():
    """Mock async session for unit tests."""
    session = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.add = MagicMock()
    return session