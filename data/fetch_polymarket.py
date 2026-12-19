"""Polymarket 預測市場機率歷史（公開 API、免金鑰）。固定追蹤清單（試驗 42 事前登記，不事後增減）。
python data/fetch_polymarket.py --out out/poly   → out/poly/polymarket.csv（date, series, p）；每日一點（UTC 日期）。"""
import argparse, json, os, time, urllib.parse, urllib.request
from datetime import datetime, timezone
UA = {"User-Agent": "Mozilla/5.0"}
G, C = "https://gamma-api.polymarket.com", "https://clob.polymarket.com"
SERIES = {  # 代號: 事件標題（取該事件第一個盤的「Yes」）
    "us_recession_2026": "US recession by end of 2026?",
    "tw_clash_2027": "China x Taiwan military clash before 2027?",
    "tw_invade_jun2027": "Will China invade Taiwan by June 30, 2027?",
    "fed_hike_2026": "Another Fed rate hike in 2026?",
}
def get(u):
    for i in range(3):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read())
        except Exception:
            if i == 2: raise
            time.sleep(2)
def find_events(title):
    """先用 public-search；舊網址失效（410）時改列出進行中事件逐頁比對標題。"""
    try:
        r = get(f"{G}/public-search?{urllib.parse.urlencode(dict(q=title, limit_per_type=10, events_status='active'))}")
        return r.get("events", [])
    except Exception as ex:
        print("public-search 失敗，改用 /events 列表", repr(ex)[:80])
    out = []
    for off in range(0, 5000, 500):
        page = get(f"{G}/events?{urllib.parse.urlencode(dict(closed='false', limit=500, offset=off))}")
        if not page: break
        out += [e for e in page if (e.get("title") or "").strip().lower() == title.lower()]
        if out or len(page) < 500: break
    return out
def main(out):
    os.makedirs(out, exist_ok=True); rows = []
    for key, title in SERIES.items():
        try:
            ev = [e for e in find_events(title) if (e.get("title") or "").strip().lower() == title.lower()]
            if not ev: print("找不到", key); continue
            m = ev[0]["markets"][0]; tok = json.loads(m["clobTokenIds"]); outs = json.loads(m.get("outcomes") or '["Yes","No"]')
            t = tok[outs.index("Yes")] if "Yes" in outs else tok[0]
            try:
                h = get(f"{C}/prices-history?market={t}&interval=max&fidelity=1440").get("history", [])
            except Exception as ex:  # 2026-12 起歷史網址回 410：改記當下中間價（每天一點，接在舊檔後面）
                mid = float(get(f"{C}/midpoint?token_id={t}")["mid"])
                h = [dict(t=int(time.time()), p=mid)]; print(key, "歷史網址失效，改用目前中間價", mid)
            for x in h: rows.append((datetime.fromtimestamp(x["t"], timezone.utc).strftime("%Y-%m-%d"), key, float(x["p"])))
            print(key, len(h), "點", h[0] if h else None, h[-1] if h else None)
        except Exception as ex:
            print("ERR", key, repr(ex)[:150])
        time.sleep(0.5)
    import csv, sys
    if not rows:
        print("共 0 列：不覆蓋舊檔"); sys.exit(1)
    d = {}
    if PREV and os.path.exists(PREV):  # 先放舊檔，再用新抓的覆蓋同日同項
        for r in csv.DictReader(open(PREV)): d[(r["date"], r["series"])] = float(r["p"])
    for dt, k, p in rows: d[(dt, k)] = p           # 同日取最後一筆
    with open(os.path.join(out, "polymarket.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "series", "p"])
        for (dt, k), p in sorted(d.items()): w.writerow([dt, k, p])
    print("共", len(d), "列")
PREV = None
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="out/poly"); ap.add_argument("--prev")
    a = ap.parse_args(); PREV = a.prev; main(a.out)
