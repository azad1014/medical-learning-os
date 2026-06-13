"""LLM Provider 抽象基类"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional


class BaseLLMProvider(ABC):
    """LLM 供应商抽象基类"""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        """生成文本"""
        ...

    @abstractmethod
    def generate_with_messages(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        """基于消息列表生成文本"""
        ...

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """估算 token 数量"""
        ...
