"""Request/response models for the prototype API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class SendRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Text body to send via WhatsApp")


class TemplateRequest(BaseModel):
    name: str = Field(..., min_length=1, description="Approved template name")
    language: str = Field("en_US", description="Template language code")
    variables: list[str] = Field(
        default_factory=list, description="Ordered body parameters for {{1}}, {{2}}, ..."
    )
