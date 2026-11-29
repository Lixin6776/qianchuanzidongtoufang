from __future__ import annotations

from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OpsTask
from app.schemas import OpsTaskCreate, OpsTaskUpdate


class OpsTaskService:
    VALID_STATUSES: ClassVar[set[str]] = {"open", "in_progress", "done", "dismissed"}
    VALID_OUTCOMES: ClassVar[set[str]] = {
        "pending",
        "positive",
        "negative",
        "inconclusive",
        "blocked",
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self) -> list[OpsTask]:
        return list(
            self.session.scalars(select(OpsTask).order_by(OpsTask.updated_at.desc()))
        )

    @staticmethod
    def create_model(payload: OpsTaskCreate) -> OpsTask:
        moment = datetime.now(UTC)
        return OpsTask(
            **payload.model_dump(exclude={"notify_feishu"}),
            status="open",
            result="",
            created_at=moment,
            updated_at=moment,
        )

    def create(self, payload: OpsTaskCreate) -> OpsTask:
        item = self.create_model(payload)
        self.session.add(item)
        self.session.commit()
        self.session.refresh(item)
        return item

    def create_from_live_watch(
        self, report: dict, priority_index: int = 0, account_id: str | None = None
    ) -> OpsTask:
        report_id = str(report.get("id") or "").strip()
        if not report_id:
            raise ValueError("Watch report id is required")
        if priority_index < 0:
            raise ValueError("Priority index must be non-negative")
        existing_tasks = list(
            self.session.scalars(
                select(OpsTask).where(
                    OpsTask.source_type == "live_watch",
                    OpsTask.source_id == report_id,
                )
            )
        )
        for task in existing_tasks:
            if int((task.context or {}).get("priority_index", 0)) == priority_index:
                return task
        from app.services.decision_loop import build_live_watch_task

        return self.create(
            build_live_watch_task(
                report,
                priority_index=priority_index,
                account_id=account_id,
            )
        )

    def get(self, task_id: str) -> OpsTask:
        item = self.session.get(OpsTask, task_id)
        if item is None:
            raise LookupError("Ops task not found")
        return item

    def update(self, task_id: str, payload: OpsTaskUpdate) -> OpsTask:
        item = self.get(task_id)
        changes = payload.model_dump(exclude_unset=True)
        outcome_status = changes.pop("outcome_status", None)
        outcome_note = changes.pop("outcome_note", None)
        if outcome_status is not None and outcome_status not in self.VALID_OUTCOMES:
            raise ValueError("Invalid decision outcome")
        if "status" in changes and changes["status"] not in self.VALID_STATUSES:
            raise ValueError("Invalid ops task status")
        for key, value in changes.items():
            setattr(item, key, value)
        moment = datetime.now(UTC)
        item.updated_at = moment
        if outcome_status is not None:
            context = dict(item.context or {})
            context["outcome"] = {
                "status": outcome_status,
                "note": outcome_note or "",
                "recorded_at": moment.isoformat(),
            }
            item.context = context
        elif changes.get("status") == "done":
            context = dict(item.context or {})
            if not context.get("outcome"):
                context["outcome"] = {
                    "status": "inconclusive",
                    "note": "任务已完成，但没有形成可验证的正负结论",
                    "recorded_at": moment.isoformat(),
                }
                item.context = context
        if changes.get("status") == "done":
            item.completed_at = moment
        elif changes.get("status") in {"open", "in_progress"}:
            item.completed_at = None
        self.session.commit()
        self.session.refresh(item)
        return item

    @staticmethod
    def format_feishu(item: OpsTask) -> tuple[str, str]:
        context = item.context if isinstance(item.context, dict) else {}
        decision = context.get("decision") if isinstance(context.get("decision"), dict) else {}
        outcome = context.get("outcome") if isinstance(context.get("outcome"), dict) else {}
        scope = " / ".join(
            str(value)
            for value in (
                decision.get("account_id"),
                decision.get("room_name") or decision.get("room_id"),
                decision.get("source"),
            )
            if value
        )
        due = item.due_at.astimezone().strftime("%Y-%m-%d %H:%M") if item.due_at else "未设置"
        body = (
            f"- 数据作用域：{scope or '未配置'}\n"
            f"- 数据时间：{decision.get('captured_at') or '未记录'}\n"
            f"- 预期效果：{decision.get('expected_effect') or item.success_criteria or '未填写'}\n"
            f"- 观察窗口：{decision.get('observation_window_minutes') or 10} 分钟\n"
            f"- 决策结果：{outcome.get('status') or '待验证'}\n"
            f"- 结果依据：{outcome.get('note') or '未填写'}\n"
            f"- 负责人：{item.owner or '未分配'}\n"
            f"- 优先级：{item.priority}\n"
            f"- 截止时间：{due}\n"
            f"- 成功标准：{item.success_criteria or '未填写'}\n"
            f"- 止损条件：{item.stop_condition or '未填写'}\n"
            f"- 任务说明：{item.description or '无'}"
        )
        return (f"运营任务：{item.title}", body)
