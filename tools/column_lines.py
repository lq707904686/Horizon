# -*- coding: utf-8 -*-
"""栏目三条线（2026-11-29 10:52 用户拍板）—— 唯一读取入口。

配置唯一事实源：仓库根 `标签词表.json` 的 lines / legacy_column_to_line / line_rules / pace_lines。
合集名只在 `lines.<id>.collection` 配一处（公众号文章 / 贴图 / 视频号三处同名，10:56 定稿：
看透职场 / 看透人心 / 人情冷暖）。其余脚本一律调本模块，不写死线名、合集名、标签。

  line_id(x)            栏目名 / 线名 / 线 id / 旧内部合集名(01_…) / 旧后台合集名 → 线 id（认不出返回 None）
  line_of(col, title, text)  选题/装包时判线：旧栏目先按 legacy 映射，再按熟人词 / 职场词纠偏
  line_name(x)          → 「职场里的人性」等
  collection(x)         → 后台合集名（三处同名）；认不出线时原样返回
  newspic_collection(x) → 图片消息合集名（词表 newspic_collection；2026-11-29 12:03 用户定「看透职场·图/看透人心·图/人情冷暖·图」，留空才同 collection）
  tag(x) / hot_tags(x)  → 线标签（话题第 3 位）/ 补位话题
  collection_tag(x)     → #<合集名>#（话题第 2 位，2026-12-22 深度分类，086 轮起）
  subcollections(x)     → 二级子类列表 [{name,tag,scope,keywords}]（微信合集只有一级，子类靠话题标签承载）
  subclass_tag(x, sub)  → 子类名/标签 → 子类话题标签（不属本线返回 ""）
  classify_sub(x, text) → 按子类 keywords 命中判子类名（03 未填 subcollection 时兜底）
  is_new_round(n)       → 第 063 轮起 True
本文件三仓字节一致（雷达 tools/、视频 scripts/ 各一份）；词表找不到时用内置兜底，保证门禁不因读文件失败而崩。
"""
import json
import os
import re

_FALLBACK = {
    "lines": {
        "effective_round": 63,
        "line_work": {"name": "职场里的人性", "kind": "主线", "collection": "看透职场", "tag": "#职场#",
                      "hot_tags": ["#打工人#", "#职场人#", "#职场干货#"]},
        "line_life": {"name": "生活里的人性", "kind": "主线", "collection": "看透人心", "tag": "#生活观察#",
                      "hot_tags": ["#防骗#", "#社会观察#", "#人性#"]},
        "line_kin": {"name": "人情和过日子", "kind": "附线", "collection": "人情冷暖", "tag": "#人情#",
                     "hot_tags": ["#家庭#", "#亲情#", "#人间烟火#"]},
    },
    "legacy_column_to_line": {"看职场": "line_work", "带队伍": "line_work", "做销售": "line_work",
                              "去创业": "line_work", "做生意": "line_life", "过日子": "line_kin"},
    "line_rules": {"kin_words": ["父母", "子女", "亲戚", "婚姻", "离婚", "彩礼", "赡养", "夫妻", "邻居", "朋友", "熟人", "家人", "养老", "老人"],
                   "work_words": ["同事", "领导", "上级", "下属", "老板", "员工", "职场", "加班", "工资", "裁员", "跳槽", "客户", "销售", "创业"],
                   "kin_min": 2, "work_min": 2, "title_weight": 3},
    "pace_lines": {"side_line": "line_kin", "side_max_per_7d": 2, "main_max_consecutive_days": 2},
}
LINE_IDS = ("line_work", "line_life", "line_kin")
_CACHE = {}


def _candidates():
    here = os.path.dirname(os.path.abspath(__file__))
    out = []
    if os.environ.get("CHANGWEN_DIR"):
        out.append(os.path.join(os.environ["CHANGWEN_DIR"], "标签词表.json"))
    out += [os.path.join(os.path.dirname(os.path.dirname(here)), "标签词表.json"),   # 长文仓 changwen-e2e-pipeline-v3/scripts/
            os.path.join(here, "line_vocab_mirror.json"),                            # 雷达/视频仓的镜像（sync 生成）
            os.path.expanduser("~/workspace/changwen-review2/标签词表.json")]
    return out


def vocab():
    if "v" in _CACHE:
        return _CACHE["v"]
    d = None
    for p in _candidates():
        try:
            with open(p, encoding="utf-8-sig") as f:
                j = json.load(f)
            if isinstance(j.get("lines"), dict):
                d = j
                break
        except (OSError, ValueError):
            continue
    if d is None:
        d = _FALLBACK
    _CACHE["v"] = d
    return d


def lines():
    return {k: v for k, v in vocab()["lines"].items() if k in LINE_IDS}


def _legacy_names():
    """旧内部合集名 / 旧后台合集名 / 旧贴图简称 → 旧栏目。"""
    v = vocab()
    out = {}
    for col, internal in (v.get("collection_map") or {}).items():
        if col in v.get("legacy_column_to_line", {}):
            out[internal] = col
    for internal, backend in (v.get("collection_backend_map") or {}).items():
        if internal in out:
            out[backend] = out[internal]
    for backend, short in (v.get("collection_backend_newspic") or {}).items():
        if backend in out:
            out[short] = out[backend]
    return out


def line_id(x):
    x = re.sub(r"（[^）]*）", "", (x or "")).strip()
    if not x:
        return None
    L = lines()
    if x in L:
        return x
    for k, v in L.items():
        if x in (v.get("name"), v.get("collection")) or (v.get("newspic_collection") and x == v.get("newspic_collection")):
            return k
    leg = vocab().get("legacy_column_to_line") or {}
    if x in leg:
        return leg[x]
    old = _legacy_names().get(x)
    return leg.get(old) if old else None


def _hits(words, s):
    return sum(s.count(w) for w in words)


def line_of(column="", title="", text=""):
    """判线。column 已是线名/线 id 直接返回；旧 6 栏按 legacy 映射后用词命中纠偏；无栏目按词命中判（默认生活线）。"""
    L = lines()
    c = (column or "").strip()
    if c in L:
        return c
    for k, v in L.items():
        if c == v.get("name"):
            return k
    r = vocab().get("line_rules") or _FALLBACK["line_rules"]
    w = int(r.get("title_weight", 3))
    head, body = (title or ""), (text or "")
    kin = _hits(r["kin_words"], head) * w + _hits(r["kin_words"], body)
    work = _hits(r["work_words"], head) * w + _hits(r["work_words"], body)
    kmin, wmin = int(r.get("kin_min", 2)), int(r.get("work_min", 2))
    base = (vocab().get("legacy_column_to_line") or {}).get(c)
    if base == "line_kin":
        return "line_kin" if kin >= kmin else ("line_work" if work >= wmin and work > kin else "line_life")
    if base == "line_life":
        # 做生意题改判须标题点名：正文里「客户/老板/员工」是生意题常态，只看正文会把行业/反垄断题误拉进职场线（2948 干跑实测）
        t_kin, t_work = _hits(r["kin_words"], head), _hits(r["work_words"], head)
        if t_kin >= 1 and kin >= kmin and kin > work:
            return "line_kin"
        if t_work >= 1 and work >= wmin and work > kin:
            return "line_work"
        return "line_life"
    if base == "line_work":
        return "line_kin" if (kin >= kmin and work == 0) else "line_work"
    if work >= wmin and work >= kin:
        return "line_work"
    if kin >= kmin:
        return "line_kin"
    return "line_life"


def _get(x, key, default=""):
    k = line_id(x)
    return lines()[k].get(key, default) if k else default


def line_name(x):
    return _get(x, "name")


def collection(x):
    """后台合集名（公众号文章 / 贴图 / 视频号三处同名）。认不出线时原样返回（交给调用方的旧映射）。"""
    c = _get(x, "collection")
    return c or (x or "")


def newspic_collection(x):
    """图片消息（贴图）合集名：默认与 collection 同名；lines.<id>.newspic_collection 非空时用它（后台拒同名时的退路）。"""
    return _get(x, "newspic_collection") or collection(x)


def tag(x):
    return _get(x, "tag")


def hot_tags(x):
    return list(_get(x, "hot_tags", []) or [])


def collection_tag(x):
    """话题第 2 位：#<合集名>#（文章/视频/贴图三处统一用不带·图的合集名，保证三处一致）。"""
    c = collection(x)
    return f"#{c}#" if c and line_id(x) else ""


def subcollections(x):
    return list(_get(x, "subcollections", []) or [])


def subclass_tag(x, sub):
    sub = (sub or "").strip().strip("#")
    for s_ in subcollections(x):
        if sub in (s_.get("name"), (s_.get("tag") or "").strip("#")):
            return s_.get("tag", "")
    return ""


def classify_sub(x, text):
    """按子类 keywords 命中数判子类名；全零返回第一个子类（不空转，装包留痕靠 03 显式填）。"""
    subs = subcollections(x)
    if not subs:
        return ""
    scored = [(sum((text or "").count(w) for w in s_.get("keywords", [])), -i, s_.get("name", ""))
              for i, s_ in enumerate(subs)]
    return max(scored)[2]

def is_new_round(n):
    try:
        return int(n) >= int(vocab()["lines"].get("effective_round", 63))
    except (TypeError, ValueError):
        return False


def pace():
    return vocab().get("pace_lines") or _FALLBACK["pace_lines"]


def mirror():
    """给雷达/视频仓的镜像（只含三条线相关键）。"""
    v = vocab()
    keys = ("lines", "legacy_column_to_line", "line_rules", "pace_lines", "collection_map",
            "collection_backend_map", "collection_backend_newspic")
    m = {k: v[k] for k in keys if k in v}
    m["_说明"] = "自动生成，勿手改。源 = 长文仓 标签词表.json（python3 column_lines.py --mirror > line_vocab_mirror.json）。"
    return m


if __name__ == "__main__":
    import sys
    if "--mirror" in sys.argv:
        print(json.dumps(mirror(), ensure_ascii=False, indent=1))
    else:
        for k, v in lines().items():
            print(k, v["name"], v["kind"], v["collection"], v["tag"])
