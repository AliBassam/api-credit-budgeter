from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore


def default_config_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
        return base / "api-credit-budgeter" / "config.toml"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "api-credit-budgeter" / "config.toml"


def default_db_path() -> Path:
    return default_config_path().parent / "budgeter.db"


@dataclass
class ProviderConfig:
    name: str
    enabled: bool = True
    api_key_env: str | None = None
    monthly_cap: float | None = None
    alert_threshold_pct: float = 80.0
    options: dict[str, Any] = field(default_factory=dict)

    def api_key(self) -> str | None:
        if not self.api_key_env:
            return None
        return os.environ.get(self.api_key_env)


@dataclass
class Config:
    db_path: Path
    poll_interval_seconds: int = 3600
    telegram_bot_token_env: str = "TELEGRAM_BOT_TOKEN"
    telegram_chat_id_env: str = "TELEGRAM_CHAT_ID"
    alert_cooldown_hours: float = 12.0
    providers: list[ProviderConfig] = field(default_factory=list)

    def provider(self, name: str) -> ProviderConfig | None:
        for p in self.providers:
            if p.name == name:
                return p
        return None


def load_config(path: str | Path | None = None) -> Config:
    p = Path(path) if path else default_config_path()
    if not p.exists():
        raise FileNotFoundError(
            f"config not found at {p} — copy config.example.toml to that path"
        )
    with open(p, "rb") as f:
        raw = tomllib.load(f)
    cfg = Config(
        db_path=Path(raw.get("db_path", str(default_db_path()))).expanduser(),
        poll_interval_seconds=int(raw.get("poll_interval_seconds", 3600)),
        telegram_bot_token_env=raw.get("telegram_bot_token_env", "TELEGRAM_BOT_TOKEN"),
        telegram_chat_id_env=raw.get("telegram_chat_id_env", "TELEGRAM_CHAT_ID"),
        alert_cooldown_hours=float(raw.get("alert_cooldown_hours", 12.0)),
    )
    for entry in raw.get("providers", []):
        cfg.providers.append(
            ProviderConfig(
                name=entry["name"],
                enabled=entry.get("enabled", True),
                api_key_env=entry.get("api_key_env"),
                monthly_cap=entry.get("monthly_cap"),
                alert_threshold_pct=float(entry.get("alert_threshold_pct", 80.0)),
                options=entry.get("options", {}),
            )
        )
    return cfg
