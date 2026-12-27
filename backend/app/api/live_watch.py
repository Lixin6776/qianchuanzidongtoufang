from fastapi import APIRouter, HTTPException, Request

from app.config import settings
from app.execution.cdp.live_snapshot import LiveBoardSnapshotReader
from app.services import local_config
from app.services.cdp_connection import connect as connect_cdp
from app.services.cdp_connection import probe as probe_cdp

router = APIRouter(prefix="/api/live-watch", tags=["live-watch"])


@router.get("/status")
def live_watch_status(request: Request) -> dict:
    return request.app.state.live_watch_service.status()


@router.post("/start")
async def start_live_watch(request: Request) -> dict:
    return await request.app.state.live_watch_service.start()


@router.post("/stop")
async def stop_live_watch(request: Request) -> dict:
    return await request.app.state.live_watch_service.stop()


@router.post("/resume")
async def resume_live_watch(request: Request) -> dict:
    """从断点恢复盯盘：接着跑 + 立刻补读一次（不用等 5 分钟）。"""
    return await request.app.state.live_watch_service.resume()


@router.post("/heartbeat")
async def heartbeat_live_watch(request: Request) -> dict:
    return await request.app.state.live_watch_service.heartbeat()


@router.post("/tick")
async def tick_live_watch(request: Request) -> dict:
    """手动立刻读一次。正在读的时候直接返回 423，不让请求挂在那儿。"""
    result = await request.app.state.live_watch_service.tick_once(
        wait=False,
        allow_board_open=True,
    )
    if isinstance(result, dict) and result.get("busy"):
        raise HTTPException(status_code=423, detail=str(result.get("message") or "正在读取中"))
    return result


@router.get("/connection")
async def live_watch_connection() -> dict:
    """数据源（调试版 Chrome）连接状态。"""
    return await probe_cdp(settings.cdp_endpoint)


@router.post("/connection/connect")
async def connect_live_watch_connection(mode: str = "auto") -> dict:
    """一键连接 / 重连数据源：端口不在线就把调试版 Chrome 拉起来。

    mode=auto（默认）/ default（用平时的 Chrome）/ assistant（用独立浏览器）。
    """
    result = await connect_cdp(settings.cdp_endpoint, mode=mode)
    if result.get("needs_login"):
        result["live_state"] = "login-required"
    elif result.get("connected") and result.get("qianchuan_pages", 0) > 0:
        try:
            reader = LiveBoardSnapshotReader(
                settings.cdp_endpoint,
                page_marker=settings.live_board_page_marker,
                room_name=local_config.room_name(settings.live_board_room_name),
                room_id=settings.live_board_room_id,
                advertiser_id=local_config.aavid(settings.aavid),
                auto_open_pages=True,
            )
            result["live_state"] = await reader.ensure_current_board()
        except Exception:  # noqa: BLE001
            result["live_state"] = "unknown"
    return result


@router.get("/session-state")
async def live_watch_session_state(request: Request) -> dict:
    provider = getattr(request.app.state.live_watch_service, "session_state_provider", None)
    if provider is None:
        return {"state": "unknown", "label": "状态待确认"}
    try:
        state = await provider()
    except Exception:  # noqa: BLE001
        state = "unknown"
    labels = {
        "live": "开播中",
        "not-live": "未开播",
        "login-required": "需要登录千川",
        "unknown": "状态待确认",
    }
    return {"state": state, "label": labels.get(state, "状态待确认")}


@router.get("/logs")
def list_live_watch_logs(request: Request, limit: int = 30) -> list[dict]:
    return request.app.state.live_watch_service.store.list_logs(limit=limit)
