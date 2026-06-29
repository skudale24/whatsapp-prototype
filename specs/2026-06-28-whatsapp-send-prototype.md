# WhatsApp Send Prototype — Specification

**Date:** 2026-06-28
**Status:** Draft
**Scope:** A minimal, standalone prototype that reads WhatsApp credentials from the
environment and sends a message through the Meta WhatsApp Cloud API. Mirrors the
send path already implemented in `backend/infrastructure/whatsapp_service.py` and
`backend/interfaces/whatsapp_router.py`, stripped of group/broadcast/persistence
concerns.

---

## 1. Goal

Build the smallest possible working artifact that:

1. Loads the Meta WhatsApp credentials (access token, phone number ID, from
   number) from environment variables.
2. Validates that the integration is configured.
3. Sends a single WhatsApp message (freeform text **or** an approved template)
   to a recipient phone number via the Graph API.
4. Returns the Meta-assigned message ID on success, or a clear failure.

Out of scope for the prototype: Supabase persistence, group/broadcast fan-out,
inbound webhooks, delivery-status callbacks, role/auth gating. (These exist in
the production integration and are described in §7 for context only.)

---

## 2. How the production integration works (reference)

The shipped code posts **directly** to the Meta Graph API over `httpx` — no
Twilio, no BSP SDK. Key facts the prototype must preserve:

- **Endpoint:** `POST https://graph.facebook.com/v20.0/{PHONE_NUMBER_ID}/messages`
- **Auth:** `Authorization: Bearer {ACCESS_TOKEN}` header + `Content-Type: application/json`.
- **Configured gate:** the service is a no-op unless
  `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, and
  `WHATSAPP_FROM_NUMBER` are all non-empty.
- **Recipient normalization:** strip a `whatsapp:` prefix if present, then keep
  digits only (drops the leading `+` and any separators).
- **Success parsing:** on HTTP 200/201, read `messages[0].id` from the JSON
  response — that is the message SID returned to the caller.
- **Template vs. text:** if a template name is supplied it takes precedence over
  a freeform body; otherwise a `type: "text"` message is sent.

---

## 3. Credentials / Environment

| Variable | Required | Example | Purpose |
|---|---|---|---|
| `WHATSAPP_ACCESS_TOKEN` | ✅ | `EAAV6Qj...` (long-lived Graph token) | Bearer token for the Graph API |
| `WHATSAPP_PHONE_NUMBER_ID` | ✅ | `1192068047326264` | Meta phone-number ID; goes in the URL path |
| `WHATSAPP_FROM_NUMBER` | ✅ | `+15556457567` | Display/sender number (E.164); used for the configured gate and logging |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | ⛔ optional | `1564744505248903` | Not read by the send path; kept for future template management |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | ⛔ optional | _(blank)_ | Only for inbound webhook verification, not sending |

The prototype reads these from `os.getenv(...)`, defaulting to `""`. Leaving any
required value blank must make the prototype refuse to send (no crash, no
partial request).

> **Security:** never log the access token or full recipient number. The
> production code hashes the recipient (`hash_pii`) before logging; the
> prototype should at minimum avoid printing the token and prefer logging only
> the returned message ID.

---

## 4. Message payload contract

### 4.1 Freeform text (valid inside the 24h customer-care window)

```json
{
  "messaging_product": "whatsapp",
  "recipient_type": "individual",
  "to": "15556457567",
  "type": "text",
  "text": { "preview_url": false, "body": "Hello from the prototype" }
}
```

### 4.2 Approved template (valid outside the 24h window)

Template name is carried in `content_sid`; ordered body parameters in
`content_variables` (a dict keyed by string position, e.g. `{"1": "Alex", "2": "6 PM"}`).

```json
{
  "messaging_product": "whatsapp",
  "recipient_type": "individual",
  "to": "15556457567",
  "type": "template",
  "template": {
    "name": "practice_reminder",
    "language": { "code": "en_US" },
    "components": [
      { "type": "body", "parameters": [
        { "type": "text", "text": "Alex" },
        { "type": "text", "text": "6 PM" }
      ] }
    ]
  }
}
```

**Parameter ordering rule:** sort `content_variables` keys numerically when they
are integers (`"1"` < `"2"` < `"10"`), falling back to lexical order for
non-numeric keys, then emit each value as a `{ "type": "text", "text": str(v) }`
entry. The `components` block is omitted entirely when there are no variables.
Language defaults to `en_US`.

---

## 5. Prototype design

Two components, deliberately tiny.

### 5.1 Payload builder (pure, unit-testable)

```
build_message_payload(to_number, *, body=None, content_sid=None, content_variables=None) -> dict
```

- Normalizes `to_number` (§2 recipient normalization).
- If `content_sid` is set → build the template payload (§4.2), precedence over body.
- Else → build the text payload (§4.1) with `body or ""`.
- No I/O; returns a plain dict. This is the seam to test without network access.

### 5.2 Sender

```
send_whatsapp(to_number, body=None, *, content_sid=None, content_variables=None) -> str | None
```

1. If not configured (any required env var blank) → log a warning, return `None`.
2. Build the payload via §5.1.
3. `POST` to `https://graph.facebook.com/v20.0/{PHONE_NUMBER_ID}/messages` with
   the bearer header and a short timeout (connect 5s / read 10s).
4. On 200/201: parse `messages[0].id`; if missing, log the body and return `None`;
   otherwise return the id.
5. On non-2xx: log `HTTP {status} - {response text}`, return `None`.
6. On connection error: log it, return `None`.

The prototype may be sync (`requests`) or async (`httpx.AsyncClient`, matching
the production code). Async + `httpx` is preferred for parity.

### 5.3 Entry point

A `__main__` / CLI wrapper so the prototype is runnable directly:

```
python whatsapp_prototype.py --to "+15551234567" --body "Hello world"
python whatsapp_prototype.py --to "+15551234567" --template practice_reminder --var 1=Alex --var 2="6 PM"
```

It loads `.env` (e.g. via `python-dotenv`), constructs the sender, calls it, and
prints the resulting message ID or the failure reason. Exit code `0` on a
returned id, non-zero otherwise.

---

## 6. Acceptance criteria

- [ ] With all three required env vars set to valid Meta credentials, sending a
      text message returns a non-empty message ID and the message arrives on the
      recipient's WhatsApp.
- [ ] With any required env var blank, the sender returns `None` without making
      an HTTP call and logs a clear "not configured" warning.
- [ ] `build_message_payload` produces the exact JSON shapes in §4 for both text
      and template inputs (covered by unit tests, no network).
- [ ] Template variables are emitted in correct numeric order.
- [ ] Recipient numbers given as `+1 555-645-7567`, `15556457567`, or
      `whatsapp:+15556457567` all normalize to `15556457567`.
- [ ] A Meta API error (e.g. expired token → HTTP 401) is caught, logged with
      the response body, and surfaced as `None` rather than an exception.
- [ ] The access token is never written to logs or stdout.

---

## 7. Notes on the full integration (context, not prototype scope)

The production `WhatsAppService` additionally: persists outbound/inbound rows to
the `whatsapp_messages` Supabase table (best-effort, never blocks a send);
records delivery statuses and inbound messages from the Meta webhook
(`GET/POST /api/whatsapp/webhook`, verified with
`WHATSAPP_WEBHOOK_VERIFY_TOKEN`); supports WhatsApp "groups" with member
auto-population from team rosters and async broadcast fan-out; and gates the
`POST /api/whatsapp/send` route to `coach`/`academy` roles. A `v19.0`→`v20.0`
Graph version note and legacy Twilio stubs remain for backward compatibility.
None of this is needed to demonstrate sending; build on §5 first, then layer
these in if the prototype graduates.

---

## 8. Reference files

- `backend/infrastructure/whatsapp_service.py` — `build_message_payload`, `WhatsAppService.send_whatsapp`
- `backend/interfaces/whatsapp_router.py` — `POST /api/whatsapp/send`, webhook handlers
- `backend/.env.example` — credential block (`# ── WhatsApp (Meta Cloud API) ──`)
