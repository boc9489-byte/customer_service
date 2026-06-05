from __future__ import annotations

from dataclasses import dataclass, field

from atguigu.task.flow.steps import CollectSlotStep, FlowStep, FlowStepType


@dataclass(slots=True)
class FlowSlot:
    """Slot metadata declared in the top-level YAML ``slots`` block."""

    name: str
    type: str = "any"
    label: str = ""
    description: str = ""


@dataclass(slots=True)
class Flow:
    """A complete business or system flow loaded from YAML."""

    id: str
    description: str = ""
    steps: list[FlowStep] = field(default_factory=list)
    slots: list[FlowSlot] = field(default_factory=list)
    name: str | None = None

    def start_step(self) -> FlowStep | None:
        for step in self.steps:
            if step.type == FlowStepType.START:
                return step
        return None

    def get_step_by_id(self, step_id: str) -> FlowStep | None:
        for step in self.steps:
            if step.id == step_id:
                return step
        return None

    def collect_steps(self) -> list[CollectSlotStep]:
        return [step for step in self.steps if isinstance(step, CollectSlotStep)]


@dataclass(slots=True)
class FlowsList:
    """Registry-like container for all loaded flows and global slot definitions."""

    flows: list[Flow] = field(default_factory=list)
    slots: dict[str, FlowSlot] = field(default_factory=dict)

    def get_flow_by_id(self, flow_id: str) -> Flow | None:
        for flow in self.flows:
            if flow.id == flow_id:
                return flow
        return None
