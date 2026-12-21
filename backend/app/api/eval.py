import secrets
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.models import User, UserProfile
from app.services.diet_allergen import normalize_allergen_list

router = APIRouter(prefix="/api/eval", tags=["eval"])


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: float = Field(gt=0)


class EvalTokenResponse(BaseModel):
    token: str


@router.post("/token", response_model=EvalTokenResponse)
async def create_eval_token(payload: EvalTokenRequest, db: AsyncSession = Depends(get_db)):
    unique_suffix = secrets.token_hex(8)
    user = User(
        email=f"eval_{unique_suffix}@twiggy-genie.local",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        full_name=f"Eval User {unique_suffix}",
        is_eval_user=True,
    )
    db.add(user)
    await db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=payload.diet,
        allergens=normalize_allergen_list(payload.allergens),
        city=payload.city,
        budget=payload.budget,
    )
    db.add(profile)
    await db.commit()

    return EvalTokenResponse(token=create_access_token(user.id))
