import tempfile
import unittest
from pathlib import Path

from atguigu.task.flow import (
    ActionFlowStep,
    CollectSlotStep,
    ConditionalLink,
    FallbackLink,
    FlowLoader,
    StartFlowStep,
    StaticLink,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
USER_FLOWS = PROJECT_ROOT / "flow_config" / "user_flows.yml"
SYSTEM_FLOWS = PROJECT_ROOT / "flow_config" / "system_flows.yml"


class FlowLoaderTest(unittest.TestCase):
    def test_load_many_loads_user_and_system_flows(self) -> None:
        flows = FlowLoader().load_many([USER_FLOWS, SYSTEM_FLOWS])

        self.assertEqual(len(flows.flows), 13)
        self.assertIn("order_number", flows.slots)
        self.assertIsNotNone(flows.get_flow_by_id("refund_request"))
        self.assertIsNotNone(flows.get_flow_by_id("system_collect_information"))

    def test_parse_step_types_and_static_links(self) -> None:
        flows = FlowLoader().load(USER_FLOWS)
        flow = flows.get_flow_by_id("order_status_query")

        start = flow.get_step_by_id("start")
        ask_order_number = flow.get_step_by_id("ask_order_number")
        lookup = flow.get_step_by_id("lookup_order_status")

        self.assertIsInstance(start, StartFlowStep)
        self.assertIsInstance(start.next[0], StaticLink)
        self.assertEqual(start.next[0].target, "ask_order_number")

        self.assertIsInstance(ask_order_number, CollectSlotStep)
        self.assertEqual(ask_order_number.slot_name, "order_number")
        self.assertEqual(ask_order_number.response.text, "请告诉我你的订单号。")
        self.assertEqual([slot.name for slot in flow.slots], ["order_number"])

        self.assertIsInstance(lookup, ActionFlowStep)
        self.assertEqual(lookup.action, "action_lookup_order_status")

    def test_parse_conditional_and_fallback_links(self) -> None:
        flows = FlowLoader().load(USER_FLOWS)
        flow = flows.get_flow_by_id("similar_product_recommendation")
        start = flow.get_step_by_id("start")

        self.assertIsInstance(start.next[0], ConditionalLink)
        self.assertEqual(start.next[0].condition, "slots.get('product_id')")
        self.assertEqual(start.next[0].target, "respond")

        self.assertIsInstance(start.next[1], FallbackLink)
        self.assertEqual(start.next[1].target, "missing_product_context")

    def test_action_args_can_keep_context_reference(self) -> None:
        flows = FlowLoader().load(SYSTEM_FLOWS)
        flow = flows.get_flow_by_id("system_collect_information")
        ask = flow.get_step_by_id("ask")

        self.assertIsInstance(ask, ActionFlowStep)
        self.assertEqual(ask.args, "context.response")

    def test_duplicate_flow_ids_fail_fast(self) -> None:
        first = """
flows:
  duplicate_flow:
    name: one
    steps:
      - id: start
        type: start
        next: end
      - id: end
        type: end
        next: []
"""
        second = first.replace("name: one", "name: two")

        with tempfile.TemporaryDirectory() as tmp_dir:
            first_path = Path(tmp_dir) / "first.yml"
            second_path = Path(tmp_dir) / "second.yml"
            first_path.write_text(first, encoding="utf-8")
            second_path.write_text(second, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "duplicate flow ids"):
                FlowLoader().load_many([first_path, second_path])

    def test_unknown_next_target_fails_fast(self) -> None:
        broken = """
flows:
  broken_flow:
    name: broken
    steps:
      - id: start
        type: start
        next: missing_step
      - id: end
        type: end
        next: []
"""

        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "broken.yml"
            path.write_text(broken, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "unknown step"):
                FlowLoader().load(path)


if __name__ == "__main__":
    unittest.main()
