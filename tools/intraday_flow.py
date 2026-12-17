"""盤中資金流向：抓證交所即時報價，算官方產業別與題材族群的資金集中度與輪動，輸出 App 用 JSON。
python tools/intraday_flow.py --raw <data/raw> --companies <state/companies> --themes data/intraday/themes.json --state <intraday 分支工作目錄> [--force]
只推估：盤中沒有買賣方明細，用「即時成交量 × 價格」估成交金額、用漲跌分出買氣方向。"""
import argparse, datetime as dt, glob, gzip, json, os, statistics, sys, time
import requests

IND = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷", "09": "造紙",
       "10": "鋼鐵", "11": "橡膠", "12": "汽車", "14": "建材營造", "15": "航運", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨",
       "19": "綜合", "20": "其他", "21": "化學", "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊", "26": "光電",
       "27": "通信網路", "28": "電子零組件", "29": "電子通路", "30": "資訊服務", "31": "其他電子", "32": "文化創意", "33": "農業科技",
       "35": "綠能環保", "36": "數位雲端", "37": "運動休閒", "38": "居家生活"}
MIN_AVG = 1e7          # 近 20 日平均成交金額 ≥ 1,000 萬才追蹤
MIN_GROUP = 3          # 族群至少 3 檔
TZ = dt.timezone(dt.timedelta(hours=8))


def load_base(raw, companies, themes):
    files = {}
    for f in glob.glob(os.path.join(raw, "20*", "*.t*_q.json.gz")):
        files.setdefault(os.path.basename(f)[:8], []).append(f)
    days = sorted(d for d, fs in files.items() if len(fs) == 2)[-21:]
    val, close, name = {}, {}, {}
    for d in days:
        for f in files[d]:
            j = json.load(gzip.open(f, "rt", encoding="utf-8"))
            for r in j.get("rows", []):
                c = r["code"]; name[c] = r["name"].rstrip("*")
                val.setdefault(c, {})[d] = r.get("value") or 0; close.setdefault(c, {})[d] = r.get("close")
    mkt, ind = {}, {}
    for f, ck, ik, m in (("twse", "公司代號", "產業別", "tse"), ("tpex", "SecuritiesCompanyCode", "SecuritiesIndustryCode", "otc")):
        for r in json.load(gzip.open(os.path.join(companies, f + ".json.gz"), "rt", encoding="utf-8")):
            c = str(r[ck]).strip(); mkt[c] = m; i = str(r[ik]).strip()
            if i in IND: ind[c] = IND[i]
    d20 = days[-20:]
    th = json.load(open(themes, encoding="utf-8"))["themes"]
    th = {k: (v if isinstance(v, dict) else {"core": v, "related": []}) for k, v in th.items()}
    allth = {k: set(v["core"]) | set(v["related"]) for k, v in th.items()}
    stocks = {}
    for c, m in mkt.items():
        v = [val.get(c, {}).get(d, 0) for d in d20]
        avg = sum(v) / len(d20) if d20 else 0
        if avg < MIN_AVG and not any(c in s for s in allth.values()): continue
        if c not in name: continue
        stocks[c] = {"name": name[c], "mkt": m, "avg": avg, "ind": ind.get(c), "themes": [k for k, s in th.items() if c in s["core"]],
                     "vals": v, "c5": [close.get(c, {}).get(d) for d in days[-6:]]}
    groups = {"industry": {}, "theme": {}}
    for c, s in stocks.items():
        if s["ind"]: groups["industry"].setdefault(s["ind"], []).append(c)
        for t in s["themes"]: groups["theme"].setdefault(t, []).append(c)
    groups["industry"] = {k: v for k, v in groups["industry"].items() if len(v) >= MIN_GROUP}
    related = {k: [c for c in v["related"] if c in stocks] for k, v in th.items()}
    tot = [sum(s["vals"][i] for s in stocks.values()) or 1 for i in range(len(d20))]
    gstat = {}
    for kind, G in groups.items():
        for g, cs in G.items():
            sh = [sum(stocks[c]["vals"][i] for c in cs) / tot[i] for i in range(len(d20))]
            r5 = [s["c5"][-1] / s["c5"][0] - 1 for s in (stocks[c] for c in cs) if s["c5"][0] and s["c5"][-1]]
            gstat[(kind, g)] = {"normal": sum(sh) / len(sh), "share5": sum(sh[-5:]) / 5, "ret5": statistics.median(r5) if r5 else None}
    return stocks, groups, gstat, sum(tot) / len(tot), days[-1] if days else None, related


def fetch(stocks):
    s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0"
    try: s.get("https://mis.twse.com.tw/stock/index.jsp", timeout=15)
    except Exception: pass
    keys = [f"{v['mkt']}_{c}.tw" for c, v in stocks.items()]; out = {}
    for i in range(0, len(keys), 50):
        for _ in range(3):
            try:
                r = s.get("https://mis.twse.com.tw/stock/api/getStockInfo.jsp", params={"ex_ch": "|".join(keys[i:i + 50]), "json": "1", "delay": "0", "_": int(time.time() * 1000)}, timeout=20)
                for m in r.json().get("msgArray", []): out[m["c"]] = m
                break
            except Exception as e:
                print("重試", i, type(e).__name__); time.sleep(2)
        time.sleep(0.4)
    return out


def num(x):
    try: return float(str(x).split("_")[0])
    except Exception: return None


def first_pos(x):
    """五檔字串（如 "3040.0_3035.0_"）中第一個 >0 的價格"""
    for t in str(x or "").split("_"):
        try:
            v = float(t)
            if v > 0: return v
        except Exception: pass
    return None


def last_price(m):
    """成交價 z 是 "-"（鎖漲跌停或這一刻沒成交）時：最佳買價（鎖漲停＝漲停價）→ 最佳賣價（鎖跌停＝跌停價）；都沒有回 None"""
    z = num(m.get("z"))
    if z and z > 0: return z
    return first_pos(m.get("b")) or first_pos(m.get("a"))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw"); ap.add_argument("--companies"); ap.add_argument("--themes"); ap.add_argument("--state"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args(); now = dt.datetime.now(TZ); today = now.strftime("%Y%m%d")
    stocks, groups, gstat, avg_total, base_day, related = load_base(a.raw, a.companies, a.themes)
    q = fetch(stocks); print("追蹤", len(stocks), "檔，取得", len(q), "檔報價")
    dates = [m.get("d") for m in q.values() if m.get("d")]
    if not dates: print("沒有取得報價"); sys.exit(1)
    qday = max(set(dates), key=dates.count)
    if qday != today and not a.force: print("今天不是交易日（報價日期", qday, "）"); return
    hm = now.strftime("%H:%M"); closed = hm >= "13:30" or qday != today
    hm_key = hm.replace(":", "")
    sd = os.path.join(a.state, "snaps", qday); os.makedirs(sd, exist_ok=True)
    olds = sorted(f for f in os.listdir(sd) if f.endswith(".json.gz") and f[:4] < hm_key)
    snaps = [json.load(gzip.open(os.path.join(sd, olds[-1]), "rt", encoding="utf-8"))] if olds else []
    prev = snaps[-1]["s"] if snaps else {}
    cur, info = {}, {}
    for c, m in q.items():
        if c not in stocks: continue
        y = num(m.get("y")); z = last_price(m) or (prev.get(c) or [None])[0] or y
        vol = num(m.get("v")) or 0
        if not z or not y: continue
        if c in prev and vol >= prev[c][1]:
            iv = (vol - prev[c][1]) * 1000 * z; dv = prev[c][2] + iv
        else:
            px = [p for p in (num(m.get("o")), num(m.get("h")), num(m.get("l")), z) if p]; dv = vol * 1000 * sum(px) / len(px); iv = dv
        cur[c] = [z, vol, dv]; info[c] = {"chg": z / y - 1, "iv": iv, "dv": dv, "z": z}
    tot = sum(v["dv"] for v in info.values()) or 1; itot = sum(v["iv"] for v in info.values()) or 1
    def stock_row(c, core=True): return {"code": c, "name": stocks[c]["name"], "price": info[c]["z"], "chg": round(info[c]["chg"] * 100, 2), "value_e8": round(info[c]["dv"] / 1e8, 2), "core": core}
    views = {}
    for kind, G in groups.items():
        rows = []
        for g, cs in G.items():
            cs = [c for c in cs if c in info]
            if len(cs) < (MIN_GROUP if kind == "industry" else 2): continue
            st = gstat[(kind, g)]; gv = sum(info[c]["dv"] for c in cs); iv = sum(info[c]["iv"] for c in cs)
            up = sum(info[c]["dv"] for c in cs if info[c]["chg"] > 0) / (gv or 1); dn = sum(info[c]["dv"] for c in cs if info[c]["chg"] < 0) / (gv or 1)
            share = gv / tot; ratio = share / st["normal"] if st["normal"] else None
            prev_share = (gv - iv) / (tot - itot) if snaps and tot > itot else share
            int_share = iv / itot if snaps else share
            rows.append({"name": g, "n": len(cs), "value_e8": round(gv / 1e8, 1), "share": round(share * 100, 2), "normal_share": round(st["normal"] * 100, 2),
                         "vol_ratio": round(ratio, 2) if ratio else None, "up_ratio": round(up * 100), "down_ratio": round(dn * 100),
                         "chg_med": round(statistics.median(info[c]["chg"] for c in cs) * 100, 2),
                         "heat": round((ratio or 0) * (up - dn), 2), "int_share": round(int_share * 100, 2), "int_delta": round((int_share - prev_share) * 100, 2),
                         "d5_delta": round((share - st["share5"]) * 100, 2), "ret5": round(st["ret5"] * 100, 2) if st["ret5"] is not None else None,
                         "stocks": [stock_row(c) for c in sorted(cs, key=lambda c: -info[c]["dv"])[:6]],
                         "related": [stock_row(c, False) for c in sorted([c for c in related.get(g, []) if c in info], key=lambda c: -info[c]["dv"])[:4]] if kind == "theme" else [],
                         "now_stocks": [stock_row(c) for c in sorted(cs, key=lambda c: -info[c]["iv"])[:3]]})
        rows.sort(key=lambda r: -r["heat"]); views[kind] = rows
    def rot(rows):
        inn = sorted([r for r in rows if r["int_delta"] > 0 and r["up_ratio"] > r["down_ratio"]], key=lambda r: -r["int_delta"])[:5]
        out = sorted([r for r in rows if r["int_delta"] < 0], key=lambda r: r["int_delta"])[:5]
        i5 = sorted([r for r in rows if r["d5_delta"] > 0], key=lambda r: -r["d5_delta"])[:5]; o5 = sorted([r for r in rows if r["d5_delta"] < 0], key=lambda r: r["d5_delta"])[:5]
        pick = lambda L, k: [{"name": r["name"], "delta": r[k], "chg_med": r["chg_med"], "stocks": r["now_stocks"] if k == "int_delta" else r["stocks"][:4]} for r in L]
        if inn and out: head = f"資金從 {'、'.join(r['name'] for r in out[:2])} 轉向 {'、'.join(r['name'] for r in inn[:2])}"
        elif i5 and o5: head = f"和近 5 日比：資金從 {'、'.join(r['name'] for r in o5[:2])} 轉向 {'、'.join(r['name'] for r in i5[:2])}"
        else: head = "目前沒有明顯的資金轉向"
        return {"headline": head, "now_in": pick(inn, "int_delta"), "now_out": pick(out, "int_delta"), "d5_in": pick(i5, "d5_delta"), "d5_out": pick(o5, "d5_delta")}
    mins = None
    if snaps:
        h0, m0 = map(int, snaps[-1]["t"].split(":")); h1, m1 = map(int, hm.split(":")); mins = (h1 * 60 + m1) - (h0 * 60 + m0)
    # 收盤後再跑（上一筆已在 13:31 之後）或這段成交太少（<0.3%）時，「最近一段」沒有意義：沿用上一份盤中結果的最近一段數字
    stale = bool(snaps) and (snaps[-1]["t"] >= "13:31" or itot < 0.003 * tot)
    old_res = None
    if stale:
        try: old_res = json.load(open(os.path.join(a.state, "app", "intraday.json"), encoding="utf-8"))
        except Exception: old_res = None
        if old_res and old_res.get("date") == qday:
            for kind, rows in views.items():
                o = {r["name"]: r for r in old_res["views"].get(kind, [])}
                for r in rows:
                    if r["name"] in o:
                        for k in ("int_share", "int_delta", "now_stocks"): r[k] = o[r["name"]].get(k)
                    else: r["int_delta"] = 0
            mins = old_res.get("interval_min")
        else:
            old_res = None
            for rows in views.values():
                for r in rows: r["int_delta"] = 0; r["now_stocks"] = []; r["int_share"] = r["share"]
            mins = None
    up_n = sum(1 for v in info.values() if v["chg"] > 0); dn_n = sum(1 for v in info.values() if v["chg"] < 0)
    res = {"updated": now.strftime("%Y-%m-%d %H:%M"), "date": qday, "session": "收盤" if closed else "盤中", "interval_min": mins, "base_day": base_day,
           "market": {"value_e8": round(tot / 1e8), "avg20_e8": round(avg_total / 1e8), "up": up_n, "down": dn_n, "tracked": len(info)},
           "views": views, "rotation": {k: rot(v) for k, v in views.items()},
           "explain": {"heat": "資金熱度＝量能倍數 ×（上漲股成交占比 − 下跌股成交占比）。正數越大＝比平常多的錢湧進且多在漲；負數＝錢多但在跌。",
                       "vol_ratio": "量能倍數＝這個族群今天占全市場成交金額的比重 ÷ 近 20 日平常比重。2 倍＝比平常多吸一倍的錢。",
                       "int_delta": "近一段時間的變化＝最近這一段（約 10～20 分鐘）族群占全市場成交比重，比今天稍早多幾個百分點；正＝資金正在流入。",
                       "d5_delta": "和近 5 日比＝今天成交比重 − 近 5 日平均比重（百分點）。",
                       "core": "題材族群的熱度、量能、漲跌中位數只用「核心股」計算；一檔股票只當一個題材的核心。「相關股」（core=false）只列出參考，不計入族群數字，避免同一檔的行情重複灌進好幾個題材。",
                       "note": "盤中沒有公開的買賣方明細，這裡用即時成交量 × 價格推估成交金額、用漲跌判斷方向，是推估不是精確資金流；只做顯示與記錄，不是買賣訊號。"}}
    snaps.append({"t": hm, "s": cur, "g": {k: [[r["name"], r["share"], r["heat"], r["int_delta"], r["chg_med"]] for r in v] for k, v in views.items()}})
    with gzip.open(os.path.join(sd, hm_key + ".json.gz"), "wt", encoding="utf-8") as f: json.dump(snaps[-1], f, ensure_ascii=False, separators=(",", ":"))
    hp = os.path.join(a.state, "history.json"); H = json.load(open(hp, encoding="utf-8")) if os.path.exists(hp) else {}
    H[qday] = {"t": hm, "g": snaps[-1]["g"], "market": res["market"]}; json.dump(H, open(hp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.makedirs(os.path.join(a.state, "app"), exist_ok=True)
    json.dump(res, open(os.path.join(a.state, "app", "intraday.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("完成", res["updated"], res["session"], "｜產業", len(views["industry"]), "｜題材", len(views["theme"]), "｜", res["rotation"]["theme"]["headline"])


if __name__ == "__main__":
    main()
