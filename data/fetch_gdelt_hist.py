"""GDELT 全球新聞每日聲量與語氣歷史（免費、公開；只取統計序列，不取文章內文）。
python -m data.fetch_gdelt_hist --key nvidia --query "nvidia" --out out/gdelt --start-year 2017 --end-year 2026
每年每種模式（timelinetone 語氣、timelinevolraw 聲量）一次請求；遇 429 退避重試。"""
import argparse, json, os, time, urllib.parse, urllib.request, urllib.error
def get(u, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "gold-radar-model/1.0"}), timeout=120) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(40 * (i + 1)); continue
            return None
        except Exception: time.sleep(15)
    return None
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--key", required=True); ap.add_argument("--query", required=True); ap.add_argument("--out", default="out/gdelt")
    ap.add_argument("--start-year", type=int, default=2017); ap.add_argument("--end-year", type=int, default=2026); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    res = {"key": a.key, "query": a.query, "tone": {}, "vol": {}}
    for y in range(a.start_year, a.end_year + 1):
        for mode, k in (("timelinetone", "tone"), ("timelinevolraw", "vol")):
            u = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(dict(query=a.query, mode=mode, format="json", startdatetime=f"{y}0101000000", enddatetime=f"{y}1231235959", timelinesmooth=0))
            j = get(u)
            try:
                for p in j["timeline"][0]["data"]:
                    res[k][p["date"][:8]] = [p["value"], p.get("norm")]
            except Exception: print("缺", a.key, y, mode, flush=True)
            time.sleep(25)
        print(a.key, y, len(res["tone"]), len(res["vol"]), flush=True)
        json.dump(res, open(f"{a.out}/{a.key}.json", "w"), ensure_ascii=False)     # 每年存一次，逾時也留得住已抓的部分
if __name__ == "__main__":
    main()
