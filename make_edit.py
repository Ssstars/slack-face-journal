"""
The neon terminal cut, built from journal_log.json (written by watch_slack.py).

Typewriter intro, then each capture with a "from:" line and a sentiment
readout in neon green. Sentiment defaults to a slow decline across the day
(comedy law of Slack). Override per shot by adding "sentiment": 42 and
"label": "suppressed rage" to entries in journal_log.json.

Usage:
    python3 make_edit.py

Output: journal_edit.mp4
"""

import json
import subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1280, 720
FPS = 30
NEON = (57, 255, 20)
NEON_BRIGHT = (170, 255, 130)
FONT = "/System/Library/Fonts/Menlo.ttc"

INTRO_TEXT = "i made a bot that captures my face\nat the exact moment of reading\nslack messages"
HOLD_SEC = 1.6
LAST_HOLD_SEC = 2.4
TYPE_CHARS_PER_FRAME = 1.4

DEFAULT_LABELS = ["stable", "fine, probably", "declining", "skeptical",
                  "what.", "suppressed rage", "barely rendering", "gone"]

with open("journal_log.json") as f:
    log = json.load(f)
if not log:
    raise SystemExit("journal_log.json is empty - run watch_slack.py first")

# fill in sentiment: default is a decline from 85 toward 0 across the day
n = len(log)
for i, e in enumerate(log):
    if "sentiment" not in e:
        e["sentiment"] = round(85 * (1 - i / max(n - 1, 1)))
    if "label" not in e:
        e["label"] = DEFAULT_LABELS[min(i * len(DEFAULT_LABELS) // n,
                                        len(DEFAULT_LABELS) - 1)]

font_intro = ImageFont.truetype(FONT, 42)
font_line = ImageFont.truetype(FONT, 32)


def neon_text(draw_img, xy, text, font, glow=8):
    glow_layer = Image.new("RGBA", draw_img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    gd.multiline_text(xy, text, font=font, fill=NEON + (255,), spacing=14)
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(glow))
    draw_img.alpha_composite(glow_layer)
    draw_img.alpha_composite(glow_layer)
    d = ImageDraw.Draw(draw_img)
    d.multiline_text(xy, text, font=font, fill=NEON_BRIGHT + (255,), spacing=14)


def overlay_shot(bgr, sender, pct, label, chars_shown):
    img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).convert("RGBA")
    panel = Image.new("RGBA", img.size, (0, 0, 0, 0))

    line1 = f"from: {sender}"
    line2 = f"sentiment: {pct}% [{label}]"
    full = line1 + "\n" + line2
    shown = full[:chars_shown]
    cursor = "_" if (chars_shown < len(full) or (chars_shown // 8) % 2 == 0) else " "
    neon_text(panel, (30, 26), shown + cursor, font_line)

    if chars_shown > len(line1) + 12:
        bx, by, bw, bh = 30, 118, 320, 16
        d = ImageDraw.Draw(panel)
        d.rectangle([bx, by, bx + bw, by + bh], outline=NEON + (255,), width=2)
        fill_w = int((bw - 6) * pct / 100)
        if fill_w > 0:
            d.rectangle([bx + 3, by + 3, bx + 3 + fill_w, by + bh - 3],
                        fill=NEON + (255,))
        glow = panel.crop((bx - 12, by - 12, bx + bw + 12, by + bh + 12)) \
                    .filter(ImageFilter.GaussianBlur(5))
        panel.alpha_composite(glow, (bx - 12, by - 12))

    longest = max(line1, line2, key=len)
    tw = ImageDraw.Draw(img).textlength(longest, font=font_line)
    backing = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(backing).rectangle([16, 12, 30 + tw + 34, 150],
                                      fill=(0, 0, 0, 110))
    img.alpha_composite(backing)
    img.alpha_composite(panel)
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def intro_frame(chars_shown, blink_on):
    img = Image.new("RGBA", (W, H), (5, 8, 5, 255))
    cursor = "█" if blink_on else " "
    neon_text(img, (110, 270), INTRO_TEXT[:chars_shown] + cursor,
              font_intro, glow=10)
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


proc = subprocess.Popen(
    ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
     "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
     "journal_edit.mp4"],
    stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
)

n_type = int(len(INTRO_TEXT) / TYPE_CHARS_PER_FRAME)
for i in range(n_type):
    proc.stdin.write(intro_frame(int(i * TYPE_CHARS_PER_FRAME),
                                 (i // 9) % 2 == 0).tobytes())
for i in range(int(1.2 * FPS)):
    proc.stdin.write(intro_frame(len(INTRO_TEXT), (i // 9) % 2 == 0).tobytes())

for si, e in enumerate(log):
    bgr = cv2.imread(e["file"])
    if bgr is None:
        print(f"skipping missing {e['file']}")
        continue
    if bgr.shape[:2] != (H, W):
        bgr = cv2.resize(bgr, (W, H))
    hold = int((LAST_HOLD_SEC if si == n - 1 else HOLD_SEC) * FPS)
    total = len(f"from: {e['sender']}\nsentiment: {e['sentiment']}% [{e['label']}]")
    for i in range(hold):
        proc.stdin.write(overlay_shot(bgr, e["sender"], e["sentiment"],
                                      e["label"], min(total, int(i * 2.2))).tobytes())

proc.stdin.close()
proc.wait()
print(f"journal_edit.mp4  ({n} shots)")
