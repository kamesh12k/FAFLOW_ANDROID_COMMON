import os
from typing import List
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


NON_DEV_ENVIRONMENTS = {"production", "prod", "staging", "stage"}


class Settings(BaseSettings):
    """Application configuration. Values here can be overridden via
    environment variables or `.env` without touching code — see
    `.env.example` for every supported key.

    Two customization tiers, by design:
      - PERIODS_PER_DAY / DAY_ORDER_MAX below are read by the application
        layer (Pydantic validators in schemas/, the Day Order rotation
        engine in services/day_order_service.py) and take effect the
        moment you change the env var and restart the backend.
      - The database itself also enforces period_number/day_order ranges
        via CHECK constraints (chk_timetable_period_number,
        chk_leave_period_number, the day_order BETWEEN 1 AND 6 check on
        calendar_days) as a hard backstop against bad data even if a
        future code change has a bug. Those are NOT read from this
        settings object — changing PERIODS_PER_DAY here without also
        running a migration to widen the matching CHECK constraint will
        cause the database to reject any period number outside the
        *original* 1-5 range. See database/README.md for the migration
        template if you need to change these ranges for real.
    """

    DATABASE_URL: str
    SECRET_KEY: str
    ENVIRONMENT: str = "development"
    ALGORITHM: str = "RS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days

    # ---------- OIDC / RS256 / GOVERNANCE OS Integration ----------
    OIDC_JWKS_URL: str = ""
    OIDC_ISSUER: str = "https://auth.governence.internal"
    OIDC_AUDIENCE: str = "governence-platform"
    OIDC_JWKS_TTL_SECONDS: int = 3600
    OIDC_PRIVATE_KEY_PEM: str = ""
    OIDC_PUBLIC_KEY_PEM: str = ""
    OIDC_KEY_ID: str = "faflow-local-rs256"
    GOVERNANCE_OS_BASE_URL: str = ""
    GOVERNANCE_INTERNAL_TOKEN: str = ""
    OPA_URL: str = ""

    # ---------- HttpOnly Session Cookies ----------
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "strict"
    ACCESS_COOKIE_NAME: str = "faflow_access_token"
    REFRESH_COOKIE_NAME: str = "faflow_refresh_token"

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        gov_env = (os.getenv("GOVERNENCE_ENV") or "").strip()
        if gov_env and "ENVIRONMENT" not in self.model_fields_set:
            self.ENVIRONMENT = gov_env
        env_norm = (self.ENVIRONMENT or "development").strip().lower()
        if env_norm in NON_DEV_ENVIRONMENTS:
            if self.ALGORITHM != "RS256":
                raise ValueError(
                    f"ALGORITHM must be 'RS256' in {env_norm} environment (got {self.ALGORITHM!r})"
                )
            if self.ACCESS_TOKEN_EXPIRE_MINUTES <= 0 or self.ACCESS_TOKEN_EXPIRE_MINUTES > 15:
                raise ValueError(
                    f"ACCESS_TOKEN_EXPIRE_MINUTES must be <= 15 in {env_norm} environment "
                    f"(got {self.ACCESS_TOKEN_EXPIRE_MINUTES})"
                )
            if "COOKIE_SECURE" not in self.model_fields_set:
                self.COOKIE_SECURE = True
        return self

    @property
    def is_non_dev_env(self) -> bool:
        return any(
            (val or "").strip().lower() in NON_DEV_ENVIRONMENTS
            for val in (os.getenv("GOVERNENCE_ENV"), os.getenv("ENVIRONMENT"), self.ENVIRONMENT)
        )

    # ---------- Customization: schedule shape ----------
    PERIODS_PER_DAY: int = 5
    DAY_ORDER_MAX: int = 6

    # ---------- Customization: branding / look ----------
    APP_NAME: str = "FAFLOW"
    PRIMARY_COLOR: str = "#4f46e5"  # Tailwind indigo-600; surfaced to the frontend via /settings/public

    # ---------- Customization: deployment ----------
    FRONTEND_ORIGIN: List[str] = [
        "http://localhost:5173",
        "https://faflow-android-common.vercel.app",
    ]
    MAX_SECONDARY_ADMINS: int = 3
    TIMEZONE: str = "Asia/Kolkata"

    # ---------- Database Connection Pool ----------
    # Sized conservatively by default (10 + 10 = 20 max) to stay within
    # Supabase free/nano tier & pooler limits. Override via env vars if needed.
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 300

    # ---------- Backup & Restore ----------
    # Directory for backup files (relative to backend root, or absolute).
    BACKUP_STORAGE_PATH: str = "./backups"
    # Soft maximum number of user-created backups to keep (pre-restore backups excluded).
    BACKUP_RETENTION_COUNT: int = 50
    # Maximum allowed backup file size in megabytes.
    BACKUP_MAX_SIZE_MB: int = 500

    # ---------- Web Push (VAPID) ----------
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_CLAIM_EMAIL: str = "mailto:admin@faflow.local"

    # ---------- Storage & Announcements ----------
    STORAGE_BACKEND: str = "local"  # "local" or "s3"
    STORAGE_LOCAL_PATH: str = "./storage/announcements"
    STORAGE_S3_BUCKET: str = ""
    STORAGE_S3_REGION: str = "us-east-1"
    STORAGE_S3_ENDPOINT_URL: str = ""
    STORAGE_S3_ACCESS_KEY: str = ""
    STORAGE_S3_SECRET_KEY: str = ""
    STORAGE_SIGNED_URL_EXPIRE_SECONDS: int = 900
    ANNOUNCEMENT_MAX_ATTACHMENT_SIZE_MB: int = 25
    ANNOUNCEMENT_MAX_ATTACHMENTS_PER_POST: int = 5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
