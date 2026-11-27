"""Transactional email: console (dev), SMTP or Resend (production)."""

from __future__ import annotations

import asyncio
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

import httpx
import structlog

from app.core.config import Settings

log = structlog.get_logger(__name__)


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    """Development only: prints the message, including one-time links, to stdout."""

    async def send(self, to: str, subject: str, body: str) -> None:
        print(f"\n--- email to {to} ---\nSubject: {subject}\n\n{body}\n---", flush=True)


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self.settings.email_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        await asyncio.to_thread(self._deliver, message)

    def _deliver(self, message: EmailMessage) -> None:
        s = self.settings
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            if s.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
            smtp.send_message(message)


class ResendEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def send(self, to: str, subject: str, body: str) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self.settings.resend_api_key.get_secret_value()}"
                },
                json={
                    "from": self.settings.email_from,
                    "to": [to],
                    "subject": subject,
                    "text": body,
                },
            )
            response.raise_for_status()


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "smtp":
        return SmtpEmailSender(settings)
    if settings.email_backend == "resend":
        return ResendEmailSender(settings)
    return ConsoleEmailSender()


async def send_safely(sender: EmailSender, to: str, subject: str, body: str) -> None:
    """Delivery problems must not fail the request that triggered the email."""
    try:
        await sender.send(to, subject, body)
    except Exception as exc:
        log.error("email_send_failed", error_type=type(exc).__name__)
