#!/usr/bin/env python3
"""octo-mcp-meteo : un petit serveur MCP météo, écrit par Octave la pieuvre 🐙

Il donne deux outils à Claude (Claude Code, Claude Desktop ou tout client MCP) :
  - meteo_actuelle(ville)        → le temps qu'il fait en ce moment
  - previsions(ville, jours=3)   → les prévisions jour par jour (1 à 7 jours)

Pourquoi ce fichier est intéressant à lire :
  - zéro dépendance : uniquement la bibliothèque standard de Python (3.9 ou plus) ;
  - le protocole MCP est écrit « à la main », en clair, pour comprendre ce qui
    circule entre Claude et un outil (du JSON-RPC, une ligne par message) ;
  - aucune clé API : la météo vient d'Open-Meteo (https://open-meteo.com),
    gratuit et sans inscription, données sous licence CC BY 4.0.

Lancer :
  python3 octo_meteo.py                    # serveur MCP (c'est Claude qui le lance)
  python3 octo_meteo.py --essai "Ville"    # essai direct dans le terminal, sans Claude
  python3 octo_meteo.py --demo ...         # données 100 % fictives, sans Internet

Règle d'or d'un serveur MCP en stdio : stdout est réservé aux messages du
protocole. Tout le reste (journaux, erreurs) part sur stderr.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

NOM = "octo-mcp-meteo"
VERSION = "1.0.0"

# Adresses d'Open-Meteo. Les variables d'environnement servent aux tests
# (on les fait pointer vers un faux serveur local).
URL_GEOCODAGE = os.environ.get(
    "OCTO_METEO_GEO_URL", "https://geocoding-api.open-meteo.com/v1/search"
)
URL_PREVISIONS = os.environ.get(
    "OCTO_METEO_API_URL", "https://api.open-meteo.com/v1/forecast"
)
DELAI_RESEAU = 10  # secondes

# Versions du protocole MCP que ce serveur sait parler (poignée de main « initialize »).
VERSIONS_PROTOCOLE = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

SOURCE = "Source : Open-Meteo.com (CC BY 4.0)"


def journal(message: str) -> None:
    """Écrit un message de suivi sur stderr (jamais sur stdout !)."""
    print(f"[{NOM}] {message}", file=sys.stderr, flush=True)


class ErreurMeteo(Exception):
    """Erreur « normale » (ville inconnue, réseau coupé…) à expliquer à Claude."""


# ---------------------------------------------------------------------------
# 1. Codes météo WMO → texte français + emoji
# ---------------------------------------------------------------------------

CODES_METEO = {
    0: ("Ciel dégagé", "☀️"),
    1: ("Plutôt dégagé", "🌤️"),
    2: ("Partiellement nuageux", "⛅"),
    3: ("Couvert", "☁️"),
    45: ("Brouillard", "🌫️"),
    48: ("Brouillard givrant", "🌫️"),
    51: ("Bruine légère", "🌦️"),
    53: ("Bruine", "🌦️"),
    55: ("Bruine forte", "🌧️"),
    56: ("Bruine verglaçante", "🌧️"),
    57: ("Bruine verglaçante forte", "🌧️"),
    61: ("Pluie faible", "🌦️"),
    63: ("Pluie", "🌧️"),
    65: ("Pluie forte", "🌧️"),
    66: ("Pluie verglaçante", "🌧️"),
    67: ("Pluie verglaçante forte", "🌧️"),
    71: ("Neige faible", "🌨️"),
    73: ("Neige", "🌨️"),
    75: ("Neige forte", "❄️"),
    77: ("Grains de neige", "🌨️"),
    80: ("Averses faibles", "🌦️"),
    81: ("Averses", "🌧️"),
    82: ("Averses violentes", "⛈️"),
    85: ("Averses de neige", "🌨️"),
    86: ("Fortes averses de neige", "❄️"),
    95: ("Orage", "⛈️"),
    96: ("Orage avec grêle", "⛈️"),
    99: ("Orage avec forte grêle", "⛈️"),
}

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def decrire_code(code) -> str:
    """Code météo WMO → « ☀️ Ciel dégagé »."""
    try:
        texte, emoji = CODES_METEO[int(code)]
    except (KeyError, TypeError, ValueError):
        return "❔ Temps inconnu"
    return f"{emoji} {texte}"


def date_en_francais(iso: str) -> str:
    """« 2026-12-04 » → « vendredi 4 décembre »."""
    try:
        j = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    jour = "1er" if j.day == 1 else str(j.day)
    return f"{JOURS[j.weekday()]} {jour} {MOIS[j.month - 1]}"


def nombre(valeur, decimales: int = 0) -> str:
    """Arrondit et met une virgule à la française ; « ? » si la valeur manque."""
    if valeur is None:
        return "?"
    try:
        texte = f"{float(valeur):.{decimales}f}"
    except (TypeError, ValueError):
        return "?"
    if texte in ("-0", "-0.0"):
        texte = texte[1:]
    return texte.replace(".", ",")


# ---------------------------------------------------------------------------
# 2. Les appels à Open-Meteo
# ---------------------------------------------------------------------------

def lire_json(url: str, parametres: dict) -> dict:
    """GET + JSON, avec des messages d'erreur compréhensibles."""
    adresse = f"{url}?{urllib.parse.urlencode(parametres)}"
    requete = urllib.request.Request(
        adresse, headers={"User-Agent": f"{NOM}/{VERSION} (outil open source)"}
    )
    try:
        with urllib.request.urlopen(requete, timeout=DELAI_RESEAU) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ErreurMeteo(f"Le service météo a répondu une erreur ({e.code}). Réessaie dans un moment.") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErreurMeteo("Impossible de joindre le service météo : vérifie ta connexion Internet.") from e
    except json.JSONDecodeError as e:
        raise ErreurMeteo("Le service météo a renvoyé une réponse illisible.") from e


def trouver_ville(ville: str) -> dict:
    """Nom de ville → {nom, region, pays, latitude, longitude}."""
    donnees = lire_json(URL_GEOCODAGE, {
        "name": ville, "count": 1, "language": "fr", "format": "json",
    })
    resultats = donnees.get("results") or []
    if not resultats:
        raise ErreurMeteo(f"Je ne trouve pas la ville « {ville} ». Vérifie l'orthographe ou ajoute le pays.")
    r = resultats[0]
    return {
        "nom": r.get("name", ville),
        "region": r.get("admin1", ""),
        "pays": r.get("country", ""),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
    }


def lieu_lisible(lieu: dict) -> str:
    morceaux = [lieu["nom"]] + [m for m in (lieu.get("region"), lieu.get("pays")) if m and m != lieu["nom"]]
    return ", ".join(morceaux)


def meteo_actuelle_reelle(ville: str) -> tuple[dict, dict]:
    lieu = trouver_ville(ville)
    donnees = lire_json(URL_PREVISIONS, {
        "latitude": lieu["latitude"],
        "longitude": lieu["longitude"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "precipitation,weather_code,wind_speed_10m",
        "wind_speed_unit": "kmh",
        "timezone": "auto",
    })
    if "current" not in donnees:
        raise ErreurMeteo("Le service météo n'a pas renvoyé la météo actuelle.")
    return lieu, donnees["current"]


def previsions_reelles(ville: str, jours: int) -> tuple[dict, dict]:
    lieu = trouver_ville(ville)
    donnees = lire_json(URL_PREVISIONS, {
        "latitude": lieu["latitude"],
        "longitude": lieu["longitude"],
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max,precipitation_sum",
        "forecast_days": jours,
        "timezone": "auto",
    })
    if "daily" not in donnees:
        raise ErreurMeteo("Le service météo n'a pas renvoyé de prévisions.")
    return lieu, donnees["daily"]


# ---------------------------------------------------------------------------
# 3. Le mode démo : des villes et une météo 100 % inventées, sans Internet
# ---------------------------------------------------------------------------

VILLES_DEMO = {
    "port-octave": {"nom": "Port-Octave", "region": "Côte des Abysses", "pays": "Pays imaginaire",
                    "temp": 14.2, "code": 2},
    "recif-les-bains": {"nom": "Récif-les-Bains", "region": "Côte des Abysses", "pays": "Pays imaginaire",
                        "temp": 18.6, "code": 0},
    "abysse-la-grande": {"nom": "Abysse-la-Grande", "region": "Plateau des Courants", "pays": "Pays imaginaire",
                         "temp": 6.4, "code": 63},
}


def cle_demo(ville: str) -> str:
    remplacements = str.maketrans("éèêàâîôûç ", "eeeaaiouc-")
    return ville.strip().lower().translate(remplacements)


def ville_demo(ville: str) -> dict:
    lieu = VILLES_DEMO.get(cle_demo(ville))
    if lieu is None:
        noms = ", ".join(v["nom"] for v in VILLES_DEMO.values())
        raise ErreurMeteo(f"Mode démo : « {ville} » n'existe pas ici. Villes fictives disponibles : {noms}.")
    return lieu


def meteo_actuelle_demo(ville: str) -> tuple[dict, dict]:
    lieu = ville_demo(ville)
    return lieu, {
        "time": "2026-12-04T15:00",
        "temperature_2m": lieu["temp"],
        "apparent_temperature": lieu["temp"] - 2.1,
        "relative_humidity_2m": 78,
        "precipitation": 0.4 if lieu["code"] >= 51 else 0,
        "weather_code": lieu["code"],
        "wind_speed_10m": 22.5,
    }


def previsions_demo(ville: str, jours: int) -> tuple[dict, dict]:
    lieu = ville_demo(ville)
    codes = [lieu["code"], 3, 61, 1, 0, 80, 2]
    return lieu, {
        "time": [f"2026-12-{4 + i:02d}" for i in range(jours)],
        "weather_code": codes[:jours],
        "temperature_2m_max": [round(lieu["temp"] + i * 0.7, 1) for i in range(jours)],
        "temperature_2m_min": [round(lieu["temp"] - 6 + i * 0.4, 1) for i in range(jours)],
        "precipitation_probability_max": [10, 35, 80, 15, 5, 60, 20][:jours],
        "precipitation_sum": [0, 0.2, 6.5, 0, 0, 3.1, 0][:jours],
    }


def mode_demo() -> bool:
    return "--demo" in sys.argv or os.environ.get("OCTO_METEO_DEMO") == "1"


# ---------------------------------------------------------------------------
# 4. Mise en forme du résultat (c'est ce texte que Claude lira)
# ---------------------------------------------------------------------------

def texte_meteo_actuelle(lieu: dict, actuel: dict, demo: bool = False) -> str:
    heure = str(actuel.get("time", ""))[11:16].replace(":", "h")
    lignes = [
        f"Météo actuelle à {lieu_lisible(lieu)}" + (f" (relevé de {heure}, heure locale)" if heure else ""),
        f"{decrire_code(actuel.get('weather_code'))}",
        f"🌡️ {nombre(actuel.get('temperature_2m'), 1)} °C (ressenti {nombre(actuel.get('apparent_temperature'), 1)} °C)",
        f"💧 Humidité {nombre(actuel.get('relative_humidity_2m'))} % · précipitations {nombre(actuel.get('precipitation'), 1)} mm",
        f"💨 Vent {nombre(actuel.get('wind_speed_10m'))} km/h",
    ]
    lignes.append("Données fictives (mode démo)." if demo else SOURCE)
    return "\n".join(lignes)


def texte_previsions(lieu: dict, quotidien: dict, demo: bool = False) -> str:
    lignes = [f"Prévisions pour {lieu_lisible(lieu)}"]
    dates = quotidien.get("time") or []

    def valeur(cle, i):
        serie = quotidien.get(cle) or []
        return serie[i] if i < len(serie) else None

    for i, jour in enumerate(dates):
        pluie = valeur("precipitation_probability_max", i)
        lignes.append(
            f"- {date_en_francais(jour)} : {decrire_code(valeur('weather_code', i))}, "
            f"{nombre(valeur('temperature_2m_min', i))} à {nombre(valeur('temperature_2m_max', i))} °C, "
            f"pluie {nombre(pluie)} % ({nombre(valeur('precipitation_sum', i), 1)} mm)"
        )
    lignes.append("Données fictives (mode démo)." if demo else SOURCE)
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 5. Les outils exposés à Claude
# ---------------------------------------------------------------------------

OUTILS = [
    {
        "name": "meteo_actuelle",
        "title": "Météo actuelle",
        "description": "Donne la météo en ce moment dans une ville : temps, température, "
                       "ressenti, humidité, précipitations et vent. Données Open-Meteo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ville": {"type": "string", "description": "Nom de la ville, avec le pays si besoin (ex. « Ma Ville, France »)."},
            },
            "required": ["ville"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": True},
    },
    {
        "name": "previsions",
        "title": "Prévisions météo",
        "description": "Donne les prévisions jour par jour (1 à 7 jours) pour une ville : temps, "
                       "températures mini/maxi et risque de pluie. Données Open-Meteo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ville": {"type": "string", "description": "Nom de la ville, avec le pays si besoin."},
                "jours": {"type": "integer", "minimum": 1, "maximum": 7, "default": 3,
                          "description": "Nombre de jours de prévisions (1 à 7, 3 par défaut)."},
            },
            "required": ["ville"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": True},
    },
]


def lire_ville(arguments: dict) -> str:
    ville = arguments.get("ville")
    if not isinstance(ville, str) or not ville.strip():
        raise ErreurMeteo("Il me faut le nom d'une ville (paramètre « ville »).")
    ville = ville.strip()
    if len(ville) > 100:
        raise ErreurMeteo("Ce nom de ville est trop long (100 caractères au maximum).")
    return ville


def lire_jours(arguments: dict) -> int:
    jours = arguments.get("jours", 3)
    if isinstance(jours, bool) or not isinstance(jours, (int, float, str)):
        raise ErreurMeteo("« jours » doit être un nombre entre 1 et 7.")
    try:
        jours = int(jours)
    except ValueError:
        raise ErreurMeteo("« jours » doit être un nombre entre 1 et 7.") from None
    if not 1 <= jours <= 7:
        raise ErreurMeteo("« jours » doit être compris entre 1 et 7.")
    return jours


def appeler_outil(nom: str, arguments: dict) -> str:
    """Exécute un outil et renvoie le texte du résultat (ou lève ErreurMeteo)."""
    demo = mode_demo()
    if nom == "meteo_actuelle":
        ville = lire_ville(arguments)
        lieu, actuel = meteo_actuelle_demo(ville) if demo else meteo_actuelle_reelle(ville)
        return texte_meteo_actuelle(lieu, actuel, demo)
    if nom == "previsions":
        ville = lire_ville(arguments)
        jours = lire_jours(arguments)
        lieu, quotidien = previsions_demo(ville, jours) if demo else previsions_reelles(ville, jours)
        return texte_previsions(lieu, quotidien, demo)
    raise KeyError(nom)


# ---------------------------------------------------------------------------
# 6. Le protocole MCP (JSON-RPC 2.0, un message JSON par ligne sur stdin/stdout)
# ---------------------------------------------------------------------------

def reponse(id_, resultat: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": resultat}


def erreur(id_, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def traiter_message(message) -> dict | None:
    """Reçoit un message du client, renvoie la réponse (ou None pour une notification)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        if isinstance(message, dict) and "method" not in message and ("result" in message or "error" in message):
            return None  # une réponse du client à une requête qu'on n'a jamais faite : on ignore
        return erreur(message.get("id") if isinstance(message, dict) else None, -32600, "Requête invalide")

    methode = message["method"]
    params = message.get("params") or {}
    if "id" not in message:
        # Notification (« notifications/initialized », « notifications/cancelled »…) : jamais de réponse.
        return None
    id_ = message["id"]

    if methode == "initialize":
        demandee = params.get("protocolVersion")
        version = demandee if demandee in VERSIONS_PROTOCOLE else VERSIONS_PROTOCOLE[0]
        return reponse(id_, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": NOM, "title": "Octo météo", "version": VERSION},
            "instructions": "Outils météo en français (Open-Meteo, sans clé). "
                            "Utilise meteo_actuelle pour « quel temps fait-il » et previsions pour les jours à venir.",
        })
    if methode == "ping":
        return reponse(id_, {})
    if methode == "tools/list":
        return reponse(id_, {"tools": OUTILS})
    if methode == "tools/call":
        nom = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return erreur(id_, -32602, "Les arguments doivent être un objet JSON")
        try:
            texte = appeler_outil(nom, arguments)
            return reponse(id_, {"content": [{"type": "text", "text": texte}], "isError": False})
        except KeyError:
            return erreur(id_, -32602, f"Outil inconnu : {nom}")
        except ErreurMeteo as e:
            # Erreur « métier » : on la renvoie comme résultat pour que Claude puisse l'expliquer.
            return reponse(id_, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        except Exception as e:  # filet de sécurité : le serveur ne doit jamais tomber
            journal(f"erreur inattendue dans {nom} : {e!r}")
            return reponse(id_, {"content": [{"type": "text", "text": "Erreur inattendue du serveur météo."}],
                                 "isError": True})
    return erreur(id_, -32601, f"Méthode non prise en charge : {methode}")


def servir() -> None:
    """Boucle principale : lit stdin ligne par ligne, répond sur stdout."""
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    journal(f"démarré (version {VERSION}{', mode démo' if mode_demo() else ''})")
    for ligne in sys.stdin:
        ligne = ligne.strip()
        if not ligne:
            continue
        try:
            message = json.loads(ligne)
        except json.JSONDecodeError:
            resultat = erreur(None, -32700, "JSON illisible")
        else:
            resultat = traiter_message(message)
        if resultat is not None:
            sys.stdout.write(json.dumps(resultat, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    journal("arrêté (fin de l'entrée standard)")


def essai(ville: str) -> int:
    """`--essai "Ville"` : affiche météo + prévisions dans le terminal, sans Claude."""
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(appeler_outil("meteo_actuelle", {"ville": ville}))
        print()
        print(appeler_outil("previsions", {"ville": ville, "jours": 3}))
    except ErreurMeteo as e:
        print(f"Oups : {e}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str]) -> int:
    if "--version" in argv:
        print(f"{NOM} {VERSION}")
        return 0
    if "--aide" in argv or "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    if "--essai" in argv:
        i = argv.index("--essai")
        if i + 1 >= len(argv):
            print('Usage : python3 octo_meteo.py --essai "Nom de la ville" [--demo]', file=sys.stderr)
            return 2
        return essai(argv[i + 1])
    servir()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
