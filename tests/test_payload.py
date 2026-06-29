"""Unit tests for the pure payload builder (no network).

Covers spec §6 acceptance criteria for build_message_payload:
- exact text + template JSON shapes (§4)
- template variables emitted in numeric order
- recipient normalization variants all collapse to digits-only
Run with:  python tests/test_payload.py
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.whatsapp_service import build_message_payload


def test_text_payload_shape() -> None:
    payload = build_message_payload("+15556457567", body="Hello from the prototype")
    assert payload == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "15556457567",
        "type": "text",
        "text": {"preview_url": False, "body": "Hello from the prototype"},
    }


def test_text_payload_defaults_empty_body() -> None:
    payload = build_message_payload("15556457567")
    assert payload["type"] == "text"
    assert payload["text"]["body"] == ""


def test_template_payload_shape_with_ordered_vars() -> None:
    payload = build_message_payload(
        "15556457567",
        content_sid="practice_reminder",
        content_variables={"2": "6 PM", "1": "Alex"},
    )
    assert payload == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "15556457567",
        "type": "template",
        "template": {
            "name": "practice_reminder",
            "language": {"code": "en_US"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": "Alex"},
                        {"type": "text", "text": "6 PM"},
                    ],
                }
            ],
        },
    }


def test_template_numeric_order_beyond_ten() -> None:
    payload = build_message_payload(
        "15556457567",
        content_sid="t",
        content_variables={"10": "ten", "2": "two", "1": "one"},
    )
    texts = [p["text"] for p in payload["template"]["components"][0]["parameters"]]
    assert texts == ["one", "two", "ten"]


def test_template_without_vars_omits_components() -> None:
    payload = build_message_payload("15556457567", content_sid="t")
    assert "components" not in payload["template"]


def test_template_precedence_over_body() -> None:
    payload = build_message_payload("15556457567", body="ignored", content_sid="t")
    assert payload["type"] == "template"


def test_template_matches_meta_tryout_sample() -> None:
    # Mirrors Meta's "try out" curl for jaspers_market_order_confirmation_v1.
    payload = build_message_payload(
        "919423327820",
        content_sid="jaspers_market_order_confirmation_v1",
        content_variables={"1": "John Doe", "2": "123456", "3": "Jun 29, 2026"},
        language="en_US",
    )
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "jaspers_market_order_confirmation_v1"
    assert payload["template"]["language"] == {"code": "en_US"}
    assert payload["template"]["components"][0]["parameters"] == [
        {"type": "text", "text": "John Doe"},
        {"type": "text", "text": "123456"},
        {"type": "text", "text": "Jun 29, 2026"},
    ]


def test_recipient_normalization_variants() -> None:
    for raw in ("+1 555-645-7567", "15556457567", "whatsapp:+15556457567"):
        assert build_message_payload(raw, body="x")["to"] == "15556457567"


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL {name}: {exc}")
    print(f"\n{'OK' if failures == 0 else 'FAILED'} — {failures} failure(s)")
    sys.exit(1 if failures else 0)
