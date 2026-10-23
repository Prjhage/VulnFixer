"""Repositories API router."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import validate_github_url
from app.db.database import get_db
from app.db import repositories as db_repo
from app.schemas.schemas import RepositoryCreate, RepositoryOut
from app.services import repository_service

router = APIRouter(prefix="/api/repositories", tags=["repositories"])


@router.post("", response_model=RepositoryOut, status_code=status.HTTP_201_CREATED)
async def create_repository(body: RepositoryCreate, db: AsyncSession = Depends(get_db)):
    """Register a new GitHub repository for scanning."""
    # Validate URL (already validated in schema, belt-and-suspenders)
    url = validate_github_url(body.url)

    # Check for duplicate
    existing = await db_repo.get_repository_by_url(db, url)
    if existing:
        return existing

    owner, name = repository_service.parse_owner_repo(url)

    # Fetch metadata from GitHub
    try:
        meta = await repository_service.get_default_branch(owner, name)
        default_branch = meta
    except Exception:
        default_branch = "main"

    repo = await db_repo.create_repository(db, url=url, owner=owner, name=name, default_branch=default_branch)
    await db_repo.create_audit_log(db, action="repository_registered", details={"url": url})
    return repo


@router.get("", response_model=List[RepositoryOut])
async def list_repositories(skip: int = 0, limit: int = 50, db: AsyncSession = Depends(get_db)):
    """List all registered repositories."""
    return await db_repo.list_repositories(db, skip=skip, limit=min(limit, 200))


@router.get("/{repo_id}", response_model=RepositoryOut)
async def get_repository(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db_repo.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo
