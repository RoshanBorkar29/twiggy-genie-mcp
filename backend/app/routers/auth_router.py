from fastapi import APIRouter,Depends,HTTPException,status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import(
    create_access_token,get_current_user,hash_password,verify_password
)


from app.database import get_db
from app.models import User
from app.schemas import (
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserProfile,
)

router=APIRouter(prefix="/api",tags=["auth"])

@router.post("/auth/register",response_model=TokenResponse,status_code=status.HTTP_201_CREATED)
async def register(payload:RegisterRequest,db:AsyncSession=Depends(get_db))->TokenResponse:
    """Register new user account and return jwt access token.
    """
    existing=(await db.execute(select(User).where(User.email==payload.email))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )
    user=User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        name=payload.name,
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        budget=payload.budget,
        address_lat=payload.address_lat,
        address_lng=payload.address_lng,
        is_eval=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return TokenResponse(access_token=create_access_token(user.id))



@router.post("/auth/login",response_model=TokenResponse)
async def login(payload:LoginRequest,db:AsyncSession=Depends(get_db))->TokenResponse:
    user=(await db.execute(select(User).where(User.email==payload.email))).scalar_one_or_none()
    if user is None or not verify_password(payload.password,user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    return TokenResponse(access_token=create_access_token(user.id))

@router.get("/profile", response_model=UserProfile)
async def get_profile(current_user: User = Depends(get_current_user)) -> User:
    """Return the authenticated user's profile and dietary preferences."""
    return current_user


@router.put("/profile", response_model=UserProfile)
async def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Update the authenticated user's profile and dietary preferences."""
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(current_user, field, value)

    await db.commit()
    await db.refresh(current_user)
    return current_user