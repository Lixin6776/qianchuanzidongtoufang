from app.schemas import OpsTaskCreate, OpsTaskUpdate
from app.services.decision_learning import build_decision_learning_summary
from app.services.ops_tasks import OpsTaskService


def _task_with_outcome(db_session, service, title, action, outcome):
    task = service.create(
        OpsTaskCreate(
            title=title,
            context={
                "decision": {"action_title": action},
            },
        )
    )
    return service.update(
        task.id,
        OpsTaskUpdate(status="done", outcome_status=outcome, outcome_note="test"),
    )


def test_decision_learning_requires_minimum_sample(db_session):
    service = OpsTaskService(db_session)
    for outcome in ("positive", "positive", "positive", "negative"):
        _task_with_outcome(db_session, service, "收缩动作", "收缩低效消耗", outcome)

    summary = build_decision_learning_summary(service.list(), min_sample=5)
    item = summary["actions"][0]

    assert item["positive"] == 3
    assert item["negative"] == 1
    assert item["evaluated"] == 4
    assert item["positive_rate"] == 0.75
    assert item["confidence"] == "insufficient"
    assert "样本不足" in item["recommendation"]


def test_decision_learning_summarizes_confident_action_feedback(db_session):
    service = OpsTaskService(db_session)
    for outcome in ("positive", "positive", "positive", "positive", "positive", "negative"):
        _task_with_outcome(db_session, service, "收缩动作", "收缩低效消耗", outcome)
    _task_with_outcome(db_session, service, "承接动作", "检查话术", "negative")

    summary = build_decision_learning_summary(service.list(), min_sample=5)
    actions = {item["action"]: item for item in summary["actions"]}

    assert summary["positive"] == 5
    assert summary["negative"] == 2
    assert actions["收缩低效消耗"]["confidence"] == "low"
    assert actions["收缩低效消耗"]["positive_rate"] == 5 / 6
    assert actions["检查话术"]["confidence"] == "insufficient"

def test_decision_learning_api_returns_action_feedback(client, db_session):
    service = OpsTaskService(db_session)
    for outcome in ("positive", "positive", "positive", "positive", "positive", "negative"):
        _task_with_outcome(db_session, service, "收缩动作", "收缩低效消耗", outcome)

    response = client.get("/api/ops-tasks/learning-summary?min_sample=5")

    assert response.status_code == 200
    data = response.json()
    assert data["evaluated"] == 6
    assert data["actions"][0]["action"] == "收缩低效消耗"
    assert data["actions"][0]["positive_rate"] == 5 / 6
