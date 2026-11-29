from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from app.services.knowledge_base import KnowledgeBaseStore

FRAMEWORK_ROOT = Path(__file__).resolve().parents[3] / ".local" / "review_frameworks"
SCOPE_LABELS = {
    "live_review": "直播复盘",
    "material_review": "素材复盘",
}
MAX_FRAMEWORK_FILE_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class FrameworkCheck:
    key: str
    label: str
    keywords: tuple[str, ...]


LIVE_CHECKS = (
    FrameworkCheck("roi", "综合营销 ROI", ("roi", "投产", "综合营销")),
    FrameworkCheck("gpm", "GPM", ("gpm", "千次观看")),
    FrameworkCheck("cpm", "CPM", ("cpm", "千次曝光")),
    FrameworkCheck("exposure_view_rate", "曝光观看率", ("曝光观看率", "进入率", "观看率")),
    FrameworkCheck("view_conversion_rate", "观看成交转化率", ("观看成交转化率", "转化率")),
    FrameworkCheck("spend", "综合成本", ("消耗", "成本", "花费")),
    FrameworkCheck("orders", "成交订单", ("订单", "成交单")),
    FrameworkCheck("gmv", "净成交金额", ("gmv", "成交金额", "净成交")),
    FrameworkCheck("online_viewers", "平均在线人数", ("在线", "人数")),
    FrameworkCheck("data_check", "数据校验", ("数据校验", "数据准确性", "校验")),
)
MATERIAL_CHECKS = (
    FrameworkCheck("spend", "素材总消耗", ("消耗", "成本", "花费")),
    FrameworkCheck("roi", "综合营销 ROI", ("roi", "投产")),
    FrameworkCheck("gmv", "净成交金额", ("gmv", "成交金额", "净成交")),
    FrameworkCheck("orders", "成交订单", ("订单", "成交单")),
    FrameworkCheck("ctr", "素材点击率", ("点击率", "ctr")),
    FrameworkCheck("conversion_rate", "素材转化率", ("转化率", "cvr")),
    FrameworkCheck("new_material_count", "新素材数量", ("新素材", "上新")),
    FrameworkCheck("running_material_count", "跑量素材数量", ("跑量",)),
    FrameworkCheck("total_material_spend", "素材总消耗", ("素材消耗", "总消耗")),
    FrameworkCheck("data_check", "数据校验", ("数据校验", "数据准确性", "校验")),
)


def framework_fingerprint(text: str | None) -> str:
    value = (text or "").strip()
    if not value:
        return ""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _clean_items(text: str, limit: int = 28) -> list[str]:
    items: list[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip().strip("-*• ").strip()
        if not line:
            continue
        # 去掉常见序号，保留原始检查项文本。
        if line[:1].isdigit():
            index = 0
            while index < len(line) and line[index].isdigit():
                index += 1
            if index < len(line) and line[index] in ".、)）:：":
                line = line[index + 1 :].strip()
        if not line or line.startswith("#"):
            continue
        items.append(line)
        if len(items) >= limit:
            break
    return items


def _values_for(scope: str, values: Mapping[str, object] | None) -> dict[str, object]:
    return dict(values or {})


def render_framework_check(
    scope: str,
    framework_text: str | None,
    values: Mapping[str, object] | None = None,
    *,
    section_title: str,
) -> str:
    """Render a conservative self-check against an uploaded framework.

    The system only fills values it can derive from the current report. Any
    other framework item is explicitly marked for manual review; it is never
    claimed as verified just because the item exists.
    """
    if not framework_text or not framework_text.strip():
        return ""
    checks = LIVE_CHECKS if scope == "live_review" else MATERIAL_CHECKS
    items = _clean_items(framework_text)
    if not items:
        items = ["上传的复盘框架没有可识别的检查条目。"]

    rows = []
    auto_count = 0
    missing_count = 0
    manual_count = 0
    value_map = _values_for(scope, values)
    for item in items:
        lowered = item.lower()
        matched = next(
            (
                check
                for check in checks
                if any(keyword.lower() in lowered for keyword in check.keywords)
            ),
            None,
        )
        if matched is None:
            status = "需人工复盘"
            evidence = "当前数据不足以自动判断；请按上传框架人工核对。"
            manual_count += 1
        elif matched.key not in value_map or value_map[matched.key] in (None, ""):
            status = "数据缺失"
            evidence = f"{matched.label}：当前报告没有读到可用数据，请人工核对。"
            missing_count += 1
        else:
            status = "已自动填入指标"
            evidence = f"{matched.label}：{value_map[matched.key]}"
            auto_count += 1
        rows.append(f"| {item} | {status} | {evidence} |")

    return "\n".join(
        [
            f"### {section_title}",
            "",
            (
                "> 以下是按你上传的复盘框架逐条对照，数据校验仍然优先。系统只自动填入能从当前报告确定的数据指标，不代表整条流程已自动判断；"
                "没有数据或无法计算的条目明确标为人工复盘。"
            ),
            "",
            f"- 指标已填入：{auto_count} 项",
            f"- 数据缺失：{missing_count} 项",
            f"- 需人工复盘：{manual_count} 项",
            "",
            "| 上传框架条目 | 系统对照结果 | 依据 |",
            "| --- | --- | --- |",
            *rows,
        ]
    )


def render_framework_data_blocked(scope: str, section_title: str) -> str:
    label = SCOPE_LABELS.get(scope, "复盘")
    return "\n".join(
        [
            f"### {section_title}",
            "",
            (
                f"> ⚠️ 本场{label}数据未通过校验，已暂停自定义框架自动对照。"
                "请先核对数据来源；数据确认后再重新生成报告。"
            ),
        ]
    )


class ReviewFrameworkStore:
    """Per-scope storage for user-uploaded review frameworks."""

    def __init__(self, root: Path | None = None) -> None:
        configured = os.environ.get("QCA_REVIEW_FRAMEWORK_ROOT")
        self.root = Path(root or configured or FRAMEWORK_ROOT)

    @staticmethod
    def _validate_scope(scope: str) -> str:
        if scope not in SCOPE_LABELS:
            raise ValueError("不支持的复盘框架类型")
        return scope

    def _store(self, scope: str) -> KnowledgeBaseStore:
        return KnowledgeBaseStore(self.root / self._validate_scope(scope))

    def overview(self, scope: str) -> dict:
        self._validate_scope(scope)
        store = self._store(scope)
        files = [KnowledgeBaseStore._public(item) for item in store.list_files()]
        active = [
            item
            for item in files
            if item.get("enabled", True) and item.get("parse_status") == "parsed"
        ]
        mode = "custom" if active else "default"
        return {
            "scope": scope,
            "label": f"{SCOPE_LABELS[scope]}框架",
            "mode": mode,
            "active_count": len(active),
            "files": files,
            "notice": (
                "已启用自定义复盘框架；后续生成的报告会按它做对照。"
                if active
                else "未启用自定义复盘框架，当前使用系统默认复盘框架。"
            ),
        }

    def active_text(self, scope: str, limit: int = 12000) -> str | None:
        text = self._store(scope).knowledge_excerpt(limit=limit).strip()
        return text or None

    def save_file(self, scope: str, name: str, content: bytes, content_type: str = "") -> dict:
        if len(content) > MAX_FRAMEWORK_FILE_BYTES:
            raise ValueError("文件超过 10MB 限制")
        return self._store(scope).save_file(name, content, content_type)

    def set_file_enabled(self, scope: str, item_id: str, enabled: bool) -> dict:
        return self._store(scope).set_file_enabled(item_id, enabled)

    def delete_file(self, scope: str, item_id: str) -> bool:
        return self._store(scope).delete_file(item_id)
