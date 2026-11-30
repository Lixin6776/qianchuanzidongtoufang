from __future__ import annotations

from collections import defaultdict
from typing import Any


def _outcome_of(task: Any) -> dict:
    context = task.context if isinstance(getattr(task, "context", None), dict) else {}
    outcome = context.get("outcome")
    return outcome if isinstance(outcome, dict) else {}


def _action_of(task: Any) -> str:
    context = task.context if isinstance(getattr(task, "context", None), dict) else {}
    decision = context.get("decision") if isinstance(context.get("decision"), dict) else {}
    return str(
        decision.get("action_title")
        or context.get("action_title")
        or decision.get("problem")
        or ""
    ).strip()


def _confidence(evaluated: int, min_sample: int) -> str:
    if evaluated < min_sample:
        return "insufficient"
    if evaluated < min_sample * 2:
        return "low"
    if evaluated < max(20, min_sample * 4):
        return "medium"
    return "high"


def _recommendation(positive_rate: float | None, evaluated: int, min_sample: int) -> str:
    if positive_rate is None or evaluated < min_sample:
        return f"样本不足（{evaluated}/{min_sample}），继续验证，不调整规则"
    if positive_rate >= 0.6:
        return "历史反馈偏正向，可在后续决策中优先参考，但仍需人工确认"
    if positive_rate <= 0.4:
        return "历史反馈偏负向，建议降低同类建议优先级并先复核条件"
    return "正负反馈接近中性，继续积累样本后再判断"


def build_decision_learning_summary(tasks: list[Any], *, min_sample: int = 5) -> dict:
    minimum = max(1, int(min_sample))
    overall = {"positive": 0, "negative": 0, "inconclusive": 0, "blocked": 0}
    action_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"positive": 0, "negative": 0, "inconclusive": 0, "blocked": 0}
    )

    for task in tasks:
        outcome = _outcome_of(task)
        status = str(outcome.get("status") or "").strip()
        if status not in overall:
            continue
        overall[status] += 1
        action = _action_of(task)
        if action:
            action_stats[action][status] += 1

    actions: list[dict] = []
    for action, counts in action_stats.items():
        evaluated = counts["positive"] + counts["negative"]
        positive_rate = counts["positive"] / evaluated if evaluated else None
        actions.append(
            {
                "action": action,
                **counts,
                "evaluated": evaluated,
                "positive_rate": positive_rate,
                "confidence": _confidence(evaluated, minimum),
                "recommendation": _recommendation(positive_rate, evaluated, minimum),
            }
        )
    actions.sort(key=lambda item: (item["evaluated"], item["positive"]), reverse=True)
    evaluated_total = overall["positive"] + overall["negative"]
    return {
        **overall,
        "evaluated": evaluated_total,
        "min_sample": minimum,
        "actions": actions,
        "note": "仅统计当前工作台账户内的决策结果；样本不足时不自动调整规则，不跨账户共用经验。",
    }
