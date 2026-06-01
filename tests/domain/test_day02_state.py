import unittest

from atguigu.domain.contexts import (
    CanceledSystemContext,
    CollectSystemContext,
    InterruptedSystemContext,
    ResumedSystemContext,
    StartedSystemContext,
    SystemContext,
    TaskContext,
)
from atguigu.domain.messages import BotMessage, MessageObject, UserMessage
from atguigu.domain.state import DialogueState, FocusedObject


class SystemContextTest(unittest.TestCase):
    def test_system_context_round_trip_uses_subclass(self) -> None:
        contexts = [
            StartedSystemContext(
                step_id="acknowledge",
                started_flow_id="refund_request",
                started_flow_name="退款申请",
            ),
            InterruptedSystemContext(
                step_id="acknowledge",
                interrupted_flow_id="refund_request",
                interrupted_flow_name="退款申请",
                started_flow_id="logistics_tracking",
                started_flow_name="物流查询",
            ),
            CanceledSystemContext(
                step_id="acknowledge",
                canceled_flow_id="refund_request",
                canceled_flow_name="退款申请",
            ),
            ResumedSystemContext(
                step_id="acknowledge",
                resumed_flow_id="logistics_tracking",
                resumed_flow_name="物流查询",
            ),
            CollectSystemContext(
                step_id="ask",
                slot_name="order_number",
                response={"text": "请告诉我你的订单号。"},
            ),
        ]

        for context in contexts:
            with self.subTest(context=context.flow_id):
                restored = SystemContext.from_dict(context.to_dict())
                self.assertEqual(restored, context)
                self.assertIsInstance(restored, context.__class__)


class DialogueStateTaskTest(unittest.TestCase):
    def test_task_lifecycle_with_interrupt_and_lifo_resume(self) -> None:
        state = DialogueState(sender_id="u1001")

        refund = TaskContext(flow_id="refund_request", step_id="ask_order_number")
        state.start_task(refund)
        interrupted = state.interrupt_active_task()
        self.assertEqual(interrupted, refund)
        self.assertIsNone(state.active_task)
        self.assertEqual([task.flow_id for task in state.paused_tasks], ["refund_request"])

        logistics = TaskContext(flow_id="logistics_tracking", step_id="ask_order_number")
        state.start_task(logistics)
        state.interrupt_active_task()
        self.assertEqual(
            [task.flow_id for task in state.paused_tasks],
            ["refund_request", "logistics_tracking"],
        )

        resumed = state.resume_task()
        self.assertEqual(resumed.flow_id, "logistics_tracking")
        self.assertEqual(state.active_task.flow_id, "logistics_tracking")
        self.assertEqual([task.flow_id for task in state.paused_tasks], ["refund_request"])

    def test_resume_task_by_flow_id_can_skip_stack_top(self) -> None:
        state = DialogueState(
            sender_id="u1001",
            paused_tasks=[
                TaskContext(flow_id="order_status_query", step_id="ask_order_number"),
                TaskContext(flow_id="logistics_tracking", step_id="ask_order_number"),
            ],
        )

        resumed = state.resume_task("order_status_query")

        self.assertEqual(resumed.flow_id, "order_status_query")
        self.assertEqual(state.active_task.flow_id, "order_status_query")
        self.assertEqual([task.flow_id for task in state.paused_tasks], ["logistics_tracking"])

    def test_cancel_active_and_paused_task(self) -> None:
        state = DialogueState(
            sender_id="u1001",
            active_task=TaskContext(flow_id="refund_request"),
            paused_tasks=[TaskContext(flow_id="logistics_tracking")],
        )

        canceled_active = state.cancel_active_task()
        canceled_paused = state.cancel_paused_task("logistics_tracking")

        self.assertEqual(canceled_active.flow_id, "refund_request")
        self.assertEqual(canceled_paused.flow_id, "logistics_tracking")
        self.assertIsNone(state.active_task)
        self.assertEqual(state.paused_tasks, [])

    def test_slots_require_active_task(self) -> None:
        state = DialogueState(
            sender_id="u1001",
            active_task=TaskContext(flow_id="refund_request"),
        )

        state.set_slots({"order_number": "A20240315001", "refund_reason": "尺码不合适"})
        state.remove_slot("refund_reason")

        self.assertEqual(state.active_task.slots, {"order_number": "A20240315001"})

    def test_current_task_prefers_system_context(self) -> None:
        state = DialogueState(
            sender_id="u1001",
            active_task=TaskContext(flow_id="refund_request"),
            active_system_task=StartedSystemContext(started_flow_id="refund_request"),
        )

        self.assertIsInstance(state.current_task(), StartedSystemContext)


class DialogueStateSessionTest(unittest.TestCase):
    def test_pending_turn_commits_to_current_session(self) -> None:
        state = DialogueState(sender_id="u1001")
        state.start_session()
        state.begin_turn(UserMessage(text="我要退款"))
        state.add_bot_message(BotMessage(text="请告诉我你的订单号。"))
        committed = state.commit_pending_turn()

        session = state.current_session()
        self.assertIsNone(state.pending_turn)
        self.assertEqual(session.turns, [committed])
        self.assertEqual(session.turns[0].user_message.text, "我要退款")
        self.assertEqual(session.turns[0].bot_messages[0].text, "请告诉我你的订单号。")

    def test_reset_runtime_state_keeps_sessions(self) -> None:
        state = DialogueState(
            sender_id="u1001",
            active_task=TaskContext(flow_id="refund_request"),
            paused_tasks=[TaskContext(flow_id="logistics_tracking")],
            active_system_task=StartedSystemContext(started_flow_id="refund_request"),
            focused_object=FocusedObject(type="order", id="A001"),
        )
        state.start_session()

        state.reset_runtime_state_for_new_session()

        self.assertIsNone(state.active_task)
        self.assertEqual(state.paused_tasks, [])
        self.assertIsNone(state.active_system_task)
        self.assertIsNone(state.focused_object)
        self.assertEqual(len(state.sessions), 1)

    def test_state_round_trip(self) -> None:
        state = DialogueState(
            sender_id="u1001",
            active_task=TaskContext(
                flow_id="refund_request",
                step_id="ask_refund_reason",
                slots={"order_number": "A20240315001"},
            ),
            paused_tasks=[TaskContext(flow_id="logistics_tracking", step_id="ask_order_number")],
            active_system_task=CollectSystemContext(
                step_id="ask",
                slot_name="refund_reason",
                response={"text": "请简单说一下退款原因。"},
            ),
            focused_object=FocusedObject(
                type="order",
                id="A20240315001",
                title="订单 A20240315001",
                attributes={"source": "order_list"},
            ),
        )
        state.start_session()
        state.begin_turn(
            UserMessage(
                text="这个订单我要退款",
                object=MessageObject(type="order", id="A20240315001"),
            )
        )
        state.add_bot_message(BotMessage(text="请简单说一下退款原因。"))

        restored = DialogueState.from_dict(state.to_dict())

        self.assertEqual(restored.to_dict(), state.to_dict())
        self.assertIsInstance(restored.active_system_task, CollectSystemContext)
        self.assertEqual(restored.pending_turn.user_message.object.id, "A20240315001")


if __name__ == "__main__":
    unittest.main()
