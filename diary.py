#!/usr/bin/env python3
"""交易學習日記：抓資料 → 模板解讀 → 圖卡＋字幕＋語音 → mp4

用法：
  python diary.py build --slot night [--date 2026-12-08] [--mock] [--offline] [--out out]
  python diary.py notify --video-url URL [--out out]

--slot 決定產生哪一支影片：
  night    ④ 22:00 當日總結
  morning  ① 07:00 全球盤勢（階段 2）
  open     ② 10:30 開盤快報（直式 Shorts）
  preclose ③ 13:00 收盤前回報（直式 Shorts）

程式本體在 twdiary/ 資料夾：
  common.py   共用設定（品牌名稱、顏色、字型）
  taifex.py   期交所資料      twse.py    證交所資料
  cards.py    圖卡外框和字幕  video.py   語音和影片合成
  history.py  每日數字存檔    slots/     每個時段各一個檔案
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path

import requests

from twdiary import history
from twdiary.common import TZ
from twdiary.slots import SLOTS
from twdiary import video as V
from twdiary.video import duration, render


def build(slot, day, out, mock=False, offline=False):
    m = SLOTS[slot]
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "tmp"
    tmp.mkdir(exist_ok=True)
    d = m.fetch_mock(day) if mock else m.fetch(day)
    if d is None:
        print(f"{day} 沒有資料（休市或尚未公布），不產生影片。")
        return None
    a = m.analyze(d, day, mock=mock)
    V.RATE = getattr(m, "TTS_RATE", V.RATE)  # Shorts 語速快一點
    video = render(m.slides(d, a, day, tmp), tmp, out / f"{slot}_{day:%Y%m%d}.mp4", offline)
    title, desc = m.meta(d, a, day)
    meta = {"slot": slot, "date": f"{day:%Y-%m-%d}", "title": title[:100], "description": desc,
            "video": video.name}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if not mock:
        history.save(*m.history_row(d, a, day))
    sec = duration(video)
    print(f"完成：{video}（{sec:.0f} 秒，{video.stat().st_size / 1e6:.1f} MB）")
    if getattr(m, "SIZE", None) and m.SIZE[1] > m.SIZE[0] and sec > 180:
        print(f"注意：直式影片 {sec:.0f} 秒，超過 Shorts 的 3 分鐘上限，YouTube 會當成一般影片")
    return video


def notify(out, video_url):
    url = os.environ.get("MAKE_WEBHOOK_URL")
    if not url:
        raise SystemExit("沒有設定 MAKE_WEBHOOK_URL")
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    meta["video_url"] = video_url
    r = requests.post(url, json=meta, timeout=60)
    print("webhook", r.status_code, r.text[:200])
    r.raise_for_status()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "notify"])
    ap.add_argument("--slot", default="night", choices=list(SLOTS))
    ap.add_argument("--date")
    ap.add_argument("--out", default="out")
    ap.add_argument("--mock", action="store_true", help="用模擬資料測試畫面")
    ap.add_argument("--offline", action="store_true", help="不呼叫語音服務（靜音）")
    ap.add_argument("--video-url")
    x = ap.parse_args()
    out = Path(x.out)
    if x.cmd == "build":
        day = dt.date.fromisoformat(x.date) if x.date else dt.datetime.now(TZ).date()
        v = build(x.slot, day, out, x.mock, x.offline)
        gh = os.environ.get("GITHUB_OUTPUT")
        if gh:
            with open(gh, "a") as fh:
                fh.write(f"made={'yes' if v else 'no'}\n")
                if v:
                    fh.write(f"video={v.name}\ntag={x.slot}-{day:%Y%m%d}\n")
    else:
        notify(out, x.video_url)
