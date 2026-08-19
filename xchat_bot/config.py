from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SYSTEM_PROMPT = (
    "You are a helpful assistant chatting over X Chat. "
    "Keep replies concise. The user can send /imagine <prompt> to generate an image, "
    "or /reset to start a new conversation."
)


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing {name}. Copy .env.example to .env and fill it in.")
    return value


@dataclass(frozen=True)
class Settings:
    access_token: str
    bot_user_id: str
    pin: str
    signing_key_version: str
    fingerprint: str
    private_keys_b64: str
    xai_api_key: str
    xai_model: str
    imagine_model: str
    system_prompt: str
    history_limit: int
    poll_interval: float
    db_path: Path
    peer_user_ids: tuple[str, ...]
    bearer_token: str

    @classmethod
    def from_env(cls) -> Settings:
        pin = os.environ.get("CHAT_PIN", "").strip()
        blob = os.environ.get("CHAT_PRIVATE_KEYS_B64", "").strip()
        if not pin and not blob:
            raise SystemExit("Set CHAT_PRIVATE_KEYS_B64 (recommended) or CHAT_PIN in .env")
        peers = tuple(
            p.strip().lstrip("@")
            for p in os.environ.get("CHAT_PEER_USER_IDS", "").split(",")
            if p.strip()
        )
        return cls(
            access_token=_require("X_ACCESS_TOKEN"),
            bot_user_id=os.environ.get("CHAT_BOT_USER_ID", "").strip(),
            pin=pin,
            signing_key_version=os.environ.get("CHAT_SIGNING_KEY_VERSION", "").strip(),
            fingerprint=os.environ.get("CHAT_FINGERPRINT", "").strip(),
            private_keys_b64=blob,
            xai_api_key=_require("XAI_API_KEY"),
            xai_model=os.environ.get("XAI_MODEL", "grok-4.3").strip() or "grok-4.3",
            imagine_model=(
                os.environ.get("XAI_IMAGINE_MODEL", "grok-imagine-image-2.0").strip()
                or "grok-imagine-image-2.0"
            ),
            system_prompt=(
                os.environ.get("GROK_SYSTEM_PROMPT", "").strip() or DEFAULT_SYSTEM_PROMPT
            ),
            history_limit=max(2, int(os.environ.get("GROK_HISTORY_LIMIT", "20"))),
            poll_interval=float(os.environ.get("POLL_INTERVAL", "4")),
            db_path=Path(os.environ.get("DB_PATH", str(ROOT / "data" / "bot.sqlite"))),
            peer_user_ids=peers,
            bearer_token=(
                os.environ.get("X_BEARER_TOKEN", "").strip()
                or os.environ.get("X_APP_BEARER", "").strip()
            ),
        )
