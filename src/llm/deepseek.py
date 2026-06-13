"""DeepSeek Provider 实现"""

from __future__ import annotations

import json
from typing import Any, Optional

import httpx
from loguru import logger

from src.config.settings import settings
from src.llm.base import BaseLLMProvider


class DeepSeekProvider(BaseLLMProvider):
    """DeepSeek API 提供商

    基于 OpenAI 兼容接口，通过 HTTP 直接调用。
    """

    API_BASE = "https://api.deepseek.com"
    CHAT_ENDPOINT = "/chat/completions"

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 300,
    ):
        self._api_key = api_key or settings.deepseek_api_key
        self._base_url = (base_url or settings.deepseek_base_url).rstrip("/")
        self._model = model or settings.deepseek_chat_model
        self._timeout = timeout
        self._client = httpx.Client(timeout=timeout)

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        """生成文本"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        return self.generate_with_messages(
            messages, temperature=temperature, max_tokens=max_tokens
        )

    def generate_with_messages(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> str:
        """基于消息列表调用 DeepSeek API"""
        if not self._api_key:
            raise ValueError("DeepSeek API Key 未设置，请在 .env 中配置 DEEPSEEK_API_KEY")

        url = f"{self._base_url}{self.CHAT_ENDPOINT}"
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            logger.debug(f"调用 DeepSeek API ({self._model})")
            response = self._client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

            if "choices" not in data or not data["choices"]:
                raise ValueError(f"API 返回异常: {json.dumps(data, ensure_ascii=False)}")

            content = data["choices"][0].get("message", {}).get("content", "")
            logger.debug(f"DeepSeek 响应: {len(content)} 字符")
            return content

        except httpx.HTTPStatusError as e:
            logger.error(f"DeepSeek API HTTP 错误: {e.response.status_code} {e.response.text}")
            raise
        except httpx.TimeoutException:
            logger.error(f"DeepSeek API 超时 (>{self._timeout}s)")
            raise
        except Exception as e:
            logger.error(f"DeepSeek API 调用失败: {e}")
            raise

    def count_tokens(self, text: str) -> int:
        """简单估算 token 数量（中文≈1.5 token/字，英文≈1 token/词）"""
        chinese_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        other_chars = len(text) - chinese_chars
        return int(chinese_chars * 1.5 + other_chars * 0.25) + 10

    def close(self):
        """关闭 HTTP 连接"""
        if self._client:
            self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
