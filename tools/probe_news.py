"""探測 mops api t05st02 的參數行為：只印筆數與日期範圍。"""
import urllib.request, json, collections
UA = {"User-Agent": "Mozilla/5.0 (compatible; market-data-fetcher/1.0)", "Content-Type": "application/json"}
def q(**kw):
    r = urllib.request.urlopen(urllib.request.Request("https://mops.twse.com.tw/mops/api/t05st02", data=json.dumps(kw).encode(), headers=UA), timeout=60)
    j = json.loads(r.read()); d = j["result"]["data"]
    c = collections.Counter(x[0] for x in d)
    print(kw, "code", j.get("code"), "rows", len(d), "dates", len(c), min(c) if c else None, max(c) if c else None, "keys", list(j["result"].keys()))
    return j
q(year="107", month="06", day="12", marketKind="sii")
q(year="107", month="06", day="12", marketKind="otc")
q(year="107", month="06", day="01", marketKind="sii")
q(year="107", month="06", marketKind="sii")
q(year="105", month="06", day="13", marketKind="sii")
q(year="114", month="06", day="13", marketKind="otc")
j = q(year="115", month="12", day="04", marketKind="sii")
print(json.dumps(j["result"]["data"][:2], ensure_ascii=False)[:600])
