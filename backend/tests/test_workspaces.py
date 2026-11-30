from pathlib import Path

import pytest

from app.services.workspace_manager import WorkspaceManager


def test_workspace_manager_creates_persisted_isolated_workspace(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None

    item = manager.create_workspace(
        name="账户A-直播间1",
        room_name="直播间1",
        account_id="account-1",
    )

    assert item["name"] == "账户A-直播间1"
    assert item["backend_port"] >= 8000
    assert item["cdp_port"] >= 9222
    assert Path(item["path"]).is_dir()
    assert item["profile_dir"].endswith("chrome-profile")
    assert manager.list_workspaces()[0]["id"] == item["id"]

    reloaded = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    assert reloaded.list_workspaces()[0]["account_id"] == "account-1"


def test_workspace_manager_starts_and_stops_with_workspace_environment(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    item = manager.create_workspace(name="账户B", room_name="直播间B", account_id="account-2")
    captured = {}
    manager._spawn_backend = lambda workspace: captured.update(workspace) or 4321
    manager._wait_until_running = lambda workspace: True

    started = manager.start_workspace(item["id"])

    assert started["status"] == "running"
    assert started["pid"] == 4321
    assert captured["cdp_endpoint"].endswith(str(item["cdp_port"]))

    manager._terminate_process = lambda pid: captured.update({"stopped_pid": pid})
    stopped = manager.stop_workspace(item["id"])
    assert stopped["status"] == "stopped"
    assert captured["stopped_pid"] == 4321


def test_workspace_manager_rejects_duplicate_names(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    manager.create_workspace(name="重复工作台")

    try:
        manager.create_workspace(name="重复工作台")
    except ValueError as exc:
        assert "同名" in str(exc)
    else:
        raise AssertionError("duplicate workspace should be rejected")

def test_workspace_api_lists_creates_and_starts(client, monkeypatch):
    import app.api.workspaces as module

    item = {
        "id": "ws-1",
        "name": "账户A",
        "room_name": "直播间A",
        "account_id": "account-1",
        "backend_port": 8000,
        "cdp_port": 9222,
        "status": "stopped",
        "pid": None,
        "url": "http://127.0.0.1:8000",
    }

    class FakeManager:
        def list_workspaces(self):
            return [item]

        def create_workspace(self, **kwargs):
            return {**item, **kwargs}

        def start_workspace(self, workspace_id):
            return {**item, "status": "running", "pid": 1234}

        def stop_workspace(self, workspace_id):
            return item

    monkeypatch.setattr(module, "WorkspaceManager", lambda: FakeManager())
    listed = client.get("/api/workspaces")
    created = client.post(
        "/api/workspaces",
        json={"name": "账户A", "room_name": "直播间A", "account_id": "account-1"},
    )
    started = client.post("/api/workspaces/ws-1/start")

    assert listed.status_code == 200
    assert listed.json()[0]["id"] == "ws-1"
    assert created.status_code == 201
    assert created.json()["account_id"] == "account-1"
    assert started.status_code == 200
    assert started.json()["status"] == "running"

def test_workspace_sync_updates_code_and_copies_frontend(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    item = manager.create_workspace(name="同步测试")
    captured = {}
    manager._source_commit = lambda: "abc123"
    manager._workspace_git_status = lambda path: ""
    manager._checkout_workspace = lambda path, commit: captured.update(
        {"path": path, "commit": commit}
    )
    manager._copy_frontend_dist = lambda path: captured.update({"dist": path})

    updated = manager.sync_workspace(item["id"])

    assert updated["code_commit"] == "abc123"
    assert captured["commit"] == "abc123"
    assert captured["dist"] == Path(item["path"])


def test_workspace_backup_contains_database_and_local_data(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    item = manager.create_workspace(name="备份测试")
    path = Path(item["path"])
    (path / "backend").mkdir(exist_ok=True)
    (path / "backend" / "qianchuan.db").write_bytes(b"sqlite")
    (path / ".local").mkdir(exist_ok=True)
    (path / ".local" / "reviews.json").write_text("[]", encoding="utf-8")

    backup = manager.backup_workspace(item["id"])

    assert Path(backup["path"]).is_file()
    assert backup["bytes"] > 0
    import zipfile

    with zipfile.ZipFile(backup["path"]) as archive:
        names = set(archive.namelist())
    assert "backend/qianchuan.db" in names
    assert ".local/reviews.json" in names


def test_workspace_delete_requires_stopped_and_removes_after_backup(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    item = manager.create_workspace(name="删除测试")
    path = Path(item["path"])
    (path / ".local").mkdir(exist_ok=True)
    removed = {}
    manager._remove_workspace_tree = lambda target: removed.update({"path": target})

    result = manager.delete_workspace(item["id"])

    assert result["deleted"] is True
    assert Path(result["backup_path"]).is_file()
    assert removed["path"] == path
    assert manager.list_workspaces() == []

@pytest.mark.asyncio
async def test_workspace_overview_merges_live_metrics(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    manager.create_workspace(name="总览测试", room_name="直播间", account_id="acct")
    manager._port_open = lambda port: True

    async def fake_status(_item):
        return {"roi": 2.1, "gpm": 3200, "spend": 1000, "online_viewers": 30}

    manager._fetch_workspace_status = fake_status
    overview = await manager.overview_workspaces()

    assert overview[0]["live"]["roi"] == 2.1
    assert overview[0]["live"]["gpm"] == 3200

def test_workspace_restore_latest_backup_creates_safety_backup(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    item = manager.create_workspace(name="恢复测试")
    path = Path(item["path"])
    (path / "backend").mkdir(exist_ok=True)
    (path / ".local").mkdir(exist_ok=True)
    (path / "backend" / "qianchuan.db").write_bytes(b"original-db")
    (path / ".local" / "reviews.json").write_text("original", encoding="utf-8")
    first_backup = manager.backup_workspace(item["id"])
    (path / "backend" / "qianchuan.db").write_bytes(b"changed-db")
    (path / ".local" / "reviews.json").write_text("changed", encoding="utf-8")

    restored = manager.restore_workspace(item["id"])

    assert restored["restored"] is True
    assert Path(restored["backup_path"]).is_file()
    assert Path(restored["safety_backup_path"]).is_file()
    assert Path(restored["backup_path"]).resolve() == Path(first_backup["path"]).resolve()
    assert (path / "backend" / "qianchuan.db").read_bytes() == b"original-db"
    assert (path / ".local" / "reviews.json").read_text(encoding="utf-8") == "original"


def test_workspace_restore_rejects_unsafe_backup_path(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._prepare_workspace = lambda path: path.mkdir(parents=True)
    manager._copy_frontend_dist = lambda path: None
    item = manager.create_workspace(name="路径测试")
    outside = tmp_path / "outside.zip"
    outside.write_bytes(b"not-a-backup")

    try:
        manager.restore_workspace(item["id"], str(outside))
    except ValueError as exc:
        assert "备份" in str(exc)
    else:
        raise AssertionError("unsafe backup path should be rejected")

def test_import_existing_workspace_does_not_manage_or_delete_source_files(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    existing = tmp_path / "existing"
    (existing / "backend" / "app").mkdir(parents=True)
    (existing / "backend" / "app" / "main.py").write_text("app", encoding="utf-8")
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    manager._port_open = lambda port: False

    item = manager.import_workspace(
        name="已有工作台",
        path=existing,
        backend_port=8100,
        cdp_port=9300,
        room_name="直播间",
        account_id="acct",
    )

    assert item["imported"] is True
    assert item["managed"] is False
    assert Path(item["path"]) == existing.resolve()
    result = manager.delete_workspace(item["id"])
    assert result["deleted"] is True
    assert existing.exists()
    assert manager.list_workspaces() == []


def test_import_existing_workspace_rejects_current_source(tmp_path):
    source = tmp_path / "source"
    (source / "backend" / "app").mkdir(parents=True)
    (source / "backend" / "app" / "main.py").write_text("app", encoding="utf-8")
    manager = WorkspaceManager(root=tmp_path / "workspaces", source_root=source)
    try:
        manager.import_workspace(name="当前工作台", path=source)
    except ValueError as exc:
        assert "当前工作台" in str(exc)
    else:
        raise AssertionError("current source workspace should be rejected")
