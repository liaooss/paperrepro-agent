"""Structured contracts shared by every role agent.

Agents never decide with a language model. They consume evidence that is
already present in the context (or in the ``prior`` bag of pre-computed
artifacts) and return a small, JSON-friendly record that can be persisted as an
orchestration event.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

__all__ = ["AgentContext", "AgentResult", "BaseAgent"]


@dataclass
class AgentContext:
    """Inputs available to a role agent.

    ``prior`` carries optional pre-computed artifacts such as ``audit``,
    ``assessment``, ``scorecard``, ``runner_status`` and ``agent_results``.
    It keeps the public field list stable while allowing the orchestrator to
    pass along evidence without re-running expensive analysis.
    """

    paper: str
    repo: str
    doc: Any = None
    scan: Any = None
    claims: list[Any] = field(default_factory=list)
    recipe: Any = None
    run: Any = None
    outcomes: list[Any] = field(default_factory=list)
    prior: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        """Read an optional artifact from ``prior``."""
        return (self.prior or {}).get(key, default)


@dataclass
class AgentResult:
    """The immutable-in-practice output of one role agent."""

    role: str
    status: str
    summary: str
    findings: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot for events and metadata."""
        return {
            "role": str(self.role),
            "status": str(self.status),
            "summary": str(self.summary),
            "findings": [str(item) for item in (self.findings or [])],
            "evidence": [str(item) for item in (self.evidence or [])],
            "data": dict(self.data or {}),
        }


class BaseAgent(ABC):
    """Base class for deterministic, evidence-only role agents."""

    role: str = ""

    @abstractmethod
    def run(self, context: AgentContext) -> AgentResult:
        """Produce a result from the given context."""

    def result(
        self,
        status: str,
        summary: str,
        findings: list[str] | None = None,
        evidence: list[str] | None = None,
        data: dict[str, Any] | None = None,
    ) -> AgentResult:
        """Build a result carrying this agent's role."""
        return AgentResult(
            role=self.role,
            status=status,
            summary=summary,
            findings=list(findings or []),
            evidence=list(evidence or []),
            data=dict(data or {}),
        )
