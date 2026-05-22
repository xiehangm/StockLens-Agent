from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    candidates = []
    cwd = Path.cwd()
    candidates.append(cwd / ".env")
    candidates.append(cwd.parent / ".env")
    for parent in cwd.parents:
        candidates.append(parent / ".env")

    seen: set[Path] = set()
    for path in candidates:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _get_list(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_env: str
    app_name: str
    database_url: str
    redis_url: str
    llm_provider: str
    aliyun_api_key: str
    aliyun_base_url: str
    aliyun_model: str
    market_provider: str
    alpha_vantage_api_key: str
    cors_origins: list[str]
    sse_heartbeat_seconds: int


def get_settings() -> Settings:
    _load_dotenv()
    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_name=os.getenv("APP_NAME", "Stock Analysis Agent"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/stock_agent.db"),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        llm_provider=os.getenv("LLM_PROVIDER", "aliyun"),
        aliyun_api_key=os.getenv("ALIYUN_API_KEY", ""),
        aliyun_base_url=os.getenv(
            "ALIYUN_BASE_URL",
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
        ).rstrip("/"),
        aliyun_model=os.getenv("ALIYUN_MODEL", "qwen-plus"),
        market_provider=os.getenv("MARKET_PROVIDER", "alpha_vantage"),
        alpha_vantage_api_key=os.getenv("ALPHA_VANTAGE_API_KEY", ""),
        cors_origins=_get_list(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ),
        sse_heartbeat_seconds=_get_int("SSE_HEARTBEAT_SECONDS", 15),
    )

