from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.agent_service import run_agent_chat
from app.core.security import bearer_scheme, get_current_user
from app.db.session import get_db
from app.models import Conversation, User

router = APIRouter(prefix="/api/agent", tags=["agent"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[int] = None


class ChatResponse(BaseModel):
    conversation_id: int
    reply: str
    actions: list[dict]
    requires_confirmation: bool
    confirmation_type: Optional[str] = None


@router.post("/chat", response_model=ChatResponse)
async def agent_chat(
    payload: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await run_agent_chat(
            db=db,
            user=current_user,
            bearer_token=credentials.credentials,
            message=payload.message,
            conversation_id=payload.conversation_id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("/conversations/{conversation_id}")
async def get_conversation_history(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = (
        await db.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    return {
        "conversation_id": conv.id,
        "messages": [
            {
                "role": "assistant" if m.role == "model" else "user",
                "content": m.content.split("\n", 1)[1] if m.role == "model" and m.content.startswith("[Tools:") and "\n" in m.content else m.content,
            }
            for m in conv.messages
        ],
    }
