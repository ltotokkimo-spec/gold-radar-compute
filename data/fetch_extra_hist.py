"""歷史回補（通用公開資料）：上市櫃融資融券、借券賣出、本益比／股價淨值比／殖利率，以及大盤層級表（指數、漲跌家數、三大法人整體）。
python -m data.fetch_extra_hist --start 2016-01-01 --end 2016-12-31 --out out/extra
輸出：stock_YYYY.parquet（日期×代號×欄位）、market_YYYY.jsonl（每個交易日一行原樣表格）、taiex_YYYY.json（加權指數月資料）。
安全設計同 fetch_daily：證交所 3 秒、櫃買 1.5 秒最小間隔；連續 6 次失敗就停止，已抓的先存。"""
from __future__ import annotations
import argparse, json, os, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
import pandas as pd
from data.fetch_daily import is_tradable, num, weekdays

UA = "Mozilla/5.0 (compatible; gold-radar-model/1.0)"
GAP = {"twse": 3.0, "tpex": 1.5}
_last = {"twse": 0.0, "tpex": 0.0}
_fail = [0]


def get(host: str, url: str):
    w = GAP[host] - (time.time() - _last[host])
    if w > 0: time.sleep(w)
    _last[host] = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
            txt = r.read().decode("utf-8", "replace")
        _fail[0] = 0
        return json.loads(txt)
    except Exception as e:
        _fail[0] += 1
        if _fail[0] >= 6: raise SystemExit(f"連續失敗 6 次，停止：{type(e).__name__}")
        return None


def rows_of(j, first_field):
    """找出第一個 fields[0] 符合的表格（含 top-level 與 tables[] 兩種格式）"""
    if not j: return []
    cand = ([j] if j.get("fields") else []) + [t for t in (j.get("tables") or []) if t and t.get("fields")]
    for t in cand:
        if t["fields"][0] == first_field or first_field is None:
            return t.get("data") or []
    return []


def day_stock(d: date) -> dict:
    ymd, q = d.strftime("%Y%m%d"), urllib.parse.quote(d.strftime("%Y/%m/%d"), safe="")
    out: dict[str, dict] = {}
    def put(code, **kv):
        code = str(code).strip()
        if is_tradable(code): out.setdefault(code, {}).update(kv)
    j = get("twse", f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={ymd}&selectType=STOCK&response=json")
    if j and j.get("stat") == "OK":
        for r in rows_of(j, "代號"):
            if len(r) >= 15: put(r[0], mrg_buy=num(r[2]), mrg_sell=num(r[3]), mrg_bal=num(r[6]), shr_buy=num(r[8]), shr_sell=num(r[9]), shr_bal=num(r[12]), offset=num(r[14]))
    j = get("tpex", f"https://www.tpex.org.tw/www/zh-tw/margin/balance?date={q}&id=&response=json")
    for r in rows_of(j, "代號"):
        if len(r) >= 19: put(r[0], mrg_buy=num(r[3]), mrg_sell=num(r[4]), mrg_bal=num(r[6]), shr_sell=num(r[11]), shr_buy=num(r[12]), shr_bal=num(r[14]), offset=num(r[18]))
    j = get("twse", f"https://www.twse.com.tw/rwd/zh/marginTrading/TWT93U?date={ymd}&response=json")
    if j and j.get("stat") == "OK":
        for r in rows_of(j, "代號"):
            if len(r) >= 13: put(r[0], sbl_sell=num(r[9]), sbl_ret=num(r[10]), sbl_bal=num(r[12]))
    j = get("tpex", f"https://www.tpex.org.tw/www/zh-tw/margin/sbl?date={q}&id=&response=json")
    for r in rows_of(j, "股票代號"):
        if len(r) >= 13: put(r[0], sbl_sell=num(r[9]), sbl_ret=num(r[10]), sbl_bal=num(r[12]))
    j = get("twse", f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={ymd}&selectType=ALL&response=json")
    if j and j.get("stat") == "OK":
        for r in rows_of(j, "證券代號"):
            if len(r) >= 7: put(r[0], dy=num(r[3]), pe=num(r[5]), pb=num(r[6]))
    j = get("tpex", f"https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date={q}&id=&response=json")
    for r in rows_of(j, "股票代號"):
        if len(r) >= 7: put(r[0], pe=num(r[2]), dy=num(r[5]), pb=num(r[6]))
    return out


def day_market(d: date) -> dict:
    ymd, q = d.strftime("%Y%m%d"), urllib.parse.quote(d.strftime("%Y/%m/%d"), safe="")
    m = {}
    for k, host, u in (
        ("twse_ms", "twse", f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=MS&response=json"),
        ("twse_inst", "twse", f"https://www.twse.com.tw/rwd/zh/fund/BFI82U?dayDate={ymd}&type=day&response=json"),
        ("tpex_index", "tpex", f"https://www.tpex.org.tw/www/zh-tw/afterTrading/indexSummary?date={q}&response=json"),
        ("tpex_market", "tpex", f"https://www.tpex.org.tw/www/zh-tw/afterTrading/highlight?date={q}&response=json"),
        ("tpex_inst", "tpex", f"https://www.tpex.org.tw/www/zh-tw/insti/summary?type=Daily&date={q}&response=json")):
        j = get(host, u)
        if j and str(j.get("stat", "OK")).upper() == "OK":
            tabs = [t for t in ([j] if j.get("fields") else []) + (j.get("tables") or []) if t and t.get("fields") and t.get("data")]
            if tabs: m[k] = [dict(title=t.get("title"), fields=t["fields"], data=t["data"]) for t in tabs]
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True); ap.add_argument("--end", required=True); ap.add_argument("--out", default="out/extra"); ap.add_argument("--max-days", type=int, default=0)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    s, e = datetime.strptime(a.start, "%Y-%m-%d").date(), datetime.strptime(a.end, "%Y-%m-%d").date()
    year = s.year; recs = []; n_days = 0
    mf = open(f"{a.out}/market_{year}.jsonl", "w", encoding="utf-8")
    try:
        for d in weekdays(s, e):
            if a.max_days and n_days >= a.max_days: break
            st = day_stock(d)
            if st:
                n_days += 1
                for c, kv in st.items(): recs.append(dict(date=d.isoformat(), code=c, **kv))
                mf.write(json.dumps(dict(date=d.isoformat(), **day_market(d)), ensure_ascii=False) + "\n"); mf.flush()
            if n_days and n_days % 20 == 0 and st: print(f"{d} 已完成 {n_days} 個交易日、{len(recs)} 列", flush=True)
    finally:
        mf.close()
        if recs:
            pd.DataFrame(recs).astype({"date": "string", "code": "string"}).to_parquet(f"{a.out}/stock_{year}.parquet", index=False)
        tx = {}
        for mth in range(s.month, e.month + 1):
            j = get("twse", f"https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date={year}{mth:02d}01&response=json")
            if j and j.get("data"): tx[f"{year}{mth:02d}"] = j["data"]
        json.dump(tx, open(f"{a.out}/taiex_{year}.json", "w"), ensure_ascii=False)
        print(f"完成：{n_days} 個交易日、{len(recs)} 列；欄位 {sorted({k for r in recs[:500] for k in r})}")


if __name__ == "__main__":
    main()
