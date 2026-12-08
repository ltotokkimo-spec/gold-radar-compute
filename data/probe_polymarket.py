"""探測 Polymarket 公開 API：有哪些與台股／大盤相關的盤、歷史價格能回溯多久。只印出摘要，不存檔。"""
import json, sys, time, urllib.request, urllib.parse
UA = {"User-Agent": "Mozilla/5.0"}
def get(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read())
G = "https://gamma-api.polymarket.com"
for kw in ["Taiwan", "Fed rate", "recession", "Nasdaq", "S&P 500", "tariff", "TSMC", "Nvidia", "semiconductor"]:
    for closed in ("false", "true"):
        try:
            r = get(f"{G}/public-search?{urllib.parse.urlencode(dict(q=kw, limit_per_type=8, events_status='active' if closed=='false' else 'closed'))}")
            ev = r.get("events", [])
            print(f"## {kw} closed={closed}: {len(ev)} events")
            for e in ev[:4]:
                print("  -", e.get("title"), "| start", (e.get("startDate") or "")[:10], "| end", (e.get("endDate") or "")[:10], "| vol", round(float(e.get("volume") or 0)))
        except Exception as ex:
            print("ERR", kw, closed, repr(ex)[:120])
        time.sleep(0.5)
# 歷史價格：挑一個已結束的 Fed 盤試抓
try:
    r = get(f"{G}/public-search?{urllib.parse.urlencode(dict(q='Fed decision', limit_per_type=5, events_status='closed'))}")
    for e in r.get("events", [])[:2]:
        for m in (e.get("markets") or [])[:1]:
            tok = json.loads(m.get("clobTokenIds") or "[]")
            if tok:
                h = get(f"https://clob.polymarket.com/prices-history?market={tok[0]}&interval=max&fidelity=1440")
                hh = h.get("history", [])
                print("HIST", e.get("title"), "| points", len(hh), "| first", hh[0] if hh else None, "| last", hh[-1] if hh else None)
except Exception as ex:
    print("HIST ERR", repr(ex)[:200])
