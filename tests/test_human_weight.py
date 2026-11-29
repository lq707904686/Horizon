# -*- coding: utf-8 -*-
"""人/处境/两难加权 + 视频专用（2026-11-29 人性化改造）。python3 tests/test_human_weight.py 或 pytest。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import human_weight as hw  # noqa: E402

MD = """### [被骗过一次的人，下次还敢捐吗](https://e.com/a)
一位母亲转了两百块，现在不敢再捐了。
### [10 月出口同比增长 5%，关税加征影响显现](https://e.com/b)
海关总署数据显示。
### [某公司三季度营收 120 亿](https://e.com/c)
财报显示净利下滑。
"""


def _sets():
    return [
        {"topic": "捐过钱的人还敢捐吗", "score": 7.5, "topic_type": "人/处境", "source_url": "https://e.com/a"},
        {"topic": "出口数据", "score": 8.0, "topic_type": "政策/制度", "source_url": "https://e.com/b"},
        {"topic": "三季度营收", "score": 7.25, "topic_type": "公司/资本", "source_url": "https://e.com/c"},
    ]


def test_bonus_and_video_only():
    os.environ.pop("HORIZON_HUMAN_WEIGHT", None)
    s = hw.annotate_sets(_sets(), MD)
    assert s[0]["score_model"] == 7.5 and s[0]["score"] == 8.0, s[0]       # 人 +0.25、两难（不敢）+0.25
    assert s[0]["longform_ok"] is True and s[0]["form_hint"] is None
    assert s[1]["score"] == 8.0 and s[1]["longform_ok"] is False and "视频专用" in s[1]["form_hint"], s[1]
    assert s[2]["longform_ok"] is False, s[2]
    # 幂等
    again = hw.annotate_sets(s, MD)
    assert again[0]["score"] == 8.0


def test_cap_and_ceiling():
    s = hw.annotate_sets([{"topic": "被裁员工该不该签字", "score": 9.9, "topic_type": "人/处境"}], "")
    assert s[0]["human_bonus"] <= hw.BONUS_CAP and s[0]["score"] == 10.0, s[0]


def test_off_switch():
    os.environ["HORIZON_HUMAN_WEIGHT"] = "off"
    try:
        s = hw.annotate_sets(_sets(), MD)
        assert s[0]["score"] == 7.5 and "score_model" not in s[0] and "longform_ok" not in s[1]
    finally:
        os.environ.pop("HORIZON_HUMAN_WEIGHT", None)


if __name__ == "__main__":
    for f in (test_bonus_and_video_only, test_cap_and_ceiling, test_off_switch):
        f()
        print("PASS", f.__name__)
    print("test_human_weight: ALL PASS")
