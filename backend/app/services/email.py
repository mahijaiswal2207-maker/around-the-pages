"""Sends transactional emails (verification, password reset) via Resend's REST API.

Like app/services/open_library.py, this talks to the HTTP API directly rather than
pulling in Resend's own SDK - one more dependency for what's ultimately one JSON POST.
"""

import html
import logging

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

_RESEND_URL = "https://api.resend.com/emails"
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


def _send(subject: str, to: str, body_html: str, settings: Settings) -> None:
    """POST one email to Resend - or, if Resend isn't configured or the request
    fails, log it instead of raising.

    Deliberately non-fatal. Registering, verifying an email, and resetting a
    password all need to keep working as *backend* operations regardless of
    whether the email actually left the building - a Resend outage shouldn't turn
    into a 500 on account creation. When RESEND_API_KEY/FROM_EMAIL aren't set (the
    default - see config.py), the email is logged instead of sent, which is enough
    to develop and test the whole auth flow locally with zero third-party setup:
    the verification/reset link is right there in the server's console output.
    """
    if not settings.resend_configured:
        logger.warning("Resend not configured - logging email instead of sending it.\nSubject: %s\nTo: %s\n%s", subject, to, body_html)
        return
    try:
        response = httpx.post(
            _RESEND_URL,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={"from": settings.from_email, "to": [to], "subject": subject, "html": body_html},
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.error("Resend failed to send %r to %s: %s", subject, to, exc)


def send_verification_email(*, to: str, name: str, verify_url: str, settings: Settings) -> None:
    safe_name = html.escape(name)
    _send(
        "Verify your email for Around the Pages",
        to,
        f"""
        <p>Hi {safe_name},</p>
        <p>Thanks for joining Around the Pages. Confirm your email to finish setting up your account:</p>
        <p><a href="{verify_url}">Verify my email</a></p>
        <p>This link expires in 24 hours. If you didn't create this account, you can safely ignore this email.</p>
        """,
        settings,
    )


def send_password_reset_email(*, to: str, name: str, reset_url: str, settings: Settings) -> None:
    safe_name = html.escape(name)
    _send(
        "Reset your Around the Pages password",
        to,
        f"""
        <p>Hi {safe_name},</p>
        <p>Someone asked to reset the password on this account. If that was you:</p>
        <p><a href="{reset_url}">Choose a new password</a></p>
        <p>This link expires in 1 hour. If you didn't request this, you can safely ignore this email - your password hasn't changed.</p>
        """,
        settings,
    )
