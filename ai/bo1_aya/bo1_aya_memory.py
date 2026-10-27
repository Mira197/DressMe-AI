"""Explicit persistent LangGraph SQLite checkpoint lifecycle for BO1."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID, uuid5

from ai.bo1_aya.bo1_aya_database import BO1_ROOT, DEFAULT_SQLITE_PATH
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


DEFAULT_MEMORY_PATH = BO1_ROOT / ".cache" / "bo1_aya_conversations.sqlite3"


def thread_id_for(principal: AuthenticatedUser, session_id: UUID) -> str:
    """Different users cannot share a session thread with the same session UUID."""
    if not isinstance(principal, AuthenticatedUser) or not isinstance(session_id, UUID):
        raise TypeError("trusted principal and UUID session_id are required")
    return f"bo1_aya:{uuid5(principal.user_id, str(session_id))}"


class BO1Memory:
    def __init__(self, path: Path = DEFAULT_MEMORY_PATH) -> None:
        resolved = Path(path).resolve()
        if (
            not resolved.is_relative_to(BO1_ROOT)
            or not resolved.name.startswith("bo1_aya_")
            or resolved.suffix != ".sqlite3"
            or resolved == DEFAULT_SQLITE_PATH.resolve()
        ):
            raise ValueError("BO1 checkpoint path must be a separate bo1_aya_*.sqlite3 file inside BO1")
        self.path = resolved
        self._manager: Any = None
        self._saver: Any = None

    def open(self) -> BO1Memory:
        if self._saver is not None:
            return self
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver
        except ImportError as error:
            raise RuntimeError("langgraph-checkpoint-sqlite is required for persistent BO1 memory") from error
        self.path.parent.mkdir(parents=True, exist_ok=True)
        manager = SqliteSaver.from_conn_string(str(self.path))
        self._saver = manager.__enter__()
        self._manager = manager
        return self

    @property
    def saver(self) -> Any:
        if self._saver is None:
            raise RuntimeError("BO1 memory is closed; call open()")
        return self._saver

    def close(self) -> None:
        if self._manager is not None:
            try:
                self._manager.__exit__(None, None, None)
            finally:
                self._manager = None
                self._saver = None

    def __enter__(self) -> BO1Memory:
        return self.open()

    def __exit__(self, *_: object) -> None:
        self.close()
