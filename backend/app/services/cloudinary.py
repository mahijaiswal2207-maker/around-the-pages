"""Signs direct-to-Cloudinary uploads.

The image file itself never touches this backend. Instead:

  1. The browser asks us for a signature (POST /uploads/signature).
  2. It uploads the file straight to Cloudinary's API, attaching that signature.
  3. Cloudinary hands back a URL, which the browser then sends us to store on a
     Highlight row (POST /picks/{pick_id}/highlights).

This module only does step 1's cryptography: it never makes an HTTP request
itself (unlike app/services/open_library.py), so no SDK or HTTP client is
needed here - just stdlib hashing, which keeps it trivial to unit test.

Signing algorithm, straight from Cloudinary's own docs: take every parameter
that will be sent to the upload API *except* file, cloud_name, resource_type
and api_key, sort them by key, join as "key=value&key=value...", append the
API secret directly (no separator), then SHA-1 hex-digest the result. Every
signable parameter the client sends must exactly match what was signed here,
or Cloudinary rejects the upload as unauthorized - which is what keeps this a
*signed* upload instead of an open one: a caller can't invent their own
timestamp or folder and upload under our account without our secret.
"""

import hashlib
import time

from app.config import Settings

UPLOAD_FOLDER = "book-club-highlights"


class CloudinaryNotConfigured(Exception):
    """CLOUDINARY_* env vars aren't set. See app/config.py."""


def sign_upload(settings: Settings) -> dict[str, str | int]:
    if not settings.cloudinary_configured:
        raise CloudinaryNotConfigured

    timestamp = int(time.time())
    params_to_sign = {"folder": UPLOAD_FOLDER, "timestamp": timestamp}
    signature = _sign(params_to_sign, settings.cloudinary_api_secret)

    return {
        "signature": signature,
        "timestamp": timestamp,
        "api_key": settings.cloudinary_api_key,
        "cloud_name": settings.cloudinary_cloud_name,
        "folder": UPLOAD_FOLDER,
    }


def is_url_from_our_cloud(url: str, settings: Settings) -> bool:
    """True if `url` looks like it came from *our* configured Cloudinary account.

    A lightweight sanity check on the way in to /picks/{pick_id}/highlights: the
    whole point of signing uploads is that a highlight's image actually went
    through Cloudinary under our account, not that a client can paste in any
    external image URL. Not a security boundary on its own (Highlight.image_url
    is otherwise just a string), but it keeps a mistaken or crafted request from
    slipping an unrelated URL into someone's highlights feed.
    """
    return settings.cloudinary_configured and url.startswith(
        f"https://res.cloudinary.com/{settings.cloudinary_cloud_name}/"
    )


def _sign(params: dict[str, str | int], api_secret: str) -> str:
    to_sign = "&".join(f"{key}={params[key]}" for key in sorted(params))
    return hashlib.sha1((to_sign + api_secret).encode("utf-8")).hexdigest()
