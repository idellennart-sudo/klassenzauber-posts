# Auto-Posting einrichten – Schritt für Schritt (am PC)

Dieses Repository postet die vorbereitete Werbung von **Klassenzauber** (@klassenzauber.material) automatisch – ohne dass dein PC laufen muss:

- **Instagram:** automatisch (Bilder, Karussells, Reels)
- **Pinterest:** automatisch über die API **oder** alle zwei Wochen per CSV-Datei (2 Minuten)
- **TikTok:** postest du selbst – jeden Montag kommt ein Wochenplan mit Video-Link und fertigem Text

Alles läuft kostenlos bei GitHub: GitHub Actions startet alle 30 Minuten ein kleines Programm (`autopost/post.py`), GitHub Pages stellt die Bilder bereit, die Instagram und Pinterest abholen.


**Zeitbedarf:** Teil A–D ca. 45 Minuten, Teil F 5 Minuten, Teil G (Pinterest) 10–30 Minuten.

| Teil | Was | Pflicht? |
|---|---|---|
| A | Repository hochladen und GitHub Pages einschalten | ja |
| B | eduki-Links eintragen (`links.txt`) | ja (mindestens der Shop-Link) |
| C | Instagram verbinden | ja, für Instagram |
| D | Testlauf | ja |
| E | Start, Pause, Stopp | zum Nachlesen |
| F | Zugang automatisch erneuern (`GH_PAT`) | dringend empfohlen |
| G | Pinterest | optional |
| H | TikTok | von Hand |
| I | Alltag: Texte ändern, Posts auslassen, neuer Plan | zum Nachlesen |

---

## Teil A – Repository hochladen und GitHub Pages einschalten

**1. GitHub-Konto:** Auf [github.com](https://github.com) registrieren bzw. anmelden. Dein Benutzername steckt später in der Adresse deiner Seite.

**2. Ordner hochladen** – am einfachsten mit **GitHub Desktop** (über 1.000 Dateien, das klappt im Browser nicht gut):

1. [desktop.github.com](https://desktop.github.com) herunterladen, installieren, mit deinem GitHub-Konto anmelden.
2. **File → Add local repository…** → den Ordner `klassenzauber-posts` auswählen.
3. Es erscheint „This directory does not appear to be a Git repository“ → auf **create a repository** klicken → im Fenster nichts ändern (kein README, keine Lizenz) → **Create repository**.
   Falls links danach noch Dateien unter „Changes“ stehen: unten links bei *Summary* `Start` eintragen → **Commit to main**.
4. Oben auf **Publish repository** klicken → Name `klassenzauber-posts` → **Haken bei „Keep this code private“ entfernen** → **Publish repository**. Das Hochladen dauert ein paar Minuten (ca. 150 MB).

> Warum öffentlich? Nur dann sind GitHub Actions und GitHub Pages im kostenlosen Konto unbegrenzt nutzbar, und Instagram kann die Bilder abholen. Im Repository liegen nur Werbebilder, Texte, der Plan und das Programm – **keine PDFs**. Deine Materialien gibt es nur auf eduki.

<details><summary>Alternative: mit der Kommandozeile (für Geübte)</summary>

Auf github.com ein **leeres, öffentliches** Repository `klassenzauber-posts` anlegen (ohne README), dann im Ordner:

```
git init -b main
git add .
git commit -m "Start"
git remote add origin https://github.com/idellennart-sudo/klassenzauber-posts.git
git push -u origin main
```
</details>

<details><summary>Alternative: Claude lädt es hoch</summary>

Auf github.com ein leeres, öffentliches Repository `klassenzauber-posts` anlegen und Claude (Claude Code mit GitHub-Verbindung) bitten: „Lade den Ordner klassenzauber-posts in mein Repository hoch.“
</details>

**3. GitHub Pages einschalten:** Im Repository auf **Settings → Pages** → bei *Build and deployment* → *Source*: **Deploy from a branch** → *Branch*: **main** und **/ (root)** → **Save**.
Nach 1–3 Minuten ist deine Seite online: **https://idellennart-sudo.github.io/klassenzauber-posts/**
Öffne sie – du siehst deinen Redaktionsplan mit allen Posts. Lesezeichen setzen, auch auf dem Handy!

**4. Benachrichtigungen:** Oben im Repository auf **Watch** → **All Activity**. Dann bekommst du eine E-Mail (bzw. eine Push-Nachricht in der GitHub-App), wenn das Auto-Posting etwas von dir braucht oder der Wochenplan da ist.

---

## Teil B – eduki-Links eintragen

Sobald deine Materialien auf eduki online sind:

1. Im Repository die Datei **`links.txt`** öffnen → auf den **Stift** (Edit) klicken.
2. Hinter `shop =` die Adresse deines eduki-Shops einfügen (auf eduki deine Shop-Seite öffnen und die Adresse aus der Adresszeile kopieren).
3. Wenn du magst, hinter den Nummern die Links zu den einzelnen Materialien und Bundles einfügen. Pins führen dann direkt zum passenden Material; ohne eigenen Link führen sie zum Shop.
4. Oben rechts **Commit changes…** → **Commit changes**.

**Ohne Shop-Link wird nichts gepostet** – so kann nichts ins Leere verlinken. Du kannst also alles schon einrichten, bevor der Shop fertig ist. Fehlerhafte Links (z. B. ohne `https://`) meldet dir die automatische Prüfung „Plan prüfen“ per E-Mail.

In Instagram-Texten steht „Link in Bio“: Trag den Shop-Link deshalb auch in dein Instagram-Profil ein (Profil bearbeiten → Links).

---

## Teil C – Instagram verbinden

**1. Professionelles Konto:** In der Instagram-App: Profil → ☰ → *Kontoart und Tools* → *Zu professionellem Konto wechseln* → **Creator** (oder Unternehmen) → Kategorie z. B. „Bildung“. Das ist kostenlos und ändert für deine Follower nichts.

**2. Meta-Entwicklerkonto:** Auf [developers.facebook.com](https://developers.facebook.com) anmelden (mit Facebook- bzw. Meta-Konto) und als Entwickler registrieren (Bedingungen bestätigen, ggf. Handynummer bestätigen).

**3. App anlegen:** **My Apps** (Meine Apps) → **Create App** (App erstellen):
- App-Name: `Klassenzauber Autopost`, deine E-Mail-Adresse → Weiter
- Anwendungsfall (*Use case*): **„Manage messaging & content on Instagram“** (Instagram-Nachrichten und -Inhalte verwalten) → Weiter
- Unternehmensportfolio: „Ich möchte noch kein Unternehmensportfolio verbinden“ → Weiter → **App erstellen**

**4. Instagram-Zugang einrichten:** Im App-Dashboard links **Use cases** (Anwendungsfälle) → beim Instagram-Anwendungsfall **Customize** (Anpassen) → **API setup with Instagram login** (API-Einrichtung mit Instagram-Login).
- Bei *Berechtigungen* müssen **`instagram_business_basic`** und **`instagram_business_content_publish`** dabei sein (falls nicht: unter *Permissions and features* hinzufügen).

**5. Token erzeugen:** Im Abschnitt **Generate access tokens** (Zugriffsschlüssel generieren) → **Add account** → mit deinem Instagram-Konto anmelden und zustimmen. Danach neben deinem Konto auf **Generate token** → den langen Code kopieren.
- Meldung, dass dein Konto keine Rolle in der App hat? Dann links **App roles → Roles** → **Add People** → **Instagram Tester** → deinen Instagram-Namen eintragen. Einladung annehmen: auf instagram.com → *Einstellungen* → *Apps und Websites* → *Tester-Einladungen* → **Annehmen**. Danach Schritt 5 wiederholen.
- Webhooks, „Business login einrichten“ und „App Review“ brauchst du **nicht**. Die App bleibt im Entwicklungsmodus – das reicht für dein eigenes Konto.

**6. Token in GitHub speichern:** Im Repository **Settings → Secrets and variables → Actions → New repository secret**:
- Name: `IG_TOKEN`
- Secret: den kopierten Code einfügen → **Add secret**

> Den Token **nur** hier eintragen – nie in eine Datei, ein Issue oder einen Chat. GitHub speichert ihn verschlüsselt, und das Programm schreibt ihn nie ins Protokoll.

---

## Teil D – Testlauf

Im Repository **Actions** → links **„Klassenzauber Auto-Posting“** → rechts **Run workflow** → *modus*: **testlauf** → grüner Button **Run workflow**.

Nach ca. 30 Sekunden den Lauf anklicken. In der Zusammenfassung (*Summary*) steht:

- ✅ GitHub Pages erreichbar
- ✅ Shop-Link eingetragen (sonst ⚠️)
- ✅ Instagram verbunden als @… 
- die nächsten geplanten Posts

Der Testlauf postet **nichts**. Ein ❌ erklärt, was noch fehlt – siehe auch *Fehlerbehebung* unten.

(Falls GitHub fragt, ob Workflows aktiviert werden sollen: **I understand my workflows, go ahead and enable them**.)

---

## Teil E – Start, Pause, Stopp

**Start:** Sobald `IG_TOKEN` gespeichert und der Shop-Link eingetragen ist, startet das Posting beim nächsten Lauf von selbst (alle 30 Minuten, jeweils um :23 und :53). Zuerst kommt das **Startpaket** – Vorstellung, Gratis-Lobkärtchen, Shop-Übersicht, Notfallmappe-Reel und zwei Tipp-Karussells, verteilt über drei Tage, dazu sechs Pins – danach geht es nach Kalender weiter. Sofort starten: *Run workflow* mit modus **posten**.

GitHub startet die Läufe nicht auf die Minute genau; 10–60 Minuten Verspätung sind normal.

**Regeln, die immer gelten:**
- nachts (22–7 Uhr) wird nichts gepostet
- Instagram höchstens 3 Posts pro Tag und mindestens 3 Stunden Abstand, Pinterest höchstens 6 pro Tag
- ein Post, der mehr als 36 Stunden überfällig ist (z. B. nach einer Pause), fällt aus statt nachzurutschen
- derselbe Inhalt kommt frühestens nach 4 Monaten (Instagram) bzw. 3 Monaten (Pinterest) wieder
- vor jedem Post prüft das Programm, ob der Beitrag schon online ist – so entstehen keine Doppelposts

**Pause:** **Settings → Secrets and variables → Actions → Reiter „Variables“ → New repository variable** → Name `PAUSE`, Wert `ja`. Weiter geht's, wenn du die Variable löschst oder auf `nein` setzt.

**Ganz stoppen:** **Actions → „Klassenzauber Auto-Posting“ → „…“ (oben rechts) → Disable workflow.** Wieder einschalten mit *Enable workflow*.

---

## Teil F – Zugang automatisch erneuern (`GH_PAT`) – dringend empfohlen

Der Instagram-Zugang läuft nach 60 Tagen ab. Mit diesem Schlüssel erneuert das Programm ihn jede Woche selbst. Ohne ihn bekommst du rechtzeitig eine Erinnerung (Issue + E-Mail) und musst Teil C, Schritt 5–6 wiederholen.

1. Auf GitHub oben rechts auf dein Profilbild → **Settings** → ganz unten links **Developer settings** → **Personal access tokens → Fine-grained tokens** → **Generate new token**.
2. *Token name*: `klassenzauber-autopost` · *Expiration*: die längste angebotene Dauer (z. B. 1 Jahr).
3. *Repository access*: **Only select repositories** → `klassenzauber-posts`.
4. *Permissions* → *Repository permissions* → **Secrets: Read and write** (in neueren Versionen: *Add permissions* → *Secrets* → *Read and write*). Sonst nichts.
5. **Generate token** → Code kopieren → im Repository unter **Settings → Secrets and variables → Actions → New repository secret** als **`GH_PAT`** speichern.

Der Testlauf zeigt danach „✅ `GH_PAT` funktioniert“. Läuft der Schlüssel irgendwann ab, meldet sich das Programm per Issue.

---

## Teil G – Pinterest (optional)

Pinterest bringt bei Unterrichtsmaterial oft mehr Käufe als Instagram, weil Lehrkräfte dort gezielt suchen. Zuerst: **Pinterest-Unternehmenskonto** (kostenlos; bestehendes Konto unter *Einstellungen → Kontoverwaltung → In Unternehmenskonto umwandeln*).

### Weg 1: CSV-Upload – ohne Entwickler-App (empfohlen für den Anfang)

1. In Pinterest die Boards anlegen. Die Namen findest du auf deiner Seite https://idellennart-sudo.github.io/klassenzauber-posts/ → Filter **Pinterest** → Kasten „Pinterest ohne API“ (antippen = kopieren).
2. Alle zwei Wochen: im selben Kasten **„Nächste 14 Tage“** → **CSV herunterladen**.
3. In Pinterest: **Erstellen → Pins im Bulk erstellen** (*Create Pins in bulk*) → CSV-Datei hochladen. Die Pins erscheinen dann automatisch zu den geplanten Zeiten.

Dafür müssen GitHub Pages laufen (Teil A) und der Shop-Link eingetragen sein (Teil B). Bereits vergangene Termine lässt die Datei automatisch weg.

### Weg 2: Vollautomatisch über die Pinterest-API

1. Auf [developers.pinterest.com](https://developers.pinterest.com/apps/) mit deinem Unternehmenskonto anmelden → **App erstellen** / *Connect app*:
   - App-Name: `Klassenzauber Autopost`, Beschreibung: „Veröffentlicht vorbereitete Pins auf meinem eigenen Konto.“
   - Website: `https://idellennart-sudo.github.io/klassenzauber-posts/` · Datenschutz-Adresse, falls gefragt: `https://idellennart-sudo.github.io/klassenzauber-posts/datenschutz.html`
   - Absenden und auf die Freigabe warten (kann einige Tage dauern).
2. In der App bei **Redirect URIs** genau diese Adresse eintragen und speichern:
   `https://idellennart-sudo.github.io/klassenzauber-posts/pinterest.html`
3. **App ID** und **App secret** als GitHub-Secrets speichern: `PINTEREST_APP_ID` und `PINTEREST_APP_SECRET`. `GH_PAT` (Teil F) muss ebenfalls eingerichtet sein.
4. **https://idellennart-sudo.github.io/klassenzauber-posts/pinterest.html** öffnen → App-ID eintragen → **Mit Pinterest verbinden** → Zugriff erlauben → den angezeigten **Code kopieren**.
5. Sofort danach (der Code gilt nur wenige Minuten): **Actions → „Pinterest verbinden“ → Run workflow** → Code einfügen → **Run workflow**. Grüner Haken = verbunden.
6. Testlauf (Teil D) – dort steht jetzt „✅ Pinterest verbunden“.

**Wichtig:** Neue Pinterest-Apps haben zuerst nur „Trial access“. Damit lehnt Pinterest echte Pins meist ab. Das Programm erkennt das, legt ein Issue an und versucht es eine Woche später erneut – nutze bis dahin Weg 1. Für das automatische Posten im Entwicklerportal **Standard access** beantragen; Pinterest verlangt dafür meist einen kurzen Nachweis (z. B. ein Bildschirmvideo des Ablaufs aus Schritt 4–5).

Der Pinterest-Zugang hält mit `GH_PAT` dauerhaft; falls Pinterest ihn doch einmal nicht verlängert, kommt rechtzeitig eine Erinnerung – dann Schritt 4–5 wiederholen.

---

## Teil H – TikTok (selbst posten, 2 Minuten pro Video)

TikTok erlaubt das automatische Posten für private Projekte nicht. Deshalb:

- Jeden Montag öffnet das Programm ein Issue **„📅 Wochenplan KW …“** mit allen Posts der Woche. Bei jedem TikTok stehen der Link zum Video bzw. zu den Bildern und der fertige Text.
- Alternativ auf https://idellennart-sudo.github.io/klassenzauber-posts/ → Filter **TikTok** → **Video laden** und **Text kopieren**.
- In TikTok: **+** → Video hochladen → Text einfügen → Posten. Auf der Seite kannst du den Post als **erledigt** abhaken (merkt sich dein Browser).

Tipp: Bei TikTok einen trendigen Sound leise unter das Video legen – das hilft der Reichweite.

Den Wochenplan abschalten: Variable `WOCHENPLAN` = `aus` (wie bei `PAUSE` in Teil E).

---

## Teil I – Alltag

**Den Plan ansehen:** https://idellennart-sudo.github.io/klassenzauber-posts/ – mit Status („gepostet“, „geplant“, „fällt aus“…), Vorschaubildern, Texten und dem nächsten TikTok.

**Einen Text ändern:** Im Repository `plan.json` öffnen → Stift → in den Text klicken und mit Strg+F die ID des Posts suchen (steht auf der Seite bei „Details“) → den Text zwischen den Anführungszeichen ändern (Zeilenumbruch = `\n`, Anführungszeichen im Text = `\"`) → *Commit changes*. Die automatische Prüfung meldet sich per E-Mail, falls dabei etwas kaputtgegangen ist.

**Einen Post auslassen:** In `plan.json` direkt unter der Zeile mit seiner ID ergänzen:
```
   "id": "ig-270110-p05",
   "aus": true,
```

**Einen Post sofort veröffentlichen:** *Run workflow* → modus **einzeln** → bei *post_id* die ID eintragen.

**Was wurde gepostet?** Auf der Seite (Status) oder in `state.json`. Diese Datei schreibt nur das Programm – bitte nie von Hand ändern oder ersetzen, sonst weiß es nicht mehr, was schon online ist.

**Neue Materialien oder ein neuer Plan:** Der Plan reicht bis 31.12.2028; 30 Tage vor dem Ende kommt eine Erinnerung. Claude bitten, einen neuen Plan bzw. neue Werbung zu erzeugen. Danach in GitHub Desktop erst **Fetch origin / Pull origin**, dann die neuen Dateien in den Ordner kopieren (`plan.json`, `media/`, `vorschau/`, `index.html`), **Commit to main** → **Push origin**. `state.json` und `links.txt` nicht überschreiben.

---

## Fehlerbehebung

| Meldung / Problem | Lösung |
|---|---|
| Testlauf: „GitHub Pages nicht erreichbar“ | Teil A, Schritt 3. Nach dem Einschalten 2–3 Minuten warten. Das Repository muss öffentlich sein. |
| Issue „🔑 Instagram-Zugang funktioniert nicht mehr“ | Teil C, Schritt 5–6: neuen Token erzeugen und Secret `IG_TOKEN` aktualisieren (*Update secret*). Danach geht es von selbst weiter. |
| „Application does not have permission“ / Issue „Berechtigung fehlt“ | Teil C, Schritt 4: beide Berechtigungen hinzufügen, dann neuen Token erzeugen. |
| Instagram: Fehler 9004 / „media could not be fetched“ | Die Seite war kurz nicht erreichbar – wird automatisch wiederholt. Bleibt es dabei: prüfen, ob https://idellennart-sudo.github.io/klassenzauber-posts/ lädt. |
| Pinterest: Issue „erlaubt das automatische Posten noch nicht“ | Trial access (Teil G, Weg 2) – bis zum Standard access Weg 1 (CSV) nutzen. |
| Es wird nichts gepostet | Shop-Link in `links.txt`? Variable `PAUSE` gesetzt? Nachtruhe (22–7 Uhr)? Workflow unter *Actions* aktiviert? Testlauf zeigt die Ursache. |
| Roter Lauf „Plan prüfen“ (E-Mail) | Den Lauf öffnen – dort steht, welche Zeile in `plan.json` oder `links.txt` nicht stimmt. Mit dem Verlauf der Datei (*History*) kannst du eine Änderung rückgängig machen. |
| „state.json konnte nicht gespeichert werden“ / Fehler 403 beim Speichern | *Settings → Actions → General → Workflow permissions* → **Read and write permissions** → *Save*. |
| Issue „❌ Post nicht veröffentlicht“ | Ein einzelner Post ist dreimal gescheitert; die übrigen laufen weiter. Erneut versuchen: *Run workflow* → **einzeln** + ID. |
| Zeitplan läuft nicht mehr | *Actions* → Workflow auswählen → **Enable workflow**. (Das Programm hält den Zeitplan normalerweise selbst aktiv.) |

## Sicherheit

- Zugangsschlüssel stehen **nur** in *Settings → Secrets*. Sie sind verschlüsselt, werden in Protokollen ausgeblendet und landen nie in Dateien.
- Das Repository ist öffentlich: Jeder kann Werbebilder, Texte und den Plan sehen – das ist gewollt. Keine PDFs, keine privaten Daten hochladen.
- Zugang entziehen: Instagram → *Einstellungen → Apps und Websites* bzw. die Meta-App löschen; Pinterest → *Einstellungen → Apps*; GitHub-Secrets löschen.
- Die Menüs von Meta, Pinterest und GitHub ändern sich gelegentlich. Wenn ein Knopf anders heißt, nach dem sinngemäßen Begriff suchen – die Schritte bleiben dieselben.
