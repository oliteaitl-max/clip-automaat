"""Clips renderen met ffmpeg: 9:16, 1080x1920, met tekst in beeld."""
import json
import os
import subprocess
import tempfile
import textwrap

W, H = 1080, 1920
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def font_path():
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    raise FileNotFoundError("Geen bruikbaar lettertype gevonden")


def probe(path):
    """Geeft (duur in seconden, heeft_audio) terug."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", path],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    dur = float(data.get("format", {}).get("duration") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return dur, has_audio


def _drawtext_lines(text, tmpdir, prefix, y_start, fontsize, enable=None, wrap=18):
    """Eén drawtext per regel, zodat elke regel gecentreerd staat."""
    filters = []
    lines = textwrap.wrap(text, wrap) or [text]
    line_h = int(fontsize * 1.35)
    for i, line in enumerate(lines):
        tf = os.path.join(tmpdir, f"{prefix}_{i}.txt")
        with open(tf, "w", encoding="utf-8") as fh:
            fh.write(line)
        f = (
            f"drawtext=fontfile='{font_path()}':textfile='{tf}':fontsize={fontsize}:"
            f"fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=18:"
            f"x=(w-text_w)/2:y={y_start + i * line_h}"
        )
        if enable:
            f += f":enable='{enable}'"
        filters.append(f)
    return filters


def render(shots, out_path, top_text, bottom_text=None, bottom_from=None):
    """shots: lijst van (pad, start_seconde, duur). Schrijft een mp4 naar out_path."""
    with tempfile.TemporaryDirectory() as tmp:
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
        parts = []
        idx = 0
        total = 0.0
        for n, (path, start, dur) in enumerate(shots):
            _, has_audio = probe(path)
            cmd += ["-ss", f"{start:.2f}", "-t", f"{dur:.2f}", "-i", path]
            v_in = idx
            idx += 1
            if has_audio:
                a_src = f"[{v_in}:a]"
            else:
                cmd += ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
                a_src = f"[{idx}:a]"
                idx += 1
            parts.append(
                f"[{v_in}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"setsar=1,fps=30,trim=duration={dur:.2f},setpts=PTS-STARTPTS,format=yuv420p[v{n}];"
                f"{a_src}aformat=sample_rates=44100:channel_layouts=stereo,apad,"
                f"atrim=0:{dur:.2f},asetpts=PTS-STARTPTS[a{n}]"
            )
            total += dur
        concat_in = "".join(f"[v{n}][a{n}]" for n in range(len(shots)))
        graph = ";".join(parts) + f";{concat_in}concat=n={len(shots)}:v=1:a=1[vc][ac]"
        texts = _drawtext_lines(top_text, tmp, "top", int(H * 0.14), 74)
        if bottom_text:
            enable = f"gte(t,{bottom_from:.2f})" if bottom_from is not None else None
            texts += _drawtext_lines(bottom_text, tmp, "bot", int(H * 0.78), 56, enable, wrap=26)
        graph += ";[vc]" + ",".join(texts) + "[vo]"
        cmd += [
            "-filter_complex", graph, "-map", "[vo]", "-map", "[ac]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out_path,
        ]
        subprocess.run(cmd, check=True)
    return total


HDR_TO_SDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
              "tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
SDR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def is_hdr(path):
    """iPhone-video's zijn vaak HDR (HLG). Instagram weigert die; dan eerst omzetten naar SDR."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=color_transfer", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return out in ("arib-std-b67", "smpte2084")
