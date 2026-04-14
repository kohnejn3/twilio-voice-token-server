"""
Minimal Twilio Voice access-token server.

Issues short-lived JWTs that Twilio Voice SDKs (iOS, Android, JS) can use
to register as a Twilio client and place/receive VoIP calls. This is the
canonical "token server" pattern Twilio requires you to run — you should
never ship your API key and secret to a mobile/browser client.

Endpoints:
    GET  /healthz          -> {"ok": true}
    POST /voice/token      -> {"token": "<jwt>", "identity": "<identity>", "ttl": <seconds>}
"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import List, Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant

load_dotenv()

# ---- Configuration ---------------------------------------------------------

ACCOUNT_SID: Optional[str] = os.getenv("TWILIO_ACCOUNT_SID")
API_KEY: Optional[str] = os.getenv("TWILIO_API_KEY")
API_SECRET: Optional[str] = os.getenv("TWILIO_API_SECRET")
TWIML_APP_SID: Optional[str] = os.getenv("TWIML_APP_SID")
IOS_PUSH_CRED_SID: Optional[str] = os.getenv("IOS_PUSH_CRED_SID")
ANDROID_PUSH_CRED_SID: Optional[str] = os.getenv("ANDROID_PUSH_CRED_SID")

TOKEN_TTL_SECONDS = int(os.getenv("TOKEN_TTL_SECONDS", str(int(timedelta(hours=1).total_seconds()))))

ALLOWED_ORIGINS: List[str] = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if not ALLOWED_ORIGINS:
    ALLOWED_ORIGINS = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

# ---- App -------------------------------------------------------------------

app = FastAPI(
    title="Twilio Voice Token Server",
    description="Issues short-lived Twilio Voice JWT access tokens for mobile/web clients.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Schemas ---------------------------------------------------------------

class TokenRequest(BaseModel):
    identity: str = Field(
        ...,
        description="Stable identifier for the client (e.g., a user ID). Twilio uses this to route incoming calls.",
        min_length=1,
        max_length=121,
    )
    platform: Optional[Literal["ios", "android", "web"]] = Field(
        default="web",
        description="Client platform — determines which push credential SID is attached to the grant.",
    )


class TokenResponse(BaseModel):
    token: str
    identity: str
    ttl: int


# ---- Endpoints -------------------------------------------------------------

@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.post("/voice/token", response_model=TokenResponse)
def voice_token(req: TokenRequest) -> TokenResponse:
    """Mint a Twilio Voice access token for the given identity.

    The token is a signed JWT that embeds a Voice grant authorizing the
    bearer to place outbound calls against `TWIML_APP_SID` and (optionally)
    register for incoming calls via the platform's push credential.
    """
    missing = [
        name
        for name, value in [
            ("TWILIO_ACCOUNT_SID", ACCOUNT_SID),
            ("TWILIO_API_KEY", API_KEY),
            ("TWILIO_API_SECRET", API_SECRET),
            ("TWIML_APP_SID", TWIML_APP_SID),
        ]
        if not value
    ]
    if missing:
        raise HTTPException(
            status_code=500,
            detail=f"Twilio env vars not set: {', '.join(missing)}",
        )

    token = AccessToken(
        ACCOUNT_SID,
        API_KEY,
        API_SECRET,
        identity=req.identity,
        ttl=TOKEN_TTL_SECONDS,
    )

    push_cred_sid: Optional[str] = None
    if req.platform == "ios":
        push_cred_sid = IOS_PUSH_CRED_SID
    elif req.platform == "android":
        push_cred_sid = ANDROID_PUSH_CRED_SID
    # platform == "web" → no push credential

    voice_grant = VoiceGrant(
        outgoing_application_sid=TWIML_APP_SID,
        incoming_allow=True,
        push_credential_sid=push_cred_sid,
    )
    token.add_grant(voice_grant)

    jwt = token.to_jwt()
    jwt_str = jwt.decode("utf-8") if hasattr(jwt, "decode") else jwt
    return TokenResponse(token=jwt_str, identity=req.identity, ttl=TOKEN_TTL_SECONDS)
