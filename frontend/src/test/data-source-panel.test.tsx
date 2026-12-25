import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

const getCdpConnection = vi.fn();
const getAccountHistory = vi.fn();
const bootstrapAccountHistory = vi.fn();
const getApiConnectionStatus = vi.fn();
const getLocalConfig = vi.fn();
const saveLocalConfig = vi.fn();

vi.mock("../lib/api", () => ({
  getCdpConnection: (...a: unknown[]) => getCdpConnection(...a),
  getAccountHistory: (...a: unknown[]) => getAccountHistory(...a),
  bootstrapAccountHistory: (...a: unknown[]) => bootstrapAccountHistory(...a),
  getApiConnectionStatus: (...a: unknown[]) => getApiConnectionStatus(...a),
  getLocalConfig: (...a: unknown[]) => getLocalConfig(...a),
  saveLocalConfig: (...a: unknown[]) => saveLocalConfig(...a),
  connectCdp: vi.fn(),
  resumeLiveWatch: vi.fn(),
  saveApiConnection: vi.fn().mockResolvedValue({ configured: true }),
  testApiConnection: vi.fn().mockResolvedValue({ ok: true, message: "API 连接成功" })
}));

import { DataSourcePanel } from "../components/DataSourcePanel";

beforeEach(() => {
  vi.clearAllMocks();
  getCdpConnection.mockReset();
  getAccountHistory.mockReset();
  bootstrapAccountHistory.mockReset();
  getApiConnectionStatus.mockReset();
  getLocalConfig.mockReset();
  saveLocalConfig.mockReset();
  getAccountHistory.mockResolvedValue({ account_id: "", configured: false, history: null });
  bootstrapAccountHistory.mockResolvedValue(null);
});

test("数据源窗口同时展示 CDP 和 API 两条链路，并标出当前生效", async () => {
  getCdpConnection.mockResolvedValue({
    endpoint: "http://127.0.0.1:9222",
    connected: true,
    browser: "Chrome/155",
    pages: 4,
    qianchuan_pages: 4,
    error: null
  });
  getApiConnectionStatus.mockResolvedValue({
    configured: false,
    provider_preference: "cdp",
    base_url: "https://api.oceanengine.com",
    advertiser_id: 0
  });
  getLocalConfig.mockResolvedValue({
    saved: { room_name: "质润官方旗舰店" },
    effective: { room_name: "质润官方旗舰店", aavid: "1873104018827399" }
  });

  render(<DataSourcePanel />);

  await waitFor(() => expect(getCdpConnection).toHaveBeenCalled());
  // 两条链路都在
  expect(await screen.findByRole("heading", { name: "本机浏览器连接" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "开放平台连接" })).toBeInTheDocument();
  // CDP 已连接、页面数正确
  expect(screen.getByText("已连接")).toBeInTheDocument();
  expect(screen.getByText(/千川页面 4 个/)).toBeInTheDocument();
  // API 未配置要说清楚
  expect(screen.getByText("未配置")).toBeInTheDocument();
  // API 现在有真正的配置窗口（之前只是个占位说明）
  expect(screen.getByLabelText("App ID")).toBeInTheDocument();
  expect(screen.getByLabelText("App Secret")).toBeInTheDocument();
  expect(screen.getByLabelText("广告主 ID")).toBeInTheDocument();
  expect(screen.getByLabelText("Access Token")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "保存凭据" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "测试连接" })).toBeInTheDocument();
  // 当前生效链路
  expect(screen.getAllByText("本机浏览器连接").length).toBeGreaterThan(0);
});

test("账户近60天数据底座可以手动读取并展示真实汇总", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig.mockResolvedValue({
    saved: {},
    effective: { room_name: "质润官方旗舰店", aavid: "1873104018827399" }
  });
  getAccountHistory.mockResolvedValue({
    account_id: "1873104018827399",
    configured: true,
    history: null
  });
  bootstrapAccountHistory.mockResolvedValue({
    account_id: "1873104018827399",
    room_name: "质润官方旗舰店",
    source: "cdp",
    range: { start: "2026-09-20", end: "2026-11-18", days: 60 },
    imported_at: "2026-11-18T10:00:00+00:00",
    summary: {
      spend: 2933164.12,
      gmv: 6003556.89,
      orders: 35184,
      roi: 2.05,
      roi_definition: "综合营销ROI（结算口径）"
    },
    daily: [],
    quality: { status: "good", days_with_data: 60, active_days: 58, notes: [] }
  });

  render(<DataSourcePanel />);

  expect(await screen.findByText("账户近60天数据底座")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "读取近60天数据" }));
  await waitFor(() => expect(bootstrapAccountHistory).toHaveBeenCalledWith(true, expect.any(Function)));
  expect(await screen.findByText("2.05")).toBeInTheDocument();
  expect(screen.getByText(/有效天数/)).toBeInTheDocument();
});

test("数据源窗口可以直接改直播间/账户（不用碰 .env）", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig.mockResolvedValue({
    saved: {},
    effective: { room_name: "质润官方旗舰店", aavid: "1873104018827399" }
  });

  render(<DataSourcePanel />);

  // 两个输入框 + 保存按钮
  expect(await screen.findByLabelText("直播间名称")).toBeInTheDocument();
  expect(screen.getByLabelText("账户 ID")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "保存" })).toBeInTheDocument();
  // 说明要讲清楚"留空=用 .env 的值"
  expect(screen.getByText(/不需要修改配置文件/)).toBeInTheDocument();
});

test("读取60天失败时在按钮旁直接显示错误，不再静默无反应", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig.mockResolvedValue({
    saved: {},
    effective: { room_name: "质润官方旗舰店", aavid: "1873104018827399" }
  });
  getAccountHistory.mockResolvedValue({ account_id: "1873104018827399", configured: false, history: null });
  bootstrapAccountHistory.mockRejectedValue(new Error("本机浏览器未登录千川，未读到60天数据"));

  render(<DataSourcePanel />);

  fireEvent.click(await screen.findByRole("button", { name: "读取近60天数据" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("未登录千川");
});
test("读取60天任务启动后立刻显示进度，不让按钮静默等待", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig.mockResolvedValue({
    saved: {},
    effective: { room_name: "质润官方旗舰店", aavid: "1873104018827399" }
  });
  getAccountHistory.mockResolvedValue({ account_id: "1873104018827399", configured: false, history: null });
  let finish: ((value: unknown) => void) | undefined;
  bootstrapAccountHistory.mockImplementation(
    (_force: boolean, onProgress: (job: Record<string, unknown>) => void) => {
      onProgress({
        id: "job-1",
        status: "running",
        stage: "正在读取本机浏览器中的千川账户数据",
        started_at: new Date().toISOString()
      });
      return new Promise((resolve) => {
        finish = resolve;
      });
    }
  );

  render(<DataSourcePanel />);
  fireEvent.click(await screen.findByRole("button", { name: "读取近60天数据" }));

  expect(await screen.findByRole("button", { name: "读取中..." })).toBeDisabled();
  expect(screen.getByRole("status")).toHaveTextContent("正在读取本机浏览器");
  if (!finish) throw new Error("pending read was not started");
  await act(async () => {
    finish?.(null);
    await Promise.resolve();
  });
});


test("保存直播间名称和账户 ID 后会回读生效值", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig
    .mockResolvedValueOnce({ saved: {}, effective: { room_name: "旧直播间", aavid: "111" } })
    .mockResolvedValueOnce({
      saved: { room_name: "新直播间", aavid: "1882095537817612" },
      effective: { room_name: "新直播间", aavid: "1882095537817612" }
    });
  saveLocalConfig.mockResolvedValue({
    saved: { room_name: "新直播间", aavid: "1882095537817612" },
    message: "已保存"
  });

  render(<DataSourcePanel />);
  await waitFor(() => expect(getLocalConfig).toHaveBeenCalledTimes(1));

  fireEvent.change(screen.getByLabelText("直播间名称"), { target: { value: "新直播间" } });
  fireEvent.change(screen.getByLabelText("账户 ID"), { target: { value: "1882095537817612" } });
  fireEvent.click(screen.getByRole("button", { name: "保存" }));

  await waitFor(() =>
    expect(saveLocalConfig).toHaveBeenCalledWith({
      room_name: "新直播间",
      aavid: "1882095537817612"
    })
  );
  expect(await screen.findByText(/当前生效：新直播间（账户 1882095537817612）/)).toBeInTheDocument();
});

test("定时刷新不会覆盖用户正在编辑的直播间配置", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig.mockResolvedValue({
    saved: { room_name: "旧直播间", aavid: "111" },
    effective: { room_name: "旧直播间", aavid: "111" }
  });

  vi.useFakeTimers();
  try {
    render(<DataSourcePanel />);
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    const roomInput = screen.getByLabelText("直播间名称");
    fireEvent.change(roomInput, { target: { value: "正在输入的新直播间" } });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(20000);
    });

    expect(roomInput).toHaveValue("正在输入的新直播间");
  } finally {
    vi.useRealTimers();
  }
});

test("保存失败时显示账户 ID 的具体错误", async () => {
  getCdpConnection.mockResolvedValue({ connected: true, pages: 1, qianchuan_pages: 1, error: null, endpoint: "x", browser: "" });
  getApiConnectionStatus.mockResolvedValue({ configured: false, provider_preference: "cdp" });
  getLocalConfig.mockResolvedValue({ saved: {}, effective: {} });
  saveLocalConfig.mockRejectedValue(new Error("账户 ID 只能填写数字"));

  render(<DataSourcePanel />);
  await waitFor(() => expect(getLocalConfig).toHaveBeenCalled());

  fireEvent.change(screen.getByLabelText("账户 ID"), { target: { value: "abc" } });
  fireEvent.click(screen.getByRole("button", { name: "保存" }));

  expect(await screen.findByText("账户 ID 只能填写数字")).toBeInTheDocument();
});
