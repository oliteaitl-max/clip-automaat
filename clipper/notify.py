"""Berichtjes via Telegram (alleen standaard-Python).

Gebruik:
  python -m clipper.notify text "bericht"
  python -m clipper.notify file out/summary.md
  python -m clipper.notify chatid        # zoekt de chat-id na /start bij de bot
Sleutels: TELEGRAM_BOT_TOKEN en TELEGRAM_CHAT_ID (GitHub Secrets).
"""
import json
import os
import sys
import urllib.parse
import urllib.request


def _api(method, **params):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", data, timeout=30) as r:
        return json.load(r)


def send(text):
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not os.environ.get("TELEGRAM_CHAT_ID"):
        print("Telegram nog niet gekoppeld, geen bericht verstuurd.")
        return
    _api("sendMessage", chat_id=os.environ["TELEGRAM_CHAT_ID"], text=text,
         disable_web_page_preview="true")
    print("Telegram-bericht verstuurd.")


def _multipart(method, fields, file_field, path):
    """Upload een bestand naar Telegram (alleen standaard-Python)."""
    import uuid
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    b = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += (f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode()
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"{file_field}\"; "
             f"filename=\"{os.path.basename(path)}\"\r\nContent-Type: video/mp4\r\n\r\n").encode()
    body += open(path, "rb").read() + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", body,
                                 {"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def send_videos(folder):
    """Stuur elke geposte video met TikTok-beschrijving, om zelf op TikTok te zetten."""
    import glob
    import subprocess
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not os.environ.get("TELEGRAM_CHAT_ID"):
        print("Telegram nog niet gekoppeld.")
        return
    files = sorted(f for f in glob.glob(os.path.join(folder, "*.mp4"))
                   if os.path.exists(f[:-4] + ".tiktok.txt"))
    for n, f in enumerate(files, 1):
        caption = open(f[:-4] + ".tiktok.txt", encoding="utf-8").read()
        path = f
        if os.path.getsize(f) > 48 * 1024 * 1024:  # Telegram-limiet voor bots: 50 MB
            path = f[:-4] + ".tg.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f, "-c:v", "libx264",
                            "-preset", "medium", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
                            "-c:a", "copy", "-movflags", "+faststart", path], check=True)
        _multipart("sendVideo", {"chat_id": os.environ["TELEGRAM_CHAT_ID"],
                                 "caption": f"TikTok-video {n}/{len(files)}. Beschrijving:\n\n{caption}",
                                 "supports_streaming": "true"}, "video", path)
        print(f"Video {n} naar Telegram gestuurd ({os.path.getsize(path) / 1e6:.0f} MB)")


def chat_id():
    upd = _api("getUpdates").get("result", [])
    ids = [u["message"]["chat"]["id"] for u in upd if "message" in u]
    return str(ids[-1]) if ids else ""


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "text":
        send(sys.argv[2])
    elif cmd == "file":
        send(open(sys.argv[2], encoding="utf-8").read())
    elif cmd == "videos":
        send_videos(sys.argv[2])
    elif cmd == "chatid":
        print(chat_id())
