"""Hoofdscript: kiest het tijdslot, maakt per platform een clip en post die.

Gebruik:
  python -m clipper.main --scheduled          # vanuit het schema (controleert het tijdslot)
  python -m clipper.main --dry-run            # alleen clips maken, niets posten
  python -m clipper.main --test               # YouTube privé, Instagram overslaan
  python -m clipper.main --platforms youtube  # alleen dit platform
"""
import argparse
import csv
import datetime as dt
import json
import os
import random
import shutil
import sys
import time
from zoneinfo import ZoneInfo

from . import intents, moco, publish, sbmg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.json")
STATE = os.path.join(ROOT, "state", "state.json")
LOG = os.path.join(ROOT, "log", "posts.csv")
OUT = os.path.join(ROOT, "out")
MEDIA = os.path.join(ROOT, "media")

CAMPAIGNS = {"moco": moco, "intents": intents, "sbmg": sbmg}


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def current_slot(cfg, now, slots=None):
    """Geeft 'YYYY-MM-DD HH:MM' terug als we binnen een tijdslot zitten, anders None."""
    before = cfg["slot_window_minutes"]["before"]
    after = cfg["slot_window_minutes"]["after"]
    for s in slots or cfg["slots"]:
        h, m = map(int, s.split(":"))
        slot = now.replace(hour=h, minute=m, second=0, microsecond=0)
        delta = (now - slot).total_seconds() / 60
        if -before <= delta <= after:
            return slot.strftime("%Y-%m-%d %H:%M")
    return None


def active_campaigns(cfg, today):
    out = []
    for c in cfg["campaigns"]:
        if not c.get("enabled") or c["id"] not in CAMPAIGNS:
            continue
        if c.get("start") and today < dt.date.fromisoformat(c["start"]):
            continue
        if c.get("end") and today > dt.date.fromisoformat(c["end"]):
            continue
        out.append(c)
    return out


QUEUE = os.path.join(ROOT, "queue")


def blocks_for(cfg, day):
    """Postblokken van een dag: [(tijd, [campagne, ...])], alleen actieve campagnes."""
    active = {c["id"]: c for c in active_campaigns(cfg, day)}
    out = []
    for b in cfg["blocks"]:
        items = [active[c] for c in b["posts"] if c in active]
        if not items and active:  # campagne uit: vul aan met wat wel loopt
            items = [list(active.values())[n % len(active)] for n in range(len(b["posts"]))]
        elif len(items) < len(b["posts"]) and items:
            items = [items[n % len(items)] for n in range(len(b["posts"]))]
        out.append((b["time"], items))
    return out


QUEUE_VERSION = "v4"


def _qbase(hhmm, n, camp_id, platform):
    return os.path.join(QUEUE, f"{QUEUE_VERSION}-blok-{hhmm}-{n}-{camp_id}-{platform}")


def _queued(hhmm, n, camp_id, platform):
    base = _qbase(hhmm, n, camp_id, platform)
    if not (os.path.exists(base + ".mp4") and os.path.exists(base + ".json")):
        return None
    from .render import is_hdr
    if is_hdr(base + ".mp4"):
        print(f"Klaargezette clip is HDR, wordt opnieuw gemaakt: {base}.mp4")
        return None
    return base + ".mp4"


def prepare(day):
    """Maak alle clips voor een dag vooraf (per blok, per positie, per platform)."""
    cfg = load(CONFIG)
    if cfg.get("paused"):
        print("Gepauzeerd in config.json, er worden geen clips gemaakt.")
        return
    state = load(STATE)
    rng = random.Random()
    os.makedirs(QUEUE, exist_ok=True)
    made = 0
    now = dt.datetime.now(ZoneInfo(cfg.get("timezone", "Europe/Amsterdam")))
    for t, items in blocks_for(cfg, day):
        hhmm = t.replace(":", "")
        if day == now.date() and t <= now.strftime("%H:%M"):
            continue  # blok is al geweest
        for n, camp in enumerate(items, 1):
            mod = CAMPAIGNS[camp["id"]]
            media_dir = os.path.join(MEDIA, camp["id"])
            mod.download_media(camp, media_dir)
            for platform in cfg["platforms"]:
                base = _qbase(hhmm, n, camp["id"], platform)
                if os.path.exists(base + ".mp4"):
                    continue
                meta = mod.make_clip(camp, media_dir, base + ".mp4", state, rng, day.month)
                json.dump(meta, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False)
                made += 1
                print(f"Klaargezet: {base}.mp4 ({meta['duration']} s, hook: {meta['hook']})")
                save(STATE, state)
    print(f"{made} clips klaargezet voor {day}")


def write_output(key, value):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{key}={value}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheduled", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--platforms", default=None)
    ap.add_argument("--campaign", default=None)
    ap.add_argument("--prepare", default=None, help="datum JJJJ-MM-DD: clips vooraf maken")
    args = ap.parse_args()
    if args.prepare:
        prepare(dt.date.fromisoformat(args.prepare))
        return 0

    cfg = load(CONFIG)
    state = load(STATE)
    tz = ZoneInfo(cfg["timezone"])
    now = dt.datetime.now(tz)
    if cfg.get("paused"):
        print("Gepauzeerd in config.json, er wordt niets gepost.")
        return 0

    # Wat moet er nu gepost worden? Een blok van meerdere clips, of (handmatig) één clip.
    block_key, hhmm, items = None, None, []
    if args.scheduled:
        for t, its in blocks_for(cfg, now.date()):
            slot = current_slot(cfg, now, [t])
            if slot and f"blok {slot}" not in state.get("done_slots", []):
                block_key, hhmm, items = f"blok {slot}", t.replace(":", ""), its
                break
        if not items:
            print(f"Geen blok rond {now:%H:%M}, klaar.")
            write_output("posted", "0")
            return 0
    else:
        camps = active_campaigns(cfg, now.date())
        if args.campaign:
            camps = [c for c in camps if c["id"] == args.campaign]
        items = camps[:1]
    if not items:
        print("Geen actieve campagne.")
        write_output("posted", "0")
        return 0

    platforms = args.platforms.split(",") if args.platforms else list(cfg["platforms"])
    if args.test and not args.platforms:
        platforms = ["youtube"]
    needed = {"youtube": ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"],
              "instagram": ["IG_ACCESS_TOKEN"]}
    if not args.dry_run:
        platforms = [p for p in platforms if all(os.environ.get(k) for k in needed.get(p, []))]
        if not platforms:
            print("Geen platform gekoppeld, er wordt niets gepost.")
            write_output("posted", "0")
            write_output("failed", "0")
            return 0

    os.makedirs(OUT, exist_ok=True)
    rng = random.Random()
    results, errors = [], []
    first_post = None
    spacing = cfg.get("spacing_minutes", 0) * 60
    for n, camp in enumerate(items, 1):
        for platform in platforms:
            if results and spacing and not args.dry_run:
                print(f"{spacing // 60} minuten wachten voor de volgende post...")
                time.sleep(spacing)
            mod = CAMPAIGNS[camp["id"]]
            media_dir = os.path.join(MEDIA, camp["id"])
            stamp = dt.datetime.now(tz).strftime("%Y%m%d-%H%M")
            out_path = os.path.join(OUT, f"{stamp}-{n}-{camp['id']}-{platform}.mp4")
            queued = _queued(hhmm, n, camp["id"], platform) if hhmm else None
            try:
                if queued:
                    shutil.copy(queued, out_path)
                    meta = json.load(open(queued[:-4] + ".json", encoding="utf-8"))
                    print(f"Klaargezette clip gebruikt: {queued} (hook: {meta['hook']})")
                else:
                    mod.download_media(camp, media_dir)
                    meta = mod.make_clip(camp, media_dir, out_path, state, rng, now.month)
                    print(f"Clip gemaakt: {out_path} ({meta['duration']} s, hook: {meta['hook']})")
                if args.dry_run:
                    results.append((camp, platform, "(niet gepost)", out_path))
                    continue
                if platform == "youtube":
                    link = publish.youtube_upload(
                        out_path, meta["title"], meta["caption"],
                        privacy="private" if args.test else "public",
                        tags=meta.get("tags", []))
                elif platform == "instagram":
                    link = publish.instagram_upload(out_path, meta["caption"])
                else:
                    raise ValueError(f"Onbekend platform {platform}")
                print(f"Gepost op {platform}: {link}")
                tiktok = meta["caption"] + "\n#fyp #voorjou"
                open(out_path[:-4] + ".tiktok.txt", "w", encoding="utf-8").write(tiktok)
                first_post = first_post or dt.datetime.now(tz)
                results.append((camp, platform, link, out_path))
                with open(LOG, "a", newline="", encoding="utf-8") as fh:
                    dl = dt.datetime.now(tz) + dt.timedelta(hours=cfg["submit_within_hours"])
                    csv.writer(fh).writerow([dt.datetime.now(tz).strftime("%Y-%m-%d %H:%M"),
                                             camp["id"], platform, link, dl.strftime("%H:%M"),
                                             os.path.basename(out_path)])
            except Exception as e:  # de volgende clip moet gewoon doorgaan
                print(f"FOUT bij {camp['id']} {platform}: {e}", file=sys.stderr)
                errors.append(f"{camp['name']} ({platform}): {e}")

    deadline = (first_post or dt.datetime.now(tz)) + dt.timedelta(hours=cfg["submit_within_hours"])
    if block_key and results and not args.dry_run:
        state.setdefault("done_slots", []).append(block_key)
        state["done_slots"] = state["done_slots"][-120:]
    save(STATE, state)

    lines = []
    if results and not args.dry_run:
        lines.append(f"{len(results)} nieuwe video's. Indienen vóór {deadline:%H:%M} op cliparmy.nl:\n")
        for camp, platform, link, _ in results:
            lines.append(f"- {camp['name']}: {link}")
    if errors:
        lines.append("\nMislukt:")
        lines += [f"- {e}" for e in errors]
    with open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    write_output("posted", str(len(results) if not args.dry_run else 0))
    write_output("deadline", deadline.strftime("%H:%M"))
    write_output("deadline_ts", str(int(deadline.timestamp())))
    write_output("links", " ; ".join(f"{c['name']}: {l}" for c, p, l, _ in results)
                 if not args.dry_run else "")
    write_output("failed", str(len(errors)))
    return 1 if errors and not results else 0


if __name__ == "__main__":
    sys.exit(main())
