import httpx

from app.services.llm.base import LLMMessage, LLMResponse


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        normalized = base_url.strip().rstrip("/")
        if normalized.endswith("/chat/completions"):
            normalized = normalized[: -len("/chat/completions")].rstrip("/")
        self.base_url = normalized
        self.api_key = api_key
        self.model = model

    async def complete(self, messages: list[LLMMessage], tools: list[dict]) -> LLMResponse:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [message.model_dump() for message in messages],
        }
        if tools:
            payload["tools"] = tools
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"].get("content")
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text") or "")
                    for part in content
                    if isinstance(part, dict)
                )
            if not isinstance(content, str) or not content.strip():
                raise ValueError("模型返回内容为空或格式不兼容")
            return LLMResponse(content=content)
