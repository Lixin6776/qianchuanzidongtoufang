import inspect
import json
import statistics
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

from app.services.action_planner import PlanSnapshot
from app.services.analytics import ComputedMetrics
from app.services.monitor import MonitorEvent
from app.services.review_frameworks import framework_fingerprint, render_framework_check

MATERIAL_ANALYSIS_PATH = (
    Path(__file__).resolve().parents[3] / ".local" / "material_analyses.json"
)


class MaterialMetric(BaseModel):
    material_id: str
    name: str
    spend: float = 0.0
    roi: float | None = None
    gmv: float = 0.0
    orders: int = 0
    order_cost: float | None = None
    ctr: float | None = None
    conversion_rate: float | None = None
    created_at: str = ""
    tags: tuple[str, ...] = Field(default_factory=tuple)


def _currency(value: float | None) -> str:
    return "--" if value is None else f"¥{value:,.2f}"


def _ratio(value: float | None) -> str:
    return "--" if value is None else f"{value:.2f}"


def _percentage(value: float | None) -> str:
    return "--" if value is None else f"{value:.2f}%"


def _safe_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _short_name(value: str, limit: int = 42) -> str:
    return value if len(value) <= limit else f"{value[: limit - 1]}…"


def _generic_directions(roi_met: bool | None) -> tuple[str, list[str]]:
    if roi_met is None:
        return (
            "尚未读取到 ROI 目标，先按通用优化方向生成素材建议。",
            [
                "保持商品和落地页不变，按痛点、效果、信任感各制作 2 条素材做并行测试。",
                "前 3 秒直接展示用户问题和产品使用场景，减少泛品牌介绍。",
                "增加真人实测、直播现场演示和用户评价，提升停留与转化。",
                "统一素材变量，只改变开场和表达方式，方便后续判断哪类内容更有效。",
            ],
        )
    if roi_met:
        return (
            "整体 ROI 达到目标，优先复制有效素材结构并做小幅变体。",
            [
                "复刻当前高 ROI 素材的前 3 秒钩子，保持同一产品卖点和表达节奏。",
                "围绕高转化素材制作 3–5 条变体，只替换开场画面、口播顺序或字幕样式。",
                "增加真实使用场景和直播切片，优先保留能直接说明产品效果的内容。",
                "保持新素材与原素材的商品、定向和落地页一致，避免同时更换多个变量。",
            ],
        )
    return (
        "整体 ROI 未达到目标，新素材应减少泛化卖点，强化直接转化理由。",
        [
            "减少纯价格促销和泛流量表达，改为痛点、效果演示、真实反馈三类方向。",
            "前 3 秒直接展示用户问题和使用前后对比，避免长铺垫和重复品牌介绍。",
            "增加真人实测、直播现场演示和用户评价截图，强化停留与转化。",
            "按痛点、效果、信任感各制作 2 条素材，统一商品和落地页，方便后续对比。",
        ],
    )


def _placement_view(materials: list[MaterialMetric], roi_target: float | None) -> str:
    """素材投放视角：按"该做什么动作"分档，而不是只罗列数字。"""
    spent = [item for item in materials if item.spend > 0]
    if not spent:
        return ""
    total = sum(item.spend for item in spent)
    ranked = sorted(spent, key=lambda item: item.spend, reverse=True)
    cutoff = max(500.0, total * 0.05)

    def share(count: int) -> float:
        return sum(item.spend for item in ranked[:count]) / total * 100 if total else 0.0

    ctrs = [item.ctr for item in spent if item.ctr is not None]
    convs = [item.conversion_rate for item in spent if item.conversion_rate is not None]
    ctr_median = statistics.median(ctrs) if ctrs else None
    conv_median = statistics.median(convs) if convs else None

    running = [item for item in spent if item.spend >= cutoff]
    winners = [
        item for item in running
        if roi_target is not None and item.roi is not None and item.roi >= roi_target
    ]
    losers = [
        item for item in running
        if roi_target is not None and item.roi is not None and item.roi < roi_target * 0.8
    ]
    high_click_low_conv = [
        item for item in spent
        if ctr_median is not None and conv_median is not None
        and item.ctr is not None and item.conversion_rate is not None
        and item.ctr >= ctr_median and item.conversion_rate < conv_median
    ]
    efficient_low_spend = [
        item for item in spent
        if roi_target is not None and item.roi is not None
        and item.roi >= roi_target and item.spend < cutoff
    ]

    def block(title: str, items: list[MaterialMetric], action: str) -> list[str]:
        lines = [f"**{title}**"]
        if not items:
            lines.append("- 暂无。")
            lines.append("")
            return lines
        for item in items[:5]:
            lines.append(
                f"- {_short_name(item.name)}：消耗 {_currency(item.spend)} / ROI {_ratio(item.roi)}"
                f" / 点击率 {_percentage(item.ctr)} / 转化率 {_percentage(item.conversion_rate)}"
                f" / 订单 {item.orders}"
            )
        lines.append(f"- **动作**：{action}")
        lines.append("")
        return lines

    lines = ["### 四、素材投放视角（按动作分档）", ""]
    lines.append(
        f"**消耗集中度**：Top1 {share(1):.1f}% · Top3 {share(3):.1f}% · Top5 {share(5):.1f}%"
    )
    if share(3) >= 60:
        lines.append(
            "- ⚠️ 前 3 条素材吃掉六成以上消耗 —— 过度依赖少数素材，"
            "一旦其中一条衰退，整体流速会明显掉。需要提前准备替代素材。"
        )
    elif share(3) <= 30:
        lines.append("- 消耗分散，单条素材影响有限；重点看整体结构，而不是押注某一条。")
    else:
        lines.append("- 消耗集中度中等，属于正常范围。")
    lines.append("")
    lines.extend(
        block(
            "① 跑量 + ROI 达标（可加量 / 复制结构）",
            winners,
            "优先复制这类素材的前 3 秒钩子和表达结构，小幅加量；一次只改一个变量。",
        )
    )
    lines.extend(
        block(
            "② 跑量 + ROI 不达标（要收缩 / 替换）",
            losers,
            "先不要直接删（会损失探索和跑量）；优先降追投目标或换素材测试，"
            "并核对是素材问题还是承接问题。",
        )
    )
    lines.extend(
        block(
            "③ 高点击低转化（素材吸引人，但承接没接住）",
            high_click_low_conv,
            "问题多半不在素材本身：检查落地页 / 价格机制 / 货品匹配；"
            "必要时换承接话术，而不是急着换素材。",
        )
    )
    lines.extend(
        block(
            "④ 高效低量（值得加量测试）",
            efficient_low_spend,
            "ROI 达标但消耗不大 —— 用新建追投或小幅加预算给它量，观察 10~20 分钟 ROI 是否守住。",
        )
    )
    return "\n".join(lines)


def _material_table(materials: list[MaterialMetric]) -> str:
    lines = [
        "| 素材 | 消耗 | 综合ROI | 成交金额 | 订单 | 点击率 | 转化率 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in materials[:8]:
        lines.append(
            f"| {_safe_cell(_short_name(item.name))} | {_currency(item.spend)} | "
            f"{_ratio(item.roi)} | {_currency(item.gmv)} | {item.orders} | "
            f"{_percentage(item.ctr)} | {_percentage(item.conversion_rate)} |"
        )
    return "\n".join(lines)


def _date_from_text(value: str) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace(" ", "T")).date()
    except ValueError:
        return None


def _comparison_table(rows: list[dict]) -> str:
    lines = [
        "| 素材 | 今日消耗 | 昨日消耗 | 消耗变化 | 综合ROI |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        item = row["material"]
        previous_spend = float(row["previous_spend"])
        delta = float(row["delta"])
        if previous_spend <= 0:
            change = f"新增 {_currency(delta)}"
        else:
            change = f"{delta:+,.2f} ({row['change_pct']:+.1f}%)"
        lines.append(
            f"| {_safe_cell(_short_name(item.name))} | {_currency(item.spend)} | "
            f"{_currency(previous_spend)} | {change} | {_ratio(item.roi)} |"
        )
    return "\n".join(lines)


def _new_material_section(
    new_materials: list[MaterialMetric],
    new_material_spend: float,
    total_spend: float,
) -> str:
    if not new_materials:
        return "本日读取范围内没有发现新素材。"
    share = (new_material_spend / total_spend * 100) if total_spend else 0.0
    lines = [
        f"- 新素材上新：{len(new_materials)} 条",
        f"- 新素材消耗：{_currency(new_material_spend)}，占今日素材总消耗 {share:.1f}%",
        "",
        _material_table(new_materials),
    ]
    return "\n".join(lines)


def _material_change_section(
    change_rows: list[dict],
    growth_rows: list[dict],
    decline_rows: list[dict],
    stopped_rows: list[dict],
    has_previous: bool,
) -> str:
    if not has_previous:
        return "未读取到上一日素材数据，今天暂时只生成基础消耗和新素材分析。"
    if not change_rows and not stopped_rows:
        return "今天没有可用于对比的素材消耗变化。"

    def render_rows(rows: list[dict], increase: bool) -> list[str]:
        if not rows:
            return ["- 暂无。"]
        result = []
        for row in rows[:5]:
            item = row["material"]
            delta = float(row["delta"])
            result.append(
                f"- {_short_name(item.name)}：今日 {_currency(item.spend)}，"
                f"昨日 {_currency(float(row['previous_spend']))}，"
                f"变化 {delta:+,.2f}。"
            )
        return result

    sections = []
    if change_rows:
        sections.append(_comparison_table(change_rows[:10]))
    sections.extend(
        [
            "#### 增长素材",
            *render_rows(growth_rows, increase=True),
            "#### 下降素材",
            *render_rows(decline_rows, increase=False),
            "#### 停止消耗素材",
            *(
                [
                    f"- {_short_name(row['material'].name)}：昨日 {_currency(float(row['previous_spend']))}，今日 0，已停止消耗。"
                    for row in stopped_rows[:5]
                ]
                or ["- 暂无。"]
            ),
        ]
    )
    return "\n".join(sections)


def _material_analysis(
    materials: list[MaterialMetric],
    previous_materials: list[MaterialMetric] | None,
    roi_target: float | None,
    analysis_date: date,
    server_total_spend: float | None = None,
) -> tuple[str, str, str, list[str], dict]:
    spent = [item for item in materials if item.spend > 0]
    spent.sort(key=lambda item: item.spend, reverse=True)
    previous_by_id = {item.material_id: item for item in (previous_materials or [])}
    current_by_id = {item.material_id: item for item in materials}
    sample_spend = sum(item.spend for item in spent)
    # 总消耗优先用服务端聚合值：素材列表一天有一两千条（大量长尾），
    # 明细只取前 N 条，用明细求和会少算约 10%（实测 10-14 少 10.4%）。
    total_spend = server_total_spend if server_total_spend is not None else sample_spend
    high_spend_cutoff = max(500.0, total_spend * 0.05) if total_spend else 0.0
    running = [item for item in spent if item.spend >= high_spend_cutoff]
    running_spend = sum(item.spend for item in running)

    new_materials = [
        item for item in materials if _date_from_text(item.created_at) == analysis_date
    ]
    new_material_spend = sum(item.spend for item in new_materials)

    winners = [
        item
        for item in spent
        if roi_target is not None and item.roi is not None and item.roi >= roi_target
    ]
    losers = [
        item
        for item in spent
        if roi_target is not None
        and item.roi is not None
        and item.roi < roi_target * 0.8
        and item.spend >= high_spend_cutoff
    ]

    change_rows: list[dict] = []
    for item in spent:
        previous = previous_by_id.get(item.material_id)
        previous_spend = previous.spend if previous is not None else 0.0
        delta = item.spend - previous_spend
        change_pct = (delta / previous_spend * 100) if previous_spend > 0 else 0.0
        change_rows.append(
            {
                "material": item,
                "previous_spend": previous_spend,
                "delta": delta,
                "change_pct": change_pct,
            }
        )
    change_rows.sort(key=lambda row: abs(float(row["delta"])), reverse=True)
    growth_rows = [
        row for row in change_rows if float(row["delta"]) > 0 and float(row["previous_spend"]) > 0
    ]
    decline_rows = [
        row for row in change_rows if float(row["delta"]) < 0 and float(row["previous_spend"]) > 0
    ]
    newly_spent_rows = [
        row for row in change_rows if float(row["previous_spend"]) <= 0 and float(row["delta"]) > 0
    ]
    growth_rows.extend(newly_spent_rows)
    stopped_rows = [
        {
            "material": previous,
            "previous_spend": previous.spend,
        }
        for material_id, previous in previous_by_id.items()
        if previous.spend > 0
        and (
            material_id not in current_by_id
            or current_by_id[material_id].spend <= 0
        )
    ]

    new_share = (new_material_spend / total_spend * 100) if total_spend else 0.0
    assessment = (
        f"本日读取到 {len(materials)} 条素材，总消耗 {_currency(total_spend)}；"
        f"新素材 {len(new_materials)} 条，消耗 {_currency(new_material_spend)}，"
        f"占今日素材消耗 {new_share:.1f}%；跑量素材 {len(running)} 条，"
        f"消耗 {_currency(running_spend)}。"
    )

    directions: list[str] = []
    if winners:
        best = winners[0]
        directions.append(
            f"优先复刻「{_short_name(best.name)}」：综合ROI {_ratio(best.roi)}，"
            f"消耗 {_currency(best.spend)}，围绕同钩子、同卖点制作 3–5 条变体。"
        )
    elif new_materials:
        best_new = max(new_materials, key=lambda item: item.spend)
        directions.append(
            f"新素材中消耗最高的是「{_short_name(best_new.name)}」："
            f"消耗 {_currency(best_new.spend)}，ROI {_ratio(best_new.roi)}，"
            "先判断这条新素材是否值得继续放量。"
        )
    else:
        directions.append("暂时没有达到目标ROI的素材，先用痛点、效果演示、真实反馈三类方向补足素材池。")

    if growth_rows:
        top_growth = growth_rows[0]["material"]
        directions.append(
            f"继续观察放量素材「{_short_name(top_growth.name)}」："
            f"今日消耗 {_currency(top_growth.spend)}，较上一日增加。"
        )
    if losers:
        directions.append(
            "对高消耗低效素材「"
            + "」「".join(_short_name(item.name, 24) for item in losers[:2])
            + "」先降低测试优先级，不直接复制其结构。"
        )
    if stopped_rows:
        directions.append(
            "有素材已经停止消耗，先核对是主动暂停、预算撞线还是素材失效，再决定是否重新测试。"
        )
    directions.extend(
        [
            "新素材一次只改一个主要变量，保持商品、定向和落地页一致，方便对比。",
            "每天至少保留一批新素材测试位，优先验证前 3 秒钩子、卖点和信任证明。",
        ]
    )

    summary = {
        "report_schema": 5,
        "material_count": len(materials),
        "sampled_material_count": len(spent),
        "sampled_material_spend": sample_spend,
        "total_material_spend": total_spend,
        "new_material_count": len(new_materials),
        "new_material_spend": new_material_spend,
        "running_material_count": len(running),
        "running_material_spend": running_spend,
        "previous_material_count": len(previous_materials or []),
        "growth_count": len(growth_rows),
        "decline_count": len(decline_rows),
        "stopped_count": len(stopped_rows),
    }
    return (
        assessment,
        _new_material_section(new_materials, new_material_spend, total_spend),
        _material_change_section(
            change_rows,
            growth_rows,
            decline_rows,
            stopped_rows,
            previous_materials is not None,
        ),
        directions,
        summary,
    )


def _structured_material_actions(
    materials: list[MaterialMetric],
    roi_target: float | None,
) -> list[dict]:
    """把素材判断压成可创建实验的结构化动作。"""
    spent = [item for item in materials if item.spend > 0]
    if not spent:
        return []
    total = sum(item.spend for item in spent)
    cutoff = max(500.0, total * 0.05)
    actions: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(item: MaterialMetric, action_type: str, title: str, reason: str) -> None:
        key = (item.material_id, action_type)
        if key in seen:
            return
        seen.add(key)
        criteria = (
            {"roi_min": round(roi_target, 2), "min_orders": 10}
            if roi_target is not None
            else {"roi_improvement_min": 0.1, "min_orders": 10}
        )
        actions.append(
            {
                "key": f"{item.material_id}:{action_type}",
                "material_id": item.material_id,
                "material_name": item.name,
                "action_type": action_type,
                "title": title,
                "reason": reason,
                "baseline": {
                    "spend": round(item.spend, 2),
                    "roi": item.roi,
                    "orders": item.orders,
                    "ctr": item.ctr,
                    "conversion_rate": item.conversion_rate,
                },
                "success_criteria": criteria,
                "stop_condition": "素材消耗持续下降或 ROI 低于观察基线，停止实验并复核素材与承接。",
            }
        )

    for item in spent:
        if roi_target is not None and item.roi is not None and item.roi < roi_target * 0.8:
            add(
                item,
                "optimize_conversion",
                "优化承接或测试新素材",
                f"素材 ROI {item.roi:.2f} 低于目标 {roi_target:.2f} 的 80%，先检查承接和内容匹配，不直接删除高跑量素材。",
            )
        elif roi_target is not None and item.roi is not None and item.roi >= roi_target:
            if item.spend < cutoff:
                add(
                    item,
                    "increase_test_budget",
                    "增加测试预算",
                    f"素材 ROI {item.roi:.2f} 达标但消耗仅 ¥{item.spend:,.2f}，可小步增加测试预算。",
                )
            else:
                add(
                    item,
                    "replicate_winner",
                    "复刻高 ROI 素材",
                    f"素材 ROI {item.roi:.2f} 达到目标 {roi_target:.2f}，优先复制开场钩子和表达结构做变体。",
                )

    return actions[:12]


def build_material_analysis(
    plan: PlanSnapshot | None,
    event: MonitorEvent | None,
    generated_at: datetime | None = None,
    materials: list[MaterialMetric] | None = None,
    report_date: date | None = None,
    materials_error: str | None = None,
    previous_materials: list[MaterialMetric] | None = None,
    server_total_spend: float | None = None,
    day_metrics: ComputedMetrics | None = None,
    account_note: str | None = None,
    custom_framework: str | None = None,
) -> dict:
    now = generated_at or datetime.now(UTC)
    analysis_date = report_date or now.astimezone().date()
    account_note_line = f"\n- ⚠️ {account_note}" if account_note else ""
    # 账户口径优先用"目标那天"的读数（day_metrics）；拿不到才退回最近一次盯盘读数。
    if day_metrics is not None:
        metrics = day_metrics
    else:
        metrics = event.metrics if event is not None else None
    roi_target = plan.roi_goal if plan is not None else None
    roi = metrics.roi if metrics is not None else plan.roi if plan is not None else None
    roi_met = None if roi_target is None else (roi is not None and roi >= roi_target)

    if materials is not None and (materials or previous_materials):
        assessment, new_section, change_section, directions, summary = _material_analysis(
            materials,
            previous_materials,
            roi_target,
            analysis_date,
            server_total_spend=server_total_spend,
        )
    else:
        assessment, directions = _generic_directions(roi_met)
        summary = {
            "report_schema": 5,
            "material_count": 0,
            "sampled_material_count": 0,
            "sampled_material_spend": 0.0,
            "total_material_spend": server_total_spend if server_total_spend is not None else 0.0,
            "new_material_count": 0,
            "new_material_spend": 0.0,
            "running_material_count": 0,
            "running_material_spend": 0.0,
            "previous_material_count": len(previous_materials or []),
            "growth_count": 0,
            "decline_count": 0,
            "stopped_count": 0,
        }
        if materials_error:
            detail = f"素材明细读取失败：{materials_error}"
        else:
            detail = "当前页面暂未暴露稳定的素材级明细，本报告先基于直播间整体投放结果生成新素材方向。"
        new_section = detail
        change_section = "未读取到可对比的素材消耗数据。"

    metrics_payload = metrics.model_dump(mode="json") if metrics is not None else {}
    metrics_payload.update(summary)
    metrics_payload["framework_mode"] = "custom" if custom_framework else "default"
    metrics_payload["framework_fingerprint"] = framework_fingerprint(custom_framework)
    placement_section = _placement_view(list(materials or []), roi_target)
    material_spend = sum(max(0.0, item.spend) for item in (materials or []))
    weighted_ctr = (
        sum(item.ctr * max(0.0, item.spend) for item in (materials or []) if item.ctr is not None)
        / material_spend
        if material_spend > 0
        and any(item.ctr is not None for item in (materials or []))
        else None
    )
    weighted_conversion = (
        sum(
            item.conversion_rate * max(0.0, item.spend)
            for item in (materials or [])
            if item.conversion_rate is not None
        )
        / material_spend
        if material_spend > 0
        and any(item.conversion_rate is not None for item in (materials or []))
        else None
    )
    framework_section = render_framework_check(
        "material_review",
        custom_framework,
        {
            "spend": _currency(summary["total_material_spend"]),
            "total_material_spend": _currency(summary["total_material_spend"]),
            "roi": _ratio(roi),
            "gmv": _currency(metrics.gmv if metrics is not None else None),
            "orders": metrics.orders if metrics is not None else None,
            "ctr": f"{weighted_ctr:.2f}%" if weighted_ctr is not None else None,
            "conversion_rate": (
                f"{weighted_conversion:.2f}%" if weighted_conversion is not None else None
            ),
            "new_material_count": f"{summary['new_material_count']} 条",
            "running_material_count": f"{summary['running_material_count']} 条",
            "data_check": (
                "已读取素材级明细"
                if materials
                else ("素材明细读取失败" if materials_error else "未读取到素材级明细")
            ),
        },
        section_title="七、自定义复盘框架对照",
    )
    report = f"""## 素材分析报告｜{analysis_date.isoformat()}

### 一、每日素材消耗概况

- 计划：{plan.name if plan is not None else "暂无法读取"}
- 素材总消耗：{_currency(summary["total_material_spend"])}
- 有消耗素材数：{summary["sampled_material_count"]} 条（按消耗降序取的明细样本，长尾未逐条列出）
- 新素材上新：{summary["new_material_count"]} 条
- 新素材消耗：{_currency(summary["new_material_spend"])}
- 跑量素材数：{summary["running_material_count"]} 条
- 跑量素材消耗：{_currency(summary["running_material_spend"])}
- 综合成本：{_currency(metrics.spend if metrics is not None else None)}
- 综合营销 ROI：{_ratio(roi)}
- 净成交金额：{_currency(metrics.gmv if metrics is not None else None)}
- 整体成交订单数：{metrics.orders if metrics is not None else "--"}
- GPM：{_currency(metrics.gpm) if metrics is not None and metrics.gpm is not None else "--"}
- 目标ROI：{_ratio(roi_target)}
- 长期策略约束：{event.banner if event is not None else "暂无法读取"}{account_note_line}

{assessment}

### 二、新素材情况

{new_section}

### 三、跑量素材较上一日变化

{change_section}

{placement_section}

### 五、素材产出方向

{chr(10).join(f"- {item}" for item in directions)}

### 六、执行提醒

- 本报告只提供素材产出和调整方向，不自动上传、替换或绑定素材。
- 素材选择和预算调整属于账户写操作，必须先预览并由用户确认。
- 操作执行前必须等待明确授权，可执行权限以当前运营模式为准。

{framework_section}"""
    return {
        "id": str(uuid.uuid4()),
        "date": analysis_date.isoformat(),
        "created_at": now.isoformat(),
        "report_markdown": report,
        "metrics": metrics_payload,
        "framework_mode": "custom" if custom_framework else "default",
        "framework_fingerprint": framework_fingerprint(custom_framework),
        "materials": [item.model_dump(mode="json") for item in (materials or [])],
        "material_actions": _structured_material_actions(list(materials or []), roi_target),
    }


class MaterialAnalysisStore:
    def __init__(self, path: Path = MATERIAL_ANALYSIS_PATH) -> None:
        self.path = path

    def list_analyses(self) -> list[dict]:
        # 按日期倒序（最新在前）。文件是按写入顺序追加的，老报告的日期可能排在前面，
        # 直接返回会导致 UI 顶部显示很久以前的报告（真实踩过：顶部一直是旧报告，
        # 最新的反而在最下面）。
        items = self._read()
        return sorted(items, key=lambda item: str(item.get("date") or ""), reverse=True)

    def latest(self) -> dict | None:
        items = self.list_analyses()
        return items[0] if items else None

    def add_if_absent(self, report: dict) -> dict:
        items = self._read()
        existing_index = next(
            (index for index, item in enumerate(items) if item.get("date") == report.get("date")),
            None,
        )
        if existing_index is not None:
            existing = items[existing_index]
            existing_metrics = existing.get("metrics", {}) or {}
            new_metrics = report.get("metrics", {}) or {}
            existing_count = int(existing_metrics.get("material_count", 0) or 0)
            new_count = int(new_metrics.get("material_count", 0) or 0)
            existing_spend = float(existing_metrics.get("total_material_spend") or 0.0)
            new_spend = float(new_metrics.get("total_material_spend") or 0.0)
            # 总消耗是"数据全不全"最可靠的信号（现在来自服务端精确聚合）：
            # 消耗更高就替换；消耗持平、素材数更多也替换；
            # 报告格式版本更高（修复了口径/算法）也替换。
            # 否则保留旧报告，避免用更差的数据覆盖。
            new_schema = int(new_metrics.get("report_schema") or 0)
            existing_schema = int(existing_metrics.get("report_schema") or 0)
            existing_framework = str(existing_metrics.get("framework_fingerprint") or "")
            new_framework = str(new_metrics.get("framework_fingerprint") or "")
            framework_changed = existing_framework != new_framework
            better = (
                framework_changed
                or new_schema > existing_schema
                or new_spend > existing_spend
                or (new_spend == existing_spend and new_count > existing_count)
            )
            if not better:
                return existing
            items[existing_index] = report
            self._write(items)
            return report
        items.append(report)
        self._write(items)
        return report

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return payload if isinstance(payload, list) else []

    def _write(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(items, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


async def generate_and_publish_material_analysis(
    monitor_service,
    plan_provider,
    store: MaterialAnalysisStore,
    hub,
    material_reader=None,
    analysis_date: date | None = None,
    day_metrics: ComputedMetrics | None = None,
    account_note: str | None = None,
    framework_provider: Callable[[], str | None] | None = None,
) -> dict:
    event = monitor_service.latest_event() if hasattr(monitor_service, "latest_event") else None
    if event is None:
        event = monitor_service.tick()
        if inspect.isawaitable(event):
            event = await event
    custom_framework = None
    if framework_provider is not None:
        try:
            custom_framework = framework_provider()
        except Exception:  # noqa: BLE001
            custom_framework = None
    materials = None
    previous_materials = None
    materials_error = None
    server_total_spend: float | None = None
    if material_reader is not None and analysis_date is not None:
        try:
            if hasattr(material_reader, "read_with_total"):
                materials, server_total_spend = await material_reader.read_with_total(
                    analysis_date
                )
            else:
                materials = await material_reader.read(analysis_date)
        except Exception as exc:  # noqa: BLE001
            materials_error = str(exc)
        if materials is not None:
            try:
                previous_materials = await material_reader.read(
                    analysis_date - timedelta(days=1)
                )
            except Exception:  # noqa: BLE001
                previous_materials = None
    report = store.add_if_absent(
        build_material_analysis(
            plan_provider(),
            event,
            materials=materials,
            previous_materials=previous_materials,
            report_date=analysis_date,
            materials_error=materials_error,
            server_total_spend=server_total_spend,
            day_metrics=day_metrics,
            account_note=account_note,
            custom_framework=custom_framework,
        )
    )
    await hub.publish(
        {
            "type": "material_analysis",
            "id": report["id"],
            "message": report["report_markdown"],
            "created_at": report["created_at"],
        }
    )
    return report
