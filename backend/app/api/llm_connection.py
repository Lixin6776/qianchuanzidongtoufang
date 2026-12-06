from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.services.llm.base import LLMMessage
from app.services.llm.deepseek import DeepSeekProvider
from app.services.llm_config import save_llm_config

router = APIRouter(prefix="/api/llm-connection", tags=["llm-connection"])


class LlmConfigRequest(BaseModel):
    base_url: str = Field(default="https://api.deepseek.com", min_length=1)
    model: str = Field(default="deepseek-chat", min_length=1)
    api_key: str = ""


class LlmTestRequest(BaseModel):
    base_url: str | None = None
    model: str | None = None
    api_key: str = ""


def _normalize_base_url(base_url: str) -> str:
    normalized = base_url.strip().rstrip("/")
    if normalized.endswith("/chat/completions"):
        normalized = normalized[: -len("/chat/completions")].rstrip("/")
    return normalized


def _is_local_endpoint(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"} or host.endswith(".local")


def _status() -> dict:
    key_required = not _is_local_endpoint(settings.llm_base_url)
    configured = bool(
        settings.llm_base_url
        and settings.llm_model
        and (settings.llm_api_key or not key_required)
    )
    return {
        "provider": "openai-compatible",
        "configured": configured,
        "base_url": settings.llm_base_url,
        "model": settings.llm_model,
        "api_key_configured": bool(settings.llm_api_key),
        "key_required": key_required,
    }


def _provider_error_detail(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        response = exc.response
        message = ""
        try:
            payload = response.json()
            if isinstance(payload, dict):
                error = payload.get("error")
                if isinstance(error, dict):
                    message = str(error.get("message") or error.get("code") or "")
                message = message or str(payload.get("message") or "")
        except Exception:  # noqa: BLE001
            message = ""
        message = message or response.text[:220].strip()
        return f"模型服务返回 {response.status_code}：{message or '服务拒绝请求，请检查模型和权限'}"
    if isinstance(exc, httpx.TimeoutException):
        return "连接模型服务超时，请检查本机网络、代理和 API 地址"
    if isinstance(exc, httpx.ConnectError):
        return "无法连接模型服务，请检查 API 地址、网络和本地服务是否启动"
    return f"模型连接失败：{type(exc).__name__}"


@router.get("/status")
def llm_connection_status() -> dict:
    return _status()


@router.post("/config")
def save_llm_connection(payload: LlmConfigRequest) -> dict:
    base_url = payload.base_url.strip()
    supplied_key = payload.api_key.strip()
    normalized_base_url = _normalize_base_url(base_url)
    saved_base_url = _normalize_base_url(settings.llm_base_url)
    if (
        normalized_base_url != saved_base_url
        and not supplied_key
        and not _is_local_endpoint(base_url)
    ):
        raise HTTPException(
            status_code=400,
            detail="切换服务商时必须填写当前服务商的 API Key，不能复用旧 Key",
        )
    save_llm_config(
        settings,
        base_url=base_url,
        model=payload.model.strip(),
        api_key=supplied_key,
    )
    return _status()


@router.post("/test")
async def test_llm_connection(payload: LlmTestRequest | None = None) -> dict:
    base_url = (payload.base_url if payload and payload.base_url else settings.llm_base_url).strip()
    model = (payload.model if payload and payload.model else settings.llm_model).strip()
    supplied_key = payload.api_key.strip() if payload and payload.api_key else ""
    normalized_base_url = _normalize_base_url(base_url)
    saved_base_url = _normalize_base_url(settings.llm_base_url)
    testing_different_provider = bool(payload and normalized_base_url != saved_base_url)
    if testing_different_provider and not supplied_key and not _is_local_endpoint(base_url):
        raise HTTPException(
            status_code=400,
            detail="请填写当前服务商的 API Key，不能复用旧服务商的 Key",
        )
    api_key = supplied_key or settings.llm_api_key
    if not base_url or not model:
        raise HTTPException(status_code=400, detail="请先填写 API 地址和模型名称")
    if not api_key and not _is_local_endpoint(base_url):
        raise HTTPException(status_code=400, detail="请先配置大模型 API Key")
    provider = DeepSeekProvider(
        base_url=base_url,
        api_key=api_key,
        model=model,
    )
    try:
        await provider.complete(
            [LLMMessage(role="user", content="只回复 OK")],
            tools=[],
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=_provider_error_detail(exc)) from exc
    return {"ok": True, "message": "大模型连接成功"}
