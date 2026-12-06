import { FormEvent, useEffect, useMemo, useState } from "react";

import {
  getLlmConnectionStatus,
  saveLlmConnection,
  testLlmConnection
} from "../lib/api";
import {
  inferProviderId,
  LLM_PROVIDERS
} from "../lib/llmProviders";

type LlmStatus = {
  configured: boolean;
  provider?: string;
  base_url: string;
  model: string;
  api_key_configured: boolean;
};

type Props = {
  load?: () => Promise<LlmStatus>;
  save?: (config: { base_url: string; model: string; api_key: string }) => Promise<LlmStatus>;
  test?: (config?: { base_url: string; model: string; api_key: string }) => Promise<{ ok: boolean; message: string }>;
};

const DEFAULT_PROVIDER = LLM_PROVIDERS[0];
const CUSTOM_PROVIDER = LLM_PROVIDERS[LLM_PROVIDERS.length - 1];

export function LlmConnectionPanel({
  load = getLlmConnectionStatus,
  save = saveLlmConnection,
  test = testLlmConnection
}: Props) {
  const [status, setStatus] = useState<LlmStatus | null>(null);
  const [providerId, setProviderId] = useState(DEFAULT_PROVIDER.id);
  const [baseUrl, setBaseUrl] = useState(DEFAULT_PROVIDER.baseUrl);
  const [model, setModel] = useState(DEFAULT_PROVIDER.models[0]);
  const [apiKey, setApiKey] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const selectedProvider = useMemo(
    () => LLM_PROVIDERS.find((item) => item.id === providerId) || CUSTOM_PROVIDER,
    [providerId]
  );

  useEffect(() => {
    load()
      .then((value) => {
        setStatus(value);
        setBaseUrl(value.base_url || DEFAULT_PROVIDER.baseUrl);
        setModel(value.model || DEFAULT_PROVIDER.models[0]);
        setProviderId(inferProviderId(value.base_url || ""));
      })
      .catch(() => setMessage("无法读取大模型连接配置。"));
  }, []);

  function handleProviderChange(nextId: string) {
    const provider = LLM_PROVIDERS.find((item) => item.id === nextId);
    if (!provider) return;
    setProviderId(nextId);
    if (provider.baseUrl) setBaseUrl(provider.baseUrl);
    if (provider.models.length) setModel(provider.models[0]);
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!baseUrl.trim() || !model.trim()) {
      setMessage("请填写 API 地址和模型名称。");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const updated = await save({
        base_url: baseUrl.trim(),
        model: model.trim(),
        api_key: apiKey
      });
      setStatus(updated);
      setApiKey("");
      setMessage("大模型配置已保存在本地。");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "保存失败，请检查 API 地址、模型名称和 Key。");
    } finally {
      setBusy(false);
    }
  }

  async function handleTest() {
    setBusy(true);
    setMessage("");
    try {
      const result = await test({
        base_url: baseUrl.trim(),
        model: model.trim(),
        api_key: apiKey
      });
      setMessage(result.message);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "连接失败，请检查 API 地址、模型和 Key。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel llm-connection-panel">
      <div className="panel-heading">
        <p className="eyebrow">LLM · OpenAI compatible</p>
        <h2>大模型连接</h2>
      </div>
      <p className="llm-connection-status">
        {status?.configured ? `已配置：${status.model}` : "尚未配置大模型 API Key"}
      </p>
      <form className="action-form" onSubmit={handleSave}>
        <label>
          服务商
          <select
            aria-label="大模型服务商"
            value={providerId}
            onChange={(event) => handleProviderChange(event.target.value)}
          >
            {LLM_PROVIDERS.map((provider) => (
              <option key={provider.id} value={provider.id}>{provider.name}</option>
            ))}
          </select>
        </label>
        <label>
          API 地址
          <input
            aria-label="API 地址"
            value={baseUrl}
            onChange={(event) => setBaseUrl(event.target.value)}
            placeholder="https://example.com/v1"
          />
        </label>
        <label>
          模型名称
          <input
            aria-label="模型名称"
            list="llm-model-options"
            value={model}
            onChange={(event) => setModel(event.target.value)}
            placeholder="直接填写服务商控制台里的模型 ID"
          />
          <datalist id="llm-model-options">
            {selectedProvider.models.map((item) => <option key={item} value={item} />)}
          </datalist>
        </label>
        <label>
          API Key
          <input
            aria-label="大模型 API Key"
            type="password"
            value={apiKey}
            onChange={(event) => setApiKey(event.target.value)}
            placeholder={status?.api_key_configured ? "已配置，留空则不修改" : "仅保存在本机"}
          />
        </label>
        {selectedProvider.note ? <p className="monitor-signal">{selectedProvider.note}</p> : null}
        <p className="monitor-signal">
          当前使用 OpenAI 兼容协议：工具会调用“API 地址/chat/completions”。
          国内外主流模型、聚合网关和本地推理服务都可通过这里接入。
        </p>
        <div className="llm-actions">
          <button className="button-primary" type="submit" disabled={busy}>
            {busy ? "处理中" : "保存配置"}
          </button>
          <button className="button-outline" type="button" onClick={handleTest} disabled={busy}>
            测试连接
          </button>
        </div>
      </form>
      {message ? <p className="monitor-signal">{message}</p> : null}
    </section>
  );
}
