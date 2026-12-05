"""公開資訊觀測站「上市／上櫃公司每月營業收入彙總表」(t21sc03) 抓取：每月一頁、全部公司。
存成 data/raw/rev/YYYYMM.<sii|otc>.json.gz；已抓過的跳過；連續失敗就停止。"""
from __future__ import annotations
import gzip, json, os, re, sys, time, urllib.error, urllib.request
from datetime import date

UA = {"User-Agent": "Mozilla/5.0 (compatible; market-data-fetcher/1.0)"}
URL = "https://mopsov.twse.com.tw/nas/t21/{mk}/t21sc03_{roc}_{m}_0.html"


def parse(html: str):
    out = []
    for tr in re.split(r"<tr", html, flags=re.I):
        tds = [re.sub(r"[,\s]", "", re.sub(r"&nbsp;", "", re.sub(r"<[^>]+>", "", x))) for x in re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr, flags=re.I)]
        if len(tds) < 7 or not re.fullmatch(r"\d{4}", tds[0]):
            continue
        def f(s):
            try:
                return float(s)
            except ValueError:
                return None
        if tds[2] != "" and f(tds[2]) is not None:
            out.append([tds[0], f(tds[2]), f(tds[3]), f(tds[4])])        # 代號、當月、上月、去年同月（千元）
    return out


def main(start: str, end: str, cache="data/raw/rev", budget_min=300.0, gap=3.0):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    os.makedirs(cache, exist_ok=True)
    t0, last, bad = time.time(), 0.0, 0
    st = {"ok": 0, "cached": 0, "empty": 0, "errors": 0, "rows": 0, "stopped": None}
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        for mk in ("sii", "otc"):
            p = f"{cache}/{y}{m:02d}.{mk}.json.gz"
            if os.path.exists(p):
                st["cached"] += 1; continue
            if time.time() - t0 > budget_min * 60:
                st["stopped"] = f"預算用完，停在 {y}-{m:02d} {mk}"; print(json.dumps(st, ensure_ascii=False)); return
            w = gap - (time.time() - last)
            if w > 0: time.sleep(w)
            last = time.time()
            try:
                html = urllib.request.urlopen(urllib.request.Request(URL.format(mk=mk, roc=y - 1911, m=m), headers=UA), timeout=60).read().decode("utf-8", "replace")
                rows, bad = parse(html), 0
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    rows, bad = [], 0; st["empty"] += 1
                else:
                    bad += 1; st["errors"] += 1; print(f"[ERR] {y}-{m:02d} {mk} HTTP {e.code}")
                    if bad >= 3: st["stopped"] = "連續失敗，疑似被封鎖"; print(json.dumps(st, ensure_ascii=False)); return
                    continue
            except (urllib.error.URLError, OSError) as e:
                bad += 1; st["errors"] += 1; print(f"[ERR] {y}-{m:02d} {mk} {type(e).__name__}")
                if bad >= 3: st["stopped"] = "連續失敗，疑似被封鎖"; print(json.dumps(st, ensure_ascii=False)); return
                continue
            with gzip.open(p, "wt", encoding="utf-8") as fh:
                json.dump({"ym": f"{y}{m:02d}", "mk": mk, "rows": rows}, fh)
            st["ok"] += 1; st["rows"] += len(rows)
        m += 1
        if m == 13: y, m = y + 1, 1
    print(json.dumps(st, ensure_ascii=False))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--start", required=True); ap.add_argument("--end", required=True)
    ap.add_argument("--cache", default="data/raw/rev"); ap.add_argument("--budget-min", type=float, default=300)
    a = ap.parse_args(); main(a.start, a.end, a.cache, a.budget_min)
