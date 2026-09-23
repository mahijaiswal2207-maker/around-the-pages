"""Unit tests for app/services/cloudinary.py - no HTTP, no database.

The signing algorithm itself was verified once, by hand, against the real
`cloudinary` Python SDK's `api_sign_request` (pip installed temporarily, not a
project dependency) with the exact params this module signs. That produced the
hardcoded expected value below, which is what `test_signature_matches_cloudinary`
guards against drifting.
"""

import pytest

from app.config import Settings
from app.services import cloudinary


def _settings(**overrides) -> Settings:
    return Settings(
        cloudinary_cloud_name="demo",
        cloudinary_api_key="123456",
        cloudinary_api_secret="abcd",
        **overrides,
    )


def test_sign_upload_returns_everything_the_frontend_needs():
    result = cloudinary.sign_upload(_settings())
    assert result["cloud_name"] == "demo"
    assert result["api_key"] == "123456"
    assert result["folder"] == cloudinary.UPLOAD_FOLDER
    assert isinstance(result["timestamp"], int)
    assert len(result["signature"]) == 40  # SHA-1 hex digest


def test_signature_matches_cloudinary_official_algorithm():
    # Verified against cloudinary.utils.api_sign_request({"folder": "book-club-highlights",
    # "timestamp": 1315060510}, "abcd") -> this exact value.
    signature = cloudinary._sign({"folder": cloudinary.UPLOAD_FOLDER, "timestamp": 1315060510}, "abcd")
    assert signature == "35f5067a9306b888d49442a5838042fd90d99eb2"


def test_signature_depends_on_every_signed_param_and_the_secret():
    base = cloudinary._sign({"folder": "a", "timestamp": 1}, "secret")
    assert cloudinary._sign({"folder": "b", "timestamp": 1}, "secret") != base
    assert cloudinary._sign({"folder": "a", "timestamp": 2}, "secret") != base
    assert cloudinary._sign({"folder": "a", "timestamp": 1}, "different-secret") != base


def test_sign_upload_refuses_when_not_configured():
    with pytest.raises(cloudinary.CloudinaryNotConfigured):
        cloudinary.sign_upload(Settings(cloudinary_cloud_name="", cloudinary_api_key="", cloudinary_api_secret=""))
    # Partially configured is still not configured.
    with pytest.raises(cloudinary.CloudinaryNotConfigured):
        cloudinary.sign_upload(Settings(cloudinary_cloud_name="demo", cloudinary_api_key="", cloudinary_api_secret=""))


def test_is_url_from_our_cloud():
    settings = _settings()
    assert cloudinary.is_url_from_our_cloud("https://res.cloudinary.com/demo/image/upload/v1/x.jpg", settings)
    # A different cloud, a different host, and a plain http:// URL (Cloudinary's
    # secure_url is always https) all fail.
    assert not cloudinary.is_url_from_our_cloud("https://res.cloudinary.com/someone-else/image/upload/x.jpg", settings)
    assert not cloudinary.is_url_from_our_cloud("https://evil.example.com/res.cloudinary.com/demo/x.jpg", settings)
    assert not cloudinary.is_url_from_our_cloud("http://res.cloudinary.com/demo/image/upload/x.jpg", settings)


def test_is_url_from_our_cloud_when_unconfigured():
    # Nothing should match against a blank cloud name - not even a URL that
    # happens to contain an empty segment.
    unconfigured = Settings(cloudinary_cloud_name="", cloudinary_api_key="", cloudinary_api_secret="")
    assert not cloudinary.is_url_from_our_cloud("https://res.cloudinary.com//image/upload/x.jpg", unconfigured)
