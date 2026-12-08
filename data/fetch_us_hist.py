"""美股與匯率歷史日線（Yahoo 公開圖表介面）：S&P500、那斯達克、費半、VIX、NVDA、加權指數、美元兌台幣。
python -m data.fetch_us_hist --out out/us   →  out/us/<代號>.json（{date, open, high, low, close, volume}）"""
import argparse, json, os, time, urllib.parse, urllib.request
from datetime import datetime, timezone
UA = "Mozilla/5.0 (compatible; gold-radar-model/1.0)"
SYMS = {"spx": "^GSPC", "ixic": "^IXIC", "sox": "^SOX", "vix": "^VIX", "nvda": "NVDA", "twii": "^TWII", "usdtwd": "TWD=X", "tsm": "TSM", "aapl": "AAPL", "msft": "MSFT", "googl": "GOOGL", "amzn": "AMZN", "meta": "META", "tsla": "TSLA", "amd": "AMD", "avgo": "AVGO", "mu": "MU", "intc": "INTC", "asml": "ASML", "smh": "SMH", "qqq": "QQQ", "tnx": "^TNX", "fvx": "^FVX", "irx": "^IRX", "dxy": "DX-Y.NYB"}
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="out/us"); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    for k, s in SYMS.items():
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s, safe='')}?period1=946684800&period2={int(time.time())+86400}&interval=1d&includeAdjustedClose=true"
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read().decode())
            res = j["chart"]["result"][0]; ts = res["timestamp"]; q = res["indicators"]["quote"][0]; adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose")
            rows = [dict(date=datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), open=q["open"][i], high=q["high"][i], low=q["low"][i], close=q["close"][i],
                         adjclose=(adj[i] if adj else None), volume=q["volume"][i]) for i, t in enumerate(ts)]
            json.dump(dict(symbol=s, fetched_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), tz=res["meta"].get("exchangeTimezoneName"), rows=rows), open(f"{a.out}/{k}.json", "w"), ensure_ascii=False)
            print(k, s, len(rows), rows[0]["date"], rows[-1]["date"], flush=True)
        except Exception as e:
            print("ERR", k, s, type(e).__name__, str(e)[:100], flush=True)
        time.sleep(2)
if __name__ == "__main__":
    main()
