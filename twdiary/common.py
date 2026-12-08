"""所有時段共用的小工具：時區、顏色、字型、數字轉換、日期格式。"""
import datetime as dt
import os

from PIL import ImageFont

TZ = dt.timezone(dt.timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (tw-option-diary)"}

# 頻道名稱定案後只要改這一行
BRAND = "台指籌碼日記"
FOOTER = "個人學習紀錄"

# 畫面尺寸：橫式（22:00、07:00）和直式 Shorts（10:30、13:00）
LANDSCAPE = (1280, 720)
PORTRAIT = (1080, 1920)

RED, GREEN, WHITE, GREY, BG, ACCENT = "#ff4d4f", "#2ecc71", "#ffffff", "#9aa4b2", "#0f1724", "#f5b942"
RANGE = 3000  # 支撐壓力只看指數上下幾點內的履約價

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msjh.ttc",
]


def font_path():
    return next(p for p in FONT_CANDIDATES if os.path.exists(p))


def font(size, bold=False):
    paths = FONT_CANDIDATES[1:2] + FONT_CANDIDATES if bold else FONT_CANDIDATES
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size, index=0)
    raise SystemExit("找不到中文字型，請安裝 fonts-noto-cjk")


def num(x):
    """把「1,234」「+56」「--」這類字串轉成數字；空值回傳 None。"""
    if x is None:
        return None
    s = str(x).replace(",", "").replace("+", "").strip()
    if s in ("", "-", "--", "nan", "None", "NaN"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def col(df, *keys):
    """找出欄位名稱同時包含所有關鍵字的那一欄（期交所的欄位名稱偶爾會微調）。"""
    for c in df.columns:
        if all(k in c for k in keys):
            return c
    raise KeyError(f"找不到欄位 {keys}；現有欄位：{list(df.columns)}")


def first(df, what):
    if len(df) == 0:
        raise LookupError(f"找不到資料：{what}")
    return df.iloc[0]


def fmt(d):
    """日期 → 2026/12/08（期交所格式）"""
    return d.strftime("%Y/%m/%d")


def updown(v):
    return "漲" if v >= 0 else "跌"


def colored(v):
    """台股習慣：漲紅跌綠"""
    return RED if v >= 0 else GREEN


def safe(d, label, fn, *args):
    """執行一段抓資料的函式；失敗就印出原因，影片照做，畫面顯示「未取得」。"""
    try:
        fn(d, *args)
    except Exception as e:  # noqa
        print(f"{label}失敗：", repr(e))
