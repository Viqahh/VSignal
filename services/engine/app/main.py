"""VSignal Engine FastAPI application (Phase 1 foundation).

Exposes a single deterministic health endpoint. No market data, indicators, or
signal logic exist yet — those belong to later phases.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.config import SERVICE_NAME

app = FastAPI(title="VSignal Engine", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check.

    Returns a fixed payload. It does not check PostgreSQL and must not be read
    as a database health signal.
    """
    return {"status": "ok", "service": SERVICE_NAME}
