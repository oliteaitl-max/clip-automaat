"""Campagne SBMG in Ziggo Dome.

Regels uit de briefing (december 2026), samengevat:
- Verplicht: FOMO, tag @sbmoneygang op Instagram, #sbmg #ad in de caption.
- Niet: verkeerde datum (shows op 5 en 16 december 2026), memes, eigen content,
  beelden van internet of derden, alcohol in beeld, eigen voice-over,
  ANDERE MUZIEK onder de clip, watermerken.
- Wel: eigen teksten op de live beelden, compilaties van gastartiesten,
  momenten of nummers.

Werkwijze:
- Alleen momenten die met de hand zijn vrijgegeven in campaigns/sbmg_scenes.json
  (gecontroleerd op alcohol in beeld).
- Elke clip is één doorlopend live-moment MET HET ORIGINELE GELUID, zodat er nooit
  andere muziek onder komt. Hooguit een zoom-punch op de beat, geen knippen in de audio.
- Teksten noemen nooit een datum, zodat er geen verkeerde datum in kan staan.
"""
import json
import os
import subprocess
import tempfile

from . import render
from .inventory import download_source

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENES = os.path.join(ROOT, "campaigns", "sbmg_scenes.json")
FPS = 30
W, H = 1080, 1920

# FOMO-hooks: de kijker moet voelen dat hij iets gemist heeft.
HOOKS = [
    "Als je hier niet bij was, heb je echt iets gemist",
    "Hier had jij moeten staan",
    "POV: je staat in een uitverkochte Ziggo Dome",
    "Uitverkocht. En dit is waarom.",
    "Zo klinkt een uitverkochte Ziggo Dome",
    "SBMG zet de Ziggo Dome op z'n kop",
    "Niet bij SBMG geweest? Kijk dan maar",
    "Dit moment vergeten ze nooit meer",
    "Wacht tot de hele zaal meezingt",
    "Ik krijg hier nog steeds kippenvel van",
]

CAPTION_LINES = [
    "SBMG in de Ziggo Dome was echt niet normaal.",
    "Een uitverkochte Ziggo Dome die elk woord meezingt.",
    "Wie was erbij? Dit vergeet je nooit meer.",
    "Zo lang gewacht om dit live te zien, en het was het waard.",
    "Niet geweest? Dan weet je nu wat je gemist hebt.",
]


def download_media(cfg, media_dir):
    data = json.load(open(SCENES, encoding="utf-8"))
    missing = [s["file"] for s in data["scenes"]
               if not os.path.exists(os.path.join(media_dir, s["file"]))]
    if missing:
        print("Ontbrekende beelden, Drive ophalen:", sorted(set(missing)))
        download_source(cfg, media_dir)


SONG_HOOKS = [
    "{t} live in een uitverkochte Ziggo Dome",
    "Zo klonk {t} in de Ziggo Dome",
    "De hele Ziggo Dome op {t}",
    "Als je {t} hier niet live hebt gehoord...",
]
GUEST_HOOKS = [
    "{g} komt als verrassing op in de Ziggo Dome",
    "Niemand had {g} verwacht",
]


def _pick_hook(state, rng, scene):
    pool = list(HOOKS)
    if scene.get("guest"):
        pool += [h.format(g=scene["guest"]) for h in GUEST_HOOKS] * 2
    elif scene.get("title"):
        pool += [h.format(t=scene["title"]) for h in SONG_HOOKS] * 2
    hooks = state.setdefault("sbmg_hook_uses", {})
    hook = sorted(pool, key=lambda h: (hooks.get(h, 0), rng.random()))[0]
    hooks[hook] = hooks.get(hook, 0) + 1
    return hook


def make_clip(cfg, media_dir, out_path, state, rng, month):
    data = json.load(open(SCENES, encoding="utf-8"))
    scenes = [s for s in data["scenes"] if s.get("ok", True)
              and os.path.exists(os.path.join(media_dir, s["file"]))]
    if not scenes:
        raise RuntimeError("Nog geen vrijgegeven SBMG-momenten")
    uses = state.setdefault("sbmg_scene_uses", {})
    order = sorted(scenes, key=lambda s: (uses.get(s["id"], 0), -(s["end"] - s["start"]),
                                          rng.random()))
    # Eén lang moment, of een compilatie van korte momenten (elk met eigen live-geluid).
    target = rng.uniform(22, 30)  # korter = vaker helemaal bekeken
    picks, total, files = [], 0.0, set()
    for sc in order:
        if sc["file"] in files:
            continue
        span = sc["end"] - sc["start"]
        take = min(span, target - total)
        if take < 6 and picks:
            continue
        start = sc["start"] + rng.uniform(0, max(0.0, span - take)) if not picks else sc["start"]
        if not picks and span > take:
            # bij het eerste moment liever het einde (daar zit meestal de climax)
            start = sc["end"] - take
        picks.append((sc, start, take))
        files.add(sc["file"])
        total += take
        if total >= 20 or len(picks) == 3:
            break
    for sc, _, _ in picks:
        uses[sc["id"]] = uses.get(sc["id"], 0) + 1
    length = total
    hook = _pick_hook(state, rng, picks[0][0])

    fit = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
           f"fps={FPS},setsar=1,format=yuv420p")
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for n, (sc, start, take) in enumerate(picks):
            part = os.path.join(tmp, f"p{n}.mp4")
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.3f}",
                "-i", os.path.join(media_dir, sc["file"]), "-t", f"{take:.3f}",
                "-vf", (render.HDR_TO_SDR if render.is_hdr(os.path.join(media_dir, sc["file"]))
                        else "") + fit, *render.SDR_TAGS, "-af", "aresample=48000,afade=t=in:d=0.15,"
                                   f"afade=t=out:st={max(0, take - 0.25):.2f}:d=0.25",
                "-ac", "2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                "-c:a", "aac", "-b:a", "192k", part], check=True)
            parts.append(part)
        texts = render._drawtext_lines(hook, tmp, "hook", int(H * 0.14), 76,
                                       enable=None, wrap=20)  # hele clip zichtbaar
        texts += render._drawtext_lines("SBMG IN ZIGGO DOME", tmp, "end", int(H * 0.80), 64,
                                        enable=f"gte(t,{length - 2.5:.2f})", wrap=30)
        ins = sum([["-i", p] for p in parts], [])
        cat = "".join(f"[{k}:v][{k}:a]" for k in range(len(parts)))
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", *ins, "-filter_complex",
            f"{cat}concat=n={len(parts)}:v=1:a=1[cv][ca];[cv]{','.join(texts)}[v];"
            f"[ca]afade=t=out:st={length - 0.8:.2f}:d=0.8,loudnorm=I=-12:TP=-1.0:LRA=9[a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M",
            "-bufsize", "24M", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart",
            *render.SDR_TAGS, out_path], check=True)

    caption = "\n".join([
        rng.choice(CAPTION_LINES), "",
        "SBMG in Ziggo Dome",
        "Betaalde samenwerking met @sbmoneygang",
        "#sbmg #ad #ziggodome",
    ])
    song = picks[0][0].get("title")
    title = (f"SBMG - {song} LIVE in de Ziggo Dome 🔥 #sbmg #shorts" if song and rng.random() < 0.6
             else f"{hook} 🔥 SBMG Ziggo Dome #shorts")[:100]
    return {"hook": hook, "title": title, "caption": caption, "duration": round(length, 1),
            "tags": ["sbmg", "ziggodome", "sbmoneygang"]}
