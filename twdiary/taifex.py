"""期交所盤後資料：台指期、選擇權未平倉、外資部位、P/C 比、台指 VIX。"""
import io

import pandas as pd
import requests

from .common import UA, col, first, fmt, num

TAIFEX = "https://www.taifex.com.tw"


def csv(path, data):
    """下載期交所的 CSV（Big5 編碼），日期統一補零成 2026/12/04。"""
    r = requests.post(TAIFEX + path, data=data, headers=UA, timeout=60)
    r.raise_for_status()
    text = r.content.decode("cp950", errors="ignore")
    df = pd.read_csv(io.StringIO(text), index_col=False, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    for c in df.columns:
        df[c] = df[c].astype(str).str.strip()
        if "日期" in c:
            df[c] = pd.to_datetime(df[c], errors="coerce").dt.strftime("%Y/%m/%d")
    print(f"[{path}] {len(df)} 列；欄位：{list(df.columns)[:6]}…；"
          f"日期：{sorted(set(df.iloc[:, 0]))[-3:] if len(df) else '無'}")
    return df


def futures(day, q):
    """台指期近月一般時段。回傳 (資料 dict, 前一交易日)；當天沒資料回傳 (None, None)。"""
    fut = csv("/cht/3/dlFutDataDown", {"down_type": "1", "commodity_id": "TX", "commodity_id2": "", **q})
    c_date, c_ct, c_m = col(fut, "交易日期"), col(fut, "契約"), col(fut, "到期月份")
    fut = fut[(fut[c_ct] == "TX") & (fut[col(fut, "交易時段")] == "一般")]
    fut = fut[fut[c_m].str.fullmatch(r"\d{6}")]
    days = sorted(fut[c_date].unique())
    if fmt(day) not in days:
        return None, None  # 休市或資料尚未公布
    prev_day = [x for x in days if x < fmt(day)][-1]
    row = first(fut[fut[c_date] == fmt(day)].sort_values(c_m), "台指期今日")
    return {"fut_close": num(row[col(fut, "收盤價")]), "fut_chg": num(row[col(fut, "漲跌價")])}, prev_day


def option_oi(d, day, prev_day):
    """選擇權各履約價未平倉（月合約、一般時段）→ d["oi_today"]、d["oi_prev"]、d["opt_month"]"""
    opt = csv("/cht/3/dlOptDataDown", {"down_type": "1", "commodity_id": "TXO", "commodity_id2": "",
                                       "queryStartDate": prev_day, "queryEndDate": fmt(day)})
    o_date, o_m, o_k, o_cp = col(opt, "交易日期"), col(opt, "到期月份"), col(opt, "履約價"), col(opt, "買賣權")
    o_oi = col(opt, "未沖銷")
    opt = opt[(opt[col(opt, "交易時段")] == "一般") & opt[o_m].str.fullmatch(r"\d{6}")]
    month = sorted(opt[opt[o_date] == fmt(day)][o_m].unique())[0]
    opt = opt[opt[o_m] == month]
    d["opt_month"] = month

    def oi_table(date):
        rows = {}
        for _, r in opt[opt[o_date] == date].iterrows():
            k, oi = num(r[o_k]), num(r[o_oi]) or 0
            side = "call" if "買" in r[o_cp] else "put"
            rows.setdefault(int(k), {"call": 0, "put": 0})[side] = int(oi)
        return rows

    d["oi_today"], d["oi_prev"] = oi_table(fmt(day)), oi_table(prev_day)


def foreign_futures(d, day, prev_day, q):
    inst = csv("/cht/3/futContractsDateDown", {"commodityId": "TXF", **q})
    i_date, i_who = col(inst, "日期"), col(inst, "身份")
    i_net = col(inst, "多空未平倉口數淨額")
    f = inst[inst[i_who].str.contains("外資")]
    d["fi_fut_net"] = num(first(f[f[i_date] == fmt(day)], "外資期貨今日")[i_net])
    d["fi_fut_net_prev"] = num(first(f[f[i_date] == prev_day], "外資期貨前日")[i_net])


def foreign_options(d, day, q):
    cp = csv("/cht/3/callsAndPutsDateDown", {"commodityId": "TXO", **q})
    c_date, c_who, c_side = col(cp, "日期"), col(cp, "身份"), col(cp, "買賣權")
    c_lots, c_amt = col(cp, "未平倉口數買賣淨額"), col(cp, "未平倉契約金額買賣淨額")
    g = cp[(cp[c_date] == fmt(day)) & cp[c_who].str.contains("外資")]
    for side, key in (("買權", "call"), ("賣權", "put")):
        row = first(g[g[c_side].str.contains(side)], f"外資{side}")
        d[f"fi_{key}_lots"] = num(row[c_lots])
        d[f"fi_{key}_yi"] = (num(row[c_amt]) or 0) / 1e5  # 千元 → 億元


def pc_ratio(d, day, prev_day, q):
    pc = csv("/cht/3/pcRatioDown", q)
    p_date, p_oi = col(pc, "日期"), col(pc, "未平倉量比率")
    d["pc"] = num(first(pc[pc[p_date] == fmt(day)], "P/C 今日")[p_oi])
    prev = pc[pc[p_date] == prev_day]
    d["pc_prev"] = num(prev[p_oi].iloc[0]) if len(prev) else None


def vix(d, day):
    """台指 VIX。目前的抓法讀到的是空白（1-4 會改抓月檔）。"""
    html = requests.get(TAIFEX + "/cht/7/vixDaily3MNew", headers=UA, timeout=60).text
    for t in pd.read_html(io.StringIO(html)):
        t = t.astype(str)
        hit = t[t.iloc[:, 0].str.contains(fmt(day))]
        if len(hit):
            d["vix"] = num(hit.iloc[0, -1])
            break
