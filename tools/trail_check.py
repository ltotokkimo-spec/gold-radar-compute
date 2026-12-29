"""新買入持股的盤中移動停損檢查（私人資料只讀不印；README §70 於私人庫）。
輸入：私人庫 state/holdings_watch/trail.json（items: code、name、mkt tse/otc、since、cost、active、fired）。
停損價 = max(成本×(1−fixed)，加入後最高價×(1−pct))；加入後最高價 = 加入日之後各日最高價（日資料）與今天盤中最高價的最大值，加入當天以成本為起點。
另查 stops（固定停損價：code、name、mkt、price、label、fired）：現價 < price 就觸發；above=true 則是現價 >= price 觸發（賣點）；每條只通知一次。
現價 ≤ 停損價 → 在 state/line-notify.json 的 pending 加一則 {urgent:true,text}（由 Claude 的 LINE 排程立刻發出），並標記 fired。
為避免私人資料外洩，只印筆數，不印代號／價格。用法：python tools/trail_check.py --trail T.json --line L.json --raw data/raw [--mock mock.json]"""
import argparse, glob, gzip, json, os, sys, time
def num(x):
    try: return float(str(x).split("_")[0])
    except Exception: return None
def first_pos(x):
    for t in str(x or "").split("_"):
        try:
            v = float(t)
            if v > 0: return v
        except Exception: pass
    return None
def quote(m):
    z = num(m.get("z")); z = z if z and z > 0 else (first_pos(m.get("b")) or first_pos(m.get("a")))
    h = num(m.get("h")); return z, (h if h and h > 0 else z)
def fetch(items):
    import requests
    s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
    try: s.get("https://mis.twse.com.tw/stock/index.jsp", timeout=15)
    except Exception: pass
    keys = [f"{i['mkt']}_{i['code']}.tw" for i in items]; out = {}
    for k in range(0, len(keys), 50):
        for _ in range(3):
            try:
                r = s.get("https://mis.twse.com.tw/stock/api/getStockInfo.jsp", params={"ex_ch": "|".join(keys[k:k + 50]), "json": "1", "delay": "0", "_": int(time.time() * 1000)}, timeout=20)
                for m in r.json().get("msgArray", []): out[m["c"]] = m
                break
            except Exception: time.sleep(2)
    return out
def parse_backup(j, now=None):
    """Yahoo 分鐘線 → 和證交所相同的欄位；不是今天、或盤中（13:30 前）最後成交已超過 40 分鐘就不用"""
    now = now or time.time(); m = j["chart"]["result"][0]["meta"]; px, t = m.get("regularMarketPrice"), m.get("regularMarketTime")
    day = lambda x: time.strftime("%Y%m%d", time.gmtime(x + 8 * 3600)); hm = time.strftime("%H%M", time.gmtime((t or 0) + 8 * 3600))
    if not px or not t or day(t) != day(now) or (now - t > 2400 and hm < "1325"): return None
    return dict(z=px, h=m.get("regularMarketDayHigh") or px, backup=hm[:2] + ":" + hm[2:])
def fetch_backup(items):
    """證交所沒回應時的備用報價（約慢 20 分鐘）"""
    import requests
    out = {}
    for i in items:
        for host in ("query1", "query2"):
            try:
                r = requests.get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{i['code']}.{'TWO' if i['mkt'] == 'otc' else 'TW'}", params={"interval": "1m", "range": "1d"}, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
                m = parse_backup(r.json())
                if m: out[i["code"]] = m; break
            except Exception: pass
    return out
def day_highs(raw, code, since):
    out = []
    for f in sorted(glob.glob(os.path.join(raw, "20*", "*.twse_q.json.gz"))):
        d = os.path.basename(f)[:8]
        if d <= since.replace("-", ""): continue
        for mk in ("twse", "tpex"):
            try: j = json.load(gzip.open(os.path.join(raw, d[:4], f"{d}.{mk}_q.json.gz"), "rt", encoding="utf-8"))
            except Exception: continue
            r = [x for x in j.get("rows") or [] if x["code"] == code and x.get("high")]
            if r: out.append(float(r[0]["high"])); break
    return out
def slow(m): return f"（備用報價，成交時間 {m['backup']}，可能較慢，請先看券商現價）" if m.get("backup") else ""
def main():
    a = argparse.ArgumentParser(); a.add_argument("--trail"); a.add_argument("--line"); a.add_argument("--raw"); a.add_argument("--mock")
    a = a.parse_args()
    if not os.path.exists(a.trail): print("無追蹤清單"); return 0
    T = json.load(open(a.trail, encoding="utf-8")); pct, fixed = T.get("pct", .12), T.get("fixed", .08)
    live = [i for i in T.get("items", []) if i.get("active", True) and not i.get("fired")]
    fix = [i for i in T.get("stops", []) if not i.get("fired")]; want = list({i["code"]: i for i in live + fix}.values())
    if not want: print("無追蹤中的持股"); return 0
    q = json.load(open(a.mock)) if a.mock else fetch(want); hit = 0
    lack = [i for i in want if not (q.get(i["code"]) and quote(q[i["code"]])[0])]; bk = {} if a.mock or not lack else fetch_backup(lack); q.update(bk); miss = sum(1 for i in want if not (q.get(i["code"]) and quote(q[i["code"]])[0])); N = json.load(open(a.line, encoding="utf-8"))
    for it in live:
        m = q.get(it["code"])
        if not m: continue
        px, hi = quote(m)
        if not px: continue
        peak = max([float(it["cost"]), px, hi or px] + day_highs(a.raw, it["code"], it["since"]))
        stop = round(max(it["cost"] * (1 - fixed), peak * (1 - pct)), 2)
        if px <= stop:
            why = "成本 −%d%%" % round(fixed * 100) if it["cost"] * (1 - fixed) >= peak * (1 - pct) else "加入後最高價 %s −%d%%" % (round(peak, 2), round(pct * 100))
            late = slow(m)
            N.setdefault("pending", []).append({"urgent": True, "text": f"【移動停損・即時】{it['name']} 現價 {px}，已跌到停損價 {stop}（{why}）{late}。只是提醒，不會自動賣出，是否賣出請自行決定；賣出後請回報價格與股數，我幫你記帳。"})
            it["last"] = dict(px=px, peak=round(peak, 2), stop=stop)
            it["fired"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 8 * 3600)); hit += 1
    for it in fix:
        m = q.get(it["code"]); px = quote(m)[0] if m else None
        if px and it.get("above"):
            if px >= it["price"]:
                N.setdefault("pending", []).append({"urgent": True, "text": f"【賣點・即時】{it['name']} 盤中現價 {px}，已漲到 {it['price']}{slow(m)}。計畫：{it['label']}。只是提醒，不會自動賣出；賣出後請更新 App「我的持股」或回報價格與股數。"})
                it["fired"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 8 * 3600)); it["px"] = px; hit += 1
        elif px and px < it["price"]:
            N.setdefault("pending", []).append({"urgent": True, "text": f"【停損・即時】{it['name']} 盤中現價 {px}，已跌破停損價 {it['price']}{slow(m)}。計畫：{it['label']}。只是提醒，不會自動賣出；賣出後請更新 App「我的持股」或回報價格與股數。"})
            it["fired"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 8 * 3600)); it["px"] = px; hit += 1
    if hit:
        json.dump(T, open(a.trail, "w", encoding="utf-8"), ensure_ascii=False, indent=1); json.dump(N, open(a.line, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("檢查", len(want) - miss, "檔，觸發", hit, "檔，取不到報價", miss, "檔，用備用報價", len(bk), "檔"); return -1 if miss else hit
if __name__ == "__main__": sys.exit(0 if main() >= 0 else 1)
