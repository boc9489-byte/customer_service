from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from atguigu.domain.contexts import (
    InterruptedSystemContext,
    ResumedSystemContext,
    StartedSystemContext,
    TaskContext,
)
from atguigu.domain.messages import BotMessage, UserMessage
from atguigu.domain.state import DialogueState


def dump_state(title: str, state: DialogueState) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(state.to_dict(), ensure_ascii=False, indent=2))


def main() -> None:
    state = DialogueState(sender_id="u1001")
    state.start_session()
    dump_state("初始状态", state)

    # 输入 1：用户发起退款任务。
    state.begin_turn(UserMessage(text="我要退款"))
    state.start_task(TaskContext(flow_id="refund_request", step_id="ask_order_number"))
    state.start_system_task(
        StartedSystemContext(
            step_id="acknowledge",
            started_flow_id="refund_request",
            started_flow_name="退款申请",
        )
    )
    state.add_bot_message(BotMessage(text="好的，我们先处理退款申请。"))
    state.add_bot_message(BotMessage(text="请告诉我你的订单号。"))
    state.commit_pending_turn()
    dump_state("输入1后：启动退款任务", state)

    # 输入 2：用户中途切到物流查询，退款任务被压入 paused_tasks。
    state.begin_turn(UserMessage(text="先帮我查物流"))
    interrupted = state.interrupt_active_task()
    state.start_task(TaskContext(flow_id="logistics_tracking", step_id="ask_order_number"))
    state.start_system_task(
        InterruptedSystemContext(
            step_id="acknowledge",
            interrupted_flow_id=interrupted.flow_id,
            interrupted_flow_name="退款申请",
            started_flow_id="logistics_tracking",
            started_flow_name="物流查询",
        )
    )
    state.add_bot_message(BotMessage(text="好的，我们先把退款申请放一放，先处理物流查询。"))
    state.add_bot_message(BotMessage(text="请告诉我你的订单号。"))
    state.commit_pending_turn()
    dump_state("输入2后：退款被打断，物流成为活跃任务", state)

    # 输入 3：用户明确恢复退款任务；这里按课程里的状态流，取消当前物流再恢复退款。
    state.begin_turn(UserMessage(text="继续刚才的退款"))
    state.cancel_active_task()
    resumed = state.resume_task("refund_request")
    state.start_system_task(
        ResumedSystemContext(
            step_id="acknowledge",
            resumed_flow_id=resumed.flow_id,
            resumed_flow_name="退款申请",
        )
    )
    state.add_bot_message(BotMessage(text="好的，我们继续刚才的退款申请。"))
    state.commit_pending_turn()
    dump_state("输入3后：恢复退款任务", state)

    # 输入 4：用户提供订单号，槽位写入 active_task.slots。
    state.begin_turn(UserMessage(text="A20240315001"))
    state.set_slots({"order_number": "A20240315001"})
    state.add_bot_message(BotMessage(text="请简单说一下退款原因。"))
    state.commit_pending_turn()
    dump_state("输入4后：写入订单号槽位", state)

    restored = DialogueState.from_dict(state.to_dict())
    print("\nround_trip_equal:", restored.to_dict() == state.to_dict())


if __name__ == "__main__":
    main()
