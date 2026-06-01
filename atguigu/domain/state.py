from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from atguigu.domain.contexts import SystemContext, TaskContext
from atguigu.domain.messages import BotMessage, UserMessage


@dataclass
class FocusedObject:
    """用户当前关注的业务对象，例如右侧栏点击的订单或商品。"""

    type: str
    id: str
    title: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "id": self.id,
            "title": self.title,
            "attributes": dict(self.attributes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "FocusedObject | None":
        if data is None:
            return None
        return cls(
            type=data["type"],
            id=data["id"],
            title=data.get("title"),
            attributes=dict(data.get("attributes") or {}),
        )


@dataclass
class Turn:
    """一次完整对话轮次：一条用户消息 + 多条机器人回复。"""

    turn_id: str
    user_message: UserMessage
    bot_messages: list[BotMessage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "user_message": self.user_message.to_dict(),
            "bot_messages": [message.to_dict() for message in self.bot_messages],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Turn":
        return cls(
            turn_id=data["turn_id"],
            user_message=UserMessage.from_dict(data["user_message"]),
            bot_messages=[
                BotMessage.from_dict(message) for message in data.get("bot_messages", [])
            ],
        )


@dataclass
class Session:
    """一段连续会话，内部包含多个 Turn。"""

    session_id: str
    started_at: float
    last_activity_at: float
    closed_at: float | None = None
    turns: list[Turn] = field(default_factory=list)

    def touch(self) -> None:
        self.last_activity_at = time.time()

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "started_at": self.started_at,
            "last_activity_at": self.last_activity_at,
            "closed_at": self.closed_at,
            "turns": [turn.to_dict() for turn in self.turns],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Session":
        return cls(
            session_id=data["session_id"],
            started_at=data["started_at"],
            last_activity_at=data["last_activity_at"],
            closed_at=data.get("closed_at"),
            turns=[Turn.from_dict(turn) for turn in data.get("turns", [])],
        )


@dataclass
class DialogueState:
    """对话状态聚合根。

    Service 层每次处理消息时加载一份 DialogueState，Engine/Task 层只改这
    一个对象，最后再由 Repository 整体序列化保存。
    """

    sender_id: str
    active_task: TaskContext | None = None
    paused_tasks: list[TaskContext] = field(default_factory=list)
    active_system_task: SystemContext | None = None
    focused_object: FocusedObject | None = None
    sessions: list[Session] = field(default_factory=list)
    current_session_id: str | None = None
    pending_turn: Turn | None = None

    def start_task(self, task_context: TaskContext) -> None:
        """启动一个业务任务，并设为当前活跃任务。"""
        self.active_task = task_context

    def end_active_task(self) -> TaskContext | None:
        """正常结束当前任务，返回被结束的任务快照。"""
        ended = self.active_task
        self.active_task = None
        return ended

    def cancel_active_task(self) -> TaskContext | None:
        """取消当前任务；取消不同于打断，被取消的任务不会进入 paused_tasks。"""
        canceled = self.active_task
        self.active_task = None
        self.active_system_task = None
        return canceled

    def cancel_paused_task(self, flow_id: str) -> TaskContext | None:
        """按 flow_id 取消一个挂起任务，不影响当前 active_task。"""
        for index, task in enumerate(self.paused_tasks):
            if task.flow_id == flow_id:
                return self.paused_tasks.pop(index)
        return None

    def interrupt_active_task(self) -> TaskContext | None:
        """打断当前任务，把它压入 paused_tasks 栈，等待后续恢复。"""
        if self.active_task is None:
            return None
        interrupted = self.active_task
        self.paused_tasks.append(interrupted)
        self.active_task = None
        return interrupted

    def resume_task(self, flow_id: str | None = None) -> TaskContext | None:
        """恢复挂起任务。

        flow_id 为空时按 LIFO 恢复最近挂起的任务；传入 flow_id 时做精确恢复，
        可以从栈中间取出指定任务。
        """
        if not self.paused_tasks:
            return None

        if flow_id is None:
            resumed = self.paused_tasks.pop()
            self.active_task = resumed
            return resumed

        for index, task in enumerate(self.paused_tasks):
            if task.flow_id == flow_id:
                resumed = self.paused_tasks.pop(index)
                self.active_task = resumed
                return resumed

        return None

    def start_system_task(self, system_context: SystemContext) -> None:
        """激活一个系统过场流程，例如任务开始、打断、取消、恢复。"""
        self.active_system_task = system_context

    def end_system_task(self) -> SystemContext | None:
        """结束当前系统过场，让 active_task 重新成为可执行上下文。"""
        ended = self.active_system_task
        self.active_system_task = None
        return ended

    def current_task(self) -> SystemContext | TaskContext | None:
        """返回当前要推进的上下文；系统过场优先于业务任务。"""
        return self.active_system_task or self.active_task

    def set_slots(self, slots: dict[str, Any]) -> None:
        """把 LLM 或对象消息识别出的槽位写入当前活跃业务任务。"""
        if self.active_task is None:
            raise RuntimeError("cannot set slots without an active task")
        self.active_task.slots.update(slots)

    def remove_slot(self, slot_name: str) -> None:
        """删除当前任务里的一个槽位，常用于重新收集或纠错。"""
        if self.active_task is None:
            raise RuntimeError("cannot remove slot without an active task")
        self.active_task.slots.pop(slot_name, None)

    def start_session(self) -> Session:
        """创建一段新会话，并将它设为 current_session。"""
        now = time.time()
        session = Session(
            session_id=str(uuid.uuid4()),
            started_at=now,
            last_activity_at=now,
        )
        self.sessions.append(session)
        self.current_session_id = session.session_id
        return session

    def current_session(self) -> Session | None:
        """根据 current_session_id 找到当前会话对象。"""
        for session in self.sessions:
            if session.session_id == self.current_session_id:
                return session
        return None

    def close_current_session(self) -> Session | None:
        """关闭当前会话，但保留历史 turns。"""
        session = self.current_session()
        if session is None:
            return None
        session.closed_at = time.time()
        self.current_session_id = None
        return session

    def reset_runtime_state_for_new_session(self) -> None:
        """新会话开始前清理运行时状态；历史 sessions 不会被清空。"""
        self.active_task = None
        self.paused_tasks = []
        self.active_system_task = None
        self.focused_object = None
        self.pending_turn = None

    def begin_turn(self, message: UserMessage) -> Turn:
        """开启一轮处理，把用户消息先放进 pending_turn 暂存区。"""
        self.pending_turn = Turn(
            turn_id=str(uuid.uuid4()),
            user_message=message,
            bot_messages=[],
        )
        return self.pending_turn

    def add_bot_message(self, message: BotMessage) -> None:
        """向 pending_turn 追加机器人回复。"""
        if self.pending_turn is None:
            raise RuntimeError("cannot add bot message without a pending turn")
        self.pending_turn.bot_messages.append(message)

    def commit_pending_turn(self) -> Turn:
        """提交本轮消息。

        pending_turn 是两阶段提交的暂存区：只有整轮处理成功，才把它追加到
        session.turns，避免异常时留下半成品历史。
        """
        if self.pending_turn is None:
            raise RuntimeError("cannot commit without a pending turn")

        session = self.current_session()
        if session is None:
            raise RuntimeError("cannot commit pending turn without a current session")

        turn = self.pending_turn
        session.turns.append(turn)
        session.touch()
        self.pending_turn = None
        return turn

    def set_focused_object(self, focused_object: FocusedObject | None) -> None:
        """设置用户当前聚焦的订单或商品。"""
        self.focused_object = focused_object

    def to_dict(self) -> dict[str, Any]:
        """把整份 DialogueState 递归转成可 JSON 序列化的 dict。"""
        return {
            "sender_id": self.sender_id,
            "active_task": self.active_task.to_dict() if self.active_task else None,
            "paused_tasks": [task.to_dict() for task in self.paused_tasks],
            "active_system_task": (
                self.active_system_task.to_dict() if self.active_system_task else None
            ),
            "focused_object": (
                self.focused_object.to_dict() if self.focused_object else None
            ),
            "sessions": [session.to_dict() for session in self.sessions],
            "current_session_id": self.current_session_id,
            "pending_turn": self.pending_turn.to_dict() if self.pending_turn else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DialogueState":
        """从数据库 JSON 字典恢复 DialogueState 聚合根。"""
        return cls(
            sender_id=data["sender_id"],
            active_task=TaskContext.from_dict(data.get("active_task")),
            paused_tasks=[
                task
                for task in (
                    TaskContext.from_dict(item) for item in data.get("paused_tasks", [])
                )
                if task is not None
            ],
            active_system_task=SystemContext.from_dict(data.get("active_system_task")),
            focused_object=FocusedObject.from_dict(data.get("focused_object")),
            sessions=[
                Session.from_dict(session) for session in data.get("sessions", [])
            ],
            current_session_id=data.get("current_session_id"),
            pending_turn=(
                Turn.from_dict(data["pending_turn"]) if data.get("pending_turn") else None
            ),
        )
