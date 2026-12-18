"""處置倒數（給 App 個股標示用，只用公開資料）：python tools/disposal_watch.py --raw data/raw --out app/disposal-watch.json [--dump dir]
抓證交所／櫃買中心近 60 天「公布注意」與「處置」公告，依規則估計每檔「最快幾個交易日後進入處置」。

規則（2026-12-18 用櫃買 2026/10–12 實際公告校準；每次處置公告後，之前的注意次數不再累計）：
  A 連續 3 個營業日達「第一款」               校準：78 次命中、1 次誤報
  B 連續 5 個營業日達第一～八款               11 命中、1 誤報
  C 最近 10 個營業日有 6 日達第一～八款        4 命中、1 誤報
  D 最近 30 個營業日有 12 日達第一～八款       2 命中、4 誤報（較不準）
「最快 N 日後進入處置」：還要再被注意 m 次（每天都被注意），第 m 次當天公告、隔一個營業日開始處置 → N = m + 1。
只做顯示提醒，不是買賣規則；豁免條件未計（可能有豁免時實際不會進處置）。"""
import argparse, gzip, json, os, re, time, glob
from datetime import datetime, timedelta, timezone
import urllib.request

CN = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10, '十一': 11, '十二': 12, '十三': 13, '十四': 14}
UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = e; time.sleep(3 + 5 * i)
    raise err


def roc2ad(s):
    s = str(s).strip()
    if not re.match(r"\d{2,4}[/.-]\d{1,2}[/.-]\d{1,2}", s.replace("年", "/").replace("月", "/")): return ""
    s = s.replace("年", "/").replace("月", "/").replace("日", "")
    y, m, d = re.split(r"[/.-]", s)[:3]
    return f"{int(y) + 1911 if int(y) < 1911 else int(y)}{int(m):02d}{int(d):02d}"


def clauses(text):
    k = {CN.get(x, 99) for x in re.findall(r"第(.{1,3})款", text or "")}
    return k or {99}


def tpex(start, end):
    s, e = start.strftime("%Y/%m/%d"), end.strftime("%Y/%m/%d")
    a = get(f"https://www.tpex.org.tw/www/zh-tw/bulletin/attention?startDate={s}&endDate={e}&response=json")["tables"][0]
    d = get(f"https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate={s}&endDate={e}&response=json")["tables"][0]
    F = a["fields"]; ic, iname, itxt, idate = F.index("證券代號"), F.index("證券名稱"), F.index("注意交易資訊"), F.index("公告日期")
    notes = [(r[ic], r[iname], roc2ad(r[idate]), clauses(r[itxt])) for r in a["data"] if roc2ad(r[idate])]
    G = d["fields"]; jc, jn, jd, jp, jr = G.index("證券代號"), G.index("證券名稱"), G.index("公布日期"), G.index("處置起訖時間"), G.index("處置原因")
    disp = []
    for r in d["data"]:
        p = str(r[jp]).split("~")
        if not (roc2ad(r[jd]) and roc2ad(p[0]) and roc2ad(p[-1])): continue
        disp.append((r[jc], re.sub(r"\(.*", "", r[jn]), roc2ad(r[jd]), roc2ad(p[0]), roc2ad(p[-1]), r[jr]))
    return notes, disp, {"attention_fields": F, "disposal_fields": G}


def twse(start, end):
    s, e = start.strftime("%Y%m%d"), end.strftime("%Y%m%d")
    a = get(f"https://www.twse.com.tw/rwd/zh/announcement/notice?startDate={s}&endDate={e}&response=json")
    d = get(f"https://www.twse.com.tw/rwd/zh/announcement/punish?startDate={s}&endDate={e}&response=json")
    meta = {"notice_fields": a.get("fields"), "punish_fields": d.get("fields"), "notice_sample": (a.get("data") or [])[:3], "punish_sample": (d.get("data") or [])[:3]}
    def col(F, *names):
        for n in names:
            for i, f in enumerate(F or []):
                if n in f: return i
        return None
    F = a.get("fields") or []; ic, iname, itxt, idate = col(F, "證券代號"), col(F, "證券名稱"), col(F, "注意交易資訊"), col(F, "日期")
    notes = [(r[ic], r[iname], roc2ad(r[idate]), clauses(r[itxt])) for r in a.get("data") or [] if ic is not None and roc2ad(r[idate])]
    G = d.get("fields") or []; jc, jn, jd, jp, jr = col(G, "證券代號"), col(G, "證券名稱"), col(G, "公布日期"), col(G, "處置起迄", "處置起訖"), col(G, "處置條件", "處置原因")
    disp = []
    for r in d.get("data") or []:
        if jc is None or jp is None: break
        p = re.split(r"[~～]", str(r[jp]))
        if not (roc2ad(r[jd]) and roc2ad(p[0]) and roc2ad(p[-1])): continue
        disp.append((r[jc], r[jn], roc2ad(r[jd]), roc2ad(p[0]), roc2ad(p[-1]), r[jr] if jr is not None else ""))
    return notes, disp, meta


def trading_days(raw):
    out = []
    for f in sorted(glob.glob(os.path.join(raw, "20*", "*.twse_q.json.gz")))[-120:]:
        try:
            if not json.load(gzip.open(f, "rt", encoding="utf-8")).get("holiday"): out.append(os.path.basename(f)[:8])
        except Exception: pass
    return out


def holidays(year):
    """證交所休市日（抓不到就只排除週末）"""
    try:
        j = get(f"https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?queryYear={year - 1911}&response=json")
        return {roc2ad(r[0]) or str(r[0]).replace("-", "") for r in j.get("data", [])}
    except Exception:
        return set()


def add_tdays(D, n, hol):
    """D 之後第 n 個交易日（排除週末與休市日）"""
    d = datetime.strptime(D, "%Y%m%d").date(); k = 0
    while k < n:
        d += timedelta(days=1)
        if d.weekday() < 5 and d.strftime("%Y%m%d") not in hol: k += 1
    return d.strftime("%Y%m%d")


_DAY = {}
def day_rows(raw, d):
    """某日（外資＋投信買超股數, 收盤, 成交值）"""
    if d in _DAY: return _DAY[d]
    out = {}
    for mk in ("twse", "tpex"):
        try:
            q = json.load(gzip.open(os.path.join(raw, d[:4], f"{d}.{mk}_q.json.gz"), "rt", encoding="utf-8")).get("rows") or []
            f = json.load(gzip.open(os.path.join(raw, d[:4], f"{d}.{mk}_f.json.gz"), "rt", encoding="utf-8")).get("rows") or []
        except Exception: continue
        ff = {r["code"]: (r.get("foreign") or 0) + (r.get("trust") or 0) for r in f}
        for r in q: out[r["code"]] = (ff.get(r["code"], 0), r.get("close") or 0, r.get("value") or 0)
    _DAY[d] = out; return out


def ff_ratio(raw, days, code, d0, d1):
    """d0～d1（含）外資＋投信買超金額占成交值；沒資料回 None"""
    num = den = 0
    for d in days:
        if d0 <= d <= d1:
            x = day_rows(raw, d).get(code)
            if x: num += x[0] * x[1]; den += x[2]
    return num / den if den > 0 else None


HIST = ("歷史參考（2018～2026 共 3,500 多次處置，分段驗證過）：出關後 20 個交易日約 6 成落後大盤（中位數落後約 5～6%），"
        "主要是漲多拉回；只是參考，不是買賣規則。")


def countdown(days, nd, last_disp_pub):
    """nd: {日期: 款集合}；回傳 (m, 規則) — 還要再被注意 m 個營業日（假設之後每天都被注意且符合條件）"""
    D = days[-1]; start = last_disp_pub or "0"
    hist = [d for d in days if d > start]
    def ok(d, K): return bool(nd.get(d, set()) & K)
    K18 = set(range(1, 9)); best = None
    def run(K):
        k = 0
        for d in reversed(hist):
            if ok(d, K): k += 1
            else: break
        return k
    for need, K, name in ((3, {1}, "連續 3 日（第一款）"), (5, K18, "連續 5 日")):
        m = need - run(K)
        if best is None or m < best[0]: best = (m, name)
    for win, need, name in ((10, 6, "10 日內 6 次"), (30, 12, "30 日內 12 次")):
        for m in range(1, need + 1):
            w = hist[-(win - m):] if win - m > 0 else []
            if sum(ok(d, K18) for d in w) + m >= need:
                if m < best[0]: best = (m, name)
                break
    return best


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default="data/raw"); ap.add_argument("--out", default="app/disposal-watch.json"); ap.add_argument("--dump")
    a = ap.parse_args()
    today = (datetime.now(timezone.utc) + timedelta(hours=8)).date(); start = today - timedelta(days=75)
    days = trading_days(a.raw)
    notes, disp, meta, errs = [], [], {}, []
    for nm, fn in (("tpex", tpex), ("twse", twse)):
        try:
            n, d, m = fn(start, today); notes += [(nm,) + x for x in n]; disp += [(nm,) + x for x in d]; meta[nm] = m
        except Exception as e:
            errs.append(f"{nm}: {type(e).__name__}: {e}")
    if a.dump:
        os.makedirs(a.dump, exist_ok=True); json.dump(dict(meta=meta, errs=errs, n_notes=len(notes), n_disp=len(disp), days=days[-5:]), open(os.path.join(a.dump, "probe.json"), "w"), ensure_ascii=False, indent=1, default=list)
    # 公告日期若晚於最新行情日（行情還沒進來），把它加進交易日
    extra = sorted({x[3] for x in notes if days and x[3] > days[-1]}); days = days + extra
    D = days[-1] if days else today.strftime("%Y%m%d")
    N, name, mk = {}, {}, {}
    for mkt, c, n, d, k in notes:
        N.setdefault(c, {}).setdefault(d, set()).update(k); name[c] = n; mk[c] = mkt
    lastpub, active = {}, {}
    for mkt, c, n, pub, s, e, why in disp:
        lastpub[c] = max(lastpub.get(c, "0"), pub)
        if s <= D <= e or s > D: active[c] = dict(name=n, market=mkt, pub=pub, start=s, end=e, reason=why)
    hol = holidays(int(D[:4])) | holidays(int(D[:4]) + 1) if D[4:6] == "12" else holidays(int(D[:4]))
    stocks = {}
    for c, v in active.items():
        stocks[c] = dict(name=v["name"], market=v["market"], status="處置中" if v["start"] <= D else "即將處置", start=v["start"], end=v["end"], reason=v["reason"],
                         label=("處置中，" if v["start"] <= D else f"{int(v['start'][4:6])}/{int(v['start'][6:])} 起處置，") + f"{int(v['end'][4:6])}/{int(v['end'][6:])} 出關")
        st = stocks[c]; notes_ = [HIST]
        i_pub = max([k for k, d in enumerate(days) if d <= v.get("pub", v["start"])] or [0])
        pre = ff_ratio(a.raw, days, c, days[max(0, i_pub - 4)], days[i_pub])
        dur = ff_ratio(a.raw, days, c, v["start"], D) if v["start"] <= D else None
        if pre is not None: st["ff_pre"] = round(pre, 3)
        if dur is not None: st["ff_during"] = round(dur, 3)
        if dur is not None and dur > 0.05:
            notes_.append("處置期間外資＋投信持續買超：歷史上這類出關後表現更差（比期間法人賣超的再差約 6～7%），快出關時要小心法人賣出。")
        elif dur is not None and dur < -0.05:
            notes_.append("處置期間外資＋投信在賣：歷史上這類出關後反而較不弱。")
        if st["status"] == "即將處置" and pre is not None and pre > 0.05:
            notes_.append("處置前外資＋投信買超：歷史上處置期間上漲比例較高（近幾年較明顯，較早年份不明顯）。")
        if re.fullmatch(r"\d{4}", c): st["history"] = "".join(notes_)
    for c, nd in N.items():
        if c in stocks or not re.fullmatch(r"\d{4}[A-Z]?", c): continue
        if max(nd) < days[max(0, len(days) - 30)]: continue
        m, rule = countdown(days, nd, lastpub.get(c))
        if m <= 2 or (m == 3 and D in nd):   # 4 日以上只標當天剛被注意的，避免把近期有過注意的都列進來
            dm = add_tdays(D, m + 1, hol)
            stocks[c] = dict(name=name[c], market=mk[c], status="注意", days_min=m + 1, need_more=m, rule=rule, date_min=dm,
                             label=f"最快 {m + 1} 日後（{int(dm[4:6])}/{int(dm[6:])} 起）進處置", noticed_today=D in nd)
    # 某市場這次抓失敗：沿用上一版該市場的標示，避免整批消失
    bad = {e.split(":")[0] for e in errs}
    if bad and os.path.exists(a.out):
        try:
            old = json.load(open(a.out, encoding="utf-8")).get("stocks", {})
            for c, v in old.items():
                if v.get("market") in bad and c not in stocks: stocks[c] = dict(v, stale=True)
        except Exception: pass
    out = dict(version=1, asOf=D, updated=(datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M"),
               rule="依證交所／櫃買中心「公布注意」紀錄估計：連續 3 日（第一款）、連續 5 日、10 日內 6 次、30 日內 12 次（第一～八款）；處置公告後重新計算。最快 N 日＝之後每天都被注意時，第 N 個交易日開始處置。",
               caveat="估計值、未計豁免條件，只是提醒、不是買賣規則；以交易所公告為準",
               errors=errs, stocks=stocks)
    os.makedirs(os.path.dirname(a.out), exist_ok=True); json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from collections import Counter
    print(D, len(stocks), Counter(s["label"] if s["status"] == "注意" else s["status"] for s in stocks.values()), errs)


if __name__ == "__main__":
    main()
