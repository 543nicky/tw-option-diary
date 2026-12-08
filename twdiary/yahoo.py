"""Yahoo Finance：長期日 K（三週期燈號用）。"""
import datetime as dt

import pandas as pd
import requests

from .common import TZ

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36"}


def daily(symbol, day, years=5):
    """回傳到 day 為止的日 K：index 是台北日期，欄位 open、high、low、close、volume。"""
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                     params={"range": f"{years}y", "interval": "1d"}, headers=UA, timeout=60)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close", "volume")},
                      index=[dt.datetime.fromtimestamp(t, TZ).date() for t in res["timestamp"]])
    df = df.dropna(subset=["close"])
    df = df[~df.index.duplicated(keep="last")]
    df = df[df.index <= day]
    if df.empty or df.index[-1] != day:
        print(f"注意：{symbol} 最新一根是 {df.index[-1] if len(df) else '無'}，不是 {day}")
    return df
