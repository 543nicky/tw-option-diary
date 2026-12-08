"""證交所盤後資料。"""
import requests

from .common import UA, num


def index_close(d, day):
    """加權指數收盤、漲跌、成交值（證交所每月表 FMTQIK）"""
    r = requests.get("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK",
                     params={"date": day.strftime("%Y%m01"), "response": "json"}, headers=UA, timeout=60)
    roc = f"{day.year - 1911}/{day:%m/%d}"
    for row in r.json().get("data", []):
        if row[0].strip() == roc:
            d["idx_close"], d["idx_chg"] = num(row[4]), num(row[5])
            d["turnover_yi"] = num(row[2]) / 1e8
    if "idx_close" not in d:
        raise RuntimeError("證交所沒有今天的加權指數資料")


def institutional(d, day):
    """三大法人現貨買賣超（BFI82U），單位換成億元。"""
    j = requests.get("https://www.twse.com.tw/rwd/zh/fund/BFI82U",
                     params={"type": "day", "dayDate": day.strftime("%Y%m%d"), "response": "json"},
                     headers=UA, timeout=60).json()
    if j.get("stat") != "OK":
        raise RuntimeError(f"三大法人：{j.get('stat')}")
    rows = {r[0].strip(): (num(r[3]) or 0) / 1e8 for r in j["data"]}

    def pick(*keys):
        return sum(v for k, v in rows.items() if any(x in k for x in keys))

    d["inst_foreign"] = pick("外資及陸資", "外資自營商")
    d["inst_trust"] = pick("投信")
    d["inst_dealer"] = pick("自營商(自行買賣)", "自營商(避險)")
    d["inst_total"] = pick("合計")


def margin(d, day):
    """融資餘額（MI_MARGN 信用交易統計），單位換成億元。結果：d["margin"]、d["margin_prev"]。
    還沒公布或欄位不同時會丟出錯誤，影片顯示「未取得」。"""
    j = requests.get("https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN",
                     params={"date": day.strftime("%Y%m%d"), "selectType": "MS", "response": "json"},
                     headers=UA, timeout=60).json()
    if j.get("stat") != "OK":
        raise RuntimeError(f"融資：{j.get('stat')}")
    for t in j.get("tables") or [j]:
        fields = [str(f) for f in (t.get("fields") or [])]
        for row in t.get("data") or []:
            if "融資金額" in str(row[0]):
                today = next(i for i, f in enumerate(fields) if "今日餘額" in f)
                prev = next(i for i, f in enumerate(fields) if "前日餘額" in f)
                d["margin"] = num(row[today]) / 1e5  # 仟元 → 億元
                d["margin_prev"] = num(row[prev]) / 1e5
                return
    raise LookupError("融資表裡找不到「融資金額」那一列")
