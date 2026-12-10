#!/usr/bin/env python3
"""階段 4-1：測試 10:30、13:00 盤中影片和 13:10 私人推播需要的資料源。
只印結果，不產生影片、不改任何檔案。要在台股盤中（09:00～13:30）手動執行才有意義。

用法：python -u probe_intraday.py
"""
import datetime as dt
import json
import time
from zoneinfo import ZoneInfo

import requests

TZ = dt.timezone(dt.timedelta(hours=8))
ET = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36"}
NOW = dt.datetime.now(TZ)
TODAY = NOW.date()
results = []
S = requests.Session()
S.headers.update(UA)
print(f"執行時間（台北）{NOW:%Y-%m-%d %H:%M:%S}，美東 {NOW.astimezone(ET):%m/%d %H:%M}")


def test(name):
    def run(fn):
        t0 = time.time()
        try:
            status, msg = "OK", fn()
        except Exception as e:  # noqa
            status, msg = "FAIL", f"{type(e).__name__}: {e}"[:500]
        results.append((status, name))
        print(f"\n========== [{status}] {name}（{time.time() - t0:.1f} 秒）\n{msg}", flush=True)
        return fn
    return run


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def twse(path, **params):
    params["response"] = "json"
    r = S.get("https://www.twse.com.tw/rwd/zh/" + path, params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def roc(s):
    y, m, d = s.strip().split("/")
    return dt.date(int(y) + 1911, int(m), int(d))


def mis(codes):
    """證交所 MIS 即時報價。codes 例如 ["tse_t00.tw", "tse_2330.tw"]"""
    r = S.get("https://mis.twse.com.tw/stock/api/getStockInfo.jsp",
              params={"ex_ch": "|".join(codes), "json": "1", "delay": "0", "_": int(time.time() * 1000)},
              headers={"Referer": "https://mis.twse.com.tw/stock/index.jsp"}, timeout=30)
    r.raise_for_status()
    j = r.json()
    if j.get("rtcode") != "0000":
        raise RuntimeError(f"rtcode={j.get('rtcode')} {j.get('rtmessage')}")
    return j.get("msgArray", [])


def tpe(ts):
    return dt.datetime.fromtimestamp(ts, TZ).strftime("%m/%d %H:%M")


# 前 6 個交易日（FMTQIK 每月表）——後面幾個測試會用到
DAYS = []
try:
    rows = []
    for m in (TODAY.replace(day=1) - dt.timedelta(days=1), TODAY):
        rows += twse("afterTrading/FMTQIK", date=m.strftime("%Y%m01")).get("data", [])
    DAYS = [(roc(r[0]), num(r[2]) / 1e8) for r in rows if roc(r[0]) < TODAY][-6:]
    print("前幾個交易日（全日成交值，億元）：", [(f"{d:%m/%d}", round(v)) for d, v in DAYS])
except Exception as e:  # noqa
    print("FMTQIK 讀不到：", repr(e))

try:
    S.get("https://mis.twse.com.tw/stock/index.jsp", timeout=30)  # 先拿 cookie
except Exception as e:  # noqa
    print("MIS 首頁連不到：", repr(e)[:200])


@test("① 證交所 MIS（GitHub 國外 IP 抓不抓得到）：加權、櫃買、0050、006208、00631L、台積電")
def _():
    rows = mis(["tse_t00.tw", "otc_o00.tw", "tse_0050.tw", "tse_006208.tw", "tse_00631L.tw", "tse_2330.tw"])
    out = []
    for r in rows:
        out.append(f"  {r.get('c')} {r.get('n')}: 現 {r.get('z')} 開 {r.get('o')} 高 {r.get('h')} 低 {r.get('l')} "
                   f"昨收 {r.get('y')} 量 v={r.get('v')} tv={r.get('tv')} 時間 {r.get('t')} {r.get('d')}")
    out.append("  加權指數原始欄位：" + json.dumps(rows[0], ensure_ascii=False)[:900] if rows else "  沒有資料")
    return "\n".join(out)


@test("② 期交所 MIS 日盤：台指期近月 → 期現貨價差")
def _():
    body = {"MarketType": "0", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
            "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    rows = S.post("https://mis.taifex.com.tw/futures/api/getQuoteList", json=body, timeout=30).json()["RtData"]["QuoteList"]
    futs = [r for r in rows if str(r.get("SymbolID", "")).startswith("TXF") and num(r.get("CLastPrice"))]
    r = max(futs, key=lambda x: num(x.get("CTotalVolume")) or 0)
    spot = num(mis(["tse_t00.tw"])[0].get("z"))
    last = num(r["CLastPrice"])
    return (f"  {r.get('DispCName')} {r.get('SymbolID')}: 現 {last} 開 {r.get('COpenPrice')} 高 {r.get('CHighPrice')} "
            f"低 {r.get('CLowPrice')} 參考價 {r.get('CRefPrice')} 量 {r.get('CTotalVolume')} 時間 {r.get('CTime')}\n"
            f"  加權 {spot} → 價差 {last - spot:+.0f} 點" if spot else "  加權現價取不到（z 是 -）")


@test("③ MI_5MINS 今天＋MIS 加權的 m、r 欄位：m、r 是不是累計成交金額／筆數")
def _():
    t = mis(["tse_t00.tw"])[0]
    out = [f"  MIS 加權 {t.get('t')}：m={t.get('m')} r={t.get('r')}"]
    j = twse("afterTrading/MI_5MINS", date=TODAY.strftime("%Y%m%d"))
    data = j.get("data") or []
    if not data:
        out.append(f"  MI_5MINS 今天：stat={j.get('stat')}（盤中沒有，收盤後才公布）")
        return "\n".join(out)
    out.append(f"  欄位 {j.get('fields')}，筆數 {len(data)}")
    for hm in ("11:04:05", t.get("t") or "13:30:00"):
        at = [r for r in data if r[0] <= hm]
        if at:
            out.append(f"  {hm} 對應列：{at[-1]}")
    out.append(f"  最後一筆：{data[-1]}")
    return "\n".join(out)


@test("④ MI_5MINS 前 5 個交易日：同一時間的累計成交金額（推估全日量用）")
def _():
    hm = NOW.strftime("%H:%M:%S")
    out = []
    if NOW.hour >= 14:
        hm = "11:04:05"  # 收盤後執行時，改看 12/10 第一次測試的時間點
    for d, full in DAYS[-5:]:
        data = twse("afterTrading/MI_5MINS", date=d.strftime("%Y%m%d")).get("data") or []
        at = [r for r in data if r[0] <= hm]
        if not at:
            out.append(f"  {d:%m/%d}: 沒有資料")
            continue
        v = num(at[-1][-1]) / 100  # 百萬元 → 億元
        out.append(f"  {d:%m/%d} {at[-1][0]} 累計 {v:,.0f} 億／全日 {full:,.0f} 億（占 {v / full:.0%}）")
        time.sleep(2)
    return "\n".join(out)


@test("⑤ MI_5MINS_INDEX 今天：加權與各類股指數（開盤區間、類股輪動）")
def _():
    j = twse("TAIEX/MI_5MINS_INDEX", date=TODAY.strftime("%Y%m%d"))
    data = j.get("data") or []
    if not data:
        raise LookupError(f"stat={j.get('stat')}，今天沒有資料（可能盤後才公布）")
    f = j.get("fields")
    first30 = [r for r in data if r[0] <= "09:30:00"]
    hi = max(num(r[1]) for r in first30)
    lo = min(num(r[1]) for r in first30)
    return (f"  欄位（{len(f)}）：{f}\n  筆數 {len(data)}，最後 {data[-1][0]}\n"
            f"  9:00～9:30 加權 高 {hi:,.0f} 低 {lo:,.0f}\n  最後一筆前 6 欄 {data[-1][:6]}")


@test("⑥ MIS 全上市股票分批報價：漲跌家數、類股、13:10 個股量")
def _():
    j = twse("afterTrading/MI_INDEX", date=DAYS[-1][0].strftime("%Y%m%d"), type="ALLBUT0999")
    tab = max((t for t in j.get("tables", []) if "證券代號" in (t.get("fields") or [])), key=lambda t: len(t["data"]))
    codes = [r[0].strip() for r in tab["data"] if len(r[0].strip()) == 4 and r[0].strip().isdigit()]
    up = down = flat = none = 0
    t0, n_req, fails = time.time(), 0, 0
    sample = None
    for i in range(0, len(codes), 50):
        try:
            rows = mis([f"tse_{c}.tw" for c in codes[i:i + 50]])
        except Exception as e:  # noqa
            fails += 1
            print("   批次失敗", i, repr(e)[:120])
            continue
        n_req += 1
        for r in rows:
            z, y = num(r.get("z")), num(r.get("y"))
            if z is None:  # 最近沒成交時 z 是 "-"，用最佳買價代替
                b = str(r.get("b") or "").split("_")[0]
                z = num(b)
            if z is None or y is None:
                none += 1
            elif z > y:
                up += 1
            elif z < y:
                down += 1
            else:
                flat += 1
            if r.get("c") == "2330":
                sample = r
        time.sleep(0.5)
    return (f"  代號 {len(codes)} 檔，{n_req} 次請求成功、{fails} 次失敗，{time.time() - t0:.0f} 秒\n"
            f"  上漲 {up}、下跌 {down}、平盤 {flat}、無價 {none}\n"
            f"  2330 原始：{json.dumps(sample, ensure_ascii=False)[:600] if sample else '沒有'}")


@test("⑦ Yahoo 1 分 K：加權（開盤區間備援）、新台幣、亞股")
def _():
    out = []
    for s in ("^TWII", "TWD=X", "^N225", "^KS11", "^HSI", "000001.SS"):
        j = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}",
                  params={"range": "1d", "interval": "1m"}, timeout=30).json()["chart"]["result"][0]
        pts = [(t, c) for t, c in zip(j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or []) if c]
        m = j["meta"]
        if not pts:
            out.append(f"  {s}: 沒有 1 分 K")
            continue
        out.append(f"  {s}: {len(pts)} 根，第一根 {tpe(pts[0][0])}，最後 {tpe(pts[-1][0])} = {pts[-1][1]:,.3f}，"
                   f"前收 {m.get('chartPreviousClose')}（{(pts[-1][1] / m['chartPreviousClose'] - 1) * 100:+.2f}%）")
    return "\n".join(out)


@test("⑧ 美股夜盤（Nasdaq 23 小時交易）：台積電 ADR、輝達、指數期貨，Yahoo 看不看得到")
def _():
    out = []
    for s in ("TSM", "NVDA", "ES=F", "NQ=F"):
        j = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s}",
                  params={"range": "1d", "interval": "1m", "includePrePost": "true"}, timeout=30).json()["chart"]["result"][0]
        pts = [(t, c) for t, c in zip(j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or []) if c]
        m = j["meta"]
        last = pts[-1] if pts else (0, None)
        out.append(f"  {s}: 最後一筆 {tpe(last[0])}（美東 {dt.datetime.fromtimestamp(last[0], ET):%m/%d %H:%M}）= {last[1]}，"
                   f"前收 {m.get('chartPreviousClose')}，regularMarketTime {tpe(m.get('regularMarketTime', 0))}")
    j = S.get("https://query1.finance.yahoo.com/v7/finance/quote", params={"symbols": "TSM,NVDA"}, timeout=30)
    out.append(f"  v7 quote（overnight 欄位）：HTTP {j.status_code} {j.text[:300]}")
    return "\n".join(out)


@test("⑨ MIS 類股指數代號（tse_t01～t45）：盤中類股輪動")
def _():
    rows = mis([f"tse_t{i:02d}.tw" for i in range(1, 46)])
    out = [f"  {r.get('c')} {r.get('n')}: 現 {r.get('z')} 昨收 {r.get('y')}" for r in rows]
    rows2 = mis(["tse_t011.tw", "tse_t013.tw", "tse_t017.tw", "tse_t024.tw", "tse_t028.tw", "tse_IX0010.tw"])
    out += [f"  （其他格式）{r.get('c')} {r.get('n')}: 現 {r.get('z')}" for r in rows2]
    return f"  找到 {len(rows) + len(rows2)} 個\n" + "\n".join(out)


@test("⑩ Nasdaq 報價 API：台積電 ADR、輝達的美股夜盤（overnight）價格")
def _():
    out = []
    for s_ in ("TSM", "NVDA"):
        j = S.get(f"https://api.nasdaq.com/api/quote/{s_}/info", params={"assetclass": "stocks"},
                  headers={"Accept": "application/json", "Origin": "https://www.nasdaq.com",
                           "Referer": "https://www.nasdaq.com/"}, timeout=30).json().get("data") or {}
        out.append(f"  {s_}: marketStatus={j.get('marketStatus')}\n    primary={json.dumps(j.get('primaryData'), ensure_ascii=False)[:400]}"
                   f"\n    secondary={json.dumps(j.get('secondaryData'), ensure_ascii=False)[:400]}")
    return "\n".join(out)


print("\n\n========== 總結")
for s, n in results:
    print(f"  {'✅' if s == 'OK' else '❌'} {n}")
