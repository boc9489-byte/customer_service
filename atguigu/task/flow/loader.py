from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from atguigu.task.flow.links import FlowStepLink
from atguigu.task.flow.models import Flow, FlowsList, FlowSlot
from atguigu.task.flow.steps import CollectSlotStep, FlowStep


class FlowLoader:
    """Load YAML flow definitions into typed Python objects."""

    def load_many(self, paths: list[str | Path]) -> FlowsList:
        flows: list[Flow] = []
        slots: dict[str, FlowSlot] = {}
        seen_flow_ids: set[str] = set()

        for path in paths:
            loaded = self.load(path)

            duplicate_flow_ids = seen_flow_ids.intersection(flow.id for flow in loaded.flows)
            if duplicate_flow_ids:
                duplicates = ", ".join(sorted(duplicate_flow_ids))
                raise ValueError(f"duplicate flow ids across flow files: {duplicates}")
            seen_flow_ids.update(flow.id for flow in loaded.flows)
            flows.extend(loaded.flows)

            duplicate_slots = set(slots).intersection(loaded.slots)
            if duplicate_slots:
                duplicates = ", ".join(sorted(duplicate_slots))
                raise ValueError(f"duplicate slot definitions across flow files: {duplicates}")
            slots.update(loaded.slots)

        return FlowsList(flows=flows, slots=slots)

    def load(self, path: str | Path) -> FlowsList:
        flow_path = Path(path)
        data = self._read_yaml(flow_path)

        slots = self._load_slots(data.get("slots", {}))
        flows = self._load_flows(data.get("flows", {}), slots)
        return FlowsList(flows=flows, slots=slots)

    def _read_yaml(self, path: Path) -> dict[str, Any]:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"flow yaml not found: {path}") from exc
        except yaml.YAMLError as exc:
            raise ValueError(f"failed to parse flow yaml {path}: {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError(f"flow yaml root must be a mapping: {path}")
        return data

    def _load_slots(self, slots_data: Any) -> dict[str, FlowSlot]:
        if slots_data in (None, {}):
            return {}
        if not isinstance(slots_data, dict):
            raise ValueError("slots must be a mapping")

        slots: dict[str, FlowSlot] = {}
        for slot_name, slot_data in slots_data.items():
            if not isinstance(slot_data, dict):
                raise ValueError(f"slot {slot_name!r} must be a mapping")
            slots[str(slot_name)] = FlowSlot(
                name=str(slot_name),
                type=str(slot_data.get("type", "any")),
                label=str(slot_data.get("label", "")),
                description=str(slot_data.get("description", "")),
            )
        return slots

    def _load_flows(self, flows_data: Any, slots: dict[str, FlowSlot]) -> list[Flow]:
        if not isinstance(flows_data, dict) or not flows_data:
            raise ValueError("flows must be a non-empty mapping")

        flows: list[Flow] = []
        for flow_id, flow_data in flows_data.items():
            if not isinstance(flow_data, dict):
                raise ValueError(f"flow {flow_id!r} must be a mapping")

            steps_data = flow_data.get("steps")
            if not isinstance(steps_data, list) or not steps_data:
                raise ValueError(f"flow {flow_id!r} steps must be a non-empty list")

            steps = [FlowStep.from_dict(raw_step) for raw_step in steps_data]
            self._validate_flow_steps(str(flow_id), steps, slots)
            flows.append(
                Flow(
                    id=str(flow_id),
                    name=flow_data.get("name"),
                    description=str(flow_data.get("description", "")),
                    steps=steps,
                    slots=self._collect_flow_slots(steps, slots),
                )
            )

        return flows

    def _collect_flow_slots(
        self,
        steps: list[FlowStep],
        slots: dict[str, FlowSlot],
    ) -> list[FlowSlot]:
        seen: set[str] = set()
        flow_slots: list[FlowSlot] = []

        for step in steps:
            if not isinstance(step, CollectSlotStep):
                continue

            if step.slot_name in seen:
                continue
            seen.add(step.slot_name)

            slot = slots.get(step.slot_name)
            if slot is not None:
                flow_slots.append(slot)

        return flow_slots

    def _validate_flow_steps(
        self,
        flow_id: str,
        steps: list[FlowStep],
        slots: dict[str, FlowSlot],
    ) -> None:
        step_ids = [step.id for step in steps]
        duplicate_step_ids = {step_id for step_id in step_ids if step_ids.count(step_id) > 1}
        if duplicate_step_ids:
            duplicates = ", ".join(sorted(duplicate_step_ids))
            raise ValueError(f"flow {flow_id!r} has duplicate step ids: {duplicates}")

        step_id_set = set(step_ids)
        if "start" not in step_id_set:
            raise ValueError(f"flow {flow_id!r} missing start step")
        if "end" not in step_id_set:
            raise ValueError(f"flow {flow_id!r} missing end step")

        for step in steps:
            if isinstance(step, CollectSlotStep) and slots and step.slot_name not in slots:
                raise ValueError(
                    f"flow {flow_id!r} step {step.id!r} references unknown slot {step.slot_name!r}"
                )
            self._validate_links(flow_id, step.id, step.next, step_id_set)

    def _validate_links(
        self,
        flow_id: str,
        step_id: str,
        links: list[FlowStepLink],
        step_ids: set[str],
    ) -> None:
        for link in links:
            if link.target not in step_ids:
                raise ValueError(
                    f"flow {flow_id!r} step {step_id!r} points to unknown step {link.target!r}"
                )


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[3]
    loaded_flows = FlowLoader().load_many(
        [
            project_root / "flow_config" / "user_flows.yml",
            project_root / "flow_config" / "system_flows.yml",
        ]
    )
    print(loaded_flows)
