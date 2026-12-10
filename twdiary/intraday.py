"""10:30、13:00 盤中資料（階段 4）。只有「今天、盤中」執行才有意義。

來源（12/10 probe_intraday 測過）：
- 證交所 MIS getStockInfo.jsp：加權、櫃買、個股／ETF 即時（GitHub 國外 IP 可用）
- 期交所 MIS getQuoteList（MarketType 0＝日盤）：台指期 → 期現貨價差
- 證交所 MI_5MINS：盤中「沒有」今天的資料，只用過去 5 天同一時間（推估全日量）
- Yahoo 1 分 K：^TWII（約延遲 20 分鐘，只拿 9:00～9:30 開盤區間）、新台幣、亞股、美股期貨
- Nasdaq 報價 API：台積電 ADR、輝達夜盤（待 probe 第二輪確認；失敗就用 Yahoo 盤後價）
"""
import csv
import datetime as dt
import time
from pathlib import Path

import requests

from .common import TZ, num
from .yahoo import UA

DATA = Path(__file__).resolve().parent.parent / "data"
MIS = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp"
S = requests.Session()
S.headers.update(UA)

WATCH = [("t00", "^TWII", "加權指數"), ("0050", "0050.TW", "0050"), ("006208", "006208.TW", "006208"),
         ("00631L", "00631L.TW", "00631L"), ("2330", "2330.TW", "台積電")]
# 證交所產業別代碼（MI_INDEX type=）→ 名稱；類股的備援算法用
INDUSTRY = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織", "05": "電機機械", "06": "電器電纜",
            "08": "玻璃陶瓷", "09": "造紙", "10": "鋼鐵", "11": "橡膠", "12": "汽車", "14": "建材營造",
            "15": "航運", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨", "19": "綜合", "20": "其他",
            "21": "化學", "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦週邊", "26": "光電",
            "27": "通信網路", "28": "電子零組件", "29": "電子通路", "30": "資訊服務", "31": "其他電子",
            "35": "綠能環保", "36": "數位雲端", "37": "運動休閒", "38": "居家生活"}


# ---------------------------------------------------------------- 基本工具
def _twse(path, **params):
    params["response"] = "json"
    r = S.get("https://www.twse.com.tw/rwd/zh/" + path, params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def _roc(s):
    y, m, d = s.strip().split("/")
    return dt.date(int(y) + 1911, int(m), int(d))


_cookie = False


def mis(codes):
    """證交所 MIS 即時報價；codes 例如 ["tse_t00.tw", "tse_2330.tw"]。回傳 {代號: 原始資料}"""
    global _cookie
    if not _cookie:
        try:
            S.get("https://mis.twse.com.tw/stock/index.jsp", timeout=30)
        except Exception:  # noqa
            pass
        _cookie = True
    r = S.get(MIS, params={"ex_ch": "|".join(codes), "json": "1", "delay": "0", "_": int(time.time() * 1000)},
              headers={"Referer": "https://mis.twse.com.tw/stock/index.jsp"}, timeout=30)
    r.raise_for_status()
    j = r.json()
    if j.get("rtcode") != "0000":
        raise RuntimeError(f"MIS rtcode={j.get('rtcode')}")
    return {x.get("c"): x for x in j.get("msgArray", [])}


def price(q):
    """現價：z 是「-」（那一刻沒成交）時，用最佳買價；再沒有就用昨收。"""
    z = num(q.get("z"))
    if z is None:
        z = num(str(q.get("b") or "").split("_")[0])
    return z


def quote(q):
    z, y = price(q), num(q.get("y"))
    return {"code": q.get("c"), "name": q.get("n"), "z": z, "o": num(q.get("o")), "h": num(q.get("h")),
            "l": num(q.get("l")), "y": y, "v": num(q.get("v")), "t": q.get("t"),
            "chg": (z - y) if z and y else None, "pct": (z / y - 1) * 100 if z and y else None}


def trading_days(day, n=6):
    """今天以前最後 n 個交易日：[(日期, 全日成交值億元)]（FMTQIK 每月表）"""
    rows = []
    for m in (day.replace(day=1) - dt.timedelta(days=1), day):
        rows += _twse("afterTrading/FMTQIK", date=m.strftime("%Y%m01")).get("data", [])
    return [(_roc(r[0]), num(r[2]) / 1e8) for r in rows if _roc(r[0]) < day][-n:]


# ---------------------------------------------------------------- 各項資料（都寫進 d）
def index_now(d):
    q = mis(["tse_t00.tw", "otc_o00.tw"])
    d["idx"] = quote(q["t00"])
    d["idx_raw"] = {"m": num(q["t00"].get("m")), "r": num(q["t00"].get("r"))}
    if "o00" in q:
        d["otc"] = quote(q["o00"])
    if not d["idx"]["z"]:
        raise LookupError("MIS 沒有加權指數現價")


def futures_day(d):
    body = {"MarketType": "0", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
            "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    rows = S.post("https://mis.taifex.com.tw/futures/api/getQuoteList", json=body, timeout=30).json()["RtData"]["QuoteList"]
    futs = [r for r in rows if str(r.get("SymbolID", "")).startswith("TXF") and num(r.get("CLastPrice"))]
    r = max(futs, key=lambda x: num(x.get("CTotalVolume")) or 0)
    d["fut"] = {"name": r.get("DispCName"), "last": num(r["CLastPrice"]), "ref": num(r["CRefPrice"]),
                "high": num(r["CHighPrice"]), "low": num(r["CLowPrice"])}


def opening_range(d, day):
    """9:00～9:30 加權指數高低點（Yahoo ^TWII 1 分 K，延遲約 20 分鐘，但 9:30 前的資料 10:00 後一定有）"""
    j = S.get("https://query1.finance.yahoo.com/v8/finance/chart/^TWII", params={"range": "1d", "interval": "1m"},
              timeout=30).json()["chart"]["result"][0]
    q = j["indicators"]["quote"][0]
    hi, lo = [], []
    for t, h, l in zip(j.get("timestamp") or [], q.get("high") or [], q.get("low") or []):
        tt = dt.datetime.fromtimestamp(t, TZ)
        if tt.date() == day and tt.time() < dt.time(9, 30) and h and l:
            hi.append(h)
            lo.append(l)
    if not hi:
        raise LookupError("Yahoo 沒有今天 9:00～9:30 的 1 分 K")
    d["or"] = {"high": max(hi), "low": min(lo)}


def _mi5(day):
    return _twse("afterTrading/MI_5MINS", date=day.strftime("%Y%m%d")).get("data") or []


def volume(d, day):
    """推估成交值。盤中沒有官方累計成交值，做法：
    1. 過去 5 個交易日 MI_5MINS「同一時間」的累計值（筆數、成交量、成交金額百萬元）
    2. MIS 加權的 m、r 欄位，和上面哪一欄的大小對得上（比值 0.4～2.5），就用那一欄當「今天的活躍度」
    3. 今天累計 ≈ 活躍度比值 × 過去 5 天同時段平均成交值；推估全日 ＝ 今天累計 ÷ 過去同時段占全日的比例
    m、r 的意義等 probe 第二輪核對後，可以直接改成官方數字。"""
    hm = d["idx"]["t"] or dt.datetime.now(TZ).strftime("%H:%M:%S")
    days = d.get("days") or trading_days(day)
    past = []
    for dd, full in days[-5:]:
        rows = _mi5(dd)
        at = [r for r in rows if r[0] <= hm]
        if at:
            past.append({"day": dd, "full": full, "cnt": num(at[-1][5]), "lots": num(at[-1][6]) / 1000,
                         "val": num(at[-1][7]) / 100})
        time.sleep(1.5)
    if len(past) < 3:
        raise LookupError("過去同時段資料不足")
    avg = {k: sum(p[k] for p in past) / len(past) for k in ("cnt", "lots", "val")}
    share = sum(p["val"] / p["full"] for p in past) / len(past)
    match = None
    for col in ("val", "lots", "cnt"):  # 成交金額最優先
        for key in ("m", "r"):
            v = d["idx_raw"].get(key)
            if v and 0.4 <= v / avg[col] <= 2.5:
                match = (key, col, v / avg[col])
                break
        if match:
            break
    if not match:
        raise LookupError(f"MIS m={d['idx_raw'].get('m')} r={d['idx_raw'].get('r')} 對不上過去同時段 {avg}")
    key, col, ratio = match
    now_yi = d["idx_raw"][key] / 100 if col == "val" else ratio * avg["val"]
    avg5_full = sum(p["full"] for p in past) / len(past)
    print(f"成交值推估：MIS {key} 對上 {col}，比值 {ratio:.2f}；同時段占全日 {share:.0%}")
    d["vol"] = {"now": now_yi, "ratio": now_yi / avg["val"], "avg_same": avg["val"], "share": share,
                "proj": now_yi / share, "avg5_full": avg5_full, "exact": col == "val", "time": hm[:5]}


def _universe(prev_day):
    """前一交易日的上市股票代號（MI_INDEX ALLBUT0999，4 位數普通股）"""
    j = _twse("afterTrading/MI_INDEX", date=prev_day.strftime("%Y%m%d"), type="ALLBUT0999")
    tab = max((t for t in j.get("tables", []) if "證券代號" in (t.get("fields") or [])), key=lambda t: len(t["data"]))
    return [r[0].strip() for r in tab["data"] if len(r[0].strip()) == 4 and r[0].strip().isdigit()]


def all_quotes(d, prev_day):
    """全上市股票即時報價，50 檔一批（約 60 秒）。結果：d["quotes"] {代號: quote}、d["breadth"]"""
    codes = _universe(prev_day)
    out = {}
    for i in range(0, len(codes), 50):
        try:
            for c, q in mis([f"tse_{c}.tw" for c in codes[i:i + 50]]).items():
                out[c] = quote(q)
        except Exception as e:  # noqa
            print("MIS 批次失敗：", i, repr(e)[:100])
        time.sleep(0.4)
    if len(out) < len(codes) * 0.8:
        raise LookupError(f"只抓到 {len(out)} / {len(codes)} 檔")
    up = sum(1 for q in out.values() if q["chg"] is not None and q["chg"] > 0)
    down = sum(1 for q in out.values() if q["chg"] is not None and q["chg"] < 0)
    flat = sum(1 for q in out.values() if q["chg"] == 0)
    d["quotes"] = out
    d["breadth"] = {"up": up, "down": down, "flat": flat, "n": len(out)}


def _industry_map(prev_day):
    """代號 → 產業別。存在 data/industry.csv，一週更新一次（每個產業抓一次 MI_INDEX，約 1 分鐘）"""
    path = DATA / "industry.csv"
    if path.exists() and time.time() - path.stat().st_mtime < 7 * 86400:
        with path.open(encoding="utf-8") as fh:
            return {r["code"]: r["industry"] for r in csv.DictReader(fh)}
    m = {}
    for t, name in INDUSTRY.items():
        try:
            j = _twse("afterTrading/MI_INDEX", date=prev_day.strftime("%Y%m%d"), type=t)
            for tab in j.get("tables", []):
                if "證券代號" in (tab.get("fields") or []):
                    for r in tab["data"]:
                        c = r[0].strip()
                        if len(c) == 4 and c.isdigit():
                            m[c] = name
        except Exception as e:  # noqa
            print(f"產業別 {name} 失敗：", repr(e)[:100])
        time.sleep(1.5)
    if len(m) > 500:
        DATA.mkdir(exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["code", "industry"])
            w.writerows(sorted(m.items()))
    return m


def sectors(d, prev_day):
    """類股漲跌。先試 MIS 類股指數（tse_t01～t45，待 probe 確認代號）；
    沒有就用產業別把個股漲跌幅等權平均（只算有成交的股票）。結果：d["sectors"] = [(名稱, 漲跌%)]、d["sector_src"]"""
    rows = []
    try:
        q = mis([f"tse_t{i:02d}.tw" for i in range(1, 46)])
        for c, x in q.items():
            z, y, n = price(x), num(x.get("y")), str(x.get("n") or "")
            if z and y and "類" in n:
                rows.append((n.replace("類指數", "").replace("指數", ""), (z / y - 1) * 100))
    except Exception as e:  # noqa
        print("MIS 類股指數失敗：", repr(e)[:100])
    if len(rows) >= 10:
        d["sectors"], d["sector_src"] = sorted(rows, key=lambda x: -x[1]), "類股指數"
        return
    ind = _industry_map(prev_day)
    agg = {}
    for c, x in (d.get("quotes") or {}).items():
        if c in ind and x["pct"] is not None:
            agg.setdefault(ind[c], []).append(x["pct"])
    rows = [(k, sum(v) / len(v)) for k, v in agg.items() if len(v) >= 5]
    if not rows:
        raise LookupError("類股資料都沒有")
    d["sectors"], d["sector_src"] = sorted(rows, key=lambda x: -x[1]), "個股等權平均"


def watch(d, day):
    """關注標的：即時價＋日 K（前一天為止）的 50 日線、20 日高低點、50 日均量"""
    from . import yahoo
    q = mis([f"tse_{c}.tw" for c, _, _ in WATCH])
    out = []
    for code, sym, label in WATCH:
        if code not in q:
            continue
        x = quote(q[code])
        x["label"] = label
        try:
            df = yahoo.daily(sym, day - dt.timedelta(days=1))
            x["ma50"] = float(df["close"].iloc[-50:].mean())
            x["hi20"], x["lo20"] = float(df["high"].iloc[-20:].max()), float(df["low"].iloc[-20:].min())
            x["vol50"] = float(df["volume"].iloc[-50:].mean()) if code != "t00" else None
        except Exception as e:  # noqa
            print(f"{label} 日 K 失敗：", repr(e)[:100])
        out.append(x)
    d["watch"] = out


def _yahoo_1m(sym, prepost=False):
    j = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
              params={"range": "1d", "interval": "1m", "includePrePost": str(prepost).lower()},
              timeout=30).json()["chart"]["result"][0]
    pts = [(dt.datetime.fromtimestamp(t, TZ), c) for t, c in
           zip(j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or []) if c]
    return pts, j["meta"]


def twd(d, day):
    """新台幣（Yahoo TWD=X 國際報價）：現在、昨收、今天 9:00 那一刻"""
    pts, m = _yahoo_1m("TWD=X")
    if not pts:
        raise LookupError("沒有新台幣報價")
    at9 = [c for t, c in pts if t.date() == day and t.time() >= dt.time(9)]
    d["twd"] = {"last": pts[-1][1], "prev": m.get("chartPreviousClose"), "at9": at9[0] if at9 else None,
                "time": pts[-1][0].strftime("%H:%M")}


def _nasdaq(sym):
    j = S.get(f"https://api.nasdaq.com/api/quote/{sym}/info", params={"assetclass": "stocks"},
              headers={"Accept": "application/json", "Origin": "https://www.nasdaq.com",
                       "Referer": "https://www.nasdaq.com/"}, timeout=30).json().get("data") or {}
    out = []
    for key in ("secondaryData", "primaryData"):  # 先看 secondary（盤後／夜盤），再看 primary
        p = j.get(key) or {}
        last = num(str(p.get("lastSalePrice") or "").replace("$", ""))
        if last:
            out.append((last, str(p.get("lastTradeTimestamp") or ""), key))
    return out


def us_overnight(d):
    """美股期貨（Yahoo 即時）＋台積電 ADR、輝達夜盤（Nasdaq；沒有就 Yahoo 盤後最後一筆）。
    個股和「最近一次常規盤收盤」比；期貨和前一個結算價比。"""
    out = []
    for sym, name in (("ES=F", "標普期貨"), ("NQ=F", "那斯達克期貨")):
        try:
            pts, m = _yahoo_1m(sym)
            prev = m.get("chartPreviousClose")
            out.append({"name": name, "last": pts[-1][1], "pct": (pts[-1][1] / prev - 1) * 100,
                        "time": pts[-1][0].strftime("%H:%M"), "src": "期貨"})
        except Exception as e:  # noqa
            print(f"{name} 失敗：", repr(e)[:100])
    for sym, name in (("TSM", "台積電 ADR"), ("NVDA", "輝達")):
        try:
            pts, m = _yahoo_1m(sym, True)
            base = m.get("regularMarketPrice")  # 美股收盤後，這就是最近一次常規盤收盤
            last, when, src = pts[-1][1], pts[-1][0].strftime("%m/%d %H:%M"), "盤後"
            try:
                nq = _nasdaq(sym)
                if nq:
                    last, when, src = nq[0][0], nq[0][1], "夜盤" if nq[0][2] == "secondaryData" else "Nasdaq"
            except Exception as e:  # noqa
                print(f"Nasdaq {sym} 失敗：", repr(e)[:100])
            out.append({"name": name, "last": last, "pct": (last / base - 1) * 100, "time": when, "src": src})
        except Exception as e:  # noqa
            print(f"{name} 失敗：", repr(e)[:100])
    if not out:
        raise LookupError("美股盤中資料都沒有")
    d["us"] = out


def asia(d):
    out = []
    for sym, name in (("^N225", "日經"), ("^KS11", "韓股"), ("^HSI", "恆生"), ("000001.SS", "上證")):
        try:
            pts, m = _yahoo_1m(sym)
            prev = m.get("chartPreviousClose")
            out.append({"name": name, "last": pts[-1][1], "pct": (pts[-1][1] / prev - 1) * 100,
                        "time": pts[-1][0].strftime("%H:%M")})
        except Exception as e:  # noqa
            print(f"{name} 失敗：", repr(e)[:100])
    if not out:
        raise LookupError("亞股都沒有")
    d["asia"] = out
