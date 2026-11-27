"""Thin wrapper over the Razorpay SDK plus webhook signature verification."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
from typing import Any, Protocol

from app.core.config import Settings


class RazorpayGateway(Protocol):
    async def create_subscription(
        self, plan_id: str, total_count: int, notes: dict[str, str]
    ) -> dict[str, Any]: ...

    async def cancel_subscription(
        self, subscription_id: str, *, at_cycle_end: bool
    ) -> dict[str, Any]: ...


class SdkRazorpayGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Any = None

    def _sdk(self) -> Any:
        if self._client is None:
            import razorpay

            self._client = razorpay.Client(
                auth=(
                    self.settings.razorpay_key_id,
                    self.settings.razorpay_key_secret.get_secret_value(),
                )
            )
        return self._client

    async def create_subscription(
        self, plan_id: str, total_count: int, notes: dict[str, str]
    ) -> dict[str, Any]:
        payload = {
            "plan_id": plan_id,
            "total_count": total_count,
            "customer_notify": 1,
            "notes": notes,
        }
        result: dict[str, Any] = await asyncio.to_thread(
            self._sdk().subscription.create, data=payload
        )
        return result

    async def cancel_subscription(
        self, subscription_id: str, *, at_cycle_end: bool
    ) -> dict[str, Any]:
        result: dict[str, Any] = await asyncio.to_thread(
            self._sdk().subscription.cancel,
            subscription_id,
            {"cancel_at_cycle_end": 1 if at_cycle_end else 0},
        )
        return result


def sign_webhook(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify_webhook_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    return hmac.compare_digest(sign_webhook(body, secret).encode(), signature.encode())
