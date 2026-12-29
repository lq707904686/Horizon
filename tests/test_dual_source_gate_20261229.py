# -*- coding: utf-8 -*-
"""低推荐方案 D 项（2026-12-29）：filter_topics 双源统计 + human_weight 长文门。

口径：filter_topics 按 event_group 跨条目统计 distinct 来源数，写入
source_count/sources/dual_source（含未过 7.0 线的条目，同源只算 1）；
human_weight 中 source_url 为空、或（非双源且非一手官方源）→
longform_ok=false、form_hint="视频专用（单源/无source_url）"，不改分数。
"""
import importlib.util
import os
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS_DIR))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


make_hotspots = _load("make_hotspots")
import human_weight as hw  # noqa: E402


def _entry(score, source, topic, event_group=None, url="https://e.com/x"):
    extra = {"score_rounds": None, "dual_eval": None, "dimension_scores": None,
             "evidence_level": "verified", "event_group": event_group,
             "opening_type": None}
    return (score, None, "看职场", source, url, None, None, None, [topic], extra)


def test_dual_source_counts_across_entries_including_below_line():
    scored = [
        _entry(8.0, "澎湃", "话题甲", event_group="evt:1"),
        _entry(6.0, "中新网", "话题乙", event_group="evt:1"),   # 未过线也算第二源
        _entry(7.5, "虎嗅", "话题丙", event_group="evt:2"),
        _entry(7.5, "虎嗅", "话题丁", event_group="evt:2"),     # 同源两条只算 1
        _entry(7.5, "第一财经", "话题戊"),                      # 无 event_group 按单源
    ]
    _topics, sets, _stats = make_hotspots.filter_topics(scored)
    by_topic = {s["topic"]: s for s in sets}
    assert "话题乙" not in by_topic                              # 6.0 未入选
    a = by_topic["话题甲"]
    assert a["dual_source"] is True and a["source_count"] == 2
    assert a["sources"] == ["中新网", "澎湃"] and a["score"] == 8.0
    for name in ("话题丙", "话题丁"):
        s = by_topic[name]
        assert s["dual_source"] is False and s["source_count"] == 1
        assert s["sources"] == ["虎嗅"]
    e = by_topic["话题戊"]
    assert e["dual_source"] is False and e["source_count"] == 1
    assert e["sources"] == ["第一财经"]


def test_filter_then_annotate_longform_gate():
    os.environ.pop("HORIZON_HUMAN_WEIGHT", None)
    scored = [
        _entry(8.0, "澎湃", "双源题", event_group="evt:1", url="https://e.com/a"),
        _entry(6.0, "中新网", "陪跑题", event_group="evt:1", url="https://e.com/b"),
        _entry(7.5, "澎湃", "单源题", url="https://e.com/c"),
        _entry(7.5, "某市公安局", "一手题", url="https://e.com/d"),
        _entry(7.5, "澎湃", "无链题", url=None),
    ]
    _topics, sets, _stats = make_hotspots.filter_topics(scored)
    for s in sets:
        s["topic_type"] = "人/处境"
    hw.annotate_sets(sets, "")
    by_topic = {s["topic"]: s for s in sets}
    assert by_topic["双源题"]["longform_ok"] is True
    assert by_topic["一手题"]["longform_ok"] is True
    for name in ("单源题", "无链题"):
        s = by_topic[name]
        assert s["longform_ok"] is False
        assert s["form_hint"] == "视频专用（单源/无source_url）"
    assert by_topic["双源题"]["score_model"] == 8.0   # 原分口径不动


def test_source_urls_retained_across_entries():
    """2026-12-29 八项 A 路：同事件多源链接全保留（含未过线条目），去重保序。"""
    scored = [
        _entry(8.0, "澎湃", "话题甲", event_group="evt:1", url="https://e.com/a"),
        _entry(6.0, "中新网", "陪跑题", event_group="evt:1", url="https://e.com/b"),
        _entry(6.5, "澎湃", "同源第二条", event_group="evt:1", url="https://e.com/a2"),
        _entry(6.5, "澎湃", "重复链接", event_group="evt:1", url="https://e.com/a"),
        _entry(7.5, "虎嗅", "单源题", url="https://e.com/c"),
        _entry(7.5, "虎嗅", "无链题", url=None),
    ]
    _topics, sets, _stats = make_hotspots.filter_topics(scored)
    by_topic = {s["topic"]: s for s in sets}
    a = by_topic["话题甲"]
    assert a["source_urls"] == ["https://e.com/a", "https://e.com/b", "https://e.com/a2"]
    assert a["source_links"] == [{"source": "澎湃", "url": "https://e.com/a"},
                                 {"source": "中新网", "url": "https://e.com/b"},
                                 {"source": "澎湃", "url": "https://e.com/a2"}]
    assert a["dual_source"] is True and a["source_count"] == 2  # 同源多链不虚增源数
    assert by_topic["单源题"]["source_urls"] == ["https://e.com/c"]
    assert by_topic["无链题"]["source_urls"] == []
