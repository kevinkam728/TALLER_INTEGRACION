import asyncio
from datetime import datetime
from typing import Any

import httpx

from app.core.config import settings
from app.integrations.espn.mapper import ScoreboardDTO, StandingsDTO, map_scoreboard, map_standings_dto


class ESPNClient:
    """Cliente aislado para consumir la API de ESPN."""

    BASE_URL_V2 = "https://site.api.espn.com/apis/v2/sports/soccer"
    BASE_URL_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"

    # Competiciones europeas con calendario jul-jun
    EUROPEAN_SLUGS = {
        "eng.1", "esp.1", "ita.1", "ger.1", "fra.1",
        "uefa.champions", "uefa.europa", "uefa.europa.conf",
    }

    # Torneos de año calendario (ene-dic): Brasileirão, LPF, Copa Argentina, Libertadores, Sudamericana
    CALENDAR_YEAR_SLUGS = {
        "arg.1", "arg.copa", "conmebol.libertadores", "conmebol.sudamericana", "bra.1",
    }

    def __init__(self, timeout: float | None = None):
        self.timeout = timeout or settings.espn_timeout_seconds
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "ESPNClient":
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "application/json",
            },
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("ESPNClient not initialized. Use async context manager.")
        return self._client

    def _get_monthly_ranges(self, start_yyyymmdd: str, end_yyyymmdd: str) -> list[tuple[str, str]]:
        """Divide un rango de fechas en ventanas mensuales (YYYYMMDD)."""
        from calendar import monthrange

        start_year = int(start_yyyymmdd[:4])
        start_month = int(start_yyyymmdd[4:6])
        end_year = int(end_yyyymmdd[:4])
        end_month = int(end_yyyymmdd[4:6])

        ranges = []
        current_year, current_month = start_year, start_month

        while (current_year, current_month) <= (end_year, end_month):
            last_day = monthrange(current_year, current_month)[1]
            range_start = f"{current_year:04d}{current_month:02d}01"
            range_end = f"{current_year:04d}{current_month:02d}{last_day:02d}"
            ranges.append((range_start, range_end))

            # Avanzar al siguiente mes
            if current_month == 12:
                current_year += 1
                current_month = 1
            else:
                current_month += 1

        return ranges

    def _get_season_date_range(self, slug: str, season_year: int) -> tuple[str, str]:
        """Rango principal de fechas de la temporada (YYYYMMDD-YYYYMMDD).

        - Anual (bra.1, arg.1, arg.copa, conmebol.libertadores, conmebol.sudamericana):
          season_year0101-season_year1231.
        - Europea (jul-jun, season.year == season_year):
          season_year0701-(season_year + 1)0630.
        """
        is_european = slug in self.EUROPEAN_SLUGS
        if is_european:
            return f"{season_year}0701", f"{season_year + 1}0630"
        return f"{season_year}0101", f"{season_year}1231"

    async def _fetch_monthly_scoreboard(self, slug: str, date_start: str, date_end: str, semaphore: asyncio.Semaphore) -> list[dict]:
        """Fetch scoreboard para una ventana mensual con semáforo."""
        async with semaphore:
            url = f"{self.BASE_URL_SITE}/{slug}/scoreboard"
            params = {"dates": f"{date_start}-{date_end}", "limit": 1000}
            try:
                response = await self.client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
                return data.get("events", [])
            except httpx.HTTPStatusError as e:
                if e.response.status_code in (400, 404):
                    return []
                raise

    async def fetch_league_metadata(self, slug: str) -> dict[str, Any]:
        """
        Obtiene metadatos de la competición de ESPN sin parámetro `dates`.
        `GET https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard`
        siempre devuelve `leagues[0].logos[0].href` en ESPN.
        """
        url = f"{self.BASE_URL_SITE}/{slug}/scoreboard"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            data = response.json()
            leagues = data.get("leagues") or []
            if leagues and isinstance(leagues[0], dict):
                return leagues[0]
            return {}
        except httpx.HTTPStatusError:
            return {}
        except Exception:
            return {}

    async def fetch_season_scoreboard(self, slug: str, season_year: int) -> dict[str, Any]:
        """
        Obtiene el scoreboard completo de una temporada.
        Consulta el rango completo de fechas en ESPN (dates=YYYYMMDD-YYYYMMDD).
        Para torneos europeos consulta primero season_year0701-(season_year+1)0630 y,
        si devuelve vacío, hace fallback a (season_year-1)0701-season_year0630.
        Devuelve las deduplicadas por espn_id y los metadatos de leagues[0] (logo, etc.).
        """
        is_european = slug in self.EUROPEAN_SLUGS
        events: list[dict] = []
        league_info: dict = {}
        seen_ids: set[str] = set()

        async def _fetch_ranges(ranges: list[tuple[str, str]]) -> None:
            nonlocal events, league_info, seen_ids
            semaphore = asyncio.Semaphore(2)
            tasks = [
                self._fetch_monthly_scoreboard_with_league(slug, s, e, semaphore)
                for s, e in ranges
            ]
            # return_exceptions=True: un mes fallido (rate-limit, 4xx/5xx) no rompe
            # toda la competicion; se procesan los meses que sí devolvieron datos.
            monthly_results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in monthly_results:
                if isinstance(result, Exception):
                    continue
                evs, league = result
                if league and not league_info:
                    league_info = league
                for ev in evs:
                    eid = ev.get("id")
                    if eid and eid not in seen_ids:
                        seen_ids.add(eid)
                        events.append(ev)

        # Rango principal dividido en ventanas mensuales para traer todas las fechas
        start_date, end_date = self._get_season_date_range(slug, season_year)
        monthly_ranges = self._get_monthly_ranges(start_date, end_date)
        await _fetch_ranges(monthly_ranges)

        # Fallback europeo: si el rango principal devolvió vacío, probar la temporada anterior
        if is_european and not events:
            fb_start, fb_end = f"{season_year - 1}0701", f"{season_year}0630"
            monthly_ranges = self._get_monthly_ranges(fb_start, fb_end)
            await _fetch_ranges(monthly_ranges)

        # Filtrar por temporada.
        # - Ligas anuales (bra.1, arg.1, ...): solo la temporada solicitada, para no mezclar
        #   partidos de enero pertenecientes a la temporada anterior.
        # - Ligas europeas (jul-jun): aceptar season_year y season_year - 1 (fallback).
        if is_european:
            valid_years = {season_year, season_year - 1}
        else:
            valid_years = {season_year}
        filtered_events = []
        for ev in events:
            season = ev.get("season") if isinstance(ev.get("season"), dict) else {}
            year = season.get("year")
            if year is None or year in valid_years:
                filtered_events.append(ev)

        # Si no se obtuvieron metadatos de la competicion (ESPN no devuelve
        # 'leagues' al consultar por rango de fechas), consultar el scoreboard
        # sin parámetro `dates` que siempre devuelve leagues[0].logos[0].href.
        if not league_info:
            try:
                league_info = await self.fetch_league_metadata(slug)
            except Exception:
                league_info = {}

        return {
            "leagues": [league_info] if league_info else [],
            "events": filtered_events,
        }

    async def _fetch_monthly_scoreboard_with_league(self, slug: str, date_start: str, date_end: str, semaphore: asyncio.Semaphore) -> tuple[list[dict], dict]:
        """Fetch scoreboard para una ventana mensual con semáforo, retorna (events, league_info).

        ESPN rechaza (400) el rango `dates=YYYYMMDD-YYYYMMDD`, por lo que se consulta
        fecha por fecha (`dates=YYYYMMDD`, el formato que ESPN acepta) cubriendo todos
        los días del mes. `asyncio.Semaphore(2)` + `sleep(0.05)` entre días evitan el
        rate-limiting (403) de ESPN/Akamai.
        """
        from calendar import monthrange

        events: list[dict] = []
        league_info: dict = {}
        seen_ids: set[str] = set()

        year = int(date_start[:4])
        month = int(date_start[4:6])
        last_day = monthrange(year, month)[1]

        async with semaphore:
            for day in range(1, last_day + 1):
                # Pausa breve entre días para evitar rate-limiting de ESPN/Akamai.
                await asyncio.sleep(0.05)
                ymd = f"{year:04d}{month:02d}{day:02d}"
                url = f"{self.BASE_URL_SITE}/{slug}/scoreboard"
                # Fecha única: ESPN devuelve 400 con el rango `start-end`.
                params = {"dates": ymd}
                # Reintentos ante rate-limiting (429/503/403) de ESPN.
                ultimo_error = None
                for intento in range(4):
                    try:
                        response = await self.client.get(url, params=params)
                        response.raise_for_status()
                        data = response.json()
                        if not league_info and data.get("leagues"):
                            leagues = data.get("leagues")
                            if isinstance(leagues, list) and leagues:
                                league_info = leagues[0]
                        for ev in data.get("events", []) or []:
                            eid = ev.get("id")
                            if eid and eid not in seen_ids:
                                seen_ids.add(eid)
                                events.append(ev)
                        ultimo_error = None
                        break
                    except httpx.HTTPStatusError as e:
                        ultimo_error = e
                        if e.response.status_code in (400, 404):
                            ultimo_error = None
                            break
                        if e.response.status_code in (429, 503) and intento < 3:
                            await asyncio.sleep(0.5 * (intento + 1))
                            continue
                        raise
                    except (httpx.ReadTimeout, httpx.ConnectTimeout):
                        if intento < 3:
                            await asyncio.sleep(0.5 * (intento + 1))
                            continue
                        raise
                if ultimo_error is not None:
                    raise ultimo_error

        return events, league_info

    async def fetch_scoreboard_by_date(self, slug: str, date_yyyymmdd: str) -> dict[str, Any]:
        """Obtiene scoreboard para una fecha específica (YYYYMMDD)."""
        url = f"{self.BASE_URL_SITE}/{slug}/scoreboard"
        params = {"dates": date_yyyymmdd, "limit": 100}

        response = await self.client.get(url, params=params)
        response.raise_for_status()
        return response.json()

    async def fetch_day_scoreboard(self, slug: str, date_yyyymmdd: str) -> ScoreboardDTO:
        """Obtiene y normaliza el scoreboard de una fecha (DTO tipado, sin dict crudo)."""
        raw = await self.fetch_scoreboard_by_date(slug, date_yyyymmdd)
        return map_scoreboard(raw, slug, datetime.now().year)

    async def fetch_current_scoreboard(self, slug: str) -> ScoreboardDTO:
        """Obtiene el scoreboard vigente/próximo de ESPN (sin fecha) como DTO tipado."""
        url = f"{self.BASE_URL_SITE}/{slug}/scoreboard"
        params = {"limit": 100}

        response = await self.client.get(url, params=params)
        response.raise_for_status()
        return map_scoreboard(response.json(), slug, datetime.now().year)

    async def fetch_standings(self, slug: str, season_year: int | None = None) -> StandingsDTO:
        """Obtiene tabla de posiciones desde ESPN y la normaliza a DTO tipado.

        Consulta `site.api.espn.com/apis/v2/sports/soccer/{slug}/standings`.
        Devuelve DTO vacío si 404/400 (copas sin tabla publicada).
        """
        url = f"{self.BASE_URL_V2}/{slug}/standings"
        params: dict[str, Any] = {}
        if season_year is not None:
            params["season"] = season_year

        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            raw = response.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (400, 404):
                raw = {"children": []}
            else:
                raise
        return map_standings_dto(raw, slug)

    async def fetch_match_summary(self, slug: str, espn_event_id: str) -> dict[str, Any]:
        """Obtiene resumen detallado del partido (eventos, stats, formaciones)."""
        url = f"{self.BASE_URL_SITE}/{slug}/summary"
        params = {"event": espn_event_id}

        response = await self.client.get(url, params=params)
        response.raise_for_status()
        return response.json()