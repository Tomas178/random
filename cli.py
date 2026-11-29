"""`python cli.py`: the console front door. It calls the same `answer()` as the MCP server.

python cli.py                                   # pick a role, then ask questions
python cli.py --role developer_operator
python cli.py --question "How do I allocate a new partitioned data set from TSO/E?"
"""

from __future__ import annotations

import argparse
import sys
import uuid
from collections.abc import Callable

from assistant.config import Settings
from assistant.core import ROLE_TIERS, ROLES, STAGES, Answer, Assistant, AssistantError, answer
from assistant.corpus.manifest import Corpus, CorpusError
from assistant.observability.tracing import entrypoint

ROLE_MENU = {
    "1": ("zos_user", "New to z/OS"),
    "2": ("developer_operator", "Developer or operator"),
    "3": ("system_programmer", "System programmer"),
}


def _tiers(role: str) -> str:
    tiers = sorted(ROLE_TIERS[role])  # type: ignore[index]
    return f"Tier {tiers[0]}" if len(tiers) == 1 else f"Tiers {tiers[0]}-{tiers[-1]}"


class ConsoleApp:
    """A small REPL: role picker, slash commands, answers with their sources."""

    HELP = (
        "Commands:\n"
        "  /role [1|2|3|name]  change your role; it applies from your next question\n"
        "  /stage [name]       change the stage (" + ", ".join(STAGES) + ")\n"
        "  /new                start a new conversation\n"
        "  /help               show this help\n"
        "  /quit               leave"
    )

    def __init__(
        self,
        settings: Settings,
        ask: Callable[..., Answer] = answer,
        *,
        role: str | None = None,
        stage: str | None = None,
        input_fn: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ) -> None:
        self.settings = settings
        self.ask = ask
        self.role = role
        self.stage = stage or settings.default_stage
        self.input = input_fn
        self.output = output
        self.thread_id = self.new_thread_id()
        self._corpus: Corpus | None = None

    @staticmethod
    def new_thread_id() -> str:
        return f"cli-{uuid.uuid4().hex[:12]}"

    @property
    def corpus(self) -> Corpus:
        if self._corpus is None:
            self._corpus = Corpus.load(self.settings.data_dir)
        return self._corpus

    # The loop ----------------------------------------------------------------------------
    def run(self) -> int:
        self.output("z/OS documentation assistant (z/OS 2.5 manuals). Type /help for commands.")
        if self.role is None:
            self.role = self.choose_role()
        while True:
            try:
                line = self.input(f"\n[{self.role} | {self.stage}] > ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                return 0
            if not self.handle(line):
                return 0

    def handle(self, line: str) -> bool:
        """Run one line of input. Returns False when the user quits."""
        line = line.strip()
        if not line:
            return True
        if line.startswith("/"):
            command, _, value = line.partition(" ")
            return self.command(command.lower(), value.strip())
        self.ask_question(line)
        return True

    def command(self, command: str, value: str) -> bool:
        if command in ("/quit", "/exit"):
            return False
        if command == "/help":
            self.output(self.HELP)
        elif command == "/role":
            self.role = self.parse_role(value) if value else self.choose_role()
            self.output(f"Role: {self.role} ({_tiers(self.role)}), from your next question.")
        elif command == "/stage":
            if value in STAGES:
                self.stage = value
                self.output(f"Stage: {self.stage}")
            else:
                self.output(f"Stages: {', '.join(STAGES)}")
        elif command == "/new":
            self.thread_id = self.new_thread_id()
            self.output("New conversation.")
        else:
            self.output(f"Unknown command {command}. Type /help.")
        return True

    def ask_question(self, question: str) -> Answer | None:
        if self.role is None:  # one-shot mode or a caller that skipped the picker
            self.role = self.choose_role()
        try:
            with entrypoint("cli"):
                result = self.ask(
                    question, thread_id=self.thread_id, stage=self.stage, role=self.role, approve=self.approve
                )
        except AssistantError as exc:
            self.output(f"Sorry: {exc}")
            return None
        self.output(self.render(result))
        if result.refused and result.deeper_role:
            self.offer_role_switch(result.deeper_role)
        return result

    # Interaction -------------------------------------------------------------------------
    def choose_role(self) -> str:
        self.output("Who are you?")
        for key, (role, label) in ROLE_MENU.items():
            self.output(f"  {key}. {label} ({_tiers(role)})")
        while True:
            try:
                choice = self.input("Choose 1-3 [1]: ").strip() or "1"
            except (EOFError, KeyboardInterrupt):
                return "zos_user"
            try:
                return self.parse_role(choice)
            except ValueError as exc:
                self.output(str(exc))

    @staticmethod
    def parse_role(value: str) -> str:
        if value in ROLE_MENU:
            return ROLE_MENU[value][0]
        if value in ROLES:
            return value
        raise ValueError(f"Unknown role {value!r}: choose 1, 2, 3 or one of {', '.join(ROLES)}.")

    def approve(self, payload: dict) -> bool:
        """The human in the loop: asked before any side effect (report_doc_gap, day 4)."""
        self.output(f"\nThe assistant wants to {payload.get('action', 'run a tool')}:")
        for key, value in payload.items():
            if key != "action":
                self.output(f"  {key}: {value}")
        try:
            return self.input("Approve? [y/N] ").strip().lower() in ("y", "yes")
        except (EOFError, KeyboardInterrupt):
            return False

    def offer_role_switch(self, deeper_role: str) -> None:
        try:
            reply = self.input(f"The {deeper_role} documentation may cover this. Switch role? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            return
        if reply.strip().lower() in ("y", "yes"):
            self.role = deeper_role
            self.output(f"Role: {self.role}. Ask again to search its manuals.")

    def render(self, result: Answer) -> str:
        lines = ["", result.answer]
        if result.citations:
            lines += ["", "Sources:"]
            for number, citation in enumerate(result.citations, start=1):
                lines.append(f"  [{number}] {self.describe(citation.document, citation.page)} - {citation.section}")
        if result.trace_id:
            lines += ["", f"(trace {result.trace_id})"]
        return "\n".join(lines)

    def describe(self, document: str, page: int) -> str:
        """`ieab600_v2r5.pdf p.188 (printed 154, Tier 1)`: the printed page is what the manual's own index uses."""
        extra = self.corpus.extra_document(document)
        if extra is not None:
            return f"{extra.title} ({document}, Tier {extra.tier})"
        try:
            manual = self.corpus.get(document)
            printed = self.corpus.structure(manual).labels.printed(page)
            return f"{manual.title} ({document}) p.{page} (printed {printed}, Tier {manual.tier})"
        except (CorpusError, ValueError, OSError):
            return f"{document} p.{page}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask the z/OS documentation assistant from the console.")
    parser.add_argument("--role", choices=ROLES, help="skip the role picker")
    parser.add_argument("--stage", choices=STAGES, help="default: ZOS_DEFAULT_STAGE (baseline)")
    parser.add_argument("--question", help="ask one question and exit")
    args = parser.parse_args(argv)
    settings = Settings.load()
    app = ConsoleApp(settings, role=args.role, stage=args.stage)
    try:
        if args.question:
            app.role = app.role or "zos_user"
            return 0 if app.ask_question(args.question) is not None else 1
        return app.run()
    finally:
        Assistant.flush_default()  # send buffered traces before the process exits


if __name__ == "__main__":
    sys.exit(main())
