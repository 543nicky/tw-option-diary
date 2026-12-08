#!/usr/bin/env python3
"""階段 1-1 第二輪：補測第一輪還沒解決的資料源。
只印出結果，不產生影片、不改任何檔案。請在 22:00 左右執行。

用法：python probe.py [YYYY-MM-DD]
"""
import datetime as dt, io, json, sys, time

import pandas as pd
import requests

TZ = dt.timezone(dt.timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36"}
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


def taifex_csv(path, data):
    r = requests.post(TAIFEX + path, data=data, headers=UA, timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.content.decode("cp950", errors="ignore")), index_col=False, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    return df.apply(lambda s: s.astype(str).str.strip())


def col(df, *keys):
    return next(c for c in df.columns if all(k in c for k in keys))


@test("證交所 融資融券彙總（MI_MARGN）：這個時間公布了沒")
def _():
    j = requests.get("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",
                     params={"date": ymd, "selectType": "MS", "response": "json"}, headers=UA, timeout=30).json()
    if j.get("stat") != "OK":
        raise RuntimeError(f"stat={j.get('stat')}（尚未公布）")
    out = []
    for t in j.get("tables") or [j]:
        if t.get("data"):
            out.append(f"【{t.get('title')}】欄位：{t.get('fields')}")
            out += ["  " + " | ".join(map(str, r)) for r in t["data"][:6]]
    return "\n".join(out)


@test("期交所 台指 VIX 月檔（log2data/YYYYMMnew.txt）")
def _():
    r = requests.get(f"{TAIFEX}/file/taifex/Dailydownload/vix/log2data/{day:%Y%m}new.txt", headers=UA, timeout=30)
    r.raise_for_status()
    text = r.content.decode("cp950", errors="ignore")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return f"{len(lines):,} 行\n前 5 行：\n" + "\n".join(lines[:5]) + "\n最後 5 行：\n" + "\n".join(lines[-5:])


@test("選擇權 第一大和第二大＋口數增減（月選、週三週選、週五週選）")
def _():
    df = taifex_csv("/cht/3/dlOptDataDown", {"down_type": "1", "commodity_id": "TXO", "commodity_id2": "",
                                             "queryStartDate": fmt7(day), "queryEndDate": slash})
    d, m, k, cp, oi = (col(df, "交易日期"), col(df, "到期月份"), col(df, "履約價"), col(df, "買賣權"),
                       col(df, "未沖銷"))
    df = df[df[col(df, "交易時段")] == "一般"].copy()
    df["k"] = pd.to_numeric(df[k], errors="coerce")
    df["oi"] = pd.to_numeric(df[oi].str.replace(",", ""), errors="coerce").fillna(0).astype(int)
    df["side"] = df[cp].map(lambda s: "Call" if "買" in s else "Put")
    dates = sorted(df[d].unique())
    today, prev = dates[-1], dates[-2]
    y = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/^TWII", params={"range": "5d", "interval": "1d"},
                     headers=UA, timeout=30).json()["chart"]["result"][0]["meta"]
    spot = y["regularMarketPrice"]
    out = [f"今天 {today}，前一交易日 {prev}，中心點 {spot:,.0f}（±3,000 點）"]
    for c in sorted(df[df[d] == today][m].unique()):
        if c[:6] != f"{day:%Y%m}":
            continue
        out.append(f"【{c}】")
        for side, rng in (("Call", (spot, spot + 3000)), ("Put", (spot - 3000, spot))):
            t = df[(df[m] == c) & (df[d] == today) & (df.side == side) & df.k.between(*rng)]
            p = df[(df[m] == c) & (df[d] == prev) & (df.side == side)].set_index("k")["oi"]
            for i, (_, r) in enumerate(t.nlargest(2, "oi").iterrows(), 1):
                chg = r.oi - p.get(r.k, 0)
                out.append(f"  {'壓力' if side == 'Call' else '支撐'} {'①②'[i - 1]} {r.k:,.0f}"
                           f"（{side} {r.oi:,} 口，{'+' if chg >= 0 else '−'}{abs(chg):,}）")
    return "\n".join(out)


def fmt7(x):
    return (x - dt.timedelta(days=7)).strftime("%Y/%m/%d")


@test("期交所 MIS 夜盤：近月台指期開高低現價")
def _():
    body = {"MarketType": "1", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
            "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    rows = requests.post("https://mis.taifex.com.tw/futures/api/getQuoteList", json=body, headers=UA,
                         timeout=30).json()["RtData"]["QuoteList"]
    keep = ("DispCName", "COpenPrice", "CHighPrice", "CLowPrice", "CLastPrice", "CRefPrice", "CDiff",
            "CTotalVolume", "CDate", "CTime")
    return "\n".join("  " + json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False) for r in rows[:3])


@test("Yahoo 盤前最後一筆（台積電 ADR、輝達）")
def _():
    out = []
    for s in ("TSM", "NVDA", "ES=F", "NQ=F"):
        j = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}",
                         params={"range": "1d", "interval": "1m", "includePrePost": "true"}, headers=UA,
                         timeout=30).json()["chart"]["result"][0]
        ts, cl = j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or []
        last = [(t, c) for t, c in zip(ts, cl) if c is not None]
        meta = j["meta"]
        if last:
            t, c = last[-1]
            out.append(f"  {s}: 最後一筆 {c:.2f}（台北 {dt.datetime.fromtimestamp(t, TZ):%m/%d %H:%M}），"
                       f"前一常規盤收盤 {meta.get('chartPreviousClose') or meta.get('previousClose')}")
        else:
            out.append(f"  {s}: 今天還沒有分 K")
    return "\n".join(out)


@test("Nasdaq 經濟行事曆（找『實際值』）")
def _():
    out = []
    for dd in (day, day + dt.timedelta(days=2)):
        r = requests.get("https://api.nasdaq.com/api/calendar/economicevents", params={"date": f"{dd}"},
                         headers={**UA, "Accept": "application/json"}, timeout=30)
        rows = ((r.json().get("data") or {}).get("rows")) or []
        us = [x for x in rows if "United States" in str(x.get("country"))]
        out.append(f"{dd}：HTTP {r.status_code}，全部 {len(rows)} 筆，美國 {len(us)} 筆；欄位 {list(rows[0]) if rows else '—'}")
        out += [f"  {x.get('gmt')} {x.get('eventName')}｜實際 {x.get('actual')}／預測 {x.get('consensus')}"
                f"／前值 {x.get('previous')}" for x in us[:12]]
    return "\n".join(out)


print("\n\n================ 總結 ================")
for s, n in results:
    print(f"{'✅' if s == 'OK' else '❌'} {n}")
