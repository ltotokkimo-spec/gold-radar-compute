"""歷史回補（通用公開資料）：上市櫃每日「當日沖銷交易」個股統計（當沖成交股數、買進／賣出金額）。
python -m data.fetch_daytrade_hist --start 2016-01-01 --end 2016-12-31 --out out/dt
python -m data.fetch_daytrade_hist --probe 2026-12-04   # 探測網址與欄位
輸出：dt_YYYY.parquet（date, code, dt_shares, dt_buy, dt_sell）。
安全設計同 fetch_extra_hist：證交所 3 秒、櫃買 1.5 秒最小間隔；連續 6 次失敗就停止，已抓的先存。"""
from __future__ import annotations
import argparse, json, os, re
from datetime import datetime
import pandas as pd
from data.fetch_daily import num, weekdays
from data.fetch_extra_hist import get

def twse_url(d): return f"https://www.twse.com.tw/rwd/zh/dayTrading/TWTB4U?date={d:%Y%m%d}&selectType=All&response=json"
def tpex_urls(d):
    q = f"{d:%Y}%2F{d:%m}%2F{d:%d}"; roc = f"{d.year - 1911}%2F{d:%m}%2F{d:%d}"
    return [f"https://www.tpex.org.tw/www/zh-tw/intraday/stat?type=Daily&date={q}&id=&response=json",
            f"https://www.tpex.org.tw/www/zh-tw/intraday/stat?type=daily&date={q}&response=json",
            f"https://www.tpex.org.tw/web/stock/trading/intraday_stat/intraday_trading_stat_result.php?l=zh-tw&d={roc}",
            f"https://www.tpex.org.tw/web/stock/trading/intraday_stat/intraday_trading_stat_result.php?l=zh-tw&o=json&d={roc}&s=0,asc",
            f"https://www.tpex.org.tw/www/zh-tw/intraday/stat?date={q}&id=&response=json"]

def tables(j):
    if not j: return []
    out = []
    if j.get("fields"): out.append((j["fields"], j.get("data") or []))
    for t in j.get("tables") or []:
        if t and t.get("fields"): out.append((t["fields"], t.get("data") or []))
    if j.get("aaData"): out.append((["?"] * len(j["aaData"][0]), j["aaData"]))
    return out

def parse(j):
    """找含「代號」與「沖」「股數」欄位的表；回傳 {code: dict}"""
    res = {}
    for f, data in tables(j):
        fs = [str(x) for x in f]
        ic = next((i for i, x in enumerate(fs) if "代號" in x), None)
        ish = next((i for i, x in enumerate(fs) if "股數" in x), None)
        ib = next((i for i, x in enumerate(fs) if "買進" in x and "金額" in x), None)
        isl = next((i for i, x in enumerate(fs) if "賣出" in x and "金額" in x), None)
        if ic is None or ish is None: continue
        for r in data:
            c = str(r[ic]).strip()
            if not re.fullmatch(r"[0-9A-Z]{4,6}", c): continue
            res[c] = dict(dt_shares=num(r[ish]), dt_buy=num(r[ib]) if ib is not None else None, dt_sell=num(r[isl]) if isl is not None else None)
    return res

TPEX_OK = [None]
def day(d):
    out = parse(get("twse", twse_url(d)))
    for i, u in enumerate(tpex_urls(d)):
        if TPEX_OK[0] is not None and i != TPEX_OK[0]: continue
        p = parse(get("tpex", u))
        if p: TPEX_OK[0] = i; out.update(p); break
    return out

def probe(ds):
    d = datetime.strptime(ds, "%Y-%m-%d").date()
    for nm, host, u in [("twse", "twse", twse_url(d))] + [(f"tpex{i}", "tpex", u) for i, u in enumerate(tpex_urls(d))]:
        j = get(host, u)
        print("==", nm, u)
        if not j: print("  無回應／非 JSON"); continue
        print("  keys:", list(j.keys())[:12], "stat:", str(j.get("stat"))[:80])
        for f, data in tables(j): print("  fields:", f, "| 列數:", len(data), "| 首列:", (data[:1] or [""])[0])
        p = parse(j); print("  解析出", len(p), "檔", list(p.items())[:2])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start"); ap.add_argument("--end"); ap.add_argument("--out", default="out/dt"); ap.add_argument("--max-days", type=int, default=0); ap.add_argument("--probe")
    a = ap.parse_args()
    if a.probe: return probe(a.probe)
    os.makedirs(a.out, exist_ok=True)
    s, e = datetime.strptime(a.start, "%Y-%m-%d").date(), datetime.strptime(a.end, "%Y-%m-%d").date()
    recs = []; n = 0
    try:
        for d in weekdays(s, e):
            if a.max_days and n >= a.max_days: break
            st = day(d)
            if st:
                n += 1
                for c, kv in st.items(): recs.append(dict(date=d.isoformat(), code=c, **kv))
                if n % 20 == 0: print(f"{d} 已完成 {n} 個交易日、{len(recs)} 列", flush=True)
    finally:
        if recs: pd.DataFrame(recs).astype({"date": "string", "code": "string"}).to_parquet(f"{a.out}/dt_{s.year}.parquet", index=False)
        print(f"完成：{n} 個交易日、{len(recs)} 列；櫃買網址序號 {TPEX_OK[0]}")

if __name__ == "__main__":
    main()
