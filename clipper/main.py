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


def _queued(camp_id, slot_key, platform):
    """Pad van een vooraf gemaakte clip voor dit tijdslot, als die er is."""
    if not slot_key:
        return None
    hhmm = slot_key.split()[-1].replace(":", "")
    path = os.path.join(QUEUE, f"{camp_id}-{hhmm}-{platform}.mp4")
    if not (os.path.exists(path) and os.path.exists(path[:-4] + ".json")):
        return None
    from .render import is_hdr
    if is_hdr(path):  # oude klaargezette clip met HDR-kenmerk: opnieuw maken
        print(f"Klaargezette clip is HDR, wordt opnieuw gemaakt: {path}")
        return None
    return path


def prepare(day):
    """Maak alle clips voor een dag vooraf (per campagne, tijdslot en platform)."""
    cfg = load(CONFIG)
    state = load(STATE)
    rng = random.Random()
    os.makedirs(QUEUE, exist_ok=True)
    made = 0
    for camp in active_campaigns(cfg, day):
        mod = CAMPAIGNS[camp["id"]]
        media_dir = os.path.join(MEDIA, camp["id"])
        mod.download_media(camp, media_dir)
        for s in camp.get("slots") or cfg["slots"]:
            for platform in cfg["platforms"]:
                base = os.path.join(QUEUE, f"{camp['id']}-{s.replace(':', '')}-{platform}")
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


    campaigns = active_campaigns(cfg, now.date())
    if args.campaign:
        campaigns = [c for c in campaigns if c["id"] == args.campaign]
    if not campaigns:
        print("Geen actieve campagne. Voeg een campagne toe in config.json.")
        write_output("posted", "0")
        return 0

    # Elke campagne heeft eigen tijdslots; per tijdslot één clip per platform.
    slot_of = {}
    if args.scheduled:
        due = []
        for c in campaigns:
            slot = current_slot(cfg, now, c.get("slots"))
            key = f"{c['id']} {slot}" if slot else None
            if slot and key not in state.get("done_slots", []):
                due.append(c)
                slot_of[c["id"]] = key
        if not due:
            print(f"Geen tijdslot rond {now:%H:%M}, klaar.")
            write_output("posted", "0")
            return 0
        campaigns = due
    else:
        campaigns = campaigns[:1]

    platforms = args.platforms.split(",") if args.platforms else list(cfg["platforms"])
    if args.test and not args.platforms:
        platforms = ["youtube"]
    needed = {"youtube": ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"],
              "instagram": ["IG_ACCESS_TOKEN"]}
    if not args.dry_run:
        missing = [p for p in platforms if not all(os.environ.get(k) for k in needed.get(p, []))]
        for p in missing:
            print(f"{p} overgeslagen: de sleutels staan nog niet in GitHub.")
        platforms = [p for p in platforms if p not in missing]
        if not platforms:
            print("Nog geen enkel platform gekoppeld, er wordt niets gepost.")
            write_output("posted", "0")
            write_output("failed", "0")
            return 0

    os.makedirs(OUT, exist_ok=True)
    rng = random.Random()
    results = []
    errors = []
    stamp = now.strftime("%Y%m%d-%H%M")
    for camp, platform in [(c, p) for c in campaigns for p in platforms]:
        mod = CAMPAIGNS[camp["id"]]
        media_dir = os.path.join(MEDIA, camp["id"])
        out_path = os.path.join(OUT, f"{stamp}-{camp['id']}-{platform}.mp4")
        queued = _queued(camp["id"], slot_of.get(camp["id"]), platform)
        if queued:
            shutil.copy(queued, out_path)
            meta = json.load(open(queued[:-4] + ".json", encoding="utf-8"))
            print(f"Klaargezette clip gebruikt: {queued} (hook: {meta['hook']})")
        else:
            mod.download_media(camp, media_dir)
            meta = mod.make_clip(camp, media_dir, out_path, state, rng, now.month)
            print(f"Clip gemaakt: {out_path} ({meta['duration']} s, hook: {meta['hook']})")
        if args.dry_run:
            results.append((camp, platform, "(niet gepost, test zonder posten)", out_path))
            continue
        try:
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
            results.append((camp, platform, link, out_path))
        except Exception as e:  # het andere platform moet gewoon doorgaan
            print(f"FOUT bij {platform}: {e}", file=sys.stderr)
            errors.append(f"{platform}: {e}")

    posted_at = dt.datetime.now(tz)
    deadline = posted_at + dt.timedelta(hours=cfg["submit_within_hours"])
    if not args.dry_run:
        with open(LOG, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            for camp, platform, link, path in results:
                w.writerow([posted_at.strftime("%Y-%m-%d %H:%M"), camp["id"], platform, link,
                            deadline.strftime("%H:%M"), os.path.basename(path)])
        for camp_id, key in slot_of.items():
            if any(c["id"] == camp_id for c, *_ in results):
                state.setdefault("done_slots", []).append(key)
        state["done_slots"] = state.get("done_slots", [])[-120:]
    save(STATE, state)

    lines = []
    if results and not args.dry_run:
        lines.append(f"Nieuwe clip(s) gepost. Indienen vóór {deadline:%H:%M} op cliparmy.nl "
                     "(Campagnes > campagne openen > Submit Video).\n")
        for camp, platform, link, _ in results:
            lines.append(f"- {camp['name']} – {platform}: {link}")
    if errors:
        lines.append("\n**Mislukt:**")
        lines += [f"- {e}" for e in errors]
    with open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    write_output("posted", str(len(results) if not args.dry_run else 0))
    write_output("deadline", deadline.strftime("%H:%M"))
    write_output("deadline_ts", str(int(deadline.timestamp())))
    write_output("links", " ; ".join(f"{c['name']} ({p}): {l}" for c, p, l, _ in results)
                 if not args.dry_run else "")
    write_output("failed", str(len(errors)))
    return 1 if errors and not results else 0


if __name__ == "__main__":
    sys.exit(main())
