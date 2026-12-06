import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { LlmConnectionPanel } from "../components/LlmConnectionPanel";

test("LLM panel supports popular providers and saves selected compatible endpoint", async () => {
  const load = vi.fn().mockResolvedValue({
    configured: true,
    base_url: "https://api.deepseek.com",
    model: "deepseek-chat",
    api_key_configured: true
  });
  const save = vi.fn().mockResolvedValue({
    configured: true,
    base_url: "https://api.openai.com/v1",
    model: "gpt-4.1",
    api_key_configured: true
  });
  const test = vi.fn().mockResolvedValue({ ok: true, message: "大模型连接成功" });

  render(<LlmConnectionPanel load={load} save={save} test={test} />);

  expect(await screen.findByText(/已配置：deepseek-chat/)).toBeInTheDocument();
  const provider = screen.getByLabelText("大模型服务商");
  expect(screen.getByRole("option", { name: "OpenAI" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "阿里云百炼 / 通义千问" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "火山方舟 / 豆包" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Kimi / 月之暗面" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "智谱 GLM" })).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "自定义 OpenAI 兼容接口" })).toBeInTheDocument();

  fireEvent.change(provider, { target: { value: "openai" } });
  expect(screen.getByLabelText("API 地址")).toHaveValue("https://api.openai.com/v1");

  fireEvent.change(screen.getByLabelText("模型名称"), { target: { value: "gpt-4.1" } });
  fireEvent.change(screen.getByLabelText("大模型 API Key"), {
    target: { value: "secret-key" }
  });
  fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

  await waitFor(() =>
    expect(save).toHaveBeenCalledWith({
      base_url: "https://api.openai.com/v1",
      model: "gpt-4.1",
      api_key: "secret-key"
    })
  );
  expect(screen.queryByDisplayValue("secret-key")).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "测试连接" }));
  expect(await screen.findByText("大模型连接成功")).toBeInTheDocument();
});

test("custom provider allows arbitrary compatible endpoint and model", async () => {
  const load = vi.fn().mockResolvedValue({
    configured: false,
    base_url: "http://127.0.0.1:11434/v1",
    model: "qwen3:32b",
    api_key_configured: false
  });
  const save = vi.fn().mockResolvedValue({
    configured: true,
    base_url: "http://my-gateway.local/v1",
    model: "my-private-model",
    api_key_configured: true
  });

  render(<LlmConnectionPanel load={load} save={save} test={vi.fn()} />);

  await waitFor(() => expect(load).toHaveBeenCalled());
  fireEvent.change(screen.getByLabelText("大模型服务商"), {
    target: { value: "custom" }
  });
  fireEvent.change(screen.getByLabelText("API 地址"), {
    target: { value: "http://my-gateway.local/v1" }
  });
  fireEvent.change(screen.getByLabelText("模型名称"), {
    target: { value: "my-private-model" }
  });
  fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

  await waitFor(() =>
    expect(save).toHaveBeenCalledWith({
      base_url: "http://my-gateway.local/v1",
      model: "my-private-model",
      api_key: ""
    })
  );
});

test("test connection uses the current unsaved form values", async () => {
  const load = vi.fn().mockResolvedValue({
    configured: false,
    base_url: "https://api.deepseek.com",
    model: "deepseek-chat",
    api_key_configured: false
  });
  const save = vi.fn();
  const test = vi.fn().mockResolvedValue({ ok: true, message: "连接成功" });

  render(<LlmConnectionPanel load={load} save={save} test={test} />);
  await waitFor(() => expect(load).toHaveBeenCalled());

  fireEvent.change(screen.getByLabelText("大模型服务商"), {
    target: { value: "kimi" }
  });
  fireEvent.change(screen.getByLabelText("模型名称"), {
    target: { value: "moonshot-v1-32k" }
  });
  fireEvent.change(screen.getByLabelText("大模型 API Key"), {
    target: { value: "new-form-key" }
  });
  fireEvent.click(screen.getByRole("button", { name: "测试连接" }));

  await waitFor(() =>
    expect(test).toHaveBeenCalledWith({
      base_url: "https://api.moonshot.cn/v1",
      model: "moonshot-v1-32k",
      api_key: "new-form-key"
    })
  );
  expect(save).not.toHaveBeenCalled();
});


test("save failure shows the backend explanation instead of a generic message", async () => {
  const load = vi.fn().mockResolvedValue({
    configured: true,
    base_url: "https://api.deepseek.com",
    model: "deepseek-chat",
    api_key_configured: true
  });
  const save = vi.fn().mockRejectedValue(
    new Error("切换服务商时必须填写当前服务商的 API Key，不能复用旧 Key")
  );

  render(<LlmConnectionPanel load={load} save={save} test={vi.fn()} />);
  await waitFor(() => expect(load).toHaveBeenCalled());
  fireEvent.change(screen.getByLabelText("大模型服务商"), {
    target: { value: "openai" }
  });
  fireEvent.click(screen.getByRole("button", { name: "保存配置" }));

  expect(
    await screen.findByText("切换服务商时必须填写当前服务商的 API Key，不能复用旧 Key")
  ).toBeInTheDocument();
});
