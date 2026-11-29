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

import { MaterialAnalysisList } from "../components/MaterialAnalysisList";

const defaultFramework = {
  scope: "material_review",
  label: "素材复盘框架",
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
      id: "rf-2",
      name: "我的素材复盘.docx",
      size: 12,
      content_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      uploaded_at: "2026-11-29T08:00:00+00:00",
      parse_status: "parsed",
      preview: "核对素材消耗和 ROI",
      enabled: true
    }
  ],
  notice: "已启用自定义复盘框架；后续生成的报告会按它做对照。"
};

beforeEach(() => {
  vi.clearAllMocks();
  getReviewFramework.mockResolvedValue(defaultFramework);
});

test("material analysis list shows direction and supports manual generation", async () => {
  const onGenerate = vi.fn();
  render(
    <MaterialAnalysisList
      analyses={[
        {
          id: "m1",
          date: "2026-10-01",
          created_at: "2026-10-01T08:00:00+08:00",
          report_markdown: "## 素材分析报告｜2026-10-01\n\n### 三、新素材制作方向\n\n- 强化痛点表达"
        }
      ]}
      onGenerate={onGenerate}
    />
  );

  expect(screen.getByText(/2026-10-01 素材分析/)).toBeInTheDocument();
  expect(screen.getByText(/新素材制作方向/)).toBeInTheDocument();
  expect(await screen.findByText("系统默认复盘框架")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "立即生成素材分析" }));
  expect(onGenerate).toHaveBeenCalledTimes(1);
});

test("material review window can upload its own framework", async () => {
  getReviewFramework
    .mockResolvedValueOnce(defaultFramework)
    .mockResolvedValueOnce(customFramework);
  uploadReviewFrameworkFile.mockResolvedValue(customFramework.files[0]);

  render(<MaterialAnalysisList analyses={[]} />);

  await screen.findByText("系统默认复盘框架");
  const file = new File(["核对素材消耗和 ROI"], "我的素材复盘.docx", {
    type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
  });
  fireEvent.change(screen.getByLabelText("上传素材复盘框架"), {
    target: { files: [file] }
  });
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "上传框架" })).not.toBeDisabled()
  );
  fireEvent.click(screen.getByRole("button", { name: "上传框架" }));

  await waitFor(() => expect(uploadReviewFrameworkFile).toHaveBeenCalled());
  expect((uploadReviewFrameworkFile.mock.calls[0] as unknown[])[0]).toBe("material_review");
  expect(await screen.findByText("自定义复盘框架")).toBeInTheDocument();
});

test("material review framework can be disabled and deleted", async () => {
  getReviewFramework
    .mockResolvedValueOnce(customFramework)
    .mockResolvedValueOnce({ ...customFramework, mode: "default", active_count: 0 })
    .mockResolvedValueOnce(defaultFramework);
  updateReviewFrameworkFileEnabled.mockResolvedValue({ ...customFramework.files[0], enabled: false });
  deleteReviewFrameworkFile.mockResolvedValue(undefined);
  vi.spyOn(window, "confirm").mockReturnValue(true);

  render(<MaterialAnalysisList analyses={[]} />);

  await screen.findByText("自定义复盘框架");
  fireEvent.click(screen.getByRole("button", { name: "停用我的素材复盘.docx" }));
  await waitFor(() =>
    expect(updateReviewFrameworkFileEnabled).toHaveBeenCalledWith("material_review", "rf-2", false)
  );
  expect(await screen.findByText("系统默认复盘框架")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "删除我的素材复盘.docx" }));
  await waitFor(() =>
    expect(deleteReviewFrameworkFile).toHaveBeenCalledWith("material_review", "rf-2")
  );
});
