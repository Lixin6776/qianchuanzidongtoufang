import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

const getReviewFramework = vi.fn();
const uploadReviewFrameworkFile = vi.fn();
const updateReviewFrameworkFileEnabled = vi.fn();
const deleteReviewFrameworkFile = vi.fn();

vi.mock("../lib/api", () => ({
  getReviewFramework: (...args: unknown[]) => getReviewFramework(...args),
  uploadReviewFrameworkFile: (...args: unknown[]) => uploadReviewFrameworkFile(...args),
  updateReviewFrameworkFileEnabled: (...args: unknown[]) =>
    updateReviewFrameworkFileEnabled(...args),
  deleteReviewFrameworkFile: (...args: unknown[]) => deleteReviewFrameworkFile(...args)
}));

import { LiveReviewList } from "../components/LiveReviewList";

const defaultFramework = {
  scope: "live_review",
  label: "直播复盘框架",
  mode: "default",
  active_count: 0,
  files: [],
  notice: "未启用自定义复盘框架，当前使用系统默认复盘框架。"
};

const customFramework = {
  ...defaultFramework,
  mode: "custom",
  active_count: 1,
  files: [
    {
      id: "rf-1",
      name: "我的直播复盘.md",
      size: 12,
      content_type: "text/markdown",
      uploaded_at: "2026-11-29T08:00:00+00:00",
      parse_status: "parsed",
      preview: "先看 ROI，再看 GPM",
      enabled: true
    }
  ],
  notice: "已启用自定义复盘框架；后续生成的报告会按它做对照。"
};

beforeEach(() => {
  vi.clearAllMocks();
  getReviewFramework.mockResolvedValue(defaultFramework);
});

test("live review list renders report and next-day strategy", async () => {
  render(
    <LiveReviewList
      reviews={[
        {
          id: "r1",
          date: "2026-10-01",
          created_at: "2026-10-01T23:30:00+08:00",
          ended_at: "2026-10-01T23:30:00+08:00",
          report_markdown: "## 直播复盘｜2026-10-01\n\n### 四、明日投放策略\n\n- 保持预算"
        }
      ]}
    />
  );

  expect(screen.getByText(/2026-10-01 直播复盘/)).toBeInTheDocument();
  expect(screen.getByText(/明日投放策略/)).toBeInTheDocument();
  expect(await screen.findByText("系统默认复盘框架")).toBeInTheDocument();
});

test("live review window can upload its own framework", async () => {
  getReviewFramework
    .mockResolvedValueOnce(defaultFramework)
    .mockResolvedValueOnce(customFramework);
  uploadReviewFrameworkFile.mockResolvedValue(customFramework.files[0]);

  render(<LiveReviewList reviews={[]} />);

  await screen.findByText("系统默认复盘框架");
  const file = new File(["先看 ROI，再看 GPM"], "我的直播复盘.md", {
    type: "text/markdown"
  });
  fireEvent.change(screen.getByLabelText("上传直播复盘框架"), {
    target: { files: [file] }
  });
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "上传框架" })).not.toBeDisabled()
  );
  fireEvent.click(screen.getByRole("button", { name: "上传框架" }));

  await waitFor(() => expect(uploadReviewFrameworkFile).toHaveBeenCalled());
  const [scope, payload] = uploadReviewFrameworkFile.mock.calls[0] as [
    string,
    Record<string, string>
  ];
  expect(scope).toBe("live_review");
  expect(payload.name).toBe("我的直播复盘.md");
  expect(payload.content_base64).toBeTruthy();
  expect(await screen.findByText("自定义复盘框架")).toBeInTheDocument();
});
