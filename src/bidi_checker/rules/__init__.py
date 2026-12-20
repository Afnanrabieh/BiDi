"""Detection rules.

Importing a rule module registers its rules. Only BD-DIR-002 exists so far;
the remaining 24 rules are specified in docs/DETECTION_RULES.md.
"""

from . import direction  # noqa: F401  (import registers the rule)
from .base import Rule
from .registry import all_rules, enabled_rules, register, rule_ids

__all__ = ["Rule", "all_rules", "enabled_rules", "register", "rule_ids"]
