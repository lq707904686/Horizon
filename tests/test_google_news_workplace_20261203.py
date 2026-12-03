"""2026-12-03 v2 定案 #3：雷达补职场方向来源（Google News 额外查询「职场」路）。"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from src.models import Config, GoogleNewsConfig
from src.scrapers.google_news import GoogleNewsScraper

ROOT = Path(__file__).resolve().parents[1]


def _feed(*links: str) -> str:
    items = "".join(
        f"<item><title>T{i} - P</title><link>{u}</link><guid>{u}</guid>"
        f"<pubDate>Sat, 27 Jun 2026 12:00:00 GMT</pubDate><description>s</description><source>P</source></item>"
        for i, u in enumerate(links)
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>G</title>{items}</channel></rss>'


def _client(by_query: dict) -> AsyncMock:
    async def get(url, params=None, **kw):
        r = MagicMock()
        r.raise_for_status.return_value = None
        base = params["q"].rsplit(" ", 1)[0]
        r.text = by_query[base]
        return r

    c = AsyncMock()
    c.get.side_effect = get
    return c


def test_extra_queries_fetched_tagged_and_deduped():
    cfg = GoogleNewsConfig(enabled=True, query="商业", category="热点",
                           extra_queries=[{"name": "Google News·职场", "query": "劳动仲裁", "category": "职场", "max_results": 1}])
    client = _client({"商业": _feed("https://e.com/a", "https://e.com/b"),
                      "劳动仲裁": _feed("https://e.com/b", "https://e.com/c", "https://e.com/d")})
    items = asyncio.run(GoogleNewsScraper(cfg, client).fetch(datetime.now(timezone.utc) - timedelta(hours=24)))
    assert client.get.call_count == 2
    urls = [str(i.url) for i in items]
    # 职场路 max_results=1 → 只取 b，b 与主查询重复 → 去重后不新增
    assert urls == ["https://e.com/a", "https://e.com/b"]
    assert items[0].metadata["category"] == "热点" and "feed_name" not in items[0].metadata


def test_extra_query_items_carry_category_and_feed_name():
    cfg = GoogleNewsConfig(enabled=True, query="商业",
                           extra_queries=[{"name": "Google News·职场", "query": "劳动仲裁", "category": "职场"}])
    client = _client({"商业": _feed("https://e.com/a"), "劳动仲裁": _feed("https://e.com/x")})
    items = asyncio.run(GoogleNewsScraper(cfg, client).fetch(datetime.now(timezone.utc) - timedelta(hours=24)))
    x = [i for i in items if str(i.url) == "https://e.com/x"][0]
    assert x.metadata["category"] == "职场" and x.metadata["feed_name"] == "Google News·职场"
    assert x.metadata["gn_query"] == "劳动仲裁"


def test_one_query_failing_does_not_kill_others():
    import httpx
    cfg = GoogleNewsConfig(enabled=True, query="商业", extra_queries=[{"query": "劳动仲裁"}])

    async def get(url, params=None, **kw):
        if params["q"].startswith("商业"):
            raise httpx.ConnectError("boom")
        r = MagicMock(); r.raise_for_status.return_value = None; r.text = _feed("https://e.com/z"); return r

    c = AsyncMock(); c.get.side_effect = get
    items = asyncio.run(GoogleNewsScraper(cfg, c).fetch(datetime.now(timezone.utc) - timedelta(hours=24)))
    assert [str(i.url) for i in items] == ["https://e.com/z"]


def test_no_extra_queries_is_old_behaviour():
    cfg = GoogleNewsConfig(enabled=True, query="ai")
    assert cfg.extra_queries == []


def test_renxing_config_has_workplace_sources_and_validates():
    raw = json.loads((ROOT / "data" / "config.renxing.json").read_text(encoding="utf-8"))
    cfg = Config(**raw)
    ex = cfg.sources.google_news.extra_queries
    assert ex and ex[0].category == "职场" and "劳动仲裁" in ex[0].query
    # 贴吧「辞退/加班」2026-12-03 实测多为小说/娱乐噪音，不接入
    names = {r.name for r in cfg.sources.rss}
    assert "贴吧搜索·加班" not in names
