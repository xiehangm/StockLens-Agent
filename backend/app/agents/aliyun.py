from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx


class AliyunChatClient:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def build_messages(
        self,
        user_message: str,
        symbol: str | None,
        market_payload: dict[str, Any] | None,
    ) -> list[dict[str, str]]:
        market_context = "本轮没有提供行情数据。"
        if market_payload:
            market_context = json.dumps(market_payload, ensure_ascii=False)

        system_prompt = (
            "你是一个股票行情分析 Agent。你只能基于用户问题、已获取的行情数据、"
            "常见金融分析框架进行解释，必须明确风险，不承诺收益，不给出保证性结论。"
            "输出使用中文，结构清晰，包含：行情概览、关键价格/成交量信号、可能风险、后续观察点。"
        )
        user_prompt = (
            f"股票代码：{symbol or '未指定'}\n"
            f"行情数据：{market_context}\n\n"
            f"用户问题：{user_message}"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    async def stream_chat(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        if not self.api_key:
            raise RuntimeError("ALIYUN_API_KEY is not configured")

        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "temperature": 0.4,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line or line.startswith(":"):
                            continue
                        if not line.startswith("data:"):
                            continue
                        data = line.removeprefix("data:").strip()
                        if data == "[DONE]":
                            break
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        content = (
                            event.get("choices", [{}])[0]
                            .get("delta", {})
                            .get("content")
                        )
                        if content:
                            yield content
        except httpx.HTTPError as exc:
            raise RuntimeError("无法连接阿里云模型服务，请检查网络、百炼 API Key 或模型名称") from exc
