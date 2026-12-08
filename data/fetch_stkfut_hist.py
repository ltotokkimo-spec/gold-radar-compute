"""期交所期貨每日行情歷史（只留股票期貨）＋股票期貨代碼對照。公開資料。
python data/fetch_stkfut_hist.py --probe YYYY-MM-DD   只探測
python data/fetch_stkfut_hist.py --year YYYY --out out/fut   → out/fut/fut_YYYY.parquet（date, fut, expiry, close, volume, oi, session）
python data/fetch_stkfut_hist.py --map --out out/fut          → out/fut/stkfut_map.json（期貨代碼→證券代號）"""
import argparse, io, json, os, re, time, urllib.parse, urllib.request
from datetime import date, timedelta
import pandas as pd
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
URL = "https://www.taifex.com.tw/cht/3/futDataDown"


def post(d0, d1):
    body = urllib.parse.urlencode(dict(down_type="1", commodity_id="all", commodity_id2="", queryStartDate=d0.strftime("%Y/%m/%d"), queryEndDate=d1.strftime("%Y/%m/%d"))).encode()
    req = urllib.request.Request(URL, data=body, headers=dict(UA, **{"Content-Type": "application/x-www-form-urlencoded", "Referer": "https://www.taifex.com.tw/cht/3/futDailyMarketView"}))
    raw = urllib.request.urlopen(req, timeout=120).read()
    for enc in ("big5", "cp950", "utf-8"):
        try: return raw.decode(enc)
        except Exception: pass
    return raw.decode("big5", "replace")


def parse(txt):
    df = pd.read_csv(io.StringIO(txt), dtype=str, index_col=False)
    df.columns = [c.strip() for c in df.columns]
    c = {k: next((x for x in df.columns if k in x), None) for k in ("交易日期", "契約", "到期月份", "收盤價", "成交量", "未沖銷契約數", "交易時段")}
    o = pd.DataFrame({"date": df[c["交易日期"]].str.strip(), "fut": df[c["契約"]].str.strip(), "expiry": df[c["到期月份"]].str.strip(),
                      "close": pd.to_numeric(df[c["收盤價"]].str.strip().replace("-", None), errors="coerce"),
                      "volume": pd.to_numeric(df[c["成交量"]].str.strip(), errors="coerce"), "oi": pd.to_numeric(df[c["未沖銷契約數"]].str.strip().replace("-", None), errors="coerce"),
                      "session": df[c["交易時段"]].str.strip() if c["交易時段"] else "一般"})
    o = o[o.fut.str.fullmatch(r"[A-Z]{2}F") & ~o.expiry.str.contains("/", na=False)]          # 股票期貨三碼 xxF；去掉價差
    return o[~o.fut.isin(["TXF", "MXF", "TEF", "TFF", "XIF", "GTF", "G2F", "E4F", "ZEF", "ZFF", "ZTF", "SPF", "UDF", "UNF", "BTF", "TJF", "RHF", "RTF", "XAF", "XBF", "XEF", "XJF", "GDF", "TGF", "BRF", "SOF", "SHF", "F1F", "M1F"])]


def stkmap(debug=False):
    m = {}
    try:                                                                       # 期交所 OpenAPI：找含股票期貨保證金／契約清單的端點
        sw = json.loads(urllib.request.urlopen(urllib.request.Request("https://openapi.taifex.com.tw/swagger.json", headers=UA), timeout=60).read().decode())
        paths = [p for p in sw.get("paths", {}) if re.search(r"(?i)margin|ssf|stockfutures|single", p)]
        if debug: print("OpenAPI 候選", paths)
        for p in paths:
            try: rows = json.loads(urllib.request.urlopen(urllib.request.Request("https://openapi.taifex.com.tw/v1" + p, headers=UA), timeout=60).read().decode())
            except Exception: continue
            for r in rows if isinstance(rows, list) else []:
                vals = [str(v).strip() for v in r.values()]
                fut = next((v for v in vals if re.fullmatch(r"[A-Z]{2}F", v)), None); sec = next((v for v in vals if re.fullmatch(r"\d{4}[A-Z]?", v)), None)
                if fut and sec: m.setdefault(fut, sec)
            if debug and rows: print(p, str(rows[0])[:200])
    except Exception as e:
        if debug: print("OpenAPI 失敗", e)
    if not m:
        h = urllib.request.urlopen(urllib.request.Request("https://www.taifex.com.tw/cht/2/stockLists", headers=UA), timeout=60).read().decode("utf-8", "replace")
        if debug: i = h.find("2330"); print("stockLists 片段", re.sub(r"\s+", " ", h[max(0, i - 600):i + 300]))
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S):
            tds = [re.sub(r"<[^>]+>|&nbsp;", "", t).strip() for t in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
            fut = next((t for t in tds if re.fullmatch(r"[A-Z]{2}F", t)), None); sec = next((t for t in tds if re.fullmatch(r"\d{4}[A-Z]?", t)), None)
            if fut and sec: m[fut] = sec
    return m


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--probe"); ap.add_argument("--year", type=int); ap.add_argument("--map", action="store_true"); ap.add_argument("--out", default="out/fut")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    if a.probe:
        d = date.fromisoformat(a.probe); t = post(d, d); print(t[:600]); o = parse(t); print(len(o), o.fut.nunique()); print(o.head()); mm = stkmap(True); print(len(mm), json.dumps(dict(list(mm.items())[:10]))); return
    if a.map:
        m = stkmap(); json.dump(m, open(f"{a.out}/stkfut_map.json", "w")); print("對照", len(m)); return
    parts, d = [], date(a.year, 1, 1); end = min(date(a.year, 12, 31), date.today())
    while d <= end:
        e = min(d + timedelta(days=27), end)
        for k in range(4):
            try: parts.append(parse(post(d, e))); break
            except Exception as ex: print("重試", d, ex); time.sleep(10 * (k + 1))
        print(d, e, sum(len(p) for p in parts), flush=True); d = e + timedelta(days=1); time.sleep(3)
    pd.concat(parts, ignore_index=True).to_parquet(f"{a.out}/fut_{a.year}.parquet"); print("完成")


if __name__ == "__main__":
    main()
