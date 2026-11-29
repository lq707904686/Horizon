"""P1-4（2026-11-29）：雷达一天两跑防重——北京当天简报判定 + workflow 接线。"""
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import brief_exists as B  # noqa: E402

UTC = dt.timezone.utc


def _hs(tmp_path, date, topics=("t1",)):
    p = tmp_path / "hotspots.json"
    p.write_text(json.dumps({"date": date, "topics": list(topics)}, ensure_ascii=False), encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("now,expected", [
    (dt.datetime(2026, 11, 29, 15, 59, 59, tzinfo=UTC), "2026-11-29"),   # 北京 23:59:59
    (dt.datetime(2026, 11, 29, 16, 0, 0, tzinfo=UTC), "2026-11-30"),     # 北京 00:00
    (dt.datetime(2026, 11, 29, 23, 0, 0, tzinfo=UTC), "2026-11-30"),     # 定时跑名义时间 = 北京 07:00
    (dt.datetime(2026, 11, 30, 3, 35, 0, tzinfo=UTC), "2026-11-30"),     # 延迟定时跑 北京 11:35
    (dt.datetime(2026, 11, 29, 19, 0, 0), "2026-11-30"),                 # naive 视作 UTC
])
def test_bj_date_boundary(now, expected):
    assert B.bj_date(now) == expected


def test_today_exists_skip(tmp_path):
    ok, today, _ = B.brief_exists(_hs(tmp_path, "2026-11-30"), now=dt.datetime(2026, 11, 30, 3, 35, tzinfo=UTC))
    assert ok and today == "2026-11-30"


def test_today_missing_run(tmp_path):
    ok, today, _ = B.brief_exists(_hs(tmp_path, "2026-11-29"), now=dt.datetime(2026, 11, 29, 18, 0, tzinfo=UTC))
    assert not ok and today == "2026-11-30"


def test_utc_boundary_before_and_after_16z(tmp_path):
    p = _hs(tmp_path, "2026-11-29")
    # 15:59Z 仍是北京 11-29：已存在 → 跳过
    assert B.brief_exists(p, now=dt.datetime(2026, 11, 29, 15, 59, tzinfo=UTC))[0] is True
    # 16:00Z 已是北京 11-30：不存在 → 跑
    assert B.brief_exists(p, now=dt.datetime(2026, 11, 29, 16, 0, tzinfo=UTC))[0] is False
    # UTC 日期仍是 11-29，但北京已 11-30，不能按 UTC 日期误判
    p2 = _hs(tmp_path, "2026-11-30")
    assert B.brief_exists(p2, now=dt.datetime(2026, 11, 29, 20, 0, tzinfo=UTC))[0] is True


def test_empty_topics_or_missing_file_counts_as_missing(tmp_path):
    now = dt.datetime(2026, 11, 30, 4, 0, tzinfo=UTC)
    assert B.brief_exists(_hs(tmp_path, "2026-11-30", topics=()), now=now)[0] is False
    assert B.brief_exists(str(tmp_path / "nope.json"), now=now)[0] is False
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert B.brief_exists(str(bad), now=now)[0] is False


def test_posts_dir_also_counts(tmp_path):
    posts = tmp_path / "_posts"
    posts.mkdir()
    (posts / "2026-11-30-summary-zh.md").write_text("x", encoding="utf-8")
    now = dt.datetime(2026, 11, 30, 4, 0, tzinfo=UTC)
    assert B.brief_exists(str(tmp_path / "nope.json"), str(posts), now=now)[0] is True
    assert B.brief_exists(None, str(posts), now=dt.datetime(2026, 12, 1, 4, 0, tzinfo=UTC))[0] is False


def test_cli_exit_codes_and_github_output(tmp_path, monkeypatch):
    p = _hs(tmp_path, "2026-11-30")
    out = tmp_path / "gh_out"
    env = {"GITHUB_OUTPUT": str(out), "PATH": "/usr/bin:/bin"}
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "brief_exists.py"), "--hotspots", p,
                        "--now", "2026-11-30T03:35:00Z", "--github-output"], env=env, capture_output=True, text=True)
    assert r.returncode == 0
    r2 = subprocess.run([sys.executable, str(ROOT / "tools" / "brief_exists.py"), "--hotspots", p,
                         "--now", "2026-11-30T16:00:00Z", "--github-output"], env=env, capture_output=True, text=True)
    assert r2.returncode == 1
    assert out.read_text(encoding="utf-8").splitlines() == [
        "exists=true", "bj_date=2026-11-30", "exists=false", "bj_date=2026-12-01"]


# --- workflow 接线 ---

def _wf(name):
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))


def _on(wf):
    return wf.get("on", wf.get(True))


def test_daily_workflow_gate_only_for_schedule():
    wf = _wf("daily-renxing.yml")
    on = _on(wf)
    assert any(c.get("cron") == "0 23 * * *" for c in on["schedule"])
    assert "workflow_dispatch" in on
    gate = wf["jobs"]["gate"]
    radar = wf["jobs"]["daily-radar"]
    assert radar["needs"] == "gate"
    assert "needs.gate.outputs.skip != 'true'" in radar["if"] and "!cancelled()" in radar["if"]
    # gate 与雷达同一并发组：夜间补跑在跑时，定时跑的判定会等它跑完再看
    assert gate["concurrency"]["group"] == radar["concurrency"]["group"] == "renxing-daily"
    script = "\n".join(s.get("run", "") for s in gate["steps"])
    assert "brief_exists.py" in script
    assert "github.event_name" in script and "schedule" in script
    assert "origin" in script and "hotspots.json" in script   # 读最新 main，不读触发时的旧 SHA


def test_watchdog_dispatches_when_today_missing_and_has_0300_check():
    wf = _wf("radar-watchdog.yml")
    crons = [c["cron"] for c in _on(wf)["schedule"]]
    for c in ("0 5 * * *", "0 10 * * *", "0 19 * * *"):
        assert c in crons
    assert "workflow_dispatch" in _on(wf)
    script = "\n".join(s.get("run", "") for s in wf["jobs"]["watchdog"]["steps"])
    assert "brief_exists.py" in script
    assert "gh workflow run daily-renxing.yml" in script
    assert "-lt 12" not in script   # 旧判据「12 小时内有成功」已换掉
