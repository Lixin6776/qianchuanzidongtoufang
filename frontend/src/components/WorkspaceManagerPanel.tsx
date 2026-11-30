import { FormEvent, useEffect, useState } from "react";

import {
  createWorkspace,
  importWorkspace,
  getWorkspaceOverview,
  startWorkspace,
  stopWorkspace,
  syncWorkspace,
  backupWorkspace,
  deleteWorkspace,
  restoreWorkspace,
  type WorkspaceRecord,
  type WorkspaceOverview,
} from "../lib/api";

const STATUS_LABEL: Record<string, string> = {
  stopped: "已停止",
  starting: "启动中",
  running: "运行中",
  stopping: "停止中"
};

function formatDataAge(value?: string | null): string {
  if (!value) return "--";
  const stamp = new Date(value).getTime();
  if (Number.isNaN(stamp)) return "--";
  const minutes = Math.max(0, Math.floor((Date.now() - stamp) / 60_000));
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes} 分钟前`;
  return `${Math.floor(minutes / 60)} 小时前`;
}

function formatQuality(quality: unknown): string {
  const value = quality && typeof quality === "object" ? quality as { label?: string; status?: string } : {};
  if (value.label) return value.label;
  if (value.status === "good") return "可信";
  if (value.status === "partial") return "字段不完整";
  if (value.status === "stale") return "已过期";
  if (value.status === "invalid") return "来源异常";
  return "待校验";
}


export function WorkspaceManagerPanel({ refreshMs = 30_000 }: { refreshMs?: number }) {
  const [items, setItems] = useState<WorkspaceOverview[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [lastUpdatedAt, setLastUpdatedAt] = useState("");
  const [importForm, setImportForm] = useState({
    name: "",
    path: "",
    backend_port: "",
    cdp_port: "",
    room_name: "",
    account_id: ""
  });
  const [form, setForm] = useState({
    name: "",
    room_name: "",
    account_id: ""
  });

  async function refresh() {
    setRefreshing(true);
    try {
      const next = await getWorkspaceOverview();
      setItems(next);
      setLastUpdatedAt(new Date().toLocaleTimeString("zh-CN"));
      setError("");
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const value = await getWorkspaceOverview();
        if (!active) return;
        setItems(value);
        setLastUpdatedAt(new Date().toLocaleTimeString("zh-CN"));
        setError("");
      } catch {
        if (active) setError("工作台列表读取失败，请检查本地服务。");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    const timer = refreshMs > 0 ? window.setInterval(load, refreshMs) : null;
    return () => {
      active = false;
      if (timer !== null) window.clearInterval(timer);
    };
  }, [refreshMs]);

  async function run(id: string, action: () => Promise<WorkspaceRecord>) {
    setBusy(id);
    setError("");
    try {
      const updated = await action();
      setItems((current) =>
        current.map((item) => (item.id === updated.id ? updated : item))
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工作台操作失败。");
    } finally {
      setBusy(null);
    }
  }

  async function handleBackup(item: WorkspaceRecord) {
    setBusy(item.id);
    setError("");
    setNotice("");
    try {
      const backup = await backupWorkspace(item.id);
      setNotice(`备份已生成：${backup.path}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工作台备份失败。");
    } finally {
      setBusy(null);
    }
  }

  async function handleDelete(item: WorkspaceRecord) {
    if (!window.confirm(`确定删除工作台「${item.name}」吗？删除前会自动备份。`)) return;
    setBusy(item.id);
    setError("");
    setNotice("");
    try {
      const result = await deleteWorkspace(item.id);
      setItems((current) => current.filter((entry) => entry.id !== item.id));
      setNotice(`工作台已删除，备份：${result.backup_path}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工作台删除失败。");
    } finally {
      setBusy(null);
    }
  }


  async function handleRestore(item: WorkspaceRecord) {
    if (!window.confirm(`确定用最近备份恢复工作台「${item.name}」吗？恢复前会先备份当前数据。`)) return;
    setBusy(item.id);
    setError("");
    setNotice("");
    try {
      const result = await restoreWorkspace(item.id);
      setNotice(`备份已恢复：${result.backup_path}；恢复前安全备份：${result.safety_backup_path}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工作台恢复失败。");
    } finally {
      setBusy(null);
    }
  }


  async function submitImport(event: FormEvent) {
    event.preventDefault();
    if (!importForm.name.trim() || !importForm.path.trim()) {
      setError("请填写导入名称和工作台路径。");
      return;
    }
    setBusy("import");
    setError("");
    setNotice("");
    try {
      const created = await importWorkspace({
        name: importForm.name.trim(),
        path: importForm.path.trim(),
        backend_port: importForm.backend_port ? Number(importForm.backend_port) : null,
        cdp_port: importForm.cdp_port ? Number(importForm.cdp_port) : null,
        room_name: importForm.room_name.trim(),
        account_id: importForm.account_id.trim()
      });
      setItems((current) =>
        current.some((item) => item.id === created.id)
          ? current.map((item) => (item.id === created.id ? created : item))
          : [...current, created]
      );
      setImportForm({ name: "", path: "", backend_port: "", cdp_port: "", room_name: "", account_id: "" });
      setNotice("已有工作台已导入；原目录不会被移动或删除。");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工作台导入失败。");
    } finally {
      setBusy(null);
    }
  }


  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!form.name.trim()) {
      setError("请填写工作台名称。");
      return;
    }
    setBusy("new");
    setError("");
    try {
      const created = await createWorkspace({
        name: form.name.trim(),
        room_name: form.room_name.trim(),
        account_id: form.account_id.trim()
      });
      setItems((current) =>
        current.some((item) => item.id === created.id)
          ? current.map((item) => (item.id === created.id ? created : item))
          : [...current, created]
      );
      setForm({ name: "", room_name: "", account_id: "" });
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "工作台创建失败。");
    } finally {
      setBusy(null);
    }
  }

  if (loading) {
    return (
      <div className="module-loading">
        <span className="module-spinner" aria-hidden="true" />
        正在读取工作台…
      </div>
    );
  }

  return (
    <div className="module-stack workspace-manager">
      <p className="monitor-signal">
        每个工作台使用独立代码目录、数据库、.local、Chrome profile 和 CDP 端口，避免不同千川账户的数据和操作互相串用。
      </p>
      {error ? <div className="module-error">{error}</div> : null}
      {notice ? <div className="workspace-notice">{notice}</div> : null}

      <div className="workspace-overview-head">
        <div>
          <strong>跨工作台总览</strong>
          <span>只做显式对比，不合并各账户的 ROI、阈值和操作上下文。最后刷新 {lastUpdatedAt || "--"}</span>
        </div>
        <button className="button-outline" type="button" disabled={refreshing} onClick={() => void refresh()}>
          {refreshing ? "刷新中" : "刷新总览"}
        </button>
      </div>

      {items.length ? (
        <div className="workspace-comparison-wrap">
          <table className="workspace-comparison-table">
            <thead>
              <tr><th>工作台</th><th>状态</th><th>ROI</th><th>GPM</th><th>消耗</th><th>在线</th><th>数据时间</th><th>数据质量</th></tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={`compare-${item.id}`}>
                  <td><strong>{item.name}</strong><small>{item.account_id || "账户待配置"} · {item.room_name || "直播间待配置"}</small></td>
                  <td>{STATUS_LABEL[item.status] || item.status}</td>
                  <td>{item.live?.roi == null ? "--" : Number(item.live.roi).toFixed(2)}</td>
                  <td>{item.live?.gpm == null ? "--" : `¥${Number(item.live.gpm).toFixed(2)}`}</td>
                  <td>{item.live?.spend == null ? "--" : `¥${Number(item.live.spend).toFixed(2)}`}</td>
                  <td>{item.live?.online_viewers == null ? "--" : Number(item.live.online_viewers).toFixed(0)}</td>
                  <td>{formatDataAge(item.live?.captured_at)}</td>
                  <td>{formatQuality(item.live?.data_quality)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}


      <div className="workspace-card-grid">
        {items.map((item) => (
          <article className="workspace-card" key={item.id}>
            <header>
              <div>
                <strong>{item.name}</strong>
                <span>{item.account_id || "账户待配置"} · {item.room_name || "直播间待配置"}</span>
              </div>
              <em className={`workspace-status workspace-status-${item.status}`}>
                {STATUS_LABEL[item.status] || item.status}
              </em>
            </header>
            <div className="workspace-endpoints">
              <span>后台端口 {item.backend_port}</span>
              <span>CDP {item.cdp_port}</span>
              <span>{item.cdp_endpoint || `http://127.0.0.1:${item.cdp_port}`}</span>
            </div>
            <p className="workspace-path">{item.path}</p>
            {item.live ? (
              <div className="workspace-live-grid">
                <div><span>ROI</span><strong>{item.live.roi == null ? "--" : Number(item.live.roi).toFixed(2)}</strong></div>
                <div><span>GPM</span><strong>{item.live.gpm == null ? "--" : `¥${Number(item.live.gpm).toFixed(2)}`}</strong></div>
                <div><span>消耗</span><strong>{item.live.spend == null ? "--" : `¥${Number(item.live.spend).toFixed(2)}`}</strong></div>
                <div><span>在线</span><strong>{item.live.online_viewers == null ? "--" : Number(item.live.online_viewers).toFixed(0)}</strong></div>
              </div>
            ) : null}
            {item.live_error ? <p className="workspace-live-error">实时数据读取失败：{item.live_error}</p> : null}
            <div className="workspace-actions">
              <button
                className="button-outline"
                type="button"
                disabled={busy === item.id || item.status === "running"}
                onClick={() => void run(item.id, () => syncWorkspace(item.id))}
                style={{ display: item.imported ? "none" : undefined }}
              >
                更新代码
              </button>
              <button
                className="button-outline"
                type="button"
                disabled={busy === item.id || item.status === "running"}
                onClick={() => void handleBackup(item)}
              >
                备份
              </button>
              <button
                className="button-outline"
                type="button"
                disabled={busy === item.id || item.status === "running"}
                onClick={() => void handleRestore(item)}
              >
                恢复最近备份
              </button>
              <button
                className="button-outline"
                type="button"
                disabled={busy === item.id || item.status === "running"}
                onClick={() => void handleDelete(item)}
              >
                {item.imported ? "移除管理" : "删除"}
              </button>
              {item.status === "running" ? (
                <button
                  className="button-outline"
                  type="button"
                  disabled={busy === item.id}
                  onClick={() => void run(item.id, () => stopWorkspace(item.id))}
                >
                  停止
                </button>
              ) : (
                <button
                  className="button-primary"
                  type="button"
                  disabled={busy === item.id}
                  onClick={() => void run(item.id, () => startWorkspace(item.id))}
                >
                  启动
                </button>
              )}
              <button
                className="button-outline"
                type="button"
                disabled={item.status !== "running"}
                onClick={() => window.open(item.url, "_blank", "noopener,noreferrer")}
              >
                打开工作台
              </button>
            </div>
          </article>
        ))}
      </div>

      {!items.length ? (
        <div className="module-empty-state">
          <strong>还没有多工作台</strong>
          <span>新建后会自动创建独立代码目录、端口和 Chrome profile。</span>
        </div>
      ) : null}

      <section className="workspace-create-card">
        <div>
          <strong>新建工作台</strong>
          <span>建议一个千川户对应一个工作台。</span>
        </div>
        <form onSubmit={(event) => void submit(event)}>
          <label>
            工作台名称
            <input
              className="form-control"
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
              placeholder="例如：账户A-直播间1"
            />
          </label>
          <label>
            直播间名称
            <input
              className="form-control"
              value={form.room_name}
              onChange={(event) => setForm({ ...form, room_name: event.target.value })}
            />
          </label>
          <label>
            千川账户 ID
            <input
              className="form-control"
              value={form.account_id}
              onChange={(event) => setForm({ ...form, account_id: event.target.value })}
            />
          </label>
          <button className="button-primary" type="submit" disabled={busy === "new"}>
            新建工作台
          </button>
        </form>
      </section>
      <details className="workspace-import-card">
        <summary>导入已有工作台</summary>
        <p>只登记已有目录，不复制、不移动、不删除原文件；移除管理时也保留原目录。</p>
        <form onSubmit={(event) => void submitImport(event)}>
          <label>
            导入名称
            <input className="form-control" value={importForm.name} onChange={(event) => setImportForm({ ...importForm, name: event.target.value })} />
          </label>
          <label>
            已有工作台路径
            <input className="form-control" value={importForm.path} onChange={(event) => setImportForm({ ...importForm, path: event.target.value })} placeholder="D:\\old-workspace" />
          </label>
          <label>
            导入后台端口
            <input className="form-control" inputMode="numeric" value={importForm.backend_port} onChange={(event) => setImportForm({ ...importForm, backend_port: event.target.value })} placeholder="留空自动分配" />
          </label>
          <label>
            导入 CDP 端口
            <input className="form-control" inputMode="numeric" value={importForm.cdp_port} onChange={(event) => setImportForm({ ...importForm, cdp_port: event.target.value })} placeholder="留空自动分配" />
          </label>
          <label>
            导入直播间名称
            <input className="form-control" value={importForm.room_name} onChange={(event) => setImportForm({ ...importForm, room_name: event.target.value })} />
          </label>
          <label>
            导入账户 ID
            <input className="form-control" value={importForm.account_id} onChange={(event) => setImportForm({ ...importForm, account_id: event.target.value })} />
          </label>
          <button className="button-primary" type="submit" disabled={busy === "import"}>导入工作台</button>
        </form>
      </details>
    </div>
  );
}
