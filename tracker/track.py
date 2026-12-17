"""Holt Views, Likes, Kommentare, Shares und Saves von TikTok und Instagram
und haengt sie als Messpunkt an docs/data.json an.

Laeuft per GitHub Actions alle 30 Minuten. Zugangsdaten liegen verschluesselt
in state/tokens.enc, der Schluessel im GitHub-Secret TOKEN_KEY.

Snapshot-Format je Video: [zeit_ms, views, likes, kommentare, shares, saves]
(fehlende Werte = null).
"""
import json
import os
import pathlib
import sys
import time
from datetime import datetime

import requests
from cryptography.fernet import Fernet

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "data.json"
TOK = ROOT / "state" / "tokens.enc"
IG = "https://graph.instagram.com/v23.0"
KEEP_PER_PLATFORM = 40  # so viele neueste Videos werden verfolgt


# ---------- Token-Speicher ----------
def fernet():
    key = os.environ.get("TOKEN_KEY", "").strip()
    if not key:
        sys.exit("TOKEN_KEY fehlt (GitHub-Secret).")
    return Fernet(key.encode())


def load_tokens(f):
    return json.loads(f.decrypt(TOK.read_bytes())) if TOK.exists() else {}


def save_tokens(f, tokens):
    TOK.parent.mkdir(exist_ok=True)
    TOK.write_bytes(f.encrypt(json.dumps(tokens).encode()))


# ---------- TikTok ----------
def tiktok_refresh(t):
    ck = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    cs = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    r = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        data={"client_key": ck, "client_secret": cs, "grant_type": "refresh_token",
              "refresh_token": t["refresh_token"]},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    j = r.json()
    if "access_token" not in j:
        raise RuntimeError(f"TikTok-Token konnte nicht erneuert werden: {j}")
    t.update(access_token=j["access_token"],
             refresh_token=j.get("refresh_token", t["refresh_token"]),
             expires_at=time.time() + int(j.get("expires_in", 86400)))
    return True


def tiktok_videos(t):
    fields = "id,title,video_description,create_time,share_url,view_count,like_count,comment_count,share_count"
    out, cursor = [], None
    for _ in range(3):
        body = {"max_count": 20}
        if cursor:
            body["cursor"] = cursor
        r = requests.post("https://open.tiktokapis.com/v2/video/list/", params={"fields": fields},
                          json=body, headers={"Authorization": "Bearer " + t["access_token"]}, timeout=30)
        j = r.json()
        err = (j.get("error") or {}).get("code")
        if err not in (None, "ok"):
            raise RuntimeError(f"TikTok video/list Fehler: {j.get('error')}")
        d = j.get("data") or {}
        out += d.get("videos") or []
        if not d.get("has_more") or len(out) >= KEEP_PER_PLATFORM:
            break
        cursor = d.get("cursor")
    res = []
    for v in out:
        title = (v.get("title") or v.get("video_description") or "").strip().split("\n")[0][:90]
        res.append({"id": str(v["id"]), "pub": int(v["create_time"]) * 1000, "url": v.get("share_url"),
                    "title": title or "TikTok vom " + datetime.fromtimestamp(int(v["create_time"])).strftime("%d.%m."),
                    "m": [v.get("view_count"), v.get("like_count"), v.get("comment_count"), v.get("share_count"), None]})
    return res


# ---------- Instagram ----------
def ig_refresh(t):
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": t["access_token"]}, timeout=30)
    j = r.json()
    if "access_token" in j:
        t.update(access_token=j["access_token"], refreshed_at=time.time())
        return True
    print("Hinweis: Instagram-Token nicht erneuert:", j.get("error", j))
    return False


def ig_insights(mid, token):
    """Liefert dict metric->wert. Versucht erst alle auf einmal, sonst einzeln."""
    wanted = ["views", "likes", "comments", "shares", "saved"]

    def call(metrics):
        r = requests.get(f"{IG}/{mid}/insights", params={"metric": ",".join(metrics), "access_token": token}, timeout=30)
        j = r.json()
        if "error" in j:
            return None
        vals = {}
        for d in j.get("data", []):
            v = (d.get("total_value") or {}).get("value")
            if v is None and d.get("values"):
                v = d["values"][0].get("value")
            vals[d["name"]] = v
        return vals

    vals = call(wanted)
    if vals is None:
        vals = {}
        for m in wanted:
            v = call([m])
            if v:
                vals.update(v)
    return vals


def ig_videos(t):
    token = t["access_token"]
    r = requests.get(f"{IG}/me/media", params={
        "fields": "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
        "limit": 30, "access_token": token}, timeout=30)
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"Instagram media Fehler: {j['error']}")
    res = []
    for m in j.get("data", []):
        pub = int(datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp() * 1000)
        ins = ig_insights(m["id"], token)
        views = ins.get("views")
        if views is None:
            continue  # ohne Views kein Ranking
        cap = (m.get("caption") or "").strip().split("\n")[0][:90]
        kind = {"REELS": "Reel", "FEED": "Beitrag", "STORY": "Story"}.get(m.get("media_product_type"), "Beitrag")
        res.append({"id": m["id"], "pub": pub, "url": m.get("permalink"),
                    "title": cap or f"{kind} vom {datetime.fromtimestamp(pub / 1000).strftime('%d.%m.')}",
                    "kind": kind,
                    "m": [views, ins.get("likes", m.get("like_count")), ins.get("comments", m.get("comments_count")),
                          ins.get("shares"), ins.get("saved")]})
    return res


# ---------- Daten zusammenfuehren ----------
def thin(snaps, pub):
    """Erste 48 h: alles behalten. Bis 30 Tage: alle 6 h. Danach: taeglich. Letzten Punkt immer."""
    if len(snaps) < 3:
        return snaps
    snaps = sorted(snaps)
    last, out = snaps[-1], []
    for s in snaps[:-1]:
        age_h = (s[0] - pub) / 3.6e6
        gap = 0 if age_h <= 48 else 6 if age_h <= 720 else 24
        if out and gap and (s[0] - out[-1][0]) / 3.6e6 < gap:
            continue
        out.append(s)
    return out + [last]


def merge(data, platform, items, now):
    vids = data.setdefault("videos", {})
    for it in items:
        key = f"{platform}:{it['id']}"
        v = vids.setdefault(key, {"p": platform, "id": it["id"], "snaps": []})
        v.update(title=it["title"], pub=it["pub"], url=it.get("url"))
        if it.get("kind"):
            v["kind"] = it["kind"]
        v["snaps"] = thin(v["snaps"] + [[now] + it["m"]], it["pub"])
    # nur die neuesten N je Plattform behalten
    mine = sorted((k for k, v in vids.items() if v["p"] == platform), key=lambda k: -vids[k]["pub"])
    for k in mine[KEEP_PER_PLATFORM:]:
        del vids[k]


def main():
    if not os.environ.get("TOKEN_KEY", "").strip() or not TOK.exists():
        print("Noch nicht eingerichtet (TOKEN_KEY oder state/tokens.enc fehlt) - nichts zu tun.")
        return
    f = fernet()
    tokens = load_tokens(f)
    data = json.loads(DATA.read_text("utf-8")) if DATA.exists() else {"videos": {}}
    now = int(time.time() * 1000)
    errors = []

    t = tokens.get("tiktok")
    if t:
        try:
            if time.time() > t.get("expires_at", 0) - 900:
                tiktok_refresh(t)
                save_tokens(f, tokens)  # sofort sichern, Refresh-Token rotiert
            merge(data, "tiktok", tiktok_videos(t), now)
            print("TikTok ok")
        except Exception as e:  # noqa: BLE001
            errors.append(f"TikTok: {e}")

    t = tokens.get("instagram")
    if t:
        try:
            if time.time() - t.get("refreshed_at", 0) > 7 * 86400 and ig_refresh(t):
                save_tokens(f, tokens)
            merge(data, "insta", ig_videos(t), now)
            print("Instagram ok")
        except Exception as e:  # noqa: BLE001
            errors.append(f"Instagram: {e}")

    data["updated"] = now
    data["errors"] = errors
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    for e in errors:
        print("FEHLER", e, file=sys.stderr)
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
