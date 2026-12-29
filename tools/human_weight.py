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
3. 双源/一手门（2026-12-29 低推荐方案 D 项，用户拍板「五项全执行」）：长文只做双源/一手题，单源只进视频号。
   source_url 为空，或（非双源且非一手官方源）→ longform_ok=false、form_hint="视频专用（单源/无source_url）"。
   不改分数（score/score_model 原分口径不动）。与第 2 条叠加：任一命中即视频专用，form_hint 优先报本条
   原因（更硬的门）。dual_source 由 make_hotspots.filter_topics 按 event_group 跨条目 distinct 来源数写入
   （source_count>=2 同义）；旧 sets 无此字段按非双源处理。一手官方源判定用保守清单
   OFFICIAL_SOURCE_KEYWORDS（见下注释）：只认政府/法院/检察/公安/部委局等官方机构与官方账号关键词；
   新华网/人民网/央视新闻/中新网等官方媒体是转述报道、不算一手，不在清单内，放宽须用户拍板改清单。

回滚：环境变量 HORIZON_HUMAN_WEIGHT=off 整段跳过（score 保持模型原分、不打视频专用标，D 项门一并关）；或 git revert 本提交。
"""
import os
import re

VERSION = "hw-v2"  # hw-v2（2026-12-29）：加 D 项双源/一手门（第 3 条）
PERSON_BONUS = 0.25
DILEMMA_BONUS = 0.25
BONUS_CAP = 0.5

DILEMMA_RX = re.compile(
    r"(两难|纠结|该不该|要不要|敢不敢|能不能|左右为难|进退两难|骑虎难下|被迫|只能|不得不|不敢|舍不得|犹豫|"
    r"难处|困境|处境|委屈|憋屈|讨说法|讨薪|维权|欠薪|被裁|被辞|被骗|被坑|背锅|吃哑巴亏|有苦说不出|咽不下|"
    r"一边.{1,8}一边|还是.{1,10}[？?]|怎么办|凭什么|值不值)")
# 一手官方源保守清单（2026-12-29 D 项）：source/source_name 含任一关键词即判一手官方源。
# 只收官方机构本体与官方账号标记：政府（含各级政府/政府网/国务院）、法院/检察院、公安/交警、
# 纪委监委/人大/政协、部委与具体局（教育部/卫健委/民政部/人社部/财政部/司法部/交通运输部/
# 农业农村部/商务部/工信部/住建部/应急管理/市场监管/医保局/税务局/统计局/气象局/海关总署/
# 药监局/管理局/消防救援）、「官方」「政务」账号标记。
# 不收：新华网/人民网/央视新闻/中新网/澎湃等媒体（含官方媒体，转述报道不算一手）、
# 「通报/警方/新闻/网」等宽词（媒体转述也会命中）。清单宁缺毋滥，漏判只把题降到视频号，不误放长文。
OFFICIAL_SOURCE_KEYWORDS = (
    "政府", "国务院",
    "法院", "检察院", "检察",
    "公安", "交警", "消防救援",
    "纪委", "监委", "人大", "政协",
    "教育部", "卫健委", "卫生健康委", "民政部", "人社部", "人力资源和社会保障",
    "财政部", "司法部", "交通运输部", "农业农村部", "商务部", "工信部",
    "工业和信息化部", "住建部", "住房和城乡建设", "应急管理", "市场监管",
    "医保局", "医疗保障局", "税务局", "统计局", "气象局", "海关总署",
    "药监局", "药品监督管理", "管理局",
    "官方", "政务",
)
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


def official_source(s):
    """一手官方源：source/source_name 命中保守清单任一关键词。"""
    name = " ".join(str(s.get(k) or "") for k in ("source", "source_name"))
    return any(k in name for k in OFFICIAL_SOURCE_KEYWORDS)


def dual_or_firsthand(s):
    """D 项长文门：有 source_url，且（双源或一手官方源）才放行长文。"""
    url = s.get("source_url")
    if not url or not str(url).strip():
        return False
    sc = s.get("source_count")
    dual = bool(s.get("dual_source")) or (isinstance(sc, (int, float)) and sc >= 2)
    return dual or official_source(s)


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
        headline, body = secs.get(s.get("source_url") or "", ("", ""))
        ht = (headline or "") + " " + (s.get("topic") or "")
        if "score_model" not in s:  # 幂等：加权已加过不重复加；下方长文门每次重判
            b, hits = bonus_of(s, ht + " " + (body or "")[:400])
            sc = s.get("score")
            s["score_model"] = sc
            if isinstance(sc, (int, float)):
                s["score"] = round(min(10.0, sc + b), 2)
            s["human_bonus"] = b
            s["human_hits"] = hits
        vo, why = video_only(s, ht)
        d_block = not dual_or_firsthand(s)   # D 项双源/一手门（不改分）
        s["longform_ok"] = (not vo) and (not d_block)
        if d_block:
            s["form_hint"] = "视频专用（单源/无source_url）"
        elif vo:
            s["form_hint"] = "视频专用（纯政策/关税/财报/行业数据，题面无具体的人：%s）" % why
        else:
            s["form_hint"] = None
        s["human_weight_src"] = VERSION
    return sets
