"""22:00 才有意義的即時資料：台指期夜盤（期交所 MIS）、美股盤前（Yahoo 1 分 K）。
這些只在「今天」執行時才抓得到；補做過去日期時會略過。"""
import datetime as dt

import requests

from .common import TZ, num
from .yahoo import UA


def taifex_night(d):
    """台指期近月夜盤：開、高、低、現價、和日盤結算價比的漲跌。結果放 d["night"]。"""
    body = {"MarketType": "1", "SymbolType": "F", "KindID": "1", "CID": "TXF", "ExpireMonth": "",
            "RowSize": "全部", "PageNo": "", "SortColumn": "", "AscDesc": "A"}
    rows = requests.post("https://mis.taifex.com.tw/futures/api/getQuoteList", json=body, headers=UA,
                         timeout=30).json()["RtData"]["QuoteList"]
    futs = [r for r in rows if str(r.get("SymbolID", "")).startswith("TXF") and r.get("CLastPrice")]
    if not futs:
        raise LookupError("MIS 沒有夜盤報價")
    r = max(futs, key=lambda x: num(x.get("CTotalVolume")) or 0)  # 成交量最大的就是近月
    t = str(r.get("CTime") or "").zfill(6)
    d["night"] = {"name": r.get("DispCName"), "open": num(r["COpenPrice"]), "high": num(r["CHighPrice"]),
                  "low": num(r["CLowPrice"]), "last": num(r["CLastPrice"]), "ref": num(r["CRefPrice"]),
                  "chg": num(r["CDiff"]), "volume": num(r.get("CTotalVolume")), "time": f"{t[:2]}:{t[2:4]}"}


PREMARKET = [("ES=F", "標普 500 期貨"), ("NQ=F", "那斯達克期貨"), ("YM=F", "道瓊期貨"),
             ("TSM", "台積電 ADR"), ("NVDA", "輝達")]


def us_premarket(d):
    """美股指數期貨和個股盤前：最後一筆和前一個常規盤收盤比。結果放 d["pre"]（清單）。"""
    out = []
    for sym, name in PREMARKET:
        try:
            j = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
                             params={"range": "1d", "interval": "1m", "includePrePost": "true"},
                             headers=UA, timeout=30).json()["chart"]["result"][0]
            pts = [(t, c) for t, c in zip(j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or [])
                   if c is not None]
            prev = j["meta"].get("chartPreviousClose") or j["meta"].get("previousClose")
            if not pts or not prev:
                continue
            t, c = pts[-1]
            out.append({"name": name, "last": c, "prev": prev, "pct": (c / prev - 1) * 100,
                        "time": dt.datetime.fromtimestamp(t, TZ).strftime("%H:%M")})
        except Exception as e:  # noqa
            print(f"{name} 盤前失敗：", repr(e))
    if not out:
        raise LookupError("美股盤前都沒抓到")
    d["pre"] = out
