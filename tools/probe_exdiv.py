"""探測除權息資料網址（只印狀態與欄位名稱，間隔 2.5 秒）。"""
import json, time, urllib.request, urllib.error
UA = {"User-Agent": "Mozilla/5.0 (compatible; market-data-fetcher/1.0)"}
C = [
 ("TWSE 除權息 2024-07", "https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20240701&endDate=20240731&response=json"),
 ("TWSE 分割減資 2025", "https://www.twse.com.tw/rwd/zh/reducation/TWTAUU?startDate=20250101&endDate=20251231&response=json"),
 ("TPEx 除權息(新站) 單日", "https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?date=2024%2F07%2F25&id=&response=json"),
 ("TPEx 除權息(新站) 區間", "https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate=2024%2F07%2F01&endDate=2024%2F07%2F31&id=&response=json"),
 ("TPEx 除權息(舊站)", "https://www.tpex.org.tw/web/stock/exright/dailyquo/exDailyQ_result.php?l=zh-tw&d=113/07/25&o=json"),
 ("TPEx 除權息(舊站區間)", "https://www.tpex.org.tw/web/stock/exright/dailyquo/exDailyQ_result.php?l=zh-tw&sd=113/07/01&ed=113/07/31&o=json"),
]
for name, url in C:
    time.sleep(2.5)
    try:
        t = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read().decode("utf-8", "replace")
        j = json.loads(t)
        tb = (j.get("tables") or [None])[0] if isinstance(j, dict) else None
        f = (tb or j).get("fields") if isinstance(tb or j, dict) else None
        n = len((tb or j).get("data", [])) if isinstance(tb or j, dict) else 0
        aa = j.get("aaData") if isinstance(j, dict) else None
        print(f"[OK ] {name}: stat={j.get('stat')} 欄位={f} 筆數={n} aaData={len(aa) if aa else 0} 範例={(tb or j).get('data', aa or [None])[:1]}")
    except Exception as e:
        print(f"[ERR] {name}: {type(e).__name__} {str(e)[:100]}")
