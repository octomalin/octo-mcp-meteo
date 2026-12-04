# octo-mcp-meteo

Serveur MCP météo pédagogique, en un seul fichier Python (`octo_meteo.py`), bibliothèque standard uniquement. Transport stdio, protocole JSON-RPC écrit à la main. Données Open-Meteo (sans clé).

## Commandes

- Tests : `python3 -m unittest discover -s tests -v` (aucun accès Internet ; `tests/test_client_officiel.py` est ignoré si `pip install mcp` n'a pas été fait).
- Essai manuel : `python3 octo_meteo.py --essai "Port-Octave" --demo`
- Ajout à Claude Code : `claude mcp add octo-meteo -- python3 "$(pwd)/octo_meteo.py"`

## Arborescence

- `octo_meteo.py` : tout le serveur, en 6 blocs (codes météo, appels Open-Meteo, mode démo, mise en forme, outils, protocole MCP)
- `tests/test_octo_meteo.py` : unitaires + protocole (sous-processus) + faux Open-Meteo local (`OCTO_METEO_GEO_URL` / `OCTO_METEO_API_URL`)
- `tests/test_client_officiel.py` : dialogue complet avec le client du SDK MCP officiel
- `docs/apercu.png` : capture de `--essai` en mode démo

## Règles

- Aucune dépendance externe dans `octo_meteo.py` : bibliothèque standard, compatible Python 3.9+.
- stdout = protocole MCP uniquement ; tout journal va sur stderr (`journal()`).
- Une erreur « normale » (ville introuvable, réseau, argument invalide) lève `ErreurMeteo` et revient comme résultat `isError: true` ; une méthode ou un outil inconnu revient en erreur JSON-RPC.
- Aucune clé API, aucun secret : Open-Meteo n'en demande pas. Garder la mention « Source : Open-Meteo.com (CC BY 4.0) » dans les réponses réelles.
- Exemples et mode démo 100 % fictifs (Port-Octave, Récif-les-Bains, Abysse-la-Grande) : pas de vraie ville dans la doc ni les tests.
- Les tests n'appellent jamais Internet. Textes en français, tutoiement.
