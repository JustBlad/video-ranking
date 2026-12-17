# Video-Ranking: Einrichtung (ca. 30 Minuten, einmalig)

Danach läuft alles automatisch: Alle 30 Minuten holt GitHub deine Views, Likes, Kommentare, Shares
(und bei Instagram Saves) ab. Dein Dashboard zeigt „X von 10“ zum gleichen Zeitpunkt nach dem
Upload und ob deine Like-, Kommentar-, Share- und Save-Rate höher oder niedriger als üblich ist.

> Gut zu wissen: Das Ranking wird mit jedem neuen Video genauer. Für Videos, die schon vor dem Start
> online waren, gibt es nur die heutige Zahl. Ihr früherer Verlauf wird geschätzt (im Dashboard mit ~ markiert).
> Ab etwa dem 10. neu getrackten Video vergleichst du nur noch echte Messwerte.

---

## 1. GitHub-Repository anlegen  ✅ erledigt (Repo JustBlad/video-ranking, Pages ist an)

1. Kostenloses Konto auf https://github.com erstellen (falls noch nicht vorhanden).
2. Oben rechts **+ → New repository**: Name z. B. `video-ranking`, **Public** auswählen und **Create** drücken.
   *Public ist nötig, damit die Dashboard-Seite kostenlos ist. Sichtbar sind nur die Zahlen und Titel
   deiner Videos (die sind auf deinem Profil eh öffentlich). Deine Zugänge liegen verschlüsselt im Repo.*
3. Lade den Inhalt dieses Ordners hoch (ich kann das auch für dich machen, siehe unten).
4. Im Repo: **Settings → Pages → Branch: `main`, Ordner `/docs` → Save**.
   Nach ca. 1 Minute ist dein Dashboard erreichbar unter
   https://justblad.github.io/video-ranking/
   Die Anmelde-Seite liegt dann unter `https://justblad.github.io/video-ranking/callback.html`.
   Das ist deine **Redirect URI**, du brauchst sie gleich.

## 2. TikTok-Entwickler-App

1. https://developers.tiktok.com öffnen, mit deinem TikTok-Konto anmelden, **Manage apps → Connect an app**.
2. Produkte hinzufügen: **Login Kit** und **Display API**.
3. Scopes: `user.info.basic` und `video.list`.
4. Bei Login Kit → **Web** als Plattform, als Redirect URI deine `…/callback.html` eintragen.
5. Oben auf **Sandbox** umschalten. Unter **Target Users** dein eigenes TikTok-Konto hinzufügen.
   (Die Sandbox reicht für deinen eigenen Account, ohne Prüfung durch TikTok.)
6. **Client Key** und **Client Secret** notieren.

## 3. Meta-/Instagram-App

Voraussetzung: Dein Instagram-Konto ist ein **Creator- oder Business-Konto**
(Instagram-App → Einstellungen → Kontotyp und Tools).

1. https://developers.facebook.com → **Meine Apps → App erstellen** → Anwendungsfall
   **„Nachrichten und Inhalte auf Instagram verwalten“** wählen.
2. Links **Instagram → API-Einrichtung mit Instagram-Login**.
3. Unter **Zugriffstoken generieren** dein Instagram-Konto hinzufügen, anmelden und dabei die Berechtigungen
   `instagram_business_basic` und `instagram_business_manage_insights` erlauben.
4. **Token generieren** und kopieren (nicht weitergeben).

## 4. Anmeldung auf deinem PC

Im Ordner dieses Projekts in PowerShell:

```powershell
pip install -r requirements.txt
```

```powershell
python tracker/setup.py
```

Das Skript fragt nach Client Key, Client Secret und Redirect URI. Danach öffnet es TikTok zur Anmeldung.
Den angezeigten Code kopierst du zurück und fügst dann noch das Instagram-Token ein.
Am Ende zeigt es dir den **TOKEN_KEY**.

## 5. Secrets bei GitHub eintragen

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Wert |
|---|---|
| `TOKEN_KEY` | der Schlüssel, den setup.py angezeigt hat |
| `TIKTOK_CLIENT_KEY` | TikTok Client Key |
| `TIKTOK_CLIENT_SECRET` | TikTok Client Secret |

## 6. Zugänge hochladen und starten

1. Die Datei `state/tokens.enc` ins Repo hochladen (verschlüsselt, ohne TOKEN_KEY nutzlos).
   **Niemals** `tracker/.secret_key` hochladen (steht schon in `.gitignore`).
2. Repo → **Actions → „Views tracken“ → Run workflow**. Nach ca. 1 Minute stehen die ersten Zahlen im Dashboard.
3. Ab jetzt läuft es alle 30 Minuten von selbst. GitHub startet geplante Läufe manchmal 5–15 Minuten später.
   Die echten Uhrzeiten werden mitgespeichert, das Ranking bleibt also korrekt.

---

## Wenn etwas nicht klappt

- **Im Dashboard steht unten ein Fehler:** Meist ist ein Zugang abgelaufen. Führe `python tracker/setup.py`
  erneut aus und lade `state/tokens.enc` neu hoch.
  - Das TikTok-Refresh-Token hält 1 Jahr, das Instagram-Token 60 Tage. Beide erneuert der Tracker selbst,
    solange er regelmäßig läuft.
- **Actions läuft nicht mehr:** GitHub pausiert geplante Läufe nach 60 Tagen ohne Aktivität im Repo.
  Da der Tracker bei jedem Lauf speichert, sollte das nicht passieren. Falls doch: Actions → Workflow → „Enable“.
- **Instagram zeigt keine Saves/Shares:** Das liefert Meta nicht für jeden Beitragstyp. Das Feld bleibt dann leer.

## Wie gerechnet wird

- **Platz X von 10:** Views deines Videos jetzt im Vergleich zu den Views der 9 Videos davor, als sie genauso
  lange online waren. Zwischen zwei Messpunkten wird entlang einer typischen Kurve interpoliert.
- **Like-/Kommentar-/Share-/Save-Rate:** Anteil an den Views, ebenfalls zum gleichen Zeitpunkt. „Üblich“ ist der
  Median der Videos davor. Ab ±10 % Abweichung steht „höher“ bzw. „niedriger als üblich“.
