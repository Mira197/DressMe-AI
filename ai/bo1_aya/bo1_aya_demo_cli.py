"""Explicitly gated, isolated PowerShell-friendly BO1 live demonstration."""

from __future__ import annotations

import os
import shlex
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import UUID, NAMESPACE_URL, uuid5

from ai.bo1_aya.bo1_aya_agent_runner import BO1AgentRunner
from ai.bo1_aya.bo1_aya_config import BO1Settings
from ai.bo1_aya.bo1_aya_confirmation_contracts import ConfirmationState, Decision
from ai.bo1_aya.bo1_aya_contracts import AgentRequest
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_garment_repository import GarmentRepository
from ai.bo1_aya.bo1_aya_memory import thread_id_for
from ai.bo1_aya.bo1_aya_demo_multimodal import BO1DemoMultimodal
from ai.bo1_aya.bo1_aya_vector_repository import BO1VectorRepository
from ai.bo1_aya.bo1_aya_vector_repository import AuthenticatedUser


DEMO_ROOT = BO1_ROOT / ".cache" / "bo1_aya_demo"
DEMO_BUSINESS_PATH = DEMO_ROOT / "bo1_aya_demo_business.sqlite3"
DEMO_MEMORY_PATH = DEMO_ROOT / "bo1_aya_demo_memory.sqlite3"
DEMO_QDRANT_PATH = DEMO_ROOT / "bo1_aya_qdrant_data"
DEMO_IMAGE_ROOT = DEMO_ROOT / "bo1_aya_images"
DEMO_PRINCIPAL_ID = uuid5(NAMESPACE_URL, "dressme-ai/bo1-aya/isolated-demo-principal")
DEMO_SESSION_ID = uuid5(DEMO_PRINCIPAL_ID, "persistent-demo-session")
DEMO_MODEL = "openai/gpt-oss-120b"

HELP = (
    "Commands: /help, /exit, /session, /seed-demo, /add-image <path>, "
    "/confirm-image <category> [color] [style] [season], /discard-image, "
    "/search-image <path> [top_k], /search-text <query>, /similar <garment_id> [top_k], "
    "/approve <confirmation_id>, /reject <confirmation_id>, /cancel <confirmation_id>. "
    "The three seeded garments are synthetic metadata only (not CLIP-indexed). "
    "Use a dedicated confirmation command, never a plain 'yes'."
)


class BO1DemoCLI:
    """Owns one BO1 runner; the fixed demo principal is valid only behind the demo gate."""

    def __init__(self, *, llm: Any = None, debug: bool = False, analyzer: Any = None) -> None:
        if os.environ.get("BO1_ENABLE_LIVE_DEMO") != "1":
            raise RuntimeError("Set BO1_ENABLE_LIVE_DEMO=1 to enable the isolated BO1 live demo")
        if os.environ.get("BO1_GROQ_MODEL") != DEMO_MODEL:
            raise RuntimeError(f"Set BO1_GROQ_MODEL={DEMO_MODEL} for the BO1 live demo")
        if not (os.environ.get("GROQ_API_KEY") or os.environ.get("BO1_GROQ_API_KEY")):
            raise RuntimeError("Set a renewed GROQ_API_KEY or BO1_GROQ_API_KEY in this process")
        if not DEMO_IMAGE_ROOT.resolve().is_relative_to(DEMO_ROOT.resolve()):
            raise ValueError("demo images must remain inside the isolated demo directory")
        settings = BO1Settings.model_validate({
            "BO1_QDRANT_MODE": "local", "BO1_QDRANT_LOCAL_PATH": DEMO_QDRANT_PATH,
            "BO1_GROQ_MODEL": DEMO_MODEL,
        })
        self.principal = AuthenticatedUser(DEMO_PRINCIPAL_ID)
        self.session_id = DEMO_SESSION_ID
        self.runner = BO1AgentRunner(
            self.principal, settings=settings, database_path=DEMO_BUSINESS_PATH,
            memory_path=DEMO_MEMORY_PATH, llm=llm, image_resolver=self._resolve_demo_image_ref,
        )
        self.debug = debug
        self._analyzer = analyzer
        self.multimodal: BO1DemoMultimodal | None = None
        self.pending_id: UUID | None = None

    @staticmethod
    def _resolve_demo_image_ref(image_ref: str) -> Path:
        """LLM tools accept only a basename from the isolated demo image directory."""
        if not image_ref or Path(image_ref).name != image_ref or any(char in image_ref for char in ("/", "\\", ":")):
            raise PermissionError("Only an isolated demo image filename is an authorized image reference")
        path = (DEMO_IMAGE_ROOT / image_ref).resolve()
        if not path.is_relative_to(DEMO_IMAGE_ROOT.resolve()) or not path.is_file():
            raise PermissionError("Demo image reference is unavailable")
        from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer
        BO1VisualAnalyzer._validate_image(path)
        return path

    def open(self) -> BO1DemoCLI:
        try:
            self.runner.open()
            self.multimodal = BO1DemoMultimodal(
                self.principal, DEMO_IMAGE_ROOT, GarmentRepository(self.runner.database),
                BO1VectorRepository(self.runner.qdrant), analyzer=self._analyzer,
            )
            self.pending_id = self._load_pending_id()
        except Exception:
            self.runner.close()
            raise
        return self

    def _load_pending_id(self) -> UUID | None:
        graph = self.runner._graph
        if graph is None:
            return None
        snapshot = graph.get_state({"configurable": {"thread_id": thread_id_for(self.principal, self.session_id)}})
        if "confirm" not in snapshot.next:
            return None
        for task in snapshot.tasks:
            for interrupted in task.interrupts:
                value = interrupted.value
                if isinstance(value, dict) and isinstance(value.get("confirmation_id"), str):
                    confirmation_id = UUID(value["confirmation_id"])
                    self.runner.confirmations.get(
                        self.principal, confirmation_id,
                        thread_id=thread_id_for(self.principal, self.session_id), session_id=self.session_id,
                    )
                    return confirmation_id
        raise RuntimeError("pending LangGraph confirmation has no matching identifier")

    def _pending_instructions(self) -> str:
        """Describe the interrupted challenge without changing its trusted state."""
        confirmation_id = self.pending_id
        if confirmation_id is None:
            return "No confirmation is pending."
        record = self.runner.confirmations.get(
            self.principal, confirmation_id,
            thread_id=thread_id_for(self.principal, self.session_id), session_id=self.session_id,
        )
        if record.status is ConfirmationState.PENDING and datetime.now(timezone.utc) >= record.expires_at:
            return (f"Confirmation {confirmation_id} has expired; no garment was deleted. "
                    f"Use /reject {confirmation_id} or /cancel {confirmation_id} to close it before another message.")
        if record.status is not ConfirmationState.PENDING:
            return (f"Confirmation {confirmation_id} is {record.status.value}; no new chat message is accepted "
                    "while its interrupted session remains unresolved. The CLI cannot approve it again.")
        self.runner.confirmations.require_active(
            self.principal, confirmation_id,
            thread_id=thread_id_for(self.principal, self.session_id), session_id=self.session_id,
            request_id=record.request_id, garment_id=record.garment_id,
        )
        return (
            f"Confirmation {record.status.value}: {confirmation_id}. No new chat message is accepted until it is resolved. "
            f"Use /approve {confirmation_id}, /reject {confirmation_id}, or /cancel {confirmation_id}. "
            "Writing 'Je confirme la suppression' in chat cannot approve it."
        )

    def process_line(self, line: str, output: Callable[[str], None] = print) -> bool:
        """Process a single command or user turn; return False only for /exit."""
        message = line.strip()
        if not message:
            return True
        if message == "/exit":
            output("Closing the BO1 demo.")
            return False
        if message == "/help":
            output(HELP)
            return True
        if message == "/session":
            output(f"Demo session: {self.session_id}")
            if self.pending_id:
                output(self._pending_instructions())
            return True
        if message == "/seed-demo":
            garments = GarmentRepository(self.runner.database)
            garments.seed_demo_metadata(self.principal)
            visible = garments.list_garments(self.principal)
            output(f"Demo seed checked: {len(visible)} synthetic metadata-only garments visible. Examples: black jacket, white shirt, blue trousers. No CLIP vectors were created.")
            return True
        if message.startswith(("/add-image", "/confirm-image", "/discard-image", "/search-image", "/search-text", "/similar")):
            if self.pending_id is not None:
                output(self._pending_instructions())
                return True
            if self.multimodal is None:
                raise RuntimeError("demo image workflow is closed")
            parts = [part.strip('"') for part in shlex.split(message, posix=False)]
            command = parts[0]
            if command == "/add-image":
                if len(parts) != 2:
                    output("Usage: /add-image <path inside demo image directory>")
                    return True
                staged = self.multimodal.stage(parts[1])
                matches = ", ".join(f"{item.category}={item.score:.3f}" for item in staged.analysis.category_matches)
                output(f"CLIP suggestion only (cosine scores, not probabilities): {matches}. "
                       f"Predicted category: {staged.analysis.predicted_category or 'uncertain'}; "
                       f"ambiguous={staged.analysis.ambiguous}. No garment saved yet. "
                       "Use /confirm-image <category> [color] [style] [season] or /discard-image; use - for unknown attributes.")
                return True
            if command == "/discard-image":
                self.multimodal.pending = None
                output("Image suggestion discarded; nothing was saved.")
                return True
            if command == "/confirm-image":
                if not 2 <= len(parts) <= 5:
                    output("Usage: /confirm-image <category> [color] [style] [season]; use - for unknown.")
                    return True
                values = [None if value == "-" else value for value in parts[1:]]
                values += [None] * (4 - len(values))
                if values[0] is None:
                    raise ValueError("A reviewed category is required")
                item = self.multimodal.save(*values)
                output(f"Reviewed garment {item.metadata.garment_id}: SQLite/Qdrant status={item.indexing_status.value}. "
                       "If indexing failed, re-run /add-image and /confirm-image with the same attributes to retry.")
                return True
            if command == "/search-image":
                if len(parts) not in {2, 3}:
                    output("Usage: /search-image <path> [top_k]")
                    return True
                hits = self.multimodal.search_image(parts[1], top_k=int(parts[2]) if len(parts) == 3 else 5)
            elif command == "/search-text":
                if len(parts) < 2:
                    output("Usage: /search-text <description>")
                    return True
                hits = self.multimodal.search_text(" ".join(parts[1:]))
            elif command == "/similar":
                if len(parts) not in {2, 3}:
                    output("Usage: /similar <garment_id> [top_k]")
                    return True
                hits = self.multimodal.similar(UUID(parts[1]), top_k=int(parts[2]) if len(parts) == 3 else 5)
            else:
                output("Unknown command. Use /help.")
                return True
            output(f"{len(hits)} current owned result(s); CLIP cosine scores, not probabilities:")
            for hit in hits:
                output(f"{hit.garment_id} {hit.metadata.category} score={hit.score:.4f}")
            return True
        parts = message.split()
        if parts[0] in {"/approve", "/reject", "/cancel"}:
            if len(parts) != 2 or self.pending_id is None:
                output("A pending confirmation ID is required; use /session to inspect it.")
                return True
            try:
                confirmation_id = UUID(parts[1])
            except ValueError:
                output("Invalid confirmation ID.")
                return True
            if confirmation_id != self.pending_id:
                output("Confirmation ID does not match the pending demo session.")
                return True
            decision = {"/approve": Decision.APPROVE, "/reject": Decision.REJECT, "/cancel": Decision.CANCEL}[parts[0]]
            outcome = self.runner.resume_confirmation(
                self.principal, confirmation_id, session_id=self.session_id, decision=decision,
            )
            self.pending_id = None
            output(f"{outcome.status.value}: {outcome.message}")
            if outcome.status in {ConfirmationState.REJECTED, ConfirmationState.EXPIRED}:
                output("No garment was deleted. This challenge is closed; you may continue the conversation.")
            return True
        if message.startswith("/"):
            output("Unknown command. Use /help.")
            return True
        if self.pending_id is not None:
            output(self._pending_instructions())
            return True
        response = self.runner.submit(AgentRequest(
            user_id=self.principal.user_id, session_id=self.session_id, message=message,
        ))
        active = None
        if response.confirmation is not None:
            active = self.runner.confirmations.require_active(
                self.principal, response.confirmation.confirmation_id,
                thread_id=thread_id_for(self.principal, self.session_id), session_id=self.session_id,
                request_id=response.request_id, garment_id=response.confirmation.garment_id,
            )
        output(response.message)
        if self.debug:
            snapshot = self.runner._graph.get_state({
                "configurable": {"thread_id": thread_id_for(self.principal, self.session_id)},
            })
            names = snapshot.values.get("action_log", [])
            output("Executed tools: " + (", ".join(names) if names else "none"))
        if active is not None:
            self.pending_id = active.confirmation_id
            output(
                f"Confirmation required: {active.confirmation_id} for {active.operation_type} "
                f"on garment {active.garment_id}; expires {active.expires_at.isoformat()}. "
                f"Use /approve {active.confirmation_id}, /reject {active.confirmation_id}, "
                f"or /cancel {active.confirmation_id}."
            )
        return True

    def run(self, *, input_fn: Callable[[str], str] = input, output: Callable[[str], None] = print) -> None:
        with self:
            output("BO1 isolated live demo. Type /help for commands or /exit to quit.")
            if self.pending_id:
                output(self._pending_instructions())
            while True:
                try:
                    line = input_fn("BO1> ")
                except (EOFError, KeyboardInterrupt):
                    output("Closing the BO1 demo.")
                    break
                try:
                    if not self.process_line(line, output):
                        break
                except Exception as error:
                    # Never print provider exception text: SDK errors can contain request details.
                    output(f"BO1 error: {type(error).__name__}. State unchanged unless a confirmation outcome was shown.")

    def close(self) -> None:
        self.multimodal = None
        self.runner.close()

    def __enter__(self) -> BO1DemoCLI:
        return self.open()

    def __exit__(self, *_: object) -> None:
        self.close()


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Isolated BO1 live demo")
    parser.add_argument("--debug", action="store_true", help="show names of executed BO1 tools")
    options = parser.parse_args()
    try:
        BO1DemoCLI(debug=options.debug).run()
    except Exception as error:
        print(f"BO1 demo unavailable: {type(error).__name__}. Check BO1_ENABLE_LIVE_DEMO, BO1_GROQ_MODEL and the Groq key environment variable.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
