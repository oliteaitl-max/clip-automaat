"""Campagne Moco Museum Amsterdam (winter 2026).

Regels uit de briefing (december 2026), samengevat:
- Alleen beelden uit de drie aangeleverde Drive-mappen.
- Alle tekst Nederlands, in beeld en in de caption.
- Tag @mocomuseum, #ad en vermelding van de adverteerder.
- Regel in de beschrijving: DEC20-kortingscode (alleen december).
- Geen AI-beelden, geen eigen watermerk, minimaal 10 seconden, eigen edit.
- Geen prijzen, openingstijden of tentoonstellingen noemen die niet in de briefing staan.
- Geen verzonnen ervaringsclaims (Clip Army-voorwaarden 7.3).
"""
import os
import random
import glob

import gdown

from . import render

VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm")

# Eigen titelvarianten (de briefing vraagt om niet letterlijk over te nemen).
HOOKS = [
    "Dit museum voelt niet als een museum",
    "Weekend in Amsterdam? Zet dit op je lijst",
    "POV: je vindt het meest fotogenieke museum van Amsterdam",
    "Neem je date hier mee naartoe",
    "Museum, maar dan helemaal anders",
    "Kunst die je niet alleen bekijkt maar beleeft",
    "Nog geen plan voor de feestdagen?",
    "Dit moet je een keer in het echt zien",
    "Tip voor je volgende dagje Amsterdam",
    "Saaie musea? Deze niet",
    "Zo kan een museum er dus ook uitzien",
    "Hier ga je met je ouders naartoe",
    "Regen in Amsterdam? Dit is je plan",
    "Wacht tot je deze zalen ziet",
    "Sla dit op voor je volgende dagje uit",
    "Hier loop je niet zomaar langs de kunst",
    "Het uitje voor als je vrienden alles al gezien hebben",
    "Kerstvakantie in Amsterdam? Hier heen",
    "Moderne kunst midden in Amsterdam",
]

CAPTION_LINES = [
    "Voor als je in Amsterdam eens iets anders wilt doen.",
    "Een museum waar je doorheen loopt in plaats van langs.",
    "Tip voor een date, een dagje met vrienden of met je familie.",
    "Moderne en hedendaagse kunst, midden in Amsterdam.",
    "Zet hem op je lijst voor de feestdagen.",
    "Kunst die je beleeft, niet alleen bekijkt.",
]

DEC_LINE = ("Gebruik code DEC20 voor 20% korting op je ticket via mocomuseum.com. "
            "Alleen geldig in december.")


def download_media(cfg, media_dir):
    """Download de Drive-mappen (alleen als ze nog niet in de cache staan)."""
    os.makedirs(media_dir, exist_ok=True)
    for folder_id in cfg["drive_folders"]:
        marker = os.path.join(media_dir, f".done_{folder_id}")
        if os.path.exists(marker):
            continue
        # Met een slash aan het eind maakt gdown een submap met de Drive-mapnaam.
        try:
            gdown.download_folder(id=folder_id, output=media_dir + os.sep, quiet=False)
            open(marker, "w").close()
        except Exception as e:  # een los bestand dat faalt mag de run niet stoppen
            print(f"Let op: niet alles uit map {folder_id} gedownload ({e}). "
                  "Volgende run probeert het opnieuw.")


def list_videos(media_dir):
    files = []
    for path in glob.glob(os.path.join(media_dir, "**", "*"), recursive=True):
        if path.lower().endswith(VIDEO_EXT) and os.path.isfile(path):
            files.append(path)
    return sorted(files)


def _is_moco(path):
    return "moco" in path.lower()


def _least_used(items, uses, k, rng):
    rng.shuffle(items)
    items.sort(key=lambda x: uses.get(x, 0))
    return items[:k]


def make_clip(cfg, media_dir, out_path, state, rng, month):
    videos = list_videos(media_dir)
    if not videos:
        raise RuntimeError("Geen Moco-video's gevonden in de Drive-mappen")
    shot_uses = state.setdefault("shot_uses", {})
    hook_uses = state.setdefault("hook_uses", {})

    moco = [v for v in videos if _is_moco(v)]
    other = [v for v in videos if not _is_moco(v)]
    if not moco:  # mapnamen onbekend: dan alles als Moco-beeld behandelen
        moco, other = videos, []

    n_shots = rng.randint(4, 6)
    picks = []
    if other and rng.random() < 0.6:
        picks += _least_used(list(other), shot_uses, 1, rng)
    picks += _least_used(list(moco), shot_uses, n_shots - len(picks), rng)

    shots = []
    for path in picks:
        dur_file, _ = render.probe(path)
        seg = round(rng.uniform(2.2, 3.4), 2)
        if dur_file <= 0.5:
            continue
        seg = min(seg, max(1.0, dur_file - 0.2))
        start = rng.uniform(0, max(0.0, dur_file - seg - 0.1))
        shots.append((path, start, seg))
    total = sum(s[2] for s in shots)
    while total < 11 and shots:  # minimaal 10 seconden, met marge
        path = _least_used(list(moco), shot_uses, 1, rng)[0]
        dur_file, _ = render.probe(path)
        seg = min(3.0, max(1.0, dur_file - 0.2))
        shots.append((path, rng.uniform(0, max(0.0, dur_file - seg - 0.1)), seg))
        total += seg

    hook = _least_used(list(HOOKS), hook_uses, 1, rng)[0]
    last_start = total - shots[-1][2]
    render.render(shots, out_path, hook, "Moco Museum Amsterdam", last_start)

    for path, _, _ in shots:
        key = os.path.basename(path)
        shot_uses[key] = shot_uses.get(key, 0) + 1
    hook_uses[hook] = hook_uses.get(hook, 0) + 1

    lines = [rng.choice(CAPTION_LINES), "", "Moco Museum, Amsterdam"]
    if month == 12:
        lines.append(DEC_LINE)
    lines += ["", "#ad | betaalde samenwerking met @mocomuseum",
              "#amsterdam #mocomuseum #museum #dagjeuit"]
    caption = "\n".join(lines)
    title = f"{hook} #shorts"[:100]
    return {"hook": hook, "title": title, "caption": caption, "duration": round(total, 1)}
