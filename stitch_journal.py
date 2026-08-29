"""
Builds two outputs from ./frames/:
  journal_grid.jpg   — one image, all faces in a grid (the LinkedIn still)
  journal.mp4        — timelapse, each frame held ~0.6s (the video post)

Run after capture_faces.py. No arguments.
"""

import glob
import math
import os
import shutil
import subprocess
import cv2
import numpy as np

FRAME_HOLD_SEC = 0.6
FPS = 30
TILE_W = 320  # grid tile width; height scales to keep aspect

paths = sorted(glob.glob("frames/*.jpg"))
if not paths:
    raise SystemExit("no frames found — run capture_faces.py first")

frames = [cv2.imread(p) for p in paths]
h, w = frames[0].shape[:2]
frames = [f if f.shape[:2] == (h, w) else cv2.resize(f, (w, h)) for f in frames]

# ---- timelapse ----
raw = "journal_raw.mp4"
vw = cv2.VideoWriter(raw, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (w, h))
hold = int(FRAME_HOLD_SEC * FPS)
for f in frames:
    for _ in range(hold):
        vw.write(f)
vw.release()

# re-encode to H.264 so QuickTime/LinkedIn accept it
if shutil.which("ffmpeg"):
    subprocess.run(
        ["ffmpeg", "-y", "-i", raw, "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", "journal.mp4"],
        check=True, capture_output=True,
    )
    os.remove(raw)
else:
    os.rename(raw, "journal.mp4")
    print("warning: ffmpeg not found, journal.mp4 kept as mp4v — may not play everywhere")
print(f"journal.mp4  ({len(frames)} frames, {len(frames) * FRAME_HOLD_SEC:.0f}s)")

# ---- grid ----
tile_h = int(TILE_W * h / w)
cols = math.ceil(math.sqrt(len(frames)))
rows = math.ceil(len(frames) / cols)
grid = np.full((rows * tile_h, cols * TILE_W, 3), 245, dtype=np.uint8)

for i, f in enumerate(frames):
    tile = cv2.resize(f, (TILE_W, tile_h))
    r, c = divmod(i, cols)
    grid[r * tile_h:(r + 1) * tile_h, c * TILE_W:(c + 1) * TILE_W] = tile

cv2.imwrite("journal_grid.jpg", grid)
print(f"journal_grid.jpg  ({rows}x{cols} grid)")
