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
# Twee routes worden ondersteund:
#  - Instagram Login: token van graph.instagram.com (verloopt na 60 dagen, wordt verlengd).
#  - Facebook Login: token van een Facebook-pagina die aan Instagram gekoppeld is
#    (een paginatoken die uit een langlopende gebruikerstoken komt, verloopt niet).
FB_HOST = "https://graph.facebook.com"


def _call(host, method, path, **kw):
    url = f"{host}/{IG_VERSION}/{path}"
    r = requests.request(method, url, timeout=120, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram {method} {path}: {r.status_code} {r.text[:500]}")
    return r.json()


def _ig_route(token):
    """Geeft (host, instagram_user_id, token) terug, afhankelijk van het soort token."""
    try:
        me = _call(IG_HOST, "GET", "me", params={"fields": "user_id", "access_token": token})
        return IG_HOST, me["user_id"], token
    except RuntimeError:
        pass
    # Facebook-route: paginatoken of gebruikerstoken.
    try:  # paginatoken: "me" is dan de pagina zelf
        me = _call(FB_HOST, "GET", "me", params={
            "fields": "instagram_business_account", "access_token": token})
        if me.get("instagram_business_account"):
            return FB_HOST, me["instagram_business_account"]["id"], token
    except RuntimeError:
        pass  # gebruikerstoken: dat veld bestaat niet, dus via de pagina's
    pages = _call(FB_HOST, "GET", "me/accounts", params={
        "fields": "access_token,instagram_business_account", "access_token": token})
    for page in pages.get("data", []):
        if page.get("instagram_business_account"):
            return FB_HOST, page["instagram_business_account"]["id"], page["access_token"]
    raise RuntimeError("Geen Instagram-account gevonden dat aan een Facebook-pagina gekoppeld is")


def instagram_upload(path, caption, attempts=3):
    """Meta geeft soms een tijdelijke 'ProcessingFailedError'; dan opnieuw met een nieuwe container."""
    for n in range(1, attempts + 1):
        try:
            return _instagram_upload_once(path, caption)
        except Exception as e:
            if n == attempts:
                raise
            print(f"Instagram poging {n} mislukt ({e}); over {60 * n} s opnieuw.")
            time.sleep(60 * n)


def _instagram_upload_once(path, caption):
    host, user_id, token = _ig_route(os.environ["IG_ACCESS_TOKEN"])
    container = _call(host, "POST", f"{user_id}/media", data={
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
            "Content-Type": "application/octet-stream",
        })
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram upload: {r.status_code} {r.text[:500]}")

    for _ in range(60):  # max ~10 minuten wachten op verwerking
        st = _call(host, "GET", cid, params={"fields": "status_code,status", "access_token": token})
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram verwerking mislukt: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram verwerking duurde te lang")

    pub = _call(host, "POST", f"{user_id}/media_publish",
                data={"creation_id": cid, "access_token": token})
    info = _call(host, "GET", pub["id"], params={"fields": "permalink", "access_token": token})
    return info.get("permalink") or f"instagram media {pub['id']}"


def instagram_refresh_token():
    """Geeft een nieuwe token terug om op te slaan, of None als er niets hoeft.

    Instagram Login: verlengt de token met 60 dagen.
    Facebook Login: zet een gebruikerstoken om naar een paginatoken die niet verloopt.
    """
    token = os.environ["IG_ACCESS_TOKEN"]
    r = requests.get(f"{IG_HOST}/refresh_access_token", timeout=60, params={
        "grant_type": "ig_refresh_token", "access_token": token})
    if r.ok:
        return r.json()["access_token"]
    host, _, page_token = _ig_route(token)
    if host == FB_HOST and page_token != token:
        return page_token
    return None
