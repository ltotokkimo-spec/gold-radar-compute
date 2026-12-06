"""公開資訊觀測站「每日重大訊息」(t05st02) 抓取：每個日曆日一次（涵蓋前一日 17:30 到當日），全部公司。
存成 data/raw/news/YYYYMMDD.json.gz，列＝[發言日期(民國), 時間, 代號, 名稱, 主旨]；已抓過的跳過；連續失敗就停止。"""
from __future__ import annotations
import gzip, json, os, time, urllib.error, urllib.request
from datetime import date, timedelta

H = {"User-Agent": "Mozilla/5.0 (compatible; market-data-fetcher/1.0)", "Content-Type": "application/json"}
URL = "https://mops.twse.com.tw/mops/api/t05st02"


def fetch_day(d: date):
    body = json.dumps(dict(year=str(d.year - 1911), month=f"{d.month:02d}", day=f"{d.day:02d}", marketKind="sii")).encode()
    j = json.loads(urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=H), timeout=60).read())
    if j.get("code") != 200 or not j.get("result"):
        return []
    seen, rows = set(), []
    for x in j["result"].get("data") or []:
        r = [x[0], x[1], x[2], x[3], x[4]]
        k = tuple(r)
        if k not in seen:
            seen.add(k); rows.append(r)
    return rows


def main(start: str, end: str, cache="data/raw/news", budget_min=300.0, gap=1.5):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    os.makedirs(cache, exist_ok=True)
    t0, last, bad = time.time(), 0.0, 0
    st = {"ok": 0, "cached": 0, "errors": 0, "rows": 0, "stopped": None}
    d = a
    while d <= b:
        p = f"{cache}/{d:%Y%m%d}.json.gz"
        if os.path.exists(p):
            st["cached"] += 1; d += timedelta(days=1); continue
        if time.time() - t0 > budget_min * 60:
            st["stopped"] = f"預算用完，停在 {d}"; print(json.dumps(st, ensure_ascii=False)); return
        w = gap - (time.time() - last)
        if w > 0: time.sleep(w)
        last = time.time()
        try:
            rows = fetch_day(d); bad = 0
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            bad += 1; st["errors"] += 1; print(f"[ERR] {d} {type(e).__name__}")
            if bad >= 3: st["stopped"] = "連續失敗，疑似被封鎖"; print(json.dumps(st, ensure_ascii=False)); return
            continue
        with gzip.open(p, "wt", encoding="utf-8") as fh:
            json.dump({"d": f"{d:%Y%m%d}", "rows": rows}, fh, ensure_ascii=False)
        st["ok"] += 1; st["rows"] += len(rows); d += timedelta(days=1)
    print(json.dumps(st, ensure_ascii=False))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--start", required=True); ap.add_argument("--end", required=True)
    ap.add_argument("--cache", default="data/raw/news"); ap.add_argument("--budget-min", type=float, default=300)
    a = ap.parse_args(); main(a.start, a.end, a.cache, a.budget_min)
