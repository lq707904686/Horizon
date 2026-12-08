#!/usr/bin/env python3
"""OpenCLI 2.0.3 免登录源 → 本地 RSS 2.0（2026-12-08 用户令「OpenCLI 服务于我们的雷达」）。

与 fetch_hotlists.py 同一套写法：生成 data/hotlists/opencli_*.xml，workflow 用同一个
http.server serving，config.renxing.json 里按 http://127.0.0.1:8123/opencli_*.xml 接入，
category=热榜，所以短条目照走 L7 本地补全文；零改 Horizon 内核、不动打分与门槛。

- 只用 strategy=public、browser=false 的命令（无需登录、无需 Chrome 扩展）。
  2026-12-08 实测可用：toutiao recommend、nowcoder trending。
  实测要浏览器（BROWSER_CONNECT）故不接：hupu、tieba、bilibili、36kr、weibo、gov-policy、gov-law。
  toutiao hot 与已有「头条热榜」（fetch_hotlists）同源，不重复接。
- 软失败：opencli 不存在 / 超时 / 报错 / 解析失败，一律该源 0 条（写空文件）并告警，
  脚本始终 exit 0；workflow 的 test -s 硬检查不含这些文件。
- 去重：源内按 guid/标题去重。
- pubDate 写首见日（状态 data/opencli_seen.json，随 hotspots 一起提交）。

用法: python tools/fetch_opencli.py --out-dir data/hotlists [--bin opencli]
"""
import argparse
import datetime
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_hotlists import apply_first_seen, load_seen, prune_seen, save_seen, write_rss  # noqa: E402

TIMEOUT = 60

def _clean_title(t, cap=60):
    """推荐流有把正文当标题的（含换行、上百字）：压空白、截 60 字，全文留进 desc。"""
    t = " ".join(str(t or "").split())
    return (t[:cap] + "…") if len(t) > cap else t


# (文件名, 源名, opencli 参数, 重复次数, 转换函数)
def _toutiao_rec(it):
    gid = str(it.get("group_id") or "")
    url = it.get("url") or (f"https://www.toutiao.com/group/{gid}/" if gid else "")
    bits = [f"作者：{it['source']}" if it.get("source") else "",
            f"评论 {it['comments']}" if it.get("comments") is not None else "",
            f"类型：{it['tag']}" if it.get("tag") else "",
            it.get("abstract") or ""]
    full = " ".join(str(it.get("title") or "").split())
    if len(full) > 60:
        bits.append(full)
    return {"title": _clean_title(full), "link": url, "guid": f"toutiao-rec:{gid or url}",
            "desc": "；".join(b for b in bits if b)}


def _nowcoder(it):
    uid = str(it.get("id") or "")
    url = f"https://www.nowcoder.com/feed/main/detail/{uid}" if uid else "https://www.nowcoder.com/"
    return {"title": _clean_title(it.get("title")), "link": url, "guid": f"nowcoder:{uid or it.get('title')}",
            "desc": f"牛客热帖；热度 {it.get('heat')}" if it.get("heat") is not None else "牛客热帖"}


SOURCES = [
    ("opencli_toutiao_recommend.xml", "头条推荐(OpenCLI)", ["toutiao", "recommend", "--limit", "30"], 3, _toutiao_rec),
    ("opencli_nowcoder_trending.xml", "牛客热帖(OpenCLI)", ["nowcoder", "trending", "--limit", "30"], 1, _nowcoder),
]


def run(binary, args):
    try:
        p = subprocess.run([binary, *args, "-f", "json"], capture_output=True, text=True, timeout=TIMEOUT)
        d = json.loads(p.stdout or "{}")
    except subprocess.TimeoutExpired:
        return [], "超时"
    except Exception as exc:  # noqa: BLE001
        return [], type(exc).__name__
    if not isinstance(d, dict) or not d.get("ok"):
        return [], ((d.get("error") or {}).get("code") if isinstance(d, dict) else None) or "非 ok"
    data = d.get("data")
    return (data if isinstance(data, list) else []), ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--bin", default=os.environ.get("OPENCLI_BIN", "opencli"))
    ap.add_argument("--seen-file", default=None)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    seen_path = a.seen_file or os.path.join(os.path.dirname(os.path.abspath(a.out_dir)), "opencli_seen.json")
    seen = load_seen(seen_path)
    today = datetime.date.today()
    live = set()
    report = {}
    for fname, name, args, rep, conv in SOURCES:
        items, errs, keys = [], [], set()
        for _ in range(rep):
            data, err = run(a.bin, args)
            if err:
                errs.append(err)
            for raw in data:
                try:
                    it = conv(raw)
                except Exception:  # noqa: BLE001
                    continue
                k = it["guid"]
                if not it["title"].strip() or k in keys or it["title"] in keys:
                    continue
                keys.update((k, it["title"]))
                items.append(it)
        items, seen = apply_first_seen(items, seen, today)
        live.update(it["guid"] for it in items)
        write_rss(items, name, os.path.join(a.out_dir, fname))
        report[name] = {"items": len(items), "errors": sorted(set(errs))}
        print(f"{name}: {len(items)} 条" + (f"（失败 {'/'.join(sorted(set(errs)))}）" if errs else ""))
    try:
        save_seen(seen_path, prune_seen(seen, live, today))
    except OSError as exc:
        print(f"警告：首见状态写入失败 {exc}", file=sys.stderr)
    print("OPENCLI_REPORT " + json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001  软失败：任何异常都不让 workflow 断
        print(f"警告：fetch_opencli 异常 {type(exc).__name__}: {exc}", file=sys.stderr)
    sys.exit(0)
