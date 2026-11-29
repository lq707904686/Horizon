#!/usr/bin/env python3
"""判断「北京时间当天」的雷达简报 / hotspots 是否已经产出（P1-4，2026-11-29）。

背景（2026-11-29 全链路审计 P1-1）：daily-renxing.yml 的定时跑 '0 23 * * *' 每天被
GitHub 延迟到北京 11:35–14:51 才开跑，而早报其实是看门狗 radar-watchdog.yml 凌晨
dispatch 补跑出来的；中午那次定时跑会把当天的 hotspots.json 与简报再覆盖一遍
（一天两跑、额度翻倍、下游按标题对账错位）。

本脚本是两个 workflow 共用的唯一判据：
  - daily-renxing.yml：只有 event == schedule 时调用；已存在 → 整个雷达 job 跳过
    （不抓、不跑、不提交）；workflow_dispatch（看门狗 / 手动）不调用，照跑。
  - radar-watchdog.yml：不存在 → dispatch 补跑；已存在 → 不补。

判据：hotspots.json 的 date 字段 == 北京今天，且 topics 非空（工作流提交步对空
topics 拒绝提交，所以仓里的 hotspots.date 就是「当天已成功产出」的标志）；
另可选 --posts-dir：目录里有 <北京今天>-summary-*.md 也算已存在。

北京日期一律由 UTC 时间 +8 小时自算，不依赖 runner 的 TZ 设置。

退出码：0 = 已存在（应跳过 / 不补跑）；1 = 不存在（应跑 / 补跑）。
读文件出错一律按「不存在」处理（宁可多跑一次，也不让早报出不来）。
--github-output：把 exists=true|false、bj_date=… 追加写进 $GITHUB_OUTPUT。
"""
import argparse
import datetime as _dt
import glob
import json
import os
import sys

BJ = _dt.timezone(_dt.timedelta(hours=8))


def bj_date(now=None):
    """北京日期（YYYY-MM-DD）。now 为 aware datetime；None 取当前 UTC。"""
    if now is None:
        now = _dt.datetime.now(_dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=_dt.timezone.utc)
    return now.astimezone(BJ).date().isoformat()


def hotspots_is_today(path, today):
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError) as exc:
        return False, f"读不到 {path}（{type(exc).__name__}），按不存在处理"
    if not isinstance(d, dict):
        return False, "hotspots.json 不是对象，按不存在处理"
    date = str(d.get("date") or "")
    if date != today:
        return False, f"hotspots.date={date or '空'} ≠ 北京今天 {today}"
    if not d.get("topics"):
        return False, f"hotspots.date={date} 但 topics 为空，按不存在处理"
    return True, f"hotspots.date={date} == 北京今天，topics {len(d['topics'])} 条"


def posts_has_today(posts_dir, today):
    if not posts_dir:
        return False, ""
    hits = sorted(glob.glob(os.path.join(posts_dir, f"{today}-summary-*.md")))
    if hits:
        return True, f"简报已存在：{os.path.basename(hits[0])}"
    return False, f"{posts_dir} 里没有 {today}-summary-*.md"


def brief_exists(hotspots=None, posts_dir=None, now=None):
    """返回 (exists, bj_today, reasons)。"""
    today = bj_date(now)
    reasons = []
    ok = False
    if hotspots:
        hit, why = hotspots_is_today(hotspots, today)
        reasons.append(why)
        ok = ok or hit
    if posts_dir:
        hit, why = posts_has_today(posts_dir, today)
        reasons.append(why)
        ok = ok or hit
    return ok, today, reasons


def _parse_now(s):
    if not s:
        return None
    s = s.strip().replace("Z", "+00:00")
    return _dt.datetime.fromisoformat(s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hotspots", default="hotspots.json")
    ap.add_argument("--posts-dir", default=None)
    ap.add_argument("--now", default=None, help="测试用：ISO 时间，如 2026-11-29T15:59:00Z")
    ap.add_argument("--github-output", action="store_true")
    a = ap.parse_args(argv)
    ok, today, reasons = brief_exists(a.hotspots, a.posts_dir, _parse_now(a.now))
    for r in reasons:
        if r:
            print(r)
    print(f"北京今天 {today}：当天简报{'已存在' if ok else '不存在'}")
    out = os.environ.get("GITHUB_OUTPUT")
    if a.github_output and out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"exists={'true' if ok else 'false'}\nbj_date={today}\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
