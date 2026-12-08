"""④ 22:00 當日總結（橫式）。

目前內容和原本 17:10 的影片一樣；1-3 到 1-7 會逐步加上融資、法人、週選、
三週期燈號、夜盤、美國數據和指標解讀。
"""
import datetime as dt
import os

from PIL import Image

from .. import history, taifex, trend, twse, yahoo
from ..glossary import MEANING as M
from ..cards import base
from ..common import (ACCENT, BG, GREEN, GREY, RANGE, RED, WHITE, colored, font, font_path, fmt, safe,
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
              "fi_put_lots": None, "fi_put_yi": None, "pc": None, "pc_prev": None, "vix": None})
    safe(d, "外資期貨資料", taifex.foreign_futures, day, prev_day, q)
    safe(d, "外資選擇權資料", taifex.foreign_options, day, q)
    safe(d, "P/C 比資料", taifex.pc_ratio, day, prev_day, q)
    safe(d, "VIX 資料", taifex.vix, day)
    d.update({"inst_foreign": None, "inst_trust": None, "inst_dealer": None, "inst_total": None})
    safe(d, "三大法人資料", twse.institutional, day)
    d["trend"] = {}
    for sym, label in TREND:
        safe(d, f"{label} 三週期", _trend, day, sym, label)
    return d


def _trend(d, day, sym, label):
    d["trend"][label] = trend.analyze(yahoo.daily(sym, day))


def fetch_mock(day):
    import random
    random.seed(day.toordinal())
    idx = 38886.28
    oi, oi_prev = {}, {}
    for k in range(36000, 42001, 100):
        c = int(max(0, 1100 - abs(k - 40000) / 2.5 + random.randint(0, 200))) if k >= 38500 else random.randint(50, 300)
        p = int(max(0, 1000 - abs(k - 38000) / 3 + random.randint(0, 200))) if k <= 39500 else random.randint(50, 400)
        oi[k] = {"call": c, "put": p}
        oi_prev[k] = {"call": int(c * 0.9), "put": int(p * 1.05)}
    return {"idx_close": idx, "idx_chg": -2077.18, "turnover_yi": 7123.4, "fut_close": 39150, "fut_chg": -1344,
            "prev_day": fmt(day - dt.timedelta(days=3)), "opt_month": day.strftime("%Y%m"),
            "oi_today": oi, "oi_prev": oi_prev, "fi_fut_net": -32150, "fi_fut_net_prev": -28800,
            "fi_call_lots": 4120, "fi_call_yi": 3.2, "fi_put_lots": 9830, "fi_put_yi": 12.6,
            "pc": 112.4, "pc_prev": 125.3, "vix": 31.4,
            "inst_foreign": -249.46, "inst_trust": -50.54, "inst_dealer": 18.16, "inst_total": -281.84,
            "trend": _mock_trend(day)}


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
def sr(oi, center):
    """壓力＝指數「上方」Call 未平倉最大的履約價；支撐＝指數「下方」Put 未平倉最大的履約價。"""
    above = {k: v for k, v in oi.items() if center <= k <= center + RANGE}
    below = {k: v for k, v in oi.items() if center - RANGE <= k <= center}
    rk = max(above, key=lambda k: above[k]["call"]) if above else None
    sk = max(below, key=lambda k: below[k]["put"]) if below else None
    return rk, sk, (above[rk]["call"] if rk else 0), (below[sk]["put"] if sk else 0)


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
    a["res"], a["sup"], a["res_oi"], a["sup_oi"] = sr(d["oi_today"], idx)
    a["res_prev"], a["sup_prev"], _, _ = sr(d["oi_prev"], idx)
    a["basis"] = d["fut_close"] - idx
    a["fi_delta"] = (d["fi_fut_net"] - d["fi_fut_net_prev"]) \
        if d["fi_fut_net"] is not None and d["fi_fut_net_prev"] is not None else 0
    score = 0
    score += 1 if a["basis"] > 0 else -1
    score += 1 if a["fi_delta"] > 0 else (-1 if a["fi_delta"] < 0 else 0)
    if a["sup_prev"] and a["sup"]:
        score += (a["sup"] > a["sup_prev"]) - (a["sup"] < a["sup_prev"])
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

    # 支撐壓力
    def move(now, before, name):
        if not now or not before or now == before:
            return f"{name}跟前一天一樣"
        return f"{name}從 {before:,} {'上移' if now > before else '下移'}到 {now:,}"

    s["sr"] = [
        f"選擇權 {d['opt_month']} 月合約，上方壓力在 {a['res']:,}，Call 未平倉 {a['res_oi']:,} 口。",
        f"下方支撐在 {a['sup']:,}，Put 未平倉 {a['sup_oi']:,} 口。",
        *M["sr"],
        f"今天指數離壓力 {a['res'] - round(idx):,} 點，離支撐 {round(idx) - a['sup']:,} 點，"
        f"比較靠近{'壓力' if a['res'] - idx < idx - a['sup'] else '支撐'}。",
    ]
    moves = []
    if a["res_prev"] and a["res"] != a["res_prev"]:
        moves.append("壓力上移，賣方把天花板往上調" if a["res"] > a["res_prev"] else "壓力下移，天花板被往下壓")
    if a["sup_prev"] and a["sup"] != a["sup_prev"]:
        moves.append("支撐上移，地板墊高，偏多" if a["sup"] > a["sup_prev"] else "支撐下移，地板往下，偏空")
    s["sr"].append(f"{move(a['res'], a['res_prev'], '壓力')}，{move(a['sup'], a['sup_prev'], '支撐')}。")
    s["sr"].append(M["sr_move"] + ("今天" + "；".join(moves) + "。" if moves else "今天區間沒有改變。"))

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
        s["vix"] = ["台指 VIX 今天沒有取得資料，這個問題接下來會修好。", *M["vix"]]
    else:
        lvl = "超過 30，市場預期波動劇烈" if v > 30 else ("低於 20，市場相對平靜" if v < 20 else "在 20 到 30 之間，市場有點緊張")
        s["vix"] = [f"台指 VIX 是 {v:.1f}。", *M["vix"], f"今天{lvl}。"]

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

    # 小結
    tone = "大致偏多" if score >= 2 else ("大致偏空" if score <= -2 else "多空分歧")
    s["sum"] = [
        f"今天的籌碼訊號分數是 {score:+d}，{tone}。",
        M["score"],
        f"明天先看下方 {a['sup']:,} 支撐和上方 {a['res']:,} 壓力守不守得住。以上是今天的學習紀錄。",
    ]
    a["sent"] = s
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
    ks = sorted(k for k in d["oi_today"] if abs(k - idx) <= RANGE)
    calls = [d["oi_today"][k]["call"] for k in ks]
    puts = [d["oi_today"][k]["put"] for k in ks]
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
    im, dr = base(f"選擇權支撐壓力（{d['opt_month']}）", day, SIZE)
    im.paste(Image.open(p).convert("RGB"), (0, 75))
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


def slide_sum(d, a, day):
    im, dr = base("今日小結", day, SIZE)
    tone = "偏多" if a["score"] >= 2 else ("偏空" if a["score"] <= -2 else "分歧")
    dr.text((80, 120), "籌碼訊號", font=font(32), fill=GREY)
    dr.text((80, 165), tone, font=font(110, True),
            fill=RED if tone == "偏多" else GREEN if tone == "偏空" else ACCENT)
    dr.text((640, 140), f"壓力 {a['res']:,}", font=font(52, True), fill=RED)
    dr.text((640, 215), f"支撐 {a['sup']:,}", font=font(52, True), fill=GREEN)
    return im


def slides(d, a, day, tmp):
    s = a["sent"]
    fi, pcvix = slide_fi(d, a, day), slide_pcvix(d, a, day)
    base_ = [(slide_price(d, a, day), s["price"]), (slide_inst(d, a, day), s["inst"]),
            (slide_chart(d, a, day, tmp), s["sr"]),
            (fi, s["fi"]), (fi, s["fi_opt"]), (pcvix, s["pc"]), (pcvix, s["vix"])]
    lights = slide_lights(d, a, day)
    out = [*base_, (lights, s["trend"])]
    if s["template"]:
        out += [(slide_template(d, a, day), s["template"]), (lights, s["stage"])]
    return out + [(slide_sum(d, a, day), s["sum"])]


# ---------------------------------------------------------------- 標題、說明欄、歷史紀錄
def meta(d, a, day):
    from ..common import BRAND
    title = (f"{BRAND} {day:%Y/%m/%d}｜加權 {round(d['idx_close']):,}（{updown(d['idx_chg'])}"
             f"{abs(round(d['idx_chg'])):,}）支撐 {a['sup']:,} 壓力 {a['res']:,}")
    desc = ("\n".join(sum(a["sent"].values(), []))
            + "\n\n資料來源：臺灣期貨交易所、臺灣證券交易所盤後公開資料、Yahoo Finance。\n本頻道為個人學習紀錄。")
    return title, desc


def history_row(d, a, day):
    header = ["date", "index", "index_chg", "futures", "basis", "resistance", "support",
              "fi_fut_net", "pc", "vix", "signal_score", "turnover_yi",
              "inst_foreign_yi", "inst_trust_yi", "inst_dealer_yi", "inst_total_yi",
              "twii_month", "twii_week", "twii_day", "twii_template", "twii_stage"]

    def r(v):
        return None if v is None else round(v)

    row = [f"{day:%Y-%m-%d}", round(d["idx_close"]), round(d["idx_chg"]), round(d["fut_close"]),
           round(a["basis"]), a["res"], a["sup"], d["fi_fut_net"], d["pc"], d.get("vix"), a["score"],
           r(d["turnover_yi"]), r(d.get("inst_foreign")), r(d.get("inst_trust")), r(d.get("inst_dealer")),
           r(d.get("inst_total"))]
    t = (d.get("trend") or {}).get("加權指數") or {}
    row += [t.get("month"), t.get("week"), t.get("day"), t.get("template_ok"), t.get("stage")]
    return HISTORY, header, row
