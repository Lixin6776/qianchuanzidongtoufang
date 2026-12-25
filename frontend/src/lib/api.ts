const currentPort = window.location.port;
const API_BASE =
  currentPort === "5173"
    ? "http://127.0.0.1:8000"
    : currentPort === "5174"
      ? "http://127.0.0.1:8001"
      : window.location.origin;

// 连接状态有多个组件会定时读取；短缓存 + in-flight 去重，避免同一时刻打多份请求。
const getCache = new Map<string, { at: number; value: unknown }>();
const getInFlight = new Map<string, Promise<unknown>>();

async function cachedGet<T>(path: string, ttlMs = 20_000): Promise<T> {
  const now = Date.now();
  const cached = getCache.get(path);
  if (cached && now - cached.at < ttlMs) return cached.value as T;
  const pending = getInFlight.get(path);
  if (pending) return pending as Promise<T>;
  const request = fetch(`${API_BASE}${path}`)
    .then(async (response) => {
      if (!response.ok) throw new Error(`Failed to load ${path}`);
      const value = (await response.json()) as T;
      getCache.set(path, { at: Date.now(), value });
      return value;
    })
    .finally(() => getInFlight.delete(path));
  getInFlight.set(path, request);
  return request;
}

function clearGetCache(...paths: string[]): void {
  if (!paths.length) { getCache.clear(); return; }
  paths.forEach((path) => getCache.delete(path));
}

export function clearApiGetCacheForTests(): void {
  clearGetCache();
  getInFlight.clear();
}

export async function getActiveProfile() {
  const response = await fetch(`${API_BASE}/api/profiles/active`);
  if (!response.ok) throw new Error("Failed to load strategy profile");
  return response.json();
}

export async function sendChat(message: string, images: string[] = []) {
  const response = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, images })
  });
  if (!response.ok) throw new Error("Chat request failed");
  return response.json();
}

/**
 * 全局单例 SSE。
 *
 * 每次组件挂载都新建 EventSource 会把浏览器的同源连接占满（HTTP/1.1 每源 6 条），
 * 之后所有请求都会排队卡死。这里保证每个地址只保留一条长连接。
 */
const sseListeners = new Map<string, Set<(event: unknown) => void>>();
const sseSources = new Map<string, EventSource>();

function subscribeSse(
  path: string,
  eventName: string,
  onEvent: (event: unknown) => void
): () => void {
  let listeners = sseListeners.get(path);
  if (!listeners) {
    listeners = new Set();
    sseListeners.set(path, listeners);
  }
  listeners.add(onEvent);

  if (!sseSources.has(path)) {
    const source = new EventSource(`${API_BASE}${path}`);
    source.addEventListener(eventName, (event) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse((event as MessageEvent).data);
      } catch {
        return;
      }
      const current = sseListeners.get(path);
      if (current) current.forEach((fn) => fn(parsed));
    });
    sseSources.set(path, source);
  }

  return () => {
    const current = sseListeners.get(path);
    if (!current) return;
    current.delete(onEvent);
    // 注意：故意不关闭 source，保持全局唯一的一条长连接
  };
}

export function connectMonitor(onEvent: (event: unknown) => void) {
  return subscribeSse("/api/monitor/events", "monitor", onEvent);
}
export async function createActionConfirmation(action: {
  action_name: string;
  target_id: string;
  params: Record<string, unknown>;
}) {
  const response = await fetch(`${API_BASE}/api/actions/confirmations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action })
  });
  if (!response.ok) throw new Error("Confirmation creation failed");
  return response.json();
}

export async function executeActionConfirmation(confirmationId: string) {
  const response = await fetch(
    `${API_BASE}/api/actions/confirmations/${confirmationId}/execute`,
    { method: "POST" }
  );
  if (!response.ok) throw new Error("Action execution failed");
  return response.json();
}

export async function getExecutionJobs() {
  const response = await fetch(`${API_BASE}/api/actions/jobs`);
  if (!response.ok) throw new Error("Failed to load execution jobs");
  return response.json();
}
export async function previewAction(action: {
  action_name: string;
  target_id: string;
  params: Record<string, unknown>;
}) {
  const response = await fetch(`${API_BASE}/api/actions/preview`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action })
  });
  if (!response.ok) throw new Error("Action preview failed");
  return response.json();
}
export async function getLearningCases() {
  const response = await fetch(`${API_BASE}/api/learning/cases`);
  if (!response.ok) throw new Error("Failed to load learning cases");
  return response.json();
}

export async function getLearningEvaluations() {
  const response = await fetch(`${API_BASE}/api/learning/evaluations`);
  if (!response.ok) throw new Error("Failed to load evaluations");
  return response.json();
}

export async function getLearningSuggestions() {
  const response = await fetch(`${API_BASE}/api/learning/suggestions`);
  if (!response.ok) throw new Error("Failed to load suggestions");
  return response.json();
}

export async function generateLearningSuggestions() {
  const response = await fetch(`${API_BASE}/api/learning/suggestions/generate`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to generate suggestions");
  return response.json();
}

export async function decideLearningSuggestion(id: string, decision: "accept" | "reject", reason = "") {
  const response = await fetch(`${API_BASE}/api/learning/suggestions/${id}/${decision}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason })
  });
  if (!response.ok) throw new Error("Suggestion decision failed");
  return response.json();
}

export async function activateLearningSuggestion(id: string) {
  const response = await fetch(`${API_BASE}/api/learning/suggestions/${id}/activate`, {
    method: "POST"
  });
  if (!response.ok) throw new Error("Suggestion activation failed");
  return response.json();
}

export async function evaluateLearningSuggestion(id: string) {
  const response = await fetch(`${API_BASE}/api/learning/suggestions/${id}/evaluate`, {
    method: "POST"
  });
  if (!response.ok) throw new Error("Suggestion evaluation failed");
  return response.json();
}

export async function keepLearningSuggestion(id: string, reason = "") {
  const response = await fetch(`${API_BASE}/api/learning/suggestions/${id}/keep`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason })
  });
  if (!response.ok) throw new Error("Suggestion keep failed");
  return response.json();
}

export async function rollbackLearningSuggestion(id: string, reason = "") {
  const response = await fetch(`${API_BASE}/api/learning/suggestions/${id}/rollback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason })
  });
  if (!response.ok) throw new Error("Suggestion rollback failed");
  return response.json();
}

export async function getExecutionFeedback() {
  const response = await fetch(`${API_BASE}/api/learning/execution-cases`);
  if (!response.ok) throw new Error("Failed to load execution feedback");
  return response.json();
}

export async function getOpsTasks() {
  const response = await fetch(`${API_BASE}/api/ops-tasks`);
  if (!response.ok) throw new Error("Failed to load ops tasks");
  return response.json();
}

export async function createOpsTask(payload: Record<string, unknown>) {
  const response = await fetch(`${API_BASE}/api/ops-tasks`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error("Ops task creation failed");
  return response.json();
}

export async function createOpsTaskFromLiveWatch(reportId: string, priorityIndex = 0) {
  const response = await fetch(
    `${API_BASE}/api/ops-tasks/from-live-watch/${reportId}?priority_index=${priorityIndex}`,
    { method: "POST" }
  );
  if (!response.ok) throw new Error("Live watch task creation failed");
  return response.json();
}

export async function updateOpsTask(id: string, payload: Record<string, unknown>) {
  const response = await fetch(`${API_BASE}/api/ops-tasks/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error("Ops task update failed");
  return response.json();
}
export type DecisionLearningAction = {
  action: string;
  positive: number;
  negative: number;
  inconclusive: number;
  blocked: number;
  evaluated: number;
  positive_rate: number | null;
  confidence: "insufficient" | "low" | "medium" | "high" | string;
  recommendation: string;
};

export type DecisionLearningSummary = {
  positive: number;
  negative: number;
  inconclusive: number;
  blocked: number;
  evaluated: number;
  min_sample: number;
  actions: DecisionLearningAction[];
  note: string;
};

export async function getDecisionLearningSummary(): Promise<DecisionLearningSummary> {
  const response = await fetch(`${API_BASE}/api/ops-tasks/learning-summary`);
  if (!response.ok) throw new Error("Failed to load decision learning summary");
  return response.json();
}


export type ApiConnectionStatus = {
  configured: boolean;
  provider_preference: "api" | "cdp";
  base_url: string;
  app_id: string;
  advertiser_id: number;
  token_expires_at: number;
  has_secret: boolean;
  has_access_token: boolean;
  has_refresh_token: boolean;
};

export type ApiConnectionConfig = {
  base_url: string;
  app_id: string;
  app_secret: string;
  access_token: string;
  refresh_token: string;
  advertiser_id: number;
};

export async function getApiConnectionStatus(): Promise<ApiConnectionStatus> {
  return cachedGet<ApiConnectionStatus>("/api/api-connection/status");
}

export async function saveApiConnection(
  config: ApiConnectionConfig
): Promise<ApiConnectionStatus> {
  const response = await fetch(`${API_BASE}/api/api-connection/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config)
  });
  if (!response.ok) throw new Error("Failed to save API connection");
  clearGetCache("/api/api-connection/status");
  return response.json();
}

export async function testApiConnection(): Promise<{ ok: boolean; message: string }> {
  const response = await fetch(`${API_BASE}/api/api-connection/test`, { method: "POST" });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.detail || "API 连接测试失败");
  }
  return body;
}

export async function getOpsOutcomeCases(limit = 100) {
  const response = await fetch(`${API_BASE}/api/ops-outcome/cases?limit=${limit}`);
  if (!response.ok) throw new Error("Failed to load ops cases");
  return response.json();
}

export function opsCasesCsvUrl(): string {
  return `${API_BASE}/api/ops-outcome/cases.csv`;
}

export async function getOpsScenarios() {
  const response = await fetch(`${API_BASE}/api/ops-outcome/scenarios`);
  if (!response.ok) throw new Error("Failed to load scenarios");
  return response.json();
}

export async function getOpsOutcomeOverview() {
  const response = await fetch(`${API_BASE}/api/ops-outcome/overview`);
  if (!response.ok) throw new Error("Failed to load asset overview");
  return response.json();
}

export async function getOpsOutcomeSnapshots() {
  const response = await fetch(`${API_BASE}/api/ops-outcome/snapshots`);
  if (!response.ok) throw new Error("Failed to load asset snapshots");
  return response.json();
}

export async function getOpsOutcome() {
  const response = await fetch(`${API_BASE}/api/ops-outcome`);
  if (!response.ok) throw new Error("Failed to load ops outcome");
  return response.json();
}

export async function getCurrentPlanSnapshot() {
  const response = await fetch(`${API_BASE}/api/plans/current`);
  if (!response.ok) throw new Error("Failed to load current plan snapshot");
  return response.json();
}

export async function getLlmConnectionStatus() {
  const response = await fetch(`${API_BASE}/api/llm-connection/status`);
  if (!response.ok) throw new Error("Failed to load LLM connection status");
  return response.json();
}

export async function saveLlmConnection(config: {
  base_url: string;
  model: string;
  api_key: string;
}) {
  const response = await fetch(`${API_BASE}/api/llm-connection/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config)
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(payload?.detail || "Failed to save LLM connection");
  }
  return response.json();
}

export async function testLlmConnection(config?: {
  base_url: string;
  model: string;
  api_key: string;
}) {
  const response = await fetch(`${API_BASE}/api/llm-connection/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config || {})
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(payload?.detail || "LLM connection test failed");
  }
  return response.json();
}

export async function createStrategyProfile(profile: {
  name: string;
  business_direction: string;
  primary_objective: string;
  secondary_objectives?: string[];
  hard_constraints?: Record<string, unknown>;
  monitoring_config?: Record<string, unknown>;
  allowed_actions?: string[];
  notification_policy?: Record<string, unknown>;
}) {
  const response = await fetch(`${API_BASE}/api/profiles/versions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile)
  });
  if (!response.ok) throw new Error("Failed to create strategy profile");
  return response.json();
}

export async function getLiveReviews() {
  const response = await fetch(`${API_BASE}/api/reviews`);
  if (!response.ok) throw new Error("Failed to load live reviews");
  return response.json();
}

export async function getLatestLiveReview() {
  const response = await fetch(`${API_BASE}/api/reviews/latest`);
  if (!response.ok) throw new Error("Failed to load latest live review");
  return response.json();
}
export async function getMaterialAnalyses() {
  const response = await fetch(`${API_BASE}/api/material-analyses`);
  if (!response.ok) throw new Error("Failed to load material analyses");
  return response.json();
}

export async function generateMaterialAnalysis() {
  const response = await fetch(`${API_BASE}/api/material-analyses/generate`, {
    method: "POST"
  });
  if (!response.ok) throw new Error("Material analysis generation failed");
  return response.json();
}

// --- 自定义复盘框架 ---------------------------------------------------------

export type ReviewFrameworkScope = "live_review" | "material_review";

export type ReviewFrameworkOverview = {
  scope: ReviewFrameworkScope | string;
  label: string;
  mode: "default" | "custom" | string;
  active_count: number;
  files: KnowledgeFile[];
  notice: string;
};

export async function getReviewFramework(scope: ReviewFrameworkScope): Promise<ReviewFrameworkOverview> {
  return cachedGet<ReviewFrameworkOverview>(`/api/review-frameworks/${scope}`);
}

export async function uploadReviewFrameworkFile(
  scope: ReviewFrameworkScope,
  payload: {
    name: string;
    content_base64: string;
    content_type: string;
  }
): Promise<KnowledgeFile> {
  const response = await fetch(`${API_BASE}/api/review-frameworks/${scope}/files`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error("Review framework upload failed");
  clearGetCache(`/api/review-frameworks/${scope}`, "/api/review-frameworks");
  return response.json();
}

export async function updateReviewFrameworkFileEnabled(
  scope: ReviewFrameworkScope,
  id: string,
  enabled: boolean
): Promise<KnowledgeFile> {
  const response = await fetch(`${API_BASE}/api/review-frameworks/${scope}/files/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled })
  });
  if (!response.ok) throw new Error("Review framework update failed");
  clearGetCache(`/api/review-frameworks/${scope}`, "/api/review-frameworks");
  return response.json();
}

export async function deleteReviewFrameworkFile(
  scope: ReviewFrameworkScope,
  id: string
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/review-frameworks/${scope}/files/${id}`, {
    method: "DELETE"
  });
  if (!response.ok) throw new Error("Review framework delete failed");
  clearGetCache(`/api/review-frameworks/${scope}`, "/api/review-frameworks");
}
export async function getMaterialExperiments() {
  const response = await fetch(`${API_BASE}/api/material-experiments`);
  if (!response.ok) throw new Error("Failed to load material experiments");
  return response.json();
}

export async function createMaterialExperiment(payload: Record<string, unknown>) {
  const response = await fetch(`${API_BASE}/api/material-experiments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error("Material experiment creation failed");
  return response.json();
}

export async function startMaterialExperiment(id: string) {
  const response = await fetch(`${API_BASE}/api/material-experiments/${id}/start`, { method: "POST" });
  if (!response.ok) throw new Error("Material experiment start failed");
  return response.json();
}

export async function evaluateMaterialExperiment(id: string) {
  const response = await fetch(`${API_BASE}/api/material-experiments/${id}/evaluate`, { method: "POST" });
  if (!response.ok) throw new Error("Material experiment evaluation failed");
  return response.json();
}

export async function stopMaterialExperiment(id: string, reason = "") {
  const response = await fetch(`${API_BASE}/api/material-experiments/${id}/stop`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason })
  });
  if (!response.ok) throw new Error("Material experiment stop failed");
  return response.json();
}

export function connectNotifications(onEvent: (event: unknown) => void) {
  return subscribeSse("/api/notifications/events", "notification", onEvent);
}


export async function getFeishuStatus() {
  const response = await fetch(`${API_BASE}/api/feishu/status`);
  if (!response.ok) throw new Error("Failed to load Feishu status");
  return response.json();
}

export async function saveFeishuConfig(config: {
  webhook_url: string;
  secret: string;
  enabled: boolean;
  auto_send_live_review: boolean;
  auto_send_material_analysis: boolean;
}) {
  const response = await fetch(`${API_BASE}/api/feishu/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config)
  });
  if (!response.ok) throw new Error("Failed to save Feishu config");
  return response.json();
}

export async function testFeishuConnection() {
  const response = await fetch(`${API_BASE}/api/feishu/test`, {
    method: "POST"
  });
  if (!response.ok) throw new Error("Feishu connection test failed");
  return response.json();
}


export async function startFeishuLogin() {
  const response = await fetch(`${API_BASE}/api/feishu/login/start`, {
    method: "POST"
  });
  if (!response.ok) throw new Error("Failed to start Feishu login");
  return response.json();
}

export async function getFeishuLoginStatus() {
  const response = await fetch(`${API_BASE}/api/feishu/login/status`);
  if (!response.ok) throw new Error("Failed to load Feishu login status");
  return response.json();
}

export type LiveWatchStatus = {
  running: boolean;
  /** 用户「想不想让它跑」。关窗口/关机不算停止，只有点停止才变 false */
  desired_running?: boolean;
  /** 想跑但没在跑 = 断开，需要点「恢复盯盘」 */
  interrupted?: boolean;
  /** 离上一次成功读取过去了多少秒 */
  gap_seconds?: number | null;
  last_tick_at?: string;
  last_report_at?: string;
  room_name?: string | null;
  live_started_at?: string | null;
  last_error?: string;
  consecutive_failures?: number;
  session_state?: "live" | "not-live" | "unknown" | string;
  interval_seconds: number;
  tick_count: number;
  last_run: string;
  reports: number;
  latest?: LiveWatchReport | null;
  resumed?: boolean;
  resume_note?: string;
};

export type CdpConnectionStatus = {
  endpoint: string;
  connected: boolean;
  browser: string | null;
  pages: number;
  qianchuan_pages: number;
  error: string | null;
  launched?: boolean;
  chrome_found?: boolean;
  profile?: string | null;
  profile_kind?: string | null;
  needs_login?: boolean;
  needs_chrome_restart?: boolean;
  mode_used?: string;
  message?: string;
  account_history_job_id?: string;
  account_history_error?: string;
};

export type LivePriorityAction = {
  rank: number;
  severity: "critical" | "high" | "medium" | "low" | string;
  problem: string;
  action: string;
  action_title?: string;
  steps?: string[];
  success_criteria?: string;
  stop_condition?: string;
  verify_minutes: number;
};

export type LiveWatchDataQuality = {
  status: "good" | "partial" | "stale" | "unconfirmed" | "invalid";
  label?: string;
  freshness: string;
  captured_at: string;
  source?: string;
  source_confirmed: boolean;
  session_confirmed: boolean;
  session_status?: string | null;
  fields_present: number;
  fields_total: number;
  missing_fields: string[];
  issues: string[];
  average_online_viewers?: number | null;
  average_online_samples?: number;
  average_online_window_start?: string | null;
  average_online_window_end?: string | null;
};

export type LiveWatchReport = {
  id: string;
  created_at: string;
  captured_at?: string | null;
  level: string;
  source: string;
  roi: number | null;
  spend: number;
  gmv: number;
  gpm: number | null;
  cpm?: number | null;
  online_viewers: number;
  average_online_viewers?: number | null;
  online_samples?: number;
  online_window_start?: string | null;
  online_window_end?: string | null;
  data_quality?: LiveWatchDataQuality | null;
  orders: number;
  spend_delta: number | null;
  roi_target: number | null;
  exposure_view_rate?: number | null;
  view_conversion_rate?: number | null;
  views?: number | null;
  room_name?: string | null;
  live_started_at?: string | null;
  live_room_id?: string | null;
  session_status?: string | null;
  note?: string | null;
  verify_passed?: boolean | null;
  problems: string[];
  adjustments: string[];
  priority_actions?: LivePriorityAction[];
  operations: Array<{
    job_id: string;
    action_name: string;
    status: string;
    created_at: string;
  }>;
  report_markdown: string;
};

export async function getLiveWatchStatus(): Promise<LiveWatchStatus> {
  const response = await fetch(`${API_BASE}/api/live-watch/status`);
  if (!response.ok) throw new Error("Failed to load live watch status");
  return response.json();
}

export async function startLiveWatch(): Promise<LiveWatchStatus> {
  const response = await fetch(`${API_BASE}/api/live-watch/start`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to start live watch");
  return response.json();
}

export async function resumeLiveWatch(): Promise<LiveWatchStatus> {
  const response = await fetch(`${API_BASE}/api/live-watch/resume`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to resume live watch");
  return response.json();
}

export async function getCdpConnection(): Promise<CdpConnectionStatus> {
  return cachedGet<CdpConnectionStatus>("/api/live-watch/connection");
}

export async function connectCdp(
  mode: "auto" | "default" | "assistant" = "auto"
): Promise<CdpConnectionStatus> {
  const response = await fetch(
    `${API_BASE}/api/live-watch/connection/connect?mode=${mode}`,
    { method: "POST" }
  );
  if (!response.ok) throw new Error("Failed to connect data source");
  clearGetCache("/api/live-watch/connection", "/api/api-connection/status");
  const result = (await response.json()) as CdpConnectionStatus;
  if (result.connected && !result.needs_login && (result.qianchuan_pages ?? 0) > 0) {
    try {
      const job = await startAccountHistoryBootstrap(false);
      result.account_history_job_id = job.id;
    } catch (error) {
      result.account_history_error =
        error instanceof Error ? error.message : "账户近60天数据读取启动失败";
    }
  }
  return result;
}

export async function heartbeatLiveWatch(): Promise<LiveWatchStatus> {
  const response = await fetch(`${API_BASE}/api/live-watch/heartbeat`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to heartbeat live watch");
  return response.json();
}

export async function stopLiveWatch(): Promise<LiveWatchStatus> {
  const response = await fetch(`${API_BASE}/api/live-watch/stop`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to stop live watch");
  return response.json();
}

export type LiveWatchTickResult =
  | LiveWatchReport
  | { session_state: "not-live"; status: "not-live"; message: string; tick_at: string };

export async function tickLiveWatch(): Promise<LiveWatchTickResult> {
  const response = await fetch(`${API_BASE}/api/live-watch/tick`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to run live watch tick");
  return response.json();
}

export async function getLiveWatchLogs(limit = 30): Promise<LiveWatchReport[]> {
  const response = await fetch(`${API_BASE}/api/live-watch/logs?limit=${limit}`);
  if (!response.ok) throw new Error("Failed to load live watch logs");
  return response.json();
}

// --- 直播运营助手（跨场次保留的运营对话）-----------------------------------

export type OpsChatMessage = {
  id: string;
  created_at: string;
  day?: string;
  role: "user" | "assistant";
  kind?: "briefing" | "review" | "chat";
  content: string;
  meta?: { images?: string[] };
};

/** 聊天里图片地址是后端相对路径，拼成可直接给 <img src> 用的完整地址。 */
export function opsChatImageUrl(path: string): string {
  return /^https?:/i.test(path) ? path : `${API_BASE}${path}`;
}

export async function getOpsChatMessages(limit = 100): Promise<OpsChatMessage[]> {
  const response = await fetch(`${API_BASE}/api/ops-chat/messages?limit=${limit}`);
  if (!response.ok) throw new Error("Failed to load ops chat");
  return response.json();
}

export async function sendOpsChat(
  message: string,
  images: string[] = []
): Promise<OpsChatMessage> {
  const response = await fetch(`${API_BASE}/api/ops-chat/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, images })
  });
  if (!response.ok) throw new Error("Failed to send ops chat message");
  return response.json();
}

export async function generateOpsBriefing(): Promise<OpsChatMessage> {
  const response = await fetch(`${API_BASE}/api/ops-chat/briefing`, { method: "POST" });
  if (!response.ok) throw new Error("Failed to generate briefing");
  return response.json();
}

// --- 投手知识库 -------------------------------------------------------------

export type KnowledgeMetricReference = {
  key: string;
  label: string;
  average: number;
  unit: string;
  samples: number;
};

export type KnowledgeFile = {
  id: string;
  name: string;
  size: number;
  content_type: string;
  uploaded_at: string;
  parse_status: "parsed" | "stored_only" | string;
  preview: string;
  enabled?: boolean;
};

export type KnowledgeOverview = {
  mode: "uploaded" | "historical_average" | "empty" | string;
  files: KnowledgeFile[];
  active_count?: number;
  historical_reference: {
    sample_count: number;
    window_start?: string | null;
    window_end?: string | null;
    metrics: KnowledgeMetricReference[];
    note: string;
  } | null;
};

export async function getKnowledgeOverview(): Promise<KnowledgeOverview> {
  return cachedGet<KnowledgeOverview>("/api/knowledge-base");
}

export async function uploadKnowledgeFile(payload: {
  name: string;
  content_base64: string;
  content_type: string;
}): Promise<KnowledgeFile> {
  const response = await fetch(`${API_BASE}/api/knowledge-base/files`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) throw new Error("Knowledge file upload failed");
  clearGetCache("/api/knowledge-base");
  return response.json();
}

export async function updateKnowledgeFileEnabled(
  id: string,
  enabled: boolean
): Promise<KnowledgeFile> {
  const response = await fetch(`${API_BASE}/api/knowledge-base/files/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled })
  });
  if (!response.ok) throw new Error("Knowledge file update failed");
  clearGetCache("/api/knowledge-base");
  return response.json();
}

export async function deleteKnowledgeFile(id: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/knowledge-base/files/${id}`, {
    method: "DELETE"
  });
  if (!response.ok) throw new Error("Knowledge file delete failed");
  clearGetCache("/api/knowledge-base");
}

// --- 多工作台管理 ---------------------------------------------------------

export type WorkspaceRecord = {
  id: string;
  name: string;
  room_name: string;
  account_id: string;
  path: string;
  backend_port: number;
  cdp_port: number;
  cdp_endpoint: string;
  profile_dir: string;
  url: string;
  status: "stopped" | "starting" | "running" | "stopping" | string;
  pid?: number | null;
  imported?: boolean;
  managed?: boolean;
  created_at?: string;
  updated_at?: string;
  code_commit?: string;
};

export async function listWorkspaces(): Promise<WorkspaceRecord[]> {
  const response = await fetch(`${API_BASE}/api/workspaces`, { cache: "no-store" });
  if (!response.ok) throw new Error("Failed to load workspaces");
  return response.json();
}

export type WorkspaceLiveSummary = {
  running: boolean;
  room_name?: string | null;
  captured_at?: string | null;
  session_status?: string | null;
  roi?: number | null;
  gpm?: number | null;
  spend?: number | null;
  spend_delta?: number | null;
  online_viewers?: number | null;
  data_quality?: { status?: string; label?: string } | Record<string, unknown>;
};

export type WorkspaceOverview = WorkspaceRecord & {
  live?: WorkspaceLiveSummary | null;
  live_error?: string;
};

export async function getWorkspaceOverview(): Promise<WorkspaceOverview[]> {
  const response = await fetch(`${API_BASE}/api/workspaces/overview`, { cache: "no-store" });
  if (!response.ok) throw new Error("Failed to load workspace overview");
  return response.json();
}


export async function createWorkspace(payload: {
  name: string;
  room_name: string;
  account_id: string;
}): Promise<WorkspaceRecord> {
  const response = await fetch(`${API_BASE}/api/workspaces`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Workspace creation failed");
  }
  return response.json();
}

export async function importWorkspace(payload: {
  name: string;
  path: string;
  backend_port: number | null;
  cdp_port: number | null;
  room_name: string;
  account_id: string;
}): Promise<WorkspaceRecord> {
  const response = await fetch(`${API_BASE}/api/workspaces/import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Workspace import failed");
  }
  return response.json();
}


export async function startWorkspace(id: string): Promise<WorkspaceRecord> {
  const response = await fetch(`${API_BASE}/api/workspaces/${id}/start`, { method: "POST" });
  if (!response.ok) throw new Error("Workspace start failed");
  return response.json();
}

export async function stopWorkspace(id: string): Promise<WorkspaceRecord> {
  const response = await fetch(`${API_BASE}/api/workspaces/${id}/stop`, { method: "POST" });
  if (!response.ok) throw new Error("Workspace stop failed");
  return response.json();
}

export async function syncWorkspace(id: string): Promise<WorkspaceRecord> {
  const response = await fetch(`${API_BASE}/api/workspaces/${id}/sync`, { method: "POST" });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Workspace sync failed");
  }
  return response.json();
}

export async function backupWorkspace(id: string): Promise<{
  path: string;
  bytes: number;
  created_at: string;
}> {
  const response = await fetch(`${API_BASE}/api/workspaces/${id}/backup`, { method: "POST" });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Workspace backup failed");
  }
  return response.json();
}

export async function restoreWorkspace(id: string): Promise<{
  restored: boolean;
  backup_path: string;
  safety_backup_path: string;
}> {
  const response = await fetch(`${API_BASE}/api/workspaces/${id}/restore`, { method: "POST" });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Workspace restore failed");
  }
  return response.json();
}


export async function deleteWorkspace(id: string): Promise<{
  deleted: boolean;
  backup_path: string;
}> {
  const response = await fetch(`${API_BASE}/api/workspaces/${id}`, { method: "DELETE" });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Workspace delete failed");
  }
  return response.json();
}


// --- 本机配置（直播间 / 账户）------------------------------------------------

export type LocalConfig = {
  saved: { room_name?: string; aavid?: string };
  effective: { room_name?: string; aavid?: string };
};

export async function getLocalConfig(): Promise<LocalConfig> {
  return cachedGet<LocalConfig>("/api/local-config");
}

export async function saveLocalConfig(patch: {
  room_name?: string;
  aavid?: string;
}): Promise<{ saved: Record<string, string>; message: string }> {
  const response = await fetch(`${API_BASE}/api/local-config`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch)
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail || "Failed to save local config");
  }
  clearGetCache("/api/local-config");
  return response.json();
}

// --- 客户部署自检 -----------------------------------------------------------

export type SystemDoctorStatus = "ready" | "attention" | "blocked";
export type SystemDoctorCheckStatus = "ok" | "warning" | "blocked";

export type SystemDoctorCheck = {
  key: string;
  label: string;
  status: SystemDoctorCheckStatus;
  message: string;
  action_label: string;
  action_target: string;
  optional: boolean;
};

export type SystemDoctorReport = {
  status: SystemDoctorStatus;
  ready: boolean;
  generated_at: string;
  environment: {
    app_version: string;
    python: string;
    platform: string;
    deployment: string;
  };
  summary: {
    total: number;
    ok: number;
    warning: number;
    blocked: number;
  };
  checks: SystemDoctorCheck[];
};

export async function getSystemDoctor(): Promise<SystemDoctorReport> {
  const response = await fetch(`${API_BASE}/api/system/doctor`, { cache: "no-store" });
  if (!response.ok) throw new Error("Failed to run system doctor");
  return response.json();
}

// --- 账户近 60 天数据底座 ----------------------------------------------------

export type AccountHistorySummary = {
  spend: number | null;
  gmv: number | null;
  pay_gmv?: number | null;
  orders: number | null;
  roi: number | null;
  refund_rate?: number | null;
  cost_per_order?: number | null;
  roi_definition?: string;
};

export type AccountHistoryRecord = {
  account_id: string;
  room_name: string;
  source: "api" | "cdp";
  range: { start: string; end: string; days: number };
  imported_at: string;
  summary: AccountHistorySummary;
  daily: Array<Record<string, unknown>>;
  quality: {
    status: "good" | "partial";
    days_with_data: number;
    active_days?: number;
    missing_fields?: string[];
    notes?: string[];
  };
  cache_hit?: boolean;
};

export async function getAccountHistory(): Promise<{
  account_id: string;
  configured: boolean;
  history: AccountHistoryRecord | null;
}> {
  return cachedGet("/api/account-history", 5_000);
}

export type AccountHistoryJob = {
  id: string;
  account_id: string;
  status: "running" | "completed" | "failed";
  stage: string;
  started_at: string;
  result: AccountHistoryRecord | null;
  error: string;
};

export async function startAccountHistoryBootstrap(
  force = false
): Promise<AccountHistoryJob> {
  const response = await fetch(
    `${API_BASE}/api/account-history/bootstrap/start?force=${force ? "true" : "false"}`,
    { method: "POST" }
  );
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.detail || "账户近60天数据读取启动失败");
  }
  return body;
}

export async function getAccountHistoryJob(jobId: string): Promise<AccountHistoryJob> {
  const response = await fetch(`${API_BASE}/api/account-history/bootstrap/${jobId}`, {
    cache: "no-store"
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.detail || "账户近60天数据读取状态获取失败");
  }
  return body;
}

export async function waitForAccountHistoryJob(
  jobId: string,
  onProgress?: (job: AccountHistoryJob) => void
): Promise<AccountHistoryRecord> {
  for (;;) {
    const job = await getAccountHistoryJob(jobId);
    onProgress?.(job);
    if (job.status === "completed" && job.result) {
      clearGetCache("/api/account-history");
      return job.result;
    }
    if (job.status === "failed") {
      throw new Error(job.error || job.stage || "账户近60天数据读取失败");
    }
    await new Promise((resolve) => window.setTimeout(resolve, 1000));
  }
}

export async function bootstrapAccountHistory(
  force = false,
  onProgress?: (job: AccountHistoryJob) => void
): Promise<AccountHistoryRecord> {
  const job = await startAccountHistoryBootstrap(force);
  onProgress?.(job);
  return waitForAccountHistoryJob(job.id, onProgress);
}
