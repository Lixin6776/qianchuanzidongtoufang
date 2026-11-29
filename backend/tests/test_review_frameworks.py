import base64
from datetime import UTC, date, datetime

import pytest

from app.execution.cdp.fixture_adapter import MetricSnapshot
from app.services.action_planner import PlanSnapshot
from app.services.analytics import AnalyticsService, ComputedMetrics
from app.services.live_review import build_live_review
from app.services.material_analysis import (
    MaterialAnalysisStore,
    build_material_analysis,
    generate_and_publish_material_analysis,
)
from app.services.monitor import AsyncMonitorService, MonitorProfile, SnapshotReading
from app.services.review_frameworks import ReviewFrameworkStore


def test_live_review_renders_custom_framework_check_without_hiding_data_warning():
    snapshot = MetricSnapshot(
        captured_at=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        freshness="fresh",
        plan_status="ended",
        plan_budget=5000,
        spend=4200,
        gmv=7560,
        orders=63,
        views=1800,
        online_viewers=0,
        roi=1.8,
        gpm=4200,
    )
    metrics = AnalyticsService().compute(snapshot)
    profile = MonitorProfile(
        version=1,
        business_direction="稳定放量",
        primary_objective="ROI >= 2.5",
        hard_constraints={"roi_target": 2.5},
    )

    review = build_live_review(
        snapshot,
        metrics,
        profile,
        snapshot.captured_at,
        custom_framework="1. 先看综合营销 ROI 是否达标\n2. 再看 GPM 和曝光观看率\n3. 主播状态需要人工判断",
    )

    report = review["report_markdown"]
    assert "自定义复盘框架对照" in report
    assert "综合营销 ROI" in report
    assert "GPM" in report
    assert "需人工复盘" in report
    assert "数据校验" in report


def test_material_analysis_renders_custom_framework_check():
    metrics = ComputedMetrics(
        roi=2.1,
        gpm=3800,
        spend=5000,
        gmv=10500,
        orders=90,
        online_viewers=25,
        views=5000,
        exposure_view_rate=4.2,
        view_conversion_rate=5.1,
    )

    report = build_material_analysis(
        None,
        None,
        generated_at=datetime(2026, 11, 29, 8, 0, tzinfo=UTC),
        day_metrics=metrics,
        custom_framework="1. 核对素材消耗和 ROI\n2. 看新素材数量\n3. 检查主播表现",
    )

    markdown = report["report_markdown"]
    assert "自定义复盘框架对照" in markdown
    assert "素材消耗" in markdown
    assert "ROI" in markdown
    assert "需人工复盘" in markdown



def test_store_defaults_to_system_framework_without_upload(tmp_path):
    store = ReviewFrameworkStore(tmp_path / "frameworks")

    live = store.overview("live_review")
    material = store.overview("material_review")

    assert live["mode"] == "default"
    assert live["active_count"] == 0
    assert live["files"] == []
    assert material["mode"] == "default"
    assert "系统默认" in live["notice"]


def test_uploaded_frameworks_are_isolated_by_scope(tmp_path):
    store = ReviewFrameworkStore(tmp_path / "frameworks")
    item = store.save_file(
        "live_review",
        "直播框架.md",
        "1. 先看综合营销 ROI\n2. 再看 GPM".encode(),
        "text/markdown",
    )

    assert item["parse_status"] == "parsed"
    assert store.overview("live_review")["mode"] == "custom"
    assert store.overview("material_review")["mode"] == "default"
    assert "综合营销 ROI" in store.active_text("live_review")
    assert store.active_text("material_review") is None


def test_disabling_or_deleting_last_framework_falls_back_to_default(tmp_path):
    store = ReviewFrameworkStore(tmp_path / "frameworks")
    item = store.save_file(
        "material_review",
        "素材框架.txt",
        "检查素材消耗与 ROI".encode(),
        "text/plain",
    )

    disabled = store.set_file_enabled("material_review", item["id"], False)
    assert disabled["enabled"] is False
    assert store.overview("material_review")["mode"] == "default"
    assert store.active_text("material_review") is None

    store.set_file_enabled("material_review", item["id"], True)
    assert store.overview("material_review")["mode"] == "custom"
    assert store.delete_file("material_review", item["id"]) is True
    assert store.overview("material_review")["mode"] == "default"


def test_review_framework_parses_docx(tmp_path):
    from docx import Document

    document = Document()
    document.add_paragraph("直播复盘：先核对 ROI，再看直播间承接和主播状态")
    path = tmp_path / "framework.docx"
    document.save(path)

    store = ReviewFrameworkStore(tmp_path / "frameworks")
    item = store.save_file(
        "live_review",
        "我的复盘框架.docx",
        path.read_bytes(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert item["parse_status"] == "parsed"
    assert "主播状态" in store.active_text("live_review")


def test_review_framework_api_upload_toggle_and_delete(client, tmp_path, monkeypatch):
    monkeypatch.setenv("QCA_REVIEW_FRAMEWORK_ROOT", str(tmp_path / "api-frameworks"))

    default = client.get("/api/review-frameworks/live_review")
    assert default.status_code == 200
    assert default.json()["mode"] == "default"

    payload = {
        "name": "自定义直播复盘.md",
        "content_base64": base64.b64encode("ROI 优先，再看 GPM".encode()).decode(),
        "content_type": "text/markdown",
    }
    created = client.post("/api/review-frameworks/live_review/files", json=payload)
    assert created.status_code == 201
    file_id = created.json()["id"]

    custom = client.get("/api/review-frameworks/live_review")
    assert custom.status_code == 200
    assert custom.json()["mode"] == "custom"
    assert custom.json()["files"][0]["name"] == "自定义直播复盘.md"
    assert "stored_name" not in custom.json()["files"][0]

    disabled = client.patch(
        f"/api/review-frameworks/live_review/files/{file_id}",
        json={"enabled": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert client.get("/api/review-frameworks/live_review").json()["mode"] == "default"

    deleted = client.delete(f"/api/review-frameworks/live_review/files/{file_id}")
    assert deleted.status_code == 204
    assert client.get("/api/review-frameworks/live_review").json()["files"] == []


def test_review_framework_api_rejects_unknown_scope(client):
    assert client.get("/api/review-frameworks/not_a_scope").status_code == 404

@pytest.mark.asyncio
async def test_material_generation_passes_active_custom_framework(tmp_path):
    from types import SimpleNamespace

    class FakeMonitor:
        def latest_event(self):
            return SimpleNamespace(
                metrics=ComputedMetrics(
                    roi=2.1,
                    gpm=3800,
                    spend=5000,
                    gmv=10500,
                    orders=90,
                    online_viewers=25,
                    views=5000,
                ),
                banner="稳定放量",
            )

    class FakeHub:
        async def publish(self, _payload):
            return None

    report = await generate_and_publish_material_analysis(
        FakeMonitor(),
        lambda: None,
        MaterialAnalysisStore(tmp_path / "materials.json"),
        FakeHub(),
        framework_provider=lambda: "核对素材消耗和 ROI",
    )

    assert "自定义复盘框架对照" in report["report_markdown"]


@pytest.mark.asyncio
async def test_live_monitor_passes_active_custom_framework_to_review(tmp_path):
    from app.services.live_review import LiveReviewStore

    snapshot = MetricSnapshot(
        captured_at=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        freshness="fresh",
        plan_status="ended",
        plan_budget=5000,
        spend=4200,
        gmv=7560,
        orders=63,
        views=1800,
        online_viewers=0,
        roi=1.8,
        gpm=4200,
    )

    async def provider():
        return SnapshotReading(snapshot=snapshot, source="cdp")

    store = LiveReviewStore(tmp_path / "reviews.json")
    service = AsyncMonitorService(
        provider,
        review_store=store,
        framework_provider=lambda: "先看综合营销 ROI，再看 GPM",
    )

    await service.tick()
    report = store.latest()["report_markdown"]

    assert "自定义复盘框架对照" in report

def test_no_uploaded_framework_keeps_default_report_section_absent():
    snapshot = MetricSnapshot(
        captured_at=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        freshness="fresh",
        plan_status="ended",
        plan_budget=5000,
        spend=4200,
        gmv=7560,
        orders=63,
        views=1800,
        online_viewers=0,
        roi=1.8,
        gpm=4200,
    )
    metrics = AnalyticsService().compute(snapshot)
    profile = MonitorProfile(
        version=1,
        business_direction="稳定放量",
        primary_objective="ROI >= 2.5",
        hard_constraints={"roi_target": 2.5},
    )

    review = build_live_review(snapshot, metrics, profile, snapshot.captured_at)

    assert "自定义复盘框架对照" not in review["report_markdown"]


def test_custom_framework_cannot_bypass_failed_data_check():
    snapshot = MetricSnapshot(
        captured_at=datetime(2026, 11, 29, 12, 0, tzinfo=UTC),
        freshness="fresh",
        plan_status="ended",
        plan_budget=5000,
        spend=4200,
        gmv=7560,
        orders=63,
        views=1800,
        online_viewers=0,
        roi=1.8,
        gpm=4200,
        exposure_count=100,
        view_count=200,
        product_clicks=50,
    )
    metrics = AnalyticsService().compute(snapshot)
    profile = MonitorProfile(
        version=1,
        business_direction="稳定放量",
        primary_objective="ROI >= 2.5",
        hard_constraints={"roi_target": 2.5},
    )

    review = build_live_review(
        snapshot,
        metrics,
        profile,
        snapshot.captured_at,
        custom_framework="先看 ROI",
    )

    report = review["report_markdown"]
    assert review["verify_passed"] is False
    assert "数据未通过校验" in report
    assert "已暂停自定义框架自动对照" in report

@pytest.mark.asyncio
async def test_material_analysis_job_regenerates_after_framework_changes(tmp_path):
    from types import SimpleNamespace

    from app.main import run_material_analysis_job
    from app.services.material_analysis import MaterialMetric

    store = MaterialAnalysisStore(tmp_path / "materials.json")
    store.add_if_absent(
        {
            "id": "old-framework-report",
            "date": "2026-10-14",
            "report_markdown": "旧报告",
            "metrics": {
                "report_schema": 5,
                "material_count": 50,
                "sampled_material_count": 50,
                "total_material_spend": 28756.76,
                "framework_mode": "default",
                "framework_fingerprint": "",
            },
        }
    )

    class FakeReader:
        def __init__(self):
            self.calls = 0

        async def read_with_total(self, _d):
            self.calls += 1
            return (
                [MaterialMetric(material_id="a", name="素材A", spend=1000, roi=2.0, gmv=2000, orders=10)],
                28756.76,
            )

    class FakeHub:
        async def publish(self, _payload):
            return None

    class FakeFrameworkStore:
        def active_text(self, scope):
            assert scope == "material_review"
            return "先核对素材消耗和 ROI"

    reader = FakeReader()
    event = SimpleNamespace(
        metrics=ComputedMetrics(
            roi=2.0,
            gpm=3000,
            spend=5000,
            gmv=10000,
            orders=80,
            online_viewers=20,
            views=5000,
        ),
        banner="稳定放量",
    )
    state = SimpleNamespace(
        latest_plan_snapshot=PlanSnapshot(id="plan-1", name="计划一", status="active", budget=5000, roi_goal=2.5),
        monitor_service=SimpleNamespace(latest_event=lambda: event),
        material_analysis_store=store,
        notification_hub=FakeHub(),
        material_reader=reader,
        review_framework_store=FakeFrameworkStore(),
    )

    report = await run_material_analysis_job(
        SimpleNamespace(state=state), analysis_date=date(2026, 10, 14)
    )

    assert reader.calls == 1
    assert report["id"] != "old-framework-report"
    assert "自定义复盘框架对照" in report["report_markdown"]
    assert report["metrics"]["framework_mode"] == "custom"
