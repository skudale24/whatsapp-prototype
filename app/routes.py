"""API routes for the prototype."""
from __future__ import annotations

from typing import Any, Awaitable

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.models import SendRequest, TemplateRequest
from app.whatsapp_service import NotConfiguredError, send_template, send_text

router = APIRouter()


async def _dispatch(coro: Awaitable[tuple[int, dict[str, Any]]]) -> JSONResponse:
    """Await a send coroutine and map results/failures to a JSON response.

    Meta's body and status (e.g. 401 on a bad token) pass straight through.
    Pre-flight and transport failures map to meaningful 5xx codes.
    """
    try:
        status_code, data = await coro
    except NotConfiguredError as exc:
        return JSONResponse(
            status_code=503,
            content={"error": "WhatsApp integration not configured", "missing": exc.missing},
        )
    except httpx.HTTPError as exc:
        return JSONResponse(
            status_code=502,
            content={"error": "Failed to reach Meta WhatsApp Cloud API", "detail": str(exc)},
        )
    return JSONResponse(status_code=status_code, content=data)


@router.post("/send")
async def send(req: SendRequest) -> JSONResponse:
    """Send freeform text to the configured recipient (needs an open 24h window)."""
    return await _dispatch(send_text(get_settings(), req.message))


@router.post("/send-template")
async def send_template_route(req: TemplateRequest) -> JSONResponse:
    """Send an approved template; works for cold contact (no 24h window needed)."""
    return await _dispatch(
        send_template(get_settings(), req.name, req.variables, req.language)
    )
