"""探測 Polymarket 公開 API：找出 410 是哪個網址，以及可用的替代網址（只印摘要）。"""
import json, urllib.parse, urllib.request
UA = {"User-Agent": "Mozilla/5.0"}
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40); b = r.read()
        print("OK", r.status, u[:120], len(b)); return json.loads(b)
    except Exception as e:
        print("ERR", u[:120], repr(e)[:120]); return None
G, C = "https://gamma-api.polymarket.com", "https://clob.polymarket.com"
r = get(f"{G}/public-search?" + urllib.parse.urlencode(dict(q="Will China invade Taiwan by June 30, 2027?", limit_per_type=10, events_status="active")))
ev = (r or {}).get("events", [])
print("events", [(e.get("title"), e.get("slug"), e.get("closed")) for e in ev][:5])
if ev:
    m = ev[0]["markets"][0]; print("market keys", sorted(m)[:60]); tok = json.loads(m["clobTokenIds"]); cid = m.get("conditionId"); mid = m.get("id")
    print("token", tok[0][:20], "cond", cid, "id", mid)
    for u in [f"{C}/prices-history?market={tok[0]}&interval=max&fidelity=1440",
              f"{C}/prices-history?market={tok[0]}&interval=1m&fidelity=1440",
              f"{C}/prices-history?market={tok[0]}&startTs=1760000000&fidelity=1440",
              f"{C}/prices-history?market={tok[0]}&interval=max",
              f"{C}/price?token_id={tok[0]}&side=buy",
              f"{C}/midpoint?token_id={tok[0]}",
              f"https://data-api.polymarket.com/prices-history?market={tok[0]}&interval=max&fidelity=1440",
              f"{G}/markets/{mid}",
              f"{G}/prices-history?market={tok[0]}&interval=max&fidelity=1440"]:
        j = get(u)
        if j is not None: print("  ->", json.dumps(j)[:200])
