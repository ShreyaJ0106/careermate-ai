import contextvars
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from .config import get_settings
from .database import SessionLocal, get_db
from .models import TelemetryEvent
from .security import decode_access_token

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class JsonLogFormatter(logging.Formatter):
    """Structured JSON formatter with request_id correlation."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_ctx.get("-"),
            "message": record.getMessage(),
        }
        for extra_key in ("method", "path", "status_code", "latency_ms", "category", "service_name"):
            val = getattr(record, extra_key, None)
            if val is not None:
                payload[extra_key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_observability() -> Dict[str, bool]:
    """Configure structured JSON logging and optional Sentry / OpenTelemetry integrations."""
    settings = get_settings()
    root_logger = logging.getLogger()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    root_logger.setLevel(level)
    if not any(isinstance(getattr(h, "formatter", None), JsonLogFormatter) for h in root_logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        root_logger.handlers = [handler]

    sentry_enabled = False
    if settings.sentry_dsn:
        try:
            import sentry_sdk  # type: ignore

            sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.2)
            sentry_enabled = True
        except Exception:
            logging.getLogger(__name__).warning("SENTRY_DSN configured but sentry-sdk unavailable.")

    otel_enabled = False
    try:
        import opentelemetry  # type: ignore  # noqa: F401

        otel_enabled = True
    except Exception:
        otel_enabled = False

    return {"structured_logging": True, "sentry_enabled": sentry_enabled, "opentelemetry_available": otel_enabled}


def record_telemetry_event(
    category: str,
    name: str,
    status: str = "ok",
    status_code: int = 200,
    latency_ms: float = 0.0,
    error_message: str = "",
    user_id: Optional[int] = None,
    db: Optional[Session] = None,
) -> None:
    """Persist structured telemetry for HTTP, AI, and Notion calls without breaking primary flow."""
    own_session = db is None
    session = db or SessionLocal()
    try:
        session.add(
            TelemetryEvent(
                category=category,
                name=name[:120],
                status=status,
                status_code=status_code,
                latency_ms=round(float(latency_ms), 2),
                error_message=(error_message or "")[:500],
                request_id=request_id_ctx.get("-"),
                user_id=user_id,
            )
        )
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
    finally:
        if own_session:
            session.close()


def summarize_service_health(db: Session) -> Dict[str, Any]:
    """Compute health and latency summaries for HTTP, AI, and Notion calls."""
    events = db.query(TelemetryEvent).order_by(TelemetryEvent.created_at.desc()).limit(1000).all()

    def _stats(cat: str) -> Dict[str, Any]:
        subset = [e for e in events if e.category == cat]
        total = len(subset)
        errors = sum(1 for e in subset if e.status == "error")
        avg_ms = round(sum(float(e.latency_ms or 0.0) for e in subset) / total, 1) if total else 0.0
        err_rate = round((errors / total) * 100.0, 1) if total else 0.0
        last_err = next((e.error_message for e in subset if e.status == "error" and e.error_message), "")
        return {
            "total_calls": total,
            "error_count": errors,
            "error_rate_pct": err_rate,
            "avg_latency_ms": avg_ms,
            "status": "degraded" if total >= 3 and err_rate >= 50.0 else "healthy",
            "last_error": last_err,
        }

    return {
        "http": _stats("http"),
        "ai": _stats("ai"),
        "notion": _stats("notion"),
    }


async def observability_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
    token = request_id_ctx.set(req_id)
    start = time.perf_counter()
    logger = logging.getLogger("careermate.http")
    status_code = 500
    err_msg = ""
    auth_user_id: Optional[int] = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        decoded = decode_access_token(auth_header[7:].strip())
        if decoded and decoded.get("sub"):
            try:
                auth_user_id = int(decoded["sub"])
            except (TypeError, ValueError):
                auth_user_id = None
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-Id"] = req_id
        return response
    except Exception as exc:
        err_msg = str(exc)
        logger.exception("Unhandled HTTP exception", extra={"method": request.method, "path": request.url.path, "status_code": 500})
        raise
    finally:
        latency_ms = (time.perf_counter() - start) * 1000.0
        if request.url.path.startswith("/api/") and request.url.path != "/api/health":
            event_status = "error" if status_code >= 400 else "ok"
            logger.info(
                "HTTP request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "latency_ms": round(latency_ms, 2),
                },
            )
            db_override = request.app.dependency_overrides.get(get_db)
            if db_override is not None:
                gen = db_override()
                try:
                    override_db = next(gen)
                    record_telemetry_event(
                        category="http",
                        name=f"{request.method} {request.url.path}",
                        status=event_status,
                        status_code=status_code,
                        latency_ms=latency_ms,
                        error_message=err_msg,
                        user_id=auth_user_id,
                        db=override_db,
                    )
                finally:
                    try:
                        next(gen, None)
                    except Exception:
                        pass
            else:
                record_telemetry_event(
                    category="http",
                    name=f"{request.method} {request.url.path}",
                    status=event_status,
                    status_code=status_code,
                    latency_ms=latency_ms,
                    error_message=err_msg,
                    user_id=auth_user_id,
                )
        request_id_ctx.reset(token)
