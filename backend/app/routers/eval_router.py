import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import create_access_token, hash_password
from app.database import get_db
from app.models import User
from app.schemas import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_201_CREATED)
async def create_eval_token(
    payload: EvalTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> EvalTokenResponse:
    """Provision an isolated evaluator user with the requested profile and return a JWT."""
    eval_uid = uuid.uuid4().hex[:12]
    user = User(
        email=f"eval-{eval_uid}@eval.twiggy.local",
        hashed_password=hash_password(uuid.uuid4().hex),
        name=f"Eval User ({eval_uid})",
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        budget=payload.budget,
        is_eval=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    return EvalTokenResponse(token=create_access_token(user.id))
