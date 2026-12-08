"""④ 22:00 當日總結（橫式）。

目前內容和原本 17:10 的影片一樣；1-3 到 1-7 會逐步加上融資、法人、週選、
三週期燈號、夜盤、美國數據和指標解讀。
"""
import datetime as dt
import os

from PIL import Image

from .. import taifex, twse
from ..cards import base
from ..common import (ACCENT, BG, GREEN, GREY, RANGE, RED, WHITE, colored, font, font_path, fmt, safe,
                      updown)

NAME = "night"
LABEL = "當日總結"
SIZE = (1280, 720)
HISTORY = "history.csv"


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
    return d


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
            "pc": 1.12, "pc_prev": 1.25, "vix": 31.4}


# ---------------------------------------------------------------- 解讀（模板）
def sr(oi, center):
    """壓力＝指數「上方」Call 未平倉最大的履約價；支撐＝指數「下方」Put 未平倉最大的履約價。"""
    above = {k: v for k, v in oi.items() if center <= k <= center + RANGE}
    below = {k: v for k, v in oi.items() if center - RANGE <= k <= center}
    rk = max(above, key=lambda k: above[k]["call"]) if above else None
    sk = max(below, key=lambda k: below[k]["put"]) if below else None
    return rk, sk, (above[rk]["call"] if rk else 0), (below[sk]["put"] if sk else 0)


def analyze(d, day):
    a = {}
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

    def move(now, before, name):
        if not now or not before or now == before:
            return f"{name}跟前一天一樣"
        return f"{name}從 {before:,} {'上移' if now > before else '下移'}到 {now:,}"

    s = {}
    s["price"] = [
        f"今天加權指數收在 {round(idx):,} 點，{updown(d['idx_chg'])} {abs(round(d['idx_chg'])):,} 點。",
        f"台指期收在 {round(d['fut_close']):,} 點，{'正' if a['basis'] >= 0 else '逆'}價差 {abs(round(a['basis'])):,} 點。",
    ]
    s["sr"] = [
        f"選擇權 {d['opt_month']} 月合約，Call 未平倉最多在 {a['res']:,}，這是上方壓力。",
        f"Put 未平倉最多在 {a['sup']:,}，這是下方支撐。",
        f"{move(a['res'], a['res_prev'], '壓力')}，{move(a['sup'], a['sup_prev'], '支撐')}。",
    ]
    net = d["fi_fut_net"]
    s["fi"] = []
    if net is None:
        s["fi"].append("外資台指期部位今天沒有取得資料。")
    else:
        side = "多單" if net >= 0 else "空單"
        if a["fi_delta"] == 0:
            chg = "跟前一天差不多"
        else:
            chg = f"比前一天{'偏多' if a['fi_delta'] > 0 else '偏空'}調整 {abs(round(a['fi_delta'])):,} 口"
        s["fi"].append(f"外資台指期淨{side} {abs(round(net)):,} 口，{chg}。")
    if d["fi_call_lots"] is not None and d["fi_put_lots"] is not None:
        s["fi"].append(f"外資選擇權部位：Call 淨{'買' if d['fi_call_lots'] >= 0 else '賣'} "
                       f"{abs(round(d['fi_call_lots'])):,} 口，"
                       f"Put 淨{'買' if d['fi_put_lots'] >= 0 else '賣'} {abs(round(d['fi_put_lots'])):,} 口。")
    if d["pc"] is None:
        pc_line = "P/C 比今天沒有取得資料"
    else:
        pc_line = f"P/C 比是 {d['pc']:.0f}%" if d["pc"] > 5 else f"P/C 比是 {d['pc']:.2f}"
    if d.get("pc_prev") and d.get("pc"):
        pc_line += f"，{'高於' if d['pc'] > d['pc_prev'] else '低於'}前一天"
    s["pcvix"] = [pc_line + "。"]
    if d.get("vix"):
        lvl = "偏高，市場預期波動劇烈" if d["vix"] > 30 else ("偏低，市場相對穩定" if d["vix"] < 20 else "在中間區域")
        s["pcvix"].append(f"台指 VIX 是 {d['vix']:.1f}，{lvl}。")
    else:
        s["pcvix"].append("台指 VIX 今天沒有取得資料。")
    tone = "大致偏多" if score >= 2 else ("大致偏空" if score <= -2 else "多空分歧")
    s["sum"] = [
        f"綜合基差、外資、支撐移動和 P/C 比，今天的籌碼訊號{tone}。",
        f"明天先看 {a['sup']:,} 支撐和 {a['res']:,} 壓力守不守得住。以上是今天的籌碼日記。",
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
    fig, ax = plt.subplots(figsize=(12.8, 4.9), dpi=100)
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
    dr.text((120, 165), "未取得" if pc is None else (f"{pc:.0f}%" if pc > 5 else f"{pc:.2f}"),
            font=font(96, True), fill=WHITE)
    if d.get("pc_prev") and pc is not None:
        dr.text((120, 285), f"前一天 {d['pc_prev']:.0f}%" if pc > 5 else f"前一天 {d['pc_prev']:.2f}",
                font=font(30), fill=GREY)
    dr.text((720, 120), "台指 VIX", font=font(32), fill=GREY)
    v = d.get("vix")
    dr.text((720, 165), f"{v:.1f}" if v else "未取得", font=font(96, True),
            fill=(RED if v and v > 30 else WHITE))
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
    return [(slide_price(d, a, day), s["price"]), (slide_chart(d, a, day, tmp), s["sr"]),
            (slide_fi(d, a, day), s["fi"]), (slide_pcvix(d, a, day), s["pcvix"]),
            (slide_sum(d, a, day), s["sum"])]


# ---------------------------------------------------------------- 標題、說明欄、歷史紀錄
def meta(d, a, day):
    from ..common import BRAND
    title = (f"{BRAND} {day:%Y/%m/%d}｜加權 {round(d['idx_close']):,}（{updown(d['idx_chg'])}"
             f"{abs(round(d['idx_chg'])):,}）支撐 {a['sup']:,} 壓力 {a['res']:,}")
    desc = ("\n".join(sum(a["sent"].values(), []))
            + "\n\n資料來源：臺灣期貨交易所、臺灣證券交易所盤後公開資料。\n本頻道為個人學習紀錄。")
    return title, desc


def history_row(d, a, day):
    header = ["date", "index", "index_chg", "futures", "basis", "resistance", "support",
              "fi_fut_net", "pc", "vix", "signal_score"]
    row = [f"{day:%Y-%m-%d}", round(d["idx_close"]), round(d["idx_chg"]), round(d["fut_close"]),
           round(a["basis"]), a["res"], a["sup"], d["fi_fut_net"], d["pc"], d.get("vix"), a["score"]]
    return HISTORY, header, row
