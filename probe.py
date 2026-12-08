#!/usr/bin/env python3
"""階段 1-1：測試 22:00 影片需要的新資料源，能不能從 GitHub（國外 IP）抓到。
只印出結果，不產生影片、不改任何檔案。

用法：python probe.py [YYYY-MM-DD]
"""
import datetime as dt, io, json, re, sys, time

import pandas as pd
import requests

TZ = dt.timezone(dt.timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (tw-option-diary probe)"}
TAIFEX = "https://www.taifex.com.tw"
arg = sys.argv[1].strip() if len(sys.argv) > 1 else ""
day = dt.date.fromisoformat(arg) if arg else dt.datetime.now(TZ).date()
ymd, slash = day.strftime("%Y%m%d"), day.strftime("%Y/%m/%d")
results = []
print(f"測試日期 {day}，執行時間（台北）{dt.datetime.now(TZ):%Y-%m-%d %H:%M:%S}")


def test(name):
    def run(fn):
        t0 = time.time()
        try:
            status, msg = "OK", fn()
        except Exception as e:  # noqa
            status, msg = "FAIL", f"{type(e).__name__}: {e}"[:400]
        results.append((status, name))
        print(f"\n========== [{status}] {name}（{time.time() - t0:.1f} 秒）\n{msg}")
        return fn
    return run


def twse(path, **params):
    j = requests.get("https://www.twse.com.tw" + path, params={**params, "response": "json"},
                     headers=UA, timeout=30).json()
    if j.get("stat") != "OK":
        raise RuntimeError(f"stat={j.get('stat')}（可能尚未公布或休市）")
    return j


def dump_twse(j, rows=8):
    out = []
    tables = j.get("tables") or [{"title": j.get("title"), "fields": j.get("fields"), "data": j.get("data")}]
    for t in tables:
        if not t.get("data"):
            continue
        out.append(f"【{t.get('title')}】欄位：{t.get('fields')}")
        out += ["  " + " | ".join(map(str, r)) for r in t["data"][:rows]]
    return "\n".join(out)


def taifex_csv(path, data):
    r = requests.post(TAIFEX + path, data=data, headers=UA, timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.content.decode("cp950", errors="ignore")), index_col=False, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    return df.apply(lambda s: s.astype(str).str.strip())


def col(df, *keys):
    return next(c for c in df.columns if all(k in c for k in keys))


# ---------------------------------------------------------------- 現貨
@test("證交所 三大法人買賣超（BFI82U）")
def _():
    return dump_twse(twse("/rwd/zh/fund/BFI82U", type="day", dayDate=ymd))


@test("證交所 融資融券彙總（MI_MARGN，看融資餘額和公布時間）")
def _():
    return dump_twse(twse("/rwd/zh/marginTrading/MI_MARGN", date=ymd, selectType="MS"))


# ---------------------------------------------------------------- 期貨、選擇權
@test("期交所 台指期：收盤價 vs 結算價（一般＋盤後）")
def _():
    df = taifex_csv("/cht/3/dlFutDataDown", {"down_type": "1", "commodity_id": "TX", "commodity_id2": "",
                                             "queryStartDate": slash, "queryEndDate": slash})
    sub = df[df[col(df, "契約")] == "TX"].head(6)
    return f"欄位：{list(df.columns)}\n" + sub.to_string(index=False)


@test("期交所 選擇權：有哪些到期別（找週選代號）")
def _():
    df = taifex_csv("/cht/3/dlOptDataDown", {"down_type": "1", "commodity_id": "TXO", "commodity_id2": "",
                                             "queryStartDate": slash, "queryEndDate": slash})
    s = df[df[col(df, "交易時段")] == "一般"]
    m, oi = col(df, "到期月份"), col(df, "未沖銷")
    s = s.assign(_oi=pd.to_numeric(s[oi].str.replace(",", ""), errors="coerce"))
    g = s.groupby(m)["_oi"].sum().sort_index()
    return "到期別 → 全部履約價未平倉合計\n" + "\n".join(f"  {k}: {int(v):,} 口" for k, v in g.items())


@test("期交所 台指 VIX 頁面（找正確的抓法）")
def _():
    out = []
    for p in ("/cht/7/vixDaily3MNew", "/cht/7/vixMinNew"):
        r = requests.get(TAIFEX + p, headers=UA, timeout=30)
        links = sorted(set(re.findall(r'["\']([^"\']*(?:vix|VIX)[^"\']*\.(?:txt|csv|zip))["\']', r.text)))[:8]
        out.append(f"{p} → HTTP {r.status_code}，{len(r.text):,} 字；檔案連結：{links or '沒有'}")
        try:
            for t in pd.read_html(io.StringIO(r.text))[:2]:
                out.append(t.head(4).to_string())
        except Exception as e:  # noqa
            out.append(f"  read_html：{e}")
    return "\n".join(out)


@test("期交所 MIS 夜盤即時報價（15:00～22:00 走勢用）")
def _():
    body = {"MarketType": "1", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
            "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    r = requests.post("https://mis.taifex.com.tw/futures/api/getQuoteList", json=body, headers=UA, timeout=30)
    j = r.json()
    rows = (j.get("RtData") or {}).get("QuoteList") or []
    return f"HTTP {r.status_code}，{len(rows)} 筆\n" + json.dumps(rows[:2], ensure_ascii=False)[:1200]


# ---------------------------------------------------------------- 國際
@test("Yahoo 美股期貨盤前、台積電 ADR、輝達")
def _():
    out = []
    for s in ("ES=F", "NQ=F", "YM=F", "^SOX", "TSM", "NVDA"):
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}",
                         params={"range": "1d", "interval": "5m", "includePrePost": "true"}, headers=UA, timeout=30)
        if r.status_code != 200:
            out.append(f"  {s}: HTTP {r.status_code}")
            continue
        m = r.json()["chart"]["result"][0]["meta"]
        out.append(f"  {s}: 現價 {m.get('regularMarketPrice')}，前收 {m.get('chartPreviousClose')}，"
                   f"時間 {dt.datetime.fromtimestamp(m.get('regularMarketTime', 0), TZ):%m/%d %H:%M}")
    return "\n".join(out)


@test("Yahoo 長期日線（三週期燈號用：加權、0050、006208）")
def _():
    out = []
    for s in ("^TWII", "0050.TW", "006208.TW"):
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}",
                         params={"range": "5y", "interval": "1d"}, headers=UA, timeout=30)
        if r.status_code != 200:
            out.append(f"  {s}: HTTP {r.status_code}")
            continue
        res = r.json()["chart"]["result"][0]
        ts, close = res["timestamp"], res["indicators"]["quote"][0]["close"]
        out.append(f"  {s}: {len(ts)} 根日 K，從 {dt.datetime.fromtimestamp(ts[0], TZ):%Y-%m-%d} "
                   f"到 {dt.datetime.fromtimestamp(ts[-1], TZ):%Y-%m-%d}，最後收盤 {close[-1]}")
    return "\n".join(out)


@test("美國經濟數據行事曆（預測值、前值、實際值）")
def _():
    r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", headers=UA, timeout=30)
    r.raise_for_status()
    us = [e for e in r.json() if e.get("country") == "USD"]
    keys = sorted({k for e in us for k in e})
    lines = [f"本週美國事件 {len(us)} 筆；欄位：{keys}"]
    lines += [f"  {e.get('date')} [{e.get('impact')}] {e.get('title')}｜實際 {e.get('actual', '（無此欄）')}"
              f"／預測 {e.get('forecast')}／前值 {e.get('previous')}" for e in us if e.get("impact") == "High"][:10]
    return "\n".join(lines)


print("\n\n================ 總結 ================")
for s, n in results:
    print(f"{'✅' if s == 'OK' else '❌'} {n}")
