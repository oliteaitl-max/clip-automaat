"""Posten via de officiële API's van YouTube en Instagram."""
import os
import time

import requests

IG_HOST = "https://graph.instagram.com"
IG_VERSION = os.environ.get("IG_API_VERSION", "v24.0")


# ---------------------------------------------------------------- YouTube
def youtube_upload(path, title, description, privacy="public", tags=None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": "19",
            "defaultLanguage": "nl",
            "defaultAudioLanguage": "nl",
            "tags": tags or [],
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": False,
        },
        # Betaalde samenwerking melden (reclamevermelding via de platformfunctie).
        "paidProductPlacementDetails": {"hasPaidProductPlacement": True},
    }
    parts = "snippet,status,paidProductPlacementDetails"

    def _go(b, p):
        media = MediaFileUpload(path, mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024)
        req = yt.videos().insert(part=p, body=b, media_body=media)
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        return resp

    try:
        resp = _go(body, parts)
    except HttpError as e:
        if "paidProductPlacement" not in str(e):
            raise
        print("Let op: betaalde-promotievlag niet geaccepteerd, upload zonder.")
        body.pop("paidProductPlacementDetails")
        resp = _go(body, "snippet,status")
    return f"https://youtube.com/shorts/{resp['id']}"


# -------------------------------------------------------------- Instagram
def _ig(method, path, **kw):
    url = f"{IG_HOST}/{IG_VERSION}/{path}"
    r = requests.request(method, url, timeout=120, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram {method} {path}: {r.status_code} {r.text[:500]}")
    return r.json()


def instagram_upload(path, caption):
    token = os.environ["IG_ACCESS_TOKEN"]
    me = _ig("GET", "me", params={"fields": "user_id,username", "access_token": token})
    user_id = me["user_id"]

    container = _ig("POST", f"{user_id}/media", data={
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption,
        "share_to_feed": "true",
        "access_token": token,
    })
    cid = container["id"]
    upload_uri = container.get("uri") or \
        f"https://rupload.facebook.com/ig-api-upload/{IG_VERSION}/{cid}"

    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        r = requests.post(upload_uri, data=fh, timeout=600, headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(size),
        })
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram upload: {r.status_code} {r.text[:500]}")

    for _ in range(60):  # max ~10 minuten wachten op verwerking
        st = _ig("GET", cid, params={"fields": "status_code,status", "access_token": token})
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram verwerking mislukt: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram verwerking duurde te lang")

    pub = _ig("POST", f"{user_id}/media_publish",
              data={"creation_id": cid, "access_token": token})
    info = _ig("GET", pub["id"], params={"fields": "permalink", "access_token": token})
    return info.get("permalink") or f"instagram media {pub['id']}"


def instagram_refresh_token():
    """Verlengt de Instagram-token met 60 dagen. Geeft de nieuwe token terug."""
    r = requests.get(f"{IG_HOST}/refresh_access_token", timeout=60, params={
        "grant_type": "ig_refresh_token",
        "access_token": os.environ["IG_ACCESS_TOKEN"],
    })
    r.raise_for_status()
    return r.json()["access_token"]
