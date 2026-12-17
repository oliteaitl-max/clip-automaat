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


def make_clip(cfg, media_dir, out_path, state, rng, month):
    data = json.load(open(SCENES, encoding="utf-8"))
    scenes = [s for s in data["scenes"] if s.get("ok", True)
              and os.path.exists(os.path.join(media_dir, s["file"]))]
    if not scenes:
        raise RuntimeError("Nog geen vrijgegeven SBMG-momenten")
    uses = state.setdefault("sbmg_scene_uses", {})
    scene = sorted(scenes, key=lambda s: (uses.get(s["id"], 0), rng.random()))[0]
    uses[scene["id"]] = uses.get(scene["id"], 0) + 1

    span = scene["end"] - scene["start"]
    length = min(span, rng.uniform(32, 45))
    start = scene["start"] + rng.uniform(0, max(0.0, span - length))
    src = os.path.join(media_dir, scene["file"])
    dur, _ = render.probe(src)
    length = min(length, dur - start)

    hooks = state.setdefault("sbmg_hook_uses", {})
    hook = sorted(HOOKS, key=lambda h: (hooks.get(h, 0), rng.random()))[0]
    hooks[hook] = hooks.get(hook, 0) + 1

    # Liggend beeld: midden uitsnijden naar 9:16 met een lichte zoom; staand: vullen.
    fit = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
           f"fps={FPS},setsar=1,format=yuv420p")
    with tempfile.TemporaryDirectory() as tmp:
        texts = render._drawtext_lines(hook, tmp, "hook", int(H * 0.14), 76,
                                       enable="lt(t,3.5)", wrap=20)
        texts += render._drawtext_lines("SBMG IN ZIGGO DOME", tmp, "end", int(H * 0.80), 64,
                                        enable=f"gte(t,{length - 2.5:.2f})", wrap=30)
        vf = fit + "," + ",".join(texts)
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", src,
            "-t", f"{length:.3f}", "-vf", vf,
            "-af", f"afade=t=in:d=0.3,afade=t=out:st={length - 0.8:.2f}:d=0.8,"
                   "loudnorm=I=-12:TP=-1.0:LRA=9",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", out_path], check=True)

    caption = "\n".join([
        rng.choice(CAPTION_LINES), "",
        "SBMG in Ziggo Dome",
        "Betaalde samenwerking met @sbmoneygang",
        "#sbmg #ad #ziggodome",
    ])
    title = f"{hook} | SBMG in Ziggo Dome #shorts"[:100]
    return {"hook": hook, "title": title, "caption": caption, "duration": round(length, 1),
            "tags": ["sbmg", "ziggodome", "sbmoneygang"]}
