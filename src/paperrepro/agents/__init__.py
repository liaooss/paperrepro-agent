"""Role-based autonomous agents for paper reproduction orchestration.

The agents are deterministic evidence summarizers: they never invoke a model,
never invent experiment commands, and never modify the target repository.
"""

from __future__ import annotations

from .base import AgentContext, AgentResult, BaseAgent
from .registry import AgentRegistry, default_registry
from .roles import (
    MANUAL_NOTE,
    CodeAnalysisAgent,
    ConsistencyAuditAgent,
    EnvironmentAgent,
    ExecutionAgent,
    ExperimentPlannerAgent,
    OrchestratorAgent,
    PaperAnalysisAgent,
    ResearchEvaluationAgent,
    ResultAnalysisAgent,
)

__all__ = [
    "AgentContext",
    "AgentRegistry",
    "AgentResult",
    "BaseAgent",
    "MANUAL_NOTE",
    "CodeAnalysisAgent",
    "ConsistencyAuditAgent",
    "EnvironmentAgent",
    "ExecutionAgent",
    "ExperimentPlannerAgent",
    "OrchestratorAgent",
    "PaperAnalysisAgent",
    "ResearchEvaluationAgent",
    "ResultAnalysisAgent",
    "default_registry",
]
