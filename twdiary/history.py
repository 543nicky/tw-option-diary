"""把每天的重點數字存進 CSV。同一天重跑時會蓋掉舊的那一列，不會重複。"""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def save(name, header, row):
    """name：檔名（例如 history.csv）；row 的第一欄必須是日期。"""
    path = DATA / name
    DATA.mkdir(exist_ok=True)
    rows = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as fh:
            old = list(csv.reader(fh))
        if old and old[0] == header:
            rows = [r for r in old[1:] if r and r[0] != row[0]]
        elif old:
            print(f"{name} 的欄位和程式不同，舊資料另存成 {name}.bak")
            path.rename(path.with_suffix(path.suffix + ".bak"))
    rows.append(["" if v is None else v for v in row])
    rows.sort(key=lambda r: r[0])
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
