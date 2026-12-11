"""Role registry for deterministic, evidence-only agents."""

from __future__ import annotations

from collections.abc import Iterator

from .base import AgentContext, AgentResult, BaseAgent
from .roles import (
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

__all__ = ["AgentRegistry", "default_registry"]


def _key(role: str) -> str:
    return str(role or "").strip().lower().replace("-", "_").replace(" ", "_")


class AgentRegistry:
    """In-memory registry with all nine default roles pre-registered."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}
        for agent in (
            OrchestratorAgent(),
            PaperAnalysisAgent(),
            CodeAnalysisAgent(),
            ConsistencyAuditAgent(),
            ExperimentPlannerAgent(),
            EnvironmentAgent(),
            ExecutionAgent(),
            ResultAnalysisAgent(),
            ResearchEvaluationAgent(),
        ):
            self.register(agent)

    def register(self, agent: BaseAgent) -> BaseAgent:
        """Register an agent (or replace the previous agent for its role)."""
        role = _key(getattr(agent, "role", ""))
        if not role:
            raise ValueError("agent role must not be empty")
        if not callable(getattr(agent, "run", None)):
            raise TypeError("agent must provide a run(context) method")
        self._agents[role] = agent
        return agent

    def get(self, role: str) -> BaseAgent:
        """Return the agent registered for ``role``."""
        key = _key(role)
        try:
            return self._agents[key]
        except KeyError as exc:
            available = ", ".join(self.roles())
            raise KeyError(f"unknown agent role '{role}'; available: {available}") from exc

    def roles(self) -> list[str]:
        """Return registered roles in deterministic order."""
        return list(self._agents)

    def __iter__(self) -> Iterator[str]:
        return iter(self._agents)

    def __contains__(self, role: object) -> bool:
        return _key(str(role)) in self._agents

    def run_role(self, role: str, context: AgentContext) -> AgentResult:
        """Run one registered role."""
        return self.get(role).run(context)

    def run_all(self, context: AgentContext) -> dict[str, AgentResult]:
        """Run every registered role once and key the results by role name."""
        return {role: self.run_role(role, context) for role in self.roles()}


def default_registry() -> AgentRegistry:
    """Create a fresh registry with the nine default roles."""
    return AgentRegistry()
