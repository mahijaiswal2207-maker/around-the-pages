"""Unit tests for app/services/email.py - no real network calls, no database.

Resend's own POST is mocked (same approach test_groups_and_books.py uses for
Open Library): this module's job is "build the right request and don't blow up
the caller if it fails", not "Resend's API actually works", which isn't
something a unit test here could usefully verify anyway.
"""

import logging
from unittest.mock import patch

import httpx
import pytest

from app.config import Settings
from app.services import email


def _configured_settings(**overrides) -> Settings:
    return Settings(resend_api_key="re_test_key", from_email="noreply@example.com", **overrides)


def _unconfigured_settings(**overrides) -> Settings:
    return Settings(resend_api_key="", from_email="", **overrides)


def test_send_verification_email_posts_to_resend_when_configured():
    with patch.object(httpx, "post") as post:
        post.return_value = httpx.Response(200, request=httpx.Request("POST", "https://api.resend.com/emails"))
        email.send_verification_email(
            to="ann@example.com", name="Ann", verify_url="https://example.com/verify?token=abc",
            settings=_configured_settings(),
        )

    post.assert_called_once()
    _url, kwargs = post.call_args.args, post.call_args.kwargs
    assert kwargs["headers"]["Authorization"] == "Bearer re_test_key"
    body = kwargs["json"]
    assert body["from"] == "noreply@example.com"
    assert body["to"] == ["ann@example.com"]
    assert "Verify" in body["subject"]
    assert "https://example.com/verify?token=abc" in body["html"]


def test_send_password_reset_email_posts_to_resend_when_configured():
    with patch.object(httpx, "post") as post:
        post.return_value = httpx.Response(200, request=httpx.Request("POST", "https://api.resend.com/emails"))
        email.send_password_reset_email(
            to="ann@example.com", name="Ann", reset_url="https://example.com/reset?token=xyz",
            settings=_configured_settings(),
        )

    body = post.call_args.kwargs["json"]
    assert "Reset" in body["subject"]
    assert "https://example.com/reset?token=xyz" in body["html"]


def test_email_name_is_escaped_in_the_html_body():
    # A display name is user-supplied (see RegisterIn.name) and lands directly in
    # an HTML email body - it must not be interpretable as markup.
    with patch.object(httpx, "post") as post:
        post.return_value = httpx.Response(200, request=httpx.Request("POST", "https://api.resend.com/emails"))
        email.send_verification_email(
            to="ann@example.com", name="<script>alert(1)</script>", verify_url="https://example.com/v",
            settings=_configured_settings(),
        )
    body = post.call_args.kwargs["json"]["html"]
    assert "<script>" not in body
    assert "&lt;script&gt;" in body


def test_not_configured_logs_instead_of_sending(caplog):
    with patch.object(httpx, "post") as post, caplog.at_level(logging.WARNING):
        email.send_verification_email(
            to="ann@example.com", name="Ann", verify_url="https://example.com/v",
            settings=_unconfigured_settings(),
        )
    post.assert_not_called()
    assert "not configured" in caplog.text.lower()
    assert "https://example.com/v" in caplog.text  # the link is still visible somewhere useful


def test_a_failed_send_is_logged_not_raised(caplog):
    # A Resend outage must not turn into a 500 on registration/password-reset -
    # see _send's docstring in app/services/email.py for the reasoning.
    with patch.object(httpx, "post", side_effect=httpx.ConnectTimeout("boom")), caplog.at_level(logging.ERROR):
        email.send_verification_email(
            to="ann@example.com", name="Ann", verify_url="https://example.com/v",
            settings=_configured_settings(),
        )
    assert "boom" in caplog.text or "failed" in caplog.text.lower()


def test_an_error_response_from_resend_is_logged_not_raised(caplog):
    with patch.object(httpx, "post") as post, caplog.at_level(logging.ERROR):
        post.return_value = httpx.Response(
            422, request=httpx.Request("POST", "https://api.resend.com/emails"), text="bad request"
        )
        email.send_verification_email(
            to="ann@example.com", name="Ann", verify_url="https://example.com/v",
            settings=_configured_settings(),
        )
    assert "failed" in caplog.text.lower()
