"""2026-12-27 雷达源复核：公开民生源补入，本地热榜不得误判死源。

11 个 127.0.0.1:8123 源不是外部死链：daily-renxing.yml 先运行
fetch_hotlists.py / fetch_opencli.py 生成 XML，再在同一 runner 内用
http.server serving。2026-12-27 生产提交的 seen 状态新增热榜 224 条、
OpenCLI 22 条。公开等价源实测中百度/微博无 pubDate，会被 RSS 抓取器
整源过滤，故保留本地热榜，只补人民网/新华网/央视新闻公开源。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _rss():
    cfg = json.loads((ROOT / "data" / "config.renxing.json").read_text(encoding="utf-8"))
    return cfg["sources"]["rss"]


def test_public_livelihood_sources_enabled():
    by_name = {x["name"]: x for x in _rss()}
    expected = {
        "人民网·社会·法治": "https://www.sinrowa.com/people/society?limit=20",
        "新华网·新华社新闻": "https://www.sinrowa.com/news/xhsxw?limit=20",
        "央视新闻": "https://www.sinrowa.com/cctv/news?limit=20",
    }
    for name, url in expected.items():
        assert by_name[name]["enabled"] is True
        assert by_name[name]["url"] == url
        assert by_name[name]["category"] == "社会"


def test_local_hotlists_are_served_by_workflow_not_dead_links():
    rss = _rss()
    local = [x for x in rss if x["url"].startswith("http://127.0.0.1:8123/")]
    assert len(local) == 11
    assert all(x["enabled"] for x in local)
    workflow = (ROOT / ".github" / "workflows" / "daily-renxing.yml").read_text(encoding="utf-8")
    assert "python tools/fetch_hotlists.py --out-dir data/hotlists" in workflow
    assert "python tools/fetch_opencli.py --out-dir data/hotlists" in workflow
    assert "python3 -m http.server 8123 --directory data/hotlists" in workflow


def test_enabled_rss_names_and_urls_unique():
    enabled = [x for x in _rss() if x.get("enabled", True)]
    assert len({x["name"] for x in enabled}) == len(enabled)
    assert len({x["url"] for x in enabled}) == len(enabled)
