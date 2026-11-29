from pathlib import Path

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
