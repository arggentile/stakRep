"""Endpoints de posts (listado, detalle, crear, actualizar, borrar)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from app.audit import audit
from app.auth import get_current_user
from app.db import get_session
from app.models import Category, Comment, Post, User, utcnow
from app.schemas import (
    AuthorSummary,
    AttachmentOut,
    CategorySummary,
    CommentOut,
    PostCreate,
    PostDetailOut,
    PostListOut,
    PostUpdate,
)

router = APIRouter(prefix="/posts", tags=["posts"])


@router.get("", response_model=list[PostListOut])
def list_posts(
    session: Session = Depends(get_session),
    category_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[PostListOut]:
    stmt = (
        select(Post)
        .options(
            selectinload(Post.author),
            selectinload(Post.category),
            selectinload(Post.comments),
            selectinload(Post.attachments),
        )
        .order_by(Post.created_at.desc())  # type: ignore[attr-defined]
        .limit(limit)
        .offset(offset)
    )
    if category_id is not None:
        stmt = stmt.where(Post.category_id == category_id)

    posts = session.exec(stmt).all()
    return [
        PostListOut(
            id=p.id,  # type: ignore[arg-type]
            title=p.title,
            created_at=p.created_at,
            author=AuthorSummary(id=p.author.id, name=p.author.name),  # type: ignore[arg-type]
            category=CategorySummary(id=p.category.id, name=p.category.name, slug=p.category.slug),  # type: ignore[arg-type]
            comments_count=len(p.comments),
            attachments_count=len(p.attachments),
        )
        for p in posts
    ]


@router.get("/{post_id}", response_model=PostDetailOut)
def get_post(post_id: int, session: Session = Depends(get_session)) -> PostDetailOut:
    stmt = (
        select(Post)
        .options(
            selectinload(Post.author),
            selectinload(Post.category),
            selectinload(Post.comments).selectinload(Comment.author),
            selectinload(Post.attachments),
        )
        .where(Post.id == post_id)
    )
    post = session.exec(stmt).first()
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post no encontrado")

    return PostDetailOut(
        id=post.id,  # type: ignore[arg-type]
        title=post.title,
        content=post.content,
        created_at=post.created_at,
        updated_at=post.updated_at,
        author=AuthorSummary(id=post.author.id, name=post.author.name),  # type: ignore[arg-type]
        category=CategorySummary(
            id=post.category.id, name=post.category.name, slug=post.category.slug
        ),  # type: ignore[arg-type]
        comments=[
            CommentOut(
                id=c.id,  # type: ignore[arg-type]
                body=c.body,
                created_at=c.created_at,
                author=AuthorSummary(id=c.author.id, name=c.author.name),  # type: ignore[arg-type]
            )
            for c in sorted(post.comments, key=lambda c: c.created_at)
        ],
        attachments=[
            AttachmentOut(
                id=a.id,  # type: ignore[arg-type]
                filename=a.filename,
                content_type=a.content_type,
                size=a.size,
                created_at=a.created_at,
            )
            for a in post.attachments
        ],
    )


@router.post("", response_model=PostDetailOut, status_code=status.HTTP_201_CREATED)
def create_post(
    data: PostCreate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> PostDetailOut:
    category = session.get(Category, data.category_id)
    if not category:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Categoría inexistente")

    post = Post(
        title=data.title,
        content=data.content,
        category_id=data.category_id,
        author_id=user.id,  # type: ignore[arg-type]
    )
    session.add(post)
    audit(session, "post.created", post, title=post.title, category_id=post.category_id)
    session.commit()
    session.refresh(post)
    return get_post(post.id, session)  # type: ignore[arg-type]


@router.patch("/{post_id}", response_model=PostDetailOut)
def update_post(
    post_id: int,
    data: PostUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> PostDetailOut:
    post = session.get(Post, post_id)
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post no encontrado")
    if post.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No sos el autor")

    update_data = data.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        setattr(post, k, v)
    post.updated_at = utcnow()
    session.add(post)
    audit(session, "post.updated", post, campos=sorted(update_data))
    session.commit()
    return get_post(post_id, session)


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> None:
    post = session.get(Post, post_id)
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post no encontrado")
    if post.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No sos el autor")
    audit(session, "post.deleted", post, title=post.title)
    session.delete(post)
    session.commit()
