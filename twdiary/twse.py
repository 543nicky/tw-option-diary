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
