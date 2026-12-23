from datetime import datetime

from app.integrations.espn.mapper import (
    COMPETITIONS_CATALOG,
    ESPN_STAT_TO_DOMAIN,
    _extract_jornada,
    generate_event_key,
    map_competition,
    map_day_match,
    map_events,
    map_juega,
    map_match,
    map_scoreboard,
    map_standings,
    map_team,
    normalize_minute,
    normalize_status,
)


class TestStatusNormalization:
    def test_status_scheduled(self):
        assert normalize_status({"type": {"state": "STATUS_SCHEDULED"}}) == "programado"
        assert normalize_status("STATUS_SCHEDULED") == "programado"

    def test_status_in_progress(self):
        assert normalize_status({"type": {"state": "STATUS_IN_PROGRESS"}}) == "en_juego"
        assert normalize_status({"type": {"state": "STATUS_FIRST_HALF"}}) == "en_juego"
        assert normalize_status({"type": {"state": "STATUS_SECOND_HALF"}}) == "en_juego"
        assert normalize_status({"type": {"state": "STATUS_OVERTIME"}}) == "en_juego"

    def test_status_halftime(self):
        assert normalize_status({"type": {"state": "STATUS_HALFTIME"}}) == "medio_tiempo"

    def test_status_final(self):
        assert normalize_status({"type": {"state": "STATUS_FINAL"}}) == "finalizado"
        assert normalize_status({"type": {"state": "STATUS_FULL_TIME"}}) == "finalizado"

    def test_status_postponed(self):
        assert normalize_status({"type": {"state": "STATUS_POSTPONED"}}) == "postergado"

    def test_status_canceled(self):
        assert normalize_status({"type": {"state": "STATUS_CANCELED"}}) == "cancelado"

    def test_unknown_status_defaults_to_programado(self):
        assert normalize_status({"type": {"state": "STATUS_UNKNOWN"}}) == "programado"
        assert normalize_status("UNKNOWN") == "programado"


class TestMinuteNormalization:
    def test_minute_from_seconds(self):
        assert normalize_minute({"displayValue": "2700"}) == 45  # 45 min = 2700 sec
        assert normalize_minute({"displayValue": "5400"}) == 90  # 90 min = 5400 sec

    def test_minute_from_string_with_plus(self):
        assert normalize_minute({"displayValue": "45+2'"}) == 45
        assert normalize_minute({"displayValue": "90+5'"}) == 90

    def test_minute_from_plain_string(self):
        assert normalize_minute({"displayValue": "67'"}) == 67
        assert normalize_minute({"displayValue": "30"}) == 30

    def test_minute_none_when_no_clock(self):
        assert normalize_minute(None) is None
        assert normalize_minute({}) is None
        assert normalize_minute({"displayValue": ""}) is None


class TestEventKeyGeneration:
    def test_generate_event_key_basic(self):
        key = generate_event_key(45, "gol", "local", "Bukayo Saka")
        assert key == "45_gol_local_bukayo_saka"

    def test_generate_event_key_with_special_chars(self):
        key = generate_event_key(30, "tarjeta_amarilla", "visitante", "Lionel Messi")
        assert key == "30_tarjeta_amarilla_visitante_lionel_messi"

    def test_generate_event_key_none_player(self):
        key = generate_event_key(60, "cambio", "local", None)
        assert key == "60_cambio_local_desconocido"

    def test_generate_event_key_normalizes_player_name(self):
        key = generate_event_key(10, "penal", "visitante", "Jürgen Klopp")
        assert "jurgen_klopp" in key


class TestCompetitionMapping:
    def test_map_competition_from_catalog(self):
        raw = {"slug": "eng.1", "name": "Premier League", "season": {"year": 2026}}
        result = map_competition(raw, 2026)

        assert result["espn_slug"] == "eng.1"
        assert result["nombre"] == "Premier League"
        assert result["temporada"] == 2026
        assert result["pais"] == "Inglaterra"
        # Specialization fields (tipo, cantidad_fechas, existen_vueltas) are handled separately
        assert "tipo" not in result
        assert "cantidad_fechas" not in result
        assert "existen_vueltas" not in result

    def test_map_competition_copa(self):
        raw = {
            "slug": "conmebol.libertadores",
            "name": "Copa Libertadores",
            "season": {"year": 2026},
        }
        result = map_competition(raw, 2026)

        assert result["espn_slug"] == "conmebol.libertadores"
        assert result["nombre"] == "Copa Libertadores"
        assert result["temporada"] == 2026
        assert result["pais"] == "Sudamérica"
        # Specialization fields are handled separately
        assert "tipo" not in result
        assert "existen_vueltas" not in result
        assert "cantidad_fechas" not in result


class TestTeamMapping:
    def test_map_team_basic(self):
        raw = {
            "team": {
                "id": "1",
                "name": "Arsenal",
                "displayName": "Arsenal",
                "logo": "https://example.com/arsenal.png",
                "location": "England",
            }
        }
        result = map_team(raw)

        assert result["espn_id"] == "1"
        assert result["nombre"] == "Arsenal"
        assert result["escudo_url"] == "https://example.com/arsenal.png"
        assert result["pais"] == "England"

    def test_map_team_fallback_name(self):
        raw = {"team": {"id": "2", "name": "Chelsea"}}
        result = map_team(raw)
        assert result["nombre"] == "Chelsea"


class TestMatchMapping:
    def test_map_match_scheduled(self, sample_espn_match):
        result = map_match(sample_espn_match, 1)

        assert result["id_competicion"] == 1
        assert result["espn_id"] == "12345"
        assert result["estado"] == "programado"
        assert result["resultado_local"] is None
        assert result["resultado_visitante"] is None
        assert result["minuto_juego"] is None
        assert result["jornada"] == "20"
        assert result["arbitro"] == "Michael Oliver"

    def test_map_match_live(self, sample_espn_match_live):
        result = map_match(sample_espn_match_live, 1)

        assert result["estado"] == "en_juego"
        assert result["resultado_local"] == 1
        assert result["resultado_visitante"] == 1
        assert result["minuto_juego"] == 45  # 2700 seconds = 45 min

    def test_map_match_parses_datetime_utc(self, sample_espn_match):
        result = map_match(sample_espn_match, 1)
        assert isinstance(result["hora_inicio"], datetime)
        assert result["hora_inicio"].tzinfo is not None


class TestJuegaMapping:
    def test_map_juega_creates_local_visitante(self):
        competitors = [
            {"homeAway": "home", "team": {"id": "1"}},
            {"homeAway": "away", "team": {"id": "2"}},
        ]
        equipo_map = {"1": 10, "2": 20}

        result = map_juega(competitors, 100, equipo_map)

        assert len(result) == 2
        assert result[0]["id_equipo"] == 10
        assert result[0]["tipo"] == "local"
        assert result[1]["id_equipo"] == 20
        assert result[1]["tipo"] == "visitante"


class TestStandingsMapping:
    def test_map_standings_basic(self, sample_espn_standings):
        result = map_standings(sample_espn_standings, 1, 2026)

        assert len(result) == 1
        standing = result[0]
        assert standing["id_competicion"] == 1
        assert standing["temporada"] == 2026
        assert standing["grupo"] == "General"
        assert standing["posicion"] == 1
        assert standing["puntos"] == 45
        assert standing["jugados"] == 18
        assert standing["ganados"] == 14
        assert standing["empatados"] == 3
        assert standing["perdidos"] == 1
        assert standing["goles_favor"] == 42
        assert standing["goles_contra"] == 15
        assert standing["diferencia_gol"] == 27
        assert standing["forma"] == "WWWDL"
        assert "espn_team_id" in standing


class TestRealStatusAndMinute:
    def test_real_espn_state_values(self):
        assert (
            normalize_status({"type": {"name": "STATUS_SCHEDULED", "state": "pre"}}) == "programado"
        )
        assert (
            normalize_status({"type": {"name": "STATUS_IN_PROGRESS", "state": "in"}}) == "en_juego"
        )
        assert (
            normalize_status({"type": {"name": "STATUS_FULL_TIME", "state": "post"}})
            == "finalizado"
        )
        postponed = normalize_status({"type": {"name": "STATUS_POSTPONED", "state": "post"}})
        assert postponed == "postergado"

    def test_status_minute_from_display_clock(self):
        raw_match = {
            "id": "99",
            "date": "2026-12-19T12:30Z",
            "status": {
                "clock": 0.0,
                "displayClock": "0'",
                "type": {"name": "STATUS_SCHEDULED", "state": "pre"},
            },
            "competitions": [
                {
                    "competitors": [
                        {
                            "homeAway": "home",
                            "score": "0",
                            "team": {"id": "1", "displayName": "Home"},
                        },
                        {
                            "homeAway": "away",
                            "score": "0",
                            "team": {"id": "2", "displayName": "Away"},
                        },
                    ],
                }
            ],
        }
        mapped = map_day_match(raw_match, 2026)
        assert mapped is not None
        assert mapped.estado == "programado"
        assert mapped.resultado_local is None
        assert mapped.minuto_juego is None

        raw_match["status"] = {
            "clock": 4020.0,
            "displayClock": "67'",
            "type": {"name": "STATUS_IN_PROGRESS", "state": "in"},
        }
        live = map_day_match(raw_match, 2026)
        assert live is not None
        assert live.estado == "en_juego"
        expected_minute = 67
        assert live.minuto_juego == expected_minute


class TestTeamLogoExtraction:
    def test_map_team_uses_logos_array_when_logo_missing(self):
        raw = {
            "team": {
                "id": "10",
                "displayName": "River Plate",
                "logos": [{"href": "https://example.com/river.png"}],
            }
        }
        result = map_team(raw)
        assert result["escudo_url"] == "https://example.com/river.png"

    def test_map_team_preserves_zero_score_not_relevant(self):
        # El logo directo sigue teniendo prioridad
        raw = {"team": {"id": "11", "name": "Boca", "logo": "https://example.com/boca.png"}}
        assert map_team(raw)["escudo_url"] == "https://example.com/boca.png"


class TestDayScoreboardMapping:
    def test_map_scoreboard_real_payload(self):
        payload = {
            "leagues": [
                {
                    "slug": "eng.1",
                    "name": "English Premier League",
                    "season": {"year": 2026},
                    "logos": [{"href": "https://example.com/pl.png"}],
                }
            ],
            "events": [
                {
                    "id": "401879203",
                    "date": "2026-12-19T12:30Z",
                    "status": {
                        "clock": 0.0,
                        "displayClock": "0'",
                        "type": {"name": "STATUS_SCHEDULED", "state": "pre"},
                    },
                    "competitions": [
                        {
                            "competitors": [
                                {
                                    "homeAway": "home",
                                    "score": "0",
                                    "team": {
                                        "id": "337",
                                        "displayName": "Brentford",
                                        "logo": "https://example.com/brentford.png",
                                    },
                                },
                                {
                                    "homeAway": "away",
                                    "score": "0",
                                    "team": {
                                        "id": "361",
                                        "displayName": "Newcastle United",
                                        "logos": [{"href": "https://example.com/newcastle.png"}],
                                    },
                                },
                            ],
                        }
                    ],
                    "season": {"year": 2026},
                }
            ],
        }
        sb = map_scoreboard(payload, "eng.1", 2026)
        assert sb.competicion.espn_slug == "eng.1"
        assert sb.competicion.nombre == "Premier League"
        assert sb.competicion.logo_url == "https://example.com/pl.png"
        assert len(sb.partidos) == 1
        match = sb.partidos[0]
        assert match.local.nombre == "Brentford"
        assert match.local.escudo_url == "https://example.com/brentford.png"
        assert match.visitante.nombre == "Newcastle United"
        assert match.visitante.escudo_url == "https://example.com/newcastle.png"
        assert match.espn_id == "401879203"


class TestCompetitionsCatalog:
    def test_catalog_has_all_required_competitions(self):
        required = [
            "eng.1",
            "esp.1",
            "ita.1",
            "ger.1",
            "fra.1",
            "arg.1",
            "arg.copa",
            "conmebol.libertadores",
            "conmebol.sudamericana",
            "uefa.champions",
            "uefa.europa",
            "uefa.europa.conf",
            "bra.1",
        ]
        for slug in required:
            assert slug in COMPETITIONS_CATALOG, f"Missing {slug} in catalog"

    def test_catalog_liga_has_cantidad_fechas(self):
        for slug, info in COMPETITIONS_CATALOG.items():
            if info["tipo"] == "liga":
                assert "cantidad_fechas" in info, f"Liga {slug} missing cantidad_fechas"
                assert info["cantidad_fechas"] > 0

    def test_catalog_copa_has_existen_vueltas(self):
        for slug, info in COMPETITIONS_CATALOG.items():
            if info["tipo"] == "copa":
                assert "existen_vueltas" in info, f"Copa {slug} missing existen_vueltas"


class TestJornadaExtraction:
    def test_jornada_desde_event_week(self):
        event = {"week": {"number": 5}}
        competition = {}
        assert _extract_jornada(event, competition) == "Fecha 5"

    def test_jornada_desde_competition_round_numero(self):
        event = {}
        competition = {"round": {"number": 12}}
        assert _extract_jornada(event, competition) == "12"

    def test_jornada_desde_competition_round_displayname(self):
        event = {}
        competition = {"round": {"displayName": "Fecha 3"}}
        assert _extract_jornada(event, competition) == "Fecha 3"

    def test_jornada_desde_notes_headline(self):
        event = {"notes": [{"headline": "Octavos de Final"}]}
        competition = {}
        assert _extract_jornada(event, competition) == "Octavos de Final"

    def test_jornada_desde_season_type_name(self):
        event = {"season": {"type": {"name": "Final"}}}
        competition = {}
        assert _extract_jornada(event, competition) == "Final"

    def test_jornada_none_cuando_no_hay_info(self):
        assert _extract_jornada({}, {}) is None


class TestMatchDayWithJornada:
    def test_map_day_match_jornada_fecha(self):
        raw = {
            "id": "evt-1",
            "date": "2026-02-15T15:00:00Z",
            "week": {"number": 3},
            "status": {
                "type": {"name": "STATUS_SCHEDULED", "state": "pre"},
                "clock": {"displayValue": "0"},
            },
            "competitions": [
                {
                    "competitors": [
                        {
                            "homeAway": "home",
                            "score": "0",
                            "team": {
                                "id": "1",
                                "displayName": "Local",
                                "logo": "https://example.com/l.png",
                            },
                        },
                        {
                            "homeAway": "away",
                            "score": "0",
                            "team": {
                                "id": "2",
                                "displayName": "Visita",
                                "logo": "https://example.com/v.png",
                            },
                        },
                    ],
                }
            ],
            "season": {"year": 2026},
        }
        match = map_day_match(raw, 2026)
        assert match is not None
        assert match.jornada == "Fecha 3"
        assert match.espn_id == "evt-1"


class TestConferenceLeagueMapping:
    def test_catalog_has_conference_league(self):
        assert "uefa.europa.conf" in COMPETITIONS_CATALOG
        info = COMPETITIONS_CATALOG["uefa.europa.conf"]
        assert info["nombre"] == "UEFA Conference League"
        assert info["pais"] == "Europa"
        assert info["tipo"] == "copa"
        assert info["existen_vueltas"] is True
        assert info["logo_espn_cdn"] is None  # resuelto vía fetch_league_metadata

    def test_map_competition_conference_league(self):
        raw = {
            "slug": "uefa.europa.conf",
            "name": "UEFA Conference League",
            "season": {"year": 2026},
        }
        result = map_competition(raw, 2026)

        assert result["espn_slug"] == "uefa.europa.conf"
        assert result["nombre"] == "UEFA Conference League"
        assert result["temporada"] == 2026
        assert result["pais"] == "Europa"

    def test_map_day_match_conference_league(self):
        raw = {
            "id": "401915731",
            "date": "2026-12-17T20:00Z",
            "status": {
                "type": {"name": "STATUS_SCHEDULED", "state": "pre"},
                "clock": {"displayValue": "0'"},
            },
            "competitions": [
                {
                    "competitors": [
                        {
                            "homeAway": "home",
                            "score": "0",
                            "team": {
                                "id": "139",
                                "displayName": "Ajax Amsterdam",
                                "logo": "https://a.espncdn.com/i/teamlogos/soccer/500/139.png",
                            },
                        },
                        {
                            "homeAway": "away",
                            "score": "0",
                            "team": {
                                "id": "2922",
                                "displayName": "Getafe",
                                "logo": "https://a.espncdn.com/i/teamlogos/soccer/500/2922.png",
                            },
                        },
                    ],
                }
            ],
            "season": {"year": 2026},
        }
        match = map_day_match(raw, 2026)
        assert match is not None
        assert match.espn_id == "401915731"
        assert match.estado == "programado"
        assert match.local.nombre == "Ajax Amsterdam"
        assert match.visitante.nombre == "Getafe"
        assert match.local.escudo_url == "https://a.espncdn.com/i/teamlogos/soccer/500/139.png"
        assert match.visitante.escudo_url == "https://a.espncdn.com/i/teamlogos/soccer/500/2922.png"
        assert match.temporada == 2026


class TestLiveEventsMapping:
    def test_map_events_gol_y_tarjeta(self):
        raw_plays = {
            "items": [
                {
                    "id": "play1",
                    "type": {"text": "Goal"},
                    "text": "Goal by Saka",
                    "clock": {"displayValue": "2700"},
                    "team": {"id": "1"},
                    "athletes": [{"displayName": "Bukayo Saka"}],
                },
                {
                    "id": "play2",
                    "type": {"text": "Yellow card"},
                    "text": "Yellow card for Saliba",
                    "clock": {"displayValue": "67'"},
                    "team": {"id": "1"},
                    "athletes": [{"displayName": "William Saliba"}],
                },
            ]
        }
        eventos = map_events(raw_plays, 100)
        assert len(eventos) == 2
        assert eventos[0]["tipo"] == "gol"
        assert eventos[0]["minuto"] == 45
        assert eventos[0]["descripcion"] == "Goal by Saka"
        assert eventos[1]["tipo"] == "tarjeta_amarilla"
        assert eventos[1]["minuto"] == 67

    def test_event_key_idempotencia(self):
        k1 = generate_event_key(45, "gol", "local", "Bukayo Saka")
        k2 = generate_event_key(45, "gol", "local", "Bukayo Saka")
        k3 = generate_event_key(46, "gol", "local", "Bukayo Saka")
        assert k1 == k2  # misma clave -> idempotente
        assert k1 != k3  # distinto minuto -> distinta clave
        assert k1 == "45_gol_local_bukayo_saka"

    def test_normalize_status_live_states(self):
        assert normalize_status({"type": {"state": "STATUS_IN_PROGRESS"}}) == "en_juego"
        assert normalize_status({"type": {"state": "STATUS_FIRST_HALF"}}) == "en_juego"
        assert normalize_status({"type": {"state": "STATUS_SECOND_HALF"}}) == "en_juego"
        assert normalize_status({"type": {"state": "STATUS_HALFTIME"}}) == "medio_tiempo"
        assert normalize_status({"type": {"state": "STATUS_FINAL"}}) == "finalizado"

    def test_normalize_minute_seconds_and_clock(self):
        assert normalize_minute({"displayValue": "2700"}) == 45
        assert normalize_minute({"displayValue": "67'"}) == 67
        assert normalize_minute(None) is None

    def test_map_events_variantes_de_tipo_y_lado_visitante(self):
        raw_plays = {
            "items": [
                {
                    "type": {"text": "Goal - Header"},
                    "text": "Alysson (Aston Villa) Goal - Header at 9'",
                    "clock": {"displayValue": "9'"},
                    "team": {"id": "2"},
                    "athletes": [{"displayName": "Alysson"}],
                },
                {
                    "type": {"text": "Penalty - Scored"},
                    "text": "Penalty - Scored",
                    "clock": {"displayValue": "21'"},
                    "team": {"id": "1"},
                    "athletes": [{"displayName": "Cole Palmer"}],
                },
                {
                    "type": {"text": "Second Yellow Card"},
                    "text": "Second yellow card",
                    "clock": {"displayValue": "34'"},
                    "team": {"id": "2"},
                },
                {
                    "type": {"text": "Kickoff"},
                    "text": "Kickoff",
                    "clock": {"displayValue": "0'"},
                },
            ]
        }

        eventos = map_events(
            raw_plays,
            100,
            equipo_lados={"1": "local", "2": "visitante"},
            nombres_equipos={"Chelsea": "local", "Aston Villa": "visitante"},
        )

        assert [ev["tipo"] for ev in eventos] == [
            "gol",
            "penal",
            "doble_amarilla",
            "inicio",
        ]
        assert eventos[0]["origen"] == "visitante"
        assert eventos[0]["minuto"] == 9
        assert eventos[1]["origen"] == "local"
        assert eventos[2]["origen"] == "visitante"
        assert eventos[3]["origen"] == "neutral"

    def test_map_events_infiere_visitante_por_nombre_sin_team_id(self):
        raw_plays = {
            "items": [
                {
                    "type": {"text": "Goal - Header"},
                    "text": "Alysson (Aston Villa) Goal - Header at 9'",
                    "clock": {"displayValue": "9'"},
                    "athletes": [{"displayName": "Alysson"}],
                }
            ]
        }
        eventos = map_events(
            raw_plays,
            100,
            nombres_equipos={"Chelsea": "local", "Aston Villa": "visitante"},
        )
        assert eventos[0]["tipo"] == "gol"
        assert eventos[0]["origen"] == "visitante"
        assert eventos[0]["espn_event_key"] == "9_gol_visitante_alysson"


class TestStatMappingCatalog:
    def test_claves_todas_en_minusculas_y_sin_typo(self):
        for espn_key in ESPN_STAT_TO_DOMAIN:
            assert espn_key == espn_key.lower(), f"Clave no normalizada: {espn_key}"
        assert ESPN_STAT_TO_DOMAIN["shotsontarget"] == "remates_al_arco"
        assert ESPN_STAT_TO_DOMAIN["accuratepasses"] == "pases_precisos"
        assert "pases_precistos" not in ESPN_STAT_TO_DOMAIN.values()

    def test_prioridad_primer_alias_preserva_cero(self):
        from app.integrations.espn.mapper import _map_team_stats

        resultado = _map_team_stats(
            {
                "statistics": [
                    {"name": "shotsOnTarget", "value": 0},
                    {"name": "totalShots", "value": "10"},
                    {"name": "cornerKicks", "value": "0"},
                    {"name": "wonCorners", "value": "7"},
                ]
            }
        )
        assert resultado["remates_al_arco"] == 0
        assert resultado["remates_totales"] == "10"
        # woncorners aparece antes que cornerkicks en el catálogo: se conserva el primero
        assert resultado["corners"] == "7"
