from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import httpx

DEFAULT_WORKSPACE_ROOT = Path(
    os.environ.get("QCA_WORKSPACE_ROOT")
    or (Path.home() / ".qianchuan-workspaces")
)

class WorkspaceManager:
    def __init__(self, root: Path | None = None, source_root: Path | None = None) -> None:
        self.root = Path(root or DEFAULT_WORKSPACE_ROOT)
        self.source_root = Path(source_root or Path(__file__).resolve().parents[3])
        self.registry_path = self.root / "workspaces.json"
        self.worktrees_dir = self.root / "workspaces"

    def list_workspaces(self) -> list[dict]:
        items = self._read()
        changed = False
        for item in items:
            previous = item.get("status")
            if self._port_open(int(item.get("backend_port") or 0)):
                item["status"] = "running"
            elif previous in {"running", "starting", "stopping"}:
                item["status"] = "stopped"
                item["pid"] = None
            item["url"] = self._url(item)
            changed = changed or previous != item["status"]
        if changed:
            self._write(items)
        return items

    def create_workspace(
        self,
        *,
        name: str,
        room_name: str = "",
        account_id: str = "",
    ) -> dict:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("工作台名称不能为空")
        items = self._read()
        if any(item.get("name") == clean_name for item in items):
            raise ValueError("已存在同名工作台")
        used_backend = {int(item.get("backend_port") or 0) for item in items}
        used_cdp = {int(item.get("cdp_port") or 0) for item in items}
        backend_port = self._find_free_port(8000, used_backend)
        cdp_port = self._find_free_port(9222, used_cdp)
        workspace_id = f"ws-{uuid.uuid4().hex[:8]}"
        workspace_path = self.worktrees_dir / workspace_id
        profile_dir = workspace_path / "chrome-profile"
        self._prepare_workspace(workspace_path)
        self._copy_frontend_dist(workspace_path)
        profile_dir.mkdir(parents=True, exist_ok=True)
        item = {
            "id": workspace_id,
            "name": clean_name,
            "room_name": room_name.strip(),
            "account_id": account_id.strip(),
            "path": str(workspace_path),
            "backend_port": backend_port,
            "cdp_port": cdp_port,
            "cdp_endpoint": f"http://127.0.0.1:{cdp_port}",
            "profile_dir": str(profile_dir),
            "url": f"http://127.0.0.1:{backend_port}",
            "status": "stopped",
            "pid": None,
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
            "code_commit": self._source_commit(),
        }
        items.append(item)
        self._write(items)
        return item

    def start_workspace(self, workspace_id: str) -> dict:
        item = self._get(workspace_id)
        if self._port_open(int(item["backend_port"])):
            item["status"] = "running"
            self._update(item)
            return item
        pid = self._spawn_backend(item)
        item["pid"] = pid
        item["status"] = "starting"
        self._update(item)
        if self._wait_until_running(item):
            item = self._get(workspace_id)
            item["status"] = "running"
            self._update(item)
        return self._get(workspace_id)

    def stop_workspace(self, workspace_id: str) -> dict:
        item = self._get(workspace_id)
        pid = item.get("pid")
        if item.get("imported") and not pid and self._port_open(int(item["backend_port"])):
            raise ValueError("该工作台不是由管理器启动的，请在原启动方式中停止")
        if pid:
            self._terminate_process(int(pid))
        item["status"] = "stopped"
        item["pid"] = None
        self._update(item)
        return item

    def _spawn_backend(self, item: dict) -> int:
        backend_dir = Path(item["path"]) / "backend"
        logs_dir = Path(item["path"]) / ".local" / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        stdout = (logs_dir / "backend.out.log").open("a", encoding="utf-8")
        stderr = (logs_dir / "backend.err.log").open("a", encoding="utf-8")
        env = os.environ.copy()
        env.update(
            {
                "QCA_CDP_ENDPOINT": str(item["cdp_endpoint"]),
                "QCA_BROWSER_PROFILE_DIR": str(item["profile_dir"]),
                "QCA_ENABLE_BACKGROUND_JOBS": "true",
                "PYTHONUNBUFFERED": "1",
            }
        )
        if item.get("room_name"):
            env["QCA_LIVE_BOARD_ROOM_NAME"] = str(item["room_name"])
        if item.get("account_id"):
            env["QCA_AAVID"] = str(item["account_id"])
        kwargs = {
            "cwd": backend_dir,
            "env": env,
            "stdout": stdout,
            "stderr": stderr,
            "close_fds": True,
        }
        if os.name == "nt":
            kwargs["creationflags"] = (
                subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            )
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(item["backend_port"]),
            ],
            **kwargs,
        )
        stdout.close()
        stderr.close()
        return int(process.pid)

    def _wait_until_running(self, item: dict, timeout: float = 45.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._port_open(int(item["backend_port"])):
                return True
            time.sleep(0.5)
        return False

    def _terminate_process(self, pid: int) -> None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
                timeout=20,
                check=False,
            )
            return
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return

    def import_workspace(
        self,
        *,
        name: str,
        path: str | Path,
        backend_port: int | None = None,
        cdp_port: int | None = None,
        room_name: str = "",
        account_id: str = "",
    ) -> dict:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("工作台名称不能为空")
        workspace_path = Path(path).expanduser().resolve()
        if workspace_path == self.source_root.resolve():
            raise ValueError("不能导入当前工作台：当前正在使用的工作台")
        if not (workspace_path / "backend" / "app" / "main.py").is_file():
            raise ValueError("目标目录不是有效的工作台目录")
        items = self._read()
        if any(item.get("name") == clean_name for item in items):
            raise ValueError("已存在同名工作台")
        if any(Path(item.get("path") or "").resolve() == workspace_path for item in items):
            raise ValueError("该工作台已经导入")
        used_backend = {int(item.get("backend_port") or 0) for item in items}
        used_cdp = {int(item.get("cdp_port") or 0) for item in items}
        selected_backend = self._validated_port(backend_port, used_backend, 8000)
        selected_cdp = self._validated_port(cdp_port, used_cdp, 9222)
        workspace_id = f"ws-{uuid.uuid4().hex[:8]}"
        item = {
            "id": workspace_id,
            "name": clean_name,
            "room_name": room_name.strip(),
            "account_id": account_id.strip(),
            "path": str(workspace_path),
            "backend_port": selected_backend,
            "cdp_port": selected_cdp,
            "cdp_endpoint": f"http://127.0.0.1:{selected_cdp}",
            "profile_dir": str(workspace_path / "chrome-profile"),
            "url": f"http://127.0.0.1:{selected_backend}",
            "status": "running" if self._port_open(selected_backend) else "stopped",
            "pid": None,
            "managed": False,
            "imported": True,
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
            "code_commit": self._path_commit(workspace_path),
        }
        items.append(item)
        self._write(items)
        return item


    async def overview_workspaces(self) -> list[dict]:
        items = self.list_workspaces()

        async def enrich(item: dict) -> dict:
            result = dict(item)
            if item.get("status") != "running":
                result["live"] = None
                return result
            try:
                result["live"] = await self._fetch_workspace_status(item)
            except Exception as exc:  # noqa: BLE001
                result["live"] = None
                result["live_error"] = str(exc)[:220]
            return result

        return await asyncio.gather(*(enrich(item) for item in items))

    async def _fetch_workspace_status(self, item: dict) -> dict:
        url = self._url(item) + "/api/live-watch/status"
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
        latest = payload.get("latest") or {}
        return {
            "running": bool(payload.get("running")),
            "room_name": latest.get("room_name") or payload.get("room_name"),
            "captured_at": latest.get("captured_at") or latest.get("created_at"),
            "session_status": latest.get("session_status"),
            "roi": latest.get("roi"),
            "gpm": latest.get("gpm"),
            "spend": latest.get("spend"),
            "spend_delta": latest.get("spend_delta"),
            "online_viewers": latest.get("average_online_viewers") or latest.get("online_viewers"),
            "data_quality": latest.get("data_quality") or {},
        }


    def sync_workspace(self, workspace_id: str) -> dict:
        item = self._get(workspace_id)
        if item.get("imported"):
            raise ValueError("导入的工作台不支持一键更新，请在其原目录更新")
        if self._port_open(int(item.get("backend_port") or 0)):
            raise ValueError("请先停止工作台再更新代码")
        path = Path(item["path"])
        dirty = self._workspace_git_status(path).strip()
        if dirty:
            raise ValueError("工作台有未提交的代码改动，已拒绝覆盖更新")
        commit = self._source_commit()
        self._checkout_workspace(path, commit)
        self._copy_frontend_dist(path)
        item["code_commit"] = commit
        item["updated_at"] = datetime.now(UTC).isoformat()
        self._update(item)
        return item

    def backup_workspace(self, workspace_id: str) -> dict:
        item = self._get(workspace_id)
        if self._port_open(int(item.get("backend_port") or 0)):
            raise ValueError("请先停止工作台再备份")
        path = self._safe_workspace_path(item)
        backup_dir = self.root / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        target = backup_dir / f"{workspace_id}-{stamp}.zip"
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("workspace.json", json.dumps(item, ensure_ascii=False, indent=2))
            for relative in ("backend/qianchuan.db", "backend/.env"):
                candidate = path / relative
                if candidate.is_file():
                    archive.write(candidate, relative)
            local_dir = path / ".local"
            if local_dir.is_dir():
                for candidate in local_dir.rglob("*"):
                    if not candidate.is_file() or "logs" in candidate.parts:
                        continue
                    archive.write(candidate, str(candidate.relative_to(path)))
        return {
            "path": str(target),
            "bytes": target.stat().st_size,
            "created_at": datetime.now(UTC).isoformat(),
            "updated_at": datetime.now(UTC).isoformat(),
            "code_commit": self._source_commit(),
        }

    def list_backups(self, workspace_id: str) -> list[dict]:
        self._get(workspace_id)
        backup_dir = self.root / "backups"
        if not backup_dir.is_dir():
            return []
        items = [
            {
                "path": str(candidate),
                "bytes": candidate.stat().st_size,
                "created_at": datetime.fromtimestamp(candidate.stat().st_mtime, UTC).isoformat(),
            }
            for candidate in backup_dir.glob(f"{workspace_id}-*.zip")
            if candidate.is_file()
        ]
        return sorted(items, key=lambda item: item["created_at"], reverse=True)

    def restore_workspace(self, workspace_id: str, backup_path: str | None = None) -> dict:
        item = self._get(workspace_id)
        if self._port_open(int(item.get("backend_port") or 0)):
            raise ValueError("请先停止工作台再恢复备份")
        path = self._safe_workspace_path(item)
        selected = self._resolve_backup_path(workspace_id, backup_path)
        safety = self.backup_workspace(workspace_id)
        with zipfile.ZipFile(selected) as archive:
            for member in archive.infolist():
                name = member.filename
                if name == "workspace.json" or name.startswith(".local/logs/"):
                    continue
                if not (
                    name == "backend/qianchuan.db"
                    or name == "backend/.env"
                    or name.startswith(".local/")
                ):
                    continue
                relative = PurePosixPath(name)
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("备份包含不安全路径，已拒绝恢复")
                target = (path / name).resolve()
                try:
                    target.relative_to(path)
                except ValueError as exc:
                    raise ValueError("备份包含越界路径，已拒绝恢复") from exc
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, target.open("wb") as destination:
                    shutil.copyfileobj(source, destination)
        return {
            "restored": True,
            "backup_path": str(selected),
            "safety_backup_path": safety["path"],
        }

    def _resolve_backup_path(self, workspace_id: str, backup_path: str | None) -> Path:
        backup_dir = (self.root / "backups").resolve()
        if backup_path:
            selected = Path(backup_path).resolve()
        else:
            backups = self.list_backups(workspace_id)
            if not backups:
                raise ValueError("当前工作台没有可恢复的备份")
            selected = Path(backups[0]["path"]).resolve()
        try:
            selected.relative_to(backup_dir)
        except ValueError as exc:
            raise ValueError("备份路径不在受控备份目录内") from exc
        if not selected.is_file() or not selected.name.startswith(workspace_id):
            raise ValueError("找不到指定工作台备份")
        return selected


    def delete_workspace(self, workspace_id: str) -> dict:
        item = self._get(workspace_id)
        if self._port_open(int(item.get("backend_port") or 0)):
            raise ValueError("请先停止工作台再删除")
        backup = self.backup_workspace(workspace_id)
        path = self._safe_workspace_path(item)
        if item.get("managed", True):
            self._remove_workspace_tree(path)
        items = [current for current in self._read() if current.get("id") != workspace_id]
        self._write(items)
        return {"deleted": True, "backup_path": backup["path"], "source_preserved": not item.get("managed", True)}

    @staticmethod
    def _validated_port(value: int | None, used: set[int], start: int) -> int:
        if value is None:
            return WorkspaceManager._find_free_port(start, used)
        port = int(value)
        if port < 1 or port > 65535 or port in used:
            raise ValueError("端口无效或已被其他工作台占用")
        return port

    @staticmethod
    def _path_commit(path: Path) -> str:
        if not (path / ".git").exists():
            return "unknown"
        result = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"


    def _source_commit(self) -> str:
        if not (self.source_root / ".git").exists():
            return "unknown"
        result = subprocess.run(
            ["git", "-C", str(self.source_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"

    def _workspace_git_status(self, path: Path) -> str:
        if not (path / ".git").exists():
            return ""
        result = subprocess.run(
            ["git", "-C", str(path), "status", "--porcelain", "--untracked-files=no"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return result.stdout if result.returncode == 0 else "git-status-failed"

    def _checkout_workspace(self, path: Path, commit: str) -> None:
        if not (path / ".git").exists() or commit == "unknown":
            return
        result = subprocess.run(
            ["git", "-C", str(path), "checkout", "--detach", commit],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("更新工作台代码失败：" + (result.stderr or result.stdout).strip())

    def _remove_workspace_tree(self, path: Path) -> None:
        self._safe_workspace_path({"path": str(path)})
        if (self.source_root / ".git").exists():
            result = subprocess.run(
                ["git", "-C", str(self.source_root), "worktree", "remove", "--force", str(path)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if result.returncode != 0:
                raise ValueError("删除工作台目录失败：" + (result.stderr or result.stdout).strip())
            return
        shutil.rmtree(path, ignore_errors=True)

    def _safe_workspace_path(self, item: dict) -> Path:
        path = Path(item["path"]).resolve()
        if item.get("imported"):
            if not path.is_dir():
                raise ValueError("导入的工作台目录不存在")
            return path
        root = self.worktrees_dir.resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise ValueError("工作台路径不在受控目录内") from exc
        return path

    def _prepare_workspace(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if (self.source_root / ".git").exists():
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(self.source_root),
                    "worktree",
                    "add",
                    "--detach",
                    str(path),
                    "HEAD",
                ],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            if result.returncode != 0:
                raise ValueError(
                    "创建工作台目录失败：" + (result.stderr or result.stdout).strip()
                )
        else:
            path.mkdir(parents=True, exist_ok=True)
        (path / "backend").mkdir(parents=True, exist_ok=True)
        (path / "frontend" / "dist").mkdir(parents=True, exist_ok=True)
        (path / ".local" / "logs").mkdir(parents=True, exist_ok=True)

    def _copy_frontend_dist(self, path: Path) -> None:
        source = self.source_root / "frontend" / "dist"
        target = path / "frontend" / "dist"
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)

    def _get(self, workspace_id: str) -> dict:
        for item in self._read():
            if item.get("id") == workspace_id:
                return item
        raise LookupError("工作台不存在")

    def _update(self, item: dict) -> None:
        items = self._read()
        for index, current in enumerate(items):
            if current.get("id") == item.get("id"):
                items[index] = item
                self._write(items)
                return
        raise LookupError("工作台不存在")

    def _read(self) -> list[dict]:
        if not self.registry_path.exists():
            return []
        try:
            payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return payload if isinstance(payload, list) else []

    def _write(self, items: list[dict]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(
            json.dumps(items, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _url(item: dict) -> str:
        return f"http://127.0.0.1:{int(item.get('backend_port') or 8000)}"

    @staticmethod
    def _port_open(port: int) -> bool:
        if port <= 0:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.35):
                return True
        except OSError:
            return False

    @staticmethod
    def _find_free_port(start: int, used: set[int]) -> int:
        for port in range(start, start + 100):
            if port in used:
                continue
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                    sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
        raise ValueError("没有可用的本地端口")
