"""FastAPI application entry point.

Run with:  uvicorn app.main:app --reload
Test via Swagger UI at http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import logging

from fastapi import FastAPI

from app.config import get_settings
from app.routes import router

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="WhatsApp Send Prototype",
    description="Minimal PoC that sends a text message via Meta's WhatsApp Cloud API.",
    version="0.1.0",
)
app.include_router(router)


@app.get("/health")
def health() -> dict[str, object]:
    """Report whether all required credentials are present (no secrets leaked)."""
    settings = get_settings()
    return {"status": "ok", "configured": settings.is_configured(), "missing": settings.missing()}
