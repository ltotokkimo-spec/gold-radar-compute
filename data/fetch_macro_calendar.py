"""公開總經事件日曆歷史：FOMC 決議日（聯準會官網）、美國 CPI 公布日（BLS）、2 年期美債殖利率（FRED DGS2）。
python data/fetch_macro_calendar.py <輸出目錄>；輸出 fomc.json、cpi.json、dgs2.csv、probe.json（每個來源成功與否）。"""
import json, os, re, sys, urllib.request
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept-Language": "en-US,en;q=0.9"}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8", "replace")
probe = {}
MON = {m: i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"])}
# FOMC：現行頁含近年；歷史頁 fomchistorical{year}.htm
fomc = set()
pages = ["https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"] + [f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm" for y in range(2015, 2021)]
for u in pages:
    try:
        h = get(u); n0 = len(fomc)
        if "fomccalendars" in u:
            for blk in re.split(r'<div class="panel panel-default">', h)[1:]:
                ym = re.search(r"(\d{4}) FOMC Meetings", blk)
                if not ym: continue
                y = int(ym.group(1))
                for m, d in re.findall(r'fomc-meeting__month[^>]*>\s*<strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>([\d\-–]+)', blk, re.S):
                    mm = MON.get(m.split("/")[-1]); dd = re.findall(r"\d+", d)
                    if mm and dd: fomc.add(f"{y}-{mm:02d}-{int(dd[-1]):02d}")
        else:
            y = int(re.search(r"(\d{4})", u.rsplit("/", 1)[1]).group(1))
            MN = "January|February|March|April|May|June|July|August|September|October|November|December"
            for m, d1, m2, d2 in re.findall(rf"({MN})\s+(\d{{1,2}})(?:\s*[-–]\s*(?:({MN})\s+)?(\d{{1,2}}))?\s*(?:\(.*?\)\s*)?Meeting", h):
                fomc.add(f"{y}-{MON[m2 or m]:02d}-{int(d2 or d1):02d}")
        probe[u] = dict(ok=True, added=len(fomc) - n0)
    except Exception as e: probe[u] = dict(ok=False, err=str(e)[:200])
json.dump(sorted(fomc), open(f"{out}/fomc.json", "w"))
# CPI 公布日：BLS 歷次新聞稿列表
cpi = set()
for u in ["https://www.bls.gov/bls/news-release/cpi.htm", "https://www.bls.gov/schedule/news_release/cpi.htm"]:
    try:
        h = get(u); n0 = len(cpi)
        for m, d, y in re.findall(r"(January|February|March|April|May|June|July|August|September|October|November|December)\.?\s+(\d{1,2}),\s+(\d{4})", h):
            if 2015 <= int(y) <= 2027: cpi.add(f"{y}-{MON[m]:02d}-{int(d):02d}")
        probe[u] = dict(ok=True, added=len(cpi) - n0)
    except Exception as e: probe[u] = dict(ok=False, err=str(e)[:200])
json.dump(sorted(cpi), open(f"{out}/cpi.json", "w"))
try:
    t = get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2"); open(f"{out}/dgs2.csv", "w").write(t); probe["fred_dgs2"] = dict(ok=True, lines=t.count("\n"))
except Exception as e: probe["fred_dgs2"] = dict(ok=False, err=str(e)[:200])
json.dump(probe, open(f"{out}/probe.json", "w"), indent=1); print(json.dumps(probe, indent=1)); print("FOMC", len(fomc), "CPI", len(cpi))
