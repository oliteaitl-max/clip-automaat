"""Bouwt campaigns/sbmg_scenes.json uit de inventaris en de drank-controle.

- Stukken met fles/glas/beker in beeld (plus 2 s marge) vallen weg.
- Video's met mensen die niet bij de campagne horen worden overgeslagen.
- Lange intro's met alleen licht worden overgeslagen waar bekend.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INV = os.path.join(ROOT, "inventory", "sbmg")

SKIP = {"4x Duurder - Monica Geuze stukje.mp4"}   # influencer niet van de campagne
START_FROM = {"Caribbean met intro... Put them lighters up.mp4": 88}
TITLES = {  # (deel van de) bestandsnaam -> nummer/moment voor de tekst
    "4x duurder": "4x Duurder", "4x Duurder": "4x Duurder", "Caribbean": "Caribbean",
    "Bad Gyal": "Bad Gyal", "Cartier": "Cartier", "Drop Top": "Drop Top",
    "Dom Doen": "Dom Doen", "Dommejongens": "Dommejongens", "Deim": "Deim Van Je",
    "Come online": "Come Online", "Come Online": "Come Online", "Ewa Ewa": "Ewa Ewa",
    "Give Dem": "Give Dem", "Maandag tot Maandag": "Maandag tot Maandag",
    "Flex op me Ex": "Flex op me Ex", "Mucho Dinero": "Mucho Dinero",
    "BYEBYE": "BYEBYE", "Mandela": "Mandela", "Schatje Wie Ben Jij": "Schatje Wie Ben Jij",
    "Doe je dans": "Doe je dans", "2027 show reveal": "de aankondiging voor 2027",
    "4 donnies": "4 Donnies",
}
GUESTS = {"Chivv": "Chivv", "D-Double": "D-Double", "Dopebwoy": "Dopebwoy",
          "Equalz": "Equalz", "Alaka": "Alaka"}
MIN_LEN = 8.0
MARGIN = 2.0


def main():
    lst = json.load(open(os.path.join(INV, "lijst.json"), encoding="utf-8"))
    drank = json.load(open(os.path.join(INV, "drank.json"), encoding="utf-8"))
    scenes = []
    for item in lst:
        f = item["bestand"]
        if f in SKIP or not item["audio"]:
            continue
        start, end = START_FROM.get(f, 0.3), item["duur_s"] - 0.3
        segs = [(start, end)]
        for t in drank.get(f, []):
            x0, x1 = t - MARGIN, t + MARGIN
            nxt = []
            for s, e in segs:
                if x1 <= s or x0 >= e:
                    nxt.append((s, e))
                else:
                    if x0 > s:
                        nxt.append((s, x0))
                    if x1 < e:
                        nxt.append((x1, e))
            segs = nxt
        title = next((v for k, v in TITLES.items() if k in f), None)
        guest = next((v for k, v in GUESTS.items() if k in f), None)
        for n, (s, e) in enumerate(segs):
            if e - s >= MIN_LEN:
                scenes.append({"id": f"{os.path.splitext(f)[0]}#{n}", "file": f,
                               "start": round(s, 1), "end": round(e, 1),
                               "title": title, "guest": guest, "ok": True})
    json.dump({"scenes": scenes}, open(os.path.join(ROOT, "campaigns", "sbmg_scenes.json"), "w",
                                       encoding="utf-8"), indent=1, ensure_ascii=False)
    tot = sum(s["end"] - s["start"] for s in scenes)
    print(f"{len(scenes)} stukken, {tot / 60:.1f} minuten vrijgegeven")


if __name__ == "__main__":
    main()
