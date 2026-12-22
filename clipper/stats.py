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
    headers = {"Accept-Language": "en-US,en;q=0.9",
               "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                             "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
    cookies = {"CONSENT": "YES+1", "SOCS": "CAI"}
    for page in (f"https://www.youtube.com/shorts/{vid}", f"https://www.youtube.com/watch?v={vid}"):
        try:
            r = requests.get(page, timeout=30, headers=headers, cookies=cookies)
        except requests.RequestException as e:
            print("fout", page, e)
            continue
        m = (re.search(r'"viewCount":"(\d+)"', r.text)
             or re.search(r'"viewCount":\{"simpleText":"([\d,.]+)', r.text)
             or re.search(r'itemprop="interactionCount" content="(\d+)"', r.text))
        if m:
            return int(re.sub(r"\D", "", m.group(1)))
        t = re.search(r"<title>(.*?)</title>", r.text, re.S)
        print("geen views op", page, r.status_code, r.url[:80], (t.group(1)[:60] if t else ""))
    return None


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
