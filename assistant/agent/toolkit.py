"""Everything the agent's nodes call, injected so tests can pass fakes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from assistant.agent.deeper_role import DeeperRoleFinder
    from assistant.agent.routing import QuestionRouter
    from assistant.generation.answer_generator import AnswerGenerator
    from assistant.generation.grading import RetrievalGrader
    from assistant.generation.translation import FollowUpContextualizer, MultiQueryTranslator
    from assistant.retrievers.base import Retriever
    from assistant.toolbox.lookup_command import LookupCommandTool
    from assistant.toolbox.lookup_message import LookupMessageTool
    from assistant.toolbox.report_doc_gap import ReportDocGapTool


@dataclass
class AgentToolkit:
    """Everything the graph's nodes call, injected so tests can pass fakes."""

    router: QuestionRouter
    search: Retriever
    lookup_message: LookupMessageTool
    lookup_command: LookupCommandTool
    grader: RetrievalGrader
    rewriter: MultiQueryTranslator
    contextualizer: FollowUpContextualizer
    generator: AnswerGenerator
    deeper_roles: DeeperRoleFinder
    doc_gaps: ReportDocGapTool
    k: int = 5
    max_iterations: int = 3
    history_turns: int = 6
