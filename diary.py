#!/usr/bin/env python3
"""台指籌碼日記：抓期交所/證交所盤後資料 → 模板解讀 → 圖卡+字幕+語音 → mp4

用法：
  python diary.py build [--date 2026-12-08] [--mock] [--out out]
  python diary.py notify --video-url URL [--out out]
"""
import argparse, asyncio, csv, datetime as dt, io, json, os, subprocess, sys, textwrap
from pathlib import Path

import pandas as pd
import requests
from PIL import Image, ImageDraw, ImageFont

TZ = dt.timezone(dt.timedelta(hours=8))
TAIFEX = "https://www.taifex.com.tw"
UA = {"User-Agent": "Mozilla/5.0 (tw-option-diary)"}
W, H = 1280, 720
RED, GREEN, WHITE, GREY, BG, ACCENT = "#ff4d4f", "#2ecc71", "#ffffff", "#9aa4b2", "#0f1724", "#f5b942"
VOICE = os.environ.get("TTS_VOICE", "zh-TW-HsiaoChenNeural")
RANGE = 3000  # 只看指數上下幾點內的履約價
HISTORY = Path(__file__).parent / "data" / "history.csv"

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msjh.ttc",
]


def font(size, bold=False):
    paths = FONT_CANDIDATES[1:2] + FONT_CANDIDATES if bold else FONT_CANDIDATES
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=0)
    raise SystemExit("找不到中文字型，請安裝 fonts-noto-cjk")


# ---------------------------------------------------------------- 抓資料
def _num(x):
    if x is None:
        return None
    s = str(x).replace(",", "").replace("+", "").strip()
    if s in ("", "-", "--", "nan", "None"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _col(df, *keys):
    for c in df.columns:
        if all(k in c for k in keys):
            return c
    raise KeyError(f"找不到欄位 {keys}；現有欄位：{list(df.columns)}")


def taifex_csv(path, data):
    r = requests.post(TAIFEX + path, data=data, headers=UA, timeout=60)
    r.raise_for_status()
    text = r.content.decode("cp950", errors="ignore")
    df = pd.read_csv(io.StringIO(text), index_col=False, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    for c in df.columns:
        df[c] = df[c].astype(str).str.strip()
        if "日期" in c:
            df[c] = pd.to_datetime(df[c], errors="coerce").dt.strftime("%Y/%m/%d")
    print(f"[{path}] {len(df)} 列；欄位：{list(df.columns)[:6]}…；日期：{sorted(set(df.iloc[:, 0]))[-3:] if len(df) else '無'}")
    return df


def first(df, what):
    if len(df) == 0:
        raise LookupError(f"找不到資料：{what}")
    return df.iloc[0]


def fmt(d):
    return d.strftime("%Y/%m/%d")


def fetch_real(day: dt.date):
    start = day - dt.timedelta(days=14)
    q = {"queryStartDate": fmt(start), "queryEndDate": fmt(day)}
    d = {}

    # 台指期（一般時段、近月）
    fut = taifex_csv("/cht/3/dlFutDataDown", {"down_type": "1", "commodity_id": "TX", "commodity_id2": "", **q})
    c_date, c_ct, c_m = _col(fut, "交易日期"), _col(fut, "契約"), _col(fut, "到期月份")
    fut = fut[(fut[c_ct] == "TX") & (fut[_col(fut, "交易時段")] == "一般")]
    fut = fut[fut[c_m].str.fullmatch(r"\d{6}")]
    days = sorted(fut[c_date].unique())
    if fmt(day) not in days:
        return None  # 休市或資料尚未公布
    prev_day = [x for x in days if x < fmt(day)][-1]
    today_f = first(fut[fut[c_date] == fmt(day)].sort_values(c_m), "台指期今日")
    d["fut_close"] = _num(today_f[_col(fut, "收盤價")])
    d["fut_chg"] = _num(today_f[_col(fut, "漲跌價")])
    d["prev_day"] = prev_day

    # 加權指數（證交所每月表）
    r = requests.get("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK",
                     params={"date": day.strftime("%Y%m01"), "response": "json"}, headers=UA, timeout=60)
    roc = f"{day.year - 1911}/{day:%m/%d}"
    for row in r.json().get("data", []):
        if row[0].strip() == roc:
            d["idx_close"], d["idx_chg"] = _num(row[4]), _num(row[5])
            d["turnover_yi"] = _num(row[2]) / 1e8
    if "idx_close" not in d:
        raise RuntimeError("證交所沒有今天的加權指數資料")

    # 選擇權各履約價未平倉（月合約、一般時段）
    opt = taifex_csv("/cht/3/dlOptDataDown", {"down_type": "1", "commodity_id": "TXO", "commodity_id2": "",
                                              "queryStartDate": prev_day, "queryEndDate": fmt(day)})
    o_date, o_m, o_k, o_cp = _col(opt, "交易日期"), _col(opt, "到期月份"), _col(opt, "履約價"), _col(opt, "買賣權")
    o_oi = _col(opt, "未沖銷")
    opt = opt[(opt[_col(opt, "交易時段")] == "一般") & opt[o_m].str.fullmatch(r"\d{6}")]
    month = sorted(opt[opt[o_date] == fmt(day)][o_m].unique())[0]
    opt = opt[opt[o_m] == month]
    d["opt_month"] = month

    def oi_table(date):
        sub = opt[opt[o_date] == date]
        rows = {}
        for _, r_ in sub.iterrows():
            k, oi = _num(r_[o_k]), _num(r_[o_oi]) or 0
            side = "call" if "買" in r_[o_cp] else "put"
            rows.setdefault(int(k), {"call": 0, "put": 0})[side] = int(oi)
        return rows

    d["oi_today"], d["oi_prev"] = oi_table(fmt(day)), oi_table(prev_day)

    # 以下各段抓不到就記錄錯誤並用「未取得」
    d.update({"fi_fut_net": None, "fi_fut_net_prev": None, "fi_call_lots": None, "fi_call_yi": None,
              "fi_put_lots": None, "fi_put_yi": None, "pc": None, "pc_prev": None})
    try:
        _inst(d, day, prev_day, q)
    except Exception as e:
        print("外資期貨資料失敗：", repr(e))
    try:
        _cp(d, day, q)
    except Exception as e:
        print("外資選擇權資料失敗：", repr(e))
    try:
        _pc(d, day, prev_day, q)
    except Exception as e:
        print("P/C 比資料失敗：", repr(e))
    _vix(d, day)
    return d


def _inst(d, day, prev_day, q):
    inst = taifex_csv("/cht/3/futContractsDateDown", {"commodityId": "TXF", **q})
    i_date, i_who = _col(inst, "日期"), _col(inst, "身份")
    i_net = _col(inst, "多空未平倉口數淨額")
    f = inst[inst[i_who].str.contains("外資")]
    d["fi_fut_net"] = _num(first(f[f[i_date] == fmt(day)], "外資期貨今日")[i_net])
    d["fi_fut_net_prev"] = _num(first(f[f[i_date] == prev_day], "外資期貨前日")[i_net])


def _cp(d, day, q):
    cp = taifex_csv("/cht/3/callsAndPutsDateDown", {"commodityId": "TXO", **q})
    c_date, c_who, c_side = _col(cp, "日期"), _col(cp, "身份"), _col(cp, "買賣權")
    c_lots, c_amt = _col(cp, "未平倉口數買賣淨額"), _col(cp, "未平倉契約金額買賣淨額")
    g = cp[(cp[c_date] == fmt(day)) & cp[c_who].str.contains("外資")]
    for side, key in (("買權", "call"), ("賣權", "put")):
        row = first(g[g[c_side].str.contains(side)], f"外資{side}")
        d[f"fi_{key}_lots"] = _num(row[c_lots])
        d[f"fi_{key}_yi"] = (_num(row[c_amt]) or 0) / 1e5  # 千元 → 億元



def _pc(d, day, prev_day, q):
    pc = taifex_csv("/cht/3/pcRatioDown", q)
    p_date, p_oi = _col(pc, "日期"), _col(pc, "未平倉量比率")
    d["pc"] = _num(first(pc[pc[p_date] == fmt(day)], "P/C 今日")[p_oi])
    prev = pc[pc[p_date] == prev_day]
    d["pc_prev"] = _num(prev[p_oi].iloc[0]) if len(prev) else None



def _vix(d, day):
    d["vix"] = None
    try:
        html = requests.get(TAIFEX + "/cht/7/vixDaily3MNew", headers=UA, timeout=60).text
        for t in pd.read_html(io.StringIO(html)):
            t = t.astype(str)
            hit = t[t.iloc[:, 0].str.contains(fmt(day))]
            if len(hit):
                d["vix"] = _num(hit.iloc[0, -1])
                break
    except Exception as e:  # noqa
        print("VIX 抓取失敗：", e)


def fetch_mock(day):
    import random
    random.seed(day.toordinal())
    idx = 38886.28
    oi = {}
    oi_prev = {}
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


def updown(v):
    return "漲" if v >= 0 else "跌"


def analyze(d, day):
    a = {}
    idx = d["idx_close"]
    a["res"], a["sup"], a["res_oi"], a["sup_oi"] = sr(d["oi_today"], idx)
    a["res_prev"], a["sup_prev"], _, _ = sr(d["oi_prev"], idx)
    a["basis"] = d["fut_close"] - idx
    a["fi_delta"] = (d["fi_fut_net"] - d["fi_fut_net_prev"]) if d["fi_fut_net"] is not None and d["fi_fut_net_prev"] is not None else 0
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
        s["fi"].append(f"外資選擇權部位：Call 淨{'買' if d['fi_call_lots'] >= 0 else '賣'} {abs(round(d['fi_call_lots'])):,} 口，"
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


# ---------------------------------------------------------------- 畫面
def base(title, day):
    im = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, W, 70], fill="#16213a")
    dr.text((30, 14), "台指籌碼日記", font=font(30, True), fill=ACCENT)
    dr.text((260, 18), title, font=font(26), fill=WHITE)
    dr.text((W - 210, 20), day.strftime("%Y/%m/%d"), font=font(24), fill=GREY)
    dr.text((W - 260, H - 34), "個人學習紀錄", font=font(18), fill=GREY)
    return im, dr


def caption(im, text):
    dr = ImageDraw.Draw(im, "RGBA")
    f = font(32, True)
    lines = textwrap.wrap(text, 36)
    h = 20 + 46 * len(lines)
    y0 = H - 50 - h
    dr.rectangle([40, y0, W - 40, y0 + h], fill=(0, 0, 0, 190))
    for i, ln in enumerate(lines):
        w = dr.textlength(ln, font=f)
        dr.text(((W - w) / 2, y0 + 10 + 46 * i), ln, font=f, fill=WHITE)
    return im


def colored(v):
    return RED if v >= 0 else GREEN


def slide_price(d, a, day):
    im, dr = base("今日行情", day)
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
    fp = next(p for p in FONT_CANDIDATES if os.path.exists(p))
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
    for k, lab, col in ((a["res"], "壓力", RED), (a["sup"], "支撐", GREEN)):
        if k:
            ax.annotate(f"{lab} {k:,}", (k, top * 1.1), color=col, ha="center", fontsize=16, weight="bold",
                        bbox=dict(boxstyle="round", fc=BG, ec=col))
    ax.tick_params(colors=GREY, labelsize=11)
    for sp in ax.spines.values():
        sp.set_color("#334")
    ax.legend(facecolor=BG, labelcolor=WHITE, edgecolor="#334", fontsize=12, loc="upper left")
    ax.set_ylabel("口數", color=GREY)
    fig.tight_layout()
    p = tmp / "chart.png"
    fig.savefig(p, facecolor=BG)
    plt.close(fig)
    im, dr = base(f"選擇權支撐壓力（{d['opt_month']}）", day)
    im.paste(Image.open(p).convert("RGB"), (0, 75))
    return im


def slide_fi(d, a, day):
    im, dr = base("外資動向", day)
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
    im, dr = base("P/C 比與 VIX", day)
    pc = d["pc"]
    dr.text((120, 120), "P/C 比（未平倉）", font=font(32), fill=GREY)
    dr.text((120, 165), "未取得" if pc is None else (f"{pc:.0f}%" if pc > 5 else f"{pc:.2f}"), font=font(96, True), fill=WHITE)
    if d.get("pc_prev") and pc is not None:
        dr.text((120, 285), f"前一天 {d['pc_prev']:.0f}%" if pc > 5 else f"前一天 {d['pc_prev']:.2f}",
                font=font(30), fill=GREY)
    dr.text((720, 120), "台指 VIX", font=font(32), fill=GREY)
    v = d.get("vix")
    dr.text((720, 165), f"{v:.1f}" if v else "未取得", font=font(96, True),
            fill=(RED if v and v > 30 else WHITE))
    return im


def slide_sum(d, a, day):
    im, dr = base("今日小結", day)
    tone = "偏多" if a["score"] >= 2 else ("偏空" if a["score"] <= -2 else "分歧")
    dr.text((80, 120), "籌碼訊號", font=font(32), fill=GREY)
    dr.text((80, 165), tone, font=font(110, True), fill=RED if tone == "偏多" else GREEN if tone == "偏空" else ACCENT)
    dr.text((640, 140), f"壓力 {a['res']:,}", font=font(52, True), fill=RED)
    dr.text((640, 215), f"支撐 {a['sup']:,}", font=font(52, True), fill=GREEN)
    return im


# ---------------------------------------------------------------- 語音與合成
def tts(text, path, offline=False):
    if not offline:
        try:
            import edge_tts
            asyncio.run(edge_tts.Communicate(text, VOICE, rate="+8%").save(str(path)))
            return
        except Exception as e:
            print("TTS 失敗，改用靜音：", e)
    dur = max(1.5, len(text) * 0.2)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", f"{dur}", "-q:a", "9", str(path)], check=True)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def build(day, out, mock=False, offline=False):
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "tmp"
    tmp.mkdir(exist_ok=True)
    d = fetch_mock(day) if mock else fetch_real(day)
    if d is None:
        print(f"{day} 沒有期交所資料（休市或尚未公布），不產生影片。")
        return None
    a = analyze(d, day)
    s = a["sent"]
    slides = [(slide_price(d, a, day), s["price"]), (slide_chart(d, a, day, tmp), s["sr"]),
              (slide_fi(d, a, day), s["fi"]), (slide_pcvix(d, a, day), s["pcvix"]),
              (slide_sum(d, a, day), s["sum"])]
    segs = []
    n = 0
    for img, sentences in slides:
        for sent in sentences:
            n += 1
            png, mp3, mp4 = tmp / f"{n:02d}.png", tmp / f"{n:02d}.mp3", tmp / f"{n:02d}.mp4"
            caption(img.copy(), sent).save(png)
            tts(sent, mp3, offline)
            t = duration(mp3) + 0.4
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "5", "-i", str(png),
                            "-i", str(mp3), "-af", "apad", "-t", f"{t:.2f}", "-c:v", "libx264", "-preset", "veryfast",
                            "-tune", "stillimage", "-crf", "28", "-pix_fmt", "yuv420p", "-r", "5",
                            "-c:a", "aac", "-b:a", "64k", "-ar", "24000", str(mp4)], check=True)
            segs.append(mp4)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in segs))
    video = out / f"diary_{day:%Y%m%d}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(video)], check=True)

    title = (f"台指籌碼日記 {day:%Y/%m/%d}｜加權 {round(d['idx_close']):,}（{updown(d['idx_chg'])}"
             f"{abs(round(d['idx_chg'])):,}）支撐 {a['sup']:,} 壓力 {a['res']:,}")
    desc = "\n".join(sum(s.values(), [])) + "\n\n資料來源：臺灣期貨交易所、臺灣證券交易所盤後公開資料。\n本頻道為個人學習紀錄。"
    meta = {"date": f"{day:%Y-%m-%d}", "title": title[:100], "description": desc, "video": video.name}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

    if not mock:
        HISTORY.parent.mkdir(exist_ok=True)
        new = not HISTORY.exists()
        with HISTORY.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["date", "index", "index_chg", "futures", "basis", "resistance", "support",
                            "fi_fut_net", "pc", "vix", "signal_score"])
            w.writerow([f"{day:%Y-%m-%d}", round(d["idx_close"]), round(d["idx_chg"]), round(d["fut_close"]),
                        round(a["basis"]), a["res"], a["sup"], d["fi_fut_net"], d["pc"], d.get("vix"),
                        a["score"]])
    print(f"完成：{video}（{duration(video):.0f} 秒，{video.stat().st_size / 1e6:.1f} MB）")
    return video


def notify(out, video_url):
    url = os.environ.get("MAKE_WEBHOOK_URL")
    if not url:
        raise SystemExit("沒有設定 MAKE_WEBHOOK_URL")
    meta = json.loads((out / "meta.json").read_text())
    meta["video_url"] = video_url
    r = requests.post(url, json=meta, timeout=60)
    print("webhook", r.status_code, r.text[:200])
    r.raise_for_status()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "notify"])
    ap.add_argument("--date")
    ap.add_argument("--out", default="out")
    ap.add_argument("--mock", action="store_true", help="用模擬資料測試畫面")
    ap.add_argument("--offline", action="store_true", help="不呼叫語音服務（靜音）")
    ap.add_argument("--video-url")
    x = ap.parse_args()
    out = Path(x.out)
    if x.cmd == "build":
        day = dt.date.fromisoformat(x.date) if x.date else dt.datetime.now(TZ).date()
        v = build(day, out, x.mock, x.offline)
        gh = os.environ.get("GITHUB_OUTPUT")
        if gh:
            with open(gh, "a") as fh:
                fh.write(f"made={'yes' if v else 'no'}\n")
                if v:
                    fh.write(f"video={v.name}\ntag=diary-{day:%Y%m%d}\n")
    else:
        notify(out, x.video_url)
