"""2026-11-29 栏目三条线：hotspots sets 带 line_3、per_line 统计、零入选告警看三条线。"""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import make_hotspots as M  # noqa: E402


def test_lines_from_mirror():
    assert M.LINES_3 == ("职场里的人性", "生活里的人性", "人情和过日子")


def test_line_of_set():
    assert M.line_of_set("看职场", "领导让你周末加班") == "职场里的人性"
    assert M.line_of_set("做生意", "平台抽成又涨了") == "生活里的人性"
    assert M.line_of_set("过日子", "父母分家兄弟反目") == "人情和过日子"
    assert M.line_of_set("过日子", "被骗过一次的人，下次还敢捐吗") == "生活里的人性"
    assert M.line_of_set(None, "网购退款被卡住") == "生活里的人性"


def test_line_stats():
    st = M.line_stats([{"line_3": "职场里的人性"}, {"line_3": "职场里的人性"}, {"line_3": None}])
    assert st["职场里的人性"]["selected"] == 2 and st["其他"]["selected"] == 1
    assert st["人情和过日子"]["selected"] == 0


def test_zero_alerts_per_line():
    today = datetime.date(2026, 12, 3)
    recs = [{"date": (today - datetime.timedelta(days=i)).isoformat(),
             "per_line": {"职场里的人性": {"selected": 1}, "生活里的人性": {"selected": 2},
                          "人情和过日子": {"selected": 0}}} for i in range(3)]
    assert M.column_zero_alerts(recs, today=today, key="per_line", cols=M.LINES_3) == ["人情和过日子"]
    # 旧记录只有 per_column：断开计数、不误报
    assert M.column_zero_alerts([{"date": "2026-12-03", "per_column": {}}], today=today,
                                key="per_line", cols=M.LINES_3) == []
