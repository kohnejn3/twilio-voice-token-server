# twilio-voice-token-server

[![Python](https://img.shields.io/badge/python-%3E%3D3.10-3776AB)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Twilio](https://img.shields.io/badge/Twilio-Voice%20SDK-F22F46?logo=twilio&logoColor=white)](https://www.twilio.com/docs/voice/sdks)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Minimal FastAPI server that issues short-lived Twilio Voice JWT access tokens** for your iOS, Android, or web clients.

This is the small piece of infrastructure Twilio's Voice SDKs require you to run server-side: you never want your `TWILIO_API_KEY` / `TWILIO_API_SECRET` sitting on a phone or in a browser, so the client asks your server for a time-limited token instead. This repo is exactly that server — nothing more, nothing less.

## What it demonstrates

- **Correct Twilio Voice token pattern** — issues a JWT with a `VoiceGrant` that embeds your TwiML App SID (outbound) and a platform-specific push credential SID (inbound)
- **Security-first defaults** — secrets stay server-side; tokens are short-lived (default 1h, configurable); `identity` is length-capped
- **Platform-aware** — `ios` / `android` / `web` all handled; push credential is only attached when relevant
- **Typed, validated, and self-documenting** — Pydantic request/response models; auto-generated OpenAPI docs at `/docs`
- **Production-hygiene CORS** — allowlist from env, sensible localhost defaults for dev
- **Fail loud, not silent** — returns 500 with an explicit list of missing env vars rather than minting broken tokens

## Endpoints

### `GET /healthz`

```json
{ "ok": true }
```

### `POST /voice/token`

**Request**

```json
{
  "identity": "user_12345",
  "platform": "ios"
}
```

| Field | Type | Notes |
|---|---|---|
| `identity` | string | Stable user identifier. Twilio routes incoming calls by this. Max 121 chars. |
| `platform` | `"ios"` \| `"android"` \| `"web"` | Determines which push credential SID is attached. Default: `"web"`. |

**Response**

```json
{
  "token": "eyJhbGciOiJIUzI1NiIs...",
  "identity": "user_12345",
  "ttl": 3600
}
```

The client passes `token` to `Twilio.Device.setup(token)` (JS) or `TwilioVoice.login(token)` (mobile).

## Setup

### 1. Install

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# fill in your Twilio credentials
```

You'll need:

| Env var | Where to get it |
|---|---|
| `TWILIO_ACCOUNT_SID` | Twilio Console → Dashboard |
| `TWILIO_API_KEY` / `TWILIO_API_SECRET` | Twilio Console → Settings → API Keys → **Create API Key** (use *Standard*, not Main) |
| `TWIML_APP_SID` | Twilio Console → Voice → TwiML Apps → create one that points to your voice webhook |
| `IOS_PUSH_CRED_SID` / `ANDROID_PUSH_CRED_SID` | (Optional) Twilio Console → Voice → Credentials → register your APNS / FCM credentials |

### 3. Run

```bash
uvicorn main:app --reload --port 8000
```

Interactive docs at http://localhost:8000/docs.

### 4. Try it

```bash
curl -X POST http://localhost:8000/voice/token \
  -H "Content-Type: application/json" \
  -d '{"identity": "alice", "platform": "web"}'
```

## Client integration

### JavaScript

```javascript
const res = await fetch("http://localhost:8000/voice/token", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ identity: currentUserId, platform: "web" })
});
const { token } = await res.json();

import { Device } from "@twilio/voice-sdk";
const device = new Device(token);
device.register();
```

### iOS (Swift)

```swift
TwilioVoice.register(accessToken: token, deviceToken: deviceTokenData) { error in
    /* ... */
}
```

### Android (Kotlin)

```kotlin
Voice.register(token, Voice.RegistrationChannel.FCM, fcmToken, registrationListener)
```

## Deploying

This server is stateless — deploy it anywhere that runs Python. A Dockerfile you can start from:

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Cloud Run, Fly, Render, Railway, and Heroku all work with zero modifications.

## Security notes

- **Never put `TWILIO_API_SECRET` in a client.** That's the whole reason this server exists.
- **Add auth to `/voice/token`** before shipping to production. A common pattern is to verify a Firebase/Supabase/Auth0 JWT on this endpoint and derive `identity` from the verified user — don't trust a client-supplied identity.
- Keep `TOKEN_TTL_SECONDS` short. 1 hour is a reasonable default; lower is fine.
- Lock down CORS via `ALLOWED_ORIGINS`.

## License

MIT — see [LICENSE](./LICENSE).
