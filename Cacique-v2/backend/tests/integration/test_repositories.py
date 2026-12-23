from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.competition import CompeticionRepository, CopaRepository, LigaRepository
from app.repositories.event import EventoRepository
from app.repositories.historial import HistorialRepository
from app.repositories.match import JuegaRepository, PartidoRepository
from app.repositories.standing import PosicionRepository
from app.repositories.team import EquipoRepository


@pytest.mark.asyncio
class TestCompeticionRepository:
    async def test_upsert_by_espn_slug_creates_new(self, db_session: AsyncSession):
        repo = CompeticionRepository(db_session)
        data = {
            "espn_slug": "test.1",
            "nombre": "Test League",
            "temporada": 2026,
            "pais": "Testland",
            "logo_url": "https://example.com/logo.png",
        }
        comp = await repo.upsert_by_espn_slug(data)

        assert comp.id_competicion is not None
        assert comp.espn_slug == "test.1"
        assert comp.nombre == "Test League"

    async def test_upsert_by_espn_slug_updates_existing(self, db_session: AsyncSession):
        repo = CompeticionRepository(db_session)
        data = {
            "espn_slug": "test.2",
            "nombre": "Original Name",
            "temporada": 2025,
            "pais": "Testland",
        }
        comp1 = await repo.upsert_by_espn_slug(data)
        await db_session.flush()

        # Update
        data["nombre"] = "Updated Name"
        data["temporada"] = 2026
        comp2 = await repo.upsert_by_espn_slug(data)
        await db_session.flush()

        assert comp1.id_competicion == comp2.id_competicion
        assert comp2.nombre == "Updated Name"
        assert comp2.temporada == 2026

    async def test_get_by_espn_slug(self, db_session: AsyncSession):
        repo = CompeticionRepository(db_session)
        data = {"espn_slug": "test.3", "nombre": "Test", "temporada": 2026, "pais": "Test"}
        await repo.upsert_by_espn_slug(data)
        await db_session.flush()

        found = await repo.get_by_espn_slug("test.3")
        assert found is not None
        assert found.espn_slug == "test.3"

        not_found = await repo.get_by_espn_slug("nonexistent")
        assert not_found is None


@pytest.mark.asyncio
class TestLigaCopaSpecialization:
    async def test_liga_upsert(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        liga_repo = LigaRepository(db_session)

        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "liga.test", "nombre": "Test Liga", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        liga = await liga_repo.upsert(comp.id_competicion, 38, "Formato test")
        await db_session.flush()

        assert liga.id_competicion == comp.id_competicion
        assert liga.cantidad_fechas == 38
        assert liga.formato_texto == "Formato test"

    async def test_copa_upsert(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        copa_repo = CopaRepository(db_session)

        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "copa.test", "nombre": "Test Copa", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        copa = await copa_repo.upsert(comp.id_competicion, True)
        await db_session.flush()

        assert copa.id_competicion == comp.id_competicion
        assert copa.existen_vueltas is True


@pytest.mark.asyncio
class TestEquipoRepository:
    async def test_upsert_by_espn_id(self, db_session: AsyncSession):
        repo = EquipoRepository(db_session)
        data = {
            "espn_id": "team1",
            "nombre": "Test Team",
            "escudo_url": "https://example.com/team.png",
            "pais": "Testland",
            "estadio": "Test Stadium",
            "director_tecnico": "Coach Name",
        }
        team = await repo.upsert_by_espn_id(data)
        await db_session.flush()

        assert team.id_equipo is not None
        assert team.espn_id == "team1"

    async def test_upsert_updates_existing(self, db_session: AsyncSession):
        repo = EquipoRepository(db_session)
        data = {"espn_id": "team2", "nombre": "Original", "pais": "Test"}
        team1 = await repo.upsert_by_espn_id(data)
        await db_session.flush()

        data["nombre"] = "Updated"
        data["estadio"] = "New Stadium"
        team2 = await repo.upsert_by_espn_id(data)
        await db_session.flush()

        assert team1.id_equipo == team2.id_equipo
        assert team2.nombre == "Updated"
        assert team2.estadio == "New Stadium"

    async def test_get_map_espn_id_to_id(self, db_session: AsyncSession):
        repo = EquipoRepository(db_session)
        for i in range(3):
            await repo.upsert_by_espn_id({"espn_id": f"team{i}", "nombre": f"Team {i}", "pais": "Test"})
        await db_session.flush()

        mapping = await repo.get_map_espn_id_to_id(["team0", "team1", "team999"])
        assert mapping["team0"] is not None
        assert mapping["team1"] is not None
        assert "team999" not in mapping


@pytest.mark.asyncio
class TestPartidoRepository:
    async def test_upsert_by_espn_id(self, db_session: AsyncSession):
        # Create competition first
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "partido.test", "nombre": "Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        repo = PartidoRepository(db_session)
        data = {
            "id_competicion": comp.id_competicion,
            "espn_id": "match1",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "programado",
        }
        match = await repo.upsert_by_espn_id(data)
        await db_session.flush()

        assert match.id_partido is not None
        assert match.espn_id == "match1"

    async def test_upsert_updates_scores_and_status(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "partido.test2", "nombre": "Test2", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        repo = PartidoRepository(db_session)
        data = {
            "id_competicion": comp.id_competicion,
            "espn_id": "match2",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "programado",
        }
        await repo.upsert_by_espn_id(data)
        await db_session.flush()

        # Update to live
        data["estado"] = "en_juego"
        data["resultado_local"] = 1
        data["resultado_visitante"] = 0
        data["minuto_juego"] = 45
        match = await repo.upsert_by_espn_id(data)
        await db_session.flush()

        assert match.estado == "en_juego"
        assert match.resultado_local == 1
        assert match.minuto_juego == 45

    async def test_get_live_candidates(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "partido.test3", "nombre": "Test3", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        repo = PartidoRepository(db_session)
        now = datetime.now(UTC)

        # Live match
        await repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "live1",
            "hora_inicio": now - 3600,  # 1 hour ago
            "estado": "en_juego",
        })
        # Halftime
        await repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "ht1",
            "hora_inicio": now - 7200,
            "estado": "medio_tiempo",
        })
        # Scheduled in window
        await repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "sched1",
            "hora_inicio": now + 1800,  # 30 min from now
            "estado": "programado",
        })
        # Scheduled outside window (too far future)
        await repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "sched2",
            "hora_inicio": now + 7200,  # 2 hours from now
            "estado": "programado",
        })
        # Finished
        await repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "fin1",
            "hora_inicio": now - 10800,
            "estado": "finalizado",
        })
        await db_session.flush()

        candidates = await repo.get_live_candidates()

        espn_ids = {c.espn_id for c in candidates}
        assert "live1" in espn_ids
        assert "ht1" in espn_ids
        assert "sched1" in espn_ids
        assert "sched2" not in espn_ids  # Outside +30min window
        assert "fin1" not in espn_ids  # Finished not in candidates


@pytest.mark.asyncio
class TestJuegaRepository:
    async def test_upsert_creates_local_visitante(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "juega.test", "nombre": "Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        equipo_repo = EquipoRepository(db_session)
        team1 = await equipo_repo.upsert_by_espn_id({"espn_id": "t1", "nombre": "Team 1", "pais": "Test"})
        team2 = await equipo_repo.upsert_by_espn_id({"espn_id": "t2", "nombre": "Team 2", "pais": "Test"})
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_juega",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "programado",
        })
        await db_session.flush()

        juega_repo = JuegaRepository(db_session)
        j1 = await juega_repo.upsert(partido.id_partido, team1.id_equipo, "local")
        j2 = await juega_repo.upsert(partido.id_partido, team2.id_equipo, "visitante")
        await db_session.flush()

        assert j1.id_equipo == team1.id_equipo
        assert j1.tipo == "local"
        assert j2.id_equipo == team2.id_equipo
        assert j2.tipo == "visitante"

    async def test_upsert_prevents_duplicate_tipo(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "juega.test2", "nombre": "Test2", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        equipo_repo = EquipoRepository(db_session)
        team1 = await equipo_repo.upsert_by_espn_id({"espn_id": "t3", "nombre": "Team 3", "pais": "Test"})
        team2 = await equipo_repo.upsert_by_espn_id({"espn_id": "t4", "nombre": "Team 4", "pais": "Test"})
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_juega2",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "programado",
        })
        await db_session.flush()

        juega_repo = JuegaRepository(db_session)
        await juega_repo.upsert(partido.id_partido, team1.id_equipo, "local")
        # Try to insert another local - should update
        j2 = await juega_repo.upsert(partido.id_partido, team2.id_equipo, "local")
        await db_session.flush()

        # Should have updated to team2
        assert j2.id_equipo == team2.id_equipo
        assert j2.tipo == "local"

        juega_list = await juega_repo.get_by_partido(partido.id_partido)
        assert len(juega_list) == 2  # local + visitante
        local_count = sum(1 for j in juega_list if j.tipo == "local")
        assert local_count == 1


@pytest.mark.asyncio
class TestEventoRepository:
    async def test_upsert_by_event_key(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "evento.test", "nombre": "Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_evento",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "finalizado",
        })
        await db_session.flush()

        repo = EventoRepository(db_session)
        data = {
            "id_partido": partido.id_partido,
            "nro_evento": 1,
            "espn_event_key": "45_gol_local_bukayo_saka",
            "tipo": "gol",
            "descripcion": "Goal by Saka",
            "minuto": 45,
            "origen": "local",
        }
        evento = await repo.upsert_by_event_key(data)
        await db_session.flush()

        assert evento.nro_evento == 1

    async def test_upsert_prevents_duplicate_event_key(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "evento.test2", "nombre": "Test2", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_evento2",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "finalizado",
        })
        await db_session.flush()

        repo = EventoRepository(db_session)
        data = {
            "id_partido": partido.id_partido,
            "nro_evento": 1,
            "espn_event_key": "45_gol_local_test",
            "tipo": "gol",
            "descripcion": "Goal 1",
            "minuto": 45,
            "origen": "local",
        }
        await repo.upsert_by_event_key(data)
        await db_session.flush()

        # Insert same key with different nro_evento - should update
        data["nro_evento"] = 5
        data["descripcion"] = "Goal updated"
        updated = await repo.upsert_by_event_key(data)
        await db_session.flush()

        assert updated.nro_evento == 5
        assert updated.descripcion == "Goal updated"

        # Verify only one event exists
        events = await repo.get_by_partido(partido.id_partido)
        assert len(events) == 1

    async def test_get_next_nro_evento(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "evento.test3", "nombre": "Test3", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_evento3",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "finalizado",
        })
        await db_session.flush()

        repo = EventoRepository(db_session)

        # Empty match
        next_nro = await repo.get_next_nro_evento(partido.id_partido)
        assert next_nro == 1

        # Add one event
        await repo.upsert_by_event_key({
            "id_partido": partido.id_partido,
            "nro_evento": 1,
            "espn_event_key": "10_gol_local_a",
            "tipo": "gol",
            "descripcion": "Goal",
            "minuto": 10,
            "origen": "local",
        })
        await db_session.flush()

        next_nro = await repo.get_next_nro_evento(partido.id_partido)
        assert next_nro == 2


@pytest.mark.asyncio
class TestHistorialRepository:
    async def test_upsert_creates_snapshot(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "historial.test", "nombre": "Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_historial",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "en_juego",
        })
        await db_session.flush()

        repo = HistorialRepository(db_session)
        ts = datetime(2026, 1, 15, 15, 30, tzinfo=UTC)

        h = await repo.upsert(partido.id_partido, ts, 0.45, 0.30, 0.25)
        await db_session.flush()

        assert h.prob_local == 0.45
        assert h.prob_visitante == 0.30
        assert h.prob_empate == 0.25

    async def test_upsert_updates_same_timestamp(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "historial.test2", "nombre": "Test2", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_historial2",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "en_juego",
        })
        await db_session.flush()

        repo = HistorialRepository(db_session)
        ts = datetime(2026, 1, 15, 15, 30, tzinfo=UTC)

        await repo.upsert(partido.id_partido, ts, 0.40, 0.35, 0.25)
        await db_session.flush()

        h2 = await repo.upsert(partido.id_partido, ts, 0.50, 0.25, 0.25)
        await db_session.flush()

        assert h2.prob_local == 0.50

    async def test_get_latest(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "historial.test3", "nombre": "Test3", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        partido_repo = PartidoRepository(db_session)
        partido = await partido_repo.upsert_by_espn_id({
            "id_competicion": comp.id_competicion,
            "espn_id": "match_historial3",
            "hora_inicio": datetime(2026, 1, 15, 15, 0, tzinfo=UTC),
            "estado": "en_juego",
        })
        await db_session.flush()

        repo = HistorialRepository(db_session)
        ts1 = datetime(2026, 1, 15, 15, 30, tzinfo=UTC)
        ts2 = datetime(2026, 1, 15, 16, 0, tzinfo=UTC)

        await repo.upsert(partido.id_partido, ts1, 0.40, 0.35, 0.25)
        await repo.upsert(partido.id_partido, ts2, 0.50, 0.25, 0.25)
        await db_session.flush()

        latest = await repo.get_latest(partido.id_partido)
        assert latest.timestamp == ts2
        assert latest.prob_local == 0.50


@pytest.mark.asyncio
class TestPosicionRepository:
    async def test_upsert_by_unique_constraint(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "posicion.test", "nombre": "Test", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        equipo_repo = EquipoRepository(db_session)
        team = await equipo_repo.upsert_by_espn_id({"espn_id": "pos_team", "nombre": "Pos Team", "pais": "Test"})
        await db_session.flush()

        repo = PosicionRepository(db_session)
        data = {
            "id_competicion": comp.id_competicion,
            "id_equipo": team.id_equipo,
            "temporada": 2026,
            "grupo": "General",
            "posicion": 1,
            "puntos": 30,
            "jugados": 12,
            "ganados": 9,
            "empatados": 3,
            "perdidos": 0,
            "goles_favor": 25,
            "goles_contra": 10,
            "diferencia_gol": 15,
            "forma": "WWWDD",
        }
        pos = await repo.upsert(data)
        await db_session.flush()

        assert pos.id_posicion is not None

    async def test_upsert_updates_existing(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "posicion.test2", "nombre": "Test2", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        equipo_repo = EquipoRepository(db_session)
        team = await equipo_repo.upsert_by_espn_id({"espn_id": "pos_team2", "nombre": "Pos Team 2", "pais": "Test"})
        await db_session.flush()

        repo = PosicionRepository(db_session)
        data = {
            "id_competicion": comp.id_competicion,
            "id_equipo": team.id_equipo,
            "temporada": 2026,
            "grupo": "General",
            "posicion": 2,
            "puntos": 25,
            "jugados": 12,
            "ganados": 7,
            "empatados": 4,
            "perdidos": 1,
            "goles_favor": 20,
            "goles_contra": 12,
            "diferencia_gol": 8,
        }
        await repo.upsert(data)
        await db_session.flush()

        # Update position
        data["posicion"] = 1
        data["puntos"] = 28
        data["ganados"] = 8
        data["empatados"] = 4
        data["goles_favor"] = 22
        data["diferencia_gol"] = 10
        updated = await repo.upsert(data)
        await db_session.flush()

        assert updated.posicion == 1
        assert updated.puntos == 28

    async def test_get_standings(self, db_session: AsyncSession):
        comp_repo = CompeticionRepository(db_session)
        comp = await comp_repo.upsert_by_espn_slug({
            "espn_slug": "posicion.test3", "nombre": "Test3", "temporada": 2026, "pais": "Test"
        })
        await db_session.flush()

        equipo_repo = EquipoRepository(db_session)
        teams = []
        for i in range(3):
            t = await equipo_repo.upsert_by_espn_id({"espn_id": f"pos_t{i}", "nombre": f"Team {i}", "pais": "Test"})
            teams.append(t)
        await db_session.flush()

        repo = PosicionRepository(db_session)
        for i, t in enumerate(teams):
            await repo.upsert({
                "id_competicion": comp.id_competicion,
                "id_equipo": t.id_equipo,
                "temporada": 2026,
                "grupo": "General",
                "posicion": i + 1,
                "puntos": 30 - i * 3,
                "jugados": 12,
                "ganados": 10 - i,
                "empatados": 2,
                "perdidos": i,
                "goles_favor": 25 - i * 2,
                "goles_contra": 10 + i,
                "diferencia_gol": 15 - i * 3,
            })
        await db_session.flush()

        standings = await repo.get_standings(comp.id_competicion, 2026)
        assert len(standings) == 3
        assert standings[0].posicion == 1
        assert standings[1].posicion == 2
        assert standings[2].posicion == 3