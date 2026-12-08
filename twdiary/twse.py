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
