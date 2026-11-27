"""Google OAuth 2.0 / OpenID Connect through Authlib."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from authlib.integrations.httpx_client import AsyncOAuth2Client

from app.core.config import Settings

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
SCOPE = "openid email profile"


@dataclass(frozen=True)
class GoogleProfile:
    sub: str
    email: str
    email_verified: bool
    name: str


class GoogleOAuth(Protocol):
    def authorization_url(self, state: str, code_verifier: str) -> str: ...

    async def fetch_profile(self, code: str, code_verifier: str) -> GoogleProfile: ...


class AuthlibGoogleOAuth:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _client(self) -> AsyncOAuth2Client:
        return AsyncOAuth2Client(
            client_id=self.settings.google_client_id,
            client_secret=self.settings.google_client_secret.get_secret_value(),
            scope=SCOPE,
            redirect_uri=self.settings.google_redirect_uri,
            code_challenge_method="S256",
            timeout=10,
        )

    def authorization_url(self, state: str, code_verifier: str) -> str:
        url: str
        url, _ = self._client().create_authorization_url(
            AUTHORIZE_URL, state=state, code_verifier=code_verifier, prompt="select_account"
        )
        return url

    async def fetch_profile(self, code: str, code_verifier: str) -> GoogleProfile:
        async with self._client() as client:
            await client.fetch_token(TOKEN_URL, code=code, code_verifier=code_verifier)
            response = await client.get(USERINFO_URL)
            response.raise_for_status()
            data = response.json()
        return GoogleProfile(
            sub=str(data["sub"]),
            email=str(data["email"]),
            email_verified=bool(data.get("email_verified")),
            name=str(data.get("name") or data["email"].split("@")[0]),
        )
