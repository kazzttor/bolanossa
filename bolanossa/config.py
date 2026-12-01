"""Centralized configuration for Bola Nossa.

Values default to the historical behaviour (paths relative to the current
working directory). They can be overridden via environment variables or
a ``bolanossa.toml`` file in the working directory.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    import tomllib  # py>=3.11
except Exception:  # pragma: no cover - py3.10 fallback
    try:
        import tomli as tomllib  # type: ignore
    except Exception:
        tomllib = None  # type: ignore

_CONFIG: dict = {}
_CONFIG_PATH = Path(os.environ.get("BOLANOSSA_CONFIG", "bolanossa.toml"))
if _CONFIG_PATH.exists() and tomllib is not None:
    try:
        with _CONFIG_PATH.open("rb") as f:
            _CONFIG = tomllib.load(f)
    except Exception:
        _CONFIG = {}


def _get(section: str, key: str, default):
    env_key = f"BOLANOSSA_{section.upper()}_{key.upper()}"
    if env_key in os.environ:
        return os.environ[env_key]
    return _CONFIG.get(section, {}).get(key, default)


DB_FILE = str(_get("database", "file", "bolanossa.db"))
TEMPLATES_DIR = str(_get("paths", "templates", "./templates"))
SITE_OUTPUT_DIR = str(_get("paths", "site_output", "./bolanossa_site"))
DATA_OUTPUT_DIR = str(_get("paths", "data_output", "./dados"))
ASSETS_DIR = str(_get("paths", "assets", "./assets"))
FONTS_DIR = str(_get("paths", "fonts", "./fontes"))
SCHEMA_VERSION = "7.5.0"
