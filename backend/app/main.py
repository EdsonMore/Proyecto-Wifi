import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sqlalchemy import select

from .api import router
from . import realtime  # noqa: F401  (registra el aviso de cambios)
from .config import get_settings
from .db import ensure_schema, engine, SessionLocal
from .models import User
from .security import hash_password
from .watchdog import run_watchdog
from . import models


def bootstrap_admin() -> None:
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        return
    with SessionLocal() as session:
        email = settings.admin_email.lower()
        if session.scalar(select(User).where(User.email == email)) is None:
            session.add(User(email=email, password_hash=hash_password(settings.admin_password), role="admin"))
            session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema(engine)
    bootstrap_admin()
    task = asyncio.create_task(run_watchdog(get_settings().watchdog_interval_seconds))
    try:
        yield
    finally:
        task.cancel()


settings = get_settings()
app = FastAPI(title="Wi-Fi Continuity Platform", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(router)


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready")
def ready() -> JSONResponse:
    return JSONResponse({"status": "ready"})
