from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.workspace_manager import WorkspaceManager

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


class WorkspaceImport(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    path: str = Field(min_length=1)
    backend_port: int | None = None
    cdp_port: int | None = None
    room_name: str = ""
    account_id: str = ""


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    room_name: str = ""
    account_id: str = ""


@router.get("")
def list_workspaces() -> list[dict]:
    return WorkspaceManager().list_workspaces()


@router.post("/import", status_code=201)
def import_workspace(payload: WorkspaceImport) -> dict:
    try:
        return WorkspaceManager().import_workspace(
            name=payload.name,
            path=payload.path,
            backend_port=payload.backend_port,
            cdp_port=payload.cdp_port,
            room_name=payload.room_name,
            account_id=payload.account_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/overview")
async def workspace_overview() -> list[dict]:
    return await WorkspaceManager().overview_workspaces()


@router.post("", status_code=201)
def create_workspace(payload: WorkspaceCreate) -> dict:
    try:
        return WorkspaceManager().create_workspace(
            name=payload.name,
            room_name=payload.room_name,
            account_id=payload.account_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{workspace_id}/start")
def start_workspace(workspace_id: str) -> dict:
    try:
        return WorkspaceManager().start_workspace(workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{workspace_id}/stop")
def stop_workspace(workspace_id: str) -> dict:
    try:
        return WorkspaceManager().stop_workspace(workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/{workspace_id}/sync")
def sync_workspace(workspace_id: str) -> dict:
    try:
        return WorkspaceManager().sync_workspace(workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{workspace_id}/backup")
def backup_workspace(workspace_id: str) -> dict:
    try:
        return WorkspaceManager().backup_workspace(workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/{workspace_id}")
def delete_workspace(workspace_id: str) -> dict:
    try:
        return WorkspaceManager().delete_workspace(workspace_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.post("/{workspace_id}/restore")
def restore_workspace(workspace_id: str, backup_path: str | None = None) -> dict:
    try:
        return WorkspaceManager().restore_workspace(workspace_id, backup_path)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
