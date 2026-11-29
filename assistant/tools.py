"""The tools: search, the exact lookups and the approval-gated report_doc_gap (the brief's assistant/tools.py).

Each tool lives in its own module under assistant/toolbox/; this module is the public entry
point the brief's standard layout names, and re-exports them. MCP exposes search_docs and
lookup_message only: report_doc_gap is a side effect and never leaves the console's approval gate.
"""

from assistant.toolbox.command_index import CommandIndex
from assistant.toolbox.lookup_command import LookupCommandTool
from assistant.toolbox.lookup_message import LookupMessageTool
from assistant.toolbox.report_doc_gap import ReportDocGapTool
from assistant.toolbox.results import (
    ChunkSource,
    CommandLookupResult,
    DocHit,
    MessageLookupResult,
    SearchDocsResult,
    rows_to_chunks,
)
from assistant.toolbox.search_docs import SearchDocsTool

__all__ = [
    "ChunkSource",
    "CommandIndex",
    "CommandLookupResult",
    "DocHit",
    "LookupCommandTool",
    "LookupMessageTool",
    "MessageLookupResult",
    "ReportDocGapTool",
    "SearchDocsResult",
    "SearchDocsTool",
    "rows_to_chunks",
]
