"""Tests d'octo-mcp-meteo (bibliothèque standard uniquement).

Lancer depuis la racine du dépôt :  python3 -m unittest discover -s tests -v

Aucun test ne contacte Internet : un faux Open-Meteo tourne en local
(données fictives), et le serveur MCP est lancé comme le ferait Claude.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "octo_meteo.py"
sys.path.insert(0, str(RACINE))
import octo_meteo  # noqa: E402


# --- Faux Open-Meteo (local, données fictives) ------------------------------

class FauxOpenMeteo(BaseHTTPRequestHandler):
    requetes: list = []

    def log_message(self, *args):  # silence
        pass

    def envoyer(self, code, donnees):
        corps = json.dumps(donnees).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        FauxOpenMeteo.requetes.append((url.path, q, self.headers.get("User-Agent", "")))
        if url.path == "/geo":
            if q.get("name") == "Port-Octave":
                self.envoyer(200, {"results": [{"name": "Port-Octave", "latitude": 12.5, "longitude": -3.25,
                                                "admin1": "Côte des Abysses", "country": "Pays imaginaire"}]})
            elif q.get("name") == "Panne":
                self.envoyer(500, {"error": True})
            else:
                self.envoyer(200, {"generationtime_ms": 0.1})  # pas de clé "results" = introuvable
        elif url.path == "/meteo":
            if "current" in q:
                self.envoyer(200, {"current": {"time": "2026-12-04T15:00", "temperature_2m": 9.84,
                                               "apparent_temperature": -0.04, "relative_humidity_2m": 81,
                                               "precipitation": 0.3, "weather_code": 61, "wind_speed_10m": 17.6}})
            else:
                n = int(q.get("forecast_days", 3))
                self.envoyer(200, {"daily": {
                    "time": [f"2026-12-{1 + i:02d}" for i in range(n)],
                    "weather_code": [0, 3, 95, 71, 45, 80, 2][:n],
                    "temperature_2m_max": [10.4, 9.1, 8.0, 2.2, 5.0, 7.5, 8.8][:n],
                    "temperature_2m_min": [2.0, 1.6, 0.4, -1.5, 0.0, 3.3, 4.1][:n],
                    "precipitation_probability_max": [0, 20, 90, 70, 10, 55, None][:n],
                    "precipitation_sum": [0, 0.1, 12.3, 4.0, 0, 2.2, 0][:n],
                }})
        else:
            self.envoyer(404, {})


def demarrer_faux_serveur():
    serveur = ThreadingHTTPServer(("127.0.0.1", 0), FauxOpenMeteo)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    return serveur


class ServeurMCP:
    """Lance octo_meteo.py comme un client MCP (Claude) le ferait."""

    def __init__(self, env_extra=None, args=()):
        env = dict(os.environ)
        env.pop("OCTO_METEO_DEMO", None)
        env.update(env_extra or {})
        self.p = subprocess.Popen([sys.executable, str(SCRIPT), *args], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                  text=True, encoding="utf-8")

    def envoyer(self, message, brut=False):
        self.p.stdin.write((message if brut else json.dumps(message)) + "\n")
        self.p.stdin.flush()

    def lire(self):
        return json.loads(self.p.stdout.readline())

    def requete(self, id_, methode, params=None):
        m = {"jsonrpc": "2.0", "id": id_, "method": methode}
        if params is not None:
            m["params"] = params
        self.envoyer(m)
        return self.lire()

    def fermer(self):
        self.p.stdin.close()
        reste = self.p.stdout.read()
        stderr = self.p.stderr.read()
        self.p.wait(timeout=10)
        self.p.stdout.close()
        self.p.stderr.close()
        return reste, stderr


# --- 1. Fonctions pures ---------------------------------------------------------

class TestFonctions(unittest.TestCase):
    def test_codes_meteo(self):
        self.assertEqual(octo_meteo.decrire_code(0), "☀️ Ciel dégagé")
        self.assertEqual(octo_meteo.decrire_code("95"), "⛈️ Orage")
        self.assertEqual(octo_meteo.decrire_code(1234), "❔ Temps inconnu")
        self.assertEqual(octo_meteo.decrire_code(None), "❔ Temps inconnu")

    def test_dates_en_francais(self):
        self.assertEqual(octo_meteo.date_en_francais("2026-12-04"), "vendredi 4 décembre")
        self.assertEqual(octo_meteo.date_en_francais("2026-08-01"), "samedi 1er août")
        self.assertEqual(octo_meteo.date_en_francais("pas une date"), "pas une date")

    def test_nombres(self):
        self.assertEqual(octo_meteo.nombre(9.84, 1), "9,8")
        self.assertEqual(octo_meteo.nombre(-0.04, 1), "0,0")
        self.assertEqual(octo_meteo.nombre(None), "?")
        self.assertEqual(octo_meteo.nombre("abc"), "?")

    def test_validation_des_arguments(self):
        with self.assertRaises(octo_meteo.ErreurMeteo):
            octo_meteo.lire_ville({})
        with self.assertRaises(octo_meteo.ErreurMeteo):
            octo_meteo.lire_ville({"ville": "   "})
        with self.assertRaises(octo_meteo.ErreurMeteo):
            octo_meteo.lire_ville({"ville": "x" * 101})
        self.assertEqual(octo_meteo.lire_ville({"ville": "  Port-Octave "}), "Port-Octave")
        self.assertEqual(octo_meteo.lire_jours({}), 3)
        self.assertEqual(octo_meteo.lire_jours({"jours": "5"}), 5)
        for mauvais in (0, 8, True, "beaucoup", [3]):
            with self.assertRaises(octo_meteo.ErreurMeteo, msg=mauvais):
                octo_meteo.lire_jours({"jours": mauvais})

    def test_villes_demo_insensibles_a_la_casse_et_aux_accents(self):
        self.assertEqual(octo_meteo.ville_demo("récif les bains")["nom"], "Récif-les-Bains")
        self.assertEqual(octo_meteo.ville_demo("PORT-OCTAVE")["nom"], "Port-Octave")
        with self.assertRaises(octo_meteo.ErreurMeteo):
            octo_meteo.ville_demo("Une vraie ville")


# --- 2. Protocole MCP -------------------------------------------------------------

class TestProtocole(unittest.TestCase):
    def setUp(self):
        self.s = ServeurMCP({"OCTO_METEO_DEMO": "1"})

    def tearDown(self):
        if not self.s.p.stdin.closed:
            self.s.fermer()

    def test_poignee_de_main(self):
        r = self.s.requete(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                             "clientInfo": {"name": "test", "version": "0"}})
        self.assertEqual(r["id"], 1)
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["result"]["capabilities"])
        self.assertEqual(r["result"]["serverInfo"]["name"], "octo-mcp-meteo")
        # version inconnue → le serveur propose la sienne
        r = self.s.requete(2, "initialize", {"protocolVersion": "1999-01-01"})
        self.assertEqual(r["result"]["protocolVersion"], octo_meteo.VERSIONS_PROTOCOLE[0])

    def test_notification_sans_reponse_puis_ping(self):
        self.s.envoyer({"jsonrpc": "2.0", "method": "notifications/initialized"})
        r = self.s.requete("abc", "ping")  # la 1re ligne lue doit être la réponse au ping
        self.assertEqual(r, {"jsonrpc": "2.0", "id": "abc", "result": {}})

    def test_liste_des_outils(self):
        outils = self.s.requete(3, "tools/list")["result"]["tools"]
        self.assertEqual([o["name"] for o in outils], ["meteo_actuelle", "previsions"])
        for o in outils:
            self.assertEqual(o["inputSchema"]["type"], "object")
            self.assertEqual(o["inputSchema"]["required"], ["ville"])
            self.assertTrue(o["annotations"]["readOnlyHint"])

    def test_appel_outil_mode_demo(self):
        r = self.s.requete(4, "tools/call", {"name": "meteo_actuelle", "arguments": {"ville": "Port-Octave"}})
        self.assertFalse(r["result"]["isError"])
        texte = r["result"]["content"][0]["text"]
        self.assertIn("Port-Octave", texte)
        self.assertIn("14,2 °C", texte)
        self.assertIn("mode démo", texte)
        r = self.s.requete(5, "tools/call", {"name": "previsions", "arguments": {"ville": "Abysse-la-Grande", "jours": 7}})
        self.assertEqual(r["result"]["content"][0]["text"].count("\n- "), 7)

    def test_erreurs(self):
        r = self.s.requete(6, "tools/call", {"name": "meteo_actuelle", "arguments": {"ville": "Une vraie ville"}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("Port-Octave", r["result"]["content"][0]["text"])
        r = self.s.requete(7, "tools/call", {"name": "previsions", "arguments": {"ville": "Port-Octave", "jours": 30}})
        self.assertTrue(r["result"]["isError"])
        r = self.s.requete(8, "tools/call", {"name": "outil_mystere", "arguments": {}})
        self.assertEqual(r["error"]["code"], -32602)
        r = self.s.requete(9, "tools/call", {"name": "previsions", "arguments": "Port-Octave"})
        self.assertEqual(r["error"]["code"], -32602)
        r = self.s.requete(10, "resources/list")
        self.assertEqual(r["error"]["code"], -32601)
        self.s.envoyer("{ceci n'est pas du json", brut=True)
        self.assertEqual(self.s.lire(), {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON illisible"}})
        self.s.envoyer({"id": 11, "method": "ping"})  # sans "jsonrpc": "2.0"
        self.assertEqual(self.s.lire()["error"]["code"], -32600)
        # le serveur répond toujours après toutes ces erreurs
        self.assertEqual(self.s.requete(12, "ping")["result"], {})

    def test_stdout_reserve_au_protocole(self):
        self.s.requete(1, "ping")
        reste, stderr = self.s.fermer()
        self.assertEqual(reste, "")           # rien d'autre que des réponses sur stdout
        self.assertIn("démarré", stderr)      # les journaux vont sur stderr
        self.assertIn("arrêté", stderr)
        self.assertEqual(self.s.p.returncode, 0)


# --- 3. Vrais appels HTTP vers un faux Open-Meteo local ---------------------------

class TestOpenMeteoSimule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = demarrer_faux_serveur()
        port = cls.http.server_address[1]
        cls.env = {"OCTO_METEO_GEO_URL": f"http://127.0.0.1:{port}/geo",
                   "OCTO_METEO_API_URL": f"http://127.0.0.1:{port}/meteo"}

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def setUp(self):
        FauxOpenMeteo.requetes.clear()
        self.s = ServeurMCP(self.env)

    def tearDown(self):
        self.s.fermer()

    def appel(self, outil, arguments):
        return self.s.requete(1, "tools/call", {"name": outil, "arguments": arguments})["result"]

    def test_meteo_actuelle(self):
        r = self.appel("meteo_actuelle", {"ville": "Port-Octave"})
        self.assertFalse(r["isError"])
        texte = r["content"][0]["text"]
        for attendu in ("Port-Octave, Côte des Abysses, Pays imaginaire", "15h00", "🌦️ Pluie faible",
                        "9,8 °C (ressenti 0,0 °C)", "Humidité 81 %", "Vent 18 km/h", "Open-Meteo.com (CC BY 4.0)"):
            self.assertIn(attendu, texte)
        geo, meteo = FauxOpenMeteo.requetes
        self.assertEqual(geo[1]["language"], "fr")
        self.assertEqual((meteo[1]["latitude"], meteo[1]["longitude"]), ("12.5", "-3.25"))
        self.assertIn("weather_code", meteo[1]["current"])
        self.assertTrue(geo[2].startswith("octo-mcp-meteo/"))  # User-Agent identifiable

    def test_previsions(self):
        r = self.appel("previsions", {"ville": "Port-Octave", "jours": 7})
        texte = r["content"][0]["text"]
        self.assertEqual(FauxOpenMeteo.requetes[1][1]["forecast_days"], "7")
        self.assertIn("- mardi 1er décembre : ☀️ Ciel dégagé, 2 à 10 °C, pluie 0 % (0,0 mm)", texte)
        self.assertIn("jeudi 3 décembre : ⛈️ Orage", texte)
        self.assertIn("-2 à 2 °C", texte)          # température négative
        self.assertIn("pluie ? %", texte)          # valeur manquante → « ? », pas de plantage
        self.assertEqual(texte.count("\n- "), 7)

    def test_ville_introuvable(self):
        r = self.appel("meteo_actuelle", {"ville": "Atlantide"})
        self.assertTrue(r["isError"])
        self.assertIn("Je ne trouve pas la ville « Atlantide »", r["content"][0]["text"])

    def test_service_en_panne(self):
        r = self.appel("meteo_actuelle", {"ville": "Panne"})
        self.assertTrue(r["isError"])
        self.assertIn("erreur (500)", r["content"][0]["text"])

    def test_pas_de_reseau(self):
        self.s.fermer()
        self.s = ServeurMCP({"OCTO_METEO_GEO_URL": "http://127.0.0.1:9/geo"})  # port fermé
        r = self.appel("meteo_actuelle", {"ville": "Port-Octave"})
        self.assertTrue(r["isError"])
        self.assertIn("vérifie ta connexion Internet", r["content"][0]["text"])


# --- 4. Ligne de commande ---------------------------------------------------------

class TestLigneDeCommande(unittest.TestCase):
    def lancer(self, *args):
        env = dict(os.environ)
        env.pop("OCTO_METEO_DEMO", None)
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=20)

    def test_essai_demo(self):
        r = self.lancer("--essai", "Port-Octave", "--demo")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Météo actuelle à Port-Octave", r.stdout)
        self.assertIn("Prévisions pour Port-Octave", r.stdout)

    def test_essai_ville_inconnue(self):
        r = self.lancer("--essai", "Ailleurs", "--demo")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Oups", r.stderr)

    def test_version_et_aide(self):
        self.assertIn("octo-mcp-meteo 1.0.0", self.lancer("--version").stdout)
        self.assertIn("meteo_actuelle", self.lancer("--aide").stdout)


if __name__ == "__main__":
    unittest.main()
