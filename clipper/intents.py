"""Campagne Intents Festival 2026.

Regels uit de briefing (december 2026), samengevat:
- 30 seconden tot 3 minuten. Alleen Hardstyle, Raw of Uptempo.
- Alleen materiaal van Intents 2026 (Dropbox of 2026-sets van het YouTube-kanaal).
- Geen alcohol in beeld, geen memes, geen AI-beelden of AI-stemmen, geen watermerk.
- Tag @intentsfestival, en #intentsfestival #ad in de caption.
- Andere muziek, ondertiteling, zooms en geluidseffecten mogen.

Werkwijze:
- Alleen scènes die met de hand zijn vrijgegeven in campaigns/intents_scenes.json
  (gecontroleerd op alcohol in beeld en op andere festivals).
- Muziek: een energiek stuk van 35-45 seconden uit een vrijgegeven audiobron,
  met een drop erin. De beelden wisselen precies op de beat.
"""
import json
import os
import random
import subprocess
import tempfile

import numpy as np

from . import render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENES = os.path.join(ROOT, "campaigns", "intents_scenes.json")
FPS = 30
W, H = 1080, 1920

HOOKS = [
    "Zet je volume aan",
    "Dit was Intents 2026",
    "POV: de drop op Intents",
    "Wacht op de pyro",
    "Dit gevoel valt niet uit te leggen",
    "Intents 2026 in één minuut",
    "Wie was erbij dit jaar?",
    "Dit moet je één keer meemaken",
    "Tag degene met wie je gaat",
    "Hier krijg je kippenvel van",
    "Mainstage Intents 2026",
    "Als de bass erin komt",
]

CAPTION_LINES = [
    "Dit was Intents Festival 2026.",
    "Volume omhoog en terugdenken aan Intents 2026.",
    "Wie gaat er volgend jaar mee?",
    "Hardstyle, vuurwerk en duizenden mensen tegelijk.",
    "Eén keer meemaken en je snapt het.",
]


def download_media(cfg, media_dir):
    """De omgezette beelden komen uit de cache van de inventaris-run.
    Alleen als een vrijgegeven bestand ontbreekt, wordt de Dropbox opnieuw opgehaald."""
    data = json.load(open(SCENES, encoding="utf-8"))
    files = ({s["file"] for s in data["scenes"]} | {a["file"] for a in data["audio"]}
             | {c["file"] for c in data.get("clips", [])})
    missing = [f for f in files if not os.path.exists(os.path.join(media_dir, f))]
    if missing:
        print("Ontbrekende beelden, Dropbox ophalen:", missing)
        from .inventory import download_dropbox
        download_dropbox(cfg["dropbox"], media_dir)


def _load_audio(path, start, dur, sr=22050):
    out = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", path,
         "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32), sr


def pick_music(sources, rng, state, length):
    """Kies een stuk muziek met veel energie en een duidelijke stijging (drop)."""
    import librosa

    used = state.setdefault("intents_audio_used", [])
    best = None
    for src in sources:
        y, sr = _load_audio(src["path"], src["start"], src["end"] - src["start"])
        if len(y) < sr * length:
            continue
        tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time", start_bpm=150)
        rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=512)[0]
        times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=512)
        for b in beats[::8]:  # kandidaat-starts, om de 8 tellen
            if b + length > times[-1]:
                break
            key = f"{src['path']}@{int(src['start'] + b)}"
            if key in used:
                continue
            win = (times >= b) & (times < b + length)
            first = (times >= b) & (times < b + 5)
            mean = rms[win].mean()
            lift = rms[win].max() - rms[first].mean()  # opbouw naar een drop
            score = mean + 0.5 * lift + rng.random() * 0.01
            if best is None or score > best[0]:
                best = (score, src, b, key, beats)
    if best is None:
        raise RuntimeError("Geen geschikt muziekfragment gevonden")
    _, src, b, key, beats = best
    used.append(key)
    state["intents_audio_used"] = used[-300:]
    cut_times = [t - b for t in beats if b <= t <= b + length]
    return src["path"], src["start"] + b, cut_times


def _cut_points(beat_times, length):
    """Wissel om de 4 tellen, in de tweede helft (na de opbouw) om de 2 tellen."""
    pts = [0.0]
    i = 0
    while i < len(beat_times):
        t = beat_times[i]
        step = 4 if t < length * 0.4 else 2
        if t - pts[-1] >= 0.45:
            pts.append(t)
        i += step
    if length - pts[-1] < 0.6:
        pts.pop()
    pts.append(length)
    return pts


AFTER_HOOKS = [
    "Dit was Intents 2026",
    "Zo voelde Intents 2026",
    "Wie stond hier ook?",
    "Tag degene met wie je gaat",
    "Hier krijg je kippenvel van",
    "Dit moet je één keer meemaken",
    "POV: je eerste keer Intents",
    "Al heimwee naar Intents?",
    "Wie gaat er volgend jaar mee?",
    "Het beste weekend van het jaar",
]


def make_aftermovie_clip(data, media_dir, out_path, state, rng):
    """Doorlopend stuk uit de officiële aftermovie/recaps, met de eigen hardstyle-soundtrack."""
    length = rng.uniform(31, 35)
    clips = [c for c in data.get("clips", []) if c.get("ok", True)
             and c["end"] - c["start"] >= length and os.path.exists(os.path.join(media_dir, c["file"]))]
    if not clips:
        return None
    uses = state.setdefault("intents_clip_uses", {})
    # Startpunten om de 4 s; het minst gebruikte stuk eerst.
    cands = []
    for c in clips:
        t = c["start"]
        while t + length <= c["end"]:
            key = f"{c['file']}@{int(t)}"
            cands.append((uses.get(key, 0), rng.random(), c, t, key))
            t += 4
    _, _, c, start, key = min(cands)
    uses[key] = uses.get(key, 0) + 1
    hooks = state.setdefault("hook_uses", {})
    hook = sorted(AFTER_HOOKS, key=lambda h: (hooks.get(h, 0), rng.random()))[0]
    hooks[hook] = hooks.get(hook, 0) + 1
    with tempfile.TemporaryDirectory() as tmp:
        texts = render._drawtext_lines(hook, tmp, "hook", int(H * 0.13), 80, enable=None)
        texts += render._drawtext_lines("INTENTS FESTIVAL 2026", tmp, "end", int(H * 0.82), 60,
                                        enable=f"gte(t,{length - 2.5:.2f})", wrap=30)
        src = os.path.join(media_dir, c["file"])
        pre = render.HDR_TO_SDR if render.is_hdr(src) else ""
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", src,
            "-t", f"{length:.3f}", "-vf",
            pre + f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                  f"fps={FPS},setsar=1,format=yuv420p," + ",".join(texts),
            "-af", f"afade=t=out:st={length - 0.6:.2f}:d=0.6,loudnorm=I=-11:TP=-1.0:LRA=7",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M",
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
            "-movflags", "+faststart", *render.SDR_TAGS, out_path], check=True)
    return hook, length


def make_clip(cfg, media_dir, out_path, state, rng, month):
    data = json.load(open(SCENES, encoding="utf-8"))
    # Afwisselen: meestal aftermovie/recap (mensen, daglicht, emotie), soms de endshow-edit.
    style = cfg.get("style", "v2")
    if style == "v2" and rng.random() < 0.65:
        hook, length = make_drop_clip(data, media_dir, out_path, state, rng)
        return _meta(hook, length, rng)
    # Stijl 1 (zoals 20 dec, ~1.000 views per video): 70% aftermovie, anders endshow-edit.
    if data.get("clips") and (style == "v2" or rng.random() < 0.7):
        res = make_aftermovie_clip(data, media_dir, out_path, state, rng)
        if res:
            hook, length = res
            return _meta(hook, length, rng)
    scenes = [s for s in data["scenes"] if s.get("ok", True)]
    sources = [dict(a, path=os.path.join(media_dir, a["file"])) for a in data["audio"]]
    length = rng.uniform(31, 35)  # minimaal 30 s (campagne-eis), kort = meer kijkduur

    audio_path, audio_start, beats = pick_music(sources, rng, state, length)
    pts = _cut_points(beats, length)
    uses = state.setdefault("intents_scene_uses", {})

    # Eerste shot: het meest spectaculaire (pyro/podium), daarna afwisselen.
    hero = [s for s in scenes if s.get("tag") == "pyro"] or scenes
    order = []
    last_file = None
    for n in range(len(pts) - 1):
        pool = hero if n == 0 else scenes
        cands = sorted(pool, key=lambda s: (uses.get(s["id"], 0), rng.random()))
        pick = next((s for s in cands if s["file"] != last_file), cands[0])
        order.append(pick)
        uses[pick["id"]] = uses.get(pick["id"], 0) + 1
        last_file = pick["file"]

    hook = sorted(HOOKS, key=lambda h: (state.setdefault("hook_uses", {}).get(h, 0), rng.random()))[0]
    state["hook_uses"][hook] = state["hook_uses"].get(hook, 0) + 1

    with tempfile.TemporaryDirectory() as tmp:
        segs = []
        for n, scene in enumerate(order):
            f0, f1 = round(pts[n] * FPS), round(pts[n + 1] * FPS)
            frames = max(1, f1 - f0)
            dur = frames / FPS
            span = scene["end"] - scene["start"]
            start = scene["start"] + rng.uniform(0, max(0.0, span - dur))
            punch = n > 0 and pts[n] >= length * 0.4 and rng.random() < 0.35
            zoom = "scale=iw*1.12:ih*1.12,crop=" + f"{W}:{H}," if punch else ""
            seg = os.path.join(tmp, f"s{n:03d}.mp4")
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.3f}",
                "-i", os.path.join(media_dir, scene["file"]),
                "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                       f"{zoom}fps={FPS},setsar=1,format=yuv420p",
                "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "16", seg], check=True)
            segs.append(seg)
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w") as fh:
            fh.writelines(f"file '{s}'\n" for s in segs)
        joined = os.path.join(tmp, "joined.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", lst, "-c", "copy", joined], check=True)

        texts = render._drawtext_lines(hook, tmp, "hook", int(H * 0.15), 80,
                                       enable=None)  # hele clip zichtbaar
        texts += render._drawtext_lines("INTENTS FESTIVAL 2026", tmp, "end", int(H * 0.80), 64,
                                        enable=f"gte(t,{length - 2.5:.2f})", wrap=30)
        vf = ",".join(texts)
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", "-i", joined,
            "-ss", f"{audio_start:.3f}", "-t", f"{length:.3f}", "-i", audio_path,
            "-filter_complex",
            f"[0:v]{vf}[v];[1:a]afade=t=in:d=0.05,afade=t=out:st={length - 0.6:.2f}:d=0.6,"
            f"loudnorm=I=-11:TP=-1.0:LRA=7[a]",
            "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart",
            *render.SDR_TAGS, out_path], check=True)

    return _meta(hook, length, rng)


# ---------------------------------------------------------------------------
# Stijl 2: "drop eerst" — gemaakt om mensen in de eerste seconde vast te houden.
# ---------------------------------------------------------------------------
DROP_HOOKS = [
    "Hardste drop van Intents 2026?",
    "Zet je volume op 100",
    "Dit moment vergeet niemand",
    "Hier ging heel Intents los",
    "Kippenvel garantie",
    "POV: je staat vooraan bij de endshow",
    "Dit is waarom Intents uitverkocht is",
    "Geen enkel festival doet dit na",
    "Tag iemand die dit moet zien",
    "Zo eindigt Intents 2026",
]
MID_TEXTS = ["Kijk naar die vlammen", "En dit is nog niet eens het einde", "Hoe hard is dit?",
             "Luister naar die bass", "Dit is de mainstage"]
CTA_TEXTS = ["Was jij erbij? Laat het weten", "Wie gaat er volgend jaar mee?",
             "Tag je festivalmaatje", "Welke act was jouw favoriet?"]


def find_drops(path, start, end, sr=22050):
    """Tijden (s, binnen het bestand) waarop de energie plotseling hard omhoog gaat: drops."""
    y, sr = _load_audio(path, start, end - start, sr)
    hop = 512
    rms = np.sqrt(np.convolve(y ** 2, np.ones(hop) / hop, mode="same"))[::hop]
    fps = sr / hop
    k = np.ones(int(fps * 0.25)) / int(fps * 0.25)
    rms = np.convolve(rms, k, mode="same")
    after, before = int(fps * 2), int(fps * 3)
    out = []
    for i in range(before, len(rms) - int(fps * 8), int(fps * 0.25)):
        a, b = rms[i:i + after].mean(), rms[i - before:i].mean()
        loud = rms[i:i + int(fps * 8)].mean()
        out.append((a / (b + 1e-4), loud, start + i / fps))
    if not out:
        return []
    loud_ref = np.percentile([o[1] for o in out], 60)
    cands = sorted([o for o in out if o[1] >= loud_ref and o[0] >= 1.5], reverse=True)
    picked = []
    for score, loud, t in cands:
        if all(abs(t - p) > 20 for p in picked):
            picked.append(t)
    return picked


def make_drop_clip(data, media_dir, out_path, state, rng):
    import librosa
    length = rng.uniform(31, 33)
    src = data["audio"][0]
    path = os.path.join(media_dir, src["file"])
    drops = state.get("intents_drops")
    if not drops:
        drops = find_drops(path, src["start"], src["end"])
        state["intents_drops"] = drops
    used = state.setdefault("intents_drop_uses", {})
    drop = min(drops, key=lambda t: (used.get(str(int(t)), 0), rng.random()))
    used[str(int(drop))] = used.get(str(int(drop)), 0) + 1
    a_start = max(0.0, drop - 0.12)
    y, sr = _load_audio(path, a_start, length)
    _, beats = librosa.beat.beat_track(y=y, sr=sr, units="time", start_bpm=150)
    # Knippen om de 2 tellen (energie hoog vanaf de eerste seconde).
    pts = [0.0]
    for t in beats[2::2]:
        if t - pts[-1] >= 0.45 and length - t > 0.5:
            pts.append(float(t))
    pts.append(length)

    scenes = [s for s in data["scenes"] if s.get("ok", True)]
    uses = state.setdefault("intents_scene_uses", {})
    hero = [s for s in scenes if s.get("tag") == "pyro"] or scenes
    order, last_file = [], None
    for n in range(len(pts) - 1):
        pool = hero if n == 0 or rng.random() < 0.35 else scenes
        cands = sorted(pool, key=lambda s: (uses.get(s["id"], 0), rng.random()))
        pick = next((s for s in cands if s["file"] != last_file), cands[0])
        order.append(pick)
        uses[pick["id"]] = uses.get(pick["id"], 0) + 1
        last_file = pick["file"]

    hooks = state.setdefault("hook_uses", {})
    hook = sorted(DROP_HOOKS, key=lambda h: (hooks.get(h, 0), rng.random()))[0]
    hooks[hook] = hooks.get(hook, 0) + 1
    mid, cta = rng.choice(MID_TEXTS), rng.choice(CTA_TEXTS)

    with tempfile.TemporaryDirectory() as tmp:
        segs = []
        for n, scene in enumerate(order):
            frames = max(1, round(pts[n + 1] * FPS) - round(pts[n] * FPS))
            dur = frames / FPS
            span = scene["end"] - scene["start"]
            st = scene["start"] + rng.uniform(0, max(0.0, span - dur))
            punch = n == 0 or rng.random() < 0.3
            zoom = f"scale=iw*1.15:ih*1.15,crop={W}:{H}," if punch else ""
            src_v = os.path.join(media_dir, scene["file"])
            pre = render.HDR_TO_SDR if render.is_hdr(src_v) else ""
            seg = os.path.join(tmp, f"s{n:03d}.mp4")
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-y", "-ss", f"{st:.3f}", "-i", src_v,
                "-vf", pre + f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                       f"{zoom}fps={FPS},setsar=1,format=yuv420p",
                "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "16", seg], check=True)
            segs.append(seg)
        lst = os.path.join(tmp, "list.txt")
        open(lst, "w").writelines(f"file '{x}'\n" for x in segs)
        joined = os.path.join(tmp, "joined.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", lst, "-c", "copy", joined], check=True)
        m0 = length * 0.45
        texts = render._drawtext_lines(hook, tmp, "hook", int(H * 0.13), 86, enable=None)
        texts += render._drawtext_lines(mid, tmp, "mid", int(H * 0.45), 72,
                                        enable=f"between(t,{m0:.2f},{m0 + 2.2:.2f})", wrap=20)
        texts += render._drawtext_lines(cta, tmp, "cta", int(H * 0.72), 70,
                                        enable=f"gte(t,{length - 3.5:.2f})", wrap=20)
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-y", "-i", joined,
            "-ss", f"{a_start:.3f}", "-t", f"{length:.3f}", "-i", path,
            "-filter_complex",
            f"[0:v]{','.join(texts)}[v];[1:a]afade=t=out:st={length - 0.15:.2f}:d=0.15,"
            "loudnorm=I=-10:TP=-1.0:LRA=6[a]",
            "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-maxrate", "12M",
            "-bufsize", "24M", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart",
            *render.SDR_TAGS, out_path], check=True)
    return hook, length


def _meta(hook, length, rng):
    caption = "\n".join([
        rng.choice(CAPTION_LINES), "",
        "Intents Festival 2026",
        "#ad | betaalde samenwerking met @intentsfestival",
        "#intentsfestival #hardstyle #festival #intents2026",
    ])
    title = f"{hook} 🔥 Intents Festival 2026 #hardstyle #shorts"[:100]
    return {"hook": hook, "title": title, "caption": caption, "duration": round(length, 1),
            "tags": ["intentsfestival", "hardstyle", "festival", "intents2026"]}
