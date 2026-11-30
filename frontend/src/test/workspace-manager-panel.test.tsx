import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

const getWorkspaceOverview = vi.fn();
const createWorkspace = vi.fn();
const startWorkspace = vi.fn();
const stopWorkspace = vi.fn();
const syncWorkspace = vi.fn();
const backupWorkspace = vi.fn();
const deleteWorkspace = vi.fn();
const restoreWorkspace = vi.fn();
const importWorkspace = vi.fn();

vi.mock("../lib/api", () => ({
  getWorkspaceOverview: (...args: unknown[]) => getWorkspaceOverview(...args),
  createWorkspace: (...args: unknown[]) => createWorkspace(...args),
  startWorkspace: (...args: unknown[]) => startWorkspace(...args),
  stopWorkspace: (...args: unknown[]) => stopWorkspace(...args),
  syncWorkspace: (...args: unknown[]) => syncWorkspace(...args),
  backupWorkspace: (...args: unknown[]) => backupWorkspace(...args),
  deleteWorkspace: (...args: unknown[]) => deleteWorkspace(...args),
  restoreWorkspace: (...args: unknown[]) => restoreWorkspace(...args),
  importWorkspace: (...args: unknown[]) => importWorkspace(...args)
}));

import { WorkspaceManagerPanel } from "../components/WorkspaceManagerPanel";

const workspace = {
  id: "ws-1",
  name: "账户A-直播间1",
  room_name: "直播间1",
  account_id: "account-1",
  path: "D:\\qianchuan-workspaces\\ws-1",
  backend_port: 8000,
  cdp_port: 9222,
  profile_dir: "D:\\qianchuan-workspaces\\ws-1\\chrome-profile",
  url: "http://127.0.0.1:8000",
  status: "stopped",
  pid: null,
  live: {
    running: true,
    roi: 2.1,
    gpm: 3200,
    spend: 1000,
    online_viewers: 30,
    captured_at: "2026-11-30T09:00:00+08:00",
    data_quality: { status: "good", label: "可信" }
  }
};

beforeEach(() => {
  vi.clearAllMocks();
  getWorkspaceOverview.mockResolvedValue([workspace]);
  startWorkspace.mockResolvedValue({ ...workspace, status: "running", pid: 1234 });
  stopWorkspace.mockResolvedValue({ ...workspace, status: "stopped", pid: null });
  createWorkspace.mockResolvedValue(workspace);
  syncWorkspace.mockResolvedValue({ ...workspace, code_commit: "abc123" });
  backupWorkspace.mockResolvedValue({
    path: "D:\\qianchuan-workspaces\\backups\\ws-1.zip",
    bytes: 1024
  });
  deleteWorkspace.mockResolvedValue({
    deleted: true,
    backup_path: "D:\\qianchuan-workspaces\\backups\\ws-1.zip"
  });
  restoreWorkspace.mockResolvedValue({
    restored: true,
    backup_path: "D:\\qianchuan-workspaces\\backups\\ws-1.zip",
    safety_backup_path: "D:\\qianchuan-workspaces\\backups\\ws-1-safety.zip"
  });
  importWorkspace.mockResolvedValue({
    ...workspace,
    id: "ws-imported",
    name: "已有工作台",
    imported: true,
    managed: false
  });
});

test("workspace manager lists isolated ports and starts a workspace", async () => {
  render(<WorkspaceManagerPanel />);

  expect((await screen.findAllByText("账户A-直播间1")).length).toBeGreaterThan(0);
  expect(screen.getByText(/8000/)).toBeInTheDocument();
  expect(screen.getAllByText(/9222/).length).toBeGreaterThan(0);
  expect(screen.getAllByText(/account-1/).length).toBeGreaterThan(0);
  expect(screen.getAllByText("2.10").length).toBeGreaterThan(0);
  expect(screen.getAllByText("¥3200.00").length).toBeGreaterThan(0);
  expect(screen.getByText("跨工作台总览")).toBeInTheDocument();
  expect(screen.getByText("可信")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "启动" }));
  await waitFor(() => expect(startWorkspace).toHaveBeenCalledWith("ws-1"));
  expect((await screen.findAllByText("运行中")).length).toBeGreaterThan(0);
});

test("workspace manager creates a new isolated workspace", async () => {
  render(<WorkspaceManagerPanel />);
  await screen.findAllByText("账户A-直播间1");

  fireEvent.change(screen.getByLabelText("工作台名称"), {
    target: { value: "账户B-直播间2" }
  });
  fireEvent.change(screen.getByLabelText("直播间名称"), {
    target: { value: "直播间2" }
  });
  fireEvent.change(screen.getByLabelText("千川账户 ID"), {
    target: { value: "account-2" }
  });
  fireEvent.click(screen.getByRole("button", { name: "新建工作台" }));

  await waitFor(() =>
    expect(createWorkspace).toHaveBeenCalledWith({
      name: "账户B-直播间2",
      room_name: "直播间2",
      account_id: "account-2"
    })
  );
});

test("workspace lifecycle supports sync backup and delete", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  render(<WorkspaceManagerPanel />);

  await screen.findAllByText("账户A-直播间1");
  fireEvent.click(screen.getByRole("button", { name: "更新代码" }));
  await waitFor(() => expect(syncWorkspace).toHaveBeenCalledWith("ws-1"));

  fireEvent.click(screen.getByRole("button", { name: "备份" }));
  await waitFor(() => expect(backupWorkspace).toHaveBeenCalledWith("ws-1"));
  expect(await screen.findByText(/备份已生成/)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "删除" }));
  await waitFor(() => expect(deleteWorkspace).toHaveBeenCalledWith("ws-1"));
});

test("workspace can restore its latest backup", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  render(<WorkspaceManagerPanel />);

  await screen.findAllByText("账户A-直播间1");
  fireEvent.click(screen.getByRole("button", { name: "恢复最近备份" }));
  await waitFor(() => expect(restoreWorkspace).toHaveBeenCalledWith("ws-1"));
  expect(await screen.findByText(/备份已恢复/)).toBeInTheDocument();
});

test("workspace manager imports an existing workspace without deleting its files", async () => {
  render(<WorkspaceManagerPanel />);

  await screen.findAllByText("账户A-直播间1");
  fireEvent.change(screen.getByLabelText("已有工作台路径"), {
    target: { value: "D:\\old-workspace" }
  });
  fireEvent.change(screen.getByLabelText("导入名称"), {
    target: { value: "已有工作台" }
  });
  fireEvent.click(screen.getByRole("button", { name: "导入工作台" }));

  await waitFor(() =>
    expect(importWorkspace).toHaveBeenCalledWith({
      name: "已有工作台",
      path: "D:\\old-workspace",
      backend_port: null,
      cdp_port: null,
      room_name: "",
      account_id: ""
    })
  );
});


test("workspace overview can refresh manually", async () => {
  render(<WorkspaceManagerPanel refreshMs={0} />);
  await screen.findAllByText("账户A-直播间1");
  expect(getWorkspaceOverview).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "刷新总览" }));
  await waitFor(() => expect(getWorkspaceOverview).toHaveBeenCalledTimes(2));
});
