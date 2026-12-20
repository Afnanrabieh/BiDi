"""Rule registration and lookup.

Deliberately a module-level list rather than a plugin system: the MVP has a
fixed, known rule set, and discovery machinery would be unjustified (the
"do not create unnecessary abstractions" constraint).
"""

from __future__ import annotations

from .base import Rule

__all__ = ["register", "all_rules", "enabled_rules", "rule_ids"]

_REGISTRY: list[Rule] = []


def register(rule: Rule) -> Rule:
    """Add a rule instance to the registry, and return it."""
    existing = {r.rule_id for r in _REGISTRY}
    if rule.rule_id in existing:
        raise ValueError(f"rule {rule.rule_id} is already registered")
    _REGISTRY.append(rule)
    return rule


def all_rules() -> tuple[Rule, ...]:
    """Every registered rule, ordered by rule id."""
    return tuple(sorted(_REGISTRY, key=lambda r: r.rule_id))


def enabled_rules(
    disabled: set[str] | frozenset[str] = frozenset(),
) -> tuple[Rule, ...]:
    """Registered rules minus the ones disabled by configuration (FR-31)."""
    return tuple(r for r in all_rules() if r.rule_id not in disabled)


def rule_ids() -> tuple[str, ...]:
    return tuple(r.rule_id for r in all_rules())
