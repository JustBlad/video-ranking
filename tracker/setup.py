"""Einmalige Einrichtung auf deinem PC: meldet dich bei TikTok und Instagram an
und speichert die Zugangsdaten verschluesselt in state/tokens.enc.

Aufruf:  python tracker/setup.py
Du kannst es jederzeit erneut ausfuehren (z. B. wenn ein Zugang abgelaufen ist).
"""
import getpass
import json
import pathlib
import secrets
import time
import urllib.parse
import webbrowser

import requests
from cryptography.fernet import Fernet

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOK = ROOT / "state" / "tokens.enc"
KEYFILE = ROOT / "tracker" / ".secret_key"   # steht in .gitignore, nie hochladen


def ask(q, default=""):
    a = input(f"{q}{' [' + default + ']' if default else ''}: ").strip()
    return a or default


def main():
    print("\n=== Video-Ranking: Einrichtung ===\n")
    if KEYFILE.exists():
        key = KEYFILE.read_text().strip()
    else:
        key = Fernet.generate_key().decode()
        KEYFILE.write_text(key)
    f = Fernet(key.encode())
    tokens = json.loads(f.decrypt(TOK.read_bytes())) if TOK.exists() else {}

    # ---------- TikTok ----------
    if ask("TikTok einrichten? (j/n)", "j").lower().startswith("j"):
        ck = ask("TikTok Client Key")
        cs = getpass.getpass("TikTok Client Secret (Eingabe unsichtbar): ").strip()
        redirect = ask("Redirect URI (deine GitHub-Pages-Adresse + callback.html)",
                       tokens.get("tiktok", {}).get("redirect", ""))
        state = secrets.token_urlsafe(12)
        url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
            "client_key": ck, "scope": "user.info.basic,video.list", "response_type": "code",
            "redirect_uri": redirect, "state": state})
        print("\nIm Browser oeffnet sich TikTok. Melde dich an und erlaube den Zugriff.")
        print("Danach zeigt dir deine callback-Seite einen Code an. Kopiere ihn hierher.\n")
        print(url, "\n")
        webbrowser.open(url)
        code = urllib.parse.unquote(ask("Code"))
        r = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
            "client_key": ck, "client_secret": cs, "code": code, "grant_type": "authorization_code",
            "redirect_uri": redirect}, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
        j = r.json()
        if "access_token" not in j:
            print("\nTikTok-Anmeldung fehlgeschlagen:", j)
        else:
            tokens["tiktok"] = {"access_token": j["access_token"], "refresh_token": j["refresh_token"],
                                "expires_at": time.time() + int(j.get("expires_in", 86400)),
                                "open_id": j.get("open_id"), "redirect": redirect}
            print("TikTok verbunden.")

    # ---------- Instagram ----------
    if ask("\nInstagram einrichten? (j/n)", "j").lower().startswith("j"):
        print("Erzeuge im Meta-Entwicklerportal unter 'Instagram > API-Einrichtung mit Instagram-Login'")
        print("bei 'Zugriffstoken generieren' ein Token fuer dein Konto und fuege es hier ein.")
        tok = getpass.getpass("Instagram-Token (Eingabe unsichtbar): ").strip()
        j = requests.get("https://graph.instagram.com/v23.0/me",
                         params={"fields": "user_id,username", "access_token": tok}, timeout=30).json()
        if "error" in j:
            print("\nInstagram-Token ungueltig:", j["error"].get("message"))
        else:
            tokens["instagram"] = {"access_token": tok, "refreshed_at": time.time(), "username": j.get("username")}
            print(f"Instagram verbunden (@{j.get('username')}).")

    TOK.parent.mkdir(exist_ok=True)
    TOK.write_bytes(f.encrypt(json.dumps(tokens).encode()))
    print("\nGespeichert in state/tokens.enc (verschluesselt).")
    print("\nTrage jetzt bei GitHub unter Settings > Secrets and variables > Actions diese Secrets ein:")
    print(f"  TOKEN_KEY            = {key}")
    if "tiktok" in tokens:
        print("  TIKTOK_CLIENT_KEY    = (dein TikTok Client Key)")
        print("  TIKTOK_CLIENT_SECRET = (dein TikTok Client Secret)")
    print("\nDanach state/tokens.enc committen und pushen (siehe Anleitung, Schritt 6).\n")


if __name__ == "__main__":
    main()
