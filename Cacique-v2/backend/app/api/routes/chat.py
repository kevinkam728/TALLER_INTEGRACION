from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_optional_user
from app.core.database import get_async_session
from app.schemas.auth import TokenData
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chatbot_service import ChatbotService
from app.core.database import async_session_maker

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    token_data: Annotated[Optional[TokenData], Depends(get_current_optional_user)],
    session: Annotated[AsyncSession, Depends(get_async_session)],
):
    """
    Chat con el asistente Cacique.
    
    - `message`: Consulta del usuario (requerida)
    - `id_partido`: ID de partido opcional para contexto específico
    - `history`: Historial de conversación opcional (lista de dicts con role/content)
    
    El endpoint funciona sin autenticación, pero si se provee token válido,
    se puede personalizar la respuesta en el futuro.
    """
    chatbot = ChatbotService(async_session_maker)
    try:
        result = await chatbot.process_query(
            message=request.message,
            id_partido=request.id_partido,
            history=request.history,
        )
        return ChatResponse(**result)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error procesando consulta: {str(e)}",
        )