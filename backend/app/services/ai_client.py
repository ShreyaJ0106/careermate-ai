import json
import logging
import time
from typing import Any, Dict, Optional

import httpx

from ..config import get_settings
from ..observability import record_telemetry_event

logger = logging.getLogger(__name__)


async def call_llm_json(system_prompt: str, user_prompt: str, timeout: float = 20.0) -> Optional[Dict[str, Any]]:
    """
    Backend-only LLM call returning parsed JSON if OPENAI_API_KEY is configured.
    Records structured latency and health telemetry without exposing keys to React.
    """
    settings = get_settings()
    if not settings.openai_api_key:
        return None

    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.openai_model,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
    }
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            latency_ms = (time.perf_counter() - start) * 1000.0
            record_telemetry_event(
                category="ai",
                name=f"openai:{settings.openai_model}",
                status="ok",
                status_code=resp.status_code,
                latency_ms=latency_ms,
            )
            return parsed
    except Exception as exc:
        latency_ms = (time.perf_counter() - start) * 1000.0
        logger.warning("LLM JSON call failed, falling back to curated engine: %s", exc)
        record_telemetry_event(
            category="ai",
            name=f"openai:{settings.openai_model}",
            status="error",
            status_code=502,
            latency_ms=latency_ms,
            error_message=str(exc),
        )
        return None
