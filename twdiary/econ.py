"""美國經濟數據。

今天公布的（有實際值）：Nasdaq 經濟行事曆 api.nasdaq.com（欄位 gmt 其實是美東時間）
明天的重要數據：ForexFactory 的本週行事曆（有重要性 High／Medium）
"""
import datetime as dt
import re
from zoneinfo import ZoneInfo

import requests

from .common import TZ
from .yahoo import UA

ET = ZoneInfo("America/New_York")

# 常見數據的中文名稱；沒列到的保留英文
NAMES = [
    ("Core CPI", "核心 CPI"), ("CPI", "消費者物價指數 CPI"), ("Core PPI", "核心 PPI"), ("PPI", "生產者物價指數 PPI"),
    ("Core PCE", "核心 PCE 物價"), ("PCE", "PCE 物價"), ("Non-Farm", "非農就業人數"), ("Nonfarm", "非農就業人數"),
    ("Unemployment Rate", "失業率"), ("Unemployment Claims", "初領失業金人數"), ("Initial Jobless", "初領失業金人數"),
    ("Jobless Claims", "初領失業金人數"), ("Average Hourly Earnings", "平均時薪"), ("JOLTS", "JOLTS 職缺數"),
    ("ADP", "ADP 民間就業"), ("Retail Sales", "零售銷售"), ("GDP", "GDP"), ("ISM Manufacturing", "ISM 製造業指數"),
    ("ISM Services", "ISM 服務業指數"), ("ISM Non-Manufacturing", "ISM 服務業指數"),
    ("Federal Funds Rate", "聯準會利率決策"), ("FOMC Statement", "FOMC 聲明"), ("FOMC Press", "聯準會記者會"),
    ("FOMC Meeting Minutes", "FOMC 會議紀要"), ("FOMC Economic Projections", "FOMC 經濟預測"),
    ("Consumer Sentiment", "密大消費者信心"), ("Michigan", "密大消費者信心"), ("Consumer Confidence", "消費者信心"),
    ("Durable Goods", "耐久財訂單"), ("Industrial Production", "工業生產"), ("Housing Starts", "新屋開工"),
    ("Building Permits", "建築許可"), ("Existing Home Sales", "成屋銷售"), ("New Home Sales", "新屋銷售"),
    ("Trade Balance", "貿易收支"), ("Crude Oil Inventories", "原油庫存"), ("Inflation Expectations", "通膨預期"),
    ("Employment Trends", "就業趨勢指數"), ("Consumer Credit", "消費信貸"), ("Philly Fed", "費城聯儲製造業指數"),
    ("Empire State", "紐約州製造業指數"), ("Wholesale Inventories", "批發庫存"), ("Treasury", "公債"),
]
INFLATION = ("CPI", "PPI", "PCE", "Inflation", "Hourly Earnings")


def zh(title):
    for en, name in NAMES:
        if en.lower() in title.lower():
            suffix = " 月增率" if "m/m" in title.lower() else (" 年增率" if "y/y" in title.lower() else "")
            return name + suffix
    return title.strip()


def value(s):
    """「3.5%」「6.15B」「-0.1%」→ 數字；空的或 &nbsp; → None"""
    if s is None:
        return None
    m = re.search(r"-?\d+(\.\d+)?", str(s).replace(",", ""))
    return float(m.group()) if m else None


def nasdaq(day_et):
    r = requests.get("https://api.nasdaq.com/api/calendar/economicevents", params={"date": f"{day_et}"},
                     headers={**UA, "Accept": "application/json"}, timeout=30)
    rows = ((r.json().get("data") or {}).get("rows")) or []
    out = []
    for x in rows:
        if "United States" not in str(x.get("country")):
            continue
        title = str(x.get("eventName") or "")
        if any(k in title for k in ("Bill Auction", "Note Auction", "Bond Auction", "MBA ", "Mortgage", "EIA ",
                                    "Speaks", "Speech")):
            continue  # 公債標售、房貸申請、官員談話這類先略過
        clean = lambda v: None if not v or "nbsp" in str(v) else str(v).strip()  # noqa: E731
        hm = re.match(r"(\d{1,2}):(\d{2})", str(x.get("gmt") or ""))
        tpe = None
        if hm:
            t = dt.datetime.combine(day_et, dt.time(int(hm[1]), int(hm[2])), tzinfo=ET).astimezone(TZ)
            tpe = t.strftime("%H:%M")
        out.append({"title": title, "zh": zh(title), "tpe": tpe, "actual": clean(x.get("actual")),
                    "forecast": clean(x.get("consensus")), "previous": clean(x.get("previous"))})
    return out


def today_us(d, now):
    """今天（美東日期）已經公布的數據，有預測值的才列。結果放 d["us_data"]。"""
    day_et = now.astimezone(ET).date()
    rows = [x for x in nasdaq(day_et) if x["forecast"] or x["actual"]]
    for x in rows:
        a, f = value(x["actual"]), value(x["forecast"])
        x["beat"] = None if a is None or f is None or a == f else (a > f)
        x["inflation"] = any(k in x["title"] for k in INFLATION)
    d["us_data"] = rows[:8]


def tomorrow_us(d, now):
    """明天晚上（台北時間）會公布的重要美國數據（High／Medium）。結果放 d["us_next"]。"""
    r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", headers=UA, timeout=30)
    r.raise_for_status()
    tomorrow = now.date() + dt.timedelta(days=1)
    out = []
    for e in r.json():
        if e.get("country") != "USD" or e.get("impact") not in ("High", "Medium"):
            continue
        t = dt.datetime.fromisoformat(e["date"]).astimezone(TZ)
        # 「明晚」＝明天 18:00 到後天 06:00（台北）
        start = dt.datetime.combine(tomorrow, dt.time(18), tzinfo=TZ)
        if start <= t < start + dt.timedelta(hours=12):
            out.append({"zh": zh(e.get("title", "")), "tpe": t.strftime("%m/%d %H:%M"), "impact": e["impact"],
                        "forecast": e.get("forecast") or None, "previous": e.get("previous") or None})
    out.sort(key=lambda x: (x["impact"] != "High", x["tpe"]))
    d["us_next"] = out[:6]
