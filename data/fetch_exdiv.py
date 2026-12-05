"""除權息／分割減資資料抓取（證交所 TWT49U、減資恢復買賣 TWTAUU、櫃買除權息）。
以「月」為單位抓取並存成 gzip JSON（data/raw/exdiv/YYYYMM.<src>.json.gz），已抓過的跳過；連續被封鎖就停止。"""
from __future__ import annotations
import calendar, gzip, json, os, sys, time, urllib.error, urllib.request
from datetime import date

UA = {"User-Agent": "Mozilla/5.0 (compatible; market-data-fetcher/1.0)"}
GAP = {"twse": 3.0, "tpex": 1.5}
SRC = {
    "twse_x": ("twse", "https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={s}&endDate={e}&response=json"),
    "twse_r": ("twse", "https://www.twse.com.tw/rwd/zh/reducation/TWTAUU?startDate={s}&endDate={e}&response=json"),
    "tpex_x": ("tpex", "https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={sl}&endDate={el}&id=&response=json"),
}


def months(a: date, b: date):
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def main(start: str, end: str, cache: str = "data/raw/exdiv", budget_min: float = 300, srcs: str = "twse_x,twse_r,tpex_x"):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    os.makedirs(cache, exist_ok=True)
    t0, last, blocked = time.time(), {}, 0
    st = {"ok": 0, "cached": 0, "errors": 0, "rows": 0, "stopped": None}
    for y, m in months(a, b):
        d1, d2 = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
        for k in srcs.split(","):
            p = f"{cache}/{y}{m:02d}.{k}.json.gz"
            if os.path.exists(p):
                st["cached"] += 1
                continue
            if time.time() - t0 > budget_min * 60:
                st["stopped"] = f"預算用完，停在 {y}-{m:02d} {k}"
                print(json.dumps(st, ensure_ascii=False)); return
            host, tpl = SRC[k]
            wait = GAP[host] - (time.time() - last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            url = tpl.format(s=f"{y}{m:02d}01", e=f"{y}{m:02d}{d2.day:02d}", sl=f"{y}%2F{m:02d}%2F01", el=f"{y}%2F{m:02d}%2F{d2.day:02d}")
            last[host] = time.time()
            try:
                j = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read().decode("utf-8", "replace"))
                blocked = 0
            except (urllib.error.URLError, OSError, ValueError) as e:
                blocked += 1; st["errors"] += 1
                print(f"[ERR] {y}-{m:02d} {k} {type(e).__name__}")
                if blocked >= 3:
                    st["stopped"] = f"連續 {blocked} 次失敗，疑似被封鎖，停止"
                    print(json.dumps(st, ensure_ascii=False)); return
                continue
            tb = (j.get("tables") or [None])[0] if isinstance(j, dict) else None
            src = tb if isinstance(tb, dict) else j
            rows = src.get("data") or []
            if j.get("stat") not in ("OK", "ok") and rows == []:
                rows = []                                   # 該月無資料（stat 非 OK）也存空檔，避免重抓
            with gzip.open(p, "wt", encoding="utf-8") as fh:
                json.dump({"month": f"{y}-{m:02d}", "src": k, "fields": src.get("fields"), "rows": rows}, fh, ensure_ascii=False)
            st["ok"] += 1; st["rows"] += len(rows)
    print(json.dumps(st, ensure_ascii=False))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True); ap.add_argument("--end", required=True)
    ap.add_argument("--cache", default="data/raw/exdiv"); ap.add_argument("--budget-min", type=float, default=300)
    ap.add_argument("--srcs", default="twse_x,twse_r,tpex_x")
    a = ap.parse_args()
    main(a.start, a.end, a.cache, a.budget_min, a.srcs)
