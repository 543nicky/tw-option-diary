"""語音（edge-tts）和影片合成（ffmpeg）。"""
import asyncio
import os
import subprocess

from .cards import caption

VOICE = os.environ.get("TTS_VOICE", "zh-TW-HsiaoChenNeural")
RATE = os.environ.get("TTS_RATE", "+8%")


def tts(text, path, offline=False):
    if not offline:
        try:
            import edge_tts
            asyncio.run(edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path)))
            return
        except Exception as e:  # noqa
            print("TTS 失敗，改用靜音：", e)
    dur = max(1.5, len(text) * 0.2)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                    "-t", f"{dur}", "-q:a", "9", str(path)], check=True)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def render(slides, tmp, video, offline=False):
    """slides：[(圖卡, [句子, 句子…]), …]。每一句配一段語音和字幕，最後接成一支 mp4。"""
    segs = []
    n = 0
    for img, sentences in slides:
        for sent in sentences:
            n += 1
            png, mp3, mp4 = tmp / f"{n:02d}.png", tmp / f"{n:02d}.mp3", tmp / f"{n:02d}.mp4"
            caption(img.copy(), sent).save(png)
            tts(sent, mp3, offline)
            t = duration(mp3) + 0.4
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "5", "-i", str(png),
                            "-i", str(mp3), "-af", "apad", "-t", f"{t:.2f}", "-c:v", "libx264", "-preset", "veryfast",
                            "-tune", "stillimage", "-crf", "28", "-pix_fmt", "yuv420p", "-r", "5",
                            "-c:a", "aac", "-b:a", "64k", "-ar", "24000", str(mp4)], check=True)
            segs.append(mp4)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in segs))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(video)], check=True)
    return video
