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
        {"topic": "捐过钱的人还敢捐吗", "score": 7.5, "topic_type": "人/处境", "source_url": "https://e.com/a", "dual_source": True},
        {"topic": "出口数据", "score": 8.0, "topic_type": "政策/制度", "source_url": "https://e.com/b", "dual_source": True},
        {"topic": "三季度营收", "score": 7.25, "topic_type": "公司/资本", "source_url": "https://e.com/c", "source": "第一财经"},
    ]


def test_bonus_and_video_only():
    os.environ.pop("HORIZON_HUMAN_WEIGHT", None)
    s = hw.annotate_sets(_sets(), MD)
    assert s[0]["score_model"] == 7.5 and s[0]["score"] == 8.0, s[0]       # 人 +0.25、两难（不敢）+0.25
    assert s[0]["longform_ok"] is True and s[0]["form_hint"] is None
    assert s[1]["score"] == 8.0 and s[1]["longform_ok"] is False and "视频专用" in s[1]["form_hint"], s[1]
    assert s[2]["longform_ok"] is False and s[2]["form_hint"] == "视频专用（单源/无source_url）", s[2]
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


def test_dual_source_gate_20261229():
    """D 项：长文只做双源/一手题，单源/无 source_url 只进视频号，不改分。"""
    os.environ.pop("HORIZON_HUMAN_WEIGHT", None)
    base = {"topic": "一位母亲被骗后讨说法", "score": 8.0, "topic_type": "人/处境"}
    cases = [
        # (附加字段, 期望 longform_ok)
        ({"source": "澎湃", "source_url": "https://e.com/1"}, False),                    # 单源媒体
        ({"source": "澎湃", "source_url": "https://e.com/2", "dual_source": True}, True),
        ({"source": "澎湃", "source_url": "https://e.com/3", "source_count": 2}, True),
        ({"source": "某市公安局", "source_url": "https://e.com/4"}, True),               # 一手官方
        ({"source": "某市中级人民法院", "source_url": "https://e.com/5"}, True),
        ({"source": "新华网", "source_url": "https://e.com/6"}, False),                  # 官方媒体不算一手（保守清单）
        ({"source": "澎湃", "dual_source": True}, False),                                 # 无 source_url
        ({"source": "某市人民政府", "source_url": ""}, False),                            # 一手但无链接
    ]
    sets = [dict(base, **extra) for extra, _ in cases]
    out = hw.annotate_sets(sets, "")
    for s, (_extra, want) in zip(out, cases):
        assert s["longform_ok"] is want, s
        assert s["score_model"] == 8.0, s          # 原分口径不动
        if not want:
            assert s["form_hint"] == "视频专用（单源/无source_url）", s
    # 已加权过的 sets 重跑：分数不重复加，长文门按新口径重判
    again = hw.annotate_sets(out, "")
    assert again[1]["score"] == out[1]["score"] and again[0]["longform_ok"] is False


if __name__ == "__main__":
    for f in (test_bonus_and_video_only, test_cap_and_ceiling, test_off_switch,
              test_dual_source_gate_20261229):
        f()
        print("PASS", f.__name__)
    print("test_human_weight: ALL PASS")
