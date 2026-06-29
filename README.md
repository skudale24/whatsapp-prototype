# WhatsApp Send Prototype

A minimal, disposable proof-of-concept that sends a WhatsApp message through
**Meta's official WhatsApp Cloud API** (Graph API) and returns Meta's raw
response. FastAPI + httpx, no database, no auth, no queues.

```
POST /send   { "message": "Hello World" }  ->  Meta's API response
```

## Project layout

```
whatsapp-prototype/
├── app/
│   ├── main.py             # FastAPI app + /health
│   ├── routes.py           # POST /send
│   ├── whatsapp_service.py # build_message_payload (pure) + async send_text
│   ├── config.py           # .env loading + configured-gate
│   └── models.py           # SendRequest { message }
├── tests/test_payload.py   # unit tests for the pure payload builder
├── .env / .env.example
├── requirements.txt
└── README.md
```

## How it works

- Endpoint: `POST https://graph.facebook.com/{API_VERSION}/{PHONE_NUMBER_ID}/messages`
- Auth: `Authorization: Bearer {ACCESS_TOKEN}` + `Content-Type: application/json`
- The request body carries **only** `message`; the recipient comes from
  `WHATSAPP_RECIPIENT_PHONE` in `.env`.
- If any required credential is blank, `/send` refuses with **503** and makes
  no HTTP call. The access token is never logged.

---

## 1. Create a virtual environment

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate
```

## 2. Install dependencies

```bash
pip install -r requirements.txt
```

## 3. Populate `.env`

Copy the template and fill in real values from the Meta Developer Dashboard:

```bash
cp .env.example .env   # Windows: copy .env.example .env
```

| Variable | Required | Notes |
|---|---|---|
| `WHATSAPP_ACCESS_TOKEN` | ✅ | Long-lived Graph API token |
| `WHATSAPP_PHONE_NUMBER_ID` | ✅ | Goes in the request URL path |
| `WHATSAPP_FROM_NUMBER` | ✅ | Sender number, E.164 (gate + logging) |
| `WHATSAPP_RECIPIENT_PHONE` | ✅ | Destination, E.164 (already added in the Dashboard) |
| `WHATSAPP_API_VERSION` | ⛔ | Defaults to `v20.0` |

> The supplied spec contained only **truncated example** credentials, so you
> must paste a real access token here before the live send will succeed.

Check configuration any time:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok","configured":true,"missing":[]}
```

## 4. Start FastAPI

```bash
uvicorn app.main:app --reload
```

Server runs at `http://127.0.0.1:8000`.

## 5. Test via Swagger UI

Open **http://127.0.0.1:8000/docs**, expand `POST /send`, click *Try it out*,
send `{ "message": "Hello World" }`, and inspect Meta's response.

### Sending templates (cold contact / opening the 24h window)

Freeform `/send` only delivers inside an open 24-hour window. To message a
recipient for the first time, send an **approved template** via:

```
POST /send-template
{ "name": "jaspers_market_order_confirmation_v1",
  "language": "en_US",
  "variables": ["John Doe", "123456", "Jun 29, 2026"] }
```

`variables` fill the template body `{{1}}, {{2}}, ...` in order. For a template
with no variables (e.g. `hello_world`), send `{ "name": "hello_world" }`. Once
the recipient replies, the 24h window opens and freeform `/send` will deliver.

## 6. curl example

```bash
curl -X POST http://127.0.0.1:8000/send \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello World"}'
```

## 7. Expected successful response

HTTP **200**, Meta's body passed through unchanged:

```json
{
  "messaging_product": "whatsapp",
  "contacts": [{ "input": "15556457567", "wa_id": "15556457567" }],
  "messages": [{ "id": "wamid.HBgLMTU1NTY0NTc1NjcVAgARGBI..." }]
}
```

The `messages[0].id` is the Meta-assigned message ID; the message arrives on the
recipient's WhatsApp.

## 8. Troubleshooting common Meta API errors

| HTTP from `/send` | Meaning | Fix |
|---|---|---|
| **503** `not configured` | A required env var is blank | Fill `.env`, restart; check `/health` |
| **401** code `190` | Invalid/expired access token | Regenerate a long-lived token in the Dashboard |
| **400** code `100` | Bad `PHONE_NUMBER_ID` or malformed payload | Verify `WHATSAPP_PHONE_NUMBER_ID` |
| **400/131030** | Recipient not in allowed list | Add the recipient under *API Setup → To* (test numbers) |
| **400/131047** | Outside 24h window, no template | First inbound message, or switch to an approved template |
| **502** `Failed to reach Meta…` | Network/DNS/timeout | Check connectivity; retry |

> Freeform text only works inside the 24-hour customer-care window. For a cold
> open you need an **approved template** — the payload builder already supports
> templates (`build_message_payload(..., content_sid=...)`), though `/send` only
> exposes text for this PoC.

---

## Run the unit tests (no network)

```bash
python tests/test_payload.py
```

Covers payload shapes, template variable ordering, and recipient normalization
(`+1 555-645-7567`, `15556457567`, `whatsapp:+15556457567` → `15556457567`).
