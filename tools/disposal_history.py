"""處置／注意歷史公告下載（研究用，公開資料）：python tools/disposal_history.py --from 2018 --out hist
逐月抓櫃買中心與證交所的「公布注意」「處置」公告原始 JSON，存成 hist/{tpex|twse}_{attention|disposal}_YYYYMM.json"""
import argparse, json, os, time, urllib.request
from datetime import date

UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    err = None
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = e; time.sleep(3 + 5 * i)
    raise err


def months(y0, y1=9999):
    t = date.today(); y, m = y0, 1
    while (y, m) <= (t.year, t.month) and y <= y1:
        nxt = (y + (m == 12), m % 12 + 1)
        last = (date(*nxt, 1) - date(y, m, 1)).days
        yield y, m, last
        y, m = nxt


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--from", dest="y0", type=int, default=2018); ap.add_argument("--to", dest="y1", type=int, default=9999); ap.add_argument("--out", default="hist")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); bad = []
    for y, m, last in months(a.y0, a.y1):
        jobs = {
            "tpex_attention": f"https://www.tpex.org.tw/www/zh-tw/bulletin/attention?startDate={y}/{m:02d}/01&endDate={y}/{m:02d}/{last}&response=json",
            "tpex_disposal": f"https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate={y}/{m:02d}/01&endDate={y}/{m:02d}/{last}&response=json",
            "twse_attention": f"https://www.twse.com.tw/rwd/zh/announcement/notice?startDate={y}{m:02d}01&endDate={y}{m:02d}{last}&response=json",
            "twse_disposal": f"https://www.twse.com.tw/rwd/zh/announcement/punish?startDate={y}{m:02d}01&endDate={y}{m:02d}{last}&response=json",
        }
        for k, u in jobs.items():
            f = os.path.join(a.out, f"{k}_{y}{m:02d}.json")
            if os.path.exists(f): continue
            try:
                json.dump(get(u), open(f, "w", encoding="utf-8"), ensure_ascii=False)
            except Exception as e:
                bad.append(f"{k} {y}{m:02d}: {e}")
            time.sleep(1.5)
        print(y, m, len(bad), flush=True)
    print("失敗：", bad)


if __name__ == "__main__":
    main()
