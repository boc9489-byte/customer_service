from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class FlowStepLink:
    """A directed edge from one flow step to another step."""

    target: str


@dataclass(slots=True)
class StaticLink(FlowStepLink):
    """Unconditional jump, for example ``next: ask_order_number``."""


@dataclass(slots=True)
class ConditionalLink(FlowStepLink):
    """Conditional jump, for example ``if: ...`` and ``then: ...``."""

    condition: str


@dataclass(slots=True)
class FallbackLink(FlowStepLink):
    """Fallback jump used when previous conditional links do not match."""
