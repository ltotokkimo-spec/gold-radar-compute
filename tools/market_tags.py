"""收盤後的兩個顯示用參考檔（公開資料；只是位置／參考，不是買賣規則）：
  python tools/market_tags.py --raw data/raw --out app
  1) app/index-position.json：加權指數距月線、季線、半年線、年線、60 日前高多遠；收盤在某一條下方 1.5% 內列入 near（LINE 用）
     回測（2000～2026，私人庫 docs/flow-and-index-study.md）：從下方接近這些位置，之後並沒有穩定被壓回 → 只顯示位置，不做預測。
  2) app/flow-tags.json：近 5 日「外資賣超、投信買超」（各占 5 日成交值 0.5% 以上）的一般股票
     回測（2018～2026）：之後 20 日中位數約贏一般股票 0.6%、勝率約 53%，兩段一致但幅度小。"""
import argparse, gzip, json, os, glob, time, urllib.request
from datetime import datetime, timezone, timedelta

UA = "Mozilla/5.0 (compatible; gold-radar-model/1.0)"
NOTE_INDEX = "均線與前高在回測上不是可靠的壓力（2000～2026 從下方接近後沒有穩定被壓回），只是位置參考，不是預測。"
NOTE_FLOW = "外資賣、投信買（近 5 日）：歷史上（2018～2026）之後 20 個交易日中位數約贏一般股票 0.6%、勝率約 53%，幅度小，只是參考，不是買賣規則。"


def twii():
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/%5ETWII?period1={int(time.time()) - 86400 * 800}&period2={int(time.time()) + 86400}&interval=1d"
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
                res = json.loads(r.read().decode())["chart"]["result"][0]
            q = res["indicators"]["quote"][0]["close"]
            tz = timezone(timedelta(hours=8))
            return [(datetime.fromtimestamp(t, tz).strftime("%Y%m%d"), c) for t, c in zip(res["timestamp"], q) if c]
        except Exception as e:
            err = e; time.sleep(5 + 5 * i)
    raise err


def twse_recent():
    """證交所每日市場成交資訊（本月＋上月）的加權指數收盤，補 Yahoo 還沒進來的日子"""
    out = {}
    t = datetime.now(timezone.utc) + timedelta(hours=8)
    for m in (t.replace(day=1) - timedelta(days=1), t):
        try:
            u = f"https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={m.strftime('%Y%m')}01&response=json"
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                j = json.loads(r.read().decode())
            F = j.get("fields") or []; i = next(k for k, f in enumerate(F) if "加權" in f)
            for row in j.get("data") or []:
                y, mm, dd = str(row[0]).split("/"); out[f"{int(y) + 1911}{int(mm):02d}{int(dd):02d}"] = float(str(row[i]).replace(",", ""))
        except Exception as e:
            print("TWSE 指數補資料失敗", type(e).__name__, e)
    return out


# 壓回機率（2013–2026 回測，私人庫 tools/index_resistance_study.py；從下方接近到 1.5% 內、前 10 日都在下方）
# down5＝之後 5 個交易日收低的比例；brk＝5 日內站上該價位 1% 以上的比例；base＝所有交易日 5 日收低的比例（42%）。
PULLBACK = {"月線": (39, 0.38, 0.38), "季線": (28, 0.43, 0.29), "半年線": (21, 0.57, 0.19),
            "年線": (5, 0.40, 0.40), "60日前高": (65, 0.49, 0.08)}
PULLBACK_BASE = 0.42


def index_position(out):
    rows = twii(); last = rows[-1][0]
    rows += sorted((d, v) for d, v in twse_recent().items() if d > last)
    d, c = rows[-1][0], [x[1] for x in rows]
    if len(c) < 240: raise RuntimeError("資料不足")
    def ma(n): return sum(c[-n:]) / n
    lv = [("月線", ma(20)), ("季線", ma(60)), ("半年線", ma(120)), ("年線", ma(240)), ("60日前高", max(c[-61:-1]))]
    close = c[-1]; levels = []; near = []
    for name, v in lv:
        gap = close / v - 1
        levels.append(dict(name=name, value=round(v, 2), gap=round(gap, 4)))
        if -0.015 <= gap < 0: near.append(name)
    def g(x): return f"{x['name']} {x['gap'] * 100:+.1f}%"
    text = f"大盤收盤 {close:,.0f}：距 " + "、".join(g(x) for x in levels) + "。"
    pb = []
    if near:
        text += f"目前在{'、'.join(near)}下方 1.5% 內。"
        for nm in near:
            n, dn, brk = PULLBACK[nm]
            pb.append(dict(name=nm, n=n, down5=dn, base=PULLBACK_BASE, breakout=brk))
            cmp = "略高於平常" if dn > PULLBACK_BASE + 0.05 else ("略低於平常" if dn < PULLBACK_BASE - 0.05 else "和平常差不多")
            text += (f"歷史上（2013 年起 {n} 次）碰到{nm}後 5 天收低的機率 {dn:.0%}，平常是 {PULLBACK_BASE:.0%}，{cmp}"
                     f"；5 天內站上去的 {brk:.0%}。")
        text += "這是過去的比例，回測沒有通過（2000–2012 與 2013–2026 結果不一致），只當參考，不是預測。"
    json.dump(dict(version=1, asOf=d, close=round(close, 2), levels=levels, near=near, pullback=pb, text=text, note=NOTE_INDEX,
                   updated=(datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")),
              open(os.path.join(out, "index-position.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(text)


def flow_tags(raw, out):
    days = []
    for f in sorted(glob.glob(os.path.join(raw, "20*", "*.twse_q.json.gz")))[-15:]:
        try:
            if not json.load(gzip.open(f, "rt", encoding="utf-8")).get("holiday"): days.append(os.path.basename(f)[:8])
        except Exception: pass
    days = [d for d in days if all(os.path.exists(os.path.join(raw, d[:4], f"{d}.{k}.json.gz")) for k in ("twse_f", "tpex_f"))][-5:]
    acc, name, val_today = {}, {}, {}
    for d in days:
        for mk in ("twse", "tpex"):
            q = json.load(gzip.open(os.path.join(raw, d[:4], f"{d}.{mk}_q.json.gz"), "rt", encoding="utf-8")).get("rows") or []
            fr = {r["code"]: r for r in json.load(gzip.open(os.path.join(raw, d[:4], f"{d}.{mk}_f.json.gz"), "rt", encoding="utf-8")).get("rows") or []}
            for r in q:
                c = r["code"]
                if not (len(c) == 4 and c.isdigit() and c[0] != "0") or not r.get("close"): continue
                f = fr.get(c, {}); a = acc.setdefault(c, [0.0, 0.0, 0.0])
                a[0] += (f.get("foreign") or 0) * r["close"]; a[1] += (f.get("trust") or 0) * r["close"]; a[2] += r.get("value") or 0
                name[c] = r.get("name", ""); 
                if d == days[-1]: val_today[c] = r.get("value") or 0
    tags = {}
    for c, (fa, ta, v) in acc.items():
        if v <= 0 or val_today.get(c, 0) < 5e7: continue
        f5, t5 = fa / v, ta / v
        if f5 < -0.005 and t5 > 0.005:
            tags[c] = dict(name=name[c], tag="外資賣投信買", f5=round(f5, 4), t5=round(t5, 4),
                           label=f"外資賣、投信買（5日 外資 {f5 * 100:+.1f}%／投信 {t5 * 100:+.1f}% 成交值）", note=NOTE_FLOW)
    json.dump(dict(version=1, asOf=days[-1] if days else "", window=days, rule="近 5 日外資買賣超 < −0.5%、投信 > +0.5%（占 5 日成交值），當日成交值 ≥ 5,000 萬", note=NOTE_FLOW,
                   updated=(datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M"), stocks=tags),
              open(os.path.join(out, "flow-tags.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("flow-tags", days[-1:] , len(tags))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default="data/raw"); ap.add_argument("--out", default="app"); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True); bad = 0
    for fn in (lambda: index_position(a.out), lambda: flow_tags(a.raw, a.out)):
        try: fn()
        except Exception as e: print("ERR", type(e).__name__, e); bad += 1
    raise SystemExit(0)


if __name__ == "__main__":
    main()
