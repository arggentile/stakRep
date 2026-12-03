"""Endpoints de comentarios (anidados bajo /posts/{id}/comments)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.auth import get_current_user
from app.db import get_session
from app.models import Comment, Post, User
from app.schemas import AuthorSummary, CommentCreate, CommentOut

router = APIRouter(prefix="/posts/{post_id}/comments", tags=["comments"])


@router.post("", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def create_comment(
    post_id: int,
    data: CommentCreate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> CommentOut:
    post = session.get(Post, post_id)
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post no encontrado")

    comment = Comment(body=data.body, post_id=post_id, author_id=user.id)  # type: ignore[arg-type]
    session.add(comment)
    session.commit()
    session.refresh(comment)
    return CommentOut(
        id=comment.id,  # type: ignore[arg-type]
        body=comment.body,
        created_at=comment.created_at,
        author=AuthorSummary(id=user.id, name=user.name),  # type: ignore[arg-type]
    )


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    post_id: int,
    comment_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> None:
    comment = session.get(Comment, comment_id)
    if not comment or comment.post_id != post_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comentario no encontrado")
    if comment.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No sos el autor")
    session.delete(comment)
    session.commit()
