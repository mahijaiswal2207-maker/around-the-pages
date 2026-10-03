"""Runtime configuration, read from environment variables (or a local .env file).

Everything deployment-specific lives here so that moving to a host later means
setting env vars, not editing code.
"""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://localhost:5432/book_club"
    # Kept as a plain comma-separated string: pydantic-settings would otherwise
    # insist on JSON syntax for a list, which is awkward to type into a host's UI.
    cors_origins: str = "http://localhost:5173"
    open_library_user_agent: str = "BookClubDashboard/0.1 (contact: unset)"
    # Only the test suite reads this. It lives here so it can come from .env like
    # everything else, instead of needing a separate shell export.
    test_database_url: str = "postgresql+psycopg://localhost:5432/book_club_test"

    # Highlight photo uploads go straight from the browser to Cloudinary (see
    # app/routers/uploads.py); this backend only ever signs the upload request.
    # Left blank by default - /uploads/signature returns a clear 503 rather than a
    # confusing failure until a real Cloudinary account's values are set here.
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""

    @property
    def cloudinary_configured(self) -> bool:
        return bool(self.cloudinary_cloud_name and self.cloudinary_api_key and self.cloudinary_api_secret)

    # --- Auth (see app/security.py, app/routers/auth.py) -------------------------

    # Signs every JWT. This default is fine for a laptop - there's nothing to
    # protect on a machine only you can reach - but it is NOT fine in production:
    # anyone who knows it can forge a valid session cookie for any user id. Set a
    # real one (e.g. `openssl rand -hex 32`) before deploying. At least 32 bytes,
    # or PyJWT prints a loud "InsecureKeyLengthWarning" on every login.
    secret_key: str = "dev-only-secret-change-me-before-deploying-anywhere-real"
    jwt_expiry_days: int = 7

    # Which environment this process is running in. Drives the auth cookie's
    # SameSite/Secure pairing below rather than letting the two be set
    # independently - browsers reject SameSite=None without Secure, so pairing
    # them removes a way to misconfigure this into "works in no browser" by
    # mistake. "development" (the default, for a laptop) and "production" (the
    # only other value this is read for) are the two that matter; anything else
    # is treated as development.
    environment: str = "development"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    # The auth cookie's SameSite/Secure pairing. See the design-decisions
    # writeup in README.md for the full reasoning; in short:
    #   development (default): Lax, not Secure. The frontend and backend share
    #     "localhost" as a registrable domain, so a Lax cookie is sent on fetch
    #     requests between them just fine, and there's nothing to protect by
    #     requiring HTTPS on a laptop only you can reach.
    #   production: None, Secure. A frontend on one host (e.g. Vercel) and a
    #     backend on another (e.g. Render) are on genuinely different
    #     registrable domains - a cross-site context where the browser refuses
    #     to send a Lax (or Strict) cookie on a fetch/XHR request at all.
    #     SameSite=None is the only value that still gets sent there, and
    #     browsers reject None without Secure (which production traffic is
    #     over HTTPS anyway).
    @property
    def cookie_samesite(self) -> str:
        return "none" if self.is_production else "lax"

    @property
    def cookie_secure(self) -> bool:
        return self.is_production

    # Master switch for everything that needs an email service: verifying an
    # address on sign-up, and resetting a forgotten password by emailed link. OFF by
    # default, so the app works completely with no email provider or domain - see
    # routers/auth.py for exactly what each mode does. All the email code (services/
    # email.py, the token tables, the verification/reset routes) stays in place for
    # when this is turned on; nothing below is read while it's off.
    email_features_enabled: bool = False

    # Resend (https://resend.com) sends verification/password-reset emails - only
    # used when email_features_enabled is on. Left blank by default; even with the
    # feature on, app/services/email.py logs the email instead of sending it when
    # these aren't set, so the flow can still be developed with no third-party account.
    resend_api_key: str = ""
    from_email: str = ""

    @property
    def resend_configured(self) -> bool:
        return bool(self.resend_api_key and self.from_email)

    # Where the frontend lives, for building links this backend emails out
    # (verify-email, reset-password) - only used when email_features_enabled is on.
    # Not the same thing as cors_origins, which is about which origins may *call*
    # this API - this is "where does a human click".
    frontend_url: str = "http://localhost:5173"

    @field_validator("database_url", "test_database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        # Hosts (Render, Heroku, ...) typically hand out "postgres://..." or
        # "postgresql://...". SQLAlchemy would read those as the older psycopg2
        # driver, which we don't install, so rewrite to the psycopg v3 dialect.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
