from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar


@dataclass
class TaskContext:
    """业务任务的运行快照。

    flow_id 对应 YAML 里的流程 ID，step_id 表示当前卡在哪个步骤，
    slots 保存这个任务已经收集到的业务参数。
    """

    flow_id: str
    step_id: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "flow_id": self.flow_id,
            "step_id": self.step_id,
            "slots": dict(self.slots),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "TaskContext | None":
        if data is None:
            return None
        return cls(
            flow_id=data["flow_id"],
            step_id=data.get("step_id"),
            slots=dict(data.get("slots") or {}),
        )


@dataclass
class SystemContext:
    """系统过场流程的基类。

    SystemContext 不代表用户真正要办的业务，而是系统在任务开始、打断、
    取消、恢复、收集槽位时插播的一小段流程。
    """

    flow_id: str
    step_id: str | None = None

    system_flow_id: ClassVar[str | None] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "SystemContext | None":
        if data is None:
            return None
        flow_id = data["flow_id"]
        # 数据库存的是 flow_id 字符串；恢复对象时要映射回具体子类。
        context_class = FLOW_ID_TO_CONTEXT_CLASS.get(flow_id)
        if context_class is None:
            raise ValueError(f"unknown system flow_id: {flow_id}")
        return context_class(**data)


@dataclass
class StartedSystemContext(SystemContext):
    """新任务开始时的过场：例如“好的，我们先处理退款申请”。"""

    flow_id: str = "system_task_started"
    started_flow_id: str = ""
    started_flow_name: str = ""

    system_flow_id: ClassVar[str] = "system_task_started"


@dataclass
class InterruptedSystemContext(SystemContext):
    """任务 A 被任务 B 打断时的过场。"""

    flow_id: str = "system_task_interrupted"
    interrupted_flow_id: str = ""
    interrupted_flow_name: str = ""
    started_flow_id: str = ""
    started_flow_name: str = ""

    system_flow_id: ClassVar[str] = "system_task_interrupted"


@dataclass
class CanceledSystemContext(SystemContext):
    """用户取消当前或挂起任务时的过场。"""

    flow_id: str = "system_task_canceled"
    canceled_flow_id: str = ""
    canceled_flow_name: str = ""

    system_flow_id: ClassVar[str] = "system_task_canceled"


@dataclass
class ResumedSystemContext(SystemContext):
    """挂起任务被恢复时的过场。"""

    flow_id: str = "system_task_resumed"
    resumed_flow_id: str = ""
    resumed_flow_name: str = ""

    system_flow_id: ClassVar[str] = "system_task_resumed"


@dataclass
class CollectSystemContext(SystemContext):
    """业务流程进入 collect 步骤时，用系统流程代理追问用户。"""

    flow_id: str = "system_collect_information"
    slot_name: str = ""
    response: dict[str, Any] = field(default_factory=dict)

    system_flow_id: ClassVar[str] = "system_collect_information"


FLOW_ID_TO_CONTEXT_CLASS: dict[str, type[SystemContext]] = {
    # 反序列化白名单：只有这里注册过的系统 flow 才能恢复成对象。
    StartedSystemContext.system_flow_id: StartedSystemContext,
    InterruptedSystemContext.system_flow_id: InterruptedSystemContext,
    CanceledSystemContext.system_flow_id: CanceledSystemContext,
    ResumedSystemContext.system_flow_id: ResumedSystemContext,
    CollectSystemContext.system_flow_id: CollectSystemContext,
}
