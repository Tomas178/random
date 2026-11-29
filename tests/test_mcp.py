"""The MCP server (brief: tests/test_mcp.py): three tools, a validated trust boundary, Streamable HTTP.

* In process, against the walking-skeleton core: tool list, structured output, input validation.
* Over Streamable HTTP: `mcp_server.py` runs as a subprocess on a free localhost port.
* The brief's three `ask` cases (answerable, unanswerable, deeper role) against the real core:
  marked `api` and `integration`, so they run once `.env` has a key and the index is built.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from typing import Any

import pytest
from mcp.client import Client

from assistant.config import PROJECT_ROOT
from assistant.core import REFUSAL, Answer, Assistant
from mcp_server import McpFrontDoor, main

EXPECTED_TOOLS = {"ask", "search_docs", "lookup_message"}


def tool_names(target: Any) -> set[str]:
    async def go() -> set[str]:
        async with Client(target) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    return asyncio.run(go())


def call(target: Any, tool: str, arguments: dict[str, Any]) -> Any:
    async def go() -> Any:
        async with Client(target) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(go())


# In process ------------------------------------------------------------------------------
def test_exactly_three_tools_and_no_side_effect(stub_assistant: Assistant) -> None:
    names = tool_names(McpFrontDoor(stub_assistant).server)
    assert names == EXPECTED_TOOLS and "report_doc_gap" not in names


def test_ask_returns_the_structured_answer_and_defaults_to_the_narrowest_role(stub_assistant: Assistant) -> None:
    result = call(McpFrontDoor(stub_assistant).server, "ask", {"question": "How do I allocate a data set?"})
    assert not result.is_error
    data = result.structured_content
    assert set(data) == set(Answer.model_fields)
    assert data["role"] == "zos_user" and data["stage"] == stub_assistant.settings.default_stage


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("ask", {"question": ""}),
        ("ask", {"question": "x" * 2001}),
        ("ask", {"question": "q", "role": "root"}),
        ("ask", {"question": "q", "stage": "turbo"}),
        ("ask", {"question": "q", "thread_id": "not ok!"}),
        ("search_docs", {"query": "q", "k": 0}),
        ("search_docs", {"query": "q", "k": 21}),
        ("search_docs", {"query": "q", "manual": "../../etc/passwd"}),
        ("lookup_message", {"message_id": "ISRE-113!"}),
    ],
)
def test_bad_input_is_rejected_at_the_trust_boundary(
    stub_assistant: Assistant, tool: str, arguments: dict[str, Any]
) -> None:
    assert call(McpFrontDoor(stub_assistant).server, tool, arguments).is_error


def test_the_server_refuses_to_bind_beyond_localhost() -> None:
    assert main(["--host", "0.0.0.0"]) == 2  # nosec B104 - asserting that this address is refused


# Over Streamable HTTP --------------------------------------------------------------------
def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def serve(env: dict[str, str]) -> Iterator[str]:
    port = free_port()
    process = subprocess.Popen(  # nosec B603 - our own server script, fixed arguments
        [sys.executable, "mcp_server.py", "--port", str(port)],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    break
            if process.poll() is not None:
                pytest.fail(f"mcp_server.py exited with code {process.returncode}")
            time.sleep(0.2)
        else:
            pytest.fail("mcp_server.py did not start listening within 60 s")
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def stub_server() -> Iterator[str]:
    yield from serve({**os.environ, "ZOS_STUB": "1", "LANGFUSE_TRACING_ENABLED": "false"})


def test_streamable_http_serves_the_same_three_tools(stub_server: str) -> None:
    assert tool_names(stub_server) == EXPECTED_TOOLS
    result = call(stub_server, "ask", {"question": "Where is my job output?", "role": "developer_operator"})
    assert not result.is_error and result.structured_content["role"] == "developer_operator"


# The brief's three ask cases, against the real core ------------------------------------------
@pytest.fixture(scope="module")
def real_server() -> Iterator[str]:
    env = {key: value for key, value in os.environ.items() if key != "ZOS_STUB"}
    yield from serve(env)


@pytest.mark.api
@pytest.mark.integration
def test_an_answerable_question_is_answered_with_citations(real_server: str) -> None:
    data = call(
        real_server, "ask", {"question": "How do I allocate a new partitioned data set from TSO/E?"}
    ).structured_content
    assert not data["refused"] and data["citations"]


@pytest.mark.api
@pytest.mark.integration
def test_an_unanswerable_question_gets_the_exact_refusal(real_server: str) -> None:
    data = call(
        real_server, "ask", {"question": "How do I define a CICS transaction with CEDA DEFINE?"}
    ).structured_content
    assert data["refused"] and data["answer"] == REFUSAL and data["citations"] == []


@pytest.mark.api
@pytest.mark.integration
def test_a_question_only_a_deeper_role_can_answer_is_refused_for_the_narrow_role(real_server: str) -> None:
    question = "Which SMP/E command installs a SYSMOD into the target libraries?"
    data = call(real_server, "ask", {"question": question, "role": "zos_user"}).structured_content
    assert data["refused"] and data["answer"] == REFUSAL and data["citations"] == []
    if data["stage"] == "agentic":
        assert data["deeper_role"] == "system_programmer"
