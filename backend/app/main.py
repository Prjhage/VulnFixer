"""FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.database import Base, engine

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    log.info("vulnfixer_starting", environment=settings.environment)

    # Create DB tables (Alembic handles migrations in production)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Ensure workspace dir exists
    import os
    os.makedirs(settings.workspace_base_dir, exist_ok=True)
    os.makedirs(settings.checkpoint_dir, exist_ok=True)

    log.info("vulnfixer_ready")
    yield
    log.info("vulnfixer_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="VulnFixer API",
        description="AI-powered dependency vulnerability remediation platform",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ──────────────────────────────────────────────────────────────
    from app.api.repositories import router as repos_router
    from app.api.scans import router as scans_router
    from app.api.reviews import router as reviews_router

    app.include_router(repos_router)
    app.include_router(scans_router)
    app.include_router(reviews_router)

    @app.get("/health", tags=["health"])
    async def health():
        from sqlalchemy import text
        from app.db.database import AsyncSessionLocal
        try:
            async with AsyncSessionLocal() as db:
                await db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        return {
            "status": "healthy" if db_ok else "degraded",
            "database": "ok" if db_ok else "error",
            "version": "1.0.0",
        }

    return app


app = create_app()
