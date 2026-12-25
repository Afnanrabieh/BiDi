"""Detection rules.

Importing a rule module registers its rules. BD-DIR-001 to BD-DIR-004,
BD-UNI-001, BD-UNI-002 and BD-MIX-002 exist so far; the remaining 18 rules
are specified in docs/DETECTION_RULES.md.
"""

from . import direction  # noqa: F401  (import registers the rule)
from . import mixed  # noqa: F401  (import registers the rule)
from . import unicode_controls  # noqa: F401  (import registers the rule)
from .base import Rule
from .registry import all_rules, enabled_rules, register, rule_ids

__all__ = ["Rule", "all_rules", "enabled_rules", "register", "rule_ids"]
