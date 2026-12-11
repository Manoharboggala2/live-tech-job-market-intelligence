"""Configurable email notification abstraction (Phase 30.5)."""

from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailDeliveryResult:
    success: bool
    provider: str
    error_message: str | None = None


class EmailProvider(Protocol):
    """Email provider interface (local mock vs SMTP/production provider)."""

    provider_name: str

    def send_job_alert_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
    ) -> EmailDeliveryResult: ...


class MockEmailProvider:
    """Development/test email provider that records deliveries in memory without sending."""

    provider_name = "mock"

    def __init__(self, *, fail_for_emails: set[str] | None = None) -> None:
        self.sent_messages: list[dict[str, str]] = []
        self._fail_for = {e.lower() for e in (fail_for_emails or set())}

    def send_job_alert_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
    ) -> EmailDeliveryResult:
        if to_email.lower() in self._fail_for:
            return EmailDeliveryResult(
                success=False,
                provider=self.provider_name,
                error_message="Simulated delivery failure.",
            )
        self.sent_messages.append(
            {"to_email": to_email, "subject": subject, "body_text": body_text}
        )
        return EmailDeliveryResult(success=True, provider=self.provider_name)


class SmtpEmailProvider:
    """Environment-configured SMTP provider for optional production email delivery."""

    provider_name = "smtp"

    def __init__(
        self,
        *,
        host: str,
        port: int = 587,
        username: str | None = None,
        password: str | None = None,
        from_email: str = "no-reply@techjobmarket.local",
        use_tls: bool = True,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._from_email = from_email
        self._use_tls = use_tls

    def send_job_alert_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
    ) -> EmailDeliveryResult:
        msg = EmailMessage()
        msg["From"] = self._from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body_text)
        try:
            with smtplib.SMTP(self._host, self._port, timeout=10) as client:
                if self._use_tls:
                    client.starttls()
                if self._username and self._password:
                    client.login(self._username, self._password)
                client.send_message(msg)
            return EmailDeliveryResult(success=True, provider=self.provider_name)
        except Exception as exc:
            logger.warning("Email delivery failed via SMTP (%s)", type(exc).__name__)
            return EmailDeliveryResult(
                success=False,
                provider=self.provider_name,
                error_message=type(exc).__name__,
            )
