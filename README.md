# 🐙 octo-mcp-meteo

**Un petit serveur MCP météo pour Claude, en un seul fichier Python.** Tu le branches à Claude Code (ou Claude Desktop) et Claude sait répondre à « quel temps fait-il ? » avec la vraie météo. Et surtout, tu peux lire le code pour comprendre comment on donne un nouvel outil à Claude.

👉 **Le code : [octo_meteo.py](octo_meteo.py)** · un seul fichier, ~500 lignes commentées en français, zéro dépendance.

![Essai d'octo-mcp-meteo dans le terminal, en mode démo (ville fictive)](docs/apercu.png)

## Ce que ça fait

- Deux outils pour Claude :
  - **`meteo_actuelle(ville)`** : temps, température, ressenti, humidité, précipitations et vent, en ce moment.
  - **`previsions(ville, jours)`** : les prévisions jour par jour, de 1 à 7 jours (3 par défaut).
- Les réponses sont en français (« vendredi 4 décembre : 🌧️ Pluie, 3 à 9 °C, pluie 80 % »).
- Un **mode démo** avec des villes 100 % inventées (Port-Octave, Récif-les-Bains, Abysse-la-Grande), sans Internet : parfait pour tester ou faire une démo.

## Gratuit, sans clé, sans dépendance

- La météo vient d'**[Open-Meteo](https://open-meteo.com)** : gratuit pour un usage non commercial, **sans inscription ni clé API**. Rien à configurer, aucun secret à cacher.
- Uniquement la **bibliothèque standard de Python** (3.9 ou plus) : pas de `pip install`.
- Le serveur ne garde rien : il reçoit un nom de ville, interroge Open-Meteo, renvoie le texte à Claude. C'est tout.

## Installer dans Claude Code

```bash
git clone https://github.com/octomalin/octo-mcp-meteo.git
cd octo-mcp-meteo
claude mcp add octo-meteo -- python3 "$(pwd)/octo_meteo.py"
```

Sous Windows (PowerShell), remplace `python3` par `python` :

```powershell
claude mcp add octo-meteo -- python "$PWD\octo_meteo.py"
```

Relance Claude Code, tape `/mcp` : **octo-meteo** doit apparaître avec ses 2 outils. Puis demande simplement : *« Quel temps fera-t-il demain chez moi, à <ta ville> ? »*

Pour essayer d'abord sans Internet, ajoute `--demo` à la fin de la commande et demande la météo à **Port-Octave**.

## Installer dans Claude Desktop

Dans **Réglages → Développeur → Modifier la config**, ajoute dans `claude_desktop_config.json` :

```json
{
  "mcpServers": {
    "octo-meteo": {
      "command": "python3",
      "args": ["/chemin/vers/octo-mcp-meteo/octo_meteo.py"]
    }
  }
}
```

(Sous Windows : `"command": "python"` et un chemin du type `"C:\\Users\\toi\\octo-mcp-meteo\\octo_meteo.py"`.) Redémarre Claude Desktop.

## Essayer sans Claude

```bash
python3 octo_meteo.py --essai "Port-Octave" --demo   # données fictives, sans Internet
python3 octo_meteo.py --essai "Ta ville"             # vraie météo (Internet nécessaire)
```

## Comment ça marche (MCP en 4 messages)

MCP (Model Context Protocol), c'est la façon standard de brancher un outil sur Claude. En local, Claude lance le script et lui parle par l'entrée/sortie standard : **une ligne de JSON par message** (du JSON-RPC 2.0).

1. **`initialize`** : Claude dit bonjour et sa version du protocole ; le serveur répond avec son nom et « je fournis des outils ».
2. **`tools/list`** : Claude demande la liste des outils ; le serveur décrit `meteo_actuelle` et `previsions` (nom, description, paramètres attendus en JSON Schema).
3. **`tools/call`** : quand tu poses une question météo, Claude appelle l'outil avec `{"ville": "…"}`.
4. Le serveur renvoie un **texte** que Claude lit et reformule pour toi. Si la ville n'existe pas, il renvoie `isError: true` avec une explication, et Claude te la transmet.

Essaie à la main (mode démo) :

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"meteo_actuelle","arguments":{"ville":"Port-Octave"}}}' | python3 octo_meteo.py --demo
```

Règle d'or : **stdout est réservé au protocole**. Les messages de suivi partent sur stderr, sinon Claude recevrait du texte qu'il ne comprend pas.

Le protocole est écrit à la main pour qu'on voie tout. Pour un vrai projet plus gros, le SDK officiel (`pip install mcp`) fait ce travail pour toi : le test `tests/test_client_officiel.py` vérifie d'ailleurs que le client officiel accepte ce serveur.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

20 tests, sans Internet : fonctions de mise en forme, protocole (poignée de main, notifications, erreurs), vrais appels HTTP vers un faux Open-Meteo local, ligne de commande, et compatibilité avec le client MCP officiel (ignoré si `mcp` n'est pas installé).

## Comment Octave l'a construit

Prompt de départ donné à Claude :

> Écris un serveur MCP météo en Python, en un seul fichier, sans aucune dépendance (bibliothèque standard uniquement), pour apprendre comment fonctionne le protocole. Deux outils : météo actuelle et prévisions sur 1 à 7 jours, à partir d'une ville. Utilise Open-Meteo (gratuit, sans clé). Réponses en français, erreurs expliquées gentiment, journaux sur stderr. Ajoute un mode démo avec des villes inventées, sans Internet, et des tests qui n'appellent jamais Internet.

Ensuite : tests avec un faux Open-Meteo local, vérification avec le client MCP officiel, et relecture pour que chaque bloc du fichier se lise comme un petit cours. 🐙

## Crédits

Données météo : [Open-Meteo.com](https://open-meteo.com), sous licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Codes météo : norme WMO.

---

Licence [MIT](LICENSE) · Fait par [Octomalin](https://github.com/octomalin) · Suivre Octave sur [Instagram](https://www.instagram.com/octomalin) et [TikTok](https://www.tiktok.com/@octomalin)
