"""Load BO1 server configuration from the repository-root .env without exposing secrets."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values


REPOSITORY_ENV = Path(__file__).resolve().parents[2] / ".env"
GROQ_KEY_NAMES = frozenset({"GROQ_API_KEY", "BO1_GROQ_API_KEY"})


def load_bo1_root_env(path: Path = REPOSITORY_ENV) -> bool:
    """Load a root .env once; existing process variables and key-alias priority win.

    The path argument is for isolated BO1 tests. No values or file contents are logged.
    """
    if not path.is_file():
        return False
    explicit_groq_key = any(name in os.environ for name in GROQ_KEY_NAMES)
    for name, value in dotenv_values(path, interpolate=False).items():
        if value is None or (explicit_groq_key and name in GROQ_KEY_NAMES):
            continue
        os.environ.setdefault(name, value)
    return True
