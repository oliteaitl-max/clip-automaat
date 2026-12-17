"""Automatische controle op drank in beeld (fles, glas, beker) met een objectdetector.

Gebruik: python -m clipper.alcohol_scan <campagne-id>
Schrijft inventory/<id>/drank.json: per video de tijden (s) waarop iets is gezien.
Die stukken (met marge) worden nooit gebruikt. Liever te streng dan afgekeurd.
"""
import json
import os
import subprocess
import sys

import numpy as np

from .inventory import ROOT, videos

CLASSES = {39: "fles", 40: "wijnglas", 41: "beker"}
FPS_SCAN = 2


def frames(path, w=640):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    iw, ih = map(int, p.stdout.strip().split(",")[:2])
    h = int(ih * w / iw) // 2 * 2
    proc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", path, "-vf",
                             f"fps={FPS_SCAN},scale={w}:{h}", "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    n = 0
    while True:
        buf = proc.stdout.read(w * h * 3)
        if len(buf) < w * h * 3:
            break
        yield n / FPS_SCAN, np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        n += 1
    proc.wait()


def main(camp_id):
    from ultralytics import YOLO
    model = YOLO("yolov8m.pt")
    media_dir = os.path.join(ROOT, "media", camp_id)
    out = {}
    for v in videos(media_dir):
        rel = os.path.relpath(v, media_dir)
        hits = []
        for t, img in frames(v):
            r = model.predict(img[:, :, ::-1], conf=0.25, classes=list(CLASSES), verbose=False)[0]
            if len(r.boxes):
                hits.append(round(t, 1))
        out[rel] = hits
        print(f"{rel}: {len(hits)} beelden met fles/glas/beker")
    path = os.path.join(ROOT, "inventory", camp_id, "drank.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1])
