"""
Slack face journal, the real one.

Watches Slack's dock badge. The moment it gets louder (a new dot, or the
unread count going up), your webcam snaps a frame with the actual time
burned in bottom-left. Runs headless until Ctrl+C.

Usage:
    python3 watch_slack.py

Frames save to ./frames/, and every capture is appended to
journal_log.json (time, file, sender) for stitch_journal.py / make_edit.py.

Sender names are best-effort: they come from the newest Slack notification
in macOS's notification store, which needs Full Disk Access for your
terminal app (System Settings > Privacy & Security > Full Disk Access).
Without it you get sender "unknown" and everything else still works.
"""

import json
import os
import plistlib
import re
import sqlite3
import subprocess
import threading
import time
from datetime import datetime

import cv2

OUT_DIR = "frames"
LOG_PATH = "journal_log.json"
POLL_SEC = 0.5
DEBOUNCE_SEC = 2.0
SLACK_BUNDLE = "com.tinyspeck.slackmacgap"
NOTIF_DB = os.path.expanduser(
    "~/Library/Group Containers/group.com.apple.usernoted/db2/db")


# ---- camera: background thread keeps the latest frame ready ----

class Camera:
    def __init__(self):
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.frame = None
        self.lock = threading.Lock()
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame = cv2.flip(f, 1)  # front-camera feel

    def latest(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def close(self):
        self.running = False
        time.sleep(0.2)
        self.cap.release()


# ---- slack badge ----

def badge_score():
    """None if Slack isn't running, else 0 (quiet), 0.5 (dot), or the count."""
    try:
        out = subprocess.run(
            ["lsappinfo", "info", "-only", "StatusLabel", "Slack"],
            capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None
    m = re.search(r'"label"="([^"]*)"', out)
    if not m:
        return None
    label = m.group(1)
    if label == "":
        return 0
    if label.isdigit():
        return int(label)
    return 0.5  # the dot


# ---- sender name from the notification store (best effort) ----

_warned_db = False

def latest_slack_sender():
    global _warned_db
    try:
        con = sqlite3.connect(f"file:{NOTIF_DB}?mode=ro", uri=True)
        row = con.execute(
            "SELECT data FROM record WHERE app_id = "
            "(SELECT app_id FROM app WHERE identifier = ?) "
            "ORDER BY delivered_date DESC LIMIT 1", (SLACK_BUNDLE,)).fetchone()
        con.close()
        if not row:
            return None
        req = plistlib.loads(row[0]).get("req", {})
        return req.get("titl") or req.get("subt")
    except Exception:
        if not _warned_db:
            _warned_db = True
            print("note: can't read notification store (no Full Disk Access?) "
                  "- senders will be 'unknown'")
        return None


# ---- capture ----

def burn_and_save(frame, when):
    stamp = when.strftime("%-I:%M %p")
    h, w = frame.shape[:2]
    (tw, _), _ = cv2.getTextSize(stamp, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
    cv2.rectangle(frame, (14, h - 62), (14 + tw + 28, h - 18), (30, 30, 30), -1)
    cv2.putText(frame, stamp, (28, h - 30),
                cv2.FONT_HERSHEY_SIMPLEX, 1.0, (235, 235, 235), 2)
    path = os.path.join(OUT_DIR, when.strftime("%Y-%m-%d_%H-%M-%S") + ".jpg")
    cv2.imwrite(path, frame)
    return path, stamp


def append_log(entry):
    log = []
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH) as f:
            log = json.load(f)
    log.append(entry)
    with open(LOG_PATH, "w") as f:
        json.dump(log, f, indent=2)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    cam = Camera()
    time.sleep(1.5)  # let the camera warm up
    if cam.latest() is None:
        raise SystemExit("camera not available - check camera permission "
                         "for your terminal app")

    prev = badge_score()
    if prev is None:
        raise SystemExit("Slack doesn't seem to be running")
    print("watching Slack... (Ctrl+C to stop)")

    last_snap = 0.0
    try:
        while True:
            time.sleep(POLL_SEC)
            score = badge_score()
            if score is None:
                continue
            louder = score > prev or (prev == 0 and score == 0.5)
            prev = score
            if not louder or time.time() - last_snap < DEBOUNCE_SEC:
                continue
            frame = cam.latest()
            if frame is None:
                continue
            now = datetime.now()
            path, stamp = burn_and_save(frame, now)
            sender = latest_slack_sender() or "unknown"
            append_log({"file": path, "time": stamp,
                        "iso": now.isoformat(timespec="seconds"),
                        "sender": sender})
            last_snap = time.time()
            print(f"snap  {stamp}  from: {sender}  -> {path}")
    except KeyboardInterrupt:
        print("\nstopping.")
    finally:
        cam.close()


if __name__ == "__main__":
    main()
