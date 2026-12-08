#!/usr/bin/env python3
"""階段 2-1：測試 07:00 影片需要的資料源。只印結果，不產生影片、不改任何檔案。
排程每個交易日台北 07:00 自動跑；也可以手動執行。

用法：python probe_morning.py [YYYY-MM-DD]
"""
import datetime as dt
import io
import json
import sys
import time
from zoneinfo import ZoneInfo

import pandas as pd
import requests

TZ = dt.timezone(dt.timedelta(hours=8))
ET = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36"}
TAIFEX = "https://www.taifex.com.tw"
NOW = dt.datetime.now(TZ)
arg = sys.argv[1].strip() if len(sys.argv) > 1 else ""
day = dt.date.fromisoformat(arg) if arg else NOW.date()
results = []
print(f"測試日期 {day}，執行時間（台北）{NOW:%Y-%m-%d %H:%M:%S}，美東 {NOW.astimezone(ET):%m/%d %H:%M}")


def fmt7(x):
    return (x - dt.timedelta(days=7)).strftime("%Y/%m/%d")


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


def chart(sym, **params):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", params=params, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()["chart"]["result"][0]


def taifex_csv(path, data):
    r = requests.post(TAIFEX + path, data=data, headers=UA, timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.content.decode("cp950", errors="ignore")), index_col=False, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    return df.apply(lambda s: s.astype(str).str.strip())


def tpe(ts):
    return dt.datetime.fromtimestamp(ts, TZ).strftime("%m/%d %H:%M")


@test("美股常規盤收盤（日 K 最後兩根）：23 小時交易後，07:00 拿到的是不是 16:00 收盤")
def _():
    out = []
    for s in ("^GSPC", "^IXIC", "^DJI", "^SOX", "TSM", "NVDA"):
        j = chart(s, range="5d", interval="1d")
        ts, cl = j["timestamp"], j["indicators"]["quote"][0]["close"]
        m = j["meta"]
        bars = "；".join(f"{tpe(t)} 收 {c:,.2f}" for t, c in list(zip(ts, cl))[-2:] if c)
        out.append(f"  {s}: {bars}｜meta 現價 {m.get('regularMarketPrice')}（{tpe(m.get('regularMarketTime', 0))}）"
                   f" 前收 {m.get('chartPreviousClose')}")
    return "\n".join(out)


@test("美股盤後／夜盤最後一筆（1 分 K 含盤前盤後）")
def _():
    out = []
    for s in ("TSM", "NVDA", "ES=F", "NQ=F"):
        j = chart(s, range="1d", interval="1m", includePrePost="true")
        pts = [(t, c) for t, c in zip(j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or []) if c]
        out.append(f"  {s}: " + (f"最後一筆 {pts[-1][1]:,.2f}（{tpe(pts[-1][0])}）" if pts else "沒有分 K"))
    return "\n".join(out)


@test("全球指標（美元指數、美債、黃金、白銀、原油、VIX、新台幣）")
def _():
    out = []
    for s, name in (("DX-Y.NYB", "美元指數"), ("^TNX", "美債10年殖利率"), ("GC=F", "黃金"), ("SI=F", "白銀"),
                    ("CL=F", "WTI 原油"), ("BZ=F", "布蘭特原油"), ("^VIX", "美股 VIX"), ("TWD=X", "美元兌新台幣")):
        try:
            m = chart(s, range="5d", interval="1d")["meta"]
            p, pc = m.get("regularMarketPrice"), m.get("chartPreviousClose")
            out.append(f"  {name}（{s}）: {p}，前收 {pc}，"
                       f"{(p / pc - 1) * 100:+.2f}%，時間 {tpe(m.get('regularMarketTime', 0))}")
        except Exception as e:  # noqa
            out.append(f"  {name}（{s}）: 失敗 {e}")
    return "\n".join(out)


@test("期交所下載檔：07:00 有沒有剛收的夜盤（盤後）那一列")
def _():
    df = taifex_csv("/cht/3/dlFutDataDown", {"down_type": "1", "commodity_id": "TX", "commodity_id2": "",
                                             "queryStartDate": fmt7(day), "queryEndDate": day.strftime("%Y/%m/%d")})
    c = next(x for x in df.columns if "契約" in x)
    m = next(x for x in df.columns if "到期月份" in x)
    sub = df[(df[c] == "TX") & df[m].str.fullmatch(r"\d{6}")]
    keep = [x for x in sub.columns if any(k in x for k in ("交易日期", "到期", "開盤", "最高", "最低", "收盤", "漲跌價",
                                                          "結算", "交易時段"))]
    return sub[keep].tail(8).to_string(index=False)


@test("期交所 MIS：夜盤收盤（05:00）後還看不看得到開高低收")
def _():
    body = {"MarketType": "1", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
            "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    rows = requests.post("https://mis.taifex.com.tw/futures/api/getQuoteList", json=body, headers=UA,
                         timeout=30).json()["RtData"]["QuoteList"]
    keep = ("DispCName", "COpenPrice", "CHighPrice", "CLowPrice", "CLastPrice", "CRefPrice", "CDiff",
            "CTotalVolume", "CDate", "CTime")
    return "\n".join("  " + json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False) for r in rows[:3])


@test("台積電 ADR 折溢價（ADR × 匯率 ÷ 5 對 2330 收盤）")
def _():
    adr = chart("TSM", range="5d", interval="1d")["meta"]["regularMarketPrice"]
    fx = chart("TWD=X", range="5d", interval="1d")["meta"]["regularMarketPrice"]
    tw = chart("2330.TW", range="5d", interval="1d")["meta"]
    tw_close = tw["regularMarketPrice"]
    eq = adr * fx / 5
    return (f"  ADR {adr} × 匯率 {fx} ÷ 5 ＝ 每股 {eq:,.1f} 元；2330 收盤 {tw_close}（{tpe(tw.get('regularMarketTime', 0))}）"
            f"\n  → {'溢價' if eq > tw_close else '折價'} {(eq / tw_close - 1) * 100:+.1f}%")


@test("證交所 除權息預告表（TWT48U）")
def _():
    j = requests.get("https://www.twse.com.tw/rwd/zh/exRight/TWT48U", params={"response": "json"}, headers=UA,
                     timeout=30).json()
    if j.get("stat") != "OK":
        raise RuntimeError(j.get("stat"))
    return f"欄位：{j.get('fields')}\n" + "\n".join("  " + " | ".join(map(str, r)) for r in (j.get("data") or [])[:6])


@test("美國數據：昨晚的實際值（回顧用）＋今晚的預測（行事曆用）")
def _():
    out = []
    et_now = NOW.astimezone(ET).date()
    for dd, label in ((et_now, "昨晚（美東今天）"), (et_now + dt.timedelta(days=1), "今晚（美東明天）")):
        r = requests.get("https://api.nasdaq.com/api/calendar/economicevents", params={"date": f"{dd}"},
                         headers={**UA, "Accept": "application/json"}, timeout=30)
        rows = [x for x in ((r.json().get("data") or {}).get("rows") or []) if "United States" in str(x.get("country"))]
        out.append(f"{label} {dd}：美國 {len(rows)} 筆")
        out += [f"  {x.get('gmt')} {x.get('eventName')}｜實際 {x.get('actual')}／預測 {x.get('consensus')}"
                f"／前值 {x.get('previous')}" for x in rows if x.get("consensus") or x.get("actual") not in (None, "", "&nbsp;")][:10]
    return "\n".join(out)


@test("結算日計算")
def _():
    first = day.replace(day=1)
    third_wed = first + dt.timedelta(days=(2 - first.weekday()) % 7 + 14)
    return (f"  今天 {day}（週{'一二三四五六日'[day.weekday()]}）："
            f"{'週選結算日' if day.weekday() == 2 else '不是週選結算日'}；本月月選結算日 {third_wed}"
            f"{'（就是今天）' if day == third_wed else ''}")


print("\n\n================ 總結 ================")
for s_, n in results:
    print(f"{'✅' if s_ == 'OK' else '❌'} {n}")
