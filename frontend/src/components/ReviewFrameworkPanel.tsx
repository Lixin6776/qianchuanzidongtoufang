import { useEffect, useRef, useState } from "react";

import {
  deleteReviewFrameworkFile,
  getReviewFramework,
  updateReviewFrameworkFileEnabled,
  uploadReviewFrameworkFile,
  type KnowledgeFile,
  type ReviewFrameworkOverview,
  type ReviewFrameworkScope
} from "../lib/api";

function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = String(reader.result || "");
      const [, base64 = ""] = value.split(",", 2);
      if (!base64) {
        reject(new Error("empty file"));
        return;
      }
      resolve(base64);
    };
    reader.onerror = () => reject(reader.error || new Error("file read failed"));
    reader.readAsDataURL(file);
  });
}

export function ReviewFrameworkPanel({ scope }: { scope: ReviewFrameworkScope }) {
  const title = scope === "live_review" ? "直播复盘" : "素材复盘";
  const [overview, setOverview] = useState<ReviewFrameworkOverview | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  async function refresh() {
    const next = await getReviewFramework(scope);
    setOverview(next);
  }

  useEffect(() => {
    let active = true;
    getReviewFramework(scope)
      .then((value) => {
        if (active) setOverview(value);
      })
      .catch(() => {
        if (active) setNotice("复盘框架读取失败，请检查本地服务是否在运行。");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [scope]);

  async function handleUpload() {
    if (!selectedFiles.length || uploading) return;
    setUploading(true);
    setNotice("");
    try {
      for (const file of selectedFiles) {
        const contentBase64 = await readFileAsBase64(file);
        await uploadReviewFrameworkFile(scope, {
          name: file.name,
          content_base64: contentBase64,
          content_type: file.type
        });
      }
      setSelectedFiles([]);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await refresh();
      setNotice(`已上传${title}框架。后续生成报告时会按它逐条对照。`);
    } catch {
      setNotice("上传失败，请检查文件大小（最多 10MB）和本地服务。");
    } finally {
      setUploading(false);
    }
  }

  async function handleToggle(file: KnowledgeFile) {
    setTogglingId(file.id);
    setNotice("");
    try {
      await updateReviewFrameworkFileEnabled(scope, file.id, file.enabled === false);
      await refresh();
      setNotice(file.enabled === false ? "框架已启用。" : "框架已停用，后续报告回退到系统默认框架。");
    } catch {
      setNotice("更新框架状态失败，请检查本地服务。");
    } finally {
      setTogglingId(null);
    }
  }

  async function handleDelete(file: KnowledgeFile) {
    if (!window.confirm(`确定删除复盘框架「${file.name}」吗？`)) return;
    setDeletingId(file.id);
    setNotice("");
    try {
      await deleteReviewFrameworkFile(scope, file.id);
      await refresh();
      setNotice("复盘框架已删除。");
    } catch {
      setNotice("删除失败，请检查本地服务。");
    } finally {
      setDeletingId(null);
    }
  }

  const modeLabel = overview?.mode === "custom" ? "自定义复盘框架" : "系统默认复盘框架";
  return (
    <section className="review-framework-panel" aria-label={`${title}复盘框架`}>
      <header className="review-framework-header">
        <div>
          <span className="review-framework-kicker">复盘框架</span>
          <strong>{modeLabel}</strong>
          <span>{overview?.notice || (loading ? "正在读取当前框架…" : "未启用自定义复盘框架，当前使用系统默认复盘框架。")}</span>
        </div>
        <em className={overview?.mode === "custom" ? "is-custom" : ""}>
          {overview?.mode === "custom" ? `已启用 ${overview.active_count} 个` : "系统默认"}
        </em>
      </header>

      <p className="review-framework-help">
        如果你有自己的复盘体系，可以在这里上传。系统会保留原有数据校验，并对能自动计算的条目给出依据；
        不能自动判断的条目会明确标为“需人工复盘”。没有上传或全部停用时，自动使用系统默认框架。
      </p>

      <div className="review-framework-upload-row">
        <label className="knowledge-file-picker">
          <span>选择复盘框架文件</span>
          <input
            ref={fileInputRef}
            aria-label={`上传${title}框架`}
            type="file"
            multiple
            accept=".txt,.md,.markdown,.csv,.json,.yaml,.yml,.pdf,.docx"
            onChange={(event) => {
              setSelectedFiles(Array.from(event.target.files || []));
              setNotice("");
            }}
          />
        </label>
        <button
          className="button-primary"
          type="button"
          disabled={!selectedFiles.length || uploading}
          onClick={() => void handleUpload()}
        >
          {uploading ? "上传中" : "上传框架"}
        </button>
      </div>

      {overview?.files.length ? (
        <div className="review-framework-files">
          {overview.files.map((file) => (
            <article key={file.id}>
              <div className="review-framework-file-row">
                <div>
                  <strong>{file.name}</strong>
                  <span>
                    {file.enabled === false ? "已停用" : "已启用"} ·{" "}
                    {file.parse_status === "parsed" ? "文本已解析" : "仅保存，未解析出文本"}
                  </span>
                </div>
                <div className="review-framework-file-actions">
                  <button
                    type="button"
                    className="knowledge-file-toggle"
                    aria-label={`${file.enabled === false ? "启用" : "停用"}${file.name}`}
                    disabled={togglingId === file.id}
                    onClick={() => void handleToggle(file)}
                  >
                    {togglingId === file.id
                      ? "更新中"
                      : file.enabled === false
                        ? "启用"
                        : "停用"}
                  </button>
                  <button
                    type="button"
                    className="knowledge-file-delete"
                    aria-label={`删除${file.name}`}
                    disabled={deletingId === file.id}
                    onClick={() => void handleDelete(file)}
                  >
                    {deletingId === file.id ? "删除中" : "删除"}
                  </button>
                </div>
              </div>
              {file.preview ? <p>{file.preview}</p> : null}
            </article>
          ))}
        </div>
      ) : (
        <div className="review-framework-empty">
          <strong>没有自定义框架</strong>
          <span>当前报告继续使用系统默认复盘框架。</span>
        </div>
      )}

      {notice ? <p className="review-framework-notice">{notice}</p> : null}
    </section>
  );
}
