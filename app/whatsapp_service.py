"""WhatsApp Cloud API send service.

Two pieces, deliberately small (spec §5):
  * build_message_payload  — pure, no I/O, unit-testable payload shaping.
  * send_text              — async HTTP POST to the Meta Graph API.

Posts directly to the Graph API over httpx; no Twilio / BSP SDK.
The access token is never logged.
"""
from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from app.config import Settings

logger = logging.getLogger("whatsapp")

# Connect 5s / read 10s, matching the production timeouts (spec §5.2).
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class NotConfiguredError(RuntimeError):
    """Raised when a required credential is blank — no HTTP call is attempted."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__("WhatsApp integration is not configured: " + ", ".join(missing))


def _normalize_recipient(to_number: str) -> str:
    """Strip a 'whatsapp:' prefix, then keep digits only (drops '+' / separators)."""
    without_prefix = to_number.split("whatsapp:", 1)[-1]
    return re.sub(r"\D", "", without_prefix)


def _ordered_variables(content_variables: dict[str, Any]) -> list[dict[str, str]]:
    """Sort variable keys numerically when integer-like, else lexically (spec §4.2)."""
    def sort_key(item: tuple[str, Any]) -> tuple[int, Any]:
        key = item[0]
        return (0, int(key)) if key.isdigit() else (1, key)

    return [
        {"type": "text", "text": str(value)}
        for _, value in sorted(content_variables.items(), key=sort_key)
    ]


def build_message_payload(
    to_number: str,
    *,
    body: str | None = None,
    content_sid: str | None = None,
    content_variables: dict[str, Any] | None = None,
    language: str = "en_US",
) -> dict[str, Any]:
    """Build the Graph API message body. Template (content_sid) wins over text."""
    payload: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": _normalize_recipient(to_number),
    }

    if content_sid:
        template: dict[str, Any] = {
            "name": content_sid,
            "language": {"code": language},
        }
        if content_variables:
            template["components"] = [
                {"type": "body", "parameters": _ordered_variables(content_variables)}
            ]
        payload["type"] = "template"
        payload["template"] = template
    else:
        payload["type"] = "text"
        payload["text"] = {"preview_url": False, "body": body or ""}

    return payload


async def _post_payload(
    settings: Settings, payload: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    """POST a prebuilt payload, returning Meta's (status_code, parsed_json) unchanged.

    Raises NotConfiguredError before any HTTP call if a required credential is
    blank; lets httpx transport errors propagate. The access token is never logged.
    """
    missing = settings.missing()
    if missing:
        logger.warning("Refusing to send: missing config %s", missing)
        raise NotConfiguredError(missing)

    headers = {
        "Authorization": f"Bearer {settings.access_token}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        response = await client.post(settings.graph_url, headers=headers, json=payload)

    try:
        data: dict[str, Any] = response.json()
    except ValueError:
        data = {"raw": response.text}

    if response.is_success:
        message_id = (data.get("messages") or [{}])[0].get("id")
        logger.info("WhatsApp message sent: id=%s", message_id)
    else:
        # Log Meta's error body (never the token) for troubleshooting.
        logger.error("Meta API error: HTTP %s - %s", response.status_code, response.text)

    return response.status_code, data


async def send_text(settings: Settings, message: str) -> tuple[int, dict[str, Any]]:
    """Send a freeform text message to the configured recipient."""
    payload = build_message_payload(settings.recipient_phone, body=message)
    return await _post_payload(settings, payload)


async def send_template(
    settings: Settings,
    name: str,
    variables: list[str] | None = None,
    language: str = "en_US",
) -> tuple[int, dict[str, Any]]:
    """Send an approved template; `variables` fill body {{1}}, {{2}}, ... in order."""
    content_variables = {str(i): v for i, v in enumerate(variables or [], start=1)}
    payload = build_message_payload(
        settings.recipient_phone,
        content_sid=name,
        content_variables=content_variables or None,
        language=language,
    )
    return await _post_payload(settings, payload)
