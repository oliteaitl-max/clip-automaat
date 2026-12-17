"""Snelle controle (alleen standaard-Python): is er nu een tijdslot dat nog gepost moet worden?
Zo hoeft de zware post-job alleen te starten als het echt nodig is."""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
    try:
        state = json.load(open(os.path.join(ROOT, "state", "state.json"), encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    now = dt.datetime.now(ZoneInfo(cfg["timezone"]))
    before, after = cfg["slot_window_minutes"]["before"], cfg["slot_window_minutes"]["after"]
    due = []
    wait = None
    if not cfg.get("paused"):
        for c in cfg["campaigns"]:
            if not c.get("enabled"):
                continue
            if c.get("start") and now.date() < dt.date.fromisoformat(c["start"]):
                continue
            if c.get("end") and now.date() > dt.date.fromisoformat(c["end"]):
                continue
            for s in c.get("slots") or cfg["slots"]:
                h, m = map(int, s.split(":"))
                slot = now.replace(hour=h, minute=m, second=0, microsecond=0)
                if -before <= (now - slot).total_seconds() / 60 <= after:
                    key = f"{c['id']} {slot:%Y-%m-%d %H:%M}"
                    if key not in state.get("done_slots", []):
                        due.append(key)
                        w = max(0, int((slot - now).total_seconds()))
                        wait = w if wait is None else min(wait, w)
    print("Te posten:", due or "niets")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as fh:
            fh.write(f"due={'true' if due else 'false'}\n")
            fh.write(f"wait={wait or 0}\n")


if __name__ == "__main__":
    main()
