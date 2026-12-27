from datetime import UTC, datetime

from app.services.live_watch import LiveWatchService
from app.services.watch_log_store import SqliteWatchLogStore

NOW = datetime(2026, 12, 27, 15, 0, tzinfo=UTC)
SESSION_A = datetime(2026, 12, 27, 7, 0, tzinfo=UTC)
SESSION_B = datetime(2026, 12, 27, 8, 0, tzinfo=UTC)


def _report(report_id: str, *, session=SESSION_A, room_id="room-a", at=NOW) -> dict:
    return {
        "id": report_id,
        "created_at": at.isoformat(),
        "captured_at": at.isoformat(),
        "live_started_at": session.isoformat() if session else "",
        "live_room_id": room_id,
        "room_name": f"直播间 {room_id}",
        "session_status": "active",
        "source": "cdp",
        "level": "watch",
        "roi": 2.0,
        "roi_target": 2.5,
        "spend": 10000.0,
        "gmv": 20000.0,
        "gpm": 2000.0,
        "spend_delta": 500.0,
        "online_viewers": 50,
        "average_online_viewers": 45.0,
        "online_samples": 8,
        "problems": ["综合营销 ROI 未达标"],
        "adjustments": ["先收缩低效素材"],
        "priority_actions": [
            {
                "rank": 1,
                "severity": "high",
                "problem": "综合营销 ROI 未达标",
                "action": "先收缩低效素材",
                "action_title": "收缩低效消耗，争取 ROI 回到目标",
                "steps": ["收缩素材", "复核 ROI"],
                "success_criteria": "ROI 改善 0.10",
                "stop_condition": "ROI 继续下降时停止",
                "verify_minutes": 10,
            }
        ],
        "data_quality": {
            "status": "good",
            "label": "可信",
            "freshness": "fresh",
            "session_confirmed": True,
        },
    }


def test_status_uses_count_without_decoding_report_payloads(tmp_path):
    class TinyStore:
        def count(self):
            return 4827

        def latest(self):
            return {"id": "latest"}

        def list_logs(self, *args, **kwargs):
            raise AssertionError("status must not decode hundreds of report payloads")

    service = LiveWatchService(
        None,
        None,
        store=TinyStore(),
        state_path=tmp_path / "state.json",
    )

    result = service.status()

    assert result["reports"] == 4827
    assert result["latest"]["id"] == "latest"


def test_store_lists_only_reports_for_requested_session(tmp_path):
    store = SqliteWatchLogStore(tmp_path / "watch.sqlite3", tmp_path / "none.json")
    store.append(_report("a-1", session=SESSION_A, room_id="room-a"))
    store.append(_report("b-1", session=SESSION_B, room_id="room-b"))
    store.append(_report("a-legacy", session=None, room_id="room-a"))

    rows = store.list_logs_for_contexts([(SESSION_A.isoformat(), "room-a")])

    assert {row["id"] for row in rows} == {"a-1", "a-legacy"}


def test_empty_ops_task_list_skips_watch_report_decoding(client):
    class ExplodingStore:
        def list_logs(self, *args, **kwargs):
            raise AssertionError("empty task queue must not decode watch reports")

        def list_logs_for_contexts(self, *args, **kwargs):
            raise AssertionError("empty task queue must not query watch reports")

    client.app.state.live_watch_service.store = ExplodingStore()

    response = client.get("/api/ops-tasks")

    assert response.status_code == 200
    assert response.json() == []


def test_ops_task_api_reads_only_task_session_reports(client, tmp_path, monkeypatch):
    store = SqliteWatchLogStore(tmp_path / "watch.sqlite3", tmp_path / "none.json")
    store.append(_report("report-1"))
    store.append(_report("other-session", session=SESSION_B, room_id="room-b"))
    client.app.state.live_watch_service.store = store

    created = client.post("/api/ops-tasks/from-live-watch/report-1")
    assert created.status_code == 201
    task_id = created.json()["id"]

    def fail_full_scan(*args, **kwargs):
        raise AssertionError("task verification must not scan 5000 full reports")

    monkeypatch.setattr(store, "list_logs", fail_full_scan)

    listed = client.get("/api/ops-tasks")
    assert listed.status_code == 200
    assert any(item["id"] == task_id for item in listed.json())
