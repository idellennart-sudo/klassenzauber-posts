# Klassenzauber – Auto-Posting

Werbung für die Unterrichtsmaterialien von **Klassenzauber** (@klassenzauber.material) auf eduki – vorproduziert und automatisch veröffentlicht.

- 📅 **Redaktionsplan mit Live-Status:** https://idellennart-sudo.github.io/klassenzauber-posts/
- 🛠️ **Einrichtung Schritt für Schritt:** [ANLEITUNG.md](ANLEITUNG.md)

## So funktioniert es

| Was | Wie |
|---|---|
| Instagram | automatisch: Bilder, Karussells und Reels nach `plan.json` |
| Pinterest | automatisch über die API oder per CSV-Upload von der Planseite |
| TikTok | von Hand – jeden Montag ein Wochenplan als Issue mit Video-Link und Text |
| Zeitplan | GitHub Actions, alle 30 Minuten (`.github/workflows/autopost.yml`) |
| Bilder & Videos | GitHub Pages (`media/`) |
| Merkliste | `state.json` – schreibt nur das Programm |

## Inhalt

| Datei / Ordner | Zweck |
|---|---|
| `plan.json` | alle geplanten Posts 13.12.2026 bis 31.12.2028 (Texte dürfen geändert werden) |
| `links.txt` | eduki-Links für Shop, Materialien und Bundles |
| `media/` | Bilder und Videos der Posts |
| `vorschau/` | kleine Vorschaubilder für die Planseite |
| `index.html` | die Planseite |
| `pinterest.html` | hilft beim Verbinden von Pinterest |
| `autopost/post.py` | das Programm (nur Python-Standardbibliothek) |
| `autopost/test_post.py` | Selbsttest, läuft bei jeder Änderung |

Zugangsdaten stehen ausschließlich in den GitHub-Secrets – nie in diesem Repository.
