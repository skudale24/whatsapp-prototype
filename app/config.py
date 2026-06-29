"""Configuration loading for the WhatsApp send prototype.

Reads Meta WhatsApp Cloud API credentials from environment variables (populated
from a local .env via python-dotenv). All values default to "" so a missing
credential disables sending rather than crashing (spec §3 configured-gate).
"""
from __future__ import annotations

from dataclasses import dataclass

from dotenv import load_dotenv
import os

# Use the OS trust store (e.g. Windows cert store) for TLS verification so the
# app works behind corporate proxies that do TLS interception with a custom root
# CA not present in certifi's bundle. Optional: a no-op if truststore is absent.
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

# Load .env from the project root once at import time.
load_dotenv()


@dataclass(frozen=True)
class Settings:
    access_token: str
    phone_number_id: str
    from_number: str
    recipient_phone: str
    api_version: str

    @property
    def graph_url(self) -> str:
        return (
            f"https://graph.facebook.com/{self.api_version}/"
            f"{self.phone_number_id}/messages"
        )

    def missing(self) -> list[str]:
        """Return the names of required-but-blank settings (empty == configured)."""
        required = {
            "WHATSAPP_ACCESS_TOKEN": self.access_token,
            "WHATSAPP_PHONE_NUMBER_ID": self.phone_number_id,
            "WHATSAPP_FROM_NUMBER": self.from_number,
            "WHATSAPP_RECIPIENT_PHONE": self.recipient_phone,
        }
        return [name for name, value in required.items() if not value]

    def is_configured(self) -> bool:
        return not self.missing()


def get_settings() -> Settings:
    return Settings(
        access_token=os.getenv("WHATSAPP_ACCESS_TOKEN", ""),
        phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""),
        from_number=os.getenv("WHATSAPP_FROM_NUMBER", ""),
        recipient_phone=os.getenv("WHATSAPP_RECIPIENT_PHONE", ""),
        api_version=os.getenv("WHATSAPP_API_VERSION", "v20.0"),
    )
