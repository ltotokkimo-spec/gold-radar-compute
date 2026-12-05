"""每日全市場資料抓取（證交所、櫃買）：上市／上櫃的行情與三大法人。
欄位解析對照公開的證交所／櫃買資料格式。

安全設計（證交所會擋 GitHub 的機器，2026-12-05 實測）：
- 每個網站有最小間隔（證交所 3 秒、櫃買 1.5 秒）。
- 遇到轉址（307）或連線被中斷，連續 3 次就視為被封鎖，立刻停止、不再多打（BlockedError）。
- 有「分鐘預算」：超過就乾淨地停下來，下次接續（避免用光 GitHub 分鐘數）。
- 已抓過的日子存成 gzip JSON，重跑會自動跳過。休市日存空標記。
"""
from __future__ import annotations

import gzip
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable

UA = "Mozilla/5.0 (compatible; market-data-fetcher/1.0)"
GAP = {"twse": 3.0, "tpex": 1.5}

_COMMON = re.compile(r"^[1-9]\d{3}$")
_ETF = re.compile(r"^00\d{2,4}[A-Z]?$")


def is_tradable(code: str) -> bool:
    return bool(_COMMON.match(code) or _ETF.match(code))


def num(x) -> float:
    s = str(x).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return float("nan")


# ------------------------------ 解析（對照 tw.ts） ------------------------------
def parse_twse_quotes(j: dict) -> list[dict] | None:
    if not j or j.get("stat") != "OK" or not isinstance(j.get("tables"), list):
        return None
    table = next((t for t in j["tables"] if isinstance(t, dict) and "證券代號" in (t.get("fields") or [])
                  and "收盤價" in (t.get("fields") or [])), None)
    if not table:
        return None
    f = table["fields"].index
    iCode, iName, iVol, iVal = f("證券代號"), f("證券名稱"), f("成交股數"), f("成交金額")
    iO, iH, iL, iC = f("開盤價"), f("最高價"), f("最低價"), f("收盤價")
    out = []
    for r in table.get("data") or []:
        code = str(r[iCode]).strip()
        if not is_tradable(code):
            continue
        close = num(r[iC])
        if close != close:          # 當日無成交
            continue
        out.append(dict(code=code, name=str(r[iName]).strip(), market="TWSE", open=num(r[iO]), high=num(r[iH]),
                        low=num(r[iL]), close=close, volume=num(r[iVol]), value=num(r[iVal])))
    return out


_TWSE_FLOW_ALIASES = {
    "foreign": ["外陸資買賣超股數(不含外資自營商)", "外資及陸資買賣超股數(不含外資自營商)", "外資買賣超股數"],
    "trust": ["投信買賣超股數"],
    "dealer": ["自營商買賣超股數"],
    "total": ["三大法人買賣超股數"],
}


def parse_twse_flows(j: dict) -> list[dict] | None:
    if not j or j.get("stat") != "OK" or not isinstance(j.get("fields"), list):
        return None
    fields = j["fields"]
    idx = {}
    for key, names in _TWSE_FLOW_ALIASES.items():          # 欄位名稱在不同年份可能略有不同，逐一嘗試
        idx[key] = next((fields.index(n) for n in names if n in fields), -1)
    iCode = fields.index("證券代號") if "證券代號" in fields else -1
    if iCode < 0 or any(v < 0 for v in idx.values()):
        return None
    out = []
    for r in j.get("data") or []:
        code = str(r[iCode]).strip()
        if is_tradable(code):
            out.append(dict(code=code, foreign=num(r[idx["foreign"]]), trust=num(r[idx["trust"]]),
                            dealer=num(r[idx["dealer"]]), total=num(r[idx["total"]])))
    return out


def parse_tpex_quotes(j: dict) -> list[dict] | None:
    tables = (j or {}).get("tables") or []
    t = tables[0] if tables else None
    if not t or not isinstance(t.get("fields"), list) or not t.get("data"):
        return None
    f = t["fields"]
    def ix(n): return f.index(n) if n in f else -1
    iCode, iName, iC, iChg = ix("代號"), ix("名稱"), ix("收盤"), ix("漲跌")
    iO, iH, iL, iVol, iVal = ix("開盤"), ix("最高"), ix("最低"), ix("成交股數"), ix("成交金額(元)")
    if any(i < 0 for i in (iCode, iC, iChg, iVol, iVal)):
        return None
    out = []
    for r in t["data"]:
        code = str(r[iCode]).strip()
        if not is_tradable(code):
            continue
        close = num(r[iC])
        if close != close:
            continue
        out.append(dict(code=code, name=str(r[iName]).strip(), market="TPEX", open=num(r[iO]) if iO >= 0 else float("nan"),
                        high=num(r[iH]) if iH >= 0 else float("nan"), low=num(r[iL]) if iL >= 0 else float("nan"),
                        close=close, volume=num(r[iVol]), value=num(r[iVal])))
    return out


def parse_tpex_flows(j: dict) -> list[dict] | None:
    """欄位名稱重複，依位置：外資(不含自營)超＝4、投信超＝13、自營商合計超＝22、三大法人合計＝23。"""
    tables = (j or {}).get("tables") or []
    t = tables[0] if tables else None
    if not t or not t.get("data") or not isinstance(t.get("fields"), list) or len(t["fields"]) < 24 or t["fields"][0] != "代號":
        return None
    out = []
    for r in t["data"]:
        code = str(r[0]).strip()
        if is_tradable(code):
            out.append(dict(code=code, foreign=num(r[4]), trust=num(r[13]), dealer=num(r[22]), total=num(r[23])))
    return out


# ------------------------------ 抓取 ------------------------------
class BlockedError(RuntimeError):
    """疑似被網站暫時封鎖（轉址或連線中斷連續多次）。"""


SOURCES = {
    "twse_q": ("twse", "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=ALLBUT0999&response=json", parse_twse_quotes),
    "twse_f": ("twse", "https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=ALLBUT0999&response=json", parse_twse_flows),
    "tpex_q": ("tpex", "https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={slash}&id=&response=json", parse_tpex_quotes),
    "tpex_f": ("tpex", "https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={slash}&response=json", parse_tpex_flows),
}


def day_url(src: str, d: date) -> str:
    _, tmpl, _ = SOURCES[src]
    return tmpl.format(ymd=d.strftime("%Y%m%d"), slash=urllib.parse.quote(d.strftime("%Y/%m/%d"), safe=""))


def http_get(url: str, timeout: float = 40.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


@dataclass
class Fetcher:
    cache_dir: str
    get: Callable[[str], str] = http_get
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    budget_sec: float = float("inf")
    max_blocked: int = 3

    def __post_init__(self):
        self._last = {"twse": 0.0, "tpex": 0.0}
        self._blocked = 0
        self._t0 = self.clock()

    def path(self, d: date, src: str) -> str:
        return os.path.join(self.cache_dir, d.strftime("%Y"), f"{d.strftime('%Y%m%d')}.{src}.json.gz")

    def have(self, d: date, src: str) -> bool:
        return os.path.exists(self.path(d, src))

    def out_of_budget(self) -> bool:
        return self.clock() - self._t0 >= self.budget_sec

    def _throttle(self, host: str):
        wait = GAP[host] - (self.clock() - self._last[host])
        if wait > 0:
            self.sleep(wait)
        self._last[host] = self.clock()

    def fetch_one(self, d: date, src: str) -> str:
        """回傳 'ok'／'holiday'／'cached'。被封鎖時丟 BlockedError。"""
        if self.have(d, src):
            return "cached"
        host, _, parser = SOURCES[src]
        self._throttle(host)
        try:
            text = self.get(day_url(src, d))
            self._blocked = 0
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308, 403, 429):
                self._blocked += 1
                if self._blocked >= self.max_blocked:
                    raise BlockedError(f"連續 {self._blocked} 次被轉址或拒絕（HTTP {e.code}），疑似被封鎖，停止")
                raise
            raise
        except (ConnectionError, TimeoutError, urllib.error.URLError, OSError) as e:
            self._blocked += 1
            if self._blocked >= self.max_blocked:
                raise BlockedError(f"連續 {self._blocked} 次連線失敗（{type(e).__name__}），疑似被封鎖，停止") from e
            raise
        j = json.loads(text)
        rows = parser(j)
        os.makedirs(os.path.dirname(self.path(d, src)), exist_ok=True)
        with gzip.open(self.path(d, src), "wt", encoding="utf-8") as fh:
            json.dump({"date": d.isoformat(), "rows": rows or [], "holiday": rows is None}, fh, ensure_ascii=False)
        return "holiday" if rows is None else "ok"


def weekdays(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def run_backfill(f: Fetcher, start: date, end: date, srcs=("twse_q", "twse_f", "tpex_q", "tpex_f"),
                 log: Callable[[str], None] = print) -> dict:
    """依日期由新到舊或由舊到新抓取；超過預算或被封鎖就乾淨停止。回傳統計。"""
    stats = {"ok": 0, "holiday": 0, "cached": 0, "errors": 0, "stopped": None}
    for d in weekdays(start, end):
        for src in srcs:
            if f.out_of_budget():
                stats["stopped"] = f"預算用完，停在 {d} {src}"
                log(stats["stopped"]); return stats
            try:
                r = f.fetch_one(d, src)
                stats[r] += 1
            except BlockedError as e:
                stats["stopped"] = f"{d} {src}：{e}"
                log(stats["stopped"]); return stats
            except Exception as e:           # 單日失敗：記下來，下次重跑會補
                stats["errors"] += 1
                log(f"[ERR] {d} {src} {type(e).__name__}: {str(e)[:80]}")
    return stats


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True); ap.add_argument("--end", required=True)
    ap.add_argument("--cache", default="data/raw"); ap.add_argument("--budget-min", type=float, default=300.0)
    ap.add_argument("--srcs", default="twse_q,twse_f,tpex_q,tpex_f")
    a = ap.parse_args()
    fetcher = Fetcher(a.cache, budget_sec=a.budget_min * 60)
    s = run_backfill(fetcher, datetime.strptime(a.start, "%Y-%m-%d").date(), datetime.strptime(a.end, "%Y-%m-%d").date(), srcs=tuple(a.srcs.split(",")))
    print(json.dumps(s, ensure_ascii=False))
