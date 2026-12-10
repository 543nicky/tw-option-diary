"""③ 13:00 收盤前回報（直式 Shorts，3 分鐘內）。

順序照背景第二節③：目前點位＋今天區間位置＋K 棒樣子 → 推估全日成交值 vs 5 日均量
→ 關注標的訊號（突破守住、量門檻）→ 亞股 → 支撐壓力（有沒有碰到）→ 尾盤提醒 → 對照劇本
"""
from ..common import ACCENT, BRAND, GREEN, GREY, RED, WHITE, colored, font
from ..glossary import MEANING as M
from . import _intra as X
from ._intra import SIZE, TTS_RATE, pct, pts, sgn  # noqa: F401

NAME = "preclose"
LABEL = "收盤前回報"
HISTORY = "preclose.csv"


def fetch(day):
    return X.fetch(day, full=False)


def fetch_mock(day):
    return X.mock(day, full=False)


def kbar(x):
    """目前 K 棒：位置（0＝最低、100＝最高）、實體、上下影線"""
    o, h, l, z = x["o"], x["h"], x["l"], x["z"]
    rng = max(h - l, 1)
    pos = (z - l) / rng * 100
    body = z - o
    up_sh, lo_sh = h - max(o, z), min(o, z) - l
    if pos >= 75:
        shape = "現在在今天的高點附近，買方比較強"
    elif pos <= 25:
        shape = "現在在今天的低點附近，賣方比較強"
    elif up_sh > abs(body) and lo_sh > abs(body):
        shape = "上下影線都比實體長，多空在拉鋸"
    elif up_sh > abs(body):
        shape = "上影線比較長，高檔有賣壓"
    elif lo_sh > abs(body):
        shape = "下影線比較長，低檔有買盤承接"
    else:
        shape = "在今天區間的中間，方向還不明顯"
    return {"pos": pos, "body": body, "up": up_sh, "lo": lo_sh, "shape": shape}


def analyze(d, day, mock=False):
    a, s = {}, {}
    x = d["idx"]
    z = x["z"]
    hm = x["t"][:5] if x.get("t") else d["now"].strftime("%H:%M")

    # 1. 點位＋區間位置＋K 棒
    k = kbar(x)
    a["k"] = k
    s["pos"] = [f"{hm} 加權指數 {round(z):,} 點，{pts(x['chg'])}。",
                f"今天高 {round(x['h']):,}、低 {round(x['l']):,}，現在在區間的 {round(k['pos'])}% 位置，"
                f"{'紅' if k['body'] >= 0 else '黑'} K。", M["kbar"], f"今天的狀況：{k['shape']}。"]

    # 2. 推估全日成交值
    v = d.get("vol")
    if v:
        diff = v["proj"] / v["avg5_full"] - 1
        up = x["chg"] >= 0
        s["vol"] = [f"推估全日成交值約 {round(v['proj']):,} 億，比 5 日均量{'多' if diff >= 0 else '少'} {abs(diff) * 100:.0f}%。",
                    M["volume"],
                    "今天的狀況：" + ("價漲量增，有人追價。" if up and diff > 0.1 else "價漲量縮，追價意願弱。" if up and diff < -0.1 else
                                     "價跌量增，留意有人出貨。" if not up and diff > 0.1 else "價跌量縮，賣壓不重。"
                                     if not up and diff < -0.1 else "量和 5 日均量差不多。")]
    else:
        s["vol"] = ["成交值這次沒有取得資料。"]

    # 3. 關注標的
    share = v["share"] if v else None
    rows = X.watch_lines(d, share)
    a["watch"] = rows
    s["watch"] = X.sent_watch(rows)

    # 4. 亞股
    asia = d.get("asia")
    if asia:
        s["asia"] = ["亞股：" + "、".join(f"{u['name']} {sgn(u['pct'])}" for u in asia) + "。", M["asia"]]
        same = sum(1 for u in asia if (u["pct"] >= 0) == (x["chg"] >= 0))
        s["asia"].append("今天的狀況：" + ("亞洲一起動。" if same >= 3 else "比較像台股自己的行情。" if same <= 1 else "亞股漲跌互見。"))
    else:
        s["asia"] = ["亞股這次沒有取得資料。"]

    # 5. 支撐壓力（有沒有碰到）
    lv = X.levels(d)
    a["lv"] = lv
    s["sr"] = X.sent_sr(d, lv, touched=True)

    # 6. 尾盤提醒
    tail = ["尾盤提醒：" + M["auction"]]
    if day.weekday() == 2:
        third = 15 <= day.day <= 21
        tail.append(f"今天是{'月選和週選' if third else '週選'}結算日，尾盤波動可能比較大。")
    s["tail"] = tail

    # 7. 對照劇本
    s["plan"], a["now"] = X.sent_scenario(d, lv, "晚上 10 點做當日總結。")

    order = ["pos", "vol", "watch", "asia", "sr", "tail", "plan"]
    a["sent"] = {k_: s[k_] for k_ in order if s.get(k_)}
    return a


# ---------------------------------------------------------------- 圖卡
def slide_pos(d, a, day):
    im, dr = X.card("收盤前回報", day, f"資料時間 {d['idx']['t'][:5]}（證交所即時）")
    X.big_index(dr, d)
    X.ohlc_row(dr, d, 500)
    x, k = d["idx"], a["k"]
    # 畫一根 K 棒＋區間位置
    lo, hi = x["l"], x["h"]
    Y0, Y1, cx = 680, 1180, 200
    sy = lambda v: Y1 - (v - lo) / max(hi - lo, 1) * (Y1 - Y0)  # noqa: E731
    c = colored(x["z"] - x["o"])
    dr.line([cx, sy(hi), cx, sy(lo)], fill=c, width=6)
    top, bot = sy(max(x["o"], x["z"])), sy(min(x["o"], x["z"]))
    dr.rectangle([cx - 60, top, cx + 60, max(bot, top + 4)], fill=c)
    dr.text((cx + 90, sy(hi) - 20), f"高 {hi:,.0f}", font=font(34), fill=GREY)
    dr.text((cx + 90, sy(lo) - 20), f"低 {lo:,.0f}", font=font(34), fill=GREY)
    dr.text((cx + 90, sy(x["z"]) - 25), f"◀ 現在 {x['z']:,.0f}", font=font(40, True), fill=ACCENT)
    dr.text((700, 700), "在今天區間", font=font(38), fill=GREY)
    dr.text((700, 755), f"{round(k['pos'])}%", font=font(120, True), fill=WHITE)
    dr.text((700, 900), "0%＝最低", font=font(28), fill=GREY)
    dr.text((700, 940), "100%＝最高", font=font(28), fill=GREY)
    return im


def slide_vol_asia(d, a, day):
    im, dr = X.card("成交值・亞股", day)
    v = d.get("vol")
    y = 170
    if v:
        diff = v["proj"] / v["avg5_full"] - 1
        dr.text((50, y), "推估全日成交值（估計）", font=font(38), fill=GREY)
        dr.text((50, y + 50), f"{round(v['proj']):,} 億", font=font(110, True), fill=WHITE)
        dr.text((50, y + 190), f"5 日均 {round(v['avg5_full']):,} 億　{'+' if diff >= 0 else '−'}{abs(diff) * 100:.0f}%",
                font=font(48, True), fill=ACCENT)
    else:
        dr.text((50, y + 50), "成交值未取得", font=font(60, True), fill=GREY)
    y = 520
    dr.text((50, y), "亞股", font=font(40, True), fill=ACCENT)
    for i, u in enumerate(d.get("asia") or []):
        yy = y + 70 + i * 90
        dr.text((50, yy), u["name"], font=font(48, True), fill=WHITE)
        dr.text((330, yy), f"{u['last']:,.0f}", font=font(48, True), fill=WHITE)
        dr.text((680, yy), sgn(u["pct"]), font=font(48, True), fill=colored(u["pct"]))
    return im


def slide_tail(d, a, day):
    im, dr = X.card("尾盤提醒", day)
    dr.text((50, 200), "13:25", font=font(140, True), fill=ACCENT)
    dr.text((50, 370), "收盤集合競價開始", font=font(60, True), fill=WHITE)
    dr.text((50, 460), "13:30 一次撮合，決定收盤價", font=font(40), fill=GREY)
    if day.weekday() == 2:
        third = 15 <= day.day <= 21
        dr.rounded_rectangle([40, 600, 1040, 760], 20, outline=RED, width=4)
        dr.text((70, 640), f"今天{'月選＋週選' if third else '週選'}結算", font=font(60, True), fill=RED)
    return im


def slides(d, a, day, tmp):
    s = a["sent"]
    va = slide_vol_asia(d, a, day)
    out = [(slide_pos(d, a, day), s.get("pos")), (va, s.get("vol")),
           (X.slide_watch(d, a["watch"], day, "關注標的訊號"), s.get("watch")), (va, s.get("asia")),
           (X.slide_sr(d, a["lv"], day), s.get("sr")), (slide_tail(d, a, day), s.get("tail")),
           (X.slide_plan(d, a["lv"], a["now"], day), s.get("plan"))]
    return [(im, t) for im, t in out if t]


def meta(d, a, day):
    x = d["idx"]
    parts = [f"{BRAND} 收盤前 {day:%m/%d}", f"加權 {round(x['z']):,}（{'+' if x['chg'] >= 0 else '−'}{abs(round(x['chg'])):,}）",
             f"劇本：{a['now']}"]
    desc = ("\n".join(sum(a["sent"].values(), [])) +
            "\n\n資料來源：臺灣證券交易所、臺灣期貨交易所、Yahoo Finance。\n本頻道為個人學習紀錄。\n#Shorts")
    return "｜".join(parts) + " #Shorts", desc


def history_row(d, a, day):
    x, v = d["idx"], d.get("vol") or {}
    lv = a.get("lv") or {}
    header = ["date", "time", "index", "index_chg", "high", "low", "pos_pct", "vol_proj_yi", "w_res1", "w_sup1",
              "scenario"]
    r = lambda v_, n=0: round(v_, n) if isinstance(v_, (int, float)) else None  # noqa: E731
    row = [f"{day:%Y-%m-%d}", x["t"], r(x["z"]), r(x["chg"]), r(x["h"]), r(x["l"]), r(a["k"]["pos"]),
           r(v.get("proj")), lv.get("res"), lv.get("sup"), a["now"]]
    return HISTORY, header, row
