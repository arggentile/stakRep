"""Endpoints de categorías."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.auth import get_current_user
from app.db import get_session
from app.models import Category, User
from app.schemas import CategoryCreate, CategoryOut

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
def list_categories(session: Session = Depends(get_session)) -> list[Category]:
    return list(session.exec(select(Category).order_by(Category.name)).all())


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    data: CategoryCreate,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Category:
    existing = session.exec(select(Category).where(Category.slug == data.slug)).first()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Slug ya existe")
    cat = Category(name=data.name, slug=data.slug)
    session.add(cat)
    session.commit()
    session.refresh(cat)
    return cat
