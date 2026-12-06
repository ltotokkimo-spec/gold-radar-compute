"""探測公開資訊觀測站「每日重大訊息」可用的公開端點（只印狀態與開頭，不存檔）。"""
import urllib.request, urllib.parse, json
UA = {"User-Agent": "Mozilla/5.0 (compatible; market-data-fetcher/1.0)"}
def go(name, url, data=None, headers=None):
    h = dict(UA); h.update(headers or {})
    try:
        req = urllib.request.Request(url, data=data, headers=h)
        r = urllib.request.urlopen(req, timeout=40); b = r.read()
        print("==", name, r.status, len(b)); print(b[:600].decode("utf-8", "replace").replace("\n", " ")); 
    except Exception as e:
        print("==", name, "ERR", repr(e)[:200])
f = urllib.parse.urlencode(dict(encodeURIComponent=1, step=1, firstin=1, off=1, TYPEK="sii", year="107", month="06", day="12")).encode()
go("ajax_t05st02", "https://mops.twse.com.tw/mops/web/ajax_t05st02", f, {"Content-Type": "application/x-www-form-urlencoded"})
go("ajax_t05sr01_1", "https://mops.twse.com.tw/mops/web/ajax_t05sr01_1", urllib.parse.urlencode(dict(encodeURIComponent=1, step=1, firstin=1, off=1, TYPEK="sii", year="107", month="06", day="12")).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
go("api_t05st02", "https://mops.twse.com.tw/mops/api/t05st02", json.dumps(dict(year="107", month="06", day="12", marketKind="sii")).encode(), {"Content-Type": "application/json"})
go("openapi_today", "https://openapi.twse.com.tw/v1/opendata/t187ap04_L")
go("mopsov_t05st02", "https://mopsov.twse.com.tw/mops/web/ajax_t05st02", f, {"Content-Type": "application/x-www-form-urlencoded"})
