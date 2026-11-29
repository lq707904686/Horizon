"""P1-3（2026-11-29）：栏目软配额改三条线，开关 HORIZON_COLUMN_QUOTA 默认 off。"""
from tests.test_column_rebalance_p318 import _dominant_setup, _make_item, _make_orchestrator
from src.models import DigestConfig


def _ids(res):
    return [it.id for it in res.items]


def test_default_off_no_swap(monkeypatch):
    monkeypatch.delenv("HORIZON_COLUMN_QUOTA", raising=False)
    res = _make_orchestrator(DigestConfig(max_items=10)).apply_balanced_digest(_dominant_setup())
    assert res.rebalanced_count == 0
    assert "zc-7" in _ids(res) and "dd-1" not in _ids(res)


def test_unknown_mode_treated_as_off(monkeypatch):
    monkeypatch.setenv("HORIZON_COLUMN_QUOTA", "banana")
    res = _make_orchestrator(DigestConfig(max_items=10)).apply_balanced_digest(_dominant_setup())
    assert res.rebalanced_count == 0


def test_line_mode_six_work_columns_are_one_line_no_swap(monkeypatch):
    """看职场/带队伍/做销售/去创业 同属职场线；生活线（做生意）有入选 → 不换。"""
    monkeypatch.setenv("HORIZON_COLUMN_QUOTA", "line")
    res = _make_orchestrator(DigestConfig(max_items=10)).apply_balanced_digest(_dominant_setup())
    assert res.rebalanced_count == 0


def _kin_setup():
    items = [
        _make_item("w-1", 7.9, 8, "看职场"),
        _make_item("w-2", 7.8, 7, "带队伍"),
        _make_item("l-1", 7.7, 6, "做生意"),
        _make_item("k-1", 7.6, 5, "过日子"),   # 附线里分最高，保留
        _make_item("k-2", 7.5, 2, "过日子"),   # 超额，video 低先出
        _make_item("k-3", 7.4, 4, "过日子"),   # 超额
    ]
    cands = [
        _make_item("l-2", 7.1, 9, "做生意"),
        _make_item("w-3", 7.0, 3, "做销售"),
        _make_item("k-4", 7.3, 10, "过日子"),  # 附线候选不能补位
    ]
    # 判线与 hotspots 的 line_3 同一判法（column_lines.line_of）：「过日子」须有熟人词才算附线，
    # 否则归生活线——这里给附线条目配上熟人题面。
    for it in items + cands:
        if it.id.startswith("k-"):
            it.title = f"{it.id} 父母养老，夫妻为彩礼吵翻"
    return items + cands


def test_line_mode_guorizi_without_kin_words_is_life_line(monkeypatch):
    monkeypatch.setenv("HORIZON_COLUMN_QUOTA", "line")
    orch = _make_orchestrator(DigestConfig(max_items=6))
    assert orch._line_key(_make_item("x", 7.0, 5, "过日子")) == "line_life"
    kin = _make_item("y", 7.0, 5, "过日子")
    kin.title = "父母养老，夫妻为彩礼吵翻"
    assert orch._line_key(kin) == "line_kin"
    assert orch._line_key(_make_item("z", 7.0, 5, "带队伍")) == "line_work"


def test_line_mode_side_line_capped_to_one(monkeypatch):
    monkeypatch.setenv("HORIZON_COLUMN_QUOTA", "line")
    res = _make_orchestrator(DigestConfig(max_items=6)).apply_balanced_digest(_kin_setup())
    ids = _ids(res)
    assert res.rebalanced_count == 2
    assert "k-1" in ids and "k-2" not in ids and "k-3" not in ids and "k-4" not in ids
    assert "l-2" in ids and "w-3" in ids
    assert len(ids) == 6


def test_line_mode_never_swaps_out_8_plus(monkeypatch):
    monkeypatch.setenv("HORIZON_COLUMN_QUOTA", "line")
    items = [
        _make_item("w-1", 9.0, 8, "看职场"),
        _make_item("k-1", 8.9, 5, "过日子"),
        _make_item("k-2", 8.5, 1, "过日子"),   # ≥8.0：永不砍
        _make_item("w-2", 8.4, 7, "带队伍"),
        _make_item("l-1", 8.3, 6, "做生意"),
        _make_item("l-2", 8.1, 9, "做生意"),   # 同 8 分档候选（max_items=5 未入选）
    ]
    for it in items:
        if it.id.startswith("k-"):
            it.title = f"{it.id} 父母养老，夫妻为彩礼吵翻"
    orch = _make_orchestrator(DigestConfig(max_items=5))
    assert orch._line_key(items[2]) == "line_kin"
    res = orch.apply_balanced_digest(items)
    assert res.rebalanced_count == 0
    assert "k-2" in _ids(res)


def test_line_mode_main_line_dominant_and_other_zero(monkeypatch):
    monkeypatch.setenv("HORIZON_COLUMN_QUOTA", "line")
    items = [_make_item(f"w-{i}", 7.9 - i * 0.1, 8 - i, c) for i, c in enumerate(
        ["看职场", "带队伍", "做销售", "去创业", "看职场"])]
    items.append(_make_item("l-1", 7.0, 9, "做生意"))
    res = _make_orchestrator(DigestConfig(max_items=5)).apply_balanced_digest(items)
    ids = _ids(res)
    assert res.rebalanced_count == 1
    assert "l-1" in ids and "w-4" not in ids   # 职场线 video 最低的换出
