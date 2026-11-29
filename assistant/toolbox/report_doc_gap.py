"""`report_doc_gap`: the one side effect. It appends an unanswered question to doc_gaps.jsonl, only
after the console user approves at the graph's interrupt; it is never registered on MCP.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from assistant.core import Role


class ReportDocGapTool:
    """The side effect: appends an unanswered question to doc_gaps.jsonl for the documentation team.

    Only the agent calls it, and only after the console user approves at the graph's
    `interrupt`. It is never registered on the MCP server.
    """

    name = "report_doc_gap"

    def __init__(self, path: Path, zos_release: str = "2.5") -> None:
        self.path = path
        self.zos_release = zos_release

    def run(self, question: str, role: Role, thread_id: str | None = None) -> dict[str, Any]:
        entry = {
            "reported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "question": question,
            "role": role,
            "thread_id": thread_id,
            "zos_release": self.zos_release,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
        return entry
