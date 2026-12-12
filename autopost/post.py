#!/usr/bin/env python3
"""Klassenzauber Auto-Posting

Postet die Beiträge aus plan.json automatisch auf Instagram und Pinterest.
Läuft in GitHub Actions (.github/workflows/autopost.yml) und braucht nur die
Python-Standardbibliothek. Zugangsdaten kommen ausschließlich aus GitHub-Secrets
und werden nie ausgegeben oder gespeichert.

Aufruf:  python3 autopost/post.py [modus] [--post ID]
Modi:
  posten          fällige Posts veröffentlichen (Standard, läuft alle 30 Minuten)
  testlauf        Verbindungen prüfen und die nächsten Posts zeigen – postet nichts
  einzeln         einen bestimmten Post sofort veröffentlichen (--post ID bzw. POST_ID)
  pruefen         Plan, Links und Dateien prüfen (ohne Internet)
  pinterest-code  Pinterest-Code gegen Zugangsdaten tauschen und als Secret speichern
"""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
PLAN_DATEI = os.path.join(WURZEL, "plan.json")
STATUS_DATEI = os.path.join(WURZEL, "state.json")
LINKS_DATEI = os.path.join(WURZEL, "links.txt")

MODI = ("posten", "testlauf", "einzeln", "pruefen", "pinterest-code")
PLATTFORMEN = ("instagram", "pinterest")
NAMEN = {"instagram": "Instagram", "pinterest": "Pinterest", "tiktok": "TikTok"}
TYPEN = {"instagram": ("bild", "karussell", "reel"), "pinterest": ("pin",), "tiktok": ("video", "fotos")}

VERPASST_NACH = dt.timedelta(hours=36)      # geplante Posts, die so lange überfällig sind, entfallen
DOPPELT_SPERRE = {"instagram": dt.timedelta(days=120), "pinterest": dt.timedelta(days=90)}  # gleicher Inhalt frühestens danach erneut
ABSTAND = {"instagram": dt.timedelta(hours=3), "pinterest": dt.timedelta(hours=1)}
PRO_TAG = {"instagram": 3, "pinterest": 6}
RUHE_AB, RUHE_BIS = 22, 7                   # nachts wird nicht gepostet (deutsche Zeit)
MAX_VERSUCHE = 3
VERSUCH_PAUSE = dt.timedelta(minutes=90)
IG_ERNEUERN_NACH = dt.timedelta(days=7)
IG_LAUFZEIT = dt.timedelta(days=60)
PIN_LAUFZEIT = dt.timedelta(days=30)
PIN_REFRESH_LAUFZEIT = dt.timedelta(days=60)
ERINNERN_VOR = dt.timedelta(days=10)
ISSUE_ABSTAND = dt.timedelta(days=7)
HERZSCHLAG = dt.timedelta(days=25)
IG_VERSION = "v24.0"
GRENZEN = dict(caption=2200, hashtags=30, karussell=(2, 10), pin_titel=100, pin_text=800, pin_alt=500)
JA = ("ja", "an", "true", "1", "yes", "on")
NEIN = ("nein", "aus", "false", "0", "no", "off")


# ---------------------------------------------------------------- Grundlagen
def jetzt():
    return dt.datetime.now(TZ)


def zeit_lesen(text):
    z = dt.datetime.fromisoformat(text)
    return z if z.tzinfo else z.replace(tzinfo=TZ)


def iso(z):
    return z.astimezone(TZ).isoformat(timespec="seconds")


def anzeigen(z, mit_tag=True):
    z = z.astimezone(TZ)
    tag = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][z.weekday()]
    return (f"{tag} " if mit_tag else "") + z.strftime("%d.%m.%Y %H:%M")


def schlafen(sekunden):
    time.sleep(sekunden)


def env(name):
    return (os.environ.get(name) or "").strip()


GEHEIM = set()


def geheim(wert):
    """Merkt sich einen geheimen Wert: Er wird in allen Ausgaben durch *** ersetzt."""
    if wert:
        wert = wert.strip()
        GEHEIM.add(wert)
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::add-mask::{wert}", flush=True)
    return wert or ""


def zensiert(text):
    s = str(text)
    for g in sorted(GEHEIM, key=len, reverse=True):
        if len(g) >= 6:
            s = s.replace(g, "***")
    return re.sub(r"(access_token|refresh_token|client_secret|[?&]code)=([^&\s\"']+)", r"\1=***", s)


def log(*teile):
    print(zensiert(" ".join(str(t) for t in teile)), flush=True)


def zusammenfassung(text):
    """Schreibt Markdown in die Zusammenfassung des GitHub-Laufs (Seite „Summary“)."""
    pfad = os.environ.get("GITHUB_STEP_SUMMARY")
    if pfad:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(zensiert(text) + "\n")


def kurz_hash(wert):
    return hashlib.sha256(wert.encode()).hexdigest()[:12]


def hashtags(text):
    return re.findall(r"(?<![\w&])#\w+", text or "")


# ---------------------------------------------------------------- Internet
class ApiFehler(Exception):
    def __init__(self, status, nachricht, code=None, daten=None, art=None):
        super().__init__(zensiert(f"HTTP {status}: {nachricht}" if status else nachricht))
        self.status, self.code, self.daten, self.art = status, code, daten, art


def anfrage(methode, url, daten=None, json_daten=None, kopf=None, timeout=60, versuche=3):
    """HTTP-Anfrage mit JSON-Antwort. Wiederholt bei Netzwerk- und Serverfehlern."""
    kopf = dict(kopf or {})
    kopf.setdefault("User-Agent", "klassenzauber-autopost/1.0")
    kopf.setdefault("Accept", "application/json")
    koerper = None
    if json_daten is not None:
        koerper = json.dumps(json_daten).encode()
        kopf["Content-Type"] = "application/json"
    elif daten is not None:
        koerper = urllib.parse.urlencode(daten).encode()
        kopf["Content-Type"] = "application/x-www-form-urlencoded"
    for versuch in range(versuche):
        req = urllib.request.Request(url, data=koerper, method=methode, headers=kopf)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as antwort:
                roh = antwort.read()
                if not roh.strip():
                    return {}
                try:
                    return json.loads(roh)
                except ValueError:
                    return {"raw": roh[:300].decode("utf-8", "replace")}
        except urllib.error.HTTPError as e:
            roh = e.read() or b""
            try:
                j = json.loads(roh)
            except ValueError:
                j = {"message": roh[:300].decode("utf-8", "replace")}
            fehler = j.get("error") if isinstance(j, dict) else None
            if isinstance(fehler, dict):
                text, code = fehler.get("message") or str(fehler), fehler.get("code")
                if fehler.get("error_user_msg"):
                    text += f" ({fehler['error_user_msg']})"
            else:
                text = (j.get("message") or j.get("error_description") or fehler or str(j)) if isinstance(j, dict) else str(j)
                code = j.get("code") if isinstance(j, dict) else None
            if e.code in (429, 500, 502, 503, 504) and versuch < versuche - 1:
                schlafen(5 * (versuch + 1))
                continue
            raise ApiFehler(e.code, text, code, j)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            if versuch < versuche - 1:
                schlafen(5 * (versuch + 1))
                continue
            raise ApiFehler(0, f"Netzwerkfehler: {getattr(e, 'reason', e)}", art="netz")
    raise ApiFehler(0, "keine Antwort")


def erreichbar(url):
    """Prüft, ob eine Datei öffentlich abrufbar ist (für Instagram und Pinterest nötig)."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "klassenzauber-autopost/1.0"})
        with urllib.request.urlopen(req, timeout=30) as antwort:
            return 200 <= antwort.status < 400
    except Exception:
        return False


def medien_basis():
    basis = env("MEDIA_BASE_URL")
    if not basis:
        repo = env("GITHUB_REPOSITORY")
        if "/" not in repo:
            return ""
        besitzer, name = repo.split("/", 1)
        basis = f"https://{besitzer.lower()}.github.io/{name}/"
    return basis if basis.endswith("/") else basis + "/"


def medien_url(pfad):
    return medien_basis() + urllib.parse.quote(pfad)


# ---------------------------------------------------------------- Dateien
def json_laden(pfad, standard=None):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return standard


def status_laden(pfad=None):
    st = json_laden(pfad or STATUS_DATEI, {}) or {}
    for schluessel in ("start", "posts", "inhalte", "letzter_post", "tokens", "issues", "boards", "wochenplan", "pause"):
        st.setdefault(schluessel, {})
    st.setdefault("version", 1)
    st.setdefault("heartbeat", None)
    return st


def status_schreiben(st, pfad=None):
    with open(pfad or STATUS_DATEI, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def links_laden(pfad=None):
    """links.txt: Zeilen wie „03 Escape Room = https://eduki.com/…“. Schlüssel = erstes Wort."""
    links = {}
    try:
        with open(pfad or LINKS_DATEI, encoding="utf-8-sig") as f:
            zeilen = f.read().splitlines()
    except FileNotFoundError:
        return links
    for zeile in zeilen:
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#") or "=" not in zeile:
            continue
        links_teil, wert = zeile.split("=", 1)
        woerter = links_teil.split()
        wert = wert.strip().strip("<>\"'")
        if woerter and wert:
            links[woerter[0].lower()] = wert
    return links


def link_fuer(post, links):
    schluessel = (post.get("pinterest") or {}).get("link") or post.get("produkt") or "shop"
    return links.get(str(schluessel).lower()) or links.get("shop")


def git(*args):
    return subprocess.run(["git", *args], cwd=WURZEL, capture_output=True, text=True)


def sichern(st, nachricht):
    """state.json schreiben und (in GitHub Actions) ins Repository übertragen."""
    status_schreiben(st)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", "state.json")
    if git("diff", "--cached", "--quiet").returncode == 0:
        return
    git("commit", "-q", "-m", nachricht)
    zweig = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    for versuch in range(5):
        r = git("push", "-q", "origin", f"HEAD:{zweig}")
        if r.returncode == 0:
            return
        log(f"Speichern klappt noch nicht ({zensiert(r.stderr.strip())[:200]}) – neuer Versuch …")
        # Inzwischen wurde etwas geändert (z. B. links.txt im Browser): neu holen, Status erneut schreiben.
        git("fetch", "-q", "origin", zweig)
        git("reset", "-q", "--hard", f"origin/{zweig}")
        status_schreiben(st)
        git("add", "state.json")
        if git("diff", "--cached", "--quiet").returncode != 0:
            git("commit", "-q", "-m", nachricht)
        schlafen(3 * (versuch + 1))
    raise RuntimeError("state.json konnte nicht gespeichert werden (git push fehlgeschlagen)")


def pat_pruefen():
    """Darf GH_PAT die Secrets dieses Repositorys lesen? (Voraussetzung, um sie zu speichern.)"""
    pat, repo = geheim(env("GH_PAT")), env("GITHUB_REPOSITORY")
    if not (pat and repo):
        return False
    try:
        anfrage("GET", f"https://api.github.com/repos/{repo}/actions/secrets/public-key", versuche=2,
                kopf={"Authorization": f"Bearer {pat}", "Accept": "application/vnd.github+json"})
        return True
    except ApiFehler:
        return False


def secret_setzen(name, wert):
    """Speichert einen erneuerten Zugang als GitHub-Secret (braucht das Secret GH_PAT)."""
    pat, repo = geheim(env("GH_PAT")), env("GITHUB_REPOSITORY")
    if not (pat and repo and wert):
        return False
    umgebung = dict(os.environ, GH_TOKEN=pat)
    try:
        r = subprocess.run(["gh", "secret", "set", name, "--repo", repo], input=wert, text=True,
                           capture_output=True, env=umgebung, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        log(f"Secret {name} konnte nicht gespeichert werden: {e}")
        return False
    if r.returncode != 0:
        log(f"Secret {name} konnte nicht gespeichert werden: {zensiert(r.stderr.strip())[:300]}")
        return False
    return True


# ---------------------------------------------------------------- GitHub (Issues als Benachrichtigung)
class GitHub:
    API = "https://api.github.com"

    def __init__(self):
        self.repo, self.token = env("GITHUB_REPOSITORY"), env("GITHUB_TOKEN")

    @property
    def aktiv(self):
        return bool(self.repo and self.token)

    def _kopf(self):
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def issue(self, titel, text):
        if not self.aktiv:
            log(f"[Hinweis] {titel}")
            return None
        j = anfrage("POST", f"{self.API}/repos/{self.repo}/issues",
                    json_daten={"title": titel, "body": zensiert(text)}, kopf=self._kopf())
        return j.get("number")

    def schliessen(self, nummer):
        if self.aktiv and nummer:
            anfrage("PATCH", f"{self.API}/repos/{self.repo}/issues/{nummer}",
                    json_daten={"state": "closed", "state_reason": "completed"}, kopf=self._kopf())

    def workflow_aktivieren(self, datei="autopost.yml"):
        """Hält den Zeitplan aktiv (GitHub pausiert Zeitpläne nach 60 Tagen ohne Aktivität)."""
        if self.aktiv:
            anfrage("PUT", f"{self.API}/repos/{self.repo}/actions/workflows/{datei}/enable",
                    json_daten={}, kopf=self._kopf())


def melden(st, gh, schluessel, titel, text, jetzt_):
    """Öffnet ein Issue (GitHub schickt dir dann eine Benachrichtigung) – höchstens alle 7 Tage pro Thema."""
    alt = st["issues"].get(schluessel)
    if alt and jetzt_ - zeit_lesen(alt["zeit"]) < ISSUE_ABSTAND:
        return
    log(f"📣 {titel}")
    try:
        nummer = gh.issue(titel, text + "\n\n---\n_Automatisch erstellt vom Klassenzauber Auto-Posting. "
                                         "Schließe das Issue, wenn alles erledigt ist._")
    except ApiFehler as f:
        log(f"Issue konnte nicht erstellt werden: {f}")
        nummer = None
    st["issues"][schluessel] = {"zeit": iso(jetzt_), "nr": nummer}


# ---------------------------------------------------------------- Instagram
class Instagram:
    """Instagram API mit Instagram-Login (graph.instagram.com)."""

    def __init__(self, token, nutzer_id=None, version=None):
        self.token = geheim(token)
        self.uid = (nutzer_id or "").strip() or None
        self.basis = f"https://graph.instagram.com/{version or IG_VERSION}"

    @property
    def schluessel(self):
        return self.token

    def get(self, pfad, **parameter):
        parameter["access_token"] = self.token
        return anfrage("GET", f"{self.basis}/{pfad}?{urllib.parse.urlencode(parameter)}")

    def post(self, pfad, versuche=3, **daten):
        daten["access_token"] = self.token
        return anfrage("POST", f"{self.basis}/{pfad}", daten=daten, versuche=versuche)

    def konto(self):
        j = self.get("me", fields="user_id,username")
        if not self.uid:
            self.uid = str(j.get("user_id") or j.get("id"))
        return j

    def bereit(self):
        if not self.uid:
            self.konto()

    def erneuern(self):
        j = anfrage("GET", "https://graph.instagram.com/refresh_access_token?" +
                    urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": self.token}))
        return geheim(j.get("access_token"))

    def container(self, **daten):
        return self.post(f"{self.uid}/media", **daten)["id"]

    def warten(self, container_id, max_sekunden):
        for _ in range(max(1, max_sekunden // 10)):
            j = self.get(container_id, fields="status_code,status")
            status = j.get("status_code")
            if status in ("FINISHED", "PUBLISHED"):
                return
            if status in ("ERROR", "EXPIRED"):
                raise ApiFehler(0, f"Instagram konnte die Datei nicht verarbeiten ({status}: {j.get('status', '')})")
            schlafen(10)
        raise ApiFehler(0, "Instagram hat die Datei nicht rechtzeitig verarbeitet (Zeitüberschreitung)")

    def schon_gepostet(self, text):
        """Schutz vor Doppelposts: Steht der Text schon unter einem der letzten Beiträge?"""
        anfang = norm(text)[:100]
        if not anfang:
            return None
        j = self.get(f"{self.uid}/media", fields="id,caption,permalink,timestamp", limit=10)
        for m in j.get("data", []):
            if norm(m.get("caption"))[:100] == anfang:
                return m.get("id"), m.get("permalink")
        return None

    def posten(self, post, url):
        typ, text = post["typ"], post.get("text", "")
        if typ == "bild":
            cid = self.container(image_url=url(post["medien"][0]), caption=text)
            self.warten(cid, 120)
        elif typ == "karussell":
            kinder = [self.container(image_url=url(m), is_carousel_item="true") for m in post["medien"]]
            for k in kinder:
                self.warten(k, 120)
            cid = self.container(media_type="CAROUSEL", children=",".join(kinder), caption=text)
            self.warten(cid, 120)
        elif typ == "reel":
            daten = dict(media_type="REELS", video_url=url(post["medien"][0]), caption=text, share_to_feed="true")
            if post.get("titelbild"):
                daten["cover_url"] = url(post["titelbild"])
            cid = self.container(**daten)
            self.warten(cid, 600)
        else:
            raise ApiFehler(0, f"Unbekannter Instagram-Typ „{typ}“")
        mid = self.post(f"{self.uid}/media_publish", versuche=1, creation_id=cid)["id"]
        try:
            link = self.get(mid, fields="permalink").get("permalink")
        except ApiFehler:
            link = None
        return mid, link


def norm(text):
    return re.sub(r"\s+", " ", text or "").strip()


# ---------------------------------------------------------------- Pinterest
class Pinterest:
    """Pinterest API v5. Entweder PINTEREST_TOKEN oder (App-ID + App-Secret + Refresh-Token)."""

    def __init__(self):
        self.basis = (env("PINTEREST_API_BASE") or "https://api.pinterest.com").rstrip("/") + "/v5"
        self.app_id = env("PINTEREST_APP_ID")
        self.app_secret = geheim(env("PINTEREST_APP_SECRET"))
        self.refresh = geheim(env("PINTEREST_REFRESH_TOKEN"))
        self.direkt = geheim(env("PINTEREST_TOKEN"))
        self._token = None
        self.neuer_refresh = None
        self.refresh_sekunden = None

    @staticmethod
    def konfiguriert():
        return bool(env("PINTEREST_TOKEN") or (env("PINTEREST_REFRESH_TOKEN") and env("PINTEREST_APP_ID")
                                               and env("PINTEREST_APP_SECRET")))

    @property
    def schluessel(self):
        return self.refresh or self.direkt

    def basic(self):
        return "Basic " + base64.b64encode(f"{self.app_id}:{self.app_secret}".encode()).decode()

    def token(self):
        if self._token:
            return self._token
        if self.refresh and self.app_id and self.app_secret:
            j = anfrage("POST", f"{self.basis}/oauth/token", kopf={"Authorization": self.basic()},
                        daten={"grant_type": "refresh_token", "refresh_token": self.refresh})
            self._token = geheim(j["access_token"])
            if j.get("refresh_token") and j["refresh_token"] != self.refresh:
                self.neuer_refresh = geheim(j["refresh_token"])
                self.refresh_sekunden = j.get("refresh_token_expires_in")
        else:
            self._token = self.direkt
        return self._token

    def api(self, methode, pfad, **kw):
        kopf = {"Authorization": f"Bearer {self.token()}"}
        return anfrage(methode, f"{self.basis}/{pfad}", kopf=kopf, **kw)

    def konto(self):
        return self.api("GET", "user_account")

    def boards(self):
        alle, lesezeichen = {}, None
        for _ in range(20):
            q = {"page_size": 100}
            if lesezeichen:
                q["bookmark"] = lesezeichen
            j = self.api("GET", "boards?" + urllib.parse.urlencode(q))
            for b in j.get("items", []):
                alle[b["name"]] = b["id"]
            lesezeichen = j.get("bookmark")
            if not lesezeichen:
                break
        return alle

    def board_id(self, name, beschreibung, cache):
        if name in cache:
            return cache[name]
        for n, i in self.boards().items():
            cache[n] = i
        for n, i in cache.items():
            if n.strip().lower() == name.strip().lower():
                return i
        j = self.api("POST", "boards", json_daten={"name": name, "description": beschreibung[:500], "privacy": "PUBLIC"},
                     versuche=1)
        cache[name] = j["id"]
        log(f"Pinterest-Board „{name}“ angelegt.")
        return j["id"]

    def schon_gepinnt(self, titel):
        j = self.api("GET", "pins?page_size=25")
        for p in j.get("items", []):
            if norm(p.get("title")) == norm(titel):
                return p["id"], f"https://www.pinterest.com/pin/{p['id']}/"
        return None

    def posten(self, post, url, ziel, cache, beschreibungen, wiederholung=False):
        p = post["pinterest"]
        if wiederholung:
            treffer = self.schon_gepinnt(p["titel"][:GRENZEN["pin_titel"]])
            if treffer:
                return treffer
        daten = {"title": p["titel"][:GRENZEN["pin_titel"]], "description": p["beschreibung"][:GRENZEN["pin_text"]],
                 "alt_text": (p.get("alt") or "")[:GRENZEN["pin_alt"]],
                 "media_source": {"source_type": "image_url", "url": url(post["medien"][0])}}
        if ziel:
            daten["link"] = ziel
        for versuch in range(2):
            daten["board_id"] = self.board_id(p["board"], beschreibungen.get(p["board"], ""), cache)
            try:
                j = self.api("POST", "pins", json_daten=daten, versuche=1)
                return j["id"], f"https://www.pinterest.com/pin/{j['id']}/"
            except ApiFehler as f:
                # Board wurde gelöscht oder umbenannt? Dann Board neu suchen und noch einmal.
                if versuch == 0 and f.status in (400, 404) and "board" in str(f).lower():
                    cache.pop(p["board"], None)
                    continue
                raise


# ---------------------------------------------------------------- Zeitplan-Logik
def geplante_zeit(post, st):
    """Zeitpunkt eines Posts: fest (zeit) oder relativ zum Start der Plattform (start_stunden)."""
    if "zeit" in post:
        return zeit_lesen(post["zeit"])
    start = st["start"].get(post["plattform"])
    if not start:
        return None
    return zeit_lesen(start) + dt.timedelta(hours=float(post["start_stunden"]))


def ruhezeit(jetzt_):
    stunde = jetzt_.astimezone(TZ).hour
    return stunde >= RUHE_AB or stunde < RUHE_BIS


def pausiert(st, plattform, jetzt_, schluessel):
    p = st["pause"].get(plattform)
    if not p:
        return False
    if p.get("hash") and schluessel and p["hash"] != kurz_hash(schluessel):
        st["pause"].pop(plattform, None)      # neuer Zugang eingetragen → sofort weiter
        return False
    if jetzt_ >= zeit_lesen(p["bis"]):
        st["pause"].pop(plattform, None)
        return False
    return True


def markieren(st, post, status, **mehr):
    e = st["posts"].setdefault(post["id"], {"plattform": post["plattform"], "versuche": 0})
    e.update(status=status, **mehr)
    return e


def gepostet_heute(st, plattform, jetzt_):
    heute = jetzt_.astimezone(TZ).date()
    return sum(1 for e in st["posts"].values() if e.get("plattform") == plattform and e.get("status") == "gepostet"
               and zeit_lesen(e["zeit"]).astimezone(TZ).date() == heute)


def naechster(plan, st, plattform, jetzt_):
    """Sucht den nächsten fälligen Post. Gibt (post, None) oder (None, grund) zurück."""
    if ruhezeit(jetzt_):
        return None, f"Nachtruhe ({RUHE_AB}–{RUHE_BIS} Uhr)"
    letzter = st["letzter_post"].get(plattform)
    if letzter and jetzt_ - zeit_lesen(letzter) < ABSTAND[plattform]:
        return None, "Mindestabstand zum letzten Post"
    if gepostet_heute(st, plattform, jetzt_) >= PRO_TAG[plattform]:
        return None, "Tageslimit erreicht"
    start = zeit_lesen(st["start"][plattform])
    kandidaten = []
    for p in plan["posts"]:
        if p["plattform"] != plattform or p.get("manuell") or p.get("aus"):
            continue
        e = st["posts"].get(p["id"])
        if e and e.get("status") in ("gepostet", "fehlgeschlagen", "verpasst", "übersprungen"):
            continue
        if e and e.get("letzter_versuch") and jetzt_ - zeit_lesen(e["letzter_versuch"]) < VERSUCH_PAUSE:
            continue
        z = geplante_zeit(p, st)
        if z is None or z > jetzt_:
            continue
        if "zeit" in p:
            if z < start - VERPASST_NACH:
                continue                        # lag vor dem Start – gehört nicht dazu
            if jetzt_ - z > VERPASST_NACH:
                markieren(st, p, "verpasst", grund="mehr als 36 Stunden überfällig", zeit=iso(jetzt_))
                continue
        kandidaten.append(((0 if "start_stunden" in p else 1), z, p["id"], p))
    kandidaten.sort(key=lambda k: k[:3])
    for _, _, _, p in kandidaten:
        zuletzt = st["inhalte"].get(f"{plattform}:{p['inhalt_id']}")
        if zuletzt and jetzt_ - zeit_lesen(zuletzt) < DOPPELT_SPERRE[plattform]:
            markieren(st, p, "übersprungen", zeit=iso(jetzt_),
                      grund=f"gleicher Inhalt wurde am {zeit_lesen(zuletzt):%d.%m.%Y} schon gepostet")
            continue
        return p, None
    return None, "nichts fällig"


def fehlerart(plattform, f):
    if f.art:
        return f.art
    text = str(f).lower()
    if plattform == "instagram":
        if f.code == 190 or "access token" in text and ("expired" in text or "invalid" in text):
            return "token"
        if f.code in (4, 17, 32, 613) or f.status == 429:
            return "limit"
        if f.code == 10 or (isinstance(f.code, int) and 200 <= f.code < 300):
            return "rechte"
    else:
        if f.status == 401:
            return "token"
        if f.status == 429:
            return "limit"
        if f.status == 403:
            return "zugang"
    return "fehler"


TOKEN_HILFE = {
    "instagram": "Erzeuge im Meta-Entwicklerportal einen neuen Zugangstoken (ANLEITUNG.md, Teil C, Schritte 5–6) "
                 "und speichere ihn als Secret `IG_TOKEN` (Settings → Secrets and variables → Actions → IG_TOKEN → Update).",
    "pinterest": "Verbinde Pinterest neu (ANLEITUNG.md, Teil G) oder trage einen neuen `PINTEREST_TOKEN` als Secret ein.",
}


def fehler_behandeln(post, e, f, st, gh, jetzt_, schluessel):
    plattform = post["plattform"]
    art = fehlerart(plattform, f)
    log(f"⚠️ {NAMEN[plattform]}: „{post['titel']}“ – {f}")
    e["fehler"] = zensiert(str(f))[:300]
    if art == "token":
        st["pause"][plattform] = {"bis": iso(jetzt_ + dt.timedelta(hours=6)), "hash": kurz_hash(schluessel or "-")}
        melden(st, gh, f"{plattform}_token", f"🔑 {NAMEN[plattform]}-Zugang funktioniert nicht mehr",
               f"Beim Posten auf {NAMEN[plattform]} kam diese Meldung:\n\n> {f}\n\n**So behebst du es:** {TOKEN_HILFE[plattform]}\n\n"
               "Bis dahin pausiert das Posten auf dieser Plattform. Sobald der neue Zugang gespeichert ist, geht es automatisch weiter.", jetzt_)
        return
    if art == "limit":                           # zu viele Anfragen: eine Stunde Pause, dann weiter
        st["pause"][plattform] = {"bis": iso(jetzt_ + dt.timedelta(hours=1))}
        return
    if art == "netz":                            # beim nächsten Lauf einfach erneut versuchen
        return
    if art == "medien":
        st["pause"][plattform] = {"bis": iso(jetzt_ + dt.timedelta(hours=2))}
        melden(st, gh, "medien", "🖼️ Bilder/Videos sind nicht erreichbar",
               f"Instagram und Pinterest holen die Bilder von deiner GitHub-Pages-Seite ({medien_basis()}). "
               f"Diese Datei war nicht erreichbar:\n\n> {f}\n\n**Prüfe:** Settings → Pages → Branch `main` / `(root)` ist "
               "eingestellt und die Seite öffnet sich im Browser. Nach dem Aktivieren dauert es 1–2 Minuten.", jetzt_)
        return
    if art == "zugang":
        st["pause"][plattform] = {"bis": iso(jetzt_ + dt.timedelta(days=7)), "hash": kurz_hash(schluessel or "-")}
        melden(st, gh, "pinterest_zugang", "📌 Pinterest erlaubt das automatische Posten noch nicht",
               f"Pinterest hat die Anfrage abgelehnt:\n\n> {f}\n\nNeue Pinterest-Apps haben oft nur „Trial access“. "
               "Für echte Pins brauchst du „Standard access“ (im Pinterest-Entwicklerportal beantragen, ANLEITUNG.md Teil G). "
               "Bis dahin kannst du die Pins monatlich per CSV-Datei hochladen – Button im Redaktionsplan. "
               "Das automatische Posten auf Pinterest pausiert 7 Tage und versucht es dann erneut.", jetzt_)
        return
    e["versuche"] = e.get("versuche", 0) + 1
    e["letzter_versuch"] = iso(jetzt_)
    if art == "rechte":
        melden(st, gh, f"{plattform}_rechte", f"🔒 {NAMEN[plattform]}: Berechtigung fehlt",
               f"> {f}\n\nPrüfe im Meta-Entwicklerportal, ob die Berechtigungen `instagram_business_basic` und "
               "`instagram_business_content_publish` aktiviert sind, und erzeuge danach einen neuen Token (ANLEITUNG.md, Teil C).", jetzt_)
    if e["versuche"] >= MAX_VERSUCHE:
        e["status"] = "fehlgeschlagen"
        melden(st, gh, f"post_{post['id']}", f"❌ Post nicht veröffentlicht: {post['titel']}",
               f"Der Post `{post['id']}` ({NAMEN[plattform]}) ist {MAX_VERSUCHE}-mal fehlgeschlagen.\n\nLetzte Meldung:\n\n> {f}\n\n"
               f"**Erneut versuchen:** Actions → „Klassenzauber Auto-Posting“ → Run workflow → modus `einzeln`, post_id `{post['id']}`.\n"
               "Oder einfach ignorieren – die übrigen Posts laufen normal weiter.", jetzt_)


def medien_pruefen(post):
    for pfad in post["medien"] + ([post["titelbild"]] if post.get("titelbild") else []):
        url = medien_url(pfad)
        if not erreichbar(url):
            if erreichbar(medien_basis() + "plan.json"):
                raise ApiFehler(0, f"Datei fehlt auf der Seite: {url}")
            raise ApiFehler(0, f"nicht erreichbar: {url}", art="medien")


def veroeffentlichen(post, api, st, links, gh, jetzt_, beschreibungen):
    plattform = post["plattform"]
    e = st["posts"].setdefault(post["id"], {"plattform": plattform, "versuche": 0})
    e.setdefault("status", "offen")
    wiederholung = e.get("versuche", 0) > 0 or "fehler" in e
    try:
        medien_pruefen(post)
        if plattform == "instagram":
            api.bereit()
            treffer = api.schon_gepostet(post.get("text", ""))
            if treffer:
                log("Dieser Beitrag ist schon auf Instagram – er wird nur als erledigt eingetragen.")
                mid, link = treffer
            else:
                mid, link = api.posten(post, medien_url)
        else:
            mid, link = api.posten(post, medien_url, link_fuer(post, links), st["boards"], beschreibungen, wiederholung)
    except ApiFehler as f:
        fehler_behandeln(post, e, f, st, gh, jetzt_, api.schluessel)
        return False
    zeit = iso(jetzt_)
    e.update(status="gepostet", zeit=zeit, link=link, extern=mid)
    for k in ("fehler", "letzter_versuch", "grund"):
        e.pop(k, None)
    st["inhalte"][f"{plattform}:{post['inhalt_id']}"] = zeit
    st["letzter_post"][plattform] = zeit
    log(f"✅ {NAMEN[plattform]}: „{post['titel']}“ veröffentlicht {link or ''}")
    zusammenfassung(f"- ✅ **{NAMEN[plattform]}:** {post['titel']} {('– ' + link) if link else ''}")
    return True


# ---------------------------------------------------------------- Wartung
def pause_aktiv():
    return env("PAUSE").lower() in JA


PAT_HILFE = ("Das Secret `GH_PAT` ist abgelaufen oder hat nicht das Recht „Secrets: Read and write“. Erstelle einen neuen "
             "Fine-grained Token (ANLEITUNG.md, Teil F) und speichere ihn unter Settings → Secrets and variables → Actions → "
             "`GH_PAT` → Update.")


def ig_token_pflegen(ig, st, gh, jetzt_):
    """Erneuert den Instagram-Zugang alle 7 Tage (mit GH_PAT) bzw. erinnert rechtzeitig vor dem Ablauf."""
    t = st["tokens"].setdefault("instagram", {})
    h = kurz_hash(ig.token)
    if t.get("hash") != h:
        t.clear()
        t.update(hash=h, seit=iso(jetzt_))
    bezug = zeit_lesen(t.get("erneuert") or t["seit"])
    if env("GH_PAT") and jetzt_ - bezug >= IG_ERNEUERN_NACH:
        versuch = t.get("versuch")
        if not versuch or jetzt_ - zeit_lesen(versuch) >= dt.timedelta(hours=12):
            t["versuch"] = iso(jetzt_)
            neu = None
            try:
                neu = ig.erneuern()
            except ApiFehler as f:
                log(f"Instagram-Zugang konnte nicht erneuert werden: {f}")
            if neu and secret_setzen("IG_TOKEN", neu):
                ig.token = neu
                t.clear()
                t.update(hash=kurz_hash(neu), seit=iso(jetzt_), erneuert=iso(jetzt_))
                log("🔄 Instagram-Zugang erneuert (wieder 60 Tage gültig).")
                return
            if neu:
                melden(st, gh, "gh_pat", "🔑 Zugang konnte nicht automatisch erneuert werden",
                       f"{PAT_HILFE}\n\nBis dahin erinnert dich das Auto-Posting rechtzeitig, bevor der Instagram-Zugang abläuft.", jetzt_)
    ablauf = bezug + IG_LAUFZEIT
    if jetzt_ >= ablauf - ERINNERN_VOR:
        melden(st, gh, "ig_token_ablauf", "⏰ Instagram-Zugang läuft bald ab",
               f"Dein Instagram-Token läuft voraussichtlich am **{ablauf:%d.%m.%Y}** ab.\n\n{TOKEN_HILFE['instagram']}\n\n"
               "**Tipp:** Mit dem Secret `GH_PAT` erneuert sich der Zugang automatisch und diese Erinnerung entfällt "
               "(ANLEITUNG.md, Teil F).", jetzt_)


def pin_token_pflegen(pin, st, gh, jetzt_):
    t = st["tokens"].setdefault("pinterest", {})
    schluessel = pin.schluessel
    if not schluessel:
        return
    h = kurz_hash(schluessel)
    if t.get("hash") != h:
        t.clear()
        t.update(hash=h, seit=iso(jetzt_), art="refresh" if pin.refresh else "token")
    if pin.neuer_refresh:
        if secret_setzen("PINTEREST_REFRESH_TOKEN", pin.neuer_refresh):
            t.update(hash=kurz_hash(pin.neuer_refresh), seit=iso(jetzt_))
            t.pop("laeuft_ab", None)
            if pin.refresh_sekunden:
                t["laeuft_ab"] = iso(jetzt_ + dt.timedelta(seconds=int(pin.refresh_sekunden)))
            log("🔄 Pinterest-Zugang erneuert.")
        else:
            melden(st, gh, "gh_pat", "🔑 Zugang konnte nicht automatisch erneuert werden", PAT_HILFE, jetzt_)
    if t.get("laeuft_ab"):
        ablauf = zeit_lesen(t["laeuft_ab"])
    else:
        ablauf = zeit_lesen(t["seit"]) + (PIN_REFRESH_LAUFZEIT if t.get("art") == "refresh" else PIN_LAUFZEIT)
    if jetzt_ >= ablauf - ERINNERN_VOR:
        melden(st, gh, "pinterest_token_ablauf", "⏰ Pinterest-Zugang läuft bald ab",
               f"Dein Pinterest-Zugang läuft voraussichtlich am **{ablauf:%d.%m.%Y}** ab.\n\n{TOKEN_HILFE['pinterest']}", jetzt_)


def wartung(plan, st, gh, jetzt_, apis):
    hb = st.get("heartbeat")
    if not hb or jetzt_ - zeit_lesen(hb) >= HERZSCHLAG:
        st["heartbeat"] = iso(jetzt_)
        try:
            gh.workflow_aktivieren()
        except ApiFehler as f:
            log(f"Zeitplan konnte nicht bestätigt werden: {f}")
    feste = [zeit_lesen(p["zeit"]) for p in plan["posts"] if "zeit" in p and p["plattform"] in apis]
    if feste and max(feste) - jetzt_ < dt.timedelta(days=30):
        melden(st, gh, "plan_ende", "📆 Der Redaktionsplan endet bald",
               f"Der letzte geplante Post ist am **{max(feste):%d.%m.%Y}**. Lass dir einen neuen Plan erzeugen "
               "(z. B. Claude bitten: „Erzeuge einen neuen Redaktionsplan für klassenzauber-posts“) "
               "und ersetze damit `plan.json`.", jetzt_)
    if "instagram" in apis:
        ig_token_pflegen(apis["instagram"], st, gh, jetzt_)


def wochenplan(plan, st, gh, jetzt_, apis):
    """Montags (bzw. beim ersten Lauf der Woche) ein Issue mit dem Wochenplan und den TikTok-Aufgaben."""
    schalter = env("WOCHENPLAN").lower()
    if schalter in NEIN or not gh.aktiv or (not apis and schalter not in JA):
        return
    lokal = jetzt_.astimezone(TZ)
    if lokal.hour < 6:
        return
    jahr, woche, _ = lokal.isocalendar()
    kennung = f"{jahr}-W{woche:02d}"
    if st["wochenplan"].get("woche") == kennung:
        return
    montag = (lokal - dt.timedelta(days=lokal.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    ende = montag + dt.timedelta(days=7)
    auto, tiktok = [], []
    for p in plan["posts"]:
        if p.get("aus") or (st["posts"].get(p["id"], {}).get("status") in ("gepostet", "verpasst", "übersprungen")):
            continue
        z = geplante_zeit(p, st)
        if z is None or not (lokal - dt.timedelta(hours=1) <= z < ende):
            continue
        if p.get("manuell"):
            tiktok.append((z, p))
        elif p["plattform"] in apis:
            auto.append((z, p))
    if not auto and not tiktok:
        st["wochenplan"] = {"woche": kennung, "nr": st["wochenplan"].get("nr")}
        return
    basis = medien_basis()
    zeilen = [f"## 📅 Wochenplan KW {woche} ({montag:%d.%m.} – {(ende - dt.timedelta(days=1)):%d.%m.%Y})", ""]
    if auto:
        zeilen += ["### 🤖 Läuft automatisch", "", "| Wann | Wo | Was |", "|---|---|---|"]
        for z, p in sorted(auto, key=lambda x: x[0]):
            zeilen.append(f"| {anzeigen(z)} | {NAMEN[p['plattform']]} | {p['titel']} |")
        zeilen.append("")
    if tiktok:
        zeilen += ["### 📱 TikTok – bitte selbst posten", "",
                   "So geht's: Video bzw. Bilder herunterladen → TikTok öffnen → „+“ → hochladen → Text einfügen → posten.", ""]
        for z, p in sorted(tiktok, key=lambda x: x[0]):
            zeilen.append(f"**{anzeigen(z)} – {p['titel']}**")
            if p["typ"] == "video":
                zeilen.append(f"Video: [herunterladen]({basis}{p['medien'][0]})")
            else:
                zeilen.append("Bilder (in dieser Reihenfolge): " +
                              " · ".join(f"[{i}]({basis}{m})" for i, m in enumerate(p["medien"], 1)))
            zeilen += ["Text zum Kopieren:", "```", p.get("text", ""), "```", ""]
    zeilen.append(f"Den ganzen Plan siehst du hier: {basis}")
    titel = f"📅 Wochenplan KW {woche}: {len(auto)} automatische Posts" + (f", {len(tiktok)} TikTok zum Selbst-Posten" if tiktok else "")
    try:
        nummer = gh.issue(titel, "\n".join(zeilen) + "\n\n_Dieses Issue wird nächste Woche automatisch geschlossen._")
        alt = st["wochenplan"].get("nr")
        if alt:
            try:
                gh.schliessen(alt)
            except ApiFehler:
                pass
        st["wochenplan"] = {"woche": kennung, "nr": nummer}
    except ApiFehler as f:
        log(f"Wochenplan-Issue konnte nicht erstellt werden: {f}")


# ---------------------------------------------------------------- Modi
def apis_laden():
    apis = {}
    if env("IG_TOKEN"):
        apis["instagram"] = Instagram(env("IG_TOKEN"), env("IG_USER_ID"), env("IG_API_VERSION") or None)
    if Pinterest.konfiguriert():
        apis["pinterest"] = Pinterest()
    return apis


def posten(plan, st, links, apis, gh, jetzt_):
    wartung(plan, st, gh, jetzt_, apis)
    if pause_aktiv():
        log("⏸ Pause ist aktiv (Variable PAUSE) – es wird nichts gepostet.")
        zusammenfassung("⏸ Pause aktiv – nichts gepostet.")
        return 0
    if not apis:
        log("Noch keine Plattform verbunden – siehe ANLEITUNG.md (Teil C: Instagram, Teil G: Pinterest).")
        wochenplan(plan, st, gh, jetzt_, apis)
        return 0
    if not links.get("shop"):
        log("Noch kein Shop-Link in links.txt – es wird erst gepostet, wenn er eingetragen ist.")
        melden(st, gh, "shop_link", "🔗 Bitte trage deinen eduki-Shop-Link ein",
               "Das Auto-Posting ist verbunden, wartet aber noch auf deinen eduki-Shop-Link. Öffne `links.txt`, klicke auf den Stift, "
               "trage hinter `shop =` die Adresse deines eduki-Shops ein und klicke auf „Commit changes“. "
               "Danach startet das Posten automatisch mit dem Startpaket.", jetzt_)
        return 0
    wochenplan(plan, st, gh, jetzt_, apis)
    for plattform in PLATTFORMEN:
        api = apis.get(plattform)
        if not api:
            continue
        if pausiert(st, plattform, jetzt_, api.schluessel):
            log(f"{NAMEN[plattform]}: pausiert bis {anzeigen(zeit_lesen(st['pause'][plattform]['bis']))}")
            continue
        if plattform not in st["start"]:
            st["start"][plattform] = iso(jetzt_)
            log(f"🚀 {NAMEN[plattform]} ist ab jetzt aktiv – das Startpaket beginnt.")
        post, grund = naechster(plan, st, plattform, jetzt_)
        if not post:
            log(f"{NAMEN[plattform]}: {grund}")
            continue
        veroeffentlichen(post, api, st, links, gh, jetzt_, plan.get("boards", {}))
        sichern(st, f"{NAMEN[plattform]}: {post['id']}")
    if "pinterest" in apis:
        pin_token_pflegen(apis["pinterest"], st, gh, jetzt_)
    return 0


def einzeln(plan, st, links, apis, gh, jetzt_, post_id):
    post = next((p for p in plan["posts"] if p["id"] == post_id), None)
    if not post:
        log(f"❌ Einen Post mit der ID „{post_id}“ gibt es im Plan nicht. Die IDs stehen im Redaktionsplan.")
        return 1
    if post.get("manuell"):
        log("Dieser Post ist zum Selbst-Posten gedacht (TikTok) und kann nicht automatisch veröffentlicht werden.")
        return 1
    api = apis.get(post["plattform"])
    if not api:
        log(f"❌ {NAMEN[post['plattform']]} ist noch nicht verbunden.")
        return 1
    e = st["posts"].get(post_id)
    if e and e.get("status") == "gepostet":
        log(f"Schon veröffentlicht am {anzeigen(zeit_lesen(e['zeit']))}: {e.get('link') or ''}")
        return 0
    if e:
        e.update(status="offen", versuche=0)
        e.pop("letzter_versuch", None)
    st["start"].setdefault(post["plattform"], iso(jetzt_))
    ok = veroeffentlichen(post, api, st, links, gh, jetzt_, plan.get("boards", {}))
    sichern(st, f"{NAMEN[post['plattform']]}: {post['id']} (manuell)")
    return 0 if ok else 1


def kommende(plan, st, plattform, jetzt_, anzahl=6):
    liste = []
    for p in plan["posts"]:
        if p["plattform"] != plattform or p.get("aus") or st["posts"].get(p["id"], {}).get("status") in (
                "gepostet", "verpasst", "übersprungen", "fehlgeschlagen"):
            continue
        z = geplante_zeit(p, st)
        if z is None:
            liste.append((jetzt_ + dt.timedelta(hours=float(p.get("start_stunden", 0))), p, True))
        elif z >= jetzt_ - VERPASST_NACH:
            liste.append((z, p, False))
    liste.sort(key=lambda x: x[0])
    return liste[:anzahl]


def testlauf(plan, st, links, apis, jetzt_):
    ok, zeilen = True, ["## 🔎 Testlauf", ""]
    basis = medien_basis()
    if basis:
        if erreichbar(basis + "plan.json"):
            zeilen.append(f"- ✅ GitHub Pages erreichbar: {basis}")
        else:
            zeilen.append(f"- ❌ GitHub Pages nicht erreichbar ({basis}) – ANLEITUNG.md, Teil A, Schritt 4")
            ok = False
    if links.get("shop"):
        zeilen.append("- ✅ Shop-Link ist eingetragen")
    else:
        zeilen.append("- ⚠️ Noch kein Shop-Link in `links.txt` – vorher wird nichts gepostet")
    ohne = sorted({str(p["pinterest"].get("link")).lower() for p in plan["posts"] if p.get("pinterest") and p["pinterest"].get("link")}
                  - set(links))
    if ohne:
        zeilen.append(f"- ℹ️ Noch ohne eigenen eduki-Link (Pins verlinken dann auf den Shop): {', '.join(ohne)}")
    if "instagram" in apis:
        ig = apis["instagram"]
        try:
            j = ig.konto()
            zeilen.append(f"- ✅ Instagram verbunden als **@{j.get('username', '?')}**")
        except ApiFehler as f:
            zeilen.append(f"- ❌ Instagram: {f}")
            ok = False
    else:
        zeilen.append("- ➖ Instagram noch nicht verbunden (Secret `IG_TOKEN` fehlt)")
    if "pinterest" in apis:
        pin = apis["pinterest"]
        try:
            j = pin.konto()
            boards = pin.boards()
            fehlen = [b for b in plan.get("boards", {}) if b.lower() not in {n.lower() for n in boards}]
            zeilen.append(f"- ✅ Pinterest verbunden als **{j.get('username', '?')}** ({len(boards)} Boards"
                          + (f"; werden beim ersten Pin angelegt: {', '.join(fehlen)}" if fehlen else "") + ")")
        except ApiFehler as f:
            zeilen.append(f"- ❌ Pinterest: {f}")
            ok = False
    else:
        zeilen.append("- ➖ Pinterest nicht verbunden (optional, ANLEITUNG.md Teil G)")
    if env("GH_PAT"):
        if pat_pruefen():
            zeilen.append("- ✅ `GH_PAT` funktioniert: Zugänge werden automatisch erneuert")
        else:
            zeilen.append("- ❌ `GH_PAT` funktioniert nicht – " + PAT_HILFE)
            ok = False
    else:
        zeilen.append("- ℹ️ Ohne `GH_PAT`: Du bekommst rechtzeitig eine Erinnerung, den Instagram-Zugang zu erneuern (Teil F)")
    if pause_aktiv():
        zeilen.append("- ⏸ Variable `PAUSE` ist gesetzt – es wird nichts gepostet")
    for plattform in PLATTFORMEN:
        if plattform not in apis:
            continue
        zeilen += ["", f"### Als Nächstes auf {NAMEN[plattform]}", "", "| Wann | Was |", "|---|---|"]
        for z, p, relativ in kommende(plan, st, plattform, jetzt_):
            wann = f"Start + {p['start_stunden']} Std." if relativ else anzeigen(z)
            zeilen.append(f"| {wann} | {p['titel']} (`{p['id']}`) |")
    for z in zeilen:
        log(z)
    zusammenfassung("\n".join(zeilen))
    log("Testlauf " + ("erfolgreich." if ok else "mit Problemen – siehe oben."))
    return 0 if ok else 1


def pruefen(plan, links=None, wurzel=None):
    """Prüft plan.json und links.txt ohne Internet. Rückgabe 0 = alles gut."""
    wurzel = wurzel or WURZEL
    links = links if links is not None else links_laden()
    fehler, warnungen, ids = [], [], set()
    if not isinstance(plan, dict) or not isinstance(plan.get("posts"), list):
        print("❌ plan.json ist kein gültiger Plan (es fehlt die Liste „posts“).")
        return 1
    boards = plan.get("boards", {})
    for i, p in enumerate(plan["posts"]):
        pid = p.get("id") or f"#{i}"
        def f(text):
            fehler.append(f"{pid}: {text}")
        if pid in ids:
            f("ID doppelt")
        ids.add(pid)
        plattform, typ = p.get("plattform"), p.get("typ")
        if plattform not in TYPEN:
            f(f"unbekannte Plattform „{plattform}“")
            continue
        if typ not in TYPEN[plattform]:
            f(f"Typ „{typ}“ passt nicht zu {plattform}")
        for feld in ("titel", "inhalt_id", "medien"):
            if not p.get(feld):
                f(f"Feld „{feld}“ fehlt")
        if "zeit" in p:
            try:
                if zeit_lesen(p["zeit"]).utcoffset() is None:
                    f("Zeit ohne Zeitzone")
            except (TypeError, ValueError):
                f(f"Zeit „{p['zeit']}“ ist ungültig (Format: 2027-01-10T18:30:00+01:00)")
        elif "start_stunden" in p:
            try:
                float(p["start_stunden"])
            except (TypeError, ValueError):
                f("start_stunden ist keine Zahl")
        else:
            f("es fehlt „zeit“ oder „start_stunden“")
        for m in (p.get("medien") or []) + ([p["titelbild"]] if p.get("titelbild") else []):
            if not os.path.isfile(os.path.join(wurzel, m)):
                f(f"Datei fehlt: {m}")
        text = p.get("text", "")
        if plattform == "instagram":
            if len(text) > GRENZEN["caption"]:
                f(f"Text zu lang ({len(text)} > {GRENZEN['caption']} Zeichen)")
            if len(hashtags(text)) > GRENZEN["hashtags"]:
                f(f"zu viele Hashtags ({len(hashtags(text))} > {GRENZEN['hashtags']})")
            if typ == "karussell" and not (GRENZEN["karussell"][0] <= len(p.get("medien", [])) <= GRENZEN["karussell"][1]):
                f("ein Karussell braucht 2 bis 10 Bilder")
            if typ in ("bild", "reel") and len(p.get("medien", [])) != 1:
                f("Bild- und Reel-Posts haben genau eine Datei")
            if typ == "reel" and not str(p["medien"][0]).endswith(".mp4"):
                f("Reel braucht eine .mp4-Datei")
            if typ != "reel" and any(not str(m).lower().endswith((".jpg", ".jpeg")) for m in p.get("medien", [])):
                f("Instagram-Bilder müssen JPG sein")
        if plattform == "pinterest":
            pin = p.get("pinterest") or {}
            if not pin.get("titel") or len(pin["titel"]) > GRENZEN["pin_titel"]:
                f(f"Pin-Titel fehlt oder ist länger als {GRENZEN['pin_titel']} Zeichen")
            if len(pin.get("beschreibung", "")) > GRENZEN["pin_text"]:
                f(f"Pin-Beschreibung länger als {GRENZEN['pin_text']} Zeichen")
            if len(pin.get("alt", "")) > GRENZEN["pin_alt"]:
                f(f"Alt-Text länger als {GRENZEN['pin_alt']} Zeichen")
            if not pin.get("board"):
                f("Board fehlt")
            elif boards and pin["board"] not in boards:
                warnungen.append(f"{pid}: Board „{pin['board']}“ steht nicht in der Board-Liste (wird trotzdem angelegt)")
        if plattform == "tiktok" and not p.get("manuell"):
            f("TikTok-Posts müssen „manuell“: true haben (TikTok kann nicht automatisch gepostet werden)")
    for schluessel, wert in links.items():
        if not re.match(r"^https://\S+$", wert):
            fehler.append(f"links.txt: „{schluessel}“ ist keine gültige https-Adresse")
    if not links.get("shop"):
        warnungen.append("links.txt: Shop-Link fehlt noch (vorher wird nichts gepostet)")
    for w in warnungen:
        print("⚠️ ", w)
    for x in fehler[:200]:
        print("❌", x)
    zahl = {k: sum(1 for p in plan["posts"] if p.get("plattform") == k) for k in TYPEN}
    print(f"Geprüft: {len(plan['posts'])} Posts (Instagram {zahl['instagram']}, Pinterest {zahl['pinterest']}, "
          f"TikTok {zahl['tiktok']}) – {len(fehler)} Fehler, {len(warnungen)} Hinweise.")
    zusammenfassung(f"### Prüfung\n{len(plan['posts'])} Posts geprüft: **{len(fehler)} Fehler**, {len(warnungen)} Hinweise." +
                    "".join(f"\n- ❌ {x}" for x in fehler[:50]))
    return 1 if fehler else 0


def pinterest_code_lesen():
    code = env("PINTEREST_CODE")
    pfad = env("GITHUB_EVENT_PATH")
    if not code and pfad and os.path.exists(pfad):
        try:
            code = ((json_laden(pfad, {}) or {}).get("inputs") or {}).get("code") or ""
        except ValueError:
            code = ""
    return geheim(code.strip())


def pinterest_verbinden(st, gh, jetzt_):
    code = pinterest_code_lesen()
    pin = Pinterest()
    fehlt = [n for n, w in (("PINTEREST_APP_ID", pin.app_id), ("PINTEREST_APP_SECRET", pin.app_secret), ("GH_PAT", env("GH_PAT"))) if not w]
    if not code:
        log("❌ Kein Code angegeben. Öffne pinterest.html auf deiner Seite, verbinde Pinterest und kopiere den Code.")
        return 1
    if fehlt:
        log(f"❌ Diese Secrets fehlen noch: {', '.join(fehlt)} (ANLEITUNG.md, Teil G).")
        return 1
    weiterleitung = medien_basis() + "pinterest.html"
    try:
        j = anfrage("POST", f"{pin.basis}/oauth/token", kopf={"Authorization": pin.basic()}, versuche=1,
                    daten={"grant_type": "authorization_code", "code": code, "redirect_uri": weiterleitung})
    except ApiFehler as f:
        log(f"❌ Pinterest hat den Code nicht angenommen: {f}")
        log("Der Code ist nur kurz gültig. Hole einen neuen Code über pinterest.html und starte den Workflow sofort danach.")
        return 1
    zugang, refresh = geheim(j.get("access_token")), geheim(j.get("refresh_token"))
    if not (zugang and refresh):
        log("❌ Pinterest hat keine vollständigen Zugangsdaten geliefert.")
        return 1
    if not secret_setzen("PINTEREST_REFRESH_TOKEN", refresh):
        log("❌ Die Zugangsdaten konnten nicht als Secret gespeichert werden. Prüfe GH_PAT (Recht: Secrets – Read and write).")
        return 1
    t = st["tokens"].setdefault("pinterest", {})
    t.clear()
    t.update(hash=kurz_hash(refresh), seit=iso(jetzt_), art="refresh")
    if j.get("refresh_token_expires_in"):
        t["laeuft_ab"] = iso(jetzt_ + dt.timedelta(seconds=int(j["refresh_token_expires_in"])))
    st["pause"].pop("pinterest", None)
    pin._token = zugang
    try:
        name = pin.konto().get("username", "?")
    except ApiFehler:
        name = "?"
    log(f"✅ Pinterest verbunden ({name}). Die Zugangsdaten sind als Secrets gespeichert.")
    zusammenfassung(f"✅ Pinterest verbunden als **{name}**.")
    sichern(st, "Pinterest verbunden")
    return 0


def lauf(modus="posten", post_id=None, plan=None, st=None, jetzt_=None, links=None):
    jetzt_ = jetzt_ or jetzt()
    if os.environ.get("GITHUB_ACTIONS") == "true" and plan is None and st is None and modus in ("posten", "einzeln"):
        zweig = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if zweig and zweig != "HEAD":
            git("pull", "-q", "--ff-only", "origin", zweig)   # neuesten Stand holen (Schutz vor Doppelposts)
    plan = plan if plan is not None else json_laden(PLAN_DATEI)
    if plan is None:
        log("❌ plan.json fehlt.")
        return 1
    if modus == "pruefen":
        return pruefen(plan, links)
    st = st if st is not None else status_laden()
    links = links if links is not None else links_laden()
    gh = GitHub()
    if modus == "pinterest-code":
        return pinterest_verbinden(st, gh, jetzt_)
    apis = apis_laden()
    if modus == "testlauf":
        return testlauf(plan, st, links, apis, jetzt_)
    vorher = json.dumps(st, sort_keys=True)
    try:
        if modus == "einzeln":
            return einzeln(plan, st, links, apis, gh, jetzt_, post_id)
        return posten(plan, st, links, apis, gh, jetzt_)
    finally:
        if json.dumps(st, sort_keys=True) != vorher:
            sichern(st, "Status aktualisiert")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    modus = env("MODUS") or (argv[0] if argv and not argv[0].startswith("-") else "posten")
    modus = modus.lower()
    post_id = env("POST_ID")
    if "--post" in argv and argv.index("--post") + 1 < len(argv):
        post_id = argv[argv.index("--post") + 1]
    if modus not in MODI:
        log(f"Unbekannter Modus „{modus}“. Möglich: {', '.join(MODI)}")
        return 2
    if modus == "einzeln" and not post_id:
        log("Für „einzeln“ bitte die ID des Posts angeben (Feld post_id).")
        return 2
    try:
        return lauf(modus, post_id)
    except Exception:
        log("❌ Unerwarteter Fehler:\n" + traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
