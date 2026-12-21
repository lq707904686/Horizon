"""源健康 empty_streak/dead_candidate 测试（2026-12-21 全系统升级①）。

逐源 item_count 原已有（SourceFetchOutcome.to_dict）；本轮补连续 0 条
轮次与 >=3 标 dead_candidate，跨日靠旧 fetch_report.json 续算。
"""
import io
import json
from types import SimpleNamespace

from rich.console import Console

from src.orchestrator import (
    FetchReport,
    HorizonOrchestrator,
    SourceFetchOutcome,
    annotate_source_health,
)


def _report(date, counts):
    return {"date": date, "sources": [
        {"source": name, "status": "success" if n else "empty",
         "item_count": n} for name, n in counts.items()]}


def _by(data):
    return {s["source"]: s for s in data["sources"]}


def test_first_run_empty_streak_1_not_dead():
    data = annotate_source_health(_report("2026-12-21", {"YouTube": 0, "RSS Feeds": 421}), None)
    by = _by(data)
    assert by["YouTube"]["empty_streak"] == 1
    assert by["YouTube"]["dead_candidate"] is False
    assert by["RSS Feeds"]["empty_streak"] == 0
    assert data["dead_candidates"] == []


def test_three_consecutive_empty_marks_dead_candidate():
    prev = None
    for day in ("2026-12-19", "2026-12-20", "2026-12-21"):
        prev = annotate_source_health(_report(day, {"YouTube": 0}), prev)
    assert _by(prev)["YouTube"]["empty_streak"] == 3
    assert _by(prev)["YouTube"]["dead_candidate"] is True
    assert prev["dead_candidates"] == ["YouTube"]


def test_nonempty_resets_streak():
    prev = annotate_source_health(_report("2026-12-20", {"YouTube": 0}), None)
    prev = annotate_source_health(_report("2026-12-21", {"YouTube": 5}), prev)
    assert _by(prev)["YouTube"]["empty_streak"] == 0
    assert prev["dead_candidates"] == []


def test_same_day_rerun_not_double_counted():
    prev = annotate_source_health(_report("2026-12-21", {"YouTube": 0}), None)
    again = annotate_source_health(_report("2026-12-21", {"YouTube": 0}), prev)
    assert _by(again)["YouTube"]["empty_streak"] == 1
    # 同日先有货后空：从 1 起，不沿用 0
    prev2 = annotate_source_health(_report("2026-12-21", {"YouTube": 3}), None)
    again2 = annotate_source_health(_report("2026-12-21", {"YouTube": 0}), prev2)
    assert _by(again2)["YouTube"]["empty_streak"] == 1


def test_new_source_and_corrupt_prev_tolerated():
    data = annotate_source_health(_report("2026-12-21", {"NewSrc": 0}), {"sources": "junk"})
    assert _by(data)["NewSrc"]["empty_streak"] == 1


def test_save_fetch_report_carries_streak_across_runs(tmp_path):
    orch = object.__new__(HorizonOrchestrator)
    orch.console = Console(file=io.StringIO(), width=100)
    orch.storage = SimpleNamespace(data_dir=tmp_path)
    for _ in range(3):
        orch.last_fetch_report = FetchReport(outcomes=[
            SourceFetchOutcome(source_name="YouTube", status="empty", duration_sec=0.0),
            SourceFetchOutcome(source_name="RSS Feeds", status="success",
                               items=[object()], duration_sec=1.0),
        ])
        orch._save_fetch_report()
        # 模拟跨日：把落盘日期改成昨天，下一轮才 +1（同日重跑不重复计）
        path = tmp_path / "fetch_report.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["date"] = "2000-01-01"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    final = json.loads((tmp_path / "fetch_report.json").read_text(encoding="utf-8"))
    by = _by(final)
    assert by["YouTube"]["item_count"] == 0
    assert by["YouTube"]["empty_streak"] == 3
    assert by["YouTube"]["dead_candidate"] is True
    assert by["RSS Feeds"]["empty_streak"] == 0
    assert final["dead_candidates"] == ["YouTube"]
