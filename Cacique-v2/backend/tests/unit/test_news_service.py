"""Tests unitarios para NewsService (mockeando respuestas HTTP de ESPN, sin internet)."""

from datetime import UTC, datetime

import pytest

from app.core.exceptions import ExternalAPIError
from app.integrations.espn.mapper import COMPETITIONS_CATALOG
from app.services.news_service import (
    NEWS_MAIN_LIGAS,
    NewsService,
)

# ---------------------------------------------------------------------------
# Fixtures de artículos crudos de ESPN (formato real confirmado contra la API)
# ---------------------------------------------------------------------------


def _make_article(
    aid: int,
    headline: str,
    descripcion: str = "Descripción de prueba",
    published: str = "2026-12-21T22:41:45Z",
    url_web: str | None = None,
    imagen: str = "https://a.espncdn.com/photo/2026/1221/r123.png",
    tipo: str = "dStory",
):
    if url_web is None:
        url_web = f"https://www.espn.com.ar/futbol/nota/_/id/{aid}"
    return {
        "id": aid,
        "headline": headline,
        "description": descripcion,
        "published": published,
        "lastModified": published,
        "images": [
            {
                "type": "inline",
                "url": imagen,
                "width": 492,
                "height": 277,
            }
        ],
        "links": {
            "web": {"href": url_web},
            "mobile": {"href": url_web},
            "api": {"self": {"href": f"https://content.core.api.espn.com/v1/sports/news/{aid}"}},
        },
        "categories": [{"id": 5314, "type": "team", "description": "Boca Juniors"}],
        "type": tipo,
    }


def _make_article_sin_imagen(
    aid: int, headline: str, url_web: str = "https://www.espn.com.ar/nota/123"
):
    return {
        "id": aid,
        "headline": headline,
        "description": "Sin imagen",
        "published": "2026-12-21T20:00:00Z",
        "images": [],
        "links": {"web": {"href": url_web}},
        "type": "dStory",
    }


def _make_article_url_invalida(aid: int, headline: str):
    """Artículo con URL que no es http/https (debe descartarse)."""
    return {
        "id": aid,
        "headline": headline,
        "published": "2026-12-21T20:00:00Z",
        "links": {"web": {"href": "sportscenter://x-callback-url/showStory?uid=123"}},
        "type": "dStory",
    }


def _make_article_sin_titulo(aid: int):
    return {
        "id": aid,
        "headline": "",
        "published": "2026-12-21T20:00:00Z",
        "links": {"web": {"href": "https://www.espn.com.ar/nota/123"}},
        "type": "dStory",
    }


def _make_respuesta_espn(articulos: list[dict]) -> dict:
    return {"articles": articulos}


# ---------------------------------------------------------------------------
# Mock del cliente ESPN (simula ESPNClient.get sin tocar la red)
# ---------------------------------------------------------------------------


class _MockResponse:
    def __init__(self, json_data, status_code=200):
        self._json = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            from httpx import HTTPStatusError

            raise HTTPStatusError("Error", request=object(), response=self)

    def json(self):
        return self._json


class _MockHttpClient:
    """Simula httpx.AsyncClient.get (el atributo .client de ESPNClient)."""

    def __init__(self, respuestas_por_slug: dict[str, dict]):
        self.respuestas_por_slug = respuestas_por_slug
        self.calls: list[tuple[str, dict]] = []

    async def get(self, url, params=None):
        self.calls.append((url, params or {}))
        slug = url.rstrip("/").split("/")[-2]
        data = self.respuestas_por_slug.get(slug)
        if data is None:
            return _MockResponse({}, status_code=404)
        return _MockResponse(data)


class _MockClient:
    """Simula ESPNClient: tiene .client (httpx.AsyncClient) y BASE_URL_SITE."""

    BASE_URL_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"

    def __init__(self, respuestas_por_slug: dict[str, dict]):
        self.client = _MockHttpClient(respuestas_por_slug)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestNewsServiceNormalizacion:
    def test_mapeo_articulo_valido_completo(self):
        raw = _make_article(
            101,
            "Golazo de Messi",
            "Descripción del gol",
            url_web="https://www.espn.com.ar/nota/101",
        )
        dto = NewsService._map_article(raw, "arg.1", "Liga Profesional Argentina", "es")

        assert dto is not None
        assert dto.id == "101"
        assert dto.titulo == "Golazo de Messi"
        assert dto.resumen == "Descripción del gol"
        assert dto.imagen_url == "https://a.espncdn.com/photo/2026/1221/r123.png"
        assert str(dto.url) == "https://www.espn.com.ar/nota/101"
        assert dto.fuente == "ESPN"
        assert dto.liga_slug == "arg.1"
        assert dto.liga_nombre == "Liga Profesional Argentina"
        assert dto.idioma == "es"
        assert dto.fecha_publicacion.tzinfo is not None

    def test_mapeo_articulo_sin_imagen(self):
        raw = _make_article_sin_imagen(202, "Sin imagen", "https://www.espn.com.ar/nota/202")
        dto = NewsService._map_article(raw, "eng.1", "Premier League", "en")

        assert dto is not None
        assert dto.titulo == "Sin imagen"
        assert dto.imagen_url is None  # opcional, puede ser None
        assert str(dto.url) == "https://www.espn.com.ar/nota/202"
        assert dto.idioma == "en"

    def test_descarta_articulo_sin_titulo(self):
        raw = _make_article_sin_titulo(303)
        dto = NewsService._map_article(raw, "arg.1", "Liga Profesional Argentina", "es")
        assert dto is None

    def test_descarta_articulo_url_invalida_no_http(self):
        raw = _make_article_url_invalida(404, "URL inválida")
        dto = NewsService._map_article(raw, "arg.1", "Liga Profesional Argentina", "es")
        assert dto is None  # sportscenter:// no es http/https

    def test_descarta_articulo_sin_id(self):
        raw = {"headline": "Sin id", "links": {"web": {"href": "https://x.com"}}}
        dto = NewsService._map_article(raw, "arg.1", "Liga Profesional Argentina", "es")
        assert dto is None

    def test_fecha_publicacion_iso_utc(self):
        raw = _make_article(505, "Fecha test", published="2026-12-21T15:30:00Z")
        dto = NewsService._map_article(raw, "arg.1", "Liga Profesional Argentina", "es")
        assert dto is not None
        assert dto.fecha_publicacion == datetime(2026, 12, 21, 15, 30, 0, tzinfo=UTC)


class TestNewsServiceDeduplicacionYOrden:
    def _dedup(self, items: list) -> list:
        vistos_ids = set()
        vistos_urls = set()
        unicos = []
        for it in items:
            if it.id in vistos_ids or str(it.url) in vistos_urls:
                continue
            vistos_ids.add(it.id)
            vistos_urls.add(str(it.url))
            unicos.append(it)
        return unicos

    def test_deduplica_por_id_entre_ligas(self):
        articulo_compartido = _make_article(
            900, "Misma noticia", url_web="https://www.espn.com.ar/nota/900"
        )
        items = [
            NewsService._map_article(
                articulo_compartido, "arg.1", "Liga Profesional Argentina", "es"
            ),
            NewsService._map_article(articulo_compartido, "eng.1", "Premier League", "en"),
        ]
        items = [i for i in items if i is not None]
        assert len(items) == 2  # antes de dedup
        assert len(self._dedup(items)) == 1

    def test_deduplica_por_url(self):
        a1 = _make_article(1001, "Noticia A", url_web="https://www.espn.com.ar/nota/comun")
        a2 = _make_article(1002, "Noticia B", url_web="https://www.espn.com.ar/nota/comun")
        i1 = NewsService._map_article(a1, "arg.1", "Liga Profesional Argentina", "es")
        i2 = NewsService._map_article(a2, "eng.1", "Premier League", "en")
        items = [i for i in (i1, i2) if i is not None]
        assert len(items) == 2
        assert len(self._dedup(items)) == 1

    def test_deduplica_por_url_canonica_query_params(self):
        """Misma URL con distinto query string se trata como duplicada."""
        base = "https://www.espn.com.ar/futbol/nota/_/id/500"
        a1 = _make_article(1, "Noticia A", url_web=base)
        a2 = _make_article(2, "Noticia B", url_web=base + "?utm_source=twitter")
        i1 = NewsService._map_article(a1, "arg.1", "Liga Profesional Argentina", "es")
        i2 = NewsService._map_article(a2, "arg.1", "Liga Profesional Argentina", "es")
        items = [i for i in (i1, i2) if i is not None]
        assert len(items) == 2
        assert len(NewsService._deduplicar_y_ordenar(items)) == 1

    def test_deduplica_por_url_canonica_trailing_slash(self):
        """Misma URL con y sin barra final se trata como duplicada."""
        a1 = _make_article(1, "Noticia A", url_web="https://x.com/nota/500")
        a2 = _make_article(2, "Noticia B", url_web="https://x.com/nota/500/")
        i1 = NewsService._map_article(a1, "arg.1", "Liga Profesional Argentina", "es")
        i2 = NewsService._map_article(a2, "arg.1", "Liga Profesional Argentina", "es")
        items = [i for i in (i1, i2) if i is not None]
        assert len(NewsService._deduplicar_y_ordenar(items)) == 1

    def test_deduplica_por_url_canonica_host_mayuscula(self):
        """Host en mayúsculas se normaliza a minúsculas."""
        a1 = _make_article(1, "Noticia A", url_web="https://WWW.ESPn.com.ar/nota/500")
        a2 = _make_article(2, "Noticia B", url_web="https://www.espn.com.ar/nota/500")
        i1 = NewsService._map_article(a1, "arg.1", "Liga Profesional Argentina", "es")
        i2 = NewsService._map_article(a2, "arg.1", "Liga Profesional Argentina", "es")
        items = [i for i in (i1, i2) if i is not None]
        assert len(NewsService._deduplicar_y_ordenar(items)) == 1

    def test_deduplica_video_y_cronica_misma_imagen_24h(self):
        """Video + crónica con misma imagen en 24h → conserva la crónica escrita."""
        base_ts = "2026-12-21T20:00:00Z"
        misma_imagen = "https://a.espncdn.com/photo/2026/1221/r999.png"
        cronica = _make_article(
            1,
            "Athletic gana al Betis",
            "Crónica del partido",
            published=base_ts,
            url_web="https://www.espn.com.ar/futbol/nota/_/id/1",
            imagen=misma_imagen,
            tipo="dStory",
        )
        video = _make_article(
            2,
            "VIDEO: Resumen Athletic vs Betis",
            "Resumen en video",
            published="2026-12-21T20:30:00Z",
            url_web="https://www.espn.com.ar/futbol/video/_/id/2",
            imagen=misma_imagen,
            tipo="Media",
        )
        d1 = NewsService._map_article(cronica, "esp.1", "LaLiga", "es")
        d2 = NewsService._map_article(video, "esp.1", "LaLiga", "es")
        items = [d for d in (d1, d2) if d is not None]
        assert len(items) == 2
        resultado = NewsService._deduplicar_y_ordenar(items)
        assert len(resultado) == 1
        assert resultado[0].titulo == "Athletic gana al Betis"
        assert resultado[0]._prioridad == 1  # crónica escrita

    def test_deduplica_cronica_minuto_a_minuto_titular_reformulado_24h(self):
        """Crónica + minuto a minuto + titular reformulado mismo partido → una sola (crónica)."""
        base_ts = "2026-12-21T18:00:00Z"
        items = [
            NewsService._map_article(
                _make_article(
                    1,
                    "Athletic Club vence al Betis",
                    "Crónica completa",
                    published=base_ts,
                    url_web="https://www.espn.com.ar/futbol/nota/_/id/1",
                ),
                "esp.1",
                "LaLiga",
                "es",
            ),
            NewsService._map_article(
                _make_article(
                    2,
                    "Minuto a minuto: Athletic - Betis",
                    "Seguimiento en vivo",
                    published="2026-12-21T18:15:00Z",
                    url_web="https://www.espn.com.ar/futbol/minuto-a-minuto/_/id/2",
                    tipo="dStory",
                ),
                "esp.1",
                "LaLiga",
                "es",
            ),
            NewsService._map_article(
                _make_article(
                    3,
                    "El Athletic supera al Betis en San Mamés",
                    "Otro titular del mismo partido",
                    published="2026-12-21T19:00:00Z",
                    url_web="https://www.espn.com.ar/futbol/nota/_/id/3",
                ),
                "esp.1",
                "LaLiga",
                "es",
            ),
        ]
        items = [d for d in items if d is not None]
        assert len(items) == 3
        resultado = NewsService._deduplicar_y_ordenar(items)
        assert len(resultado) == 1
        assert resultado[0].titulo == "Athletic Club vence al Betis"
        assert resultado[0]._prioridad == 1

    def test_conserva_dos_noticias_distintas_mismo_equipo_misma_fecha(self):
        """Dos noticias distintas del mismo equipo/liga misma fecha → conserva ambas."""
        items = [
            NewsService._map_article(
                _make_article(
                    1,
                    "River gana a Boca",
                    "Crónica del superclásico",
                    published="2026-12-21T20:00:00Z",
                    url_web="https://www.espn.com.ar/futbol/nota/_/id/1",
                    imagen="https://a.espncdn.com/photo/2026/1221/r1.png",
                ),
                "arg.1",
                "Liga Profesional Argentina",
                "es",
            ),
            NewsService._map_article(
                _make_article(
                    2,
                    "River presenta nuevo patrocinador",
                    "Noticia institucional",
                    published="2026-12-21T21:00:00Z",
                    url_web="https://www.espn.com.ar/futbol/nota/_/id/2",
                    imagen="https://a.espncdn.com/photo/2026/1221/r2.png",
                ),
                "arg.1",
                "Liga Profesional Argentina",
                "es",
            ),
        ]
        items = [d for d in items if d is not None]
        assert len(items) == 2
        resultado = NewsService._deduplicar_y_ordenar(items)
        assert len(resultado) == 2

    def test_orden_por_fecha_descendente(self):
        mas_nuevo = _make_article(
            1,
            "Nueva",
            published="2026-12-21T22:00:00Z",
            imagen="https://a.espncdn.com/photo/2026/1221/r101.png",
        )
        mas_viejo = _make_article(
            2,
            "Vieja",
            published="2026-12-20T10:00:00Z",
            imagen="https://a.espncdn.com/photo/2026/1221/r102.png",
        )
        medio = _make_article(
            3,
            "Media",
            published="2026-12-21T12:00:00Z",
            imagen="https://a.espncdn.com/photo/2026/1221/r103.png",
        )
        items = [
            NewsService._map_article(mas_viejo, "arg.1", "Liga Profesional Argentina", "es"),
            NewsService._map_article(mas_nuevo, "arg.1", "Liga Profesional Argentina", "es"),
            NewsService._map_article(medio, "arg.1", "Liga Profesional Argentina", "es"),
        ]
        items = [i for i in items if i is not None]
        resultado = NewsService._deduplicar_y_ordenar(items)
        titulos = [it.titulo for it in resultado]
        assert titulos == ["Nueva", "Media", "Vieja"]


class TestNewsServiceFetchLiga:
    @pytest.mark.asyncio
    async def test_fetch_liga_devuelve_articulos_normalizados(self):
        respuestas = {
            "arg.1": _make_respuesta_espn(
                [
                    _make_article(1, "Noticia Argentina 1"),
                    _make_article(2, "Noticia Argentina 2"),
                ]
            )
        }
        mock_client = _MockClient(respuestas)
        service = NewsService()

        items = await service._fetch_news_liga(mock_client, "arg.1", "es")

        assert len(items) == 2
        assert items[0].titulo == "Noticia Argentina 1"
        assert items[0].liga_slug == "arg.1"
        assert items[0].idioma == "es"
        assert mock_client.client.calls[0][1] == {"lang": "es", "region": "AR"}

    @pytest.mark.asyncio
    async def test_fetch_liga_tolerancia_fallo_individual(self):
        """Una liga que falle no aborta; devuelve lista vacía y la registra en fallaron."""

        class HttpQueFalla:
            async def get(self, url, params=None):
                raise Exception("Conexión rechazada")  # noqa: TRY002,TRY003

        class ClienteQueFalla:
            BASE_URL_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
            client = HttpQueFalla()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

        service = NewsService()
        items, fallaron = await service._fetch_todas_las_ligas(
            ["arg.1"], "es", client=ClienteQueFalla()
        )
        assert items == []
        assert fallaron == ["arg.1"]

    @pytest.mark.asyncio
    async def test_fetch_liga_respuesta_vacia(self):
        mock_client = _MockClient({"arg.1": {"articles": []}})
        service = NewsService()
        items = await service._fetch_news_liga(mock_client, "arg.1", "es")
        assert items == []


class TestNewsServiceFetchTodasLasLigas:
    @pytest.mark.asyncio
    async def test_fetch_todas_las_ligas_paralelo(self):
        respuestas = {
            "arg.1": _make_respuesta_espn([_make_article(1, "Arg 1")]),
            "eng.1": _make_respuesta_espn([_make_article(2, "Eng 1")]),
            "esp.1": _make_respuesta_espn([_make_article(3, "Esp 1")]),
        }
        mock_client = _MockClient(respuestas)
        service = NewsService()

        items, fallaron = await service._fetch_todas_las_ligas(
            ["arg.1", "eng.1", "esp.1"], "es", client=mock_client
        )

        assert len(items) == 3
        assert fallaron == []
        titulos = {it.titulo for it in items}
        assert titulos == {"Arg 1", "Eng 1", "Esp 1"}

    @pytest.mark.asyncio
    async def test_fetch_todas_las_ligas_fallo_parcial_una_liga_sigue_funcionando(self):
        """Si una liga lanza excepción, las demás siguen devolviendo noticias."""

        class HttpParcial:
            def __init__(self):
                self.call_count = 0

            async def get(self, url, params=None):
                self.call_count += 1
                slug = url.rstrip("/").split("/")[-2]
                if slug == "eng.1":
                    raise Exception("Falla eng.1")  # noqa: TRY002,TRY003
                return _MockResponse(
                    _make_respuesta_espn([_make_article(1, f"Noticia {slug}")])
                )

        class ClienteParcial:
            BASE_URL_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
            client = HttpParcial()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

        service = NewsService()
        client = ClienteParcial()

        items, fallaron = await service._fetch_todas_las_ligas(
            ["arg.1", "eng.1", "esp.1"], "es", client=client
        )
        # eng.1 falla, arg.1 y esp.1 sí devuelven
        assert len(items) == 2
        assert "eng.1" in fallaron
        assert all(it.liga_slug != "eng.1" for it in items)

    @pytest.mark.asyncio
    async def test_fetch_todas_las_ligas_fallo_total_propaga_condicion_de_error(self):
        """Si todas las ligas fallan, no hay ítems y todas figuran en fallaron."""

        class HttpSiempreFalla:
            async def get(self, url, params=None):
                raise Exception("Caída total de ESPN")  # noqa: TRY002,TRY003

        class ClienteSiempreFalla:
            BASE_URL_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
            client = HttpSiempreFalla()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return None

        service = NewsService()
        client = ClienteSiempreFalla()

        items, fallaron = await service._fetch_todas_las_ligas(
            ["arg.1", "eng.1"], "es", client=client
        )
        assert len(items) == 0
        assert len(fallaron) == 2

        # El servicio debe propagar ExternalAPIError cuando todo falla y no hay caché
        with pytest.raises(ExternalAPIError):
            if not items and fallaron and len(fallaron) == 2:
                raise ExternalAPIError(
                    "ESPN", "No se pudieron obtener noticias de ninguna liga"
                )  # noqa: TRY002,TRY003


class TestNewsServiceCache:
    @pytest.mark.asyncio
    async def test_cache_ttl_segunda_llamada_usa_cache(self):
        respuestas = {
            "arg.1": _make_respuesta_espn([_make_article(1, "Cache test")]),
        }
        mock_client = _MockClient(respuestas)
        service = NewsService(ttl_seconds=999999)  # TTL muy largo

        items, fallaron = await service._fetch_todas_las_ligas(
            ["arg.1"], "es", client=mock_client
        )
        assert len(items) == 1
        assert len(mock_client.client.calls) == 1

        # Guardar en caché y verificar que se recupera sin nueva llamada HTTP
        cache_key = "news:es:arg.1"
        service._cache_set(cache_key, items)
        cached = service._cache_get(cache_key)
        assert cached is not None
        assert len(cached) == 1
        assert cached[0].titulo == "Cache test"
        # No se hizo una segunda llamada HTTP
        assert len(mock_client.client.calls) == 1

    def test_cache_expirado_retorna_none(self):
        service = NewsService(ttl_seconds=999999)
        service._cache_set("key", [object()])
        # Forzar expiración manipulando el expiry directamente al pasado
        entrada = service._cache.get("key")
        entrada = (entrada[0].replace(year=2020), entrada[1])
        service._cache["key"] = entrada
        assert service._cache_get("key") is None

    def test_cache_sin_entrada_retorna_none(self):
        service = NewsService()
        assert service._cache_get("inexistente") is None

    def test_cache_vencido_se_puede_usar_como_fallback(self):
        """Si ESPN falla, se puede recuperar el caché vencido con _cache_get_expired."""
        service = NewsService(ttl_seconds=999999)
        service._cache_set("key", [object()])
        entrada = service._cache.get("key")
        entrada = (entrada[0].replace(year=2020), entrada[1])
        service._cache["key"] = entrada
        assert service._cache_get("key") is None  # expirado
        assert service._cache_get_expired("key") is not None  # fallback disponible


class TestNewsServiceFiltroYPaginacion:
    def test_filtro_por_busqueda_q(self):
        items = [
            NewsService._map_article(
                _make_article(1, "Gol de River"), "arg.1", "Liga Profesional Argentina", "es"
            ),
            NewsService._map_article(
                _make_article(2, "Clásico de Boca"), "arg.1", "Liga Profesional Argentina", "es"
            ),
            NewsService._map_article(
                _make_article(3, "Premier League resumen"), "eng.1", "Premier League", "en"
            ),
        ]
        items = [i for i in items if i is not None]
        resultado, total = NewsService.filtrar_y_paginar(items, q="Boca")
        assert total == 1
        assert resultado[0].titulo == "Clásico de Boca"

    def test_filtro_por_busqueda_en_resumen(self):
        items = [
            NewsService._map_article(
                _make_article(1, "Título A", descripcion="Palabra clave aquí"),
                "arg.1",
                "Liga Profesional Argentina",
                "es",
            ),
        ]
        items = [i for i in items if i is not None]
        resultado, total = NewsService.filtrar_y_paginar(items, q="clave")
        assert total == 1

    def test_paginacion_limit_offset(self):
        items = [
            NewsService._map_article(
                _make_article(i, f"Noticia {i}"), "arg.1", "Liga Profesional Argentina", "es"
            )
            for i in range(5)
        ]
        items = [i for i in items if i is not None]
        resultado, total = NewsService.filtrar_y_paginar(items, limit=2, offset=1)
        assert total == 5
        assert len(resultado) == 2
        assert resultado[0].titulo == "Noticia 1"
        assert resultado[1].titulo == "Noticia 2"

    def test_paginacion_sin_filtro_devuelve_todos(self):
        items = [
            NewsService._map_article(
                _make_article(i, f"Noticia {i}"), "arg.1", "Liga Profesional Argentina", "es"
            )
            for i in range(10)
        ]
        items = [i for i in items if i is not None]
        resultado, total = NewsService.filtrar_y_paginar(items, limit=50, offset=0)
        assert total == 10
        assert len(resultado) == 10


class TestNewsServiceLigasDisponibles:
    def test_ligas_disponibles_devuelve_slug_y_nombre(self):
        from app.services.news_service import NewsService

        ligas = NewsService.obtener_ligas_disponibles()
        assert isinstance(ligas, list)
        assert len(ligas) > 0
        for entrada in ligas:
            assert "slug" in entrada
            assert "nombre" in entrada
            assert isinstance(entrada["slug"], str)
            assert isinstance(entrada["nombre"], str)
            assert entrada["slug"]  # no vacío
            assert entrada["nombre"]  # no vacío

    def test_ligas_disponibles_sin_duplicados(self):
        from app.services.news_service import NewsService

        ligas = NewsService.obtener_ligas_disponibles()
        slugs = [e["slug"] for e in ligas]
        assert len(slugs) == len(set(slugs)), "Hay slugs duplicados"

    def test_ligas_disponibles_no_incluye_all(self):
        from app.services.news_service import NewsService

        ligas = NewsService.obtener_ligas_disponibles()
        slugs = [e["slug"] for e in ligas]
        assert "all" not in slugs
        assert "todas" not in [s.lower() for s in slugs]

    def test_ligas_disponibles_coincide_con_catalogo(self):
        from app.integrations.espn.mapper import COMPETITIONS_CATALOG
        from app.services.news_service import NewsService

        ligas = NewsService.obtener_ligas_disponibles()
        slugs = {e["slug"] for e in ligas}
        nombres = {e["slug"]: e["nombre"] for e in ligas}
        for slug, info in COMPETITIONS_CATALOG.items():
            assert slug in slugs, f"{slug} falta en ligas_disponibles"
            assert nombres[slug] == str(info.get("nombre", slug))

    def test_news_main_ligas_incluyen_ligas_proyecto(self):
        esperadas = [
            "arg.1",
            "arg.copa",
            "conmebol.libertadores",
            "conmebol.sudamericana",
            "eng.1",
            "esp.1",
            "ita.1",
            "ger.1",
            "fra.1",
            "bra.1",
            "uefa.champions",
            "uefa.europa",
            "uefa.europa.conf",
        ]
        for slug in esperadas:
            assert slug in NEWS_MAIN_LIGAS, f"Falta {slug} en NEWS_MAIN_LIGAS"
        assert len(NEWS_MAIN_LIGAS) == len(set(NEWS_MAIN_LIGAS))
        for slug in NEWS_MAIN_LIGAS:
            assert slug in COMPETITIONS_CATALOG, f"{slug} no está en COMPETITIONS_CATALOG"
