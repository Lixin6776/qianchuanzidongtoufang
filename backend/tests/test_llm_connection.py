from app.services.llm.base import LLMResponse


def test_llm_status_never_returns_api_key(client, monkeypatch):
    import app.api.llm_connection as module

    monkeypatch.setattr(module.settings, "llm_base_url", "https://llm.example/v1")
    monkeypatch.setattr(module.settings, "llm_model", "test-model")
    monkeypatch.setattr(module.settings, "llm_api_key", "secret-key")

    response = client.get("/api/llm-connection/status")

    assert response.status_code == 200
    assert response.json()["provider"] == "openai-compatible"
    assert response.json()["configured"] is True
    assert response.json()["api_key_configured"] is True
    assert "secret-key" not in response.text


def test_save_llm_connection_uses_local_configurator(client, monkeypatch):
    import app.api.llm_connection as module

    captured = {}

    def fake_save(settings, *, base_url, model, api_key="", path=None):
        captured.update(
            {
                "base_url": base_url,
                "model": model,
                "api_key": api_key,
            }
        )
        settings.llm_base_url = base_url
        settings.llm_model = model
        settings.llm_api_key = api_key or settings.llm_api_key

    monkeypatch.setattr(module, "save_llm_config", fake_save)
    response = client.post(
        "/api/llm-connection/config",
        json={
            "base_url": "https://llm.example/v1 ",
            "model": " test-model ",
            "api_key": " secret-key ",
        },
    )

    assert response.status_code == 200
    assert captured == {
        "base_url": "https://llm.example/v1",
        "model": "test-model",
        "api_key": "secret-key",
    }
    assert "secret-key" not in response.text


def test_test_llm_connection_uses_provider(client, monkeypatch):
    import app.api.llm_connection as module

    class FakeProvider:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        async def complete(self, messages, tools):
            return LLMResponse(content="OK")

    monkeypatch.setattr(module.settings, "llm_api_key", "secret-key")
    monkeypatch.setattr(module.settings, "llm_base_url", "https://llm.example/v1")
    monkeypatch.setattr(module.settings, "llm_model", "test-model")
    monkeypatch.setattr(module, "DeepSeekProvider", FakeProvider)

    response = client.post("/api/llm-connection/test")

    assert response.status_code == 200
    assert response.json()["ok"] is True

def test_test_llm_connection_uses_unsaved_form_config(client, monkeypatch):
    import app.api.llm_connection as module

    captured = {}

    class FakeProvider:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def complete(self, messages, tools):
            return LLMResponse(content="OK")

    monkeypatch.setattr(module, "DeepSeekProvider", FakeProvider)
    response = client.post(
        "/api/llm-connection/test",
        json={
            "base_url": "https://new-provider.example/v1",
            "model": "new-model",
            "api_key": "new-secret",
        },
    )

    assert response.status_code == 200
    assert captured == {
        "base_url": "https://new-provider.example/v1",
        "model": "new-model",
        "api_key": "new-secret",
    }
    assert "new-secret" not in response.text

import pytest


@pytest.mark.asyncio
async def test_openai_compatible_omits_empty_tools_and_temperature(monkeypatch):
    import app.services.llm.openai_compatible as module

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "OK"}}]}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers, json):
            captured.update({"url": url, "headers": headers, "json": json})
            return FakeResponse()

    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **_kwargs: FakeClient())
    provider = module.OpenAICompatibleProvider(
        base_url="https://llm.example/v1",
        api_key="secret-key",
        model="test-model",
    )

    response = await provider.complete([module.LLMMessage(role="user", content="只回复 OK")], [])

    assert response.content == "OK"
    assert captured["url"] == "https://llm.example/v1/chat/completions"
    assert captured["json"]["model"] == "test-model"
    assert "tools" not in captured["json"]
    assert "temperature" not in captured["json"]

def test_test_llm_connection_does_not_reuse_stored_key_for_different_provider(client, monkeypatch):
    import app.api.llm_connection as module

    monkeypatch.setattr(module.settings, "llm_base_url", "https://api.deepseek.com")
    monkeypatch.setattr(module.settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(module.settings, "llm_api_key", "old-provider-key")

    response = client.post(
        "/api/llm-connection/test",
        json={
            "base_url": "https://api.moonshot.cn/v1",
            "model": "moonshot-v1-32k",
            "api_key": "",
        },
    )

    assert response.status_code == 400
    assert "当前服务商" in response.json()["detail"]


def test_save_llm_connection_rejects_provider_switch_without_new_key(client, monkeypatch):
    import app.api.llm_connection as module

    monkeypatch.setattr(module.settings, "llm_base_url", "https://api.deepseek.com")
    monkeypatch.setattr(module.settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(module.settings, "llm_api_key", "old-provider-key")
    save_calls = []
    monkeypatch.setattr(module, "save_llm_config", lambda *args, **kwargs: save_calls.append(kwargs))

    response = client.post(
        "/api/llm-connection/config",
        json={
            "base_url": "https://api.moonshot.cn/v1",
            "model": "moonshot-v1-32k",
            "api_key": "",
        },
    )

    assert response.status_code == 400
    assert "当前服务商" in response.json()["detail"]
    assert save_calls == []


def test_test_llm_connection_allows_model_change_with_same_provider(client, monkeypatch):
    import app.api.llm_connection as module

    captured = {}

    class FakeProvider:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def complete(self, messages, tools):
            return LLMResponse(content="OK")

    monkeypatch.setattr(module.settings, "llm_base_url", "https://api.deepseek.com")
    monkeypatch.setattr(module.settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(module.settings, "llm_api_key", "same-provider-key")
    monkeypatch.setattr(module, "DeepSeekProvider", FakeProvider)

    response = client.post(
        "/api/llm-connection/test",
        json={
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-reasoner",
            "api_key": "",
        },
    )

    assert response.status_code == 200
    assert captured["model"] == "deepseek-reasoner"
    assert captured["api_key"] == "same-provider-key"


@pytest.mark.asyncio
async def test_openai_compatible_accepts_full_chat_completions_url(monkeypatch):
    import app.services.llm.openai_compatible as module

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "OK"}}]}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers, json):
            captured["url"] = url
            return FakeResponse()

    monkeypatch.setattr(module.httpx, "AsyncClient", lambda **_kwargs: FakeClient())
    provider = module.OpenAICompatibleProvider(
        base_url="https://llm.example/v1/chat/completions",
        api_key="secret-key",
        model="test-model",
    )

    await provider.complete([module.LLMMessage(role="user", content="只回复 OK")], [])

    assert captured["url"] == "https://llm.example/v1/chat/completions"


def test_test_llm_connection_treats_full_endpoint_as_same_provider(client, monkeypatch):
    import app.api.llm_connection as module

    class FakeProvider:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        async def complete(self, messages, tools):
            return LLMResponse(content="OK")

    monkeypatch.setattr(module.settings, "llm_base_url", "https://api.deepseek.com")
    monkeypatch.setattr(module.settings, "llm_model", "deepseek-chat")
    monkeypatch.setattr(module.settings, "llm_api_key", "same-provider-key")
    monkeypatch.setattr(module, "DeepSeekProvider", FakeProvider)

    response = client.post(
        "/api/llm-connection/test",
        json={
            "base_url": "https://api.deepseek.com/chat/completions",
            "model": "deepseek-chat",
            "api_key": "",
        },
    )

    assert response.status_code == 200
