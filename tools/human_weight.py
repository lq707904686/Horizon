#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""人/处境/两难 加权进主分 + 视频专用标记（2026-11-29 人性化改造）。

用户 2026-11-29 09:15 看 2949 人性化样稿后拍板「就是这个味，按这个改流水线」；方案诊断：选题从「人性」漂成
「新闻＋算账」。本模块两件事，都是确定性规则、小步可回滚：

1. 主分加权（score）：s["score_model"] 保留模型原分；
     标题/话题里有具体的人（topic_type = 人/处境）      +0.25
     有处境/两难词（该不该/要不要/两难/被迫/不敢/舍不得…） +0.25
   上限 +0.5、封顶 10。**只在 7.0 硬过滤之后加**（不把 7.0 以下的题拉进简报；7.0/5.0 线、简报原文一字不动）。
   下游 select_topics 只按 score（加权后）排序，「有人有两难」的题排位上浮；
   「≥8.0 全跑」一律按 score_model（模型原分）判，加权分不参与门槛（2026-11-29 12:03 用户拍板）。
2. 视频专用（longform_ok=false, form_hint="视频专用"）：题面没有具体的人，且是纯政策/关税/财报/行业数据题
   （topic_type ∈ 政策/制度｜公司/资本｜行业冷账 且命中 DATA_RX）。长文选题跳过这类题；不改分。

回滚：环境变量 HORIZON_HUMAN_WEIGHT=off 整段跳过（score 保持模型原分、不打视频专用标）；或 git revert 本提交。
"""
import os
import re

VERSION = "hw-v1"
PERSON_BONUS = 0.25
DILEMMA_BONUS = 0.25
BONUS_CAP = 0.5

DILEMMA_RX = re.compile(
    r"(两难|纠结|该不该|要不要|敢不敢|能不能|左右为难|进退两难|骑虎难下|被迫|只能|不得不|不敢|舍不得|犹豫|"
    r"难处|困境|处境|委屈|憋屈|讨说法|讨薪|维权|欠薪|被裁|被辞|被骗|被坑|背锅|吃哑巴亏|有苦说不出|咽不下|"
    r"一边.{1,8}一边|还是.{1,10}[？?]|怎么办|凭什么|值不值)")
DATA_RX = re.compile(
    r"(政策|新规|新政|条例|办法|意见稿|征求意见|关税|加征|反倾销|出口|进口|贸易|财报|营收|净利|利润|毛利|季度|年报|"
    r"同比|环比|增速|GDP|CPI|PPI|PMI|产量|销量|出货量|市场规模|市占率|份额|行业数据|统计局|白皮书|报告显示|指数)", re.I)


def enabled():
    return os.environ.get("HORIZON_HUMAN_WEIGHT", "").lower() not in ("off", "0", "false")


def bonus_of(s, text):
    hits, b = [], 0.0
    if s.get("topic_type") == "人/处境":
        b += PERSON_BONUS
        hits.append("人")
    m = DILEMMA_RX.search(text or "")
    if m:
        b += DILEMMA_BONUS
        hits.append("两难:" + m.group(0)[:8])
    return min(b, BONUS_CAP), hits


def video_only(s, headline_topic):
    if s.get("topic_type") == "人/处境":
        return False, None
    m = DATA_RX.search(headline_topic or "")
    if s.get("topic_type") in ("政策/制度", "公司/资本", "行业冷账") and m:
        return True, m.group(0)
    return False, None


def annotate_sets(sets, md_text=""):
    """原地改 sets：score（加权后）/ score_model / human_bonus / human_hits / longform_ok / form_hint / human_weight_src。
    md_text：当日简报原文（取标题行与正文前 400 字判两难）；为空时只看 topic。"""
    if not enabled():
        return sets
    secs = {}
    try:
        import radar_v4 as _rv4
        secs = _rv4.brief_sections(md_text or "")
    except Exception:  # noqa: BLE001
        try:
            from tools import radar_v4 as _rv4
            secs = _rv4.brief_sections(md_text or "")
        except Exception:  # noqa: BLE001
            secs = {}
    for s in sets:
        if "score_model" in s:      # 幂等：已加过不重复加
            continue
        headline, body = secs.get(s.get("source_url") or "", ("", ""))
        ht = (headline or "") + " " + (s.get("topic") or "")
        b, hits = bonus_of(s, ht + " " + (body or "")[:400])
        sc = s.get("score")
        s["score_model"] = sc
        if isinstance(sc, (int, float)):
            s["score"] = round(min(10.0, sc + b), 2)
        s["human_bonus"] = b
        s["human_hits"] = hits
        vo, why = video_only(s, ht)
        s["longform_ok"] = not vo
        s["form_hint"] = ("视频专用（纯政策/关税/财报/行业数据，题面无具体的人：%s）" % why) if vo else None
        s["human_weight_src"] = VERSION
    return sets
