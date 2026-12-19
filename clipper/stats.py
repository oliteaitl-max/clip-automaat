"""Views per geposte YouTube-video uitlezen (openbare pagina, geen sleutel nodig).
Schrijft log/stats.csv en drukt een overzicht per hook af."""
import csv
import json
import os
import re
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def views(url):
    vid = url.rstrip("/").split("/")[-1]
    r = requests.get(f"https://www.youtube.com/shorts/{vid}", timeout=30,
                     headers={"Accept-Language": "en", "User-Agent": "Mozilla/5.0"},
                     cookies={"CONSENT": "YES+1"})
    m = re.search(r'"viewCount":"(\d+)"', r.text) or re.search(r'"viewCount":\{"simpleText":"([\d,.]+)', r.text)
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def main():
    rows = list(csv.reader(open(os.path.join(ROOT, "log", "posts.csv"), encoding="utf-8")))
    out = []
    for row in rows:
        if len(row) < 4 or "youtube.com" not in row[3]:
            continue
        v = views(row[3])
        out.append([row[0], row[1], row[3], v, row[5] if len(row) > 5 else ""])
        print(row[0], row[1], v, row[3])
        time.sleep(1)
    with open(os.path.join(ROOT, "log", "stats.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["gepost", "campagne", "link", "views", "bestand"])
        w.writerows(out)


if __name__ == "__main__":
    main()
