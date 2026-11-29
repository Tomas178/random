"""`python mcp_server.py`: the MCP front door, Streamable HTTP at http://127.0.0.1:8000/mcp.

A thin adapter over the core: each tool validates its input, calls the core, and returns the
result. It is a trust boundary (session 9.2): it binds to localhost only, validates
everything, defaults the role to `zos_user`, traces every call, and exposes no side effect
(`report_doc_gap` never appears here: an MCP client cannot be asked for approval).

    python mcp_server.py                  # then: npx @modelcontextprotocol/inspector
    python mcp_server.py --port 8001
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from assistant.core import Answer, Assistant, AssistantError, Role, Stage, answer
from assistant.observability.tracing import entrypoint
from assistant.toolbox.lookup_message import LookupMessageTool
from assistant.toolbox.results import MessageLookupResult, SearchDocsResult
from assistant.toolbox.search_docs import SearchDocsTool

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

Question = Annotated[str, Field(min_length=1, max_length=2000, description="The question, in plain language.")]
ThreadId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$", description="Reuse it to continue a conversation.")]
TopK = Annotated[int, Field(ge=1, le=20, description="How many chunks to return (1-20).")]
MessageId = Annotated[
    str,
    Field(
        min_length=4,
        max_length=12,
        pattern=r"^[A-Za-z$][A-Za-z]{2,4}[A-Za-z0-9]{1,8}$",
        description="A TSO/E or ISPF message ID, for example ISRE113 or IKJ56500I.",
    ),
]
Manual = Annotated[
    str, Field(pattern=r"^[a-z0-9]{7}_v2r5\.pdf$", description="Limit the search to one manual, e.g. ieab600_v2r5.pdf.")
]


class McpFrontDoor:
    """Builds the MCP server and its three tools over one `Assistant`."""

    INSTRUCTIONS = (
        "Answers questions about IBM z/OS 2.5 from 33 IBM manuals, citing manual and page. "
        "Pick the reader's role: zos_user (new to z/OS, Tier 1 manuals), developer_operator (Tiers 1-2) or "
        "system_programmer (Tiers 1-3). The role defaults to zos_user. When the manuals a role may read do not "
        "hold the answer, `ask` returns the refusal 'I could not find this in the z/OS documentation.'"
    )
    TOOL_NAMES = ("ask", "search_docs", "lookup_message")

    def __init__(self, assistant: Assistant | None = None, *, ask: Callable[..., Answer] | None = None) -> None:
        self.assistant = assistant or Assistant.default()
        self.settings = self.assistant.settings
        # The contract: without an explicit assistant, MCP calls the same module-level answer() as the console.
        self._ask = ask or (self.assistant.answer if assistant is not None else answer)
        self._search: SearchDocsTool | None = None
        self._lookup: LookupMessageTool | None = None
        self.server = MCPServer(name="zos-docs", instructions=self.INSTRUCTIONS)
        self._register()

    # Tool implementations ----------------------------------------------------------------
    def ask(
        self, question: str, role: Role = "zos_user", stage: Stage | None = None, thread_id: str | None = None
    ) -> Answer:
        try:
            with entrypoint("mcp"):  # approve is never passed: no side effect can run from MCP
                return self._ask(question, thread_id=thread_id, stage=stage or self.settings.default_stage, role=role)
        except AssistantError as exc:
            raise ToolError(str(exc)) from exc

    def search_docs(
        self, query: str, role: Role = "zos_user", k: int = 5, manual: str | None = None
    ) -> SearchDocsResult:
        if self.settings.stub:
            return SearchDocsResult(query=query, role=role, hits=[])
        try:
            with (
                entrypoint("mcp"),
                self.assistant.tracer.trace(
                    "mcp.search_docs",
                    input={"query": query, "role": role, "k": k, "manual": manual},
                    tags=[f"role:{role}"],
                ) as span,
            ):
                result = self.search_tool.run(query, role=role, k=k, manual=manual)
                span.update(output=[{"document": h.document, "page": h.page_start} for h in result.hits])
                return result
        except AssistantError as exc:
            raise ToolError(str(exc)) from exc

    def lookup_message(self, message_id: str, role: Role = "zos_user") -> MessageLookupResult:
        if self.settings.stub:
            return MessageLookupResult(message_id=message_id.upper(), role=role, found=False)
        try:
            with (
                entrypoint("mcp"),
                self.assistant.tracer.trace(
                    "mcp.lookup_message", input={"message_id": message_id, "role": role}, tags=[f"role:{role}"]
                ) as span,
            ):
                result = self.lookup_tool.run(message_id, role=role)
                span.update(output={"found": result.found, "document": result.document, "page": result.page})
                return result
        except AssistantError as exc:
            raise ToolError(str(exc)) from exc

    @property
    def search_tool(self) -> SearchDocsTool:
        if self._search is None:
            from assistant.corpus.manifest import Corpus

            self._search = SearchDocsTool(self.assistant.pipelines.retriever(), Corpus.load(self.settings.data_dir))
        return self._search

    @property
    def lookup_tool(self) -> LookupMessageTool:
        if self._lookup is None:
            from assistant.store.chunk_store import ChunkStore

            self._lookup = LookupMessageTool(ChunkStore(self.settings))
        return self._lookup

    # Registration ------------------------------------------------------------------------
    def _register(self) -> None:
        @self.server.tool(
            name="ask",
            description="Answer a z/OS question from the manuals the role may read, with citations (manual, page, "
            "section). Returns the refusal string when the documentation does not hold the answer.",
            structured_output=True,
        )
        def ask(
            question: Question, role: Role = "zos_user", stage: Stage | None = None, thread_id: ThreadId | None = None
        ) -> Answer:
            return self.ask(question, role, stage, thread_id)

        @self.server.tool(
            name="search_docs",
            description="Search the z/OS manuals the role may read and return the top chunks with manual, tier, "
            "page, section and text.",
            structured_output=True,
        )
        def search_docs(
            query: Question, role: Role = "zos_user", k: TopK = 5, manual: Manual | None = None
        ) -> SearchDocsResult:
            return self.search_docs(query, role, k, manual)

        @self.server.tool(
            name="lookup_message",
            description="Look up one TSO/E or ISPF message by its exact ID and return its entry (explanation, "
            "system programmer response, user response), or found=false.",
            structured_output=True,
        )
        def lookup_message(message_id: MessageId, role: Role = "zos_user") -> MessageLookupResult:
            return self.lookup_message(message_id, role)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the assistant over MCP (Streamable HTTP).")
    parser.add_argument("--host", default="127.0.0.1", help="localhost only (127.0.0.1, localhost or ::1)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.host not in LOCAL_HOSTS:
        print(
            f"Refusing to bind to {args.host!r}: the MCP server is a trust boundary and serves localhost only.",
            file=sys.stderr,
        )
        return 2
    door = McpFrontDoor()
    print(f"MCP server on http://{args.host}:{args.port}/mcp (tools: {', '.join(door.TOOL_NAMES)})", file=sys.stderr)
    try:
        door.server.run(transport="streamable-http", host=args.host, port=args.port, streamable_http_path="/mcp")
    finally:
        Assistant.flush_default()
    return 0


if __name__ == "__main__":
    sys.exit(main())
