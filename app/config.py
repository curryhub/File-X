import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    storage_dir: Path
    host: str
    port: int
    default_expire_seconds: int
    cleanup_interval_seconds: int
    max_upload_size: int
    session_expire_seconds: int


def _int_env(env: Mapping[str, str], key: str, default: int, *, minimum: int, maximum: int | None = None) -> int:
    raw = env.get(key)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{key} must be an integer, got {raw!r}") from None
    if value < minimum or (maximum is not None and value > maximum):
        bound = f">= {minimum}" if maximum is None else f"in [{minimum}, {maximum}]"
        raise ValueError(f"{key} must be {bound}, got {value}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    data_dir = Path(env.get("DATA_DIR") or "./data")
    storage_raw = env.get("STORAGE_DIR")
    storage_dir = Path(storage_raw) if storage_raw else data_dir / "files"
    host = env.get("HOST") or "127.0.0.1"
    port = _int_env(env, "PORT", 8000, minimum=1, maximum=65535)
    default_expire_seconds = _int_env(env, "DEFAULT_EXPIRE_SECONDS", 0, minimum=0)
    cleanup_interval_seconds = _int_env(env, "CLEANUP_INTERVAL_SECONDS", 300, minimum=1)
    max_upload_size = _int_env(env, "MAX_UPLOAD_SIZE", 1073741824, minimum=1)
    session_expire_seconds = _int_env(env, "SESSION_EXPIRE_SECONDS", 604800, minimum=1)

    data_dir.mkdir(parents=True, exist_ok=True)
    storage_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        data_dir=data_dir,
        storage_dir=storage_dir,
        host=host,
        port=port,
        default_expire_seconds=default_expire_seconds,
        cleanup_interval_seconds=cleanup_interval_seconds,
        max_upload_size=max_upload_size,
        session_expire_seconds=session_expire_seconds,
    )
