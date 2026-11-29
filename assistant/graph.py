"""The LangGraph agent (the brief's assistant/graph.py).

The graph, its state, routing, the deeper-role check and the toolkit live under assistant/agent/;
this module is the public entry point the brief's standard layout names, and re-exports them.
"""

from assistant.agent.agent_graph import AgentGraph
from assistant.agent.deeper_role import DeeperRoleFinder
from assistant.agent.routing import QuestionRouter, Route
from assistant.agent.state import AgentState, chunks_to_dicts, dicts_to_chunks, merge_chunk_dicts
from assistant.agent.toolkit import AgentToolkit

__all__ = [
    "AgentGraph",
    "AgentState",
    "AgentToolkit",
    "DeeperRoleFinder",
    "QuestionRouter",
    "Route",
    "chunks_to_dicts",
    "dicts_to_chunks",
    "merge_chunk_dicts",
]
