"""④ 22:00 當日總結（橫式）。

目前內容和原本 17:10 的影片一樣；1-3 到 1-7 會逐步加上融資、法人、週選、
三週期燈號、夜盤、美國數據和指標解讀。
"""
import datetime as dt
import os

from PIL import Image

from .. import econ, history, live, taifex, trend, twse, yahoo
from ..glossary import MEANING as M, QUESTIONS
from ..cards import base
from ..common import (ACCENT, BG, GREEN, GREY, RANGE, RED, TZ, WHITE, colored, font, font_path, fmt, safe,
                      updown)

NAME = "night"
LABEL = "當日總結"
SIZE = (1280, 720)
HISTORY = "history.csv"
TREND = [("^TWII", "加權指數"), ("0050.TW", "0050"), ("006208.TW", "006208")]  # 三週期燈號的對象


# ---------------------------------------------------------------- 抓資料
def fetch(day: dt.date):
    start = day - dt.timedelta(days=14)
    q = {"queryStartDate": fmt(start), "queryEndDate": fmt(day)}
    f, prev_day = taifex.futures(day, q)
    if f is None:
        return None
    d = {**f, "prev_day": prev_day}
    twse.index_close(d, day)
    taifex.option_oi(d, day, prev_day)
    # 以下各段抓不到就記錄錯誤，畫面顯示「未取得」
    d.update({"fi_fut_net": None, "fi_fut_net_prev": None, "fi_call_lots": None, "fi_call_yi": None,
              "fi_put_lots": None, "fi_put_yi": None, "pc": None, "pc_prev": None, "vix": None,
              "vix_prev": None})
    safe(d, "外資期貨資料", taifex.foreign_futures, day, prev_day, q)
    safe(d, "外資選擇權資料", taifex.foreign_options, day, q)
    safe(d, "P/C 比資料", taifex.pc_ratio, day, prev_day, q)
    safe(d, "VIX 資料", taifex.vix, day)
    d.update({"inst_foreign": None, "inst_trust": None, "inst_dealer": None, "inst_total": None})
    safe(d, "三大法人資料", twse.institutional, day)
    d["trend"] = {}
    for sym, label in TREND:
        safe(d, f"{label} 三週期", _trend, day, sym, label)
    d.update({"margin": None, "margin_prev": None, "night": None, "pre": None, "us_data": None, "us_next": None})
    safe(d, "融資資料", twse.margin, day)
    now = dt.datetime.now(TZ)
    d["live"] = now.date() == day
    if d["live"]:  # 夜盤、盤前、今天的美國數據只有當天抓得到
        safe(d, "夜盤資料", live.taifex_night)
        safe(d, "美股盤前", live.us_premarket)
        safe(d, "美國經濟數據", econ.today_us, now)
    safe(d, "明天美國數據", econ.tomorrow_us, dt.datetime.combine(day, dt.time(22), tzinfo=TZ))
    return d


def _trend(d, day, sym, label):
    d["trend"][label] = trend.analyze(yahoo.daily(sym, day))


def fetch_mock(day):
    import random
    random.seed(day.toordinal())
    idx = 38886.28
    def book(scale, shift):
        oi, oi_prev = {}, {}
        for k in range(35000, 43001, 100):
            c = int(scale * max(0, 1100 - abs(k - 40000 - shift) / 2.5 + random.randint(0, 200))) if k >= 38500 \
                else random.randint(50, 300)
            p = int(scale * max(0, 1000 - abs(k - 38000 - shift) / 3 + random.randint(0, 200))) if k <= 39500 \
                else random.randint(50, 400)
            oi[k] = {"call": c, "put": p}
            oi_prev[k] = {"call": int(c * 0.9), "put": int(p * 1.05)}
        return oi, oi_prev
    wt, wp = book(9, 300)
    mt, mp = book(6, 0)
    opt = {"week": {"code": "202612W2", "expiry": dt.date(2026, 12, 9), "today": wt, "prev": wp},
           "month": {"code": "202612", "expiry": dt.date(2026, 12, 16), "today": mt, "prev": mp}}
    return {"idx_close": idx, "idx_chg": -2077.18, "turnover_yi": 7123.4, "fut_close": 39150, "fut_chg": -1344,
            "prev_day": fmt(day - dt.timedelta(days=3)), "opt": opt, "opt_date": day,
            "fi_fut_net": -32150, "fi_fut_net_prev": -28800,
            "fi_call_lots": 4120, "fi_call_yi": 3.2, "fi_put_lots": 9830, "fi_put_yi": 12.6,
            "pc": 112.4, "pc_prev": 125.3, "vix": 43.41, "vix_prev": 46.12,
            "inst_foreign": -249.46, "inst_trust": -50.54, "inst_dealer": 18.16, "inst_total": -281.84,
            "trend": _mock_trend(day), "margin": 3712.6, "margin_prev": 3725.4, "live": True,
            "night": {"name": "臺指期126", "open": 39100, "high": 39159, "low": 38942, "last": 39062, "ref": 39043,
                      "chg": 19, "volume": 4175, "time": "21:58"},
            "pre": [{"name": "標普 500 期貨", "last": 7267.25, "prev": 7231.25, "pct": 0.50, "time": "21:58"},
                    {"name": "那斯達克期貨", "last": 26706.5, "prev": 26490.75, "pct": 0.81, "time": "21:58"},
                    {"name": "道瓊期貨", "last": 50544, "prev": 50481, "pct": 0.12, "time": "21:58"},
                    {"name": "台積電 ADR", "last": 346.17, "prev": 358.41, "pct": -3.42, "time": "21:58"},
                    {"name": "輝達", "last": 133.75, "prev": 138.81, "pct": -3.65, "time": "21:58"}],
            "us_data": [{"zh": "通膨預期", "title": "NY Fed 1-Year Consumer Inflation Expectations", "tpe": "00:00",
                         "actual": "3.5%", "forecast": "3.7%", "previous": "3.9%", "beat": False, "inflation": True},
                        {"zh": "消費信貸", "title": "Consumer Credit", "tpe": "04:00", "actual": None,
                         "forecast": "14.20B", "previous": "26.09B", "beat": None, "inflation": False}],
            "us_next": [{"zh": "聯準會利率決策", "tpe": "12/11 03:00", "impact": "High", "forecast": "4.25%",
                         "previous": "4.00%"}]}


def _mock_trend(day):
    """模擬 5 年日 K：前面上漲、最近一個月回檔，用來測畫面。"""
    import numpy as np
    import pandas as pd
    out = {}
    for i, (_, label) in enumerate(TREND):
        rng = np.random.default_rng(day.toordinal() + i)
        idx = pd.bdate_range(end=day, periods=1250)
        ret = rng.normal(0.0008, 0.011, len(idx))
        ret[-25:] -= 0.004 + 0.002 * i
        close = 15000 * np.exp(np.cumsum(ret)) / (1 if i == 0 else 200)
        df = pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                           "volume": 1e6}, index=idx.date)
        out[label] = trend.analyze(df)
    return out


# ---------------------------------------------------------------- 解讀（模板）
# 每個指標照「數字 → 意義 → 今天的狀況」三段講；「意義」從 glossary.py 拿。
def sr(today, prev, center):
    """壓力＝指數「上方」Call 未平倉前兩大的履約價；支撐＝指數「下方」Put 未平倉前兩大。
    每個是 (履約價, 口數, 比前一天增減, 前一天有沒有這個履約價)。"""
    def top2(side, lo, hi):
        ks = [k for k in today if lo <= k <= hi and today[k][side] > 0]
        ks.sort(key=lambda k: -today[k][side])
        return [(k, today[k][side], today[k][side] - prev.get(k, {}).get(side, 0), k in prev) for k in ks[:2]]
    return top2("call", center, center + RANGE), top2("put", center - RANGE, center)


def opt_label(o, same=False):
    e = o["expiry"]
    if same:
        return f"週選＝月選（{e:%m/%d} 到期）"
    if len(o["code"]) == 6:
        return f"月選 {int(o['code'][4:6])} 月（{e:%m/%d} 到期）"
    return f"週選（{e:%m/%d} 到期）"


def kfmt(k):
    return f"{k:,}" if k else "—"


def lots(v, new=True):
    if not new:
        return "新合約"
    return "持平" if v == 0 else f"{'+' if v > 0 else '−'}{abs(v):,} 口"


def yi(v):
    """億元，整數，帶買超／賣超"""
    return f"{'買超' if v >= 0 else '賣超'} {abs(round(v)):,} 億元"


def pc_streak(day, pc_today):
    """P/C 比連續上升或下降幾天（含今天），從 history.csv 讀前幾天的數字。"""
    vals = [float(r["pc"]) for r in history.load(HISTORY) if r.get("pc") and r["date"] < f"{day:%Y-%m-%d}"]
    vals.append(pc_today)
    diffs = [y - x for x, y in zip(vals, vals[1:])]
    if not diffs or diffs[-1] == 0:
        return 0, ""
    up = diffs[-1] > 0
    n = 0
    for x in reversed(diffs):
        if x != 0 and (x > 0) == up:
            n += 1
        else:
            break
    return n, "上升" if up else "下降"


def analyze(d, day, mock=False):
    a = {}
    s = {}
    idx = d["idx_close"]
    same = d["opt"]["week"]["code"] == d["opt"]["month"]["code"]
    a["opt"] = {}
    for key in ("week", "month"):
        o = d["opt"][key]
        res, sup = sr(o["today"], o["prev"], idx)
        pres, psup = sr(o["prev"], {}, idx)
        a["opt"][key] = {"label": opt_label(o, same), "res": res, "sup": sup,
                         "res_prev": pres[0][0] if pres else None, "sup_prev": psup[0][0] if psup else None}
    a["same"] = same
    w, m = a["opt"]["week"], a["opt"]["month"]
    a["res"] = w["res"][0][0] if w["res"] else None
    a["sup"] = w["sup"][0][0] if w["sup"] else None
    # 籌碼訊號分數用月選支撐的移動（月選比較穩定）
    a["m_sup"] = m["sup"][0][0] if m["sup"] else None
    a["sup_prev"] = m["sup_prev"]
    a["basis"] = d["fut_close"] - idx
    a["fi_delta"] = (d["fi_fut_net"] - d["fi_fut_net_prev"]) \
        if d["fi_fut_net"] is not None and d["fi_fut_net_prev"] is not None else 0
    score = 0
    score += 1 if a["basis"] > 0 else -1
    score += 1 if a["fi_delta"] > 0 else (-1 if a["fi_delta"] < 0 else 0)
    if a["sup_prev"] and a["m_sup"]:
        score += (a["m_sup"] > a["sup_prev"]) - (a["m_sup"] < a["sup_prev"])
    if d.get("pc_prev") and d.get("pc"):
        score += (d["pc"] > d["pc_prev"]) - (d["pc"] < d["pc_prev"])
    a["score"] = score

    # 行情與價差
    b = round(a["basis"])
    s["price"] = [
        f"今天加權指數收在 {round(idx):,} 點，{updown(d['idx_chg'])} {abs(round(d['idx_chg'])):,} 點，"
        f"成交值 {round(d['turnover_yi']):,} 億元。",
        f"台指期收在 {round(d['fut_close']):,} 點，比現貨{'高' if b >= 0 else '低'} {abs(b):,} 點，"
        f"是{'正' if b >= 0 else '逆'}價差。",
        *M["basis"],
    ]
    if 6 <= day.month <= 9:
        s["price"].append(M["basis_dividend"])
    if abs(b) <= 20:
        s["price"].append("今天期貨和現貨幾乎同價，市場情緒中性。")
    elif b > 0:
        s["price"].append(f"今天是正價差 {b:,} 點，期貨比現貨貴，市場對後面偏樂觀。")
    else:
        s["price"].append(f"今天是逆價差 {abs(b):,} 點，期貨比現貨便宜，市場對後面偏悲觀。")

    # 三大法人現貨
    if d.get("inst_foreign") is None:
        s["inst"] = ["三大法人買賣超今天沒有取得資料。", *M["inst"]]
    else:
        f_, up = d["inst_foreign"], d["idx_chg"] >= 0
        s["inst"] = [
            f"現貨三大法人：外資{yi(f_)}，投信{yi(d['inst_trust'])}，自營商{yi(d['inst_dealer'])}，"
            f"合計{yi(d['inst_total'])}。",
            *M["inst"],
        ]
        if abs(f_) < 10:
            s["inst"].append("今天外資買賣不大，態度偏觀望。")
        elif f_ < 0 and not up:
            s["inst"].append("今天外資賣超、指數下跌，方向一致，外資是主要的賣壓來源。")
        elif f_ > 0 and up:
            s["inst"].append("今天外資買超、指數上漲，方向一致，外資是推升指數的主力。")
        elif f_ < 0 and up:
            s["inst"].append("今天外資賣超，指數卻上漲，代表撐盤的不是外資，要留意漲勢能不能延續。")
        else:
            s["inst"].append("今天外資買超，指數卻下跌，代表賣壓來自其他人，外資在逢低承接。")
        if day.month in (3, 6, 9, 12) and day.day >= 15 and d["inst_trust"] > 0:
            s["inst"].append("投信買超，又接近季底，可能有作帳行情。")

    # 支撐壓力（週選＋月選，第一大和第二大）
    def line(name, side, rows):
        if not rows:
            return f"{name}在指數 {RANGE:,} 點範圍內沒有資料。"
        k, oi, chg, had = rows[0]
        t = f"{name}第一大在 {k:,}，{side} {oi:,} 口，比前一天 {lots(chg, had)}"
        if len(rows) > 1:
            k2, oi2, chg2, had2 = rows[1]
            t += f"；第二大在 {k2:,}，{oi2:,} 口，{lots(chg2, had2)}"
        return t + "。"

    s["sr_num"] = []
    for key in (("week",) if same else ("week", "month")):
        o = a["opt"][key]
        s["sr_num"] += [f"{o['label']}：" + line("壓力", "Call", o["res"]), line("支撐", "Put", o["sup"])]

    s["sr"] = [*M["sr"], *([] if same else [M["sr_week_month"]]), M["sr_rank"], M["sr_change"]]
    today = []
    if a["res"] and a["sup"]:
        today.append(f"今天指數 {round(idx):,}，離週選壓力 {a['res'] - round(idx):,} 點，離支撐 {round(idx) - a['sup']:,} 點，"
                     f"比較靠近{'壓力' if a['res'] - idx < idx - a['sup'] else '支撐'}。")
    for name, rows in (("壓力", w["res"]), ("支撐", w["sup"])):
        if len(rows) == 2:
            (k1, o1, c1, h1), (k2, o2, c2, h2) = rows
            if o2 >= o1 * 0.8:
                lo_, hi_ = sorted((k1, k2))
                today.append(f"週選{name}第一大和第二大口數接近，{name}是 {lo_:,} 到 {hi_:,} 的區間。")
            else:
                today.append(f"週選{name}第一大口數明顯比較多，{k1:,} 這個價位比較明確。")
            if h1 and c1 != 0:
                today.append(f"{name} {k1:,} 的口數{'增加' if c1 > 0 else '減少'}，代表賣方在{'加強防守' if c1 > 0 else '撤退'}。")
    moves = []
    for name, o in (("週選", w), ("月選", m)) if not same else (("週選", w),):
        now_r = o["res"][0][0] if o["res"] else None
        now_s = o["sup"][0][0] if o["sup"] else None
        if o["res_prev"] and now_r and now_r != o["res_prev"]:
            moves.append(f"{name}壓力從 {o['res_prev']:,} {'上移' if now_r > o['res_prev'] else '下移'}到 {now_r:,}")
        if o["sup_prev"] and now_s and now_s != o["sup_prev"]:
            moves.append(f"{name}支撐從 {o['sup_prev']:,} {'上移' if now_s > o['sup_prev'] else '下移'}到 {now_s:,}")
    today.append(M["sr_move"] + ("今天" + "；".join(moves) + "。" if moves else "今天第一大的價位都沒有移動，區間沒變。"))
    s["sr"] += today

    # 外資期貨與選擇權
    net, dl = d["fi_fut_net"], a["fi_delta"]
    s["fi"] = []
    if net is None:
        s["fi"] += ["外資台指期部位今天沒有取得資料。", *M["fi_fut"]]
    else:
        side = "多單" if net >= 0 else "空單"
        chg = "跟前一天差不多" if dl == 0 else \
            f"比前一天{'偏多' if dl > 0 else '偏空'}調整 {abs(round(dl)):,} 口"
        s["fi"] += [f"外資台指期淨{side} {abs(round(net)):,} 口，{chg}。", *M["fi_fut"]]
        if dl == 0:
            s["fi"].append("今天部位幾乎沒變，外資態度不變。")
        elif net < 0:
            s["fi"].append("今天淨空單增加，外資在加碼避險或看空。" if dl < 0
                           else "今天淨空單減少，外資在回補空單，偏空的力道減弱。")
        else:
            s["fi"].append("今天淨多單增加，外資加碼看多。" if dl > 0 else "今天淨多單減少，外資看多的力道減弱。")
    c, p_ = d["fi_call_lots"], d["fi_put_lots"]
    if c is None or p_ is None:
        s["fi_opt"] = ["外資選擇權部位今天沒有取得資料。", *M["fi_opt"]]
    else:
        s["fi_opt"] = [
            f"外資選擇權：Call 淨{'買' if c >= 0 else '賣'} {abs(round(c)):,} 口，"
            f"Put 淨{'買' if p_ >= 0 else '賣'} {abs(round(p_)):,} 口。",
            *M["fi_opt"],
        ]
        if c >= 0 and p_ < 0:
            s["fi_opt"].append("今天 Call 淨買、Put 淨賣，兩邊都押上漲，外資選擇權部位偏多。")
        elif c < 0 and p_ >= 0:
            s["fi_opt"].append("今天 Call 淨賣、Put 淨買，兩邊都押下跌或避險，部位偏空。")
        elif c >= 0 and p_ >= 0:
            s["fi_opt"].append("今天 Call 和 Put 都淨買，押的是波動變大，方向不明確。")
        else:
            s["fi_opt"].append("今天 Call 和 Put 都淨賣，押的是盤整、波動變小。")

    # P/C 比
    pc = d["pc"]
    if pc is None:
        s["pc"] = ["P/C 比今天沒有取得資料。", *M["pc"]]
    else:
        line = f"P/C 比是 {pc:.0f}%"
        if d.get("pc_prev"):
            line += f"，前一天是 {d['pc_prev']:.0f}%"
        s["pc"] = [line + "。", *M["pc"]]
        today = f"今天在 100% {'以上，偏多' if pc >= 100 else '以下，偏空'}"
        if not mock:
            n, way = pc_streak(day, pc)
            if n >= 2:
                today += f"；而且已經連續 {n} 天{way}"
            elif way:
                today += f"；比前一天{way}"
        elif d.get("pc_prev"):
            today += f"；比前一天{'上升' if pc > d['pc_prev'] else '下降'}"
        s["pc"].append(today + "。")

    # 台指 VIX
    v = d.get("vix")
    if not v:
        s["vix"] = ["台指 VIX 今天沒有取得資料。", *M["vix"]]
    else:
        lvl = "超過 30，市場預期波動劇烈" if v > 30 else ("低於 20，市場相對平靜" if v < 20 else "在 20 到 30 之間，市場有點緊張")
        vp = d.get("vix_prev")
        s["vix"] = [f"台指 VIX 是 {v:.1f}" + (f"，前一天 {vp:.1f}。" if vp else "。"), *M["vix"]]
        trend_ = ""
        if vp:
            trend_ = "，比前一天上升，市場更緊張" if v > vp else ("，比前一天下降，緊張程度稍微緩和" if v < vp else "，和前一天差不多")
        s["vix"].append(f"今天{lvl}{trend_}。")

    # 三週期燈號、趨勢樣板、大盤階段
    tr = d.get("trend") or {}
    t = tr.get("加權指數")
    if not t:
        s["trend"] = ["三週期燈號今天沒有取得資料。", *M["lights"]]
        s["template"], s["stage"] = [], []
    else:
        lights = lambda x: f"月線{x['month']}燈、週線{x['week']}燈、日線{x['day']}燈"  # noqa: E731
        s["trend"] = [f"三週期燈號：加權指數{lights(t)}。"]
        others = [(k, v) for k, v in tr.items() if k != "加權指數"]
        if others and all((v["month"], v["week"], v["day"]) == (t["month"], t["week"], t["day"]) for _, v in others):
            s["trend"].append(f"{'和'.join(k for k, _ in others)} 的燈號跟加權指數一樣。")
        else:
            s["trend"] += [f"{k}：{lights(v)}。" for k, v in others]
        s["trend"] += M["lights"]
        if t["month"] == trend.RED:
            s["trend"].append("今天加權指數月線是紅燈，代表長期趨勢不在多方。")
        elif t["week"] == trend.RED:
            s["trend"].append("今天加權指數週線是紅燈，代表可能離開第二階段。")
        elif t["month"] == t["week"] == t["day"] == trend.GREEN:
            s["trend"].append("今天三個週期都是綠燈，代表大方向、結構和時機一致向上。")
        elif t["month"] == t["week"] == trend.GREEN:
            s["trend"].append("今天月線和週線是綠燈、日線在整理，代表大方向沒變，要等日線重新轉強。")
        else:
            s["trend"].append("今天三個週期方向不一致，代表市場在整理，方向還不明確。")

        n = t["template_ok"]
        s["template"] = [f"加權指數的趨勢樣板，7 條符合 {n} 條。", *M["template"]]
        miss = [f"第 {i} 條，{desc}" for i, desc, ok in t["template"] if not ok]
        s["template"].append("今天七條全部符合，上升趨勢完整。" if not miss else
                             "今天沒有符合的是：" + "；".join(miss) + "。")

        s["stage"] = [f"用週線判斷，大盤目前是{trend.STAGE_NAME[t['stage']]}，因為{t['stage_note']}。", *M["stage"]]
        s["stage"].append("今天大盤在第二階段，代表多方環境還在。" if t["stage"] == 2 else
                          "今天大盤不在第二階段，照規則代表要提高現金比重。")

    # 融資餘額
    mg, mp = d.get("margin"), d.get("margin_prev")
    if mg is None:
        s["margin"] = ["融資餘額今天還沒公布，或沒有取得資料。", *M["margin"]]
    else:
        ch = mg - (mp or mg)
        s["margin"] = [f"融資餘額 {round(mg):,} 億元，" + ("和前一天差不多。" if round(ch) == 0 else
                       f"比前一天{'增加' if ch > 0 else '減少'} {abs(round(ch)):,} 億元。"), *M["margin"]]
        up = d["idx_chg"] >= 0
        if round(ch) == 0:
            s["margin"].append("今天融資幾乎沒變，散戶態度觀望。")
        elif up and ch < 0:
            s["margin"].append("今天指數漲、融資減，籌碼往法人集中，比較安定。")
        elif up and ch > 0:
            s["margin"].append("今天指數漲、融資也增加，散戶在追價，要留意籌碼變得比較浮動。")
        elif not up and ch > 0:
            s["margin"].append("今天指數跌、融資卻增加，散戶在接刀，是風險訊號。")
        else:
            s["margin"].append("今天指數跌、融資也減少，散戶在退場或被斷頭，籌碼在清洗。")

    # 夜盤
    n_ = d.get("night")
    if not n_:
        s["night"] = ["這次沒有取得夜盤即時資料。" if d.get("live") else "這次是補做過去的日期，沒有夜盤即時資料。"]
    else:
        nc = round(n_["last"] - n_["ref"])
        s["night"] = [f"台指期夜盤到 {n_['time']}，現價 {round(n_['last']):,}，和今天日盤結算價 {round(n_['ref']):,} 比，"
                      f"{'漲' if nc >= 0 else '跌'} {abs(nc):,} 點；今晚最高 {round(n_['high']):,}、最低 {round(n_['low']):,}。",
                      *M["night"]]
        if nc > 50:
            t_ = "今晚夜盤偏強，明天開盤容易偏多"
        elif nc < -50:
            t_ = "今晚夜盤偏弱，明天開盤容易偏空"
        else:
            t_ = "今晚夜盤在平盤附近，國際消息的影響不大"
        if a["res"] and n_["last"] > a["res"]:
            t_ += f"；而且已經站上週選壓力 {a['res']:,}"
        elif a["sup"] and n_["last"] < a["sup"]:
            t_ += f"；而且已經跌破週選支撐 {a['sup']:,}"
        s["night"].append(t_ + "。")

    # 美股盤前
    pre = d.get("pre")
    if not pre:
        s["pre"] = []
    else:
        pct = lambda x: f"{x['name']}{'漲' if x['pct'] >= 0 else '跌'} {abs(x['pct']):.1f}%"  # noqa: E731
        fut = [x for x in pre if "期貨" in x["name"]]
        stk = [x for x in pre if "期貨" not in x["name"]]
        s["pre"] = []
        if fut:
            s["pre"].append(f"美股盤前，{fut[0]['time']} 的報價：" + "、".join(pct(x) for x in fut) + "。")
        if stk:
            s["pre"].append("個股：" + "、".join(pct(x) for x in stk) + "（和前一個常規盤收盤比）。")
        s["pre"] += M["premarket"]
        avg = sum(x["pct"] for x in fut) / len(fut) if fut else 0
        s["pre"].append("今天美股期貨偏多，今晚美股開盤可能偏強。" if avg > 0.3 else
                        "今天美股期貨偏弱，今晚美股開盤可能偏弱。" if avg < -0.3 else
                        "今天美股期貨變動不大，今晚開盤可能平穩。")

    # 美國經濟數據
    us = d.get("us_data")
    if us is None:
        s["us"] = [] if not d.get("live") else ["今天的美國經濟數據沒有取得。"]
    elif not us:
        s["us"] = ["今天沒有重要的美國經濟數據公布。"]
    else:
        s["us"] = []
        for x in us[:4]:
            if x["actual"]:
                cmp_ = "符合預期" if x["beat"] is None else ("高於預期" if x["beat"] else "低於預期")
                s["us"].append(f"{x['zh']}，台北 {x['tpe']} 公布：實際 {x['actual']}，預測 {x['forecast'] or '無'}，"
                               f"前值 {x['previous'] or '無'}，{cmp_}。")
            else:
                s["us"].append(f"{x['zh']}，預計台北 {x['tpe']} 公布，預測 {x['forecast'] or '無'}，前值 {x['previous'] or '無'}。")
        s["us"] += M["us_data"]
        infl = [x for x in us if x["inflation"] and x["beat"] is not None]
        if any(x["beat"] for x in infl):
            s["us"].append("今天有通膨數據高於預期，市場會擔心降息變慢，對股市偏壓力。")
        elif infl:
            s["us"].append("今天通膨數據低於預期，降息的想像增加，對股市比較有利。")
        elif any(x["actual"] for x in us):
            s["us"].append("今天公布的數據不是通膨類，對市場的影響通常比較小。")
        else:
            s["us"].append("今天的數據還沒公布，明天早上七點的影片會整理結果。")

    # 小結
    tone = "大致偏多" if score >= 2 else ("大致偏空" if score <= -2 else "多空分歧")
    s["sum"] = [
        f"今天的籌碼訊號分數是 {score:+d}，{tone}。",
        M["score"],
        f"明天先看週選下方 {a['sup']:,} 支撐和上方 {a['res']:,} 壓力守不守得住。",
    ]

    # 明日行事曆
    nxt = day + dt.timedelta(days=3 if day.weekday() == 4 else 1)
    cal = [f"明天是 {nxt:%m/%d}（{'一二三四五六日'[nxt.weekday()]}）。"]
    if nxt.weekday() == 2:
        third = nxt.day >= 15 and nxt.day <= 21
        cal.append(f"明天是{'月選和週選' if third else '週選'}結算日，13:30 結算。" + M["settle"])
    us_next = d.get("us_next") or []
    if us_next:
        cal.append("明晚的美國數據：" + "；".join(
            f"{x['tpe']} {x['zh']}" + (f"，預測 {x['forecast']}" if x["forecast"] else "") for x in us_next[:4]) + "。")
    else:
        cal.append("明晚沒有重要的美國數據。")
    s["cal"] = cal
    a["next_day"] = nxt

    # 自問一題
    qi = day.toordinal() % len(QUESTIONS)
    a["q_id"] = qi
    s["question"] = [f"最後是今天的自問一題：{QUESTIONS[qi][0]}", "你可以先想一想，答案明天早上七點公布。以上是今天的學習紀錄。"]

    # 說明欄的順序和影片一樣
    order = ["price", "inst", "margin", "fi", "fi_opt", "sr_num", "sr", "pc", "vix", "trend", "template", "stage",
             "night", "us", "pre", "sum", "cal", "question"]
    a["sent"] = {k: s[k] for k in order if k in s}
    return a


# ---------------------------------------------------------------- 圖卡
def slide_price(d, a, day):
    im, dr = base("今日行情", day, SIZE)
    dr.text((80, 120), "加權指數", font=font(32), fill=GREY)
    dr.text((80, 165), f"{round(d['idx_close']):,}", font=font(96, True), fill=colored(d["idx_chg"]))
    dr.text((80, 285), f"{'▲' if d['idx_chg'] >= 0 else '▼'} {abs(round(d['idx_chg'])):,}", font=font(40, True),
            fill=colored(d["idx_chg"]))
    dr.text((700, 120), "台指期近月", font=font(32), fill=GREY)
    dr.text((700, 165), f"{round(d['fut_close']):,}", font=font(72, True), fill=colored(d["fut_chg"]))
    dr.text((700, 260), f"{'正' if a['basis'] >= 0 else '逆'}價差 {abs(round(a['basis'])):,} 點",
            font=font(34), fill=WHITE)
    dr.text((700, 310), f"成交值 {round(d['turnover_yi']):,} 億元", font=font(30), fill=WHITE)
    return im


def slide_chart(d, a, day, tmp):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fp = font_path()
    font_manager.fontManager.addfont(fp)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=fp).get_name()
    idx = d["idx_close"]
    book = d["opt"]["week"]["today"]
    ks = sorted(k for k in book if abs(k - idx) <= RANGE)
    calls = [book[k]["call"] for k in ks]
    puts = [book[k]["put"] for k in ks]
    fig, ax = plt.subplots(figsize=(12.8, 4.5), dpi=100)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    step = (ks[1] - ks[0]) if len(ks) > 1 else 100
    wbar = step * 0.4
    ax.bar([k - wbar / 2 for k in ks], calls, width=wbar, color=RED, label="Call 未平倉（壓力）")
    ax.bar([k + wbar / 2 for k in ks], puts, width=wbar, color=GREEN, label="Put 未平倉（支撐）")
    ax.axvline(idx, color=ACCENT, ls="--", lw=2)
    top = max(calls + puts) if ks else 1
    ax.set_ylim(0, top * 1.25)
    ax.text(idx, top * 1.02, f"指數 {round(idx):,}", color=ACCENT, ha="center", fontsize=14)
    for k, lab, c in ((a["res"], "壓力", RED), (a["sup"], "支撐", GREEN)):
        if k:
            ax.annotate(f"{lab} {k:,}", (k, top * 1.1), color=c, ha="center", fontsize=16, weight="bold",
                        bbox=dict(boxstyle="round", fc=BG, ec=c))
    ax.tick_params(colors=GREY, labelsize=11)
    for sp in ax.spines.values():
        sp.set_color("#334")
    ax.legend(facecolor=BG, labelcolor=WHITE, edgecolor="#334", fontsize=12, loc="upper left")
    ax.set_ylabel("口數", color=GREY)
    fig.tight_layout()
    p = tmp / "chart.png"
    fig.savefig(p, facecolor=BG)
    plt.close(fig)
    im, dr = base(f"選擇權支撐壓力｜{a['opt']['week']['label']}", day, SIZE)
    im.paste(Image.open(p).convert("RGB"), (0, 75))
    dr.text((40, SIZE[1] - 34), f"OI 資料：{d['opt_date']:%m/%d} 盤後", font=font(18), fill=GREY)
    return im


def slide_sr_table(d, a, day):
    """背景第三節的格式：週選、月選各列壓力和支撐的第一大、第二大，加口數和增減。"""
    im, dr = base("選擇權支撐壓力（第一大、第二大）", day, SIZE)
    dr.text((SIZE[0] - 260, 80), f"OI 資料：{d['opt_date']:%m/%d} 盤後", font=font(20), fill=GREY)
    keys = ("week",) if a["same"] else ("week", "month")
    y = 115
    for key in keys:
        o = a["opt"][key]
        dr.text((60, y), o["label"], font=font(32, True), fill=ACCENT)
        y += 52
        for name, side, rows, c in (("壓力", "Call", o["res"], RED), ("支撐", "Put", o["sup"], GREEN)):
            dr.text((80, y), name, font=font(30, True), fill=c)
            for i, (k, oi, chg, had) in enumerate(rows):
                x = 180 + i * 520
                dr.text((x, y), f"{'①②'[i]} {k:,}", font=font(30, True), fill=WHITE)
                dr.text((x + 175, y + 5), f"{side} {oi:,} 口（{lots(chg, had)}）", font=font(22), fill=GREY)
            y += 50
        y += 25
    dr.text((60, y), f"範圍：壓力在指數上方 {RANGE:,} 點內，支撐在指數下方 {RANGE:,} 點內（指數 {round(d['idx_close']):,}）",
            font=font(20), fill=GREY)
    return im


def slide_inst(d, a, day):
    im, dr = base("三大法人現貨買賣超", day, SIZE)
    items = [("外資", d.get("inst_foreign")), ("投信", d.get("inst_trust")),
             ("自營商", d.get("inst_dealer")), ("合計", d.get("inst_total"))]
    if items[0][1] is None:
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    top = max(abs(v) for _, v in items) or 1
    # 左邊名稱、中間長條（中線左邊賣超、右邊買超）、右邊數字，三欄分開不重疊
    mid, half, y = 590, 330, 120
    dr.text((mid - half, y - 40), "← 賣超", font=font(24), fill=GREEN)
    dr.text((mid + half - 80, y - 40), "買超 →", font=font(24), fill=RED)
    dr.line([(mid, y - 10), (mid, y + 4 * 95 - 20)], fill=GREY, width=2)
    for i, (name, v) in enumerate(items):
        yy = y + i * 95
        w = int(half * abs(v) / top)
        x0, x1 = (mid, mid + w) if v >= 0 else (mid - w, mid)
        dr.rectangle([x0, yy, x1, yy + 60], fill=colored(v))
        dr.text((60, yy + 8), name, font=font(40, True), fill=WHITE)
        dr.text((960, yy + 10), f"{'+' if v >= 0 else '−'}{abs(round(v)):,} 億元", font=font(36, True),
                fill=colored(v))
    return im


def slide_fi(d, a, day):
    im, dr = base("外資動向", day, SIZE)
    net = d["fi_fut_net"]
    dr.text((80, 120), "台指期 未平倉淨口數", font=font(32), fill=GREY)
    if net is None:
        dr.text((80, 165), "未取得", font=font(72, True), fill=GREY)
    else:
        dr.text((80, 165), f"{'淨多' if net >= 0 else '淨空'} {abs(round(net)):,} 口", font=font(72, True),
                fill=colored(net))
        dr.text((80, 265), f"較前日 {'+' if a['fi_delta'] >= 0 else '−'}{abs(round(a['fi_delta'])):,} 口",
                font=font(36), fill=colored(a["fi_delta"]))
    dr.text((720, 120), "選擇權 未平倉淨額", font=font(32), fill=GREY)
    for i, (k, lab) in enumerate((("call", "Call"), ("put", "Put"))):
        lots, yi = d[f"fi_{k}_lots"], d[f"fi_{k}_yi"]
        if lots is None:
            dr.text((720, 175 + i * 70), f"{lab}  未取得", font=font(34), fill=GREY)
            continue
        dr.text((720, 175 + i * 70), f"{lab}  淨{'買' if lots >= 0 else '賣'} {abs(round(lots)):,} 口"
                f"（{round(yi):,} 億）", font=font(34), fill=WHITE)
    return im


def slide_pcvix(d, a, day):
    im, dr = base("P/C 比與 VIX", day, SIZE)
    pc = d["pc"]
    dr.text((120, 120), "P/C 比（未平倉）", font=font(32), fill=GREY)
    dr.text((120, 165), "未取得" if pc is None else f"{pc:.0f}%",
            font=font(96, True), fill=WHITE)
    if d.get("pc_prev") and pc is not None:
        dr.text((120, 285), f"前一天 {d['pc_prev']:.0f}%",
                font=font(30), fill=GREY)
    dr.text((720, 120), "台指 VIX", font=font(32), fill=GREY)
    v = d.get("vix")
    dr.text((720, 165), f"{v:.1f}" if v else "未取得", font=font(96, True),
            fill=(RED if v and v > 30 else WHITE))
    return im


LIGHT_COLOR = {"綠": "#2ecc71", "黃": "#f5b942", "紅": "#ff4d4f"}


def slide_lights(d, a, day):
    im, dr = base("三週期燈號", day, SIZE)
    tr = d.get("trend") or {}
    if not tr:
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    cols = [("月線", "month"), ("週線", "week"), ("日線", "day")]
    x0, xs, y0 = 70, [430, 600, 770], 105
    for (name, _), x in zip(cols, xs):
        dr.text((x - 30, y0), name, font=font(30), fill=GREY)
    dr.text((900, y0), "趨勢樣板", font=font(30), fill=GREY)
    for i, (label, t) in enumerate(tr.items()):
        yy = y0 + 60 + i * 95
        dr.text((x0, yy + 5), label, font=font(42, True), fill=WHITE)
        for (_, key), x in zip(cols, xs):
            c = LIGHT_COLOR[t[key]]
            dr.ellipse([x - 32, yy, x + 32, yy + 64], fill=c)
            dr.text((x - 14, yy + 12), t[key], font=font(30, True), fill=BG)
        dr.text((920, yy + 8), f"{t['template_ok']} / 7", font=font(42, True), fill=WHITE)
    t = tr.get("加權指數")
    if t:
        dr.text((x0, 480), f"大盤階段：{trend.STAGE_NAME[t['stage']]}", font=font(36, True),
                fill="#2ecc71" if t["stage"] == 2 else ACCENT)
    dr.text((x0, 530), "綠＝價格在均線上、均線上彎　紅＝價格在均線下、均線下彎　黃＝整理", font=font(22), fill=GREY)
    return im


def slide_template(d, a, day):
    im, dr = base("加權指數 趨勢樣板", day, SIZE)
    t = (d.get("trend") or {}).get("加權指數")
    if not t:
        dr.text((80, 200), "未取得", font=font(96, True), fill=GREY)
        return im
    p = t["close"]
    vals = {
        1: f"收盤 {p:,.0f}｜150日 {t['ma150']:,.0f}｜200日 {t['ma200']:,.0f}",
        2: f"150日 {t['ma150']:,.0f}｜200日 {t['ma200']:,.0f}",
        3: f"200日 {t['ma200']:,.0f}｜1 個月前 {t['ma200_1m']:,.0f}",
        4: f"50日 {t['ma50']:,.0f}｜150日 {t['ma150']:,.0f}｜200日 {t['ma200']:,.0f}",
        5: f"收盤 {p:,.0f}｜50日 {t['ma50']:,.0f}",
        6: f"52 週低點 {t['lo52']:,.0f}｜高出 {(p / t['lo52'] - 1) * 100:.0f}%",
        7: f"52 週高點 {t['hi52']:,.0f}｜距離 {(1 - p / t['hi52']) * 100:.0f}%",
    }
    for j, (i, desc, ok) in enumerate(t["template"]):
        yy = 95 + j * 62
        dr.text((60, yy), "✓" if ok else "×", font=font(36, True), fill="#2ecc71" if ok else RED)
        dr.text((110, yy + 2), f"{i}. {desc}", font=font(28), fill=WHITE if ok else GREY)
        dr.text((700, yy + 6), vals[i], font=font(22), fill=GREY)
    dr.text((60, 95 + 7 * 62), f"符合 {t['template_ok']} / 7（第 8 條 RS 排名，指數不適用）", font=font(26, True),
            fill=ACCENT)
    return im


def slide_margin(d, a, day):
    im, dr = base("融資餘額", day, SIZE)
    mg, mp = d.get("margin"), d.get("margin_prev")
    dr.text((80, 120), "融資餘額（上市）", font=font(32), fill=GREY)
    if mg is None:
        dr.text((80, 165), "未取得", font=font(96, True), fill=GREY)
        return im
    ch = mg - (mp or mg)
    dr.text((80, 165), f"{round(mg):,} 億元", font=font(96, True), fill=WHITE)
    dr.text((80, 285), f"較前日 {'+' if ch >= 0 else '−'}{abs(round(ch)):,} 億元", font=font(40, True), fill=colored(ch))
    dr.text((760, 120), "加權指數", font=font(32), fill=GREY)
    dr.text((760, 165), f"{'▲' if d['idx_chg'] >= 0 else '▼'} {abs(round(d['idx_chg'])):,} 點", font=font(56, True),
            fill=colored(d["idx_chg"]))
    dr.text((760, 250), "指數漲、融資減 → 籌碼安定", font=font(24), fill=GREY)
    dr.text((760, 285), "指數跌、融資增 → 散戶接刀", font=font(24), fill=GREY)
    return im


def slide_night_pre(d, a, day):
    im, dr = base("台指期夜盤、美股盤前", day, SIZE)
    n_ = d.get("night")
    dr.text((60, 100), "台指期夜盤", font=font(30), fill=GREY)
    if n_:
        nc = n_["last"] - n_["ref"]
        dr.text((60, 145), f"{round(n_['last']):,}", font=font(80, True), fill=colored(nc))
        dr.text((60, 250), f"{'▲' if nc >= 0 else '▼'} {abs(round(nc)):,}（對日盤結算 {round(n_['ref']):,}）",
                font=font(28, True), fill=colored(nc))
        dr.text((60, 300), f"高 {round(n_['high']):,}　低 {round(n_['low']):,}", font=font(28), fill=WHITE)
        dr.text((60, 345), f"資料時間 {n_['time']}", font=font(22), fill=GREY)
    else:
        dr.text((60, 145), "未取得", font=font(72, True), fill=GREY)
    dr.text((640, 100), "美股盤前（和前一常規盤收盤比）", font=font(26), fill=GREY)
    for i, x in enumerate(d.get("pre") or []):
        y = 150 + i * 62
        dr.text((640, y), x["name"], font=font(30, True), fill=WHITE)
        dr.text((900, y), f"{x['last']:,.2f}", font=font(28), fill=WHITE)
        dr.text((1090, y), f"{'+' if x['pct'] >= 0 else '−'}{abs(x['pct']):.1f}%", font=font(30, True),
                fill=colored(x["pct"]))
    if not d.get("pre"):
        dr.text((640, 150), "未取得", font=font(56, True), fill=GREY)
    return im


def slide_us_data(d, a, day):
    im, dr = base("今天的美國經濟數據", day, SIZE)
    heads = [("數據", 50), ("台北時間", 470), ("實際", 640), ("預測", 800), ("前值", 960), ("對預期", 1110)]
    for h, x in heads:
        dr.text((x, 100), h, font=font(26), fill=GREY)
    for i, r in enumerate((d.get("us_data") or [])[:7]):
        y = 150 + i * 58
        dr.text((50, y), r["zh"][:16], font=font(28, True), fill=WHITE)
        dr.text((470, y), r["tpe"] or "—", font=font(28), fill=WHITE)
        dr.text((640, y), r["actual"] or "未公布", font=font(28, True), fill=WHITE if r["actual"] else GREY)
        dr.text((800, y), r["forecast"] or "—", font=font(28), fill=WHITE)
        dr.text((960, y), r["previous"] or "—", font=font(28), fill=GREY)
        if r["actual"]:
            tag, c = ("符合", WHITE) if r["beat"] is None else (("高於", RED) if r["beat"] else ("低於", GREEN))
            dr.text((1110, y), tag, font=font(28, True), fill=c)
    return im


def slide_calendar(d, a, day):
    im, dr = base("明日行事曆＋自問一題", day, SIZE)
    nxt = a["next_day"]
    dr.text((60, 100), f"明天 {nxt:%m/%d}（{'一二三四五六日'[nxt.weekday()]}）", font=font(34, True), fill=ACCENT)
    y = 160
    if nxt.weekday() == 2:
        third = 15 <= nxt.day <= 21
        dr.text((80, y), f"● {'月選＋週選' if third else '週選'}結算日（13:30）", font=font(30), fill=WHITE)
        y += 52
    for x in (d.get("us_next") or [])[:4]:
        dr.text((80, y), f"● {x['tpe']}　{x['zh']}" + (f"（預測 {x['forecast']}）" if x["forecast"] else ""),
                font=font(30), fill=WHITE)
        y += 52
    if y == 160:
        dr.text((80, y), "● 沒有特別的事件", font=font(30), fill=GREY)
        y += 52
    q = QUESTIONS[a["q_id"]][0]
    dr.rounded_rectangle([50, max(y + 20, 380), SIZE[0] - 50, max(y + 20, 380) + 130], 16, outline=ACCENT, width=3)
    dr.text((80, max(y + 20, 380) + 15), "自問一題", font=font(26, True), fill=ACCENT)
    dr.text((80, max(y + 20, 380) + 60), q, font=font(32, True), fill=WHITE)
    return im


def slide_sum(d, a, day):
    im, dr = base("今日小結", day, SIZE)
    tone = "偏多" if a["score"] >= 2 else ("偏空" if a["score"] <= -2 else "分歧")
    dr.text((80, 120), "籌碼訊號", font=font(32), fill=GREY)
    dr.text((80, 165), tone, font=font(110, True),
            fill=RED if tone == "偏多" else GREEN if tone == "偏空" else ACCENT)
    dr.text((640, 120), "週選第一大", font=font(28), fill=GREY)
    dr.text((640, 160), f"壓力 {a['res']:,}" if a["res"] else "壓力 —", font=font(52, True), fill=RED)
    dr.text((640, 235), f"支撐 {a['sup']:,}" if a["sup"] else "支撐 —", font=font(52, True), fill=GREEN)
    return im


def slides(d, a, day, tmp):
    """影片順序照背景第二節④：收盤 → 法人 → 融資 → 期貨與選擇權 → 三週期 → 夜盤 → 美國數據 → 盤前 → 小結 → 明日 → 自問一題"""
    s = a["sent"]
    fi, pcvix, lights = slide_fi(d, a, day), slide_pcvix(d, a, day), slide_lights(d, a, day)
    out = [(slide_price(d, a, day), s["price"]), (slide_inst(d, a, day), s["inst"]),
           (slide_margin(d, a, day), s["margin"]),
           (fi, s["fi"]), (fi, s["fi_opt"]),
           (slide_sr_table(d, a, day), s["sr_num"]), (slide_chart(d, a, day, tmp), s["sr"]),
           (pcvix, s["pc"]), (pcvix, s["vix"]), (lights, s["trend"])]
    if s["template"]:
        out += [(slide_template(d, a, day), s["template"]), (lights, s["stage"])]
    night = slide_night_pre(d, a, day)
    out.append((night, s["night"]))
    if s["us"]:
        out.append((slide_us_data(d, a, day), s["us"]))
    if s["pre"]:
        out.append((night, s["pre"]))
    cal = slide_calendar(d, a, day)
    out += [(slide_sum(d, a, day), s["sum"]), (cal, s["cal"]), (cal, s["question"])]
    return [(im, sent) for im, sent in out if sent]


# ---------------------------------------------------------------- 標題、說明欄、歷史紀錄
def meta(d, a, day):
    from ..common import BRAND
    title = (f"{BRAND} {day:%Y/%m/%d}｜加權 {round(d['idx_close']):,}（{updown(d['idx_chg'])}"
             f"{abs(round(d['idx_chg'])):,}）週選支撐 {kfmt(a['sup'])} 壓力 {kfmt(a['res'])}")
    desc = ("\n".join(sum(a["sent"].values(), []))
            + "\n\n資料來源：臺灣期貨交易所、臺灣證券交易所盤後公開資料、Yahoo Finance。\n本頻道為個人學習紀錄。")
    return title, desc


def history_row(d, a, day):
    header = ["date", "index", "index_chg", "futures", "basis", "resistance", "support",
              "fi_fut_net", "pc", "vix", "signal_score", "turnover_yi",
              "inst_foreign_yi", "inst_trust_yi", "inst_dealer_yi", "inst_total_yi",
              "twii_month", "twii_week", "twii_day", "twii_template", "twii_stage",
              "w_code", "w_res1", "w_res2", "w_sup1", "w_sup2", "m_code", "m_res2", "m_sup2",
              "margin_yi", "night_last", "q_id"]

    def r(v):
        return None if v is None else round(v)

    def k0(rows):
        return rows[0][0] if rows else None

    row = [f"{day:%Y-%m-%d}", round(d["idx_close"]), round(d["idx_chg"]), round(d["fut_close"]),
           round(a["basis"]), k0(a["opt"]["month"]["res"]), k0(a["opt"]["month"]["sup"]), d["fi_fut_net"], d["pc"], d.get("vix"), a["score"],
           r(d["turnover_yi"]), r(d.get("inst_foreign")), r(d.get("inst_trust")), r(d.get("inst_dealer")),
           r(d.get("inst_total"))]
    t = (d.get("trend") or {}).get("加權指數") or {}
    row += [t.get("month"), t.get("week"), t.get("day"), t.get("template_ok"), t.get("stage")]
    w, m = a["opt"]["week"], a["opt"]["month"]
    k = lambda rows, i: rows[i][0] if len(rows) > i else None  # noqa: E731
    row += [d["opt"]["week"]["code"], k(w["res"], 0), k(w["res"], 1), k(w["sup"], 0), k(w["sup"], 1),
            d["opt"]["month"]["code"], k(m["res"], 1), k(m["sup"], 1)]
    row += [r(d.get("margin")), r((d.get("night") or {}).get("last")), a["q_id"]]
    return HISTORY, header, row
