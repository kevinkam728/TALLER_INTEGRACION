from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.core.exceptions import ExternalAPIError
from app.schemas.news import NewsListResponse
from app.services.news_service import NEWS_MAIN_LIGAS, NewsService, default_news_service

router = APIRouter(prefix="/api/news", tags=["news"])

# Instancia singleton del servicio (caché en memoria compartido entre requests)
news_service: NewsService = default_news_service


@router.get("", response_model=NewsListResponse, status_code=status.HTTP_200_OK)
async def get_news(
    liga: Annotated[
        str | None,
        Query(description="Slug de liga soportada, o 'all'/omitido para todas las principales"),
    ] = None,
    q: Annotated[str | None, Query(description="Búsqueda simple en título y resumen")] = None,
    limit: Annotated[int, Query(description="Máximo de noticias a devolver", ge=1, le=50)] = 20,
    offset: Annotated[int, Query(description="Registro inicial para paginación", ge=0)] = 0,
):
    """Endpoint público read-only de noticias de fútbol (ESPN). No requiere autenticación.

    Query params opcionales:
    - `liga`: slug de liga soportada, o `all`/omitido para todas las principales.
    - `q`: búsqueda simple en título y resumen.
    - `limit`: default 20, máximo 50.
    - `offset`: default 0.
    """
    # Determinar qué ligas consultar
    if liga is None or liga == "all":
        slugs: list[str] = list(NEWS_MAIN_LIGAS)
    else:
        if liga not in NEWS_MAIN_LIGAS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Liga '{liga}' no soportada. Usa una de: {', '.join(NEWS_MAIN_LIGAS)}",
            )
        slugs = [liga]

    try:
        items = await news_service.get_noticias(idioma="es", ligas=slugs)
    except ExternalAPIError as exc:
        # ESPN falló totalmente y no hay caché previo -> 503 controlado
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Servicio de noticias no disponible (ESPN): {exc}",
        ) from exc

    # Filtro por búsqueda y paginación
    noticias, total = NewsService.filtrar_y_paginar(items, q=q, limit=limit, offset=offset)

    return NewsListResponse(
        noticias=noticias,
        total=total,
        limit=limit,
        offset=offset,
        ligas_disponibles=news_service.obtener_ligas_disponibles(),
        actualizado_at=datetime.now(UTC),
    )
