"""三週期燈號、Minervini 趨勢樣板、大盤階段。

燈號（每個週期都一樣的判斷）：
  綠＝價格在均線之上，而且均線上彎
  紅＝價格在均線之下，而且均線下彎
  黃＝其他（整理中）
  月線看 10 個月均線、週線看 30 週均線、日線看 50 日均線。

趨勢樣板：Minervini 的 8 條。指數和 ETF 沒有「相對強度排名」，所以第 8 條不算，以 7 條計。

大盤階段（用週線，程式的簡化判斷）：
  30 週均線上彎、價格在上面 → 第二階段（上升）
  30 週均線下彎、價格在下面 → 第四階段（下跌）
  均線上彎但價格跌破 → 可能進入第三階段（做頭）
  均線下彎但價格站上 → 可能進入第一階段（打底）
  均線走平 → 價格在 52 週區間上半部算第三階段，下半部算第一階段
"""
import pandas as pd

GREEN, YELLOW, RED = "綠", "黃", "紅"
FLAT = 0.005  # 均線一個月內變動小於 0.5% 視為走平


def _light(close, ma, ma_before):
    up, down = ma > ma_before, ma < ma_before
    if close > ma and up:
        return GREEN
    if close < ma and down:
        return RED
    return YELLOW


def resample(df, rule):
    """日 K 轉週 K（W-FRI）或月 K（ME）。最後一根是還沒走完的週或月，用最新收盤。"""
    return df.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                  "volume": "sum"}).dropna(subset=["close"])


def analyze(df):
    """df：日 K（index 是日期）。回傳燈號、趨勢樣板逐條結果、大盤階段。"""
    df = df.copy()
    df.index = pd.to_datetime(df.index)
    c = df["close"]
    r = {"close": float(c.iloc[-1])}

    # 日線：50 日均線，和 10 個交易日前比
    ma50 = c.rolling(50).mean()
    r["day"] = _light(c.iloc[-1], ma50.iloc[-1], ma50.iloc[-11])
    r["ma50"] = float(ma50.iloc[-1])

    # 週線：30 週均線，和 4 週前比
    w = resample(df, "W-FRI")["close"]
    ma30 = w.rolling(30).mean()
    r["week"] = _light(w.iloc[-1], ma30.iloc[-1], ma30.iloc[-5])
    r["ma30w"] = float(ma30.iloc[-1])

    # 月線：10 個月均線，和上個月比
    m = resample(df, "ME")["close"]
    ma10 = m.rolling(10).mean()
    r["month"] = _light(m.iloc[-1], ma10.iloc[-1], ma10.iloc[-2])
    r["ma10m"] = float(ma10.iloc[-1])

    # 趨勢樣板（7 條，不含 RS）
    ma150, ma200 = c.rolling(150).mean(), c.rolling(200).mean()
    last = df.iloc[-250:]
    hi, lo = float(last["high"].max()), float(last["low"].min())
    p, a50, a150, a200 = c.iloc[-1], ma50.iloc[-1], ma150.iloc[-1], ma200.iloc[-1]
    r["ma150"], r["ma200"], r["hi52"], r["lo52"] = float(a150), float(a200), hi, lo
    r["ma200_1m"] = float(ma200.iloc[-22])
    r["template"] = [
        (1, "股價在 150 日和 200 日均線之上", bool(p > a150 and p > a200)),
        (2, "150 日均線在 200 日均線之上", bool(a150 > a200)),
        (3, "200 日均線上彎至少 1 個月", bool(a200 > ma200.iloc[-22])),
        (4, "50 日均線在 150 日和 200 日均線之上", bool(a50 > a150 and a50 > a200)),
        (5, "股價在 50 日均線之上", bool(p > a50)),
        (6, "股價比 52 週低點高出至少 30%", bool(p >= lo * 1.30)),
        (7, "股價在 52 週高點的 25% 以內", bool(p >= hi * 0.75)),
    ]
    r["template_ok"] = sum(ok for _, _, ok in r["template"])

    # 大盤階段
    chg = ma30.iloc[-1] / ma30.iloc[-5] - 1
    above = w.iloc[-1] > ma30.iloc[-1]
    if abs(chg) < FLAT:
        r["stage"] = 3 if p >= lo + (hi - lo) / 2 else 1
        r["stage_note"] = "30 週均線走平"
    elif chg > 0:
        r["stage"], r["stage_note"] = (2, "30 週均線上彎，價格在均線之上") if above else \
            (3, "30 週均線還在上彎，但價格已經跌破")
    else:
        r["stage"], r["stage_note"] = (4, "30 週均線下彎，價格在均線之下") if not above else \
            (1, "30 週均線還在下彎，但價格已經站上")
    return r


STAGE_NAME = {1: "第一階段（打底）", 2: "第二階段（上升）", 3: "第三階段（做頭）", 4: "第四階段（下跌）"}
