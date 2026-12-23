"""新聞即時掃描（每 30 分鐘；只用 Google News RSS 標題，不存內文）。
python -m data.news_scan --groups groups.json --watch watch.json --state state/ --out alerts.json
- groups：[[key, 查詢, 顯示名], ...]；watch：個股清單（可無）。log 只印總數，不印任何關鍵字或標題。
- 爆量＝本次新出現的標題數遠高於過去 7 天同類平均；再看負面詞比例決定等級。"""
import argparse, json, os, re, time, hashlib, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
try: from data.name_news import COMMON, about, bare, longer_names
except ImportError: from name_news import COMMON, about, bare, longer_names
UA = "Mozilla/5.0 (compatible; news-scan/1.0)"
NEG = ["暴跌", "重挫", "崩", "跌停", "大跌", "下修", "衰退", "禁令", "制裁", "管制", "調查", "起訴", "搜索", "停工", "停產", "火災", "爆炸", "地震", "違約", "裁員", "掏空",
       "下市", "處分", "罰", "砍單", "警告", "利空", "虧損", "危機", "戰爭", "封鎖", "斷供", "延後", "取消", "暫停", "示警", "恐慌", "賣壓",
       "crash", "plunge", "tumble", "ban", "sanction", "probe", "lawsuit", "recall", "halt", "cut", "downgrade", "warning", "war", "tariff"]
STRONG = ["跌停", "停工", "停產", "火災", "爆炸", "違約", "掏空", "下市", "起訴", "搜索", "斷供", "禁令", "制裁", "處分", "暴跌", "崩"]
def fetch(q):
    u = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:1d", safe="") + "&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=30) as r: x = r.read().decode("utf-8", "replace")
            out = []
            for it in re.findall(r"<item>(.*?)</item>", x, re.S):
                t = re.search(r"<title>(.*?)</title>", it, re.S); l = re.search(r"<link>(.*?)</link>", it, re.S); d = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S)
                if not t: continue
                title = re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1)).replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").strip()
                try: pub = parsedate_to_datetime(d.group(1)) if d else None
                except Exception: pub = None
                out.append((title, (l.group(1) if l else title).strip(), pub))
            return out
        except Exception: time.sleep(3 * (i + 1))
    return None
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--groups", required=True); ap.add_argument("--watch", default=""); ap.add_argument("--state", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(); os.makedirs(a.state, exist_ok=True); now = datetime.now(timezone.utc)
    G = [dict(key=k, q=q, label=lb, stock=False, kind="topic") for k, q, lb in json.load(open(a.groups, encoding="utf-8"))]
    NAMES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "stock_names.json"), encoding="utf-8"))   # 全部上市櫃股名（分辨長榮／長榮航）
    if a.watch and os.path.exists(a.watch):
        W = json.load(open(a.watch, encoding="utf-8"))
        for kind, lst in (("hold", W.get("stocks", [])), ("cand", W.get("candidates", []))):
            for s in lst:
                if any(g["key"] == "s_" + s["code"] for g in G): continue
                G.append(dict(key="s_" + s["code"], q=f'"{s["name"]}"', label=s["name"], stock=True, kind=kind, code=s["code"], longer=longer_names(s["name"], NAMES)))
    sp = os.path.join(a.state, "scan_state.json")
    S = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {"seen": {}, "hist": {}, "last_alert": {}, "first_run": now.isoformat()}
    warm = (now - datetime.fromisoformat(S.get("first_run", now.isoformat()))) < timedelta(hours=36)
    alerts, tot_new, ok = [], 0, 0
    tp = os.path.join(a.state, "stock_titles.json")      # 個股近 48 小時標題（只存標題與時間，供晨報 LLM 判讀）
    TT = json.load(open(tp, encoding="utf-8")) if os.path.exists(tp) else {}
    for g in G:
        items = fetch(g["q"]); time.sleep(1.2)
        if items is None: continue
        if g["stock"]:
            if bare(g["label"]) in COMMON:                  # 股名是常用詞：多查一次加股市字眼的，免得名額被無關新聞占滿
                more = fetch(g["q"] + f' ({g["code"]} OR 股價 OR 營收 OR 法說 OR 台股)'); time.sleep(1.2)
                have = {l for _, l, _ in items}; items += [x for x in more or [] if x[1] not in have]
            items = [x for x in items if about(x[0], g["label"], g["code"], g["longer"])]      # 同名但無關的不算
        ok += 1; seen = set(S["seen"].get(g["key"], []))
        fresh = [(t, l) for t, l, p in items if hashlib.md5(l.encode()).hexdigest()[:12] not in seen and (p is None or now - p < timedelta(minutes=90))]
        S["seen"][g["key"]] = (list(seen) + [hashlib.md5(l.encode()).hexdigest()[:12] for _, l, _ in items])[-600:]
        n = len(fresh); tot_new += n
        if g["stock"]:
            old = {t: ts for t, ts in TT.get(g["key"], []) if about(t, g["label"], g["code"], g["longer"])}
            for t, _, p in items:
                if p is not None and now - p < timedelta(hours=48): old.setdefault(t, p.strftime("%Y-%m-%dT%H:%MZ"))
            TT[g["key"]] = sorted(([t, ts] for t, ts in old.items() if now - datetime.strptime(ts, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) < timedelta(hours=48)), key=lambda x: x[1], reverse=True)[:20]
        first = g["key"] not in S["hist"]                    # 第一次看到這個主題：只建立已讀清單，不發警示
        h = [x for x in S["hist"].get(g["key"], []) if now - datetime.fromisoformat(x[0]) < timedelta(days=7)]
        base = (sum(x[1] for x in h) / len(h)) if h else 0.0
        h.append([now.isoformat(), n]); S["hist"][g["key"]] = h
        if n == 0 or first: continue
        neg = [t for t, _ in fresh if any(w.lower() in t.lower() for w in NEG)]; strong = [t for t, _ in fresh if any(w in t for w in STRONG)]
        burst = (not warm) and len(h) >= 20 and n >= max(6, 4 * base + 2)
        level = 0
        if g["stock"]:
            if len(strong) >= 2 or (len(strong) >= 1 and n >= 3): level = 3
            elif len(neg) >= 2: level = 2
        else:
            if burst and len(neg) / n >= 0.5 and n >= 8: level = 3
            elif burst and len(neg) / n >= 0.3: level = 2
        last = S["last_alert"].get(g["key"])
        if level and last and now - datetime.fromisoformat(last) < timedelta(hours=6): level = 0      # 同一主題 6 小時內不重複
        if level:
            S["last_alert"][g["key"]] = now.isoformat()
            top = (strong or neg or [t for t, _ in fresh])[:2]
            alerts.append(dict(level=level, key=g["key"], label=g["label"], stock=g["stock"], kind=g["kind"], n=n, base=round(base, 1), neg=len(neg), titles=top))
    json.dump(S, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
    keys = {g["key"] for g in G if g["stock"]}; json.dump({k: v for k, v in TT.items() if k in keys}, open(tp, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(dict(made_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"), warmup=warm, groups_ok=ok, alerts=alerts), open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"groups_ok={ok}/{len(G)} new={tot_new} alerts={len(alerts)} warmup={warm}")
if __name__ == "__main__":
    main()
