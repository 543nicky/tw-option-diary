"""把每天的重點數字存進 CSV。同一天重跑時會蓋掉舊的那一列，不會重複。
欄位變多時，舊資料會照欄位名稱保留，新欄位留空。"""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def load(name):
    path = DATA / name
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save(name, header, row):
    """name：檔名（例如 history.csv）；row 的第一欄必須是日期。"""
    DATA.mkdir(exist_ok=True)
    new = dict(zip(header, ["" if v is None else v for v in row]))
    rows = [r for r in load(name) if r.get(header[0]) and r[header[0]] != new[header[0]]]
    rows.append(new)
    rows.sort(key=lambda r: r[header[0]])
    with (DATA / name).open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(rows)
