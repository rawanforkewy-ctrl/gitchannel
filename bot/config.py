"""Configuration, read once from environment variables."""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path


def _ids(raw: str) -> frozenset[int]:
    out = set()
    for chunk in raw.replace(" ", "").split(","):
        if chunk.lstrip("-").isdigit():
            out.add(int(chunk))
    return frozenset(out)


def _int_or_none(raw: str | None) -> int | None:
    raw = (raw or "").strip()
    return int(raw) if raw.lstrip("-").isdigit() else None


@dataclass(frozen=True, slots=True)
class Config:
    bot_token: str
    owner_ids: frozenset[int]
    channel_id: int | None
    db_path: Path
    seed_path: Path
    log_level: str
    # Webhook (empty base URL -> long polling)
    webhook_base: str
    webhook_path: str
    webhook_secret: str
    port: int
    custom_emoji_set: str = "MonochromeEmoji"

    @property
    def use_webhook(self) -> bool:
        return bool(self.webhook_base)

    @classmethod
    def load(cls) -> "Config":
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise SystemExit("TELEGRAM_BOT_TOKEN is not set.")
        owners = _ids(os.environ.get("OWNER_ID", ""))
        if not owners:
            raise SystemExit("OWNER_ID is not set (comma-separated numeric Telegram ids).")

        # Railway sets RAILWAY_VOLUME_MOUNT_PATH when a volume is attached.
        data_dir = Path(
            os.environ.get("DATA_DIR")
            or os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
            or "data"
        )
        data_dir.mkdir(parents=True, exist_ok=True)

        # Railway sets RAILWAY_PUBLIC_DOMAIN once a public domain is generated.
        base = os.environ.get("WEBHOOK_BASE_URL", "").strip().rstrip("/")
        if not base and os.environ.get("RAILWAY_PUBLIC_DOMAIN"):
            domain = os.environ["RAILWAY_PUBLIC_DOMAIN"].strip().rstrip("/")
            base = domain if domain.startswith(("http://", "https://")) else "https://" + domain
        if os.environ.get("USE_POLLING", "").lower() in ("1", "true", "yes"):
            base = ""

        # The secret must be stable across restarts, so derive a default from
        # the token instead of generating a random one each boot.
        secret = os.environ.get("WEBHOOK_SECRET", "").strip()
        if not secret:
            secret = hashlib.sha256(("wh:" + token).encode()).hexdigest()[:48]

        return cls(
            bot_token=token,
            owner_ids=owners,
            channel_id=_int_or_none(os.environ.get("ALLOWED_CHAT_ID")),
            db_path=data_dir / "bot.db",
            seed_path=Path(os.environ.get("SEED_PATH", "seed/seed.json")),
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
            webhook_base=base,
            webhook_path="/tg/" + secret[:24],
            webhook_secret=secret,
            port=int(os.environ.get("PORT", "8080")),
            custom_emoji_set=os.environ.get("CUSTOM_EMOJI_SET", "MonochromeEmoji").strip() or "MonochromeEmoji",
        )
