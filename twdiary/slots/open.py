"""② 10:30 開盤快報（直式 Shorts，3 分鐘內）。

順序照背景第二節②：開盤＋開盤區間 → 成交值（和過去 5 天同時段比、推估全日）→ 漲跌家數＋類股
→ 期現貨價差 → 美股盤中＋新台幣 → 支撐壓力（前一交易日 OI）→ 關注標的 → 對照早上的劇本
"""
from ..common import ACCENT, BRAND, GREEN, GREY, RED, WHITE, colored, font
from ..glossary import MEANING as M
from . import _intra as X
from ._intra import SIZE, TTS_RATE, pct, pts, sgn  # noqa: F401

NAME = "open"
LABEL = "開盤快報"
HISTORY = "open.csv"


def fetch(day):
    return X.fetch(day, full=True)


def fetch_mock(day):
    return X.mock(day, full=True)


def analyze(d, day, mock=False):
    a, s = {}, {}
    x = d["idx"]
    z, y = x["z"], x["y"]
    hm = x["t"][:5] if x.get("t") else d["now"].strftime("%H:%M")

    # 1. 開盤＋開盤區間
    gap = x["o"] - y
    kind = "跳空開高" if gap >= y * 0.003 else ("跳空開低" if gap <= -y * 0.003 else "平開")
    s["open"] = [f"{hm} 加權指數 {round(z):,} 點，{pts(x['chg'])}；開盤 {round(x['o']):,}，{kind}。"]
    o = d.get("or")
    if o:
        where = "上方" if z > o["high"] else ("下方" if z < o["low"] else "裡面")
        a["or_where"] = where
        s["open"] += [f"開盤區間高點 {round(o['high']):,}、低點 {round(o['low']):,}，現在在區間{where}。",
                      M["open_range_short"],
                      {"上方": "今天的狀況：站上區間高點，盤勢偏多。", "下方": "今天的狀況：跌破區間低點，盤勢偏空。",
                       "裡面": "今天的狀況：還在區間裡面，多空還沒分勝負。"}[where]]
    else:
        a["or_where"] = None

    # 2. 成交值
    v = d.get("vol")
    up = x["chg"] >= 0
    if v:
        r = v["ratio"]
        s["vol"] = [f"累計成交值{'' if v['exact'] else '約'} {round(v['now']):,} 億，是過去 5 天同時段的 {r:.1f} 倍，"
                    f"推估全日 {round(v['proj']):,} 億。", M["volume"],
                    "今天的狀況：" + ("價漲量增，有人追價。" if up and r > 1.1 else "價漲量縮，追價意願弱。" if up and r < 0.9 else
                                     "價跌量增，留意有人出貨。" if not up and r > 1.1 else "價跌量縮，賣壓不重。" if not up and r < 0.9
                                     else "量和平常差不多。")]
    else:
        s["vol"] = ["成交值這次沒有取得資料。"]

    # 3. 漲跌家數＋類股
    b = d.get("breadth")
    s["breadth"] = []
    if b:
        if up:
            t = ("只有權值股在撐，上漲品質差。" if b["down"] > b["up"] else "普漲格局。" if b["up"] > b["down"] * 1.5 else
                 "漲勢集中在部分股票。")
        else:
            t = ("跌的是權值股，個股沒那麼弱。" if b["up"] > b["down"] else "普跌格局。" if b["down"] > b["up"] * 1.5 else
                 "漲跌家數差不多。")
        s["breadth"] = [f"上市上漲 {b['up']:,} 家、下跌 {b['down']:,} 家。", M["breadth"], "今天的狀況：" + t]
    sec = d.get("sectors")
    if sec:
        top, bot = sec[:3], sec[::-1][:3]
        s["breadth"] += ["類股漲幅前三：" + "、".join(n for n, _ in top) + "；跌幅前三：" + "、".join(n for n, _ in bot) + "。",
                         M["sector"]]
    if not s["breadth"]:
        s["breadth"] = ["漲跌家數和類股這次沒有取得資料。"]

    # 4. 期現貨價差
    f = d.get("fut")
    a["basis"] = None
    if f:
        basis = f["last"] - z
        a["basis"] = basis
        s["basis"] = [f"台指期 {round(f['last']):,}，{'正' if basis >= 0 else '逆'}價差 {abs(round(basis)):,} 點。",
                      M["basis_short"],
                      "今天的狀況：" + ("期貨比現貨樂觀。" if basis > 50 else "期貨比現貨悲觀。" if basis < -50 else "期現貨看法一致。")]

    # 5. 美股盤中＋新台幣
    us = d.get("us")
    s["us"] = []
    if us:
        fu = [u for u in us if u["src"] == "期貨"]
        st = [u for u in us if u["src"] != "期貨"]
        s["us"].append("美股：" + "、".join(f"{u['name']} {sgn(u['pct'])}" for u in fu + st) + "。")
        s["us"].append(M["us_overnight"])
        avg = sum(u["pct"] for u in fu) / len(fu) if fu else 0
        s["us"].append("今天的狀況：" + ("美股期貨偏強。" if avg > 0.3 else "美股期貨偏弱，今晚要留意。" if avg < -0.3 else "美股期貨變動不大。"))
    t = d.get("twd")
    if t and t.get("prev"):
        diff = t["last"] - t["prev"]
        st = "貶值" if diff > 0.01 else ("升值" if diff < -0.01 else "持平")
        s["us"] += [f"新台幣 {t['last']:.3f}，比昨天{st}。", M["twd_short"]]
    if not s["us"]:
        s["us"] = ["美股和匯率這次沒有取得資料。"]

    # 6. 支撐壓力
    lv = X.levels(d)
    a["lv"] = lv
    s["sr"] = X.sent_sr(d, lv)

    # 7. 關注標的
    share = d["vol"]["share"] if d.get("vol") else None
    rows = X.watch_lines(d, share)
    a["watch"] = rows
    s["watch"] = X.sent_watch(rows)

    # 8. 對照劇本
    s["plan"], a["now"] = X.sent_scenario(d, lv, "13:00 再看收盤前的狀況。")

    order = ["open", "vol", "breadth", "basis", "us", "sr", "watch", "plan"]
    a["sent"] = {k: s[k] for k in order if s.get(k)}
    return a


# ---------------------------------------------------------------- 圖卡
def slide_open(d, a, day):
    im, dr = X.card("開盤快報", day, f"資料時間 {d['idx']['t'][:5]}（證交所即時）")
    X.big_index(dr, d)
    X.ohlc_row(dr, d, 500)
    o = d.get("or")
    y = 660
    dr.text((50, y), "開盤區間 9:00～9:30", font=font(40, True), fill=ACCENT)
    if o:
        lo, hi, z = o["low"], o["high"], d["idx"]["z"]
        span_lo, span_hi = min(lo, z, d["idx"]["l"]) - 50, max(hi, z, d["idx"]["h"]) + 50
        X0, X1, yy = 80, 1000, y + 150
        sx = lambda v: X0 + (v - span_lo) / (span_hi - span_lo) * (X1 - X0)  # noqa: E731
        dr.line([X0, yy, X1, yy], fill=GREY, width=4)
        dr.rectangle([sx(lo), yy - 30, sx(hi), yy + 30], fill="#2a3a5c", outline=ACCENT, width=3)
        dr.text((sx(lo) - 60, yy + 45), f"{lo:,.0f}", font=font(34), fill=GREEN)
        dr.text((sx(hi) - 60, yy - 85), f"{hi:,.0f}", font=font(34), fill=RED)
        dr.polygon([(sx(z), yy - 40), (sx(z) - 18, yy - 75), (sx(z) + 18, yy - 75)], fill=WHITE)
        dr.text((50, y + 260), f"現在在區間{a['or_where']}", font=font(56, True),
                fill=RED if a["or_where"] == "上方" else (GREEN if a["or_where"] == "下方" else ACCENT))
    else:
        dr.text((50, y + 80), "未取得", font=font(60, True), fill=GREY)
    return im


def slide_vol(d, a, day):
    im, dr = X.card("成交值與漲跌家數", day)
    v = d.get("vol")
    y = 170
    if v:
        dr.text((50, y), f"累計成交值（{v['time']}）{'' if v['exact'] else '估計'}", font=font(38), fill=GREY)
        dr.text((50, y + 50), f"{round(v['now']):,} 億", font=font(110, True), fill=WHITE)
        dr.text((50, y + 190), f"過去 5 天同時段 {v['ratio']:.1f} 倍", font=font(48, True),
                fill=ACCENT if v["ratio"] >= 1 else GREY)
        dr.text((50, y + 270), f"推估全日 {round(v['proj']):,} 億　5 日均 {round(v['avg5_full']):,} 億", font=font(38), fill=WHITE)
    else:
        dr.text((50, y + 50), "成交值未取得", font=font(60, True), fill=GREY)
    b = d.get("breadth")
    y = 560
    if b:
        tot = b["up"] + b["down"] + b["flat"]
        dr.text((50, y), "上市漲跌家數", font=font(38), fill=GREY)
        for i, (lab, n, c) in enumerate((("漲", b["up"], RED), ("跌", b["down"], GREEN), ("平", b["flat"], GREY))):
            dr.text((50 + i * 330, y + 55), f"{lab} {n:,}", font=font(70, True), fill=c)
        x0 = 50
        for n, c in ((b["up"], RED), (b["flat"], GREY), (b["down"], GREEN)):
            wdt = 980 * n / tot
            dr.rectangle([x0, y + 160, x0 + wdt, y + 200], fill=c)
            x0 += wdt
    sec = d.get("sectors")
    y = 820
    if sec:
        dr.text((50, y), f"類股（{d.get('sector_src')}）", font=font(36), fill=GREY)
        for i, (n, p) in enumerate(sec[:3]):
            dr.text((50, y + 60 + i * 62), f"{n}", font=font(42, True), fill=WHITE)
            dr.text((330, y + 60 + i * 62), sgn(p), font=font(42, True), fill=colored(p))
        for i, (n, p) in enumerate(sec[::-1][:3]):
            dr.text((560, y + 60 + i * 62), f"{n}", font=font(42, True), fill=WHITE)
            dr.text((840, y + 60 + i * 62), sgn(p), font=font(42, True), fill=colored(p))
    return im


def slide_global(d, a, day):
    im, dr = X.card("期現貨價差・美股・新台幣", day)
    y = 170
    f = d.get("fut")
    if f:
        b = a["basis"]
        dr.text((50, y), f"台指期近月 {f['last']:,.0f}", font=font(48, True), fill=WHITE)
        dr.text((50, y + 75), f"{'正' if b >= 0 else '逆'}價差 {abs(round(b)):,} 點", font=font(80, True),
                fill=RED if b >= 0 else GREEN)
    y = 430
    for u in d.get("us") or []:
        dr.text((50, y), u["name"], font=font(44, True), fill=WHITE)
        dr.text((430, y), f"{u['last']:,.2f}", font=font(44, True), fill=WHITE)
        dr.text((720, y), sgn(u["pct"], 2), font=font(44, True), fill=colored(u["pct"]))
        dr.text((70, y + 58), f"{u['src']}　{u['time']}", font=font(28), fill=GREY)
        y += 120
    t = d.get("twd")
    if t and t.get("prev"):
        diff = t["last"] - t["prev"]
        y += 20
        dr.text((50, y), "美元兌新台幣", font=font(44, True), fill=WHITE)
        dr.text((430, y), f"{t['last']:.3f}", font=font(44, True), fill=WHITE)
        dr.text((720, y), f"新台幣{'貶' if diff > 0 else '升'} {abs(diff):.3f}", font=font(40, True),
                fill=GREEN if diff > 0 else RED)
    return im


def slides(d, a, day, tmp):
    s = a["sent"]
    out = [(slide_open(d, a, day), s.get("open"))]
    vol = slide_vol(d, a, day)
    out += [(vol, s.get("vol")), (vol, s.get("breadth"))]
    g = slide_global(d, a, day)
    out += [(g, s.get("basis")), (g, s.get("us")),
            (X.slide_sr(d, a["lv"], day), s.get("sr")),
            (X.slide_watch(d, a["watch"], day), s.get("watch")),
            (X.slide_plan(d, a["lv"], a["now"], day), s.get("plan"))]
    return [(im, t) for im, t in out if t]


def meta(d, a, day):
    x = d["idx"]
    parts = [f"{BRAND} 開盤快報 {day:%m/%d}", f"加權 {round(x['z']):,}（{'+' if x['chg'] >= 0 else '−'}{abs(round(x['chg'])):,}）"]
    if a.get("or_where"):
        parts.append(f"開盤區間{a['or_where']}")
    v = d.get("vol")
    if v:
        parts.append(f"量 {v['ratio']:.1f} 倍")
    desc = ("\n".join(sum(a["sent"].values(), [])) +
            "\n\n資料來源：臺灣證券交易所、臺灣期貨交易所、Yahoo Finance、Nasdaq。\n本頻道為個人學習紀錄。\n#Shorts")
    return "｜".join(parts) + " #Shorts", desc


def history_row(d, a, day):
    x, o, v, b = d["idx"], d.get("or") or {}, d.get("vol") or {}, d.get("breadth") or {}
    sec = d.get("sectors") or []
    header = ["date", "time", "index", "index_chg", "open", "or_high", "or_low", "vol_now_yi", "vol_proj_yi",
              "vol_ratio", "up", "down", "basis", "top_sector", "scenario"]
    r = lambda v_, n=0: round(v_, n) if isinstance(v_, (int, float)) else None  # noqa: E731
    row = [f"{day:%Y-%m-%d}", x["t"], r(x["z"]), r(x["chg"]), r(x["o"]), r(o.get("high")), r(o.get("low")),
           r(v.get("now")), r(v.get("proj")), r(v.get("ratio"), 2), b.get("up"), b.get("down"), r(a.get("basis")),
           sec[0][0] if sec else None, a["now"]]
    return HISTORY, header, row
