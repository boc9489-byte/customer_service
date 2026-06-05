from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from atguigu.task.flow.links import ConditionalLink, FallbackLink, FlowStepLink, StaticLink


class FlowStepType(Enum):
    START = "start"
    ACTION = "action"
    COLLECT = "collect"
    END = "end"


@dataclass(slots=True)
class ResponseDefinition:
    """Response configuration for collect and action_response steps."""

    mode: str = "static"
    text: str | None = None
    prompt: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "ResponseDefinition":
        if data is None:
            return cls()
        if not isinstance(data, dict):
            raise ValueError(f"response must be a mapping, got {type(data).__name__}")
        return cls(
            mode=str(data.get("mode", "static")),
            text=data.get("text"),
            prompt=data.get("prompt"),
        )


@dataclass(slots=True)
class SlotValidation:
    """Optional validation rule for a collected slot."""

    condition: str | None = None
    failure_response: ResponseDefinition | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "SlotValidation | None":
        if data is None:
            return None
        if not isinstance(data, dict):
            raise ValueError(f"validation must be a mapping, got {type(data).__name__}")
        return cls(
            condition=data.get("condition"),
            failure_response=ResponseDefinition.from_dict(data.get("failure_response")),
        )


@dataclass(slots=True)
class FlowStep:
    """Base class for one node in a YAML flow."""

    id: str
    type: FlowStepType
    next: list[FlowStepLink] = field(default_factory=list)
    description: str = ""

    @classmethod
    def from_dict(cls, step_data: dict[str, Any]) -> "FlowStep":
        if not isinstance(step_data, dict):
            raise ValueError(f"step must be a mapping, got {type(step_data).__name__}")

        raw_step_type = step_data.get("type")
        step_class = STEP_TYPE_TO_CLASS.get(raw_step_type)
        if step_class is None:
            raise ValueError(f"unsupported flow step type: {raw_step_type!r}")
        return step_class.from_dict(step_data)

    @staticmethod
    def base_fields(step_data: dict[str, Any]) -> dict[str, Any]:
        step_id = step_data.get("id")
        if not step_id:
            raise ValueError("flow step missing id")

        raw_step_type = step_data.get("type")
        return {
            "id": str(step_id),
            "type": FlowStepType(raw_step_type),
            "description": str(step_data.get("description", "")),
            "next": FlowStep.build_links(step_data.get("next", [])),
        }

    @staticmethod
    def build_links(next_data: Any) -> list[FlowStepLink]:
        if next_data in (None, []):
            return []

        if isinstance(next_data, str):
            return [StaticLink(target=next_data)]

        if not isinstance(next_data, list):
            raise ValueError(f"next must be a string or list, got {type(next_data).__name__}")

        links: list[FlowStepLink] = []
        for item in next_data:
            if not isinstance(item, dict):
                raise ValueError(f"conditional next item must be a mapping, got {item!r}")

            if "if" in item:
                target = item.get("then")
                condition = item.get("if")
                if not target:
                    raise ValueError("conditional next item missing then target")
                if not condition:
                    raise ValueError("conditional next item missing if condition")
                links.append(ConditionalLink(target=str(target), condition=str(condition)))
                continue

            if "else" in item:
                target = item.get("else")
                if not target:
                    raise ValueError("fallback next item missing else target")
                links.append(FallbackLink(target=str(target)))
                continue

            raise ValueError(f"unsupported next item: {item!r}")

        return links


@dataclass(slots=True)
class StartFlowStep(FlowStep):
    @classmethod
    def from_dict(cls, step_data: dict[str, Any]) -> "StartFlowStep":
        return cls(**FlowStep.base_fields(step_data))


@dataclass(slots=True)
class ActionFlowStep(FlowStep):
    action: str = ""
    args: Any = field(default_factory=dict)

    @classmethod
    def from_dict(cls, step_data: dict[str, Any]) -> "ActionFlowStep":
        action = step_data.get("action")
        if not action:
            raise ValueError(f"action step {step_data.get('id')!r} missing action")
        return cls(
            **FlowStep.base_fields(step_data),
            action=str(action),
            args=step_data.get("args", {}),
        )


@dataclass(slots=True)
class CollectSlotStep(FlowStep):
    slot_name: str = ""
    response: ResponseDefinition = field(default_factory=ResponseDefinition)
    validation: SlotValidation | None = None

    @classmethod
    def from_dict(cls, step_data: dict[str, Any]) -> "CollectSlotStep":
        slot_name = step_data.get("slot_name")
        if not slot_name:
            raise ValueError(f"collect step {step_data.get('id')!r} missing slot_name")
        return cls(
            **FlowStep.base_fields(step_data),
            slot_name=str(slot_name),
            response=ResponseDefinition.from_dict(step_data.get("response")),
            validation=SlotValidation.from_dict(step_data.get("validation")),
        )


@dataclass(slots=True)
class EndFlowStep(FlowStep):
    @classmethod
    def from_dict(cls, step_data: dict[str, Any]) -> "EndFlowStep":
        return cls(**FlowStep.base_fields(step_data))


STEP_TYPE_TO_CLASS: dict[str, type[FlowStep]] = {
    FlowStepType.START.value: StartFlowStep,
    FlowStepType.ACTION.value: ActionFlowStep,
    FlowStepType.COLLECT.value: CollectSlotStep,
    FlowStepType.END.value: EndFlowStep,
}
