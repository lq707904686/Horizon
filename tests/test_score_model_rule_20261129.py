"""2026-11-29 12:03 用户拍板：「≥8.0 全跑」按 score_model（模型原分）判，score（人性加权后）只用于排序。
hotspots 每条 set 都必须带 score_model，加权关闭/失败时等于 score。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import human_weight as HW  # noqa: E402
import make_hotspots as M  # noqa: E402


def test_ensure_score_model_fills_missing_and_keeps_existing():
    sets = [{"topic": "a", "score": 7.5},
            {"topic": "b", "score": 8.25, "score_model": 7.75},
            {"topic": "c", "score": None}]
    M.ensure_score_model(sets)
    assert [s["score_model"] for s in sets] == [7.5, 7.75, None]
    assert sets[1]["score"] == 8.25


def test_weight_off_still_outputs_score_model(monkeypatch):
    monkeypatch.setenv("HORIZON_HUMAN_WEIGHT", "off")
    sets = [{"topic": "被骗过一次的人，下次还敢捐吗", "score": 7.75, "topic_type": "人"}]
    HW.annotate_sets(sets, "")
    M.ensure_score_model(sets)
    assert sets[0]["score_model"] == 7.75 and sets[0]["score"] == 7.75


def test_weighted_score_keeps_model_score():
    sets = [{"topic": "被骗过一次的人，下次还敢捐吗", "score": 7.75, "topic_type": "人"}]
    HW.annotate_sets(sets, "")
    M.ensure_score_model(sets)
    assert sets[0]["score_model"] == 7.75
    assert sets[0]["score"] >= sets[0]["score_model"]


def test_score_rule_text():
    assert "score_model" in M.SCORE_RULE and "原分" in M.SCORE_RULE and "排序" in M.SCORE_RULE
