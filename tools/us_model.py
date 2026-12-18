"""美股模型評分（公開行情、Yahoo 日線）。
  python tools/us_model.py fetch --out ushist [--start 2005]   下載 US 範圍＋SPY 日線（還原收盤）
  python tools/us_model.py score --hist ushist --out app/us-views.json   產生 App 用的美股判讀（需研究結論通過才有 stance）"""
import argparse, json, os, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

STOCKS = "AAPL,MSFT,NVDA,AVGO,AMD,TSM,ORCL,CRM,ADBE,QCOM,MU,INTC,ASML,ARM,PLTR,ANET,NOW,SMCI,GOOGL,META,NFLX,DIS,AMZN,TSLA,HD,NKE,MCD,UBER,COST,WMT,PG,KO,PEP,XOM,CVX,JPM,BAC,GS,MS,V,MA,BRK.B,LLY,UNH,JNJ,ABBV,MRK,PFE,CAT,GE,BA,LIN,NEE,PLD".split(",")
ETFS = "XLK,XLC,XLY,XLP,XLE,XLF,XLV,XLI,XLB,XLU,XLRE".split(",")
BENCH = "SPY"
UA = "Mozilla/5.0 (compatible; gold-radar-model/1.0)"


def ysym(s): return s if s.startswith("^") else s.replace(".", "-")


def fetch_one(sym, start):
    p1 = int(datetime(start, 1, 1, tzinfo=timezone.utc).timestamp())
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ysym(sym), safe='')}?period1={p1}&period2={int(time.time()) + 86400}&interval=1d&includeAdjustedClose=true"
    err = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read().decode())
            res = j["chart"]["result"][0]; ts = res["timestamp"]; q = res["indicators"]["quote"][0]
            adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
            rows = [[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), adj[k], q["close"][k], q["volume"][k]] for k, t in enumerate(ts) if adj[k]]
            return rows
        except Exception as e:
            err = e; time.sleep(3 + 4 * i)
    raise err


def fetch(a):
    os.makedirs(a.out, exist_ok=True); bad = []
    for s in (a.syms.split(",") if a.syms else [BENCH] + STOCKS + ETFS):
        try:
            rows = fetch_one(s, a.start)
            json.dump(dict(symbol=s, cols=["date", "adjclose", "close", "volume"], rows=rows), open(os.path.join(a.out, f"{s}.json"), "w"))
            print(s, len(rows), rows[0][0], rows[-1][0], flush=True)
        except Exception as e:
            bad.append(s); print("ERR", s, e, flush=True)
        time.sleep(1.5)
    print("失敗：", bad)


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd")
    f = sp.add_parser("fetch"); f.add_argument("--out", default="ushist"); f.add_argument("--start", type=int, default=2005); f.add_argument("--syms", default="")
    a = ap.parse_args()
    if a.cmd == "fetch": fetch(a)


if __name__ == "__main__":
    main()
