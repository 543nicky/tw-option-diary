"""圖卡的共用外框和字幕。橫式和直式都用這裡。"""
import textwrap

from PIL import Image, ImageDraw

from .common import ACCENT, BG, BRAND, FOOTER, GREY, LANDSCAPE, WHITE, font


def base(title, day, size=LANDSCAPE):
    """畫出一張空白圖卡：上方品牌列＋標題＋日期，右下角「個人學習紀錄」。"""
    w, h = size
    im = Image.new("RGB", size, BG)
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, w, 70], fill="#16213a")
    dr.text((30, 14), BRAND, font=font(30, True), fill=ACCENT)
    dr.text((260, 18), title, font=font(26), fill=WHITE)
    dr.text((w - 210, 20), day.strftime("%Y/%m/%d"), font=font(24), fill=GREY)
    dr.text((w - 260, h - 34), FOOTER, font=font(18), fill=GREY)
    return im, dr


def caption(im, text):
    """在圖卡下方加一段半透明底的字幕。"""
    w, h = im.size
    dr = ImageDraw.Draw(im, "RGBA")
    portrait = h > w
    f = font(46 if portrait else 32, True)
    step = 64 if portrait else 46
    lines = textwrap.wrap(text, 20 if portrait else 36)
    box = 20 + step * len(lines)
    y0 = 1250 if portrait else h - 50 - box  # 直式：避開 YouTube Shorts 下方的按鈕和標題
    dr.rectangle([40, y0, w - 40, y0 + box], fill=(0, 0, 0, 190))
    for i, ln in enumerate(lines):
        tw = dr.textlength(ln, font=f)
        dr.text(((w - tw) / 2, y0 + 10 + step * i), ln, font=f, fill=WHITE)
    return im
