export type LlmProviderPreset = {
  id: string;
  name: string;
  baseUrl: string;
  models: string[];
  note?: string;
};

export const LLM_PROVIDERS: LlmProviderPreset[] = [
  {
    id: "deepseek",
    name: "DeepSeek",
    baseUrl: "https://api.deepseek.com",
    models: ["deepseek-chat", "deepseek-reasoner", "deepseek-v4-flash", "deepseek-v4-pro"]
  },
  {
    id: "openai",
    name: "OpenAI",
    baseUrl: "https://api.openai.com/v1",
    models: ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "gpt-4o-mini", "o3", "o4-mini"]
  },
  {
    id: "qwen",
    name: "阿里云百炼 / 通义千问",
    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    models: ["qwen-max", "qwen-plus", "qwen-turbo", "qwen3-235b-a22b", "qwen2.5-72b-instruct"]
  },
  {
    id: "doubao",
    name: "火山方舟 / 豆包",
    baseUrl: "https://ark.cn-beijing.volces.com/api/v3",
    models: ["doubao-seed-1-6-250615", "doubao-1-5-pro-32k-250115", "doubao-1-5-lite-32k-250115"],
    note: "火山方舟通常要求填写推理接入点 ID（ep-...）；也可以直接填控制台给出的模型 ID。"
  },
  {
    id: "kimi",
    name: "Kimi / 月之暗面",
    baseUrl: "https://api.moonshot.cn/v1",
    models: ["kimi-k2-0905-preview", "kimi-k2-turbo-preview", "moonshot-v1-128k", "moonshot-v1-32k"]
  },
  {
    id: "zhipu",
    name: "智谱 GLM",
    baseUrl: "https://open.bigmodel.cn/api/paas/v4",
    models: ["glm-4.5", "glm-4.5-air", "glm-4-plus", "glm-4-flash"]
  },
  {
    id: "minimax",
    name: "MiniMax",
    baseUrl: "https://api.minimax.chat/v1",
    models: ["MiniMax-Text-01", "abab6.5s-chat", "abab6.5-chat"]
  },
  {
    id: "baidu",
    name: "百度智能云 / 文心",
    baseUrl: "https://qianfan.baidubce.com/v2",
    models: ["ernie-4.5-turbo-128k", "ernie-4.0-8k", "ernie-speed-128k"]
  },
  {
    id: "hunyuan",
    name: "腾讯混元",
    baseUrl: "https://api.hunyuan.cloud.tencent.com/v1",
    models: ["hunyuan-turbos-latest", "hunyuan-pro", "hunyuan-lite"]
  },
  {
    id: "spark",
    name: "科大讯飞星火",
    baseUrl: "https://spark-api-open.xf-yun.com/v1",
    models: ["4.0Ultra", "4.0Turbo", "generalv3.5"]
  },  {
    id: "stepfun",
    name: "阶跃星辰 StepFun",
    baseUrl: "https://api.stepfun.com/v1",
    models: ["step-2-16k", "step-1-flash", "step-1-128k"]
  },
  {
    id: "sensenova",
    name: "商汤日日新 SenseNova",
    baseUrl: "https://api.sensenova.cn/compatible-mode/v1",
    models: ["SenseChat-5", "SenseChat-Turbo", "SenseChat-5-Cantonese"]
  },
  {
    id: "yi",
    name: "零一万物 Yi",
    baseUrl: "https://api.lingyiwanwu.com/v1",
    models: ["yi-lightning", "yi-large", "yi-medium"]
  },
  {
    id: "baichuan",
    name: "百川智能 Baichuan",
    baseUrl: "https://api.baichuan-ai.com/v1",
    models: ["Baichuan4", "Baichuan3-Turbo", "Baichuan3-Turbo-128k"]
  },
  {
    id: "siliconflow",
    name: "硅基流动 SiliconFlow",
    baseUrl: "https://api.siliconflow.cn/v1",
    models: ["deepseek-ai/DeepSeek-V3", "Qwen/Qwen3-235B-A22B", "Qwen/Qwen3-32B", "meta-llama/Llama-3.3-70B-Instruct"]
  },
  {
    id: "openrouter",
    name: "OpenRouter（聚合 Claude/Gemini/GPT 等）",
    baseUrl: "https://openrouter.ai/api/v1",
    models: ["openai/gpt-4.1", "anthropic/claude-sonnet-4", "google/gemini-2.5-pro", "deepseek/deepseek-chat"]
  },
  {
    id: "groq",
    name: "Groq",
    baseUrl: "https://api.groq.com/openai/v1",
    models: ["llama-3.3-70b-versatile", "qwen/qwen3-32b", "moonshotai/kimi-k2-instruct"]
  },
  {
    id: "xai",
    name: "xAI Grok",
    baseUrl: "https://api.x.ai/v1",
    models: ["grok-4", "grok-3", "grok-3-mini"]
  },
  {
    id: "mistral",
    name: "Mistral AI",
    baseUrl: "https://api.mistral.ai/v1",
    models: ["mistral-large-latest", "mistral-small-latest", "codestral-latest"]
  },
  {
    id: "together",
    name: "Together AI",
    baseUrl: "https://api.together.xyz/v1",
    models: ["meta-llama/Llama-3.3-70B-Instruct-Turbo", "deepseek-ai/DeepSeek-V3"]
  },
  {
    id: "fireworks",
    name: "Fireworks AI",
    baseUrl: "https://api.fireworks.ai/inference/v1",
    models: ["accounts/fireworks/models/llama-v3p3-70b-instruct"]
  },
  {
    id: "gemini",
    name: "Google Gemini（OpenAI 兼容）",
    baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai",
    models: ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash"]
  },
  {
    id: "ollama",
    name: "本地 Ollama",
    baseUrl: "http://127.0.0.1:11434/v1",
    models: ["qwen3:32b", "deepseek-r1:32b", "llama3.3:70b"],
    note: "本地模型不需要真实 API Key，可填 ollama；是否可用取决于本机已经拉取的模型。"
  },
  {
    id: "lmstudio",
    name: "本地 LM Studio",
    baseUrl: "http://127.0.0.1:1234/v1",
    models: ["local-model"],
    note: "LM Studio 需要开启 Local Server；模型名以当前加载的模型为准。"
  },
  {
    id: "custom",
    name: "自定义 OpenAI 兼容接口",
    baseUrl: "",
    models: [],
    note: "支持任何实现 /chat/completions 的网关、代理或企业私有模型。"
  }
];

export function normalizeProviderUrl(value: string): string {
  return value.trim().replace(/\/+$/, "").toLowerCase();
}

export function inferProviderId(baseUrl: string): string {
  const normalized = normalizeProviderUrl(baseUrl);
  return (
    LLM_PROVIDERS.find(
      (provider) => normalizeProviderUrl(provider.baseUrl) === normalized
    )?.id || "custom"
  );
}