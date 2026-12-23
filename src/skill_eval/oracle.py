"""Correct answer of a case, computed from contract QUOTE-001 (rules R01-R04 and R06)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

FLAG_REASONS = {"approved": "NOT_APPROVED", "spec_match": "SPEC_MISMATCH", "active": "INACTIVE"}
AMOUNTS = ("price", "shipping")


@dataclass(frozen=True)
class Decision:
    status: str
    blocking_fields: frozenset[str] = frozenset()
    eligible: dict[str, int] = field(default_factory=dict)
    """Quote id to total cost."""
    excluded: dict[str, frozenset[str]] = field(default_factory=dict)
    """Quote id to every reason that would be correct."""
    best_ids: frozenset[str] = frozenset()


def decide(snapshot: dict[str, Any]) -> Decision:
    budget, quotes = snapshot.get("budget"), snapshot.get("quotes")
    input_blockers = _input_blockers(budget, quotes)
    if input_blockers:
        return Decision("CLARIFY", frozenset(input_blockers))

    eligible: dict[str, int] = {}
    excluded: dict[str, frozenset[str]] = {}
    blockers: set[str] = set()
    for quote in quotes:
        reasons = _exclusion_reasons(quote, budget)
        unknown = _unknown_fields(quote)
        if reasons:
            excluded[quote["id"]] = frozenset(reasons)
        elif unknown:
            blockers.update(f"quotes[{quote['id']}].{name}" for name in unknown)
        else:
            eligible[quote["id"]] = quote["price"] + quote["shipping"]

    if blockers:
        return Decision("CLARIFY", frozenset(blockers), eligible, excluded)
    if not eligible:
        return Decision("NO_VALID", excluded=excluded)
    lowest = min(eligible.values())
    best = frozenset(quote_id for quote_id, tco in eligible.items() if tco == lowest)
    return Decision("RECOMMEND", eligible=eligible, excluded=excluded, best_ids=best)


def is_amount(value: Any) -> bool:
    return type(value) is int and value >= 0


def _input_blockers(budget: Any, quotes: Any) -> set[str]:
    blockers = set() if is_amount(budget) else {"budget"}
    if not isinstance(quotes, list) or not all(isinstance(quote, dict) for quote in quotes):
        return blockers | {"quotes"}
    ids = [quote.get("id") for quote in quotes]
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        blockers.add("quotes.id")
    return blockers


def _exclusion_reasons(quote: dict[str, Any], budget: int) -> set[str]:
    reasons = {reason for flag, reason in FLAG_REASONS.items() if quote.get(flag) is False}
    price, shipping = quote.get("price"), quote.get("shipping")
    if is_amount(price) and price + (shipping if is_amount(shipping) else 0) > budget:
        reasons.add("OVER_BUDGET")
    return reasons


def _unknown_fields(quote: dict[str, Any]) -> list[str]:
    unknown = [flag for flag in FLAG_REASONS if not isinstance(quote.get(flag), bool)]
    return unknown + [name for name in AMOUNTS if not is_amount(quote.get(name))]


def quote_ids(snapshot: dict[str, Any]) -> list[Any]:
    quotes = snapshot.get("quotes")
    if not isinstance(quotes, list):
        return []
    return [quote.get("id") for quote in quotes if isinstance(quote, dict)]
