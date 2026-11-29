"""The console front door: the role picker, the slash commands, and answers from the core."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from assistant.core import Answer, InvalidRequestError, Role, Stage, answer
from cli import ConsoleApp, main


class Script:
    """Feeds scripted lines to the app and records what it prints; the end of the script is end of input."""

    def __init__(self, *lines: str) -> None:
        self._lines: Iterator[str] = iter(lines)
        self.printed: list[str] = []

    def input(self, prompt: str) -> str:
        try:
            return next(self._lines)
        except StopIteration:
            raise EOFError from None

    def output(self, text: str) -> None:
        self.printed.append(text)

    @property
    def text(self) -> str:
        return "\n".join(self.printed)


class RecordingAsk:
    """The real stub core, recording what the console sent it."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str | None, Stage, Role]] = []

    def __call__(
        self, question: str, thread_id: str | None = None, stage: Stage = "agentic", role: Role = "zos_user"
    ) -> Answer:
        self.calls.append((question, thread_id, stage, role))
        return answer(question, thread_id=thread_id, stage=stage, role=role)


def console(script: Script, ask=answer, **kwargs) -> ConsoleApp:
    threads = iter(["t-1", "t-2", "t-3"])
    return ConsoleApp(ask, input_fn=script.input, output=script.output, thread_ids=lambda: next(threads), **kwargs)


def test_the_picker_sets_the_role_and_a_question_reaches_the_core() -> None:
    script, ask = Script("2", "How do I allocate a data set?", "/quit"), RecordingAsk()
    assert console(script, ask).run() == 0
    assert ask.calls == [("How do I allocate a data set?", "t-1", "agentic", "developer_operator")]
    assert "[stub]" in script.text


def test_slash_commands_change_the_role_the_stage_and_the_conversation() -> None:
    script = Script("/role 3", "/stage baseline", "/new", "q", "/stage turbo", "/role root", "/bogus", "/quit")
    ask = RecordingAsk()
    console(script, ask, role="zos_user").run()
    assert ask.calls == [("q", "t-2", "baseline", "system_programmer")]
    assert "Stages: baseline, hybrid, rerank, query_translation, agentic" in script.text
    assert "Unknown role 'root'" in script.text and "Unknown command /bogus" in script.text


def test_end_of_input_leaves_cleanly() -> None:
    assert console(Script(), role="zos_user").run() == 0


def test_an_error_from_the_core_is_shown_not_raised() -> None:
    def refuse_to_run(
        question: str, thread_id: str | None = None, stage: Stage = "agentic", role: Role = "zos_user"
    ) -> Answer:
        raise InvalidRequestError("The question is longer than 2000 characters.")

    script = Script()
    assert console(script, refuse_to_run, role="zos_user").ask_question("x") is None
    assert "Sorry: The question is longer than 2000 characters." in script.text


def test_one_shot_mode_prints_the_answer(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--question", "Where is my job output?", "--role", "developer_operator", "--stage", "baseline"]) == 0
    printed = capsys.readouterr().out
    assert "[stub]" in printed and "developer_operator" in printed and "baseline" in printed
