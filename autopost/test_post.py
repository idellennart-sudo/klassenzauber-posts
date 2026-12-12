"""Tests für das Auto-Posting – ohne Internet (Instagram, Pinterest und GitHub werden simuliert).

Start:  python3 -m unittest discover -s autopost -p "test_*.py" -v
"""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post  # noqa: E402

TZ = post.TZ
IG_TOKEN = "IGQALT" + "a" * 30
SHOP = "https://eduki.com/de/shop/klassenzauber"


def t(text):
    z = dt.datetime.fromisoformat(text)
    return z if z.tzinfo else z.replace(tzinfo=TZ)


class FakeNetz:
    """Ersetzt post.anfrage und beantwortet Instagram-, Pinterest- und GitHub-Aufrufe."""

    def __init__(self):
        self.aufrufe, self.fehler = [], {}
        self.n = {"container": 0, "media": 0, "pin": 0, "issue": 0}
        self.status_folge, self.ig_media, self.boards, self.issues = {}, [], {}, []

    def __call__(self, methode, url, daten=None, json_daten=None, kopf=None, timeout=60, versuche=3):
        self.aufrufe.append((methode, url, daten, json_daten, kopf))
        for teil, fehler in list(self.fehler.items()):
            if teil in url:
                raise fehler
        u = urllib.parse.urlparse(url)
        pfad, q = u.path, urllib.parse.parse_qs(u.query)
        if "graph.instagram.com" in url:
            if "refresh_access_token" in pfad:
                return {"access_token": "IGQNEU" + "n" * 30, "expires_in": 5184000}
            if pfad.endswith("/me"):
                return {"user_id": "17890001", "username": "klassenzauber.material"}
            if pfad.endswith("/media") and methode == "GET":
                return {"data": self.ig_media}
            if pfad.endswith("/media") and methode == "POST":
                self.n["container"] += 1
                return {"id": f"c{self.n['container']}"}
            if pfad.endswith("/media_publish"):
                self.n["media"] += 1
                self.ig_media.insert(0, {"id": f"m{self.n['media']}", "caption": "(anderer Text)"})
                return {"id": f"m{self.n['media']}"}
            if q.get("fields") == ["permalink"]:
                return {"permalink": "https://www.instagram.com/p/abc/"}
            cid = pfad.rsplit("/", 1)[1]
            folge = self.status_folge.get(cid)
            return {"status_code": folge.pop(0) if folge else "FINISHED"}
        if "api.pinterest.com" in url:
            if pfad.endswith("/oauth/token"):
                return {"access_token": "PINZUGANG" + "y" * 30, "refresh_token": "PINREFRESHNEU" + "z" * 30,
                        "refresh_token_expires_in": 5184000, "expires_in": 2592000}
            if pfad.endswith("/user_account"):
                return {"username": "klassenzauber"}
            if pfad.endswith("/boards") and methode == "GET":
                return {"items": [{"name": n, "id": i} for n, i in self.boards.items()], "bookmark": None}
            if pfad.endswith("/boards") and methode == "POST":
                i = f"b{len(self.boards) + 1}"
                self.boards[json_daten["name"]] = i
                return {"id": i}
            if pfad.endswith("/pins") and methode == "POST":
                self.n["pin"] += 1
                return {"id": f"p{self.n['pin']}"}
            if pfad.endswith("/pins") and methode == "GET":
                return {"items": []}
        if "api.github.com" in url:
            if pfad.endswith("/issues") and methode == "POST":
                self.n["issue"] += 1
                self.issues.append(json_daten)
                return {"number": self.n["issue"]}
            return {}
        raise AssertionError("unerwartete Anfrage: " + url)

    def anzahl(self, teil, methode=None):
        return sum(1 for m, u, *_ in self.aufrufe if teil in u and (methode is None or m == methode))

    def posts(self, endung="/media", methode="POST"):
        return [a for a in self.aufrufe if urllib.parse.urlparse(a[1]).path.endswith(endung) and a[0] == methode]


def ig(pid, zeit=None, typ="bild", inhalt=None, start=None, n=1):
    p = {"id": pid, "plattform": "instagram", "typ": typ, "titel": f"Titel {pid}", "inhalt_id": inhalt or pid,
         "text": f"Text für {pid} #grundschule #eduki", "medien": [f"media/x/{pid}_{i}.jpg" for i in range(n)]}
    if typ == "reel":
        p["medien"], p["titelbild"] = [f"media/x/{pid}.mp4"], f"media/x/{pid}.jpg"
    if zeit:
        p["zeit"] = zeit
    else:
        p["start_stunden"] = start
    return p


def pin(pid, zeit=None, inhalt=None, link="03", start=None, board="Tipps für Lehrkräfte"):
    p = {"id": pid, "plattform": "pinterest", "typ": "pin", "titel": f"Pin {pid}", "inhalt_id": inhalt or pid,
         "medien": [f"media/x/{pid}.jpg"], "pinterest": {"board": board, "titel": f"Pin-Titel {pid}",
                                                         "beschreibung": "Beschreibung", "link": link, "alt": "Alt-Text"}}
    if zeit:
        p["zeit"] = zeit
    else:
        p["start_stunden"] = start
    return p


def plan_mit(*posts):
    return {"posts": list(posts), "boards": {"Tipps für Lehrkräfte": "Tipps"}}


class Basis(unittest.TestCase):
    umgebung = {}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = {"GITHUB_REPOSITORY": "lehrerin/klassenzauber-posts", "GITHUB_TOKEN": "ghs_test1234567890", "IG_TOKEN": IG_TOKEN}
        env.update(self.umgebung)
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.netz = FakeNetz()
        self.secrets = {}
        self.patches = [mock.patch.object(post, "anfrage", self.netz), mock.patch.object(post, "erreichbar", lambda url: True),
                        mock.patch.object(post, "schlafen", lambda s: None), mock.patch.object(post, "sichern", lambda st, msg: None),
                        mock.patch.object(post, "secret_setzen", self.secret_setzen)]
        for p in self.patches:
            p.start()
        self.links = {"shop": SHOP, "03": "https://eduki.com/de/material/123"}
        post.GEHEIM.clear()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.env.stop()
        self.tmp.cleanup()

    def secret_setzen(self, name, wert):
        self.secrets[name] = wert
        return True

    def status(self, **start):
        st = post.status_laden(os.path.join(self.tmp.name, "gibtsnicht.json"))
        st["start"].update(start)
        return st

    def lauf(self, jetzt, plan, st, modus="posten", post_id=None):
        puffer = io.StringIO()
        with redirect_stdout(puffer):
            code = post.lauf(modus, post_id, plan=plan, st=st, jetzt_=t(jetzt), links=self.links)
        self.ausgabe = puffer.getvalue()
        return code


class InstagramTests(Basis):
    def test_bildpost(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.lauf("2027-01-10T18:53", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        e = st["posts"]["a"]
        self.assertEqual(e["status"], "gepostet")
        self.assertEqual(e["link"], "https://www.instagram.com/p/abc/")
        erstellt = self.netz.posts("/media")[0]
        self.assertEqual(erstellt[2]["image_url"], "https://lehrerin.github.io/klassenzauber-posts/media/x/a_0.jpg")
        self.assertEqual(erstellt[2]["caption"], "Text für a #grundschule #eduki")
        self.assertEqual(len(self.netz.posts("/media_publish")), 1)
        self.assertEqual(st["inhalte"]["instagram:a"], "2027-01-10T18:53:00+01:00")

    def test_karussell(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.lauf("2027-01-10T19:00", plan_mit(ig("k", "2027-01-10T18:30:00+01:00", typ="karussell", n=3)), st)
        erstellt = self.netz.posts("/media")
        self.assertEqual(len(erstellt), 4)
        self.assertTrue(all(a[2].get("is_carousel_item") == "true" for a in erstellt[:3]))
        self.assertEqual(erstellt[3][2]["media_type"], "CAROUSEL")
        self.assertEqual(erstellt[3][2]["children"], "c1,c2,c3")
        self.assertEqual(st["posts"]["k"]["status"], "gepostet")

    def test_reel_wartet_auf_verarbeitung(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.netz.status_folge["c1"] = ["IN_PROGRESS", "IN_PROGRESS", "FINISHED"]
        self.lauf("2027-01-10T19:00", plan_mit(ig("r", "2027-01-10T18:30:00+01:00", typ="reel")), st)
        daten = self.netz.posts("/media")[0][2]
        self.assertEqual(daten["media_type"], "REELS")
        self.assertTrue(daten["video_url"].endswith("media/x/r.mp4"))
        self.assertTrue(daten["cover_url"].endswith("media/x/r.jpg"))
        self.assertEqual(len([a for a in self.netz.aufrufe if "/v24.0/c1?" in a[1]]), 3)
        self.assertEqual(st["posts"]["r"]["status"], "gepostet")

    def test_fehler_dreimal_dann_issue(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        plan = plan_mit(ig("r", "2027-01-10T09:00:00+01:00", typ="reel"))
        for i, zeit in enumerate(("2027-01-10T09:23", "2027-01-10T11:23", "2027-01-10T13:23")):
            self.netz.status_folge[f"c{self.netz.n['container'] + 1}"] = ["ERROR"]
            self.lauf(zeit, plan, st)
            self.assertEqual(st["posts"]["r"]["versuche"], i + 1)
        self.assertEqual(st["posts"]["r"]["status"], "fehlgeschlagen")
        self.assertTrue(any("nicht veröffentlicht" in x["title"] for x in self.netz.issues))
        self.assertIn("einzeln", self.netz.issues[-1]["body"])

    def test_versuchspause(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        plan = plan_mit(ig("r", "2027-01-10T09:00:00+01:00", typ="reel"))
        self.netz.status_folge["c1"] = ["ERROR"]
        self.lauf("2027-01-10T09:23", plan, st)
        vorher = len(self.netz.aufrufe)
        self.lauf("2027-01-10T09:53", plan, st)    # 30 Minuten später: noch Pause
        self.assertEqual(len(self.netz.aufrufe), vorher)

    def test_noch_nicht_faellig(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.lauf("2027-01-10T18:23", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertNotIn("a", st["posts"])
        self.assertEqual(self.netz.posts("/media"), [])

    def test_verpasst_und_naechster(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        plan = plan_mit(ig("alt", "2027-01-08T18:30:00+01:00"), ig("neu", "2027-01-10T08:30:00+01:00"))
        self.lauf("2027-01-10T09:00", plan, st)
        self.assertEqual(st["posts"]["alt"]["status"], "verpasst")
        self.assertEqual(st["posts"]["neu"]["status"], "gepostet")

    def test_vor_dem_start_wird_ignoriert(self):
        st = self.status(instagram="2027-03-01T08:00:00+01:00")
        self.lauf("2027-03-01T09:00", plan_mit(ig("alt", "2027-01-08T18:30:00+01:00")), st)
        self.assertNotIn("alt", st["posts"])

    def test_startpaket_reihenfolge_und_abstand(self):
        st = self.status()
        plan = plan_mit(ig("s0", start=0), ig("s4", start=4), ig("fest", "2027-01-10T08:30:00+01:00"))
        self.lauf("2027-01-10T09:00", plan, st)
        self.assertEqual(st["start"]["instagram"], "2027-01-10T09:00:00+01:00")
        self.assertEqual(st["posts"]["s0"]["status"], "gepostet")
        self.lauf("2027-01-10T10:00", plan, st)          # Mindestabstand 3 Stunden
        self.assertNotIn("fest", st["posts"])
        self.lauf("2027-01-10T13:05", plan, st)          # Startpaket vor festen Terminen
        self.assertEqual(st["posts"]["s4"]["status"], "gepostet")
        self.assertNotIn("fest", st["posts"])
        self.lauf("2027-01-10T16:10", plan, st)
        self.assertEqual(st["posts"]["fest"]["status"], "gepostet")

    def test_doppelter_inhalt_wird_uebersprungen(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        st["inhalte"]["instagram:x"] = "2026-12-20T19:00:00+01:00"
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00", inhalt="x")), st)
        self.assertEqual(st["posts"]["a"]["status"], "übersprungen")
        self.assertEqual(self.netz.posts("/media"), [])

    def test_nachtruhe(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.lauf("2027-01-10T23:10", plan_mit(ig("a", "2027-01-10T21:30:00+01:00")), st)
        self.assertNotIn("a", st["posts"])
        self.assertIn("Nachtruhe", self.ausgabe)

    def test_tageslimit(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        for i, h in enumerate((7, 10, 13)):
            st["posts"][f"x{i}"] = {"plattform": "instagram", "status": "gepostet", "zeit": f"2027-01-10T{h:02d}:00:00+01:00"}
        st["letzter_post"]["instagram"] = "2027-01-10T13:00:00+01:00"
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertNotIn("a", st["posts"])
        self.assertIn("Tageslimit", self.ausgabe)

    def test_schon_auf_instagram(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.netz.ig_media = [{"id": "m99", "caption": "Text für a  #grundschule #eduki", "permalink": "https://instagram.com/p/x"}]
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertEqual(st["posts"]["a"]["status"], "gepostet")
        self.assertEqual(st["posts"]["a"]["extern"], "m99")
        self.assertEqual(self.netz.posts("/media_publish"), [])

    def test_ausgeschaltet_und_manuell(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        a = ig("a", "2027-01-10T18:30:00+01:00")
        a["aus"] = True
        self.lauf("2027-01-10T19:00", plan_mit(a), st)
        self.assertNotIn("a", st["posts"])

    def test_einzeln(self):
        st = self.status()
        plan = plan_mit(ig("zukunft", "2027-06-10T18:30:00+01:00"))
        self.assertEqual(self.lauf("2027-01-10T12:00", plan, st, "einzeln", "zukunft"), 0)
        self.assertEqual(st["posts"]["zukunft"]["status"], "gepostet")
        self.assertEqual(self.lauf("2027-01-10T12:30", plan, st, "einzeln", "zukunft"), 0)
        self.assertIn("Schon veröffentlicht", self.ausgabe)
        self.assertEqual(len(self.netz.posts("/media_publish")), 1)
        self.assertEqual(self.lauf("2027-01-10T12:30", plan, st, "einzeln", "gibtsnicht"), 1)


class SteuerungTests(Basis):
    def test_pause(self):
        with mock.patch.dict(os.environ, {"PAUSE": "ja"}):
            st = self.status(instagram="2027-01-01T08:00:00+01:00")
            self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertNotIn("a", st["posts"])
        self.assertIn("Pause", self.ausgabe)
        self.assertIsNotNone(st["heartbeat"])          # Wartung läuft trotzdem

    def test_ohne_shop_link(self):
        self.links = {}
        st = self.status()
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertNotIn("a", st["posts"])
        self.assertNotIn("instagram", st["start"])
        self.assertTrue(any("Shop-Link" in x["title"] for x in self.netz.issues))

    def test_nichts_verbunden(self):
        with mock.patch.dict(os.environ, {"IG_TOKEN": ""}):
            st = self.status()
            self.assertEqual(self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st), 0)
        self.assertIn("Noch keine Plattform verbunden", self.ausgabe)

    def test_herzschlag_haelt_zeitplan_aktiv(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.lauf("2027-01-10T19:00", plan_mit(), st)
        self.assertEqual(self.netz.anzahl("/actions/workflows/autopost.yml/enable", "PUT"), 1)
        self.lauf("2027-01-11T19:00", plan_mit(), st)
        self.assertEqual(self.netz.anzahl("/actions/workflows/autopost.yml/enable", "PUT"), 1)

    def test_wochenplan(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        tt = {"id": "tt1", "plattform": "tiktok", "typ": "video", "zeit": "2027-01-13T17:00:00+01:00", "titel": "Escape Room – TikTok",
              "inhalt_id": "p03-tiktok", "medien": ["media/p/03/reel.mp4"], "manuell": True, "text": "TikTok-Text #lehrertok"}
        plan = plan_mit(ig("a", "2027-01-12T19:30:00+01:00"), tt)
        st["wochenplan"] = {"woche": "2027-W01", "nr": 5}
        self.lauf("2027-01-11T08:00", plan, st)
        issue = self.netz.issues[-1]
        self.assertIn("Wochenplan KW 2", issue["title"])
        self.assertIn("TikTok-Text #lehrertok", issue["body"])
        self.assertIn("https://lehrerin.github.io/klassenzauber-posts/media/p/03/reel.mp4", issue["body"])
        self.assertEqual(self.netz.anzahl("/issues/5", "PATCH"), 1)
        anzahl = len(self.netz.issues)
        self.lauf("2027-01-11T09:00", plan, st)
        self.assertEqual(len(self.netz.issues), anzahl)

    def test_wochenplan_aus(self):
        with mock.patch.dict(os.environ, {"WOCHENPLAN": "aus"}):
            st = self.status(instagram="2027-01-01T08:00:00+01:00")
            self.lauf("2027-01-11T08:00", plan_mit(ig("a", "2027-01-12T19:30:00+01:00")), st)
        self.assertFalse(any("Wochenplan" in x["title"] for x in self.netz.issues))

    def test_plan_endet_bald(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-20T18:30:00+01:00")), st)
        self.assertTrue(any("Redaktionsplan endet" in x["title"] for x in self.netz.issues))


class TokenTests(Basis):
    def test_token_ungueltig(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.netz.fehler["/media"] = post.ApiFehler(400, "Error validating access token: Session has expired", code=190)
        plan = plan_mit(ig("a", "2027-01-10T18:30:00+01:00"))
        self.lauf("2027-01-10T19:00", plan, st)
        self.assertEqual(st["posts"]["a"].get("versuche"), 0)
        self.assertIn("instagram", st["pause"])
        self.assertEqual(sum("Zugang funktioniert nicht" in x["title"] for x in self.netz.issues), 1)
        vorher = len(self.netz.aufrufe)
        self.lauf("2027-01-10T19:30", plan, st)           # pausiert: keine Anfragen an Instagram
        self.assertEqual([a for a in self.netz.aufrufe[vorher:] if "instagram" in a[1]], [])
        del self.netz.fehler["/media"]
        with mock.patch.dict(os.environ, {"IG_TOKEN": "IGQNEUERTOKEN" + "q" * 30}):
            self.lauf("2027-01-10T20:00", plan, st)       # neuer Token → sofort weiter
        self.assertEqual(st["posts"]["a"]["status"], "gepostet")

    def test_erneuerung_mit_gh_pat(self):
        with mock.patch.dict(os.environ, {"GH_PAT": "github_pat_test"}):
            st = self.status(instagram="2027-01-01T08:00:00+01:00")
            st["tokens"]["instagram"] = {"hash": post.kurz_hash(IG_TOKEN), "seit": "2027-01-01T08:00:00+01:00"}
            self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertTrue(self.secrets["IG_TOKEN"].startswith("IGQNEU"))
        self.assertEqual(st["tokens"]["instagram"]["hash"], post.kurz_hash(self.secrets["IG_TOKEN"]))
        letzte = self.netz.posts("/media_publish")[-1]
        self.assertEqual(letzte[2]["access_token"], self.secrets["IG_TOKEN"])

    def test_gh_pat_kaputt(self):
        with mock.patch.dict(os.environ, {"GH_PAT": "github_pat_abgelaufen"}), \
                mock.patch.object(post, "secret_setzen", lambda name, wert: False):
            st = self.status(instagram="2027-01-01T08:00:00+01:00")
            st["tokens"]["instagram"] = {"hash": post.kurz_hash(IG_TOKEN), "seit": "2026-11-20T08:00:00+01:00"}
            self.lauf("2027-01-10T19:00", plan_mit(), st)
            self.lauf("2027-01-10T19:30", plan_mit(), st)       # kein neuer Versuch innerhalb von 12 Stunden
        self.assertEqual(self.netz.anzahl("refresh_access_token"), 1)
        titel = [x["title"] for x in self.netz.issues]
        self.assertTrue(any("nicht automatisch erneuert" in x for x in titel))
        self.assertTrue(any("läuft bald ab" in x for x in titel))     # Erinnerung kommt trotzdem
        self.assertEqual(st["tokens"]["instagram"]["hash"], post.kurz_hash(IG_TOKEN))

    def test_keine_erneuerung_vor_7_tagen(self):
        with mock.patch.dict(os.environ, {"GH_PAT": "github_pat_test"}):
            st = self.status(instagram="2027-01-01T08:00:00+01:00")
            st["tokens"]["instagram"] = {"hash": post.kurz_hash(IG_TOKEN), "seit": "2027-01-08T08:00:00+01:00"}
            self.lauf("2027-01-10T19:00", plan_mit(), st)
        self.assertEqual(self.netz.anzahl("refresh_access_token"), 0)

    def test_erinnerung_ohne_gh_pat(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        st["tokens"]["instagram"] = {"hash": post.kurz_hash(IG_TOKEN), "seit": "2026-11-20T08:00:00+01:00"}
        self.lauf("2027-01-10T19:00", plan_mit(), st)
        self.lauf("2027-01-11T19:00", plan_mit(), st)
        self.assertEqual(sum("läuft bald ab" in x["title"] for x in self.netz.issues), 1)

    def test_geheimnisse_nicht_im_log(self):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            st = self.status(instagram="2027-01-01T08:00:00+01:00")
            self.netz.fehler["/media_publish"] = post.ApiFehler(500, f"kaputt bei access_token={IG_TOKEN} und {IG_TOKEN}")
            self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        sichtbar = "\n".join(z for z in self.ausgabe.splitlines() if not z.startswith("::add-mask::"))
        self.assertNotIn(IG_TOKEN, sichtbar)
        self.assertNotIn(IG_TOKEN, json.dumps(st))
        self.assertIn("::add-mask::" + IG_TOKEN, self.ausgabe)


class FehlerartTests(Basis):
    def test_medien_nicht_erreichbar(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        with mock.patch.object(post, "erreichbar", lambda url: False):
            self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertEqual(st["posts"]["a"]["versuche"], 0)               # zählt nicht als Fehlversuch
        self.assertIn("instagram", st["pause"])
        self.assertTrue(any("nicht erreichbar" in x["title"] for x in self.netz.issues))
        self.assertEqual(self.netz.posts("/media"), [])

    def test_einzelne_datei_fehlt(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        with mock.patch.object(post, "erreichbar", lambda url: url.endswith("plan.json")):
            self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertEqual(st["posts"]["a"]["versuche"], 1)               # normaler Fehlversuch
        self.assertNotIn("instagram", st["pause"])

    def test_limit_macht_eine_stunde_pause(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.netz.fehler["/media"] = post.ApiFehler(400, "Application request limit reached", code=4)
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertEqual(st["pause"]["instagram"]["bis"], "2027-01-10T20:00:00+01:00")
        self.assertEqual(st["posts"]["a"]["versuche"], 0)

    def test_netzwerkfehler_wird_einfach_wiederholt(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.netz.fehler["/media"] = post.ApiFehler(0, "Netzwerkfehler: timeout", art="netz")
        plan = plan_mit(ig("a", "2027-01-10T18:30:00+01:00"))
        self.lauf("2027-01-10T19:00", plan, st)
        self.assertEqual(st["posts"]["a"]["versuche"], 0)
        self.assertNotIn("instagram", st["pause"])
        del self.netz.fehler["/media"]
        self.lauf("2027-01-10T19:30", plan, st)
        self.assertEqual(st["posts"]["a"]["status"], "gepostet")

    def test_fehlende_rechte(self):
        st = self.status(instagram="2027-01-01T08:00:00+01:00")
        self.netz.fehler["/media"] = post.ApiFehler(403, "Application does not have permission for this action", code=10)
        self.lauf("2027-01-10T19:00", plan_mit(ig("a", "2027-01-10T18:30:00+01:00")), st)
        self.assertEqual(st["posts"]["a"]["versuche"], 1)
        self.assertTrue(any("Berechtigung" in x["title"] for x in self.netz.issues))


class AufrufTests(unittest.TestCase):
    def test_einzeln_ohne_id(self):
        with mock.patch.dict(os.environ, {}, clear=True), redirect_stdout(io.StringIO()) as puffer:
            self.assertEqual(post.main(["einzeln"]), 2)
        self.assertIn("ID", puffer.getvalue())

    def test_unbekannter_modus(self):
        with mock.patch.dict(os.environ, {"MODUS": "quatsch"}, clear=True), redirect_stdout(io.StringIO()):
            self.assertEqual(post.main([]), 2)

    def test_unerwarteter_fehler_wird_zensiert(self):
        post.GEHEIM.clear()
        post.geheim("strenggeheim999")
        def kaputt(*a, **k):
            raise RuntimeError("Absturz mit strenggeheim999")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(post, "lauf", kaputt), \
                redirect_stdout(io.StringIO()) as puffer:
            self.assertEqual(post.main(["posten"]), 1)
        self.assertNotIn("strenggeheim999", puffer.getvalue())
        self.assertIn("Absturz", puffer.getvalue())


class PinterestTests(Basis):
    umgebung = {"IG_TOKEN": "", "PINTEREST_TOKEN": "PINDIREKT" + "d" * 30}

    def test_pin_mit_board_und_link(self):
        st = self.status(pinterest="2027-01-01T08:00:00+01:00")
        plan = plan_mit(pin("p1", "2027-01-11T20:15:00+01:00"), pin("p2", "2027-01-12T20:15:00+01:00", link="99"))
        self.lauf("2027-01-11T20:23", plan, st)
        body = self.netz.posts("/pins")[0][3]
        self.assertEqual(body["link"], "https://eduki.com/de/material/123")
        self.assertEqual(body["board_id"], "b1")
        self.assertEqual(body["media_source"]["url"], "https://lehrerin.github.io/klassenzauber-posts/media/x/p1.jpg")
        self.assertEqual(self.netz.anzahl("/boards", "POST"), 1)
        self.lauf("2027-01-12T20:23", plan, st)
        self.assertEqual(self.netz.posts("/pins")[1][3]["link"], SHOP)     # ohne eigenen Link → Shop
        self.assertEqual(self.netz.anzahl("/boards", "POST"), 1)            # Board aus dem Zwischenspeicher
        self.assertEqual(st["posts"]["p2"]["link"], "https://www.pinterest.com/pin/p2/")

    def test_zugang_verweigert(self):
        st = self.status(pinterest="2027-01-01T08:00:00+01:00")
        self.netz.fehler["/pins"] = post.ApiFehler(403, "Your application consumer type is not supported.")
        self.lauf("2027-01-11T20:23", plan_mit(pin("p1", "2027-01-11T20:15:00+01:00")), st)
        self.assertIn("pinterest", st["pause"])
        self.assertTrue(any("noch nicht" in x["title"] for x in self.netz.issues))

    def test_refresh_flow(self):
        with mock.patch.dict(os.environ, {"PINTEREST_TOKEN": "", "PINTEREST_APP_ID": "1234", "PINTEREST_APP_SECRET": "geheim" * 5,
                                          "PINTEREST_REFRESH_TOKEN": "PINREFRESHALT" + "r" * 30, "GH_PAT": "github_pat_test"}):
            st = self.status(pinterest="2027-01-01T08:00:00+01:00")
            self.lauf("2027-01-11T20:23", plan_mit(pin("p1", "2027-01-11T20:15:00+01:00")), st)
        token_aufruf = self.netz.posts("/oauth/token")[0]
        self.assertTrue(token_aufruf[4]["Authorization"].startswith("Basic "))
        self.assertEqual(token_aufruf[2]["grant_type"], "refresh_token")
        self.assertTrue(self.secrets["PINTEREST_REFRESH_TOKEN"].startswith("PINREFRESHNEU"))
        self.assertEqual(st["posts"]["p1"]["status"], "gepostet")

    def test_pinterest_verbinden(self):
        ereignis = os.path.join(self.tmp.name, "event.json")
        with open(ereignis, "w") as f:
            json.dump({"inputs": {"code": "einmalcode12345"}}, f)
        with mock.patch.dict(os.environ, {"PINTEREST_TOKEN": "", "PINTEREST_APP_ID": "1234", "PINTEREST_APP_SECRET": "geheim" * 5,
                                          "GH_PAT": "github_pat_test", "GITHUB_EVENT_PATH": ereignis}):
            st = self.status()
            self.assertEqual(self.lauf("2027-01-11T20:23", plan_mit(), st, "pinterest-code"), 0)
        aufruf = self.netz.posts("/oauth/token")[0]
        self.assertEqual(aufruf[2]["code"], "einmalcode12345")
        self.assertEqual(aufruf[2]["redirect_uri"], "https://lehrerin.github.io/klassenzauber-posts/pinterest.html")
        self.assertIn("PINTEREST_REFRESH_TOKEN", self.secrets)
        self.assertIn("laeuft_ab", st["tokens"]["pinterest"])
        self.assertNotIn("einmalcode12345", self.ausgabe)


class DateienTests(unittest.TestCase):
    def test_links_txt(self):
        with tempfile.TemporaryDirectory() as d:
            pfad = os.path.join(d, "links.txt")
            with open(pfad, "w", encoding="utf-8") as f:
                f.write("\ufeff# Kommentar = nicht beachten\nshop = https://eduki.com/de/shop/x\n03 Escape Room = <https://eduki.com/a>\n"
                        "04 Winter = \nB1 Weihnachts-Bundle = https://eduki.com/b1\nkaputt\n")
            links = post.links_laden(pfad)
        self.assertEqual(links, {"shop": "https://eduki.com/de/shop/x", "03": "https://eduki.com/a", "b1": "https://eduki.com/b1"})
        self.assertEqual(post.link_fuer({"pinterest": {"link": "B1"}}, links), "https://eduki.com/b1")
        self.assertEqual(post.link_fuer({"pinterest": {"link": "04"}}, links), "https://eduki.com/de/shop/x")

    def test_hashtags_und_zensur(self):
        self.assertEqual(post.hashtags("a #eins b#nein &#39; #zwei"), ["#eins", "#zwei"])
        post.GEHEIM.clear()
        post.geheim("supergeheim123")
        self.assertEqual(post.zensiert("x supergeheim123 y access_token=abc&z=1"), "x *** y access_token=***&z=1")

    def test_pruefen_findet_fehler(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "media"))
            with open(os.path.join(d, "media", "ok.jpg"), "wb") as f:
                f.write(b"x")
            schlecht = [
                {"id": "a", "plattform": "instagram", "typ": "bild", "titel": "A", "inhalt_id": "a", "zeit": "2027-01-01T10:00:00+01:00",
                 "medien": ["media/fehlt.jpg"], "text": "x" * 2300},
                {"id": "a", "plattform": "instagram", "typ": "karussell", "titel": "B", "inhalt_id": "b", "zeit": "morgen",
                 "medien": ["media/ok.jpg"], "text": " ".join(f"#t{i}" for i in range(31))},
                {"id": "c", "plattform": "pinterest", "typ": "pin", "titel": "C", "inhalt_id": "c", "start_stunden": 2,
                 "medien": ["media/ok.jpg"], "pinterest": {"titel": "x" * 120, "beschreibung": "y", "board": "", "link": "03"}},
                {"id": "d", "plattform": "tiktok", "typ": "video", "titel": "D", "inhalt_id": "d", "zeit": "2027-01-01T10:00:00+01:00",
                 "medien": ["media/ok.jpg"]},
            ]
            puffer = io.StringIO()
            with redirect_stdout(puffer):
                code = post.pruefen({"posts": schlecht}, {"shop": "http://unsicher"}, d)
        text = puffer.getvalue()
        self.assertEqual(code, 1)
        for erwartet in ("Datei fehlt", "Text zu lang", "ID doppelt", "ungültig", "zu viele Hashtags", "2 bis 10 Bilder",
                         "Pin-Titel", "Board fehlt", "manuell", "keine gültige https-Adresse"):
            self.assertIn(erwartet, text)


ECHTER_PLAN = os.path.join(post.WURZEL, "plan.json")


@unittest.skipUnless(os.path.exists(ECHTER_PLAN), "kein plan.json vorhanden")
class EchterPlanTests(Basis):
    """Prüft den echten Plan. Die Simulation läuft nur mit SIMULATION=1 (dauert etwas länger)."""
    def setUp(self):
        super().setUp()
        with open(ECHTER_PLAN, encoding="utf-8") as f:
            self.plan = json.load(f)

    def test_plan_ist_gueltig(self):
        puffer = io.StringIO()
        with redirect_stdout(puffer):
            code = post.pruefen(self.plan, {"shop": SHOP})
        self.assertEqual(code, 0, puffer.getvalue()[-3000:])

    @unittest.skipUnless(os.environ.get("SIMULATION") == "1", "nur mit SIMULATION=1")
    def test_simulation_sechs_wochen(self):
        """Simuliert sechs Wochen lang alle 30 Minuten einen Lauf mit beiden Plattformen."""
        self.plan = {**self.plan, "posts": [p for p in self.plan["posts"] if not p.get("aus")]}
        with mock.patch.dict(os.environ, {"PINTEREST_TOKEN": "PINDIREKT" + "d" * 30}):
            st = self.status()
            z = t("2026-12-13T07:23")
            ende = z + dt.timedelta(days=42)
            while z < ende:
                with redirect_stdout(io.StringIO()):
                    post.lauf("posten", plan=self.plan, st=st, jetzt_=z, links=self.links)
                z += dt.timedelta(minutes=30)
        gepostet = sorted(((post.zeit_lesen(e["zeit"]), e["plattform"], pid) for pid, e in st["posts"].items()
                           if e["status"] == "gepostet"))
        posts = {p["id"]: p for p in self.plan["posts"]}
        ig_posts = [g for g in gepostet if g[1] == "instagram"]
        self.assertEqual(ig_posts[0][2], "ig-start01-a-vorstellung")
        self.assertGreater(len(ig_posts), 25)
        self.assertGreater(len([g for g in gepostet if g[1] == "pinterest"]), 15)
        for plattform, abstand in (("instagram", 3), ("pinterest", 1)):
            zeiten = [g[0] for g in gepostet if g[1] == plattform]
            for a, b in zip(zeiten, zeiten[1:]):
                self.assertGreaterEqual(b - a, dt.timedelta(hours=abstand))
        for zeit, plattform, pid in gepostet:
            self.assertTrue(post.RUHE_BIS <= zeit.astimezone(TZ).hour < post.RUHE_AB, (zeit, pid))
        tage = {}
        for zeit, plattform, pid in gepostet:
            tage[(plattform, zeit.date())] = tage.get((plattform, zeit.date()), 0) + 1
        self.assertLessEqual(max(n for (pf, _), n in tage.items() if pf == "instagram"), post.PRO_TAG["instagram"])
        inhalte = {}
        for zeit, plattform, pid in gepostet:
            schluessel = (plattform, posts[pid]["inhalt_id"])
            if schluessel in inhalte:
                self.assertGreaterEqual(zeit - inhalte[schluessel], post.DOPPELT_SPERRE[plattform], pid)
            inhalte[schluessel] = zeit
        # Nichts Fälliges bleibt liegen: jeder feste Post vor Simulationsende ist erledigt
        for p in self.plan["posts"]:
            if p["plattform"] in ("instagram", "pinterest") and "zeit" in p and post.zeit_lesen(p["zeit"]) < ende - dt.timedelta(days=2):
                if post.zeit_lesen(p["zeit"]) >= t("2026-12-13T07:23") - post.VERPASST_NACH:
                    self.assertIn(st["posts"].get(p["id"], {}).get("status"), ("gepostet", "übersprungen", "verpasst"), p["id"])


if __name__ == "__main__":
    unittest.main()
