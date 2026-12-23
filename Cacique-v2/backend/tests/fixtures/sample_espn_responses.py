"""
Fixtures with sample ESPN API responses for testing.
"""

SAMPLE_SCOREBOARD_ENG1 = {
    "leagues": [{
        "id": "eng.1",
        "slug": "eng.1",
        "name": "Premier League",
        "abbreviation": "ENG 1",
        "season": {"year": 2026, "type": 1, "name": "2025-26"},
        "country": "England",
        "logo": "https://a.espncdn.com/i/leagues/soccer/500/eng.1.png",
    }],
    "events": [
        {
            "id": "401578912",
            "name": "Arsenal vs Chelsea",
            "shortName": "ARS vs CHE",
            "date": "2026-01-15T15:00:00Z",
            "status": {
                "type": {"state": "STATUS_SCHEDULED", "name": "Scheduled"},
                "clock": {"displayValue": "0"},
            },
            "competitions": [{
                "id": "401578912",
                "competitors": [
                    {"id": "1", "homeAway": "home", "team": {"id": "1", "name": "Arsenal", "displayName": "Arsenal", "logo": "https://a.espncdn.com/i/teamlogos/soccer/500/1.png"}, "score": "0"},
                    {"id": "2", "homeAway": "away", "team": {"id": "2", "name": "Chelsea", "displayName": "Chelsea", "logo": "https://a.espncdn.com/i/teamlogos/soccer/500/2.png"}, "score": "0"},
                ],
                "round": {"number": 20},
                "officials": [{"type": "referee", "name": "Michael Oliver"}],
            }],
            "season": {"year": 2026},
        },
        {
            "id": "401578913",
            "name": "Liverpool vs Manchester City",
            "shortName": "LIV vs MCI",
            "date": "2026-01-15T17:30:00Z",
            "status": {
                "type": {"state": "STATUS_IN_PROGRESS", "name": "In Progress"},
                "clock": {"displayValue": "2700"},
            },
            "competitions": [{
                "id": "401578913",
                "competitors": [
                    {"id": "3", "homeAway": "home", "team": {"id": "3", "name": "Liverpool", "displayName": "Liverpool", "logo": "https://a.espncdn.com/i/teamlogos/soccer/500/3.png"}, "score": "2"},
                    {"id": "4", "homeAway": "away", "team": {"id": "4", "name": "Manchester City", "displayName": "Manchester City", "logo": "https://a.espncdn.com/i/teamlogos/soccer/500/4.png"}, "score": "1"},
                ],
                "round": {"number": 20},
            }],
            "season": {"year": 2026},
        },
    ],
}

SAMPLE_STANDINGS_ENG1 = {
    "children": [{
        "name": "General",
        "entries": [
            {
                "team": {"id": "1", "name": "Arsenal", "displayName": "Arsenal"},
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
            },
            {
                "team": {"id": "3", "name": "Liverpool", "displayName": "Liverpool"},
                "stats": [
                    {"name": "rank", "value": "2"},
                    {"name": "points", "value": "42"},
                    {"name": "gamesPlayed", "value": "18"},
                    {"name": "wins", "value": "13"},
                    {"name": "draws", "value": "3"},
                    {"name": "losses", "value": "2"},
                    {"name": "pointsFor", "value": "40"},
                    {"name": "pointsAgainst", "value": "18"},
                    {"name": "pointDifferential", "value": "22"},
                    {"name": "form", "value": "WWDDW"},
                ],
            },
        ],
    }]
}

SAMPLE_SUMMARY_MATCH = {
    "header": {
        "id": "401578913",
        "competitions": [{
            "id": "401578913",
            "competitors": [
                {"id": "3", "homeAway": "home", "score": "2"},
                {"id": "4", "homeAway": "away", "score": "1"},
            ],
        }],
    },
    "boxscore": {
        "teams": [
            {
                "team": {"id": "3"},
                "statistics": [
                    {"name": "possessionPct", "value": "58"},
                    {"name": "totalShots", "value": "15"},
                    {"name": "shotsOnTarget", "value": "7"},
                    {"name": "cornerKicks", "value": "8"},
                    {"name": "fouls", "value": "12"},
                    {"name": "offsides", "value": "3"},
                    {"name": "yellowCards", "value": "2"},
                    {"name": "redCards", "value": "0"},
                    {"name": "goalkeeperSaves", "value": "4"},
                    {"name": "totalPasses", "value": "520"},
                ],
            },
            {
                "team": {"id": "4"},
                "statistics": [
                    {"name": "possessionPct", "value": "42"},
                    {"name": "totalShots", "value": "10"},
                    {"name": "shotsOnTarget", "value": "4"},
                    {"name": "cornerKicks", "value": "4"},
                    {"name": "fouls", "value": "14"},
                    {"name": "offsides", "value": "2"},
                    {"name": "yellowCards", "value": "3"},
                    {"name": "redCards", "value": "0"},
                    {"name": "goalkeeperSaves", "value": "5"},
                    {"name": "totalPasses", "value": "410"},
                ],
            },
        ],
    },
    "plays": {
        "items": [
            {
                "id": "play1",
                "type": {"text": "Goal"},
                "text": "Goal by Salah (Liverpool)",
                "clock": {"displayValue": "1800"},
                "team": {"id": "3"},
                "athletes": [{"displayName": "Mohamed Salah"}],
            },
            {
                "id": "play2",
                "type": {"text": "Goal"},
                "text": "Goal by Haaland (Manchester City)",
                "clock": {"displayValue": "3600"},
                "team": {"id": "4"},
                "athletes": [{"displayName": "Erling Haaland"}],
            },
            {
                "id": "play3",
                "type": {"text": "Goal"},
                "text": "Goal by Núñez (Liverpool)",
                "clock": {"displayValue": "5400"},
                "team": {"id": "3"},
                "athletes": [{"displayName": "Darwin Núñez"}],
            },
        ],
    },
    "rosters": [
        {
            "team": {"id": "3"},
            "formation": "4-3-3",
            "athletes": [
                {"displayName": "Alisson", "jersey": "1", "position": {"abbreviation": "GK"}, "starter": True},
                {"displayName": "Alexander-Arnold", "jersey": "66", "position": {"abbreviation": "RB"}, "starter": True},
                {"displayName": "Van Dijk", "jersey": "4", "position": {"abbreviation": "CB"}, "starter": True},
                {"displayName": "Salah", "jersey": "11", "position": {"abbreviation": "RW"}, "starter": True},
                {"displayName": "Núñez", "jersey": "9", "position": {"abbreviation": "ST"}, "starter": True},
                {"displayName": "Kelleher", "jersey": "62", "position": {"abbreviation": "GK"}, "starter": False},
            ],
        },
        {
            "team": {"id": "4"},
            "formation": "4-2-3-1",
            "athletes": [
                {"displayName": "Ederson", "jersey": "31", "position": {"abbreviation": "GK"}, "starter": True},
                {"displayName": "Walker", "jersey": "2", "position": {"abbreviation": "RB"}, "starter": True},
                {"displayName": "Stones", "jersey": "5", "position": {"abbreviation": "CB"}, "starter": True},
                {"displayName": "Haaland", "jersey": "9", "position": {"abbreviation": "ST"}, "starter": True},
                {"displayName": "De Bruyne", "jersey": "17", "position": {"abbreviation": "CAM"}, "starter": True},
                {"displayName": "Ortega", "jersey": "18", "position": {"abbreviation": "GK"}, "starter": False},
            ],
        },
    ],
}