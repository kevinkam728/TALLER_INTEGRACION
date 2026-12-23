from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies import get_current_user, get_current_optional_user
from app.core.database import get_async_session
from app.schemas.auth import TokenData
from app.schemas.content import (
    ContentCreate,
    ContentUpdate,
    ContentResponse,
    ContentListResponse,
)
from app.models.content import Noticia, NoticiaEquipoSobre
from app.models.team import Equipo
from app.core.database import async_session_maker

router = APIRouter(prefix="/api/content", tags=["content"])


@router.get("", response_model=ContentListResponse)
async def list_content(
    session: Annotated[AsyncSession, Depends(get_async_session)],
    q: Optional[str] = Query(None, description="Buscar en título y contenido"),
    equipo_id: Optional[int] = Query(None, description="Filtrar por equipo"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Lista contenidos/noticias con paginación y filtros. Read-only."""
    stmt = (
        select(Noticia)
        .options(selectinload(Noticia.equipos).selectinload(NoticiaEquipoSobre.equipo))
        .order_by(desc(Noticia.fecha))
        .limit(limit)
        .offset(offset)
    )

    if q:
        stmt = stmt.where(
            or_(
                Noticia.titulo.ilike(f"%{q}%"),
                Noticia.contenido.ilike(f"%{q}%"),
            )
        )

    if equipo_id:
        stmt = stmt.join(NoticiaEquipoSobre).where(NoticiaEquipoSobre.id_equipo == equipo_id)

    result = await session.execute(stmt)
    noticias = list(result.scalars().all())

    # Count total
    count_stmt = select(func.count(Noticia.id_noticia))
    if q:
        count_stmt = count_stmt.where(
            or_(
                Noticia.titulo.ilike(f"%{q}%"),
                Noticia.contenido.ilike(f"%{q}%"),
            )
        )
    if equipo_id:
        count_stmt = count_stmt.join(NoticiaEquipoSobre).where(NoticiaEquipoSobre.id_equipo == equipo_id)

    total_result = await session.execute(count_stmt)
    total = total_result.scalar_one()

    # Formatear respuesta
    contenidos = []
    for n in noticias:
        equipos = [
            {
                "id_equipo": ne.equipo.id_equipo,
                "nombre": ne.equipo.nombre,
                "escudo": ne.equipo.escudo_url,
            }
            for ne in n.equipos
        ]
        contenidos.append(ContentResponse(
            id_noticia=n.id_noticia,
            titulo=n.titulo,
            contenido=n.contenido,
            fecha=n.fecha,
            external_url=n.external_url,
            equipos=equipos,
        ))

    return ContentListResponse(
        contenidos=contenidos,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{content_id}", response_model=ContentResponse)
async def get_content(
    content_id: int,
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Obtiene un contenido por ID. Read-only."""
    stmt = (
        select(Noticia)
        .options(selectinload(Noticia.equipos).selectinload(NoticiaEquipoSobre.equipo))
        .where(Noticia.id_noticia == content_id)
    )
    result = await session.execute(stmt)
    noticia = result.scalar_one_or_none()

    if not noticia:
        raise HTTPException(status_code=404, detail="Contenido no encontrado")

    equipos = [
        {
            "id_equipo": ne.equipo.id_equipo,
            "nombre": ne.equipo.nombre,
            "escudo": ne.equipo.escudo_url,
        }
        for ne in noticia.equipos
    ]

    return ContentResponse(
        id_noticia=noticia.id_noticia,
        titulo=noticia.titulo,
        contenido=noticia.contenido,
        fecha=noticia.fecha,
        external_url=noticia.external_url,
        equipos=equipos,
    )


@router.post("", response_model=ContentResponse, status_code=status.HTTP_201_CREATED)
async def create_content(
    request: ContentCreate,
    current_user: Annotated[TokenData, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Crea un nuevo contenido (requiere autenticación)."""
    # Verificar equipos si se proporcionan
    if request.equipo_ids:
        stmt = select(Equipo).where(Equipo.id_equipo.in_(request.equipo_ids))
        result = await session.execute(stmt)
        equipos = list(result.scalars().all())
        if len(equipos) != len(request.equipo_ids):
            raise HTTPException(status_code=400, detail="Uno o más equipos no existen")

    noticia = Noticia(
        titulo=request.titulo,
        contenido=request.contenido,
    )
    session.add(noticia)
    await session.flush()

    # Asociar equipos
    for equipo_id in request.equipo_ids:
        session.add(NoticiaEquipoSobre(id_noticia=noticia.id_noticia, id_equipo=equipo_id))

    await session.commit()
    await session.refresh(noticia)

    # Recargar con equipos
    stmt = (
        select(Noticia)
        .options(selectinload(Noticia.equipos).selectinload(NoticiaEquipoSobre.equipo))
        .where(Noticia.id_noticia == noticia.id_noticia)
    )
    result = await session.execute(stmt)
    noticia = result.scalar_one()

    equipos = [
        {
            "id_equipo": ne.equipo.id_equipo,
            "nombre": ne.equipo.nombre,
            "escudo": ne.equipo.escudo_url,
        }
        for ne in noticia.equipos
    ]

    return ContentResponse(
        id_noticia=noticia.id_noticia,
        titulo=noticia.titulo,
        contenido=noticia.contenido,
        fecha=noticia.fecha,
        external_url=noticia.external_url,
        equipos=equipos,
    )


@router.patch("/{content_id}", response_model=ContentResponse)
async def update_content(
    content_id: int,
    request: ContentUpdate,
    current_user: Annotated[TokenData, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Actualiza un contenido (requiere autenticación)."""
    stmt = (
        select(Noticia)
        .options(selectinload(Noticia.equipos).selectinload(NoticiaEquipoSobre.equipo))
        .where(Noticia.id_noticia == content_id)
    )
    result = await session.execute(stmt)
    noticia = result.scalar_one_or_none()

    if not noticia:
        raise HTTPException(status_code=404, detail="Contenido no encontrado")

    if request.titulo is not None:
        noticia.titulo = request.titulo
    if request.contenido is not None:
        noticia.contenido = request.contenido

    if request.equipo_ids is not None:
        # Verificar equipos
        stmt = select(Equipo).where(Equipo.id_equipo.in_(request.equipo_ids))
        result = await session.execute(stmt)
        equipos = list(result.scalars().all())
        if len(equipos) != len(request.equipo_ids):
            raise HTTPException(status_code=400, detail="Uno o más equipos no existen")

        # Actualizar asociaciones
        from sqlalchemy import delete
        await session.execute(
            delete(NoticiaEquipoSobre).where(NoticiaEquipoSobre.id_noticia == content_id)
        )
        for equipo_id in request.equipo_ids:
            session.add(NoticiaEquipoSobre(id_noticia=content_id, id_equipo=equipo_id))

    await session.commit()
    await session.refresh(noticia)

    equipos = [
        {
            "id_equipo": ne.equipo.id_equipo,
            "nombre": ne.equipo.nombre,
            "escudo": ne.equipo.escudo_url,
        }
        for ne in noticia.equipos
    ]

    return ContentResponse(
        id_noticia=noticia.id_noticia,
        titulo=noticia.titulo,
        contenido=noticia.contenido,
        fecha=noticia.fecha,
        external_url=noticia.external_url,
        equipos=equipos,
    )


@router.delete("/{content_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_content(
    content_id: int,
    current_user: Annotated[TokenData, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """Elimina un contenido (requiere autenticación)."""
    noticia = await session.get(Noticia, content_id)
    if not noticia:
        raise HTTPException(status_code=404, detail="Contenido no encontrado")

    await session.delete(noticia)
    await session.commit()