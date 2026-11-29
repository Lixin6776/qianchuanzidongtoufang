from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.schemas import OpsTaskCreate

_WINDOW_TOLERANCE = timedelta(minutes=5)
_WINDOWS = (10, 30)
_METRIC_LABELS = {
    "roi": "ROI",
    "gpm": "GPM",
    "average_online_viewers": "平均在线",
    "spend_delta": "近5分钟消耗",
    "assist_share": "追投/调控占比",
    "cpm": "CPM",
    "data_quality": "数据质量",
}


def _numeric(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _short(value: Any, limit: int = 90) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _priority_severity(problem: str, index: int, level: str) -> str:
    if any(
        keyword in problem
        for keyword in ("数据", "读取失败", "场次", "未通过", "停滞", "来源")
    ):
        return "critical"
    if any(
        keyword in problem
        for keyword in ("ROI", "GPM", "消耗", "预算", "素材", "在线", "成交", "CPM")
    ):
        return "high"
    return "high" if index == 0 and level == "action" else "medium"


def _problem_category(problem: str) -> str:
    upper = problem.upper()
    if "ROI" in upper:
        return "roi"
    if "追投" in problem or "调控" in problem:
        return "assist"
    if "素材" in problem or "低效" in problem:
        return "material"
    if "GPM" in upper or "在线" in problem or "承接" in problem:
        return "conversion"
    if "CPM" in upper or "曝光" in problem:
        return "cpm"
    if "消耗" in problem or "流速" in problem:
        return "spend"
    return ""


def _priority_playbook(category: str) -> dict:
    playbooks = {
        "data_quality": {
            "action_title": "先恢复可信数据",
            "steps": ["重新读取当前场次", "确认来源、新鲜度和场次一致", "数据可信前不执行投放动作"],
            "success_criteria": "数据质量恢复为可信，场次和来源确认一致",
            "stop_condition": "数据质量持续异常时暂停所有投放判断",
        },
        "roi": {
            "action_title": "收缩低效消耗，争取 ROI 回到目标",
            "steps": ["收缩低效素材或追投预算", "10～20 分钟后复核 ROI", "继续下降则停止并回滚"],
            "success_criteria": "ROI 较动作前改善至少 0.10，或达到计划目标",
            "stop_condition": "ROI 继续下降至少 0.10，或数据质量异常时停止",
        },
        "assist": {
            "action_title": "下调追投占比，把量让给基础计划",
            "steps": ["追投整体下调 20%～30%", "观察基础计划消耗是否回升", "10 分钟后复核追投占比"],
            "success_criteria": "追投占比下降且基础消耗回升",
            "stop_condition": "基础消耗未回升或 ROI 明显恶化时停止",
        },
        "material": {
            "action_title": "处理高消耗低效素材，但不要直接删除",
            "steps": ["确认是否持续多天低跑量", "不直接删除高跑量素材", "必要时下调 ROI 目标刺激起量"],
            "success_criteria": "低效素材不再继续放大，ROI 止跌",
            "stop_condition": "素材继续放大且 ROI 恶化时停止并回滚",
        },
        "conversion": {
            "action_title": "先修承接，再考虑加量",
            "steps": ["检查直播画面、排品和话术", "10 分钟后复核 GPM 和转化", "承接未稳前不加量"],
            "success_criteria": "GPM 或观看成交转化率提升至少 5%",
            "stop_condition": "承接继续恶化或在线人数持续下降时停止",
        },
        "cpm": {
            "action_title": "控制高价流量，先降拿量成本",
            "steps": ["定位高 CPM 计划或素材", "收缩高成本流量", "复核 CPM 与 ROI 是否同步改善"],
            "success_criteria": "CPM 回落且 ROI 不恶化",
            "stop_condition": "CPM 继续升高或消耗失控时停止",
        },
        "spend": {
            "action_title": "定位放量计划，控制消耗流速",
            "steps": ["找到消耗突然放量的计划", "降低预算或追投调控", "10 分钟后复核流速和 ROI"],
            "success_criteria": "消耗流速回落且 ROI 止跌",
            "stop_condition": "消耗继续失控或 ROI 快速下降时停止",
        },
    }
    return playbooks.get(
        category,
        {
            "action_title": "核对证据后执行单一动作",
            "steps": ["核对完整报表和操作对象", "只执行一个最小动作", "10 分钟后复核结果"],
            "success_criteria": "目标指标改善且数据质量可信",
            "stop_condition": "指标继续恶化或数据质量异常时停止",
        },
    )


def _action_category(action: str) -> str:
    text = action.lstrip()
    upper = text.upper()
    if upper.startswith("综合营销 ROI") or "ROI：" in text:
        return "roi"
    if text.startswith(("追投", "降低追投")):
        return "assist"
    if "素材" in text or "低效" in text:
        return "material"
    if text.startswith("承接") or "GPM" in upper:
        return "conversion"
    if "CPM" in upper or "曝光" in text:
        return "cpm"
    if text.startswith(("消耗", "流速")):
        return "spend"
    return ""


def _match_action(
    problem: str,
    adjustments: list[str],
    used_indices: set[int],
) -> str:
    category = _problem_category(problem)
    if category:
        for index, action in enumerate(adjustments):
            if index in used_indices:
                continue
            if _action_category(action) == category:
                used_indices.add(index)
                return action
    for index, action in enumerate(adjustments):
        if index not in used_indices and len(adjustments) == 1:
            used_indices.add(index)
            return action
    return "打开完整报表核对证据后再决定是否操作；本轮不追加新的账户写动作"


def build_priority_actions(
    problems: list[str],
    adjustments: list[str],
    data_quality: dict,
    *,
    level: str = "normal",
    limit: int = 3,
) -> list[dict]:
    """把异常收敛为最多 3 个问题，每个问题只配一个动作。"""
    quality_status = str((data_quality or {}).get("status") or "unknown")
    if quality_status not in {"good", "unknown"}:
        issues = [
            str(item).strip()
            for item in (data_quality or {}).get("issues") or []
            if str(item).strip()
        ]
        playbook = _priority_playbook("data_quality")
        return [
            {
                "rank": 1,
                "severity": "critical",
                "problem": "数据质量不可信：" + ("；".join(issues) or "场次、来源或新鲜度未确认"),
                "action": "先恢复并核验当前场次数据：重新读取并确认来源、新鲜度和场次；数据可信前不执行投放动作",
                **playbook,
                "verify_minutes": 10,
            }
        ]

    clean_problems = [str(item).strip() for item in problems if str(item).strip()]
    clean_adjustments = [
        str(item).strip() for item in adjustments if str(item).strip()
    ]
    items: list[dict] = []
    seen_problems: set[str] = set()
    used_adjustments: set[int] = set()
    for index, problem in enumerate(clean_problems):
        if problem in seen_problems:
            continue
        seen_problems.add(problem)
        action = _match_action(problem, clean_adjustments, used_adjustments)
        playbook = _priority_playbook(_problem_category(problem))
        items.append(
            {
                "rank": len(items) + 1,
                "severity": _priority_severity(problem, index, level),
                "problem": problem,
                "action": action,
                **playbook,
                "verify_minutes": 10,
            }
        )
        if len(items) >= limit:
            break
    return items


def _focus_metric(report: dict) -> str:
    text = " ".join(
        [
            *(str(item) for item in report.get("problems") or []),
            *(str(item) for item in report.get("adjustments") or []),
        ]
    )
    upper = text.upper()
    if "GPM" in upper:
        return "gpm"
    if "在线" in text or "承接" in text:
        return "average_online_viewers"
    if "流速" in text or "消耗" in text:
        return "spend_delta"
    return "roi"


def _focus_metric_from_priority(problem: str) -> str:
    category = _problem_category(problem)
    return {
        "roi": "roi",
        "material": "roi",
        "assist": "assist_share",
        "conversion": "gpm",
        "cpm": "cpm",
        "spend": "spend_delta",
    }.get(category, "roi")


def _assist_share(report: dict) -> float | None:
    split = report.get("spend_split") or {}
    basic = _numeric(split.get("basic_spend"))
    assist = _numeric(split.get("assist_spend"))
    if basic is None or assist is None or basic + assist <= 0:
        return None
    return assist / (basic + assist) * 100


def _success_and_stop(report: dict, focus_metric: str, baseline: dict) -> tuple[str, str]:
    value = baseline.get(focus_metric)
    target = report.get("roi_target")
    if focus_metric == "roi":
        base_text = f"{float(value):.2f}" if value is not None else "--"
        target_text = (
            f"，或达到目标 ROI {float(target):.2f}" if target is not None else ""
        )
        success = (
            f"10 分钟内综合营销 ROI 较动作前 {base_text} 改善至少 0.10{target_text}；"
            "30 分钟不回落"
        )
        stop = (
            "若 10 分钟内 ROI 较动作前下降至少 0.10、数据质量非可信、"
            "场次不一致或消耗异常放大，停止动作并回滚；30 分钟仍未改善按失败处理"
        )
        return success, stop
    label = _METRIC_LABELS.get(focus_metric, focus_metric)
    if focus_metric in {"assist_share", "cpm"}:
        success = f"10 分钟内 {label} 较动作前下降至少 5%，且下一轮数据质量为可信"
        stop = (
            f"若 10 分钟内 {label} 继续上升至少 5%、数据质量非可信或场次不一致，"
            "停止动作并回滚；30 分钟仍未改善按失败处理"
        )
        return success, stop
    success = f"10 分钟内 {label} 较动作前提升至少 5%，且下一轮数据质量为可信"
    stop = (
        f"若 10 分钟内 {label} 继续下降至少 5%、数据质量非可信或场次不一致，"
        "停止动作并回滚；30 分钟仍未改善按失败处理"
    )
    return success, stop


def _decision_evidence(baseline: dict) -> list[dict]:
    fields = (
        ("roi", "ROI", baseline.get("roi"), baseline.get("roi_target")),
        ("gpm", "GPM", baseline.get("gpm"), None),
        ("spend_delta", "近5分钟消耗", baseline.get("spend_delta"), None),
        ("cpm", "CPM", baseline.get("cpm"), None),
        ("assist_share", "追投/调控占比", baseline.get("assist_share"), None),
        ("average_online_viewers", "平均在线", baseline.get("average_online_viewers"), None),
    )
    evidence: list[dict] = []
    for key, label, value, target in fields:
        if value is None:
            continue
        item = {"key": key, "label": label, "value": value}
        if target is not None:
            item["target"] = target
        evidence.append(item)
    return evidence


def build_live_watch_task(
    report: dict,
    *,
    now: datetime | None = None,
    priority_index: int = 0,
    account_id: str | None = None,
) -> OpsTaskCreate:
    """把一份盯盘报表转成带基线、验证窗口和止损条件的运营任务。"""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    quality = report.get("data_quality") or {}
    quality_status = str(quality.get("status") or "unknown")
    problems = [str(item).strip() for item in report.get("problems") or [] if str(item).strip()]
    adjustments = [
        str(item).strip() for item in report.get("adjustments") or [] if str(item).strip()
    ]
    priority_actions = report.get("priority_actions") or build_priority_actions(
        problems, adjustments, quality, level=str(report.get("level") or "normal")
    )
    if priority_actions and not 0 <= priority_index < len(priority_actions):
        raise ValueError("Priority index is out of range")
    top_action = (
        priority_actions[priority_index] if priority_actions else {}
    )
    problem = str(top_action.get("problem") or "本周期未返回明确异常")
    action = str(
        top_action.get("action")
        or "暂不执行账户写操作，继续观察下一周期"
    )

    focus_metric = (
        "data_quality"
        if quality_status not in {"good", "unknown"}
        else _focus_metric_from_priority(problem)
    )
    baseline = {
        "captured_at": report.get("captured_at") or report.get("created_at"),
        "roi": report.get("roi"),
        "gpm": report.get("gpm"),
        "spend": report.get("spend"),
        "spend_delta": report.get("spend_delta"),
        "cpm": report.get("cpm"),
        "assist_share": _assist_share(report),
        "gmv": report.get("gmv"),
        "average_online_viewers": report.get("average_online_viewers"),
        "online_samples": report.get("online_samples"),
        "roi_target": report.get("roi_target"),
        "data_quality_status": quality_status,
    }
    if focus_metric == "data_quality":
        success = "重新读取后数据质量为可信、场次已确认，且字段完整"
        stop = "数据质量持续非可信时，不生成或执行任何投放动作"
    else:
        success, stop = _success_and_stop(report, focus_metric, baseline)

    priority = (
        "high"
        if report.get("level") == "action" or quality_status not in {"good", "unknown"}
        else "medium"
    )
    action_title = str(top_action.get("action_title") or action)
    observation_window_minutes = int(top_action.get("verify_minutes") or 10)
    decision = {
        "account_id": account_id or report.get("aavid") or report.get("account_id") or "",
        "room_id": report.get("live_room_id"),
        "room_name": report.get("room_name"),
        "session_started_at": report.get("live_started_at"),
        "source": report.get("source"),
        "captured_at": baseline.get("captured_at"),
        "data_quality": dict(quality),
        "evidence": _decision_evidence(baseline),
        "expected_effect": success,
        "observation_window_minutes": observation_window_minutes,
    }
    steps = [str(step) for step in top_action.get("steps") or [] if str(step).strip()]
    payload = OpsTaskCreate(
        title=f"执行：{_short(action_title)}",
        description=(
            f"问题：{problem}\n"
            f"建议动作：{action_title}\n"
            f"执行步骤：{'；'.join(steps) if steps else action}\n"
            f"完整说明：{action}\n"
            f"数据依据：ROI {report.get('roi')} / GPM {report.get('gpm')} / "
            f"平均在线 {report.get('average_online_viewers')} / "
            f"近5分钟消耗 {report.get('spend_delta')}\n"
            f"来源报表：{report.get('id')}（{report.get('captured_at') or report.get('created_at')}）"
        ),
        source_type="live_watch",
        source_id=report.get("id"),
        owner="当前投手",
        priority=priority,
        due_at=moment + timedelta(minutes=10),
        success_criteria=success,
        stop_condition=stop,
        context={
            "report_id": report.get("id"),
            "problem": problem,
            "action": action,
            "action_title": action_title,
            "steps": steps,
            "priority_success_criteria": top_action.get("success_criteria"),
            "priority_stop_condition": top_action.get("stop_condition"),
            "focus_metric": focus_metric,
            "priority_index": priority_index,
            "priority_action": top_action,
            "baseline": baseline,
            "session_started_at": report.get("live_started_at"),
            "live_room_id": report.get("live_room_id"),
            "room_name": report.get("room_name"),
            "verification_windows_minutes": list(_WINDOWS),
            "data_quality": quality,
            "decision": decision,
        },
    )
    return payload


def _report_value(report: dict, focus_metric: str) -> float | None:
    if focus_metric == "data_quality":
        return 1.0 if (report.get("data_quality") or {}).get("status") == "good" else 0.0
    if focus_metric == "assist_share":
        return _assist_share(report)
    value = report.get(focus_metric)
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _same_context(report: dict, context: dict) -> bool:
    session = _as_datetime(context.get("session_started_at"))
    report_session = _as_datetime(report.get("live_started_at"))
    if session is not None and report_session is not None and session != report_session:
        return False
    room_id = str(context.get("live_room_id") or "").strip()
    report_room_id = str(report.get("live_room_id") or "").strip()
    if room_id and report_room_id and room_id != report_room_id:
        return False
    return True


def _nearest_window(
    reports: list[dict],
    *,
    created_at: datetime,
    target_minutes: int,
    focus_metric: str,
) -> tuple[dict | None, bool]:
    target = created_at + timedelta(minutes=target_minutes)
    best: dict | None = None
    best_gap: float | None = None
    blocked_by_quality = False
    for report in reports:
        observed = _as_datetime(report.get("captured_at") or report.get("created_at"))
        if observed is None or observed <= created_at:
            continue
        gap = abs((observed - target).total_seconds())
        if gap > _WINDOW_TOLERANCE.total_seconds():
            continue
        quality = report.get("data_quality") or {}
        if quality.get("status") != "good":
            blocked_by_quality = True
            continue
        value = _report_value(report, focus_metric)
        if value is None:
            continue
        if best_gap is None or gap < best_gap:
            best_gap = gap
            best = {
                "target_minutes": target_minutes,
                "observed_at": observed.isoformat(),
                "value": value,
                "delta": None,
                "data_quality": quality.get("status"),
            }
    return best, blocked_by_quality


def _classify(focus_metric: str, baseline: Any, value: float) -> str:
    if focus_metric == "data_quality":
        return "success" if value >= 1.0 else "failure"
    try:
        base = float(baseline) if baseline is not None else None
    except (TypeError, ValueError):
        base = None
    if base is None:
        return "neutral"
    if focus_metric == "roi":
        delta = value - base
        if delta >= 0.10:
            return "success"
        if delta <= -0.10:
            return "failure"
        return "neutral"
    if base == 0:
        return "neutral"
    pct = (value - base) / abs(base) * 100
    if focus_metric in {"assist_share", "cpm"}:
        if pct <= -5:
            return "success"
        if pct >= 5:
            return "failure"
        return "neutral"
    if pct >= 5:
        return "success"
    if pct <= -5:
        return "failure"
    return "neutral"


def compute_task_verification(
    task: Any,
    reports: list[dict],
    *,
    now: datetime | None = None,
) -> dict | None:
    context = getattr(task, "context", None) or {}
    baseline = context.get("baseline") or {}
    focus_metric = str(context.get("focus_metric") or "roi")
    created_at = _as_datetime(getattr(task, "created_at", None))
    if created_at is None or not baseline:
        return None
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    eligible = [
        report
        for report in reports
        if str(report.get("source") or "") != "cdp-error"
        and _same_context(report, context)
    ]
    windows: dict[int, dict] = {}
    blocked_any = False
    for minutes in _WINDOWS:
        window, blocked = _nearest_window(
            eligible,
            created_at=created_at,
            target_minutes=minutes,
            focus_metric=focus_metric,
        )
        blocked_any = blocked_any or blocked
        if window is not None:
            window["suggested_verdict"] = _classify(
                focus_metric, baseline.get(focus_metric), window["value"]
            )
            base_value = baseline.get(focus_metric)
            if base_value is not None:
                try:
                    window["delta"] = round(float(window["value"]) - float(base_value), 2)
                except (TypeError, ValueError):
                    window["delta"] = None
            else:
                window["delta"] = None
            windows[minutes] = window

    selected = windows.get(10) or windows.get(30)
    if selected is None:
        elapsed = (moment - created_at).total_seconds()
        if blocked_any:
            status = "insufficient_data"
            verdict = "insufficient_data"
            message = "10 分钟验证缺少可信数据；本轮不能判定动作有效，请先恢复数据质量"
        elif elapsed < 15 * 60:
            status = "pending"
            verdict = "pending"
            message = "等待 10 分钟验证数据"
        else:
            status = "insufficient_data"
            verdict = "insufficient_data"
            message = "验证窗口内没有可信的同场次数据，不能判断动作效果"
    else:
        status = "ready"
        verdict = selected["suggested_verdict"]
        label = _METRIC_LABELS.get(focus_metric, focus_metric)
        change = selected.get("delta")
        change_text = f"{change:+.2f}" if isinstance(change, (int, float)) else "--"
        if focus_metric == "roi":
            value_text = f"{selected['value']:.2f}"
        else:
            value_text = f"{selected['value']:.2f}"
        if verdict == "success":
            message = f"10 分钟 {label} {value_text}（{change_text}）→ 建议保留动作"
        elif verdict == "failure":
            message = f"10 分钟 {label} {value_text}（{change_text}）→ 建议停止并回滚"
        else:
            message = f"10 分钟 {label} {value_text}（{change_text}）→ 效果未确认，继续观察"

    return {
        "status": status,
        "suggested_verdict": verdict,
        "focus_metric": focus_metric,
        "focus_label": _METRIC_LABELS.get(focus_metric, focus_metric),
        "baseline": baseline,
        "window_10m": windows.get(10),
        "window_30m": windows.get(30),
        "message": message,
        "checked_at": moment.isoformat(),
    }
