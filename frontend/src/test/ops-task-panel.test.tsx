import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, test, vi } from "vitest";

import { OpsTaskPanel } from "../components/OpsTaskPanel";


const learningSummary = {
  positive: 5,
  negative: 2,
  inconclusive: 1,
  blocked: 0,
  evaluated: 7,
  min_sample: 5,
  actions: [
    {
      action: "收缩低效消耗",
      positive: 5,
      negative: 1,
      inconclusive: 0,
      blocked: 0,
      evaluated: 6,
      positive_rate: 5 / 6,
      confidence: "low",
      recommendation: "历史反馈偏正向，可在后续决策中优先参考，但仍需人工确认"
    }
  ],
  note: "仅统计当前工作台账户内的决策结果；样本不足时不自动调整规则，不跨账户共用经验。"
};
const loadLearningSummary = vi.fn().mockResolvedValue(learningSummary);
function task(id: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    title: `任务 ${id}`,
    description: "",
    owner: "当前投手",
    priority: "medium",
    status: "open",
    success_criteria: "指标改善",
    stop_condition: "数据异常时停止",
    result: "",
    created_at: "2026-11-06T08:00:00+00:00",
    source_type: "manual",
    source_id: null,
    context: {},
    verification: null,
    ...overrides
  };
}

test("ops task panel shows 10 and 30 minute verification evidence", async () => {
  const loadTasks = vi.fn().mockResolvedValue([
    task("task-1", {
      title: "执行：先收缩低效素材",
      description: "问题：ROI 未达标",
      priority: "high",
      status: "in_progress",
      source_type: "live_watch",
      source_id: "watch-1",
      verification: {
        status: "ready",
        suggested_verdict: "success",
        focus_metric: "roi",
        focus_label: "ROI",
        message: "10 分钟 ROI 2.15（+0.15）→ 建议保留动作",
        window_10m: { target_minutes: 10, observed_at: "2026-11-06T08:10:00+00:00", value: 2.15, delta: 0.15 },
        window_30m: { target_minutes: 30, observed_at: "2026-11-06T08:30:00+00:00", value: 2.2, delta: 0.2 }
      }
    })
  ]);

  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={0} />);

  expect(await screen.findByText("10 分钟：ROI 2.15（+0.15）")).toBeInTheDocument();
  expect(screen.getByText("30 分钟：ROI 2.20（+0.20）")).toBeInTheDocument();
  expect(screen.getByText(/建议保留动作/)).toBeInTheDocument();
});

test("task filters separate pending, verifying and completed work", async () => {
  const loadTasks = vi.fn().mockResolvedValue([
    task("open", { title: "待处理任务", status: "open" }),
    task("running", { title: "验证中任务", status: "in_progress" }),
    task("done", { title: "已完成任务", status: "done" })
  ]);

  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={0} />);
  await screen.findByText("待处理任务");

  fireEvent.click(screen.getByRole("button", { name: /验证中/ }));
  expect(screen.getByText("验证中任务")).toBeInTheDocument();
  expect(screen.queryByText("待处理任务")).not.toBeInTheDocument();
  expect(screen.queryByText("已完成任务")).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /已完成/ }));
  expect(screen.getByText("已完成任务")).toBeInTheDocument();
  expect(screen.queryByText("验证中任务")).not.toBeInTheDocument();
});

test("task board refreshes verification data automatically", async () => {
  vi.useFakeTimers();
  const loadTasks = vi.fn().mockResolvedValue([task("task-1")]);

  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={1000} />);
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(loadTasks).toHaveBeenCalledTimes(1);

  await act(async () => {
    vi.advanceTimersByTime(1000);
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(loadTasks).toHaveBeenCalledTimes(2);
  vi.useRealTimers();
});

test("overdue tasks are marked and available in the attention filter", async () => {
  const overdue = new Date(Date.now() - 15 * 60_000).toISOString();
  const loadTasks = vi.fn().mockResolvedValue([
    task("overdue", { title: "超时任务", due_at: overdue, priority: "high" }),
    task("normal", { title: "普通任务", due_at: new Date(Date.now() + 2 * 60 * 60_000).toISOString() })
  ]);

  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={0} />);
  await screen.findByText("超时任务");

  expect(screen.getByText("已超时")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /需关注/ }));
  expect(screen.getByText("超时任务")).toBeInTheDocument();
  expect(screen.queryByText("普通任务")).not.toBeInTheDocument();
});

test("decision ticket shows account scope, evidence, expected effect and observation window", async () => {
  const loadTasks = vi.fn().mockResolvedValue([
    task("decision-1", {
      title: "执行：收缩低效消耗，争取 ROI 回到目标",
      source_type: "live_watch",
      source_id: "watch-1",
      context: {
        decision: {
          account_id: "account-1",
          room_id: "room-1",
          room_name: "直播间 A",
          session_started_at: "2026-11-06T07:00:00+00:00",
          source: "cdp",
          captured_at: "2026-11-06T08:00:00+00:00",
          data_quality: { status: "good", label: "可信" },
          expected_effect: "10 分钟内 ROI 改善至少 0.10",
          observation_window_minutes: 10,
          evidence: [
            { key: "roi", label: "ROI", value: 2.0, target: 2.5 },
            { key: "gpm", label: "GPM", value: 2000 }
          ]
        }
      }
    })
  ]);

  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={0} />);

  expect(await screen.findByText(/账户 account-1/)).toBeInTheDocument();
  expect(screen.getByText(/直播间 A/)).toBeInTheDocument();
  expect(screen.getByText("数据可信")).toBeInTheDocument();
  expect(screen.getByText("ROI 2.00 / 目标 2.50")).toBeInTheDocument();
  expect(screen.getByText(/预期：10 分钟内 ROI 改善至少 0.10/)).toBeInTheDocument();
  expect(screen.getByText(/观察窗口：10 分钟/)).toBeInTheDocument();
});

test("decision ticket displays structured outcome", async () => {
  const loadTasks = vi.fn().mockResolvedValue([
    task("outcome-1", {
      title: "验证 ROI 调整",
      status: "done",
      context: {
        outcome: {
          status: "positive",
          note: "10 分钟 ROI 2.15，较动作前提升 0.15",
          recorded_at: "2026-11-06T08:10:00+00:00"
        }
      }
    })
  ]);

  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={0} />);

  expect(await screen.findByText("正向反馈")).toBeInTheDocument();
  expect(screen.getByText(/10 分钟 ROI 2.15/)).toBeInTheDocument();
});

test("decision learning panel shows action feedback and sample gating", async () => {
  const loadTasks = vi.fn().mockResolvedValue([]);
  render(<OpsTaskPanel loadLearningSummary={loadLearningSummary} loadTasks={loadTasks} refreshMs={0} />);
  expect(await screen.findByText("决策学习反馈")).toBeInTheDocument();
  expect(screen.getByText("收缩低效消耗")).toBeInTheDocument();
  expect(screen.getByText("83.3%")).toBeInTheDocument();
  expect(screen.getByText(/最小样本 5 条/)).toBeInTheDocument();
});
test("decision learning feedback annotates and orders eligible actions", async () => {
  const summary = {
    positive: 6,
    negative: 6,
    inconclusive: 0,
    blocked: 0,
    evaluated: 12,
    min_sample: 5,
    actions: [
      {
        action: "正向动作",
        positive: 5,
        negative: 1,
        inconclusive: 0,
        blocked: 0,
        evaluated: 6,
        positive_rate: 5 / 6,
        confidence: "low",
        recommendation: "历史反馈偏正向"
      },
      {
        action: "负向动作",
        positive: 1,
        negative: 5,
        inconclusive: 0,
        blocked: 0,
        evaluated: 6,
        positive_rate: 1 / 6,
        confidence: "low",
        recommendation: "历史反馈偏负向"
      }
    ],
    note: "账户内学习"
  };
  const loadTasks = vi.fn().mockResolvedValue([
    task("negative-task", {
      title: "负向动作任务",
      context: { decision: { action_title: "负向动作" } }
    }),
    task("positive-task", {
      title: "正向动作任务",
      context: { decision: { action_title: "正向动作" } }
    })
  ]);

  render(
    <OpsTaskPanel
      loadTasks={loadTasks}
      loadLearningSummary={vi.fn().mockResolvedValue(summary)}
      refreshMs={0}
    />
  );

  await screen.findByText("正向动作任务");
  const cards = screen.getAllByTestId("decision-task");
  expect(cards[0]).toHaveTextContent("正向动作任务");
  expect(cards[0]).toHaveTextContent("历史反馈：5/6 正向");
  expect(cards[1]).toHaveTextContent("负向动作任务");
});
