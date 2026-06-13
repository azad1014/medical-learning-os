"""LLM Service - 统一调用入口"""

from __future__ import annotations

from typing import Optional

from loguru import logger

from src.config.settings import settings
from src.llm.base import BaseLLMProvider
from src.llm.deepseek import DeepSeekProvider


class LLMService:
    """LLM 统一服务

    业务代码只能通过此服务调用 LLM，不得直接调用任何 Provider SDK。
    支持运行时切换 provider。
    """

    def __init__(self, provider: Optional[BaseLLMProvider] = None):
        self._provider = provider or self._create_default_provider()

    @staticmethod
    def _create_default_provider() -> BaseLLMProvider:
        """根据配置创建默认 Provider"""
        provider_name = settings.deepseek_chat_model if "deepseek" in str(settings.dict()) else "deepseek"
        # 默认使用 DeepSeek
        return DeepSeekProvider(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_chat_model,
        )

    def set_provider(self, provider: BaseLLMProvider):
        """切换 Provider"""
        self._provider = provider
        logger.info(f"LLM Provider 已切换至: {type(provider).__name__}")

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        """统一生成接口"""
        if not self._provider:
            raise RuntimeError("LLM Provider 未初始化")
        return self._provider.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def generate_with_messages(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        """基于消息列表生成"""
        if not self._provider:
            raise RuntimeError("LLM Provider 未初始化")
        return self._provider.generate_with_messages(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def extract_structured(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
    ) -> dict:
        """调用 LLM 并解析 JSON 响应"""
        import json

        response = self.generate(
            prompt=prompt,
            system_prompt=system_prompt or "你是一个医学影像学专家，请严格按JSON格式输出。",
            temperature=temperature,
            max_tokens=32768,
        )

        # 尝试提取 JSON（有时 LLM 会在 markdown 代码块中返回）
        try:
            # 尝试直接解析
            return json.loads(response)
        except json.JSONDecodeError:
            # 尝试从 markdown 代码块中提取
            import re
            json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", response)
            if json_match:
                try:
                    return json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass
            # 尝试从 { 开始 } 结尾提取
            brace_match = re.search(r"\{[\s\S]*\}", response)
            if brace_match:
                try:
                    return json.loads(brace_match.group(0))
                except json.JSONDecodeError:
                    pass
            try:
                depth = 0; start = -1; objs = []
                for idx, ch in enumerate(response):
                    if ch == "{":
                        if depth == 0: start = idx
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0 and start >= 0:
                            objs.append(response[start:idx+1])
                            start = -1
                if len(objs) == 1:
                    return json.loads(objs[0])
                elif len(objs) > 1:
                    return json.loads("[" + ",".join(objs) + "]")
            except:
                pass
            raise ValueError(f"无法解析 LLM 返回的 JSON: {response[:200]}")

    def close(self):
        """释放资源"""
        if self._provider and hasattr(self._provider, "close"):
            self._provider.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
