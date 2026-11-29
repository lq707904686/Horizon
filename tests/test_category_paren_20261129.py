"""2026-11-29 P0-1：归属带括号/顿号/斜杠写法被白名单整串丢弃 → category_5=null。

修法：_extract_category 先去括号及内容、按顿号/斜杠/逗号拆分逐个比白名单；
仍不中返回 None 并 WARN，绝不兜底成任何栏目；line_3 在 category_5=null 时由题面判线。
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import make_hotspots as M  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("body, expected", [
    # 11-29 生产原文三种括号写法
    ("角度：x；归属：过日子（家庭/消费/法律/教育）；母题：信任", "过日子"),
    ("角度：x；归属：过日子（家庭/教育/法律）；母题：信任", "过日子"),
    ("角度：x；归属：过日子（法律/教育）；母题：信任", "过日子"),
    # 半角括号、括号在前
    ("归属：过日子(家庭/消费)；母题：面子", "过日子"),
    ("归属：（子类：家庭）过日子；母题：面子", "过日子"),
    # 顿号 / 斜杠 / 全角斜杠：取第一个命中
    ("归属：看职场、带队伍；母题：甩锅", "看职场"),
    ("归属：家庭、过日子；母题：信任", "过日子"),
    ("归属：做生意/做销售；母题：分钱", "做生意"),
    ("归属：去创业／做生意；母题：画饼", "去创业"),
    # 句号版（b94e5bf）不回退
    ("归属：做生意。母题：分钱", "做生意"),
    ("归属：过日子（家庭）。母题：分钱", "过日子"),
    # 普通写法
    ("归属：带队伍；母题：分权", "带队伍"),
    ("归属： 过日子 ；母题：分权", "过日子"),
])
def test_extract_category_variants(body, expected):
    assert M._extract_category(body) == expected


@pytest.mark.parametrize("body", [
    "归属：<6真分类之一，看职场/带队伍/做生意/做销售/去创业/过日子>；母题：x",
    "归属：家庭（法律/教育）；母题：x",
    "归属：其他；母题：x",
    "归属：（过日子）；母题：x",   # 栏目只在括号里 = 子类注释，不认
])
def test_extract_category_unknown_returns_none_with_warn(body, capsys):
    assert M._extract_category(body) is None
    assert "警告: 归属取值不在 6 真分类内" in capsys.readouterr().err


def test_extract_category_missing_is_silent_none(capsys):
    assert M._extract_category("角度：x；母题：y") is None
    assert capsys.readouterr().err == ""


def test_null_category_line_not_defaulted_to_work():
    """category_5=null 时 line_3 由题面判，不默认职场线。"""
    assert M.line_of_set(None, "小学卖惨骗捐 4 人被捕") == "生活里的人性"
    assert M.line_of_set(None, "86 名学生分流安置") == "生活里的人性"
    assert M.line_of_set(None, "领导让你周末加班，同事都不敢走") == "职场里的人性"


def test_enrichment_prompt_has_no_bracketed_category_example():
    text = (REPO_ROOT / "profiles" / "renxing" / "enrichment.md").read_text(encoding="utf-8")
    assert "过日子（" not in text and "过日子(" not in text
    assert "归属只写栏目名本身" in text
