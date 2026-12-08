"""① 07:00 全球盤勢＋今日看盤重點（橫式，4～6 分鐘）。

順序照背景第二節①：
美股收盤 → 全球指標 → 昨晚美國數據 → 台指期夜盤 → 台積電 ADR 折溢價 → 昨日回顧
→ 支撐壓力（前一交易日 OI）→ 三週期燈號一行回顧 → 關鍵點位＋3 個劇本 → 今日行事曆
→ 今天注意的方向 → 公布昨晚「自問一題」的答案

每個指標照「數字 → 意義 → 今天的狀況」三段講；「意義」從 glossary.py 拿。
"""
import datetime as dt
import textwrap
from zoneinfo import ZoneInfo

import requests

from .. import econ, history, live, taifex, twse
from ..cards import base
from ..common import ACCENT, GREEN, GREY, LANDSCAPE, RED, TZ, WHITE, col, colored, font, fmt, num, safe
from ..glossary import MEANING as M, QUESTIONS
from ..yahoo import UA
from . import night as N  # 共用 22:00 的支撐壓力算法和表格圖卡

NAME = "morning"
LABEL = "全球盤勢"
SIZE = LANDSCAPE
HISTORY = "morning.csv"
ET = ZoneInfo("America/New_York")

US = [("^DJI", "道瓊"), ("^GSPC", "標普 500"), ("^IXIC", "那斯達克"), ("^SOX", "費城半導體"),
      ("TSM", "台積電 ADR"), ("NVDA", "輝達")]
GLOBAL = [("DX-Y.NYB", "美元指數"), ("TWD=X", "美元兌新台幣"), ("^TNX", "美債 10 年殖利率"), ("^VIX", "美股 VIX"),
          ("GC=F", "黃金"), ("SI=F", "白銀"), ("CL=F", "WTI 原油"), ("BZ=F", "布蘭特原油")]
WATCH = {"0050": "0050", "006208": "006208", "00631L": "00631L", "2330": "台積電"}  # 除權息要特別提的
WEEK = "一二三四五六日"


# ---------------------------------------------------------------- 抓資料
def _bars(sym, rng="10d", interval="1d", tz=ET):
    """Yahoo K 線 → [(時間, 收盤)]，時間換成 tz。"""
    j = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
                     params={"range": rng, "interval": interval}, headers=UA, timeout=30).json()["chart"]["result"][0]
    q = j["indicators"]["quote"][0].get("close") or []
    return [(dt.datetime.fromtimestamp(t, tz), c) for t, c in zip(j.get("timestamp") or [], q) if c is not None]


def _daily(sym, tz=ET):
    """日 K，同一天只留最後一根 → [(日期, 收盤)]"""
    out = {}
    for t, c in _bars(sym, tz=tz):
        out[t.date()] = c
    return sorted(out.items())


def fetch(day: dt.date):
    if day.weekday() >= 5:
        return None
    d = {"day": day}
    _taiwan(d, day)
    d.update({"night": None, "us": None, "glob": None, "adr": None, "us_data": None, "us_tonight": None,
              "exdiv": None})
    safe(d, "夜盤（MIS）", live.taifex_night)
    if not d["night"] and d.get("night_csv"):
        d["night"] = d["night_csv"]  # MIS 沒有就用期交所下載檔的「盤後」那一列
    safe(d, "美股收盤", us_close)
    safe(d, "全球指標", global_)
    safe(d, "台積電 ADR 折溢價", adr)
    now = dt.datetime.now(TZ)
    if now.date() == day:  # 昨晚的美國數據只有當天早上抓才準
        safe(d, "昨晚美國數據", econ.today_us, now)
    safe(d, "今晚美國數據", _tonight, day)
    safe(d, "除權息", ex_dividend, day)
    rows = [r for r in history.load(N.HISTORY) if r.get("date", "") < f"{day:%Y-%m-%d}"]
    d["hist"] = rows[-1] if rows else None
    return d


def _taiwan(d, day):
    """前一交易日的台指期日盤、加權指數、選擇權未平倉；還有剛收的夜盤（下載檔的「盤後」列）。"""
    q = {"queryStartDate": fmt(day - dt.timedelta(days=14)), "queryEndDate": fmt(day)}
    fut = taifex.csv("/cht/3/dlFutDataDown", {"down_type": "1", "commodity_id": "TX", "commodity_id2": "", **q})
    c_date, c_m, c_s = col(fut, "交易日期"), col(fut, "到期月份"), col(fut, "交易時段")
    fut = fut[(fut[col(fut, "契約")] == "TX") & fut[c_m].str.fullmatch(r"\d{6}")]
    days = sorted(x for x in fut[fut[c_s] == "一般"][c_date].unique() if x < fmt(day))
    if len(days) < 2:
        raise LookupError("期交所下載檔找不到前兩個交易日")
    prev, prev2 = days[-1], days[-2]
    row = fut[(fut[c_date] == prev) & (fut[c_s] == "一般")].sort_values(c_m).iloc[0]
    d["fut_close"], d["fut_settle"] = num(row[col(fut, "收盤價")]), num(row[col(fut, "結算價")])
    prev_day = dt.datetime.strptime(prev, "%Y/%m/%d").date()
    d["prev_day"] = prev_day
    night = fut[(fut[c_date] == fmt(day)) & (fut[c_s] == "盤後")].sort_values(c_m)
    d["night_csv"] = None
    if len(night):
        r = night.iloc[0]
        last = num(r[col(fut, "收盤價")])
        if last:
            d["night_csv"] = {"name": f"台指期 {r[c_m]}", "open": num(r[col(fut, "開盤價")]),
                              "high": num(r[col(fut, "最高價")]), "low": num(r[col(fut, "最低價")]), "last": last,
                              "ref": d["fut_settle"], "chg": num(r[col(fut, "漲跌價")]), "volume": None,
                              "time": "05:00"}
    twse.index_close(d, prev_day)
    taifex.option_oi(d, prev_day, prev2)


def us_close(d):
    """美股常規盤收盤（日 K 最後兩根）。23 小時交易後，日 K 仍是 09:30～16:00 的常規盤。"""
    out = []
    for sym, name in US:
        b = _daily(sym)
        (d0, prev), (d1, close) = b[-2], b[-1]
        out.append({"sym": sym, "name": name, "date": d1, "close": close, "prev": prev, "chg": close - prev,
                    "pct": (close / prev - 1) * 100, "index": sym.startswith("^")})
        if sym == "^GSPC":
            d["us_date"], d["us_prev_date"] = d1, d0
    d["us"] = out


def _at_close(bars, day_et):
    """美東 day_et 16:00（美股收盤）那一刻的價格：當天 16:00 以前最後一根 1 小時 K。"""
    xs = [c for t, c in bars if t.date() == day_et and t.time() < dt.time(16)]
    return xs[-1] if xs else None


def global_(d):
    """全球指標一律用「美股收盤那一刻」和「前一個交易日同一刻」比，各商品的時間點才一致。"""
    if not d.get("us_date"):
        raise LookupError("沒有美股收盤日期")
    out = []
    for sym, name in GLOBAL:
        try:
            b = _bars(sym, "10d", "60m")
            now_, prev_ = _at_close(b, d["us_date"]), _at_close(b, d["us_prev_date"])
            if now_ is None or prev_ is None:
                print(f"{name}：找不到收盤時間的報價")
                continue
            out.append({"sym": sym, "name": name, "last": now_, "prev": prev_, "chg": now_ - prev_,
                        "pct": (now_ / prev_ - 1) * 100})
        except Exception as e:  # noqa
            print(f"{name} 失敗：", repr(e))
    if not out:
        raise LookupError("全球指標都沒抓到")
    d["glob"] = out


def adr(d):
    """1 股 ADR ＝ 5 股台積電。換算價 ＝ ADR × 匯率 ÷ 5；溢價 ＝ 換算價 ÷ 台股收盤 − 1。"""
    tsm = next(x for x in d["us"] if x["sym"] == "TSM")
    fx = next((x for x in d.get("glob") or [] if x["sym"] == "TWD=X"), None)
    rate, rate_prev = (fx["last"], fx["prev"]) if fx else (_bars("TWD=X", "5d", "1d")[-1][1],) * 2
    tw = _daily("2330.TW", TZ)
    (t0, tw_prev), (t1, tw_close) = tw[-2], tw[-1]
    eq, eq_prev = tsm["close"] * rate / 5, tsm["prev"] * rate_prev / 5
    d["adr"] = {"adr": tsm["close"], "rate": rate, "eq": eq, "tw": tw_close, "tw_date": t1,
                "prem": (eq / tw_close - 1) * 100, "prem_prev": (eq_prev / tw_prev - 1) * 100}


def _tonight(d, day):
    """今晚（台北 18:00 到明早 06:00）的美國數據：借用 econ.tomorrow_us，把「現在」設成昨天。"""
    tmp = {}
    econ.tomorrow_us(tmp, dt.datetime.combine(day - dt.timedelta(days=1), dt.time(7), tzinfo=TZ))
    d["us_tonight"] = tmp.get("us_next") or []


def ex_dividend(d, day):
    """證交所除權息預告表（TWT48U）：今天除權息的家數，和關注標的。"""
    j = requests.get("https://www.twse.com.tw/rwd/zh/exRight/TWT48U", params={"response": "json"}, headers=UA,
                     timeout=30).json()
    roc = f"{day.year - 1911}年{day:%m}月{day:%d}日"
    rows = [r for r in j.get("data") or [] if str(r[0]).strip() == roc]
    watch = []
    for r in rows:
        code = str(r[1]).strip()
        if code in WATCH:
            cash = num(r[7])
            watch.append(f"{WATCH[code]} 除{str(r[3]).strip()}" + (f"，每股 {cash:g} 元" if cash else ""))
    d["exdiv"] = {"count": len(rows), "watch": watch}


def fetch_mock(day):
    m = N.fetch_mock(day)
    return {
        "day": day, "prev_day": day - dt.timedelta(days=1), "idx_close": 39025, "idx_chg": 139, "turnover_yi": 6812,
        "fut_close": 39069, "fut_settle": 39043, "opt": m["opt"], "opt_date": day - dt.timedelta(days=1),
        "night": {"name": "臺指期126", "open": 39100, "high": 39159, "low": 38842, "last": 38902, "ref": 39043,
                  "chg": -141, "volume": 52310, "time": "05:00"},
        "us_date": day - dt.timedelta(days=1), "us_prev_date": day - dt.timedelta(days=2),
        "us": [{"sym": s, "name": n, "close": c, "prev": p, "chg": c - p, "pct": (c / p - 1) * 100,
                "index": s.startswith("^")}
               for (s, n), (c, p) in zip(US, [(50420.6, 50760.8), (7222.5, 7297.1), (23826.0, 24186.8),
                                              (8991.8, 9362.5), (340.80, 358.41), (130.87, 138.81)])],
        "glob": [{"sym": s, "name": n, "last": c, "prev": p, "chg": c - p, "pct": (c / p - 1) * 100}
                 for (s, n), (c, p) in zip(GLOBAL, [(104.83, 105.04), (32.944, 32.901), (5.004, 5.054),
                                                    (21.96, 18.38), (3804.5, 3770.9), (45.94, 45.93),
                                                    (81.92, 84.36), (90.05, 92.94)])],
        "adr": {"adr": 340.80, "rate": 32.944, "eq": 2245.5, "tw": 2130.0, "tw_date": day - dt.timedelta(days=1),
                "prem": 5.4, "prem_prev": 8.1},
        "us_data": [{"zh": "通膨預期", "title": "NY Fed 1-Year Consumer Inflation Expectations", "tpe": "00:00",
                     "actual": "3.5%", "forecast": "3.7%", "previous": "3.9%", "beat": False, "inflation": True},
                    {"zh": "消費信貸", "title": "Consumer Credit", "tpe": "04:00", "actual": "6.15B",
                     "forecast": "14.20B", "previous": "26.09B", "beat": False, "inflation": False}],
        "us_tonight": [{"zh": "非農生產力", "tpe": f"{day:%m/%d} 21:30", "impact": "Medium", "forecast": "3.6%",
                        "previous": "1.4%"}],
        "exdiv": {"count": 3, "watch": ["0050 除息，每股 1 元"]},
        "hist": {"date": f"{day - dt.timedelta(days=1)}", "index": "39025", "index_chg": "139", "turnover_yi": "6812",
                 "inst_foreign_yi": "-249", "signal_score": "1", "margin_yi": "3713", "twii_month": "綠",
                 "twii_week": "綠", "twii_day": "黃", "twii_template": "6", "twii_stage": "2", "q_id": "3"},
    }


# ---------------------------------------------------------------- 解讀（模板）
def _pts(v):
    return f"{'漲' if v >= 0 else '跌'} {abs(round(v)):,} 點"


def _pct(v):
    return f"{'漲' if v >= 0 else '跌'} {abs(v):.1f}%"


def _g(d, sym):
    return next((x for x in d.get("glob") or [] if x["sym"] == sym), None)


def analyze(d, day, mock=False):
    a, s = {}, {}
    idx = d["idx_close"]

    # 1. 美股收盤
    us = d.get("us")
    if not us:
        s["us"] = ["美股收盤這次沒有取得資料。", *M["us_market"]]
    else:
        ix = {x["sym"]: x for x in us}
        dd = d["us_date"]
        s["us"] = [f"先看美股 {dd:%m/%d} 的收盤。道瓊 {round(ix['^DJI']['close']):,} 點，{_pts(ix['^DJI']['chg'])}；"
                   f"標普 500 {round(ix['^GSPC']['close']):,} 點，{_pts(ix['^GSPC']['chg'])}。",
                   f"那斯達克 {round(ix['^IXIC']['close']):,} 點，{_pts(ix['^IXIC']['chg'])}；"
                   f"費城半導體 {round(ix['^SOX']['close']):,} 點，{_pct(ix['^SOX']['pct'])}。",
                   f"台積電 ADR 收 {ix['TSM']['close']:.2f} 美元，{_pct(ix['TSM']['pct'])}；"
                   f"輝達收 {ix['NVDA']['close']:.2f} 美元，{_pct(ix['NVDA']['pct'])}。",
                   *M["us_market"]]
        sox, avg = ix["^SOX"]["pct"], sum(ix[k]["pct"] for k in ("^DJI", "^GSPC", "^IXIC")) / 3
        if abs(sox) < 0.5 and abs(avg) < 0.5:
            t = "昨晚美股變動不大，對台股的影響有限"
        elif sox < 0 and avg < 0:
            t = f"昨晚美股全面下跌，費半跌 {abs(sox):.1f}%" + ("，跌得比大盤重，台股電子股容易承壓" if sox < avg else "")
        elif sox > 0 and avg > 0:
            t = f"昨晚美股全面上漲，費半漲 {sox:.1f}%" + ("，漲得比大盤多，台股電子股的氣氛偏正面" if sox > avg else "")
        else:
            t = f"昨晚美股漲跌不一，費半{_pct(sox)}，要看台股電子股跟哪一邊"
        s["us"].append(f"今天的狀況：{t}。")

    # 2. 全球指標（每組都是 數字 → 意義 → 今天）
    s["glob"] = []
    g = {x["sym"]: x for x in d.get("glob") or []}
    if not g:
        s["glob"] = ["全球指標這次沒有取得資料。"]
    if "DX-Y.NYB" in g:
        x = g["DX-Y.NYB"]
        st = "走強" if x["pct"] > 0.3 else ("走弱" if x["pct"] < -0.3 else "變動不大")
        s["glob"] += [f"美元指數 {x['last']:.2f}，{_pct(x['pct'])}。", M["dxy"],
                      f"今天美元{st}" + ("，新興市場資金面偏壓力。" if st == "走強" else
                                      "，對台股這類新興市場比較友善。" if st == "走弱" else "，影響不大。")]
    if "TWD=X" in g:
        x = g["TWD=X"]
        st = "貶值" if x["chg"] > 0.03 else ("升值" if x["chg"] < -0.03 else "持平")
        s["glob"] += [f"美元兌新台幣 {x['last']:.3f}，新台幣{st}" + (f" {abs(x['chg']):.3f} 元。" if st != "持平" else "。"),
                      M["twd"],
                      "今天新台幣貶值，代表資金偏流出，要留意外資賣超。" if st == "貶值" else
                      "今天新台幣升值，代表資金偏流入，對台股有支撐。" if st == "升值" else "今天匯率持平，資金進出不明顯。"]
    if "^TNX" in g:
        x = g["^TNX"]
        bp = round(x["chg"] * 100)
        st = "明顯上升" if bp >= 5 else ("明顯下降" if bp <= -5 else "變動不大")
        s["glob"] += [f"美債 10 年期殖利率 {x['last']:.2f}%，{'上升' if bp >= 0 else '下降'} {abs(bp)} 個基點。", M["us10y"],
                      f"今天殖利率{st}" + ("，科技成長股的評價會受壓。" if bp >= 5 else
                                       "，對科技成長股是減壓。" if bp <= -5 else "，對股市影響不大。")]
    if "^VIX" in g:
        x = g["^VIX"]
        lv = "恐慌區" if x["last"] >= 30 else ("平靜區" if x["last"] < 20 else "有點緊張")
        s["glob"] += [f"美股 VIX {x['last']:.1f}，{'上升' if x['chg'] >= 0 else '下降'} {abs(x['chg']):.1f}。", M["vix_us"],
                      f"今天在{lv}" + ("，而且明顯升高，市場情緒轉緊張。" if x["pct"] > 10 else "。")]
    gd, sv = g.get("GC=F"), g.get("SI=F")
    if gd:
        s["glob"] += [f"黃金每盎司 {round(gd['last']):,} 美元，{_pct(gd['pct'])}" +
                      (f"；白銀 {sv['last']:.2f} 美元，{_pct(sv['pct'])}。" if sv else "。"), M["gold"],
                      "今天黃金大漲，資金有避險的味道。" if gd["pct"] >= 1 else
                      "今天黃金走弱，避險需求降溫。" if gd["pct"] <= -1 else "今天金價變動不大，沒有明顯的避險動作。"]
    wti, brent = g.get("CL=F"), g.get("BZ=F")
    if wti:
        s["glob"] += [f"WTI 原油 {wti['last']:.2f} 美元，{_pct(wti['pct'])}" +
                      (f"；布蘭特 {brent['last']:.2f} 美元，{_pct(brent['pct'])}。" if brent else "。"), M["oil"],
                      "今天油價急漲，市場會擔心通膨。" if wti["pct"] >= 2 else
                      "今天油價大跌，通膨壓力減輕，但也可能反映景氣轉弱的擔心。" if wti["pct"] <= -2 else
                      "今天油價變動不大。"]

    # 3. 昨晚美國數據（實際值）
    usd = d.get("us_data")
    s["us_data"] = []
    if usd:
        done = [x for x in usd if x["actual"]]
        for x in done[:4]:
            cmp_ = "符合預期" if x["beat"] is None else ("高於預期" if x["beat"] else "低於預期")
            s["us_data"].append(f"昨晚公布的{x['zh']}：實際 {x['actual']}，預測 {x['forecast'] or '無'}，"
                                f"前值 {x['previous'] or '無'}，{cmp_}。")
        if done:
            s["us_data"].append(M["us_data"][0])
            infl = [x for x in done if x["inflation"] and x["beat"] is not None]
            s["us_data"].append("今天要注意：通膨數據高於預期，降息的想像變小。" if any(x["beat"] for x in infl) else
                                "今天的狀況：通膨數據低於預期，對股市比較有利。" if infl else
                                "今天的狀況：昨晚公布的不是通膨類數據，影響通常比較小。")

    # 4. 台指期夜盤
    n_ = d.get("night")
    if not n_:
        s["night"] = ["台指期夜盤這次沒有取得資料。", *M["night"]]
        a["night_chg"] = 0
    else:
        nc = n_["last"] - n_["ref"]
        a["night_chg"] = nc
        gap = n_["last"] - d["fut_close"]
        s["night"] = [f"台指期夜盤，開 {round(n_['open']):,}、高 {round(n_['high']):,}、低 {round(n_['low']):,}，"
                      f"收在 {round(n_['last']):,}。",
                      f"和昨天日盤結算價 {round(n_['ref']):,} 比，{_pts(nc)}；和日盤收盤 {round(d['fut_close']):,} 比，"
                      f"{'高' if gap >= 0 else '低'} {abs(round(gap)):,} 點。",
                      *M["night"]]
        s["night"].append("今天的狀況：夜盤偏強，現貨開盤容易偏多。" if nc > 50 else
                          "今天的狀況：夜盤偏弱，現貨開盤容易偏空。" if nc < -50 else
                          "今天的狀況：夜盤在平盤附近，開盤方向不明顯。")

    # 5. 台積電 ADR 折溢價
    ad = d.get("adr")
    if not ad:
        s["adr"] = ["台積電 ADR 折溢價這次沒有算出來。", *M["adr"]]
    else:
        p, pp = ad["prem"], ad["prem_prev"]
        s["adr"] = [f"台積電 ADR {ad['adr']:.2f} 美元，乘匯率 {ad['rate']:.2f} 再除以 5，等於每股 {round(ad['eq']):,} 元。",
                    f"台積電昨天收盤 {ad['tw']:,.0f} 元，所以 ADR {'溢價' if p >= 0 else '折價'} {abs(p):.1f}%；"
                    f"前一天是 {pp:.1f}%。", *M["adr"]]
        diff = p - pp
        s["adr"].append("今天的狀況：溢價擴大，國際資金對台積電比較積極，台股開盤容易偏強。" if diff > 1 else
                        "今天的狀況：溢價縮小，國際資金對台積電轉保守，台股開盤容易偏弱。" if diff < -1 else
                        "今天的狀況：溢價和前一天差不多，沒有新的訊號。")

    # 6. 昨日回顧（讀 22:00 存的 history.csv）
    h = d.get("hist")
    if h and h.get("index"):
        t = f"回顧昨天：加權指數收 {int(float(h['index'])):,} 點，{_pts(float(h['index_chg']))}"
        if h.get("turnover_yi"):
            t += f"，成交值 {int(float(h['turnover_yi'])):,} 億元"
        s["review"] = [t + "。"]
        extra = []
        if h.get("inst_foreign_yi"):
            v = float(h["inst_foreign_yi"])
            extra.append(f"外資{'買超' if v >= 0 else '賣超'} {abs(round(v)):,} 億元")
        if h.get("margin_yi"):
            extra.append(f"融資餘額 {int(float(h['margin_yi'])):,} 億元")
        if h.get("signal_score"):
            extra.append(f"籌碼訊號分數 {int(float(h['signal_score'])):+d}")
        if extra:
            s["review"].append("；".join(extra) + "。")
    else:
        s["review"] = [f"回顧昨天：加權指數收 {round(idx):,} 點，{_pts(d['idx_chg'])}，"
                       f"成交值 {round(d['turnover_yi']):,} 億元。"]

    # 7. 支撐壓力（前一交易日 OI）
    same = d["opt"]["week"]["code"] == d["opt"]["month"]["code"]
    a["opt"] = {}
    for key in ("week", "month"):
        o = d["opt"][key]
        res, sup = N.sr(o["today"], o["prev"], idx)
        a["opt"][key] = {"label": N.opt_label(o, same), "res": res, "sup": sup}
    a["same"] = same
    w = a["opt"]["week"]
    k = lambda rows, i: rows[i][0] if len(rows) > i else None  # noqa: E731
    a["res"], a["res2"], a["sup"], a["sup2"] = k(w["res"], 0), k(w["res"], 1), k(w["sup"], 0), k(w["sup"], 1)
    s["sr"] = [f"支撐壓力用的是 {d['opt_date']:%m/%d} 盤後的未平倉，今天盤中不會更新。"]
    for key in (("week",) if same else ("week", "month")):
        o = a["opt"][key]
        r1, s1 = o["res"][0] if o["res"] else None, o["sup"][0] if o["sup"] else None
        s["sr"].append(f"{o['label']}：壓力第一大 {r1[0]:,}，{r1[1]:,} 口；支撐第一大 {s1[0]:,}，{s1[1]:,} 口。"
                       if r1 and s1 else f"{o['label']}：資料不完整。")
    s["sr"] += M["sr"]
    ref = n_["last"] if n_ else idx
    if a["res"] and a["sup"]:
        s["sr"].append(f"今天的狀況：{'夜盤收盤' if n_ else '昨天收盤'} {round(ref):,}，離週選壓力 {a['res'] - round(ref):,} 點，"
                       f"離支撐 {round(ref) - a['sup']:,} 點，比較靠近{'壓力' if a['res'] - ref < ref - a['sup'] else '支撐'}。")

    # 8. 三週期燈號一行回顧
    if h and h.get("twii_month"):
        st = {"1": "第一階段", "2": "第二階段", "3": "第三階段", "4": "第四階段"}.get(str(h.get("twii_stage", "")).split(".")[0], "")
        s["lights"] = [f"三週期燈號，昨天收盤時：加權指數月線{h['twii_month']}燈、週線{h['twii_week']}燈、日線{h['twii_day']}燈"
                       + (f"，趨勢樣板 7 條符合 {int(float(h['twii_template']))} 條" if h.get("twii_template") else "")
                       + (f"，大盤在{st}" if st else "") + "。", M["lights"][0]]
        a["lights"] = (h["twii_month"], h["twii_week"], h["twii_day"], h.get("twii_template"), st)
    else:
        s["lights"] = []
        a["lights"] = None

    # 9. 關鍵點位＋3 個劇本
    C = round(idx)
    R1, S1 = a["res"] or round(C * 1.01, -2), a["sup"] or round(C * 0.99, -2)
    R2, S2 = a["res2"], a["sup2"]
    up = f"如果開盤後站上昨收 {C:,}，而且突破 9:30 前的開盤區間高點，就代表國際盤的力道延續到現貨，下一個看週選壓力 {R1:,}。"
    dn = (f"如果跌破開盤區間低點，接著跌破週選支撐 {S1:,}，就代表選擇權賣方的防線失守，區間往下重劃"
          + (f"，下一個看 {S2:,}。" if S2 and S2 < S1 else "。"))
    mid = f"如果一整天都在 {S1:,} 到 {R1:,} 之間來回，就代表多空在區間內拉鋸，還在等新的方向。"
    order = [("偏強", up), ("偏弱", dn), ("區間", mid)]
    if a["night_chg"] < -50:
        order = [order[1], order[0], order[2]]
    a["plan"] = order
    a["levels"] = {"昨收": C, "壓力": R1, "支撐": S1, "壓力②": R2, "支撐②": S2,
                   "夜盤": round(n_["last"]) if n_ else None}
    s["plan"] = [f"今天的關鍵點位：上方週選壓力 {R1:,}，下方週選支撐 {S1:,}，中間是昨收 {C:,}。",
                 M["open_range"], M["scenario"], *[f"劇本{i + 1}，{name}：{t}" for i, (name, t) in enumerate(order)]]

    # 10. 今日行事曆
    cal = [f"今天是 {day:%m/%d}，星期{WEEK[day.weekday()]}。"]
    if day.weekday() == 2:
        third = 15 <= day.day <= 21
        cal.append(f"今天是{'月選和週選' if third else '週選'}結算日，13:30 結算，尾盤波動可能比較大。")
    ex = d.get("exdiv")
    if ex and ex["count"]:
        cal.append(f"今天有 {ex['count']} 檔除權息" + ("，其中" + "、".join(ex["watch"]) if ex["watch"] else "") + "。")
    ton = d.get("us_tonight") or []
    if ton:
        cal.append("今晚的美國數據：" + "；".join(f"{x['tpe'][-5:]} {x['zh']}" + (f"，預測 {x['forecast']}" if x["forecast"] else "")
                                           for x in ton[:4]) + "。")
    else:
        cal.append("今晚沒有重要的美國數據。")
    a["cal"] = cal
    s["cal"] = cal

    # 11. 今天注意的方向（一句話）
    sox = next((x["pct"] for x in us or [] if x["sym"] == "^SOX"), 0)
    nc = a["night_chg"]
    if nc > 50 and sox > 0:
        focus = f"夜盤和費半都偏強，今天先看能不能站上週選壓力 {R1:,}。"
    elif nc < -50 and sox < 0:
        focus = f"夜盤和費半都偏弱，今天先看週選支撐 {S1:,} 守不守得住。"
    else:
        focus = "國際盤的訊號不一致，今天先看開盤區間往哪一邊突破，再決定站在哪一個劇本。"
    a["focus"] = focus
    s["focus"] = ["今天要特別注意的方向：" + focus]

    # 12. 昨晚自問一題的答案
    qi = None
    if h and str(h.get("q_id", "")).strip() not in ("", "nan"):
        qi = int(float(h["q_id"])) % len(QUESTIONS)
    a["q_id"] = qi
    s["answer"] = ([f"最後公布昨晚的自問一題：{QUESTIONS[qi][0]}", f"答案是：{QUESTIONS[qi][1]}",
                    "以上是今天早上的學習紀錄，十點半見。"] if qi is not None else ["以上是今天早上的學習紀錄，十點半見。"])

    order_ = ["us", "glob", "us_data", "night", "adr", "review", "sr", "lights", "plan", "cal", "focus", "answer"]
    a["sent"] = {k_: s[k_] for k_ in order_ if s.get(k_)}
    return a


# ---------------------------------------------------------------- 圖卡
def slide_us(d, a, day):
    im, dr = base(f"美股收盤（美東 {d['us_date']:%m/%d}）" if d.get("us") else "美股收盤", day, SIZE)
    if not d.get("us"):
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    for h, x in (("收盤", 520), ("漲跌", 760), ("漲跌幅", 980)):
        dr.text((x, 95), h, font=font(26), fill=GREY)
    for i, x in enumerate(d["us"]):
        y = 140 + i * 64
        c = colored(x["chg"])
        dr.text((60, y), x["name"], font=font(34, True), fill=WHITE)
        dr.text((520, y), f"{round(x['close']):,}" if x["index"] else f"{x['close']:.2f}", font=font(34, True), fill=c)
        dr.text((760, y), (f"{'+' if x['chg'] >= 0 else '−'}{abs(round(x['chg'])):,}" if x["index"] else
                           f"{'+' if x['chg'] >= 0 else '−'}{abs(x['chg']):.2f}"), font=font(32), fill=c)
        dr.text((980, y), f"{'+' if x['pct'] >= 0 else '−'}{abs(x['pct']):.1f}%", font=font(32, True), fill=c)
    return im


def slide_global(d, a, day):
    im, dr = base("全球指標（美股收盤時）", day, SIZE)
    gl = d.get("glob") or []
    if not gl:
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    for h, x in (("數值", 560), ("變化", 820)):
        dr.text((x, 90), h, font=font(26), fill=GREY)
    for i, x in enumerate(gl):
        y = 130 + i * 54
        if x["sym"] == "^TNX":
            val, chg = f"{x['last']:.2f}%", f"{'+' if x['chg'] >= 0 else '−'}{abs(round(x['chg'] * 100))} 基點"
        elif x["sym"] == "TWD=X":
            val, chg = f"{x['last']:.3f}", f"新台幣{'貶' if x['chg'] > 0 else '升'} {abs(x['chg']):.3f}"
        else:
            val, chg = f"{x['last']:,.2f}", f"{'+' if x['pct'] >= 0 else '−'}{abs(x['pct']):.1f}%"
        c = (GREEN if x["chg"] > 0 else RED) if x["sym"] == "TWD=X" else colored(x["chg"])
        dr.text((60, y), x["name"], font=font(30, True), fill=WHITE)
        dr.text((560, y), val, font=font(30, True), fill=WHITE)
        dr.text((820, y), chg, font=font(30, True), fill=c)
    return im


def slide_us_data(d, a, day):
    im, dr = base("昨晚的美國經濟數據", day, SIZE)
    heads = [("數據", 50), ("台北時間", 470), ("實際", 640), ("預測", 800), ("前值", 960), ("對預期", 1110)]
    for h, x in heads:
        dr.text((x, 100), h, font=font(26), fill=GREY)
    for i, r in enumerate([x for x in d.get("us_data") or [] if x["actual"]][:7]):
        y = 150 + i * 58
        dr.text((50, y), r["zh"][:16], font=font(28, True), fill=WHITE)
        dr.text((470, y), r["tpe"] or "—", font=font(28), fill=WHITE)
        dr.text((640, y), r["actual"], font=font(28, True), fill=WHITE)
        dr.text((800, y), r["forecast"] or "—", font=font(28), fill=WHITE)
        dr.text((960, y), r["previous"] or "—", font=font(28), fill=GREY)
        tag, c = ("符合", WHITE) if r["beat"] is None else (("高於", RED) if r["beat"] else ("低於", GREEN))
        dr.text((1110, y), tag, font=font(28, True), fill=c)
    return im


def slide_night(d, a, day):
    im, dr = base("台指期夜盤", day, SIZE)
    n_ = d.get("night")
    if not n_:
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    nc = n_["last"] - n_["ref"]
    dr.text((80, 100), "夜盤收盤（05:00）", font=font(30), fill=GREY)
    dr.text((80, 145), f"{round(n_['last']):,}", font=font(96, True), fill=colored(nc))
    dr.text((80, 265), f"{'▲' if nc >= 0 else '▼'} {abs(round(nc)):,}（對日盤結算 {round(n_['ref']):,}）",
            font=font(32, True), fill=colored(nc))
    gap = n_["last"] - d["fut_close"]
    dr.text((80, 320), f"和日盤收盤 {round(d['fut_close']):,} 差 {'+' if gap >= 0 else '−'}{abs(round(gap)):,} 點",
            font=font(28), fill=WHITE)
    for i, (lab, key) in enumerate((("開", "open"), ("高", "high"), ("低", "low"), ("收", "last"))):
        dr.text((760, 110 + i * 70), lab, font=font(32), fill=GREY)
        dr.text((830, 105 + i * 70), f"{round(n_[key]):,}" if n_[key] else "—", font=font(40, True), fill=WHITE)
    return im


def slide_adr(d, a, day):
    im, dr = base("台積電 ADR 折溢價", day, SIZE)
    ad = d.get("adr")
    if not ad:
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    p = ad["prem"]
    dr.text((80, 100), f"ADR {ad['adr']:.2f} 美元 × 匯率 {ad['rate']:.3f} ÷ 5", font=font(32), fill=WHITE)
    dr.text((80, 150), f"＝ 每股 {ad['eq']:,.1f} 元", font=font(40, True), fill=WHITE)
    dr.text((80, 215), f"台積電收盤 {ad['tw']:,.1f} 元（{ad['tw_date']:%m/%d}）", font=font(32), fill=WHITE)
    dr.text((80, 290), f"{'溢價' if p >= 0 else '折價'} {abs(p):.1f}%", font=font(88, True), fill=colored(p))
    dr.text((80, 400), f"前一天 {ad['prem_prev']:.1f}%　→　{'擴大' if p > ad['prem_prev'] else '縮小'} "
                       f"{abs(p - ad['prem_prev']):.1f} 個百分點", font=font(30), fill=GREY)
    return im


def slide_review(d, a, day):
    im, dr = base("昨日回顧＋三週期燈號", day, SIZE)
    y = 110
    for t in a["sent"].get("review", []):
        for ln in textwrap.wrap(t, 36):
            dr.text((60, y), ln, font=font(30), fill=WHITE)
            y += 46
    lt = a.get("lights")
    if lt:
        y += 30
        dr.text((60, y), "加權指數三週期（昨天收盤）", font=font(28), fill=GREY)
        y += 50
        for i, (name, v) in enumerate(zip(("月線", "週線", "日線"), lt[:3])):
            x = 80 + i * 220
            dr.ellipse([x, y, x + 64, y + 64], fill=N.LIGHT_COLOR.get(v, GREY))
            dr.text((x + 18, y + 12), v, font=font(30, True), fill="#0f1724")
            dr.text((x + 80, y + 12), name, font=font(32, True), fill=WHITE)
        info = []
        if lt[3]:
            info.append(f"趨勢樣板 {int(float(lt[3]))} / 7")
        if lt[4]:
            info.append(lt[4])
        dr.text((760, y + 12), "　".join(info), font=font(32, True), fill=ACCENT)
    return im


def slide_plan(d, a, day):
    """字幕最多三行、從 y≈510 開始，所以劇本要在 500 以內排完。"""
    im, dr = base("今日關鍵點位＋劇本", day, SIZE)
    lv = a["levels"]
    items = [("壓力", lv["壓力"], RED), ("昨收", lv["昨收"], WHITE), ("支撐", lv["支撐"], GREEN), ("夜盤", lv["夜盤"], ACCENT)]
    for i, (lab, v, c) in enumerate(items):
        x = 60 + i * 300
        dr.text((x, 82), lab, font=font(24), fill=GREY)
        dr.text((x + 70, 76), f"{v:,}" if v else "—", font=font(38, True), fill=c)
    y = 140
    for i, (name, t) in enumerate(a["plan"]):
        c = RED if name == "偏強" else (GREEN if name == "偏弱" else ACCENT)
        dr.text((60, y), f"劇本{i + 1}｜{name}", font=font(24, True), fill=c)
        lines = textwrap.wrap(t, 46)[:3]
        for j, ln in enumerate(lines):
            dr.text((60, y + 32 + j * 30), ln, font=font(23), fill=WHITE)
        y += 32 + 30 * len(lines) + 12
    return im


def slide_cal(d, a, day):
    im, dr = base("今日行事曆＋注意方向", day, SIZE)
    y = 100
    for t in a["cal"]:
        for ln in textwrap.wrap("● " + t, 40):
            dr.text((60, y), ln, font=font(28), fill=WHITE)
            y += 42
        y += 6
    y += 10
    dr.rounded_rectangle([50, y, SIZE[0] - 50, y + 100], 16, outline=ACCENT, width=3)
    dr.text((75, y + 10), "今天注意", font=font(24, True), fill=ACCENT)
    dr.text((75, y + 48), textwrap.shorten(a["focus"], 46, placeholder="…"), font=font(28, True), fill=WHITE)
    return im


def slide_answer(d, a, day):
    im, dr = base("昨晚自問一題的答案", day, SIZE)
    qi = a["q_id"]
    if qi is None:
        dr.text((80, 200), "今天沒有題目", font=font(60, True), fill=GREY)
        return im
    q, ans = QUESTIONS[qi]
    dr.text((60, 110), "問題", font=font(28, True), fill=ACCENT)
    for j, ln in enumerate(textwrap.wrap(q, 34)):
        dr.text((60, 155 + j * 52), ln, font=font(38, True), fill=WHITE)
    dr.text((60, 300), "答案", font=font(28, True), fill=ACCENT)
    for j, ln in enumerate(textwrap.wrap(ans, 34)):
        dr.text((60, 345 + j * 52), ln, font=font(38, True), fill=WHITE)
    return im


def slides(d, a, day, tmp):
    s = a["sent"]
    review = slide_review(d, a, day)
    out = [(slide_us(d, a, day), s.get("us")), (slide_global(d, a, day), s.get("glob"))]
    if s.get("us_data"):
        out.append((slide_us_data(d, a, day), s["us_data"]))
    out += [(slide_night(d, a, day), s.get("night")), (slide_adr(d, a, day), s.get("adr")),
            (review, s.get("review")), (N.slide_sr_table(d, a, day), s.get("sr")), (review, s.get("lights")),
            (slide_plan(d, a, day), s.get("plan"))]
    cal = slide_cal(d, a, day)
    out += [(cal, s.get("cal")), (cal, s.get("focus")), (slide_answer(d, a, day), s.get("answer"))]
    return [(im, sent) for im, sent in out if sent]


# ---------------------------------------------------------------- 標題、說明欄、紀錄
def meta(d, a, day):
    from ..common import BRAND
    parts = [f"{BRAND} 早盤 {day:%Y/%m/%d}"]
    n_ = d.get("night")
    if n_:
        parts.append(f"夜盤 {round(n_['last']):,}（{'漲' if a['night_chg'] >= 0 else '跌'}{abs(round(a['night_chg'])):,}）")
    sox = next((x for x in d.get("us") or [] if x["sym"] == "^SOX"), None)
    if sox:
        parts.append(f"費半 {'+' if sox['pct'] >= 0 else '−'}{abs(sox['pct']):.1f}%")
    parts.append(f"支撐 {N.kfmt(a['sup'])} 壓力 {N.kfmt(a['res'])}")
    desc = ("\n".join(sum(a["sent"].values(), []))
            + "\n\n資料來源：臺灣期貨交易所、臺灣證券交易所、Yahoo Finance、Nasdaq、ForexFactory。\n本頻道為個人學習紀錄。")
    return "｜".join(parts), desc


def history_row(d, a, day):
    """存進 data/morning.csv，給 10:30、13:00 對照劇本、22:00 劇本覆盤用。"""
    header = ["date", "us_date", "sox_pct", "tsm_pct", "adr_prem", "night_last", "night_chg", "prev_close",
              "w_res1", "w_sup1", "plan_first", "focus"]
    pct = lambda sym: next((round(x["pct"], 2) for x in d.get("us") or [] if x["sym"] == sym), None)  # noqa: E731
    n_ = d.get("night")
    row = [f"{day:%Y-%m-%d}", f"{d['us_date']}" if d.get("us_date") else None, pct("^SOX"), pct("TSM"),
           round(d["adr"]["prem"], 2) if d.get("adr") else None, round(n_["last"]) if n_ else None,
           round(a["night_chg"]) if n_ else None, round(d["idx_close"]), a["res"], a["sup"], a["plan"][0][0], a["focus"]]
    return HISTORY, header, row
