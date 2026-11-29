---
applyTo: "mcp_server.py,tests/test_mcp.py"
---

# The MCP server: a trust boundary

- **SDK v2 only:**
  - `from mcp.server.mcpserver import MCPServer` and `@server.tool(name=..., description=..., structured_output=True)`.
  - `server.run(transport="streamable-http", host="127.0.0.1", port=..., streamable_http_path="/mcp")`.
  - In tests: `from mcp.client import Client`; `async with Client(url_or_server)`; `await client.call_tool(...)`, giving `.structured_content` and `.is_error`.
- **Bind to localhost only.** `main()` refuses any host outside 127.0.0.1, localhost and ::1.
- **Validate every input** with `Annotated[..., Field(...)]` types:
  - questions of 1–2,000 characters
  - `k` from 1 to 20
  - `Role` and `Stage` Literals, with the role defaulting to `zos_user`, never the widest role
  - thread IDs matching `^[A-Za-z0-9_-]{1,64}$`
  - a message-ID pattern, and manual file names checked by pattern
- **Tools:** exactly `ask`, `search_docs` and `lookup_message`. Never register `report_doc_gap` or any other side effect, and never pass `approve`.
- **Thin adapter:** each tool validates, calls the core, and returns the result. No retrieval or prompt logic here. Raise `ToolError` with a clear message, and trace every call (`entrypoint("mcp")`).
