"""`python mcp_server.py`: the MCP front door, Streamable HTTP at http://127.0.0.1:8000/mcp.

A thin adapter over the core: `ask` calls the same `answer()` as the console and returns the `Answer` as
structured output. It binds to localhost only, and the role defaults to the narrowest one. Day 1 serves
`ask`; `search_docs` and `lookup_message` join it on day 3. No side effect is ever exposed here.

    python mcp_server.py                  # then: npx @modelcontextprotocol/inspector
    python mcp_server.py --port 8001
"""

from __future__ import annotations

import argparse
import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from assistant.core import Answer, AnswerFn, AssistantError, Role, Stage, answer

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class McpFrontDoor:
    """Builds the MCP server and its tools over one answer function: the contract's, unless a test passes one."""

    INSTRUCTIONS = (
        "Answers questions about IBM z/OS 2.5 from 33 IBM manuals, citing manual and page. Pick the reader's "
        "role: zos_user (new to z/OS, Tier 1 manuals), developer_operator (Tiers 1-2) or system_programmer "
        "(Tiers 1-3). The role defaults to zos_user. When the manuals a role may read do not hold the answer, "
        "`ask` returns the refusal 'I could not find this in the z/OS documentation.'"
    )
    TOOL_NAMES = ("ask",)

    def __init__(self, ask: AnswerFn = answer) -> None:
        self._ask = ask
        self.server = MCPServer(name="zos-docs", instructions=self.INSTRUCTIONS)
        self._register()

    def ask(
        self, question: str, role: Role = "zos_user", stage: Stage = "agentic", thread_id: str | None = None
    ) -> Answer:
        try:
            return self._ask(question, thread_id=thread_id, stage=stage, role=role)
        except AssistantError as exc:
            raise ToolError(str(exc)) from exc

    def _register(self) -> None:
        @self.server.tool(
            name="ask",
            description="Answer a z/OS question from the manuals the role may read, with citations (manual, page, "
            "section). Returns the refusal string when the documentation does not hold the answer.",
            structured_output=True,
        )
        def ask(
            question: str, role: Role = "zos_user", stage: Stage = "agentic", thread_id: str | None = None
        ) -> Answer:
            return self.ask(question, role, stage, thread_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the assistant over MCP (Streamable HTTP).")
    parser.add_argument("--host", default="127.0.0.1", help="localhost only: 127.0.0.1, localhost or ::1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.host not in LOCAL_HOSTS:
        print(f"Refusing to bind to {args.host!r}: the MCP server serves localhost only.", file=sys.stderr)
        return 2
    door = McpFrontDoor()
    print(f"MCP server on http://{args.host}:{args.port}/mcp (tools: {', '.join(door.TOOL_NAMES)})", file=sys.stderr)
    door.server.run(transport="streamable-http", host=args.host, port=args.port, streamable_http_path="/mcp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
