from datetime import UTC, datetime

import pytest

from app.execution.cdp.live_snapshot import (
    LiveBoardSnapshotReader,
    _room_name,
    classify_session_state,
    parse_live_board_text,
)

SAMPLE_TEXT = """
直播大屏
正在直播
综合成本(元)

4,968.02

综合营销ROI

2.00

净成交金额(元)
乘方投放期间

9,948.00

整体成交订单数

66

GPM(元)

3,016.67

实时在线人数

128

直播间整体观看人数

1,683

直播间整体曝光次数
43,972

观看成交转化率

3.92

曝光观看率(次数)

5.37

直播间观看次数

2,369

商品点击次数

961
"""


def test_parse_live_board_text_extracts_core_metrics():
    captured_at = datetime(2026, 9, 30, 20, 15, tzinfo=UTC)
    snapshot = parse_live_board_text(SAMPLE_TEXT, captured_at=captured_at)

    assert snapshot.captured_at == captured_at
    assert snapshot.freshness == "fresh"
    assert snapshot.plan_status == "active"
    assert snapshot.spend == 4968.02
    assert snapshot.gmv == 9948.0
    assert snapshot.orders == 66
    assert snapshot.roi == 2.0
    assert snapshot.gpm == 3016.67
    assert snapshot.online_viewers == 128
    assert snapshot.views == 1683
    assert snapshot.exposure_count == 43972
    assert snapshot.view_count == 2369
    assert snapshot.product_clicks == 961
    assert snapshot.view_conversion_rate == 3.92
    assert snapshot.exposure_view_rate == 5.37


def test_parse_live_board_text_rejects_missing_required_metric():
    with pytest.raises(ValueError, match="综合成本"):
        parse_live_board_text("直播大屏\n正在直播")


def test_parse_live_board_text_extracts_live_started_at():
    captured_at = datetime(2026, 10, 4, 12, 0, tzinfo=UTC)
    text = SAMPLE_TEXT + "\n开播时间：2026-09-30 06:00:51"
    snapshot = parse_live_board_text(text, captured_at=captured_at)

    assert snapshot.live_started_at is not None
    assert snapshot.live_started_at.isoformat() == "2026-09-30T06:00:51+08:00"


# --- 直播间名解析（大屏页面顺序会变，不能抓到工具条/指标标签）----------------

def test_room_name_from_header():
    text = "质润官方旗舰店\n直播中5小时39分钟\n开播时间：2026-10-09 06:00:17\n刷新数据\n综合成本(元)\n1,000"
    assert _room_name(text) == "质润官方旗舰店"


def test_room_name_ignores_toolbar_when_title_missing():
    """标题没渲染出来时（页面以工具条开头）宁可不给名字，也不能抓成「刷新数据」。"""
    text = (
        "刷新数据\n全屏\n公告\n查看详情\n我知道了\n1 / 2\n"
        "综合成本(元)\n38,055.52\n综合营销ROI\n1.86\n"
        "整体趋势\n素材表现\n综合成本\n净成交金额\n消耗\n"
        "成交渠道构成\n短视频及图文引流46.99%\n"
    )
    name = _room_name(text)
    assert name is None, f"不该把工具条/标签当成直播间名，实际拿到 {name!r}"


def test_room_name_ignores_metric_labels_and_symbols():
    for junk in ("综合营销ROI", "GPM(元)", "直播间整体观看人数", "%", "38,055.52", "1 / 2"):
        assert _room_name(f"{junk}\n综合成本(元)\n1") is None


# --- 选页面：不能抱着「上一场已结束」的大屏读 ---------------------------------

def test_score_prefers_live_over_ended():
    reader = LiveBoardSnapshotReader("http://127.0.0.1:9222")
    live_target = {"url": "https://qianchuan.jinritemai.com/board-next?live_room_id=222&aavid=1"}
    ended_target = {"url": "https://qianchuan.jinritemai.com/board-next?live_room_id=111&aavid=1"}
    live_text = "质润官方旗舰店\n直播中9小时18分钟\n开播时间：2026-10-10 06:00:03"
    ended_text = "质润官方旗舰店\n已结束19小时59分钟\n开播时间：2026-10-09 06:00:17"

    live_score, _ = reader._score(live_target, live_text)
    ended_score, _ = reader._score(ended_target, ended_text)

    assert live_score > ended_score
    # 已结束的页必须被重罚，否则同名直播间会一直读到冻结的上一场
    assert ended_score < 0


def test_room_id_of_url():
    reader = LiveBoardSnapshotReader("http://127.0.0.1:9222")
    url = "https://qianchuan.jinritemai.com/board-next?live_room_id=7694791024207481600&aavid=1"
    assert reader._room_id_of_url(url) == "7694791024207481600"
    assert reader._room_id_of_url(None) == ""


class _FakePage:
    def __init__(self, url: str) -> None:
        self.url = url
        self.closed = False

    async def close(self) -> None:
        self.closed = True


class _FakeContext:
    def __init__(self, pages) -> None:
        self.pages = pages


@pytest.mark.asyncio
async def test_close_duplicate_board_pages_keeps_only_same_room_dup():
    """反复开「直播大屏」会在浏览器堆一串同场 tab —— 要关掉重复的，别的别动。"""
    base = "https://qianchuan.jinritemai.com/board-next?live_room_id="
    keep = _FakePage(base + "AAA")
    dup = _FakePage(base + "AAA")
    other_room = _FakePage(base + "BBB")
    other_page = _FakePage("https://qianchuan.jinritemai.com/overall-prom?aavid=1")
    context = _FakeContext([keep, dup, other_room, other_page])

    await LiveBoardSnapshotReader._close_duplicate_board_pages(
        context, keep=keep, url=keep.url
    )

    assert dup.closed is True          # 同场重复 → 关
    assert keep.closed is False        # 保留刚开的那个
    assert other_room.closed is False  # 别的场次不动
    assert other_page.closed is False  # 非大屏页不动

@pytest.mark.asyncio
async def test_find_target_never_opens_pages_when_auto_open_disabled(monkeypatch):
    reader = LiveBoardSnapshotReader("http://127.0.0.1:9222", auto_open_pages=False)

    async def no_candidates():
        return []

    async def fail_open():
        raise AssertionError("background monitor must not open a new page")

    monkeypatch.setattr(reader, "_candidates", no_candidates)
    monkeypatch.setattr(reader, "_open_current_board_page", fail_open)
    monkeypatch.setattr(reader, "_open_board_page", fail_open)

    with pytest.raises(RuntimeError, match="未找到已打开的千川直播大屏"):
        await reader._find_target()


def test_board_discovery_url_uses_configured_advertiser_when_material_url_missing(monkeypatch):
    from app.execution.cdp import material_reader

    class _MissingPath:
        def read_text(self, encoding="utf-8"):
            raise OSError("missing material page cache")

    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="1882095537817612",
    )
    monkeypatch.setattr(material_reader, "MATERIAL_PAGE_URL_PATH", _MissingPath())

    url = reader._board_discovery_target("2026-11-30")

    assert "/uni-prom?" in url
    assert "aavid=1882095537817612" in url
    assert "dr=2026-11-30%2C2026-11-30" in url


def test_classify_session_state_distinguishes_live_not_live_and_unknown():
    assert classify_session_state(
        "投放管理\n直播间未开播\n设置直播规划",
        "https://qianchuan.jinritemai.com/uni-prom?aavid=1",
    ) == "not-live"
    assert classify_session_state(
        "直播大屏\n直播中 2小时\n综合成本(元)\n100",
        "https://qianchuan.jinritemai.com/board-next?live_room_id=1",
    ) == "live"
    assert classify_session_state(
        "登录\n选择账户",
        "https://qianchuan.jinritemai.com/login",
    ) == "login-required"


def test_reader_filters_qianchuan_pages_by_advertiser_id():
    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="1882095537817612",
    )
    assert reader._matches_advertiser(
        "https://qianchuan.jinritemai.com/uni-prom?aavid=1882095537817612"
    ) is True
    assert reader._matches_advertiser(
        "https://qianchuan.jinritemai.com/uni-prom?aavid=1873104018827399"
    ) is False
    assert reader._matches_advertiser(
        "https://qianchuan.jinritemai.com/uni-prom"
    ) is False


def test_board_discovery_prefers_configured_advertiser_over_stale_material_cache(monkeypatch):
    from app.execution.cdp import material_reader

    class _StalePath:
        def read_text(self, encoding="utf-8"):
            return "https://qianchuan.jinritemai.com/uni-prom/detail?aavid=1873104018827399"

    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="1882095537817612",
    )
    monkeypatch.setattr(material_reader, "MATERIAL_PAGE_URL_PATH", _StalePath())

    url = reader._board_discovery_target("2026-11-30")

    assert "aavid=1882095537817612" in url
    assert "aavid=1873104018827399" not in url


@pytest.mark.asyncio
async def test_cleanup_closes_unused_qianchuan_pages_and_keeps_current_ones():
    base = "https://qianchuan.jinritemai.com/"
    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="188",
    )
    keep_overview = _FakePage(base + "uni-prom?aavid=188")
    duplicate_overview = _FakePage(base + "overall-prom?aavid=188")
    wrong_account = _FakePage(base + "uni-prom?aavid=187")
    keep_board = _FakePage(base + "board-next?live_room_id=1&aavid=188")
    duplicate_board = _FakePage(base + "board-next?live_room_id=1&aavid=188&copy=1")
    login = _FakePage(base + "login")
    unrelated = _FakePage("https://business.oceanengine.com/workbench")
    context = _FakeContext([
        keep_overview, duplicate_overview, wrong_account,
        keep_board, duplicate_board, login, unrelated,
    ])

    closed = await reader._close_unneeded_qianchuan_pages(
        context, keep_page=keep_overview
    )

    assert closed == 4
    assert keep_overview.closed is False
    assert keep_board.closed is False
    assert duplicate_overview.closed is True
    assert wrong_account.closed is True
    assert duplicate_board.closed is True
    assert login.closed is True
    assert unrelated.closed is False


@pytest.mark.asyncio
async def test_find_target_opens_current_board_when_auto_open_enabled(monkeypatch):
    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="188",
        auto_open_pages=True,
    )
    target = {
        "url": "https://qianchuan.jinritemai.com/board-next?live_room_id=1&aavid=188",
        "webSocketDebuggerUrl": "ws://example/board",
    }
    calls = {"candidates": 0, "open": 0}

    async def candidates():
        calls["candidates"] += 1
        return [] if calls["candidates"] == 1 else [target]

    async def open_board():
        calls["open"] += 1
        return True

    monkeypatch.setattr(reader, "_candidates", candidates)
    monkeypatch.setattr(reader, "_open_board_page", open_board)

    found = await reader._find_target()

    assert calls["open"] == 1
    assert found == target


@pytest.mark.asyncio
async def test_ensure_current_board_opens_only_when_session_is_live(monkeypatch):
    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="188",
        auto_open_pages=True,
    )
    calls = {"probe": 0, "open": 0}

    async def live_state():
        calls["probe"] += 1
        return "live"

    async def candidates():
        return []

    async def open_current():
        calls["open"] += 1
        return True

    monkeypatch.setattr(reader, "probe_session_state", live_state)
    monkeypatch.setattr(reader, "_candidates", candidates)
    monkeypatch.setattr(reader, "_open_current_board_page", open_current)

    state = await reader.ensure_current_board()

    assert state == "live"
    assert calls == {"probe": 1, "open": 1}


@pytest.mark.asyncio
async def test_cleanup_keeps_one_login_page_when_not_logged_in():
    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="188",
    )
    keep_login = _FakePage("https://qianchuan.jinritemai.com/login")
    duplicate_login = _FakePage("https://qianchuan.jinritemai.com/login?redirect=%2F")
    wrong_account = _FakePage("https://qianchuan.jinritemai.com/uni-prom?aavid=187")
    context = _FakeContext([keep_login, duplicate_login, wrong_account])

    closed = await reader._close_unneeded_qianchuan_pages(context, keep_page=None)

    assert closed == 2
    assert keep_login.closed is False
    assert duplicate_login.closed is True
    assert wrong_account.closed is True


@pytest.mark.asyncio
async def test_probe_login_required_keeps_login_page_open(monkeypatch):
    import playwright.async_api as playwright_api

    reader = LiveBoardSnapshotReader(
        "http://127.0.0.1:9222",
        advertiser_id="188",
        timeout_seconds=1,
    )

    class FakePage:
        def __init__(self):
            self.url = "about:blank"
            self.closed = False

        async def goto(self, _url, **_kwargs):
            self.url = "https://qianchuan.jinritemai.com/login"

        async def evaluate(self, _expression):
            return {"text": "登录\n选择账户", "url": self.url}

        async def close(self):
            self.closed = True

    class FakeContext:
        def __init__(self):
            self.pages = []

        async def new_page(self):
            page = FakePage()
            self.pages.append(page)
            return page

    class FakeBrowser:
        def __init__(self, context):
            self.contexts = [context]

    class FakeChromium:
        def __init__(self, context):
            self.context = context

        async def connect_over_cdp(self, _endpoint):
            return FakeBrowser(self.context)

    class FakePlaywright:
        def __init__(self, context):
            self.chromium = FakeChromium(context)

    context = FakeContext()

    class FakeManager:
        async def __aenter__(self):
            return FakePlaywright(context)

        async def __aexit__(self, *_args):
            return None

    async def no_candidates():
        return []

    monkeypatch.setattr(reader, "_candidates", no_candidates)
    monkeypatch.setattr(playwright_api, "async_playwright", lambda: FakeManager())

    state = await reader.probe_session_state()

    assert state == "login-required"
    assert len(context.pages) == 1
    assert context.pages[0].closed is False
