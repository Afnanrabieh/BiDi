"""The rule interface.

A rule declares its identity and severity as class attributes and implements
one method. That is the whole contract -- adding a rule means writing a
subclass, registering it, and adding fixtures (architecture goal G2).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from ..context.analysis import AnalysisContext
from ..model.finding import Finding
from ..model.severity import Category, FalsePositiveRisk, Severity

__all__ = ["Rule"]


class Rule(ABC):
    """Base class for every detection rule.

    Subclasses set the class attributes and implement :meth:`check`. A rule
    must not read files, format output, or raise for ordinary input: the
    engine treats an exception as a run diagnostic, not a finding (FR-13).
    """

    rule_id: str
    category: Category
    default_severity: Severity
    default_confidence: float = 1.0
    false_positive_risk: FalsePositiveRisk = FalsePositiveRisk.LOW

    @property
    def docs_anchor(self) -> str:
        """Link into the rule's section of docs/DETECTION_RULES.md."""
        return f"DETECTION_RULES.md#{self.rule_id.lower()}"

    @abstractmethod
    def check(self, context: AnalysisContext) -> Iterable[Finding]:
        """Yield a finding for each problem this rule sees in ``context``."""
        raise NotImplementedError
