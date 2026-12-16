"""Inventaris van bronmateriaal: download, lijst met duur, en contactsheets.

Gebruik: python -m clipper.inventory <campagne-id>
De contactsheets komen in inventory/<campagne-id>/, zodat beelden gecontroleerd
kunnen worden (bijvoorbeeld op alcohol in beeld) voordat ze gebruikt worden.
"""
import json
import os
import subprocess
import sys
import zipfile

import requests

from .render import probe, font_path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm")
STEP = 3  # seconden tussen beelden op de contactsheet


def download_dropbox(url, media_dir):
    os.makedirs(media_dir, exist_ok=True)
    marker = os.path.join(media_dir, ".done")
    if os.path.exists(marker):
        return
    url = url.replace("dl=0", "dl=1")
    zpath = os.path.join(media_dir, "bron.zip")
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(zpath, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(media_dir)
    os.remove(zpath)
    open(marker, "w").close()


def videos(media_dir):
    out = []
    for dp, _, files in os.walk(media_dir):
        for f in files:
            if f.lower().endswith(VIDEO_EXT) and not f.startswith("._"):
                out.append(os.path.join(dp, f))
    return sorted(out)


def sheet(path, out_jpg):
    font = font_path()
    vf = (f"fps=1/{STEP},scale=320:-2,"
          f"drawtext=fontfile='{font}':text='%{{pts\\:hms}}':fontsize=18:fontcolor=yellow:"
          f"box=1:boxcolor=black@0.7:x=4:y=4,tile=6x6:padding=4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", path, "-vf", vf,
                    "-q:v", "4", out_jpg.replace(".jpg", "_%02d.jpg")], check=True)


def main(camp_id):
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    camp = next(c for c in cfg["campaigns"] if c["id"] == camp_id)
    media_dir = os.path.join(ROOT, "media", camp_id)
    download_dropbox(camp["dropbox"], media_dir)
    inv_dir = os.path.join(ROOT, "inventory", camp_id)
    os.makedirs(inv_dir, exist_ok=True)
    listing = []
    for i, v in enumerate(videos(media_dir)):
        dur, audio = probe(v)
        rel = os.path.relpath(v, media_dir)
        listing.append({"nr": i, "bestand": rel, "duur_s": round(dur, 1), "audio": audio})
        sheet(v, os.path.join(inv_dir, f"{i:02d}.jpg"))
        print(f"{i:02d} {rel} {dur:.1f}s audio={audio}")
    with open(os.path.join(inv_dir, "lijst.json"), "w", encoding="utf-8") as fh:
        json.dump(listing, fh, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1])
