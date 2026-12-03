"""2026-12-03 v2 定案 #3：L7 补缺口——本地补不上、链接是正规媒体文章页的短条目直抓原文（L7b）。"""
import asyncio
from types import SimpleNamespace as NS

from src.processing import fulltext_fill as ff


def it(title, url, content="短", meta=None):
    return NS(title=title, url=url, content=content, metadata=dict(meta or {}), id=url)


class FakeEx:
    def __init__(self, text):
        self.text, self.calls = text, []

    async def extract(self, url, client):
        self.calls.append(url)
        if "boom" in url:
            raise RuntimeError("x")
        return self.text


def test_direct_fill_only_media_article_short_unfilled():
    long = "字" * 400
    a = it("中新网短条目", "https://www.chinanews.com.cn/sh/2026/12-03/1.shtml")
    b = it("百度热搜条目", "https://www.baidu.com/s?wd=x")                                   # 平台 → 不抓
    c = it("已补过", "https://www.thepaper.cn/newsDetail_forward_1", meta={"fulltext_fill": {}})  # 已补 → 不抓
    d = it("本来就长", "https://www.36kr.com/p/1", content=long)                            # 已够长 → 不抓
    e = it("抓失败", "https://m.thepaper.cn/boom")
    ex = FakeEx("原文" * 200)
    st = asyncio.run(ff.fill_direct_fulltext([a, b, c, d, e], ex, client=None))
    assert sorted(ex.calls) == sorted([str(a.url), str(e.url)])
    assert st["direct_candidates"] == 2 and st["direct_filled"] == 1 and st["direct_failed"] == 1
    assert ff.DIRECT_MARKER in a.content and a.metadata["fulltext_fill"]["src"] == "direct"
    assert not ff.needs_fill(a)
    assert "fulltext_fill" not in e.metadata and e.content == "短"


def test_short_extract_not_appended_and_cap():
    items = [it(f"t{i}", f"https://www.chinanews.com.cn/{i}.shtml") for i in range(10)]
    ex = FakeEx("太短")
    st = asyncio.run(ff.fill_direct_fulltext(items, ex, client=None, cap=3))
    assert len(ex.calls) == 3 and st["direct_filled"] == 0
    assert all(i.content == "短" for i in items)


def test_comments_kept_after_fill():
    a = it("x", "https://news.cctv.com/2026/12/03/a.shtml", content="短\n\n--- Top Comments ---\n评论")
    asyncio.run(ff.fill_direct_fulltext([a], FakeEx("文" * 500), client=None))
    head, tail = a.content.split("--- Top Comments ---", 1)
    assert ff.DIRECT_MARKER in head and "评论" in tail
