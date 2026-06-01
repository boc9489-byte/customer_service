from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class MessageObject:
    """前端传入或后端返回的业务对象，例如订单卡片或商品卡片。"""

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
    def from_dict(cls, data: dict[str, Any] | None) -> "MessageObject | None":
        if data is None:
            return None
        return cls(
            type=data["type"],
            id=data["id"],
            title=data.get("title"),
            attributes=dict(data.get("attributes") or {}),
        )


@dataclass
class UserMessage:
    """一轮对话中的用户输入。

    text 和 object 可以二选一：纯文本消息走 LLM 路由，对象消息用于记录
    用户当前点击的订单或商品，后续可以自动填槽位。
    """

    text: str | None = None
    object: MessageObject | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "object": self.object.to_dict() if self.object else None,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UserMessage":
        return cls(
            text=data.get("text"),
            object=MessageObject.from_dict(data.get("object")),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class BotMessage:
    """一轮对话中的机器人输出。

    bot_messages 是列表，因为同一轮用户输入可能产生多条回复，比如先说
    “好的，我们先处理退款”，再追问“请告诉我订单号”。
    """

    text: str | None = None
    object: MessageObject | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "object": self.object.to_dict() if self.object else None,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BotMessage":
        return cls(
            text=data.get("text"),
            object=MessageObject.from_dict(data.get("object")),
            metadata=dict(data.get("metadata") or {}),
        )
