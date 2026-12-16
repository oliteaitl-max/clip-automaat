"""Inventaris van bronmateriaal: download, lijst met duur, en contactsheets.

Gebruik: python -m clipper.inventory <campagne-id>
De contactsheets komen in inventory/<campagne-id>/, zodat beelden gecontroleerd
kunnen worden (bijvoorbeeld op alcohol in beeld) voordat ze gebruikt worden.
"""
import json
import os
import time
import subprocess
import sys
import zipfile

import requests

from .render import probe, font_path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm")
STEP = 3  # seconden tussen beelden op de contactsheet


def download_dropbox(url, media_dir):
    """Download de Dropbox-map als zip en zet elke video om naar een lichtere
    1080p-versie, bestand voor bestand, zodat de schijf van de runner niet volloopt."""
    os.makedirs(media_dir, exist_ok=True)
    marker = os.path.join(media_dir, ".done")
    if os.path.exists(marker):
        return
    url = url.replace("dl=0", "dl=1")
    zpath = os.path.join(os.path.dirname(media_dir), "bron.zip")
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(zpath, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    print(f"Zip gedownload: {os.path.getsize(zpath) / 1e9:.1f} GB")
    tmp = os.path.join(os.path.dirname(media_dir), "tmp_extract")
    deadline = time.time() + float(os.environ.get("BUDGET_MIN", "40")) * 60
    complete = True
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename
            base = os.path.basename(name)
            if info.is_dir() or base.startswith("._") or not name.lower().endswith(VIDEO_EXT):
                continue
            dst = os.path.join(media_dir, os.path.splitext(name)[0] + ".mp4")
            if os.path.exists(dst):
                continue
            if time.time() > deadline:
                complete = False
                print("Tijdslimiet bereikt; de volgende run gaat verder.")
                break
            src = z.extract(info, tmp)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            part = dst + ".part.mp4"
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-y", "-i", src,
                "-vf", "scale='if(gt(iw,ih),-2,1080)':'if(gt(iw,ih),1080,-2)',fps=30",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-c:a", "aac", "-b:a", "192k", part], check=True)
            os.replace(part, dst)
            os.remove(src)
            print(f"Omgezet: {name}")
    os.remove(zpath)
    if complete:
        open(marker, "w").close()


def _proxy(src, dst):
    """Zet een video om naar een lichtere 1080p-versie (originele audio blijft)."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    part = dst + ".part.mp4"
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-i", src,
        "-vf", "scale='if(gt(iw,ih),-2,1080)':'if(gt(iw,ih),1080,-2)',fps=30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k", part], check=True)
    os.replace(part, dst)


def download_drive(folder_id, media_dir):
    """Haal een openbare Google Drive-map op, bestand voor bestand, en zet video's om.
    Bestanden die al zijn omgezet worden overgeslagen, dus nieuwe uploads komen er gewoon bij."""
    import gdown
    os.makedirs(media_dir, exist_ok=True)
    deadline = time.time() + float(os.environ.get("BUDGET_MIN", "40")) * 60
    files = gdown.download_folder(id=folder_id, skip_download=True, quiet=True) or []
    tmp = os.path.join(os.path.dirname(media_dir), "tmp_drive")
    for f in files:
        name = f.path
        if not name.lower().endswith(VIDEO_EXT):
            continue
        dst = os.path.join(media_dir, os.path.splitext(name)[0] + ".mp4")
        if os.path.exists(dst):
            continue
        if time.time() > deadline:
            print("Tijdslimiet bereikt; de volgende run gaat verder.")
            break
        src = os.path.join(tmp, os.path.basename(name))
        os.makedirs(tmp, exist_ok=True)
        try:
            gdown.download(id=f.id, output=src, quiet=True)
            _proxy(src, dst)
            print(f"Omgezet: {name}")
        except Exception as e:
            print(f"Overgeslagen ({e}): {name}")
        finally:
            if os.path.exists(src):
                os.remove(src)


def download_source(camp, media_dir):
    if camp.get("drive_folder"):
        download_drive(camp["drive_folder"], media_dir)
    elif camp.get("dropbox"):
        download_dropbox(camp["dropbox"], media_dir)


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
    if float(os.environ.get("BUDGET_MIN", "40")) > 0:
        download_source(camp, media_dir)
    inv_dir = os.path.join(ROOT, "inventory", camp_id)
    os.makedirs(inv_dir, exist_ok=True)
    listing = []
    for i, v in enumerate(videos(media_dir)):
        dur, audio = probe(v)
        rel = os.path.relpath(v, media_dir)
        slug = "".join(ch if ch.isalnum() else "_" for ch in os.path.splitext(rel)[0])[-60:]
        listing.append({"bestand": rel, "sheet": slug, "duur_s": round(dur, 1), "audio": audio})
        if not os.path.exists(os.path.join(inv_dir, f"{slug}_01.jpg")):
            sheet(v, os.path.join(inv_dir, f"{slug}.jpg"))
        print(f"{i:02d} {rel} {dur:.1f}s audio={audio}")
    with open(os.path.join(inv_dir, "lijst.json"), "w", encoding="utf-8") as fh:
        json.dump(listing, fh, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1])
