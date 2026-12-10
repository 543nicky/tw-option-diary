"""四個時段。每個時段是一個模組，都提供同樣的函式：
fetch(day)、fetch_mock(day)、analyze(d, day)、slides(d, a, day, tmp)、meta(d, a, day)、history_row(d, a, day)
"""
from . import morning, night, open, preclose

SLOTS = {
    "night": night,      # ④ 22:00 當日總結（階段 1）
    "morning": morning,  # ① 07:00 全球盤勢（階段 2）
    "open": open,        # ② 10:30 開盤快報（階段 4）
    "preclose": preclose,  # ③ 13:00 收盤前回報（階段 4）
}
