"""10:30、13:00 兩支直式 Shorts 共用的抓資料、解讀和圖卡。"""
import datetime as dt
import textwrap

from .. import history, intraday as I, taifex
from ..cards import base
from ..common import ACCENT, GREEN, GREY, PORTRAIT, RED, TZ, WHITE, colored, font, fmt, safe
from ..glossary import MEANING as M
from . import night as N

SIZE = PORTRAIT
TTS_RATE = "+18%"  # Shorts 不能超過 3 分鐘，語速比橫式快一點
W, H = SIZE


# ---------------------------------------------------------------- 抓資料
def fetch(day, full=True):
    """full＝True（10:30）多抓全上市報價（漲跌家數、類股，約 1 分鐘）"""
    if day.weekday() >= 5:
        return None
    now = dt.datetime.now(TZ)
    if now.date() != day:
        raise SystemExit("盤中影片只能在當天產生（補做過去日期沒有即時資料）")
    d = {"day": day, "now": now}
    days = I.trading_days(day)
    d["days"] = days
    d["prev_day"] = days[-1][0]
    I.index_now(d)  # 加權指數抓不到就整支不做
    for k in ("fut", "or", "vol", "breadth", "sectors", "watch", "twd", "us", "asia", "opt", "morning", "quotes"):
        d.setdefault(k, None)
    safe(d, "台指期日盤", I.futures_day)
    safe(d, "開盤區間", I.opening_range, day)
    safe(d, "成交值推估", I.volume, day)
    if full:
        safe(d, "全上市報價", I.all_quotes, d["prev_day"])
        safe(d, "類股", I.sectors, d["prev_day"])
        safe(d, "新台幣", I.twd, day)
        safe(d, "美股盤中", I.us_overnight)
    else:
        safe(d, "亞股", I.asia)
    safe(d, "關注標的", I.watch, day)
    safe(d, "選擇權未平倉", _oi, days)
    rows = [r for r in history.load("morning.csv") if r.get("date") == f"{day:%Y-%m-%d}"]
    d["morning"] = rows[-1] if rows else None
    d["quotes"] = None  # 全市場報價很大，用完就丟（不放進影片、不存檔）
    return d


def _oi(d, days):
    """前一交易日盤後的未平倉（盤中不會更新）"""
    taifex.option_oi(d, days[-1][0], fmt(days[-2][0]))


def mock(day, full=True):
    m = N.fetch_mock(day)
    hm = "10:24:30" if full else "12:58:10"
    z = 39020.19 if full else 39185.44
    d = {"day": day, "now": dt.datetime.combine(day, dt.time(10, 24) if full else dt.time(12, 58), tzinfo=TZ),
         "prev_day": day - dt.timedelta(days=1),
         "idx": {"z": z, "o": 39108.59, "h": 39600.83, "l": 38738.29, "y": 38633.29, "t": hm,
                 "chg": z - 38633.29, "pct": (z / 38633.29 - 1) * 100},
         "fut": {"name": "臺指期126", "last": z + 109, "ref": 38624, "high": 39736, "low": 38668},
         "or": {"high": 39600.83, "low": 38990.12},
         "vol": {"now": 3512 if full else 6120, "ratio": 1.18, "avg_same": 2976, "share": 0.47 if full else 0.88,
                 "proj": 7472 if full else 6955, "avg5_full": 6730, "exact": False, "time": hm[:5]},
         "breadth": {"up": 791, "down": 225, "flat": 81, "n": 1099},
         "sectors": [("半導體", 2.4), ("電腦週邊", 1.9), ("電子零組件", 1.7), ("通信網路", 1.2), ("金融保險", 0.6),
                     ("塑膠", -0.2), ("食品", -0.4), ("航運", -1.1)], "sector_src": "個股等權平均",
         "watch": [{"label": "加權指數", "code": "t00", "z": z, "y": 38633.29, "h": 39600.83, "l": 38738.29,
                    "chg": z - 38633.29, "pct": (z / 38633.29 - 1) * 100, "ma50": 40120, "hi20": 41850,
                    "lo20": 38510, "vol50": None, "v": None},
                   {"label": "0050", "code": "0050", "z": 91.6, "y": 90.45, "h": 92.75, "l": 90.65, "chg": 1.15,
                    "pct": 1.27, "ma50": 93.1, "hi20": 97.2, "lo20": 89.9, "vol50": 4.1e7, "v": 55000},
                   {"label": "006208", "code": "006208", "z": 205.8, "y": 203.1, "h": 208.5, "l": 204.1,
                    "chg": 2.7, "pct": 1.33, "ma50": 209.5, "hi20": 219.0, "lo20": 202.2, "vol50": 1.9e6, "v": 1438},
                   {"label": "00631L", "code": "00631L", "z": 24.71, "y": 24.15, "h": 25.37, "l": 24.30,
                    "chg": 0.56, "pct": 2.32, "ma50": 25.9, "hi20": 28.4, "lo20": 23.6, "vol50": 2.6e8,
                    "v": 299979},
                   {"label": "台積電", "code": "2330", "z": 2125, "y": 2115, "h": 2160, "l": 2110, "chg": 10,
                    "pct": 0.47, "ma50": 2190, "hi20": 2155, "lo20": 2020, "vol50": 3.1e7, "v": 11973}],
         "twd": {"last": 33.009, "prev": 32.998, "at9": 33.041, "time": "10:20"},
         "us": [{"name": "標普期貨", "last": 7222, "pct": -0.58, "time": "10:20", "src": "期貨"},
                {"name": "那斯達克期貨", "last": 26614, "pct": -1.01, "time": "10:20", "src": "期貨"},
                {"name": "台積電 ADR", "last": 342.64, "pct": 1.48, "time": "12/09 19:59", "src": "盤後"},
                {"name": "輝達", "last": 134.39, "pct": 3.49, "time": "12/09 19:59", "src": "盤後"}],
         "asia": [{"name": "日經", "last": 59636, "pct": 0.47, "time": "12:55"},
                  {"name": "韓股", "last": 5353, "pct": 1.76, "time": "12:55"},
                  {"name": "恆生", "last": 22494, "pct": -0.23, "time": "12:55"},
                  {"name": "上證", "last": 3662, "pct": 0.75, "time": "12:55"}],
         "opt": m["opt"], "opt_date": day - dt.timedelta(days=1),
         "morning": {"date": f"{day}", "prev_close": "38633", "w_res1": "39500", "w_sup1": "38000",
                     "plan_first": "偏強", "focus": "夜盤和費半都偏強，今天先看能不能站上週選壓力 39,500。"}}
    if not full:
        d["us"] = d["twd"] = d["breadth"] = d["sectors"] = None
    else:
        d["asia"] = None
    return d


# ---------------------------------------------------------------- 文字小工具
def pts(v):
    return f"{'漲' if v >= 0 else '跌'} {abs(round(v)):,} 點"


def pct(v):
    return f"{'漲' if v >= 0 else '跌'} {abs(v):.1f}%"


def sgn(v, nd=1):
    return f"{'+' if v >= 0 else '−'}{abs(v):.{nd}f}%"


def px(v):
    """股價顯示：100 元以上不帶小數"""
    return f"{v:,.0f}" if v >= 1000 else (f"{v:,.1f}" if v >= 100 else f"{v:,.2f}")


# ---------------------------------------------------------------- 共用解讀
def levels(d):
    """支撐壓力：前一交易日 OI，以「現在的指數」為中心找上下 3,000 點內的前兩大"""
    if not d.get("opt"):
        return None
    z = d["idx"]["z"]
    same = d["opt"]["week"]["code"] == d["opt"]["month"]["code"]
    out = {"same": same, "opt": {}}
    for key in ("week", "month"):
        o = d["opt"][key]
        res, sup = N.sr(o["today"], o["prev"], z)
        out["opt"][key] = {"label": N.opt_label(o, same), "res": res, "sup": sup}
    w = out["opt"]["week"]
    out["res"] = w["res"][0][0] if w["res"] else None
    out["sup"] = w["sup"][0][0] if w["sup"] else None
    return out


def sent_sr(d, lv, touched=False):
    if not lv:
        return ["支撐壓力這次沒有取得資料。", M["sr_short"]]
    z, w = d["idx"]["z"], lv["opt"]["week"]
    s = [f"{d['opt_date']:%m/%d} 盤後的未平倉，週選壓力 {lv['res']:,}，支撐 {lv['sup']:,}。" if lv["res"] and lv["sup"]
         else "支撐壓力資料不完整。", M["sr_short"]]
    if lv["res"] and lv["sup"]:
        t = f"現在離壓力 {lv['res'] - round(z):,} 點，離支撐 {round(z) - lv['sup']:,} 點"
        if touched:
            hi, lo = d["idx"]["h"], d["idx"]["l"]
            if hi >= lv["res"]:
                t += "；今天" + ("已經突破壓力。" if z > lv["res"] else "碰到壓力，但又被壓回來。")
            elif lo <= lv["sup"]:
                t += "；今天" + ("已經跌破支撐。" if z < lv["sup"] else "碰到支撐，有守住。")
            else:
                t += "；今天還沒碰到。"
        else:
            t += "。"
        s.append(t)
    return s


def scenario(d, lv):
    """對照早上 07:00 的劇本：現在比較像哪一個"""
    z, y = d["idx"]["z"], d["idx"]["y"]
    o = d.get("or")
    res = lv["res"] if lv else None
    sup = lv["sup"] if lv else None
    mo = d.get("morning")
    if mo and mo.get("w_res1"):
        res, sup = int(float(mo["w_res1"])), int(float(mo["w_sup1"]))
    if o and z > o["high"] and z > y:
        now = "偏強"
    elif o and z < o["low"] and z < y:
        now = "偏弱"
    else:
        now = "區間"
    note = ""
    if res and z > res:
        note = f"，而且已經站上早上的週選壓力 {res:,}"
    elif sup and z < sup:
        note = f"，而且已經跌破早上的週選支撐 {sup:,}"
    return now, note, mo


def sent_scenario(d, lv, tail):
    now, note, mo = scenario(d, lv)
    first = mo.get("plan_first") if mo else None
    if first:
        s = [f"對照早上的劇本，第一順位是{first}；到現在走的是「{now}」劇本{note}" +
             ("，和早上一樣。" if first == now else "，和早上不同，記錄下來。")]
    else:
        s = [f"今天早上的劇本沒有紀錄；到現在比較像「{now}」劇本{note}。"]
    return s + [tail], now


def watch_lines(d, share=None):
    """關注標的一檔一行：現價、漲跌、50 日線、20 日高點突破、推估量比"""
    out = []
    for x in d.get("watch") or []:
        if not x.get("z") or not x.get("y"):
            continue
        sig = []
        if x.get("ma50"):
            sig.append("50 日線上" if x["z"] >= x["ma50"] else "50 日線下")
        vr = None
        if share and x.get("v") and x.get("vol50"):
            vr = x["v"] * 1000 / share / x["vol50"]
        if x.get("hi20") and x["h"] and x["h"] > x["hi20"]:
            held = x["z"] > x["hi20"]
            sig.append(f"突破 20 日高點 {px(x['hi20'])}" + ("、守住" if held else "、又跌回"))
            if vr:
                sig.append(f"量 {vr:.1f} 倍" + ("達標" if vr >= 1.4 else "不足"))
        elif x.get("lo20") and x["l"] and x["l"] < x["lo20"]:
            sig.append(f"跌破 20 日低點 {px(x['lo20'])}")
        elif vr:
            sig.append(f"推估量 {vr:.1f} 倍")
        out.append({**x, "sig": sig, "vr": vr})
    return out


def sent_watch(rows):
    if not rows:
        return ["關注標的這次沒有取得資料。"]
    etf = [x for x in rows if x["code"] != "t00"]
    above = [x["label"] for x in etf if x.get("ma50") and x["z"] >= x["ma50"]]
    s = ["關注標的：" + "、".join(f"{x['label']} {pct(x['pct'])}" for x in etf) + "；" +
         ("全部在 50 日線下。" if not above else "全部在 50 日線上。" if len(above) == len(etf) else
          "、".join(above) + "在 50 日線上。")]
    brk = [x for x in rows if any("突破" in t or "跌破" in t for t in x["sig"])]
    s.append(M["watch"])
    s.append("今天的訊號：" + ("；".join(f"{x['label']}{'、'.join(t for t in x['sig'] if '50 日線' not in t)}" for x in brk) + "。"
                              if brk else "都還在 20 天的區間裡面，沒有突破。"))
    return s


# ---------------------------------------------------------------- 圖卡（直式 1080×1920）
# 字幕在 y≈1250～1500（避開 YouTube Shorts 下方按鈕），內容要排在 1220 以內
def card(title, day, sub=None):
    im, dr = base(title, day, SIZE)
    if sub:
        dr.text((50, 95), sub, font=font(30), fill=GREY)
    return im, dr


def big_index(dr, d, y=160):
    x = d["idx"]
    dr.text((50, y), "加權指數", font=font(40), fill=GREY)
    dr.text((50, y + 55), f"{x['z']:,.0f}", font=font(150, True), fill=colored(x["chg"]))
    dr.text((50, y + 230), f"{'▲' if x['chg'] >= 0 else '▼'} {abs(round(x['chg'])):,}　{sgn(x['pct'], 2)}",
            font=font(60, True), fill=colored(x["chg"]))


def ohlc_row(dr, d, y):
    x = d["idx"]
    for i, (lab, v) in enumerate((("開", x["o"]), ("高", x["h"]), ("低", x["l"]), ("昨收", x["y"]))):
        xx = 50 + i * 255
        dr.text((xx, y), lab, font=font(32), fill=GREY)
        dr.text((xx, y + 45), f"{v:,.0f}" if v else "—", font=font(48, True), fill=WHITE)


def slide_sr(d, lv, day):
    im, dr = card("支撐壓力", day, f"OI 資料：{d['opt_date']:%m/%d} 盤後" if lv else None)
    if not lv:
        dr.text((60, 300), "未取得", font=font(120, True), fill=GREY)
        return im
    z = d["idx"]["z"]
    y = 160
    for key in (("week",) if lv["same"] else ("week", "month")):
        o = lv["opt"][key]
        dr.text((50, y), o["label"], font=font(44, True), fill=ACCENT)
        y += 75
        for name, side, rows, c in (("壓力", "Call", o["res"], RED), ("支撐", "Put", o["sup"], GREEN)):
            for i, (k, oi, chg, had) in enumerate(rows):
                dr.text((60, y), f"{name}{'①②'[i]}", font=font(40, True), fill=c)
                dr.text((280, y - 4), f"{k:,}", font=font(54, True), fill=WHITE)
                dr.text((560, y + 8), f"{side} {oi:,} 口", font=font(34), fill=GREY)
                y += 72
            y += 10
        y += 30
    dr.text((50, y), "現在", font=font(40), fill=GREY)
    dr.text((160, y - 10), f"{z:,.0f}", font=font(64, True), fill=ACCENT)
    if lv["res"] and lv["sup"]:
        dr.text((50, y + 80), f"離壓力 {lv['res'] - round(z):,} 點　離支撐 {round(z) - lv['sup']:,} 點",
                font=font(40, True), fill=WHITE)
    return im


def slide_watch(d, rows, day, title="關注標的"):
    im, dr = card(title, day, "20 日高低點、50 日線用前一天為止的日 K")
    y = 170
    for x in rows:
        c = colored(x["chg"])
        dr.text((50, y), x["label"], font=font(48, True), fill=WHITE)
        dr.text((470, y), px(x["z"]), font=font(48, True), fill=c)
        dr.text((780, y + 6), sgn(x["pct"]), font=font(40, True), fill=c)
        sig = "　".join(x["sig"]) or "—"
        for j, ln in enumerate(textwrap.wrap(sig, 22)[:2]):
            dr.text((70, y + 72 + j * 46), ln, font=font(34), fill=ACCENT if "突破" in sig else GREY)
        y += 72 + 46 * min(2, len(textwrap.wrap(sig, 22))) + 40
    return im


def slide_plan(d, lv, now, day):
    im, dr = card("對照早上的劇本", day)
    mo = d.get("morning")
    o = d.get("or")
    y = 170
    rows = [("早上第一順位", mo.get("plan_first") if mo else "沒有紀錄", WHITE), ("現在走的劇本", now, ACCENT)]
    for lab, v, c in rows:
        dr.text((50, y), lab, font=font(40), fill=GREY)
        dr.text((470, y - 10), v or "—", font=font(66, True), fill=c)
        y += 110
    y += 20
    info = [("加權現在", f"{d['idx']['z']:,.0f}"), ("昨收", f"{d['idx']['y']:,.0f}")]
    if o:
        info += [("開盤區間高", f"{o['high']:,.0f}"), ("開盤區間低", f"{o['low']:,.0f}")]
    if mo and mo.get("w_res1"):
        info += [("早上的週選壓力", f"{int(float(mo['w_res1'])):,}"), ("早上的週選支撐", f"{int(float(mo['w_sup1'])):,}")]
    for lab, v in info:
        dr.text((70, y), lab, font=font(38), fill=GREY)
        dr.text((520, y - 4), v, font=font(46, True), fill=WHITE)
        y += 70
    if mo and mo.get("focus"):
        y += 30
        dr.text((50, y), "早上寫的注意方向", font=font(34, True), fill=ACCENT)
        for j, ln in enumerate(textwrap.wrap(mo["focus"], 24)[:3]):
            dr.text((50, y + 55 + j * 50), ln, font=font(36), fill=WHITE)
    return im
