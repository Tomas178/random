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

from assistant.core import (
    ROLE_TIERS,
    ROLES,
    STAGES,
    Answer,
    AnswerFn,
    AssistantError,
    InvalidRequestError,
    Role,
    Stage,
    answer,
    as_role,
    as_stage,
)

ROLE_MENU: dict[str, tuple[Role, str]] = {
    "1": ("zos_user", "New to z/OS"),
    "2": ("developer_operator", "Developer or operator"),
    "3": ("system_programmer", "System programmer"),
}


def describe_tiers(role: Role) -> str:
    tiers = sorted(ROLE_TIERS[role])
    return f"Tier {tiers[0]}" if len(tiers) == 1 else f"Tiers {tiers[0]}-{tiers[-1]}"


def new_thread_id() -> str:
    return f"cli-{uuid.uuid4().hex[:12]}"


class ConsoleApp:
    """A small REPL: a role picker, slash commands, and each answer with its sources."""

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
        ask: AnswerFn = answer,
        *,
        role: Role | None = None,
        stage: Stage = "agentic",
        input_fn: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
        thread_ids: Callable[[], str] = new_thread_id,
    ) -> None:
        self.ask = ask
        self.role = role
        self.stage = stage
        self.input = input_fn
        self.output = output
        self.thread_ids = thread_ids
        self.thread_id = thread_ids()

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
            try:
                self.role = self.parse_role(value) if value else self.choose_role()
            except InvalidRequestError as exc:
                self.output(str(exc))
            else:
                self.output(f"Role: {self.role} ({describe_tiers(self.role)}), from your next question.")
        elif command == "/stage":
            try:
                self.stage = as_stage(value)
            except InvalidRequestError:
                self.output(f"Stages: {', '.join(STAGES)}")
            else:
                self.output(f"Stage: {self.stage}")
        elif command == "/new":
            self.thread_id = self.thread_ids()
            self.output("New conversation.")
        else:
            self.output(f"Unknown command {command}. Type /help.")
        return True

    def ask_question(self, question: str) -> Answer | None:
        role = self.role or self.choose_role()
        self.role = role
        try:
            result = self.ask(question, thread_id=self.thread_id, stage=self.stage, role=role)
        except AssistantError as exc:
            self.output(f"Sorry: {exc}")
            return None
        self.output(self.render(result))
        return result

    def choose_role(self) -> Role:
        self.output("Who are you?")
        for key, (role, label) in ROLE_MENU.items():
            self.output(f"  {key}. {label} ({describe_tiers(role)})")
        while True:
            try:
                choice = self.input("Choose 1-3 [1]: ").strip() or "1"
            except (EOFError, KeyboardInterrupt):
                return "zos_user"
            try:
                return self.parse_role(choice)
            except InvalidRequestError as exc:
                self.output(str(exc))

    @staticmethod
    def parse_role(value: str) -> Role:
        """A menu number or a role name."""
        if value in ROLE_MENU:
            return ROLE_MENU[value][0]
        return as_role(value)

    @staticmethod
    def render(result: Answer) -> str:
        lines = ["", result.answer]
        if result.citations:
            lines += ["", "Sources:"]
            for number, citation in enumerate(result.citations, start=1):
                lines.append(f"  [{number}] {citation.document} p.{citation.page} - {citation.section}")
        if result.trace_id:
            lines += ["", f"(trace {result.trace_id})"]
        return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask the z/OS documentation assistant from the console.")
    parser.add_argument("--role", choices=ROLES, help="skip the role picker")
    parser.add_argument("--stage", choices=STAGES, default="agentic")
    parser.add_argument("--question", help="ask one question and exit")
    args = parser.parse_args(argv)
    app = ConsoleApp(role=as_role(args.role) if args.role else None, stage=as_stage(args.stage))
    if args.question:
        app.role = app.role or "zos_user"
        return 0 if app.ask_question(args.question) is not None else 1
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
