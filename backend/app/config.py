"""Runtime configuration from environment variables (never from the repository).

See ../.env.example for every variable. Secrets (API keys, broker credentials) live only in
the server's environment — the Android app never sees them.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _get(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def _int(name: str, default: int) -> int:
    v = _get(name)
    return int(v) if v is not None else default


@dataclass
class Settings:
    app_api_token: str | None = field(default_factory=lambda: _get("APP_API_TOKEN"))
    # DATABASE_URL (postgres://...) selects PostgreSQL and wins; DATABASE_PATH is the SQLite file for local dev.
    database_url: str | None = field(default_factory=lambda: _get("DATABASE_URL"))
    database_path: str = field(default_factory=lambda: _get("DATABASE_PATH", "data/trader.db"))
    log_level: str = field(default_factory=lambda: _get("LOG_LEVEL", "INFO"))

    # data providers, in priority order
    providers: list[str] = field(default_factory=lambda: (_get("DATA_PROVIDERS", "oanda,forexcom,twelvedata") or "").split(","))
    oanda_api_token: str | None = field(default_factory=lambda: _get("OANDA_API_TOKEN"))
    oanda_env: str = field(default_factory=lambda: _get("OANDA_ENV", "practice"))
    oanda_account_id: str | None = field(default_factory=lambda: _get("OANDA_ACCOUNT_ID"))

    twelvedata_api_key: str | None = field(default_factory=lambda: _get("TWELVEDATA_API_KEY"))
    twelvedata_credits_per_minute: int = field(default_factory=lambda: _int("TWELVEDATA_CREDITS_PER_MINUTE", 8))

    forexcom_username: str | None = field(default_factory=lambda: _get("FOREXCOM_USERNAME"))
    forexcom_password: str | None = field(default_factory=lambda: _get("FOREXCOM_PASSWORD"))
    forexcom_app_key: str | None = field(default_factory=lambda: _get("FOREXCOM_APP_KEY"))
    forexcom_base_url: str = field(default_factory=lambda: _get("FOREXCOM_BASE_URL", "https://ciapi.cityindex.com/TradingAPI"))
    forexcom_auth_url: str = field(default_factory=lambda: _get("FOREXCOM_AUTH_URL", "https://ciapi.cityindex.com/v2"))

    alphavantage_api_key: str | None = field(default_factory=lambda: _get("ALPHAVANTAGE_API_KEY"))
    fmp_api_key: str | None = field(default_factory=lambda: _get("FMP_API_KEY"))

    calendar_url: str = field(default_factory=lambda: _get(
        "CALENDAR_URL", "https://nfs.faireconomy.media/ff_calendar_thisweek.json"))

    # AI analyst / report writer. Free options: groq (recommended), gemini, openrouter.
    # Paid: anthropic. Without a key the app works fully, minus the AI verdicts and AI wording.
    ai_provider: str = field(default_factory=lambda: (_get("AI_PROVIDER", "") or "").lower())
    ai_api_key: str | None = field(default_factory=lambda: _get("AI_API_KEY"))
    ai_model: str | None = field(default_factory=lambda: _get("AI_MODEL"))
    ai_base_url: str | None = field(default_factory=lambda: _get("AI_BASE_URL"))
    anthropic_api_key: str | None = field(default_factory=lambda: _get("ANTHROPIC_API_KEY"))
    anthropic_model: str = field(default_factory=lambda: _get("ANTHROPIC_MODEL", "claude-sonnet-5-5"))

    # optional Firebase Cloud Messaging (push). Without it, the app polls /api/notifications.
    fcm_service_account_file: str | None = field(default_factory=lambda: _get("FCM_SERVICE_ACCOUNT_FILE"))

    # email+password accounts. Self-registration always yields role=user. Admin is granted
    # either offline on a server with shell access (`python -m app.cli make-admin <email>`)
    # or once at launch via POST /api/auth/bootstrap-admin when ADMIN_BOOTSTRAP_TOKEN is set.
    # Unset ADMIN_BOOTSTRAP_TOKEN right after bootstrapping - while set, anyone holding it
    # can promote their own account.
    admin_bootstrap_token: str | None = field(default_factory=lambda: _get("ADMIN_BOOTSTRAP_TOKEN"))
    reset_email_provider: str = field(default_factory=lambda: _get("RESET_EMAIL_PROVIDER", "brevo"))
    reset_email_api_key: str | None = field(default_factory=lambda: _get("RESET_EMAIL_API_KEY"))
    brevo_api_key: str | None = field(default_factory=lambda: _get("BREVO_API_KEY"))
    reset_sender_email: str | None = field(default_factory=lambda: _get("RESET_SENDER_EMAIL"))
    auth_token_ttl_days: int = field(default_factory=lambda: _int("AUTH_TOKEN_TTL_DAYS", 30))

    # Iron Stops Telegram channel receiver (owner's goldhotzone channel). Off by default:
    # enabling consumes channel updates via getUpdates, so flip it on only with owner approval.
    iron_receiver_enabled: bool = field(default_factory=lambda: _get("IRON_RECEIVER_ENABLED", "0") == "1")
    iron_receiver_bot_token: str | None = field(default_factory=lambda: _get("IRON_RECEIVER_BOT_TOKEN"))
    iron_receiver_poll_sec: int = field(default_factory=lambda: _int("IRON_RECEIVER_POLL_SEC", 25))

    scan_interval_min: int = field(default_factory=lambda: _int("SCAN_INTERVAL_MIN", 15))
    track_interval_min: int = field(default_factory=lambda: _int("TRACK_INTERVAL_MIN", 5))
    calendar_interval_min: int = field(default_factory=lambda: _int("CALENDAR_INTERVAL_MIN", 60))
    enable_scheduler: bool = field(default_factory=lambda: _get("ENABLE_SCHEDULER", "1") == "1")


settings = Settings()
