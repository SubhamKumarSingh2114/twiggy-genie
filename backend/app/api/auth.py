from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, get_current_user, hash_password, verify_password
from app.db.session import get_db
from app.models import User, UserProfile
from app.services.diet_allergen import normalize_allergen_list

router = APIRouter(prefix="/api/auth", tags=["auth"])

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=255)
    city: str = Field(default="Bengaluru", max_length=100)
    delivery_address: str = Field(default="", max_length=500)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: float = Field(default=500.0, gt=0)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProfileResponse(BaseModel):
    user_id: int
    email: str
    full_name: str
    diet: str
    allergens: list[str]
    city: str
    delivery_address: str
    budget: float


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=255)
    diet: Optional[DietType] = None
    allergens: Optional[list[str]] = None
    city: Optional[str] = Field(default=None, max_length=100)
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    budget: Optional[float] = Field(default=None, gt=0)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        is_eval_user=False,
    )
    db.add(user)
    await db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=payload.diet,
        allergens=normalize_allergen_list(payload.allergens),
        city=payload.city,
        delivery_address=payload.delivery_address,
        budget=payload.budget,
    )
    db.add(profile)
    await db.commit()

    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/profile", response_model=ProfileResponse)
async def get_profile(current_user: User = Depends(get_current_user)):
    p = current_user.profile
    return ProfileResponse(
        user_id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        diet=p.diet if p else "veg",
        allergens=p.allergens if p else [],
        city=p.city if p else "Bengaluru",
        delivery_address=p.delivery_address if p else "",
        budget=p.budget if p else 500.0,
    )


@router.put("/profile", response_model=ProfileResponse)
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name
    p = current_user.profile
    if p is None:
        p = UserProfile(user_id=current_user.id)
        db.add(p)
    if payload.diet is not None:
        p.diet = payload.diet
    if payload.allergens is not None:
        p.allergens = normalize_allergen_list(payload.allergens)
    if payload.city is not None:
        p.city = payload.city
    if payload.delivery_address is not None:
        p.delivery_address = payload.delivery_address
    if payload.budget is not None:
        p.budget = payload.budget

    await db.commit()
    await db.refresh(current_user)
    return ProfileResponse(
        user_id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        diet=p.diet,
        allergens=p.allergens,
        city=p.city,
        delivery_address=p.delivery_address,
        budget=p.budget,
    )
