from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from .config import get_settings
from .database import Base, SessionLocal, engine, get_db
from .observability import configure_observability, observability_middleware, summarize_service_health
from .routers import admin, auth, dashboard, jobs, notion, prep, profile, roadmap, skills
from .services.skill_hub import ensure_skill_catalog_seeded

settings = get_settings()
obs_status = configure_observability()


def _ensure_backward_compatible_columns() -> None:
    """Safely add new columns to existing SQLite/Postgres tables without losing data."""
    inspector = inspect(engine)
    if "users" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("users")}
        if "role" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(32) NOT NULL DEFAULT 'student'"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_backward_compatible_columns()
    db = SessionLocal()
    try:
        ensure_skill_catalog_seeded(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_name, version="2.1.0", lifespan=lifespan)

app.middleware("http")(observability_middleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url.rstrip("/"),
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(dashboard.router)
app.include_router(jobs.router)
app.include_router(skills.router)
app.include_router(roadmap.router)
app.include_router(prep.router)
app.include_router(notion.router)
app.include_router(admin.router)


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    health = summarize_service_health(db)
    return {
        "status": "ok",
        "service": settings.app_name,
        "observability": obs_status,
        "dependencies": {
            "ai": health["ai"],
            "notion": health["notion"],
        },
    }
