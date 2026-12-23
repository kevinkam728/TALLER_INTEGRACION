import asyncio
import logging
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse, urlunparse

from app.core.exceptions import ExternalAPIError
from app.integrations.espn import ESPNClient
from app.integrations.espn.mapper import COMPETITIONS_CATALOG
from app.schemas.news import NewsItemDTO

logger = logging.getLogger(__name__)

# Tiempo de vida del caché en memoria (segundos). Configurable vía setting simple.
NEWS_CACHE_TTL_SECONDS = 15 * 60  # 15 minutos

# Ventana de tiempo (en horas) para considerar dos noticias como la misma historia.
VENTANA_HISTORIA_HORAS = 24

# Umbrales de deduplicación por misma historia.
PALABRAS_CLAVE_MINIMO = 2
JACCARD_UMBRAL = 0.5
PALABRA_MIN_LEN = 3

# Ligas principales para consultar cuando se pide "all" o se omite `liga`.
# Se reutilizan los slugs ya definidos en COMPETITIONS_CATALOG (no se duplican).
NEWS_MAIN_LIGAS: list[str] = [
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

# Prefijos que se quitan del titular para normalizarlo y detectar la misma historia.
PREFIJOS_TITULAR = (
    "video:",
    "resumen:",
    "en vivo:",
    "minuto a minuto:",
    "vivo:",
    "directo:",
)

# Palabras genéricas/stopwords que no ayudan a identificar una historia única.
STOPWORDS = {
    "resumen",
    "video",
    "liga",
    "fecha",
    "gol",
    "partido",
    "por",
    "ante",
    "vs",
    "vs.",
    "contra",
    "el",
    "la",
    "los",
    "las",
    "de",
    "del",
    "en",
    "y",
    "a",
    "con",
    "según",
    "cronica",
    "crónica",
    "minuto",
}


class NewsService:
    """Servicio de noticias de fútbol que reutiliza el cliente/config de ESPN.

    No crea tablas nuevas en PostgreSQL; solo consume el endpoint /news de ESPN
    y devuelve DTOs Pydantic normalizados.
    """

    def __init__(self, ttl_seconds: int | None = None):
        self.ttl_seconds = ttl_seconds or NEWS_CACHE_TTL_SECONDS
        self._cache: dict[str, tuple[datetime, list[NewsItemDTO]]] = {}

    # ------------------------------------------------------------------
    # Caché en memoria con TTL
    # ------------------------------------------------------------------
    def _cache_get(self, key: str) -> list[NewsItemDTO] | None:
        """Devuelve el caché si existe y no ha expirado.

        Importante: no elimina la entrada expirada del diccionario para que,
        si ESPN falla por completo, la ruta pueda decidir usar el caché vencido
        como fallback (ver ``get_noticias``).
        """
        entrada = self._cache.get(key)
        if not entrada:
            return None
        expiry, items = entrada
        if datetime.now(UTC) > expiry:
            return None  # expirado, pero se conserva la entrada para posible fallback
        return items

    def _cache_get_expired(self, key: str) -> list[NewsItemDTO] | None:
        """Devuelve el caché incluso si ha expirado (fallback ante fallo total de ESPN)."""
        entrada = self._cache.get(key)
        if not entrada:
            return None
        _, items = entrada
        return items

    def _cache_set(self, key: str, items: list[NewsItemDTO]) -> None:
        expiry = datetime.now(UTC).__class__.fromtimestamp(
            datetime.now(UTC).timestamp() + self.ttl_seconds, tz=UTC
        )
        self._cache[key] = (expiry, items)

    # ------------------------------------------------------------------
    # Utilidades de normalización para deduplicación
    # ------------------------------------------------------------------
    @staticmethod
    def _strip_accents(texto: str) -> str:
        """Quita tildes y diacríticos de un texto."""
        return "".join(
            c
            for c in unicodedata.normalize("NFD", texto)
            if unicodedata.category(c) != "Mn"
        )

    @classmethod
    def _normalizar_texto(cls, texto: str) -> str:
        """Normaliza texto: minúsculas, sin tildes, sin puntuación."""
        texto = cls._strip_accents(texto.lower())
        texto = re.sub(r"[^\w\s]", " ", texto)
        return re.sub(r"\s+", " ", texto).strip()

    @classmethod
    def _normalizar_titular(cls, titulo: str) -> str:
        """Normaliza un titular quitando prefijos genéricos y stopwords."""
        texto = cls._normalizar_texto(titulo)
        for pref in PREFIJOS_TITULAR:
            if texto.startswith(pref):
                texto = texto[len(pref):].strip()
                break
        palabras = [p for p in texto.split() if p and p not in STOPWORDS]
        return " ".join(palabras)

    @staticmethod
    def _canonicalizar_url(url: str) -> str:
        """Devuelve la URL canónica: sin query, fragmento, host minúscula."""
        try:
            parsed = urlparse(url.strip())
        except ValueError:
            return url.strip()
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return url.strip()
        netloc = parsed.netloc.lower()
        path = parsed.path.rstrip("/") or "/"
        return urlunparse((parsed.scheme, netloc, path, "", "", ""))

    @classmethod
    def _canonicalizar_imagen(cls, url: str | None) -> str | None:
        """Normaliza una URL de imagen quitando parámetros de resize/crop."""
        if not url:
            return None
        try:
            parsed = urlparse(url.strip())
        except ValueError:
            return None
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None
        netloc = parsed.netloc.lower()
        path = parsed.path.rstrip("/") or "/"
        return urlunparse((parsed.scheme, netloc, path, "", "", ""))

    @classmethod
    def _tipo_nota_prioridad(cls, raw: dict[str, Any], titulo: str) -> int:
        """Devuelve prioridad numérica (menor = más importante) para elegir cuál conserva.

        1: crónica escrita normal (dStory)
        2: video / Media
        3: minuto a minuto / liveblog
        """
        tipo = str(raw.get("type", "")).lower()
        titulo_norm = cls._normalizar_texto(titulo)

        if "minuto" in titulo_norm and ("minuto" in titulo_norm or "vivo" in titulo_norm):
            return 3
        if tipo == "media" or "video" in titulo_norm:
            return 2
        return 1

    # ------------------------------------------------------------------
    # Normalización de un artículo crudo de ESPN a NewsItemDTO
    # ------------------------------------------------------------------
    @classmethod
    def _map_article(
        cls, raw: dict[str, Any], slug: str, liga_nombre: str, idioma: str | None
    ) -> NewsItemDTO | None:
        """Mapea un artículo crudo de ESPN a NewsItemDTO o lo descarta si es inválido."""
        if not isinstance(raw, dict):
            return None

        espn_id = raw.get("id")
        if espn_id is None:
            return None
        article_id = str(espn_id)

        titulo = raw.get("headline") or raw.get("title")
        if not cls._titulo_valido(titulo):
            return None
        titulo = str(titulo).strip()

        resumen = cls._resumen_valido(raw.get("description"))
        imagen_url = cls._extraer_imagen(raw.get("images"))
        url = cls._extraer_url(raw.get("links"))
        if not url:
            return None  # descartar ítems sin URL válida

        fecha_publicacion = cls._extraer_fecha(raw)
        prioridad = cls._tipo_nota_prioridad(raw, titulo)

        dto = NewsItemDTO(
            id=article_id,
            titulo=titulo,
            resumen=resumen,
            imagen_url=imagen_url,
            url=url,
            fuente="ESPN",
            liga_slug=slug,
            liga_nombre=liga_nombre,
            fecha_publicacion=fecha_publicacion,
            idioma=idioma,
        )
        dto._prioridad = prioridad
        dto._titulo_normalizado = cls._normalizar_titular(titulo)
        dto._url_canonica = cls._canonicalizar_url(url)
        dto._imagen_canonica = cls._canonicalizar_imagen(imagen_url)
        return dto

    @staticmethod
    def _titulo_valido(titulo: Any) -> bool:
        return isinstance(titulo, str) and titulo.strip() != ""

    @staticmethod
    def _resumen_valido(resumen: Any) -> str | None:
        if resumen is None:
            return None
        texto = str(resumen).strip()
        return texto or None

    @staticmethod
    def _extraer_imagen(images: Any) -> str | None:
        if not isinstance(images, list):
            return None
        for img in images:
            if not isinstance(img, dict):
                continue
            url = NewsService._valid_http_url(img.get("url"))
            if url:
                return url
        return None

    @staticmethod
    def _valid_http_url(value: Any) -> str | None:
        """Devuelve la URL solo si es http/https válida, None en caso contrario."""
        if not isinstance(value, str):
            return None
        try:
            parsed = urlparse(value.strip())
        except ValueError:
            return None
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return None
        return value.strip()

    @staticmethod
    def _extraer_url(links: Any) -> str | None:
        """Extrae la primera URL http/https válida (web -> mobile -> api.self)."""
        if not isinstance(links, dict):
            return None
        for key in ("web", "mobile", "api"):
            bloque = links.get(key)
            if isinstance(bloque, dict):
                href = bloque.get("href")
                url = NewsService._valid_http_url(href) if isinstance(href, str) else None
                if url:
                    return url
        return None

    @staticmethod
    def _extraer_fecha(raw: dict[str, Any]) -> datetime:
        for campo in ("published", "lastModified"):
            valor = raw.get(campo)
            if isinstance(valor, str) and valor:
                try:
                    return datetime.fromisoformat(valor.replace("Z", "+00:00"))
                except ValueError:
                    continue
        return datetime.now(UTC)

    # ------------------------------------------------------------------
    # Fetch de noticias desde ESPN para una liga
    # ------------------------------------------------------------------
    async def _fetch_news_liga(
        self, client: ESPNClient, slug: str, idioma: str | None
    ) -> list[NewsItemDTO]:
        """Obtiene y normaliza noticias de una sola liga, tolerando fallos individuales."""
        catalogo = COMPETITIONS_CATALOG.get(slug, {})
        liga_nombre = str(catalogo.get("nombre", slug))

        url = f"{client.BASE_URL_SITE}/{slug}/news"
        params: dict[str, Any] = {}
        if idioma:
            params["lang"] = idioma
            params["region"] = "AR" if idioma == "es" else "US"

        response = await client.client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

        articles = data.get("articles", []) if isinstance(data, dict) else []
        if not isinstance(articles, list):
            articles = []

        items: list[NewsItemDTO] = []
        for raw in articles:
            try:
                dto = self._map_article(raw, slug, liga_nombre, idioma)
                if dto is not None:
                    items.append(dto)
            except Exception:  # noqa: BLE001 - un artículo inválido no debe abortar la lista
                continue

        return items

    # ------------------------------------------------------------------
    # Obtener todas las noticias (con caché y fallback)
    # ------------------------------------------------------------------
    async def get_noticias(
        self,
        idioma: str | None = "es",
        ligas: list[str] | None = None,
    ) -> list[NewsItemDTO]:
        """Devuelve noticias normalizadas de las ligas solicitadas (o todas las principales).

        Usa caché en memoria con TTL. Si ESPN falla totalmente y no hay caché previo,
        propaga ExternalAPIError para que la ruta lo mapee a 503.
        Si hay caché (incluso expirado) y ESPN falla, se devuelve el último caché como fallback.
        """
        slugs = self._resolver_slugs(ligas)
        if not slugs:
            return []

        cache_key = f"news:{idioma}:{','.join(slugs)}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            logger.info("news.cache.hit slugs=%s count=%s", slugs, len(cached))
            return cached

        items, fallaron = await self._fetch_todas_las_ligas(slugs, idioma)

        unicos = self._deduplicar_y_ordenar(items)

        if not unicos:
            # ESPN no devolvió nada. Intentar fallback con caché (incluso expirado).
            cached_expired = self._cache_get_expired(cache_key)
            if cached_expired is not None:
                logger.warning(
                    "news.espn.total_fallo.usando_cache_vencido slugs=%s count=%s",
                    slugs,
                    len(cached_expired),
                )
                return cached_expired
            if fallaron and len(fallaron) == len(slugs):
                # ESPN falló totalmente y no hay caché previo
                raise ExternalAPIError(
                    "ESPN",
                    f"No se pudieron obtener noticias de ninguna liga ({', '.join(fallaron)})",
                )

        self._cache_set(cache_key, unicos)
        logger.info(
            "news.fetch.ok slugs=%s total=%s fallaron=%s", slugs, len(unicos), fallaron
        )
        return unicos

    def _resolver_slugs(self, ligas: list[str] | None) -> list[str]:
        """Resuelve y valida los slugs de liga a consultar contra el catálogo compartido."""
        slugs = ligas or list(NEWS_MAIN_LIGAS)
        return [s for s in slugs if s in COMPETITIONS_CATALOG]

    async def _fetch_todas_las_ligas(
        self, slugs: list[str], idioma: str | None, client: ESPNClient | None = None
    ) -> tuple[list[NewsItemDTO], list[str]]:
        """Obtiene noticias de varias ligas en paralelo con manejo individual de fallos.

        Si `client` se proporciona se reutiliza (útil en tests); si no, se crea uno nuevo.
        """
        owns_client = client is None
        if owns_client:
            client = ESPNClient()

        try:
            async with client:
                resultados = await asyncio.gather(
                    *(self._fetch_news_liga(client, slug, idioma) for slug in slugs),
                    return_exceptions=True,
                )
        finally:
            if owns_client:
                pass

        items: list[NewsItemDTO] = []
        fallaron: list[str] = []
        for slug, resultado in zip(slugs, resultados, strict=False):
            if isinstance(resultado, Exception):
                fallaron.append(slug)
                logger.warning("news.liga.exception slug=%s error=%s", slug, resultado)
                continue
            items.extend(resultado)
        return items, fallaron

    # ------------------------------------------------------------------
    # Deduplicación fuerte
    # ------------------------------------------------------------------
    @staticmethod
    def _palabras_clave(titulo_normalizado: str) -> set[str]:
        """Extrae palabras clave relevantes de un titular normalizado."""
        return {
            p
            for p in titulo_normalizado.split()
            if len(p) >= PALABRA_MIN_LEN and p not in STOPWORDS
        }

    @classmethod
    def _misma_historia(
        cls, a: NewsItemDTO, b: NewsItemDTO, ventana_horas: int = VENTANA_HISTORIA_HORAS
    ) -> bool:
        """Determina si dos noticias son la misma historia dentro de una ventana de tiempo."""
        # Deben ser de la misma liga y estar cercanas en tiempo
        if a.liga_slug != b.liga_slug:
            return False
        delta = abs((a.fecha_publicacion - b.fecha_publicacion).total_seconds())
        if delta > ventana_horas * 3600:
            return False

        # 1. Título normalizado idéntico -> misma historia
        if a._titulo_normalizado and a._titulo_normalizado == b._titulo_normalizado:
            return True

        # 2. Comparten palabras clave relevantes (>= 2 nombres propios/equipos)
        kw_a = cls._palabras_clave(a._titulo_normalizado or "")
        kw_b = cls._palabras_clave(b._titulo_normalizado or "")
        if kw_a and kw_b:
            interseccion = kw_a & kw_b
            if len(interseccion) >= PALABRAS_CLAVE_MINIMO:
                return True
            # Jaccard alto también indica misma historia
            union = kw_a | kw_b
            if union and len(interseccion) / len(union) >= JACCARD_UMBRAL:
                return True

        return False

    @classmethod
    def _deduplicar_y_ordenar(cls, items: list[NewsItemDTO]) -> list[NewsItemDTO]:
        """Elimina duplicados fuertes y ordena por fecha descendente.

        Reglas de deduplicación (en orden):
        1. Id ESPN repetido.
        2. URL canónica repetida (sin query/fragmento/trailing slash/host mayúscula).
        3. Imagen canónica idéntica dentro de 24 h (misma historia: crónica + video).
        4. Misma historia en 24 h (mismo titular normalizado o >=2 palabras clave en común),
           conservando la de mayor prioridad (crónica > video > minuto a minuto).
        """
        vistos_ids: set[str] = set()
        vistos_urls: set[str] = set()
        vistos_imagenes: dict[str, datetime] = {}  # url_canonica -> fecha_publicacion
        unicos: list[NewsItemDTO] = []

        for item in items:
            # 1. Deduplicar por id ESPN
            if item.id in vistos_ids:
                continue
            # 2. Deduplicar por URL canónica
            url_can = item._url_canonica or str(item.url)
            if url_can in vistos_urls:
                continue
            # 3. Deduplicar por imagen idéntica en ventana de 24 h
            img_can = item._imagen_canonica
            if img_can:
                prev_fecha = vistos_imagenes.get(img_can)
                if prev_fecha is not None:
                    delta = abs((item.fecha_publicacion - prev_fecha).total_seconds())
                    if delta <= VENTANA_HISTORIA_HORAS * 3600:
                        continue  # misma imagen reciente -> misma historia, descartar
                vistos_imagenes[img_can] = item.fecha_publicacion

            vistos_ids.add(item.id)
            vistos_urls.add(url_can)
            unicos.append(item)

        # 4. Deduplicar por misma historia en 24 h (conservar mayor prioridad)
        unicos = cls._fusionar_mismas_historias(unicos)

        unicos.sort(key=lambda x: x.fecha_publicacion, reverse=True)
        return unicos

    @classmethod
    def _fusionar_mismas_historias(cls, items: list[NewsItemDTO]) -> list[NewsItemDTO]:
        """Agrupa noticias de la misma historia y conserva la de mayor prioridad."""
        resultado: list[NewsItemDTO] = []
        usados: set[int] = set()

        # Ordenar por prioridad (menor número = más importante) para conservar la mejor.
        ordenados = sorted(
            enumerate(items),
            key=lambda t: (t[1]._prioridad, t[1].fecha_publicacion),
        )

        for idx, item in ordenados:
            if idx in usados:
                continue
            grupo = [item]
            usados.add(idx)
            for jdx, otro in ordenados:
                if jdx in usados:
                    continue
                if cls._misma_historia(item, otro):
                    grupo.append(otro)
                    usados.add(jdx)
            # Conservar el primero del grupo (ya está ordenado por prioridad)
            resultado.append(grupo[0])

        return resultado

    # ------------------------------------------------------------------
    # Filtrado, búsqueda y paginación (sin BD)
    # ------------------------------------------------------------------
    @staticmethod
    def filtrar_y_paginar(
        items: list[NewsItemDTO],
        q: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[NewsItemDTO], int]:
        resultado = items
        if q:
            q_lower = q.lower().strip()
            resultado = [
                it
                for it in resultado
                if q_lower in it.titulo.lower() or (it.resumen and q_lower in it.resumen.lower())
            ]

        total = len(resultado)
        paginado = resultado[offset : offset + limit]
        return paginado, total

    # ------------------------------------------------------------------
    # Metadatos de ligas disponibles
    # ------------------------------------------------------------------
    @classmethod
    def obtener_ligas_disponibles(cls) -> list[dict[str, str]]:
        """Devuelve lista de {slug, nombre} para todas las ligas del catálogo compartido."""
        return [
            {"slug": slug, "nombre": str(info.get("nombre", slug))}
            for slug, info in COMPETITIONS_CATALOG.items()
        ]


# Instancia compartida para reutilizar el caché en memoria entre endpoints
# (p. ej. /api/news y /api/notifications) y no duplicar llamadas a ESPN.
default_news_service = NewsService()
