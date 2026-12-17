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
    elif cmd == "chatid":
        print(chat_id())
