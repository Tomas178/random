"""The MCP front door (the brief's tests/test_mcp.py): `ask` over the same core, localhost only, no side effects.

* In process: the tool list, the structured `Answer`, and bad input coming back as an error result.
* Over Streamable HTTP: `mcp_server.py` runs as a subprocess on a free localhost port.
"""

from __future__ import annotations

import asyncio
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client

from assistant.core import Answer
from mcp_server import McpFrontDoor, main

PROJECT_ROOT = Path(__file__).resolve().parent.parent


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


def test_day_one_serves_ask_and_no_side_effect() -> None:
    names = tool_names(McpFrontDoor().server)
    assert names == {"ask"} and "report_doc_gap" not in names


def test_ask_returns_the_structured_answer_for_the_narrowest_role_by_default() -> None:
    result = call(McpFrontDoor().server, "ask", {"question": "How do I allocate a data set?"})
    assert not result.is_error
    data = result.structured_content
    assert set(data) == set(Answer.model_fields)
    assert (data["role"], data["stage"], data["refused"]) == ("zos_user", "agentic", False)
    assert data["answer"].startswith("[stub]")


@pytest.mark.parametrize(
    "arguments",
    [
        {"question": ""},
        {"question": "x" * 2001},
        {"question": "q", "role": "root"},
        {"question": "q", "stage": "turbo"},
    ],
)
def test_bad_input_comes_back_as_an_error_result(arguments: dict[str, Any]) -> None:
    assert call(McpFrontDoor().server, "ask", arguments).is_error


def test_the_server_refuses_to_bind_beyond_localhost() -> None:
    assert main(["--host", "0.0.0.0"]) == 2  # nosec B104 - asserting that this address is refused


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def http_server() -> Iterator[str]:
    port = free_port()
    process = subprocess.Popen(  # nosec B603 - our own server script, fixed arguments
        [sys.executable, "mcp_server.py", "--port", str(port)],
        cwd=PROJECT_ROOT,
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


def test_streamable_http_serves_ask_from_the_same_core(http_server: str) -> None:
    assert tool_names(http_server) == {"ask"}
    result = call(http_server, "ask", {"question": "Where is my job output?", "role": "developer_operator"})
    assert not result.is_error and result.structured_content["role"] == "developer_operator"
