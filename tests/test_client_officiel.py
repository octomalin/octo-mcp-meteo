"""Test de compatibilité avec le client MCP officiel (SDK Python « mcp »).

Facultatif : ignoré si le paquet n'est pas installé (pip install mcp).
Il vérifie qu'un vrai client MCP accepte notre protocole écrit à la main.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "octo_meteo.py"

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
except ImportError:  # pragma: no cover
    ClientSession = None


@unittest.skipIf(ClientSession is None, "SDK MCP officiel non installé (pip install mcp)")
class TestClientOfficiel(unittest.TestCase):
    def test_dialogue_complet(self):
        async def scenario():
            params = StdioServerParameters(command=sys.executable, args=[str(SCRIPT), "--demo"])
            async with stdio_client(params) as (lecture, ecriture):
                async with ClientSession(lecture, ecriture) as session:
                    init = await session.initialize()
                    outils = await session.list_tools()
                    actuel = await session.call_tool("meteo_actuelle", {"ville": "Port-Octave"})
                    prev = await session.call_tool("previsions", {"ville": "Récif-les-Bains", "jours": 2})
                    oups = await session.call_tool("meteo_actuelle", {"ville": "Nulle-Part"})
                    return init, outils, actuel, prev, oups

        init, outils, actuel, prev, oups = asyncio.run(scenario())
        self.assertEqual(init.server_info.name, "octo-mcp-meteo")
        self.assertEqual(sorted(o.name for o in outils.tools), ["meteo_actuelle", "previsions"])
        self.assertFalse(actuel.is_error)
        self.assertIn("Port-Octave", actuel.content[0].text)
        self.assertEqual(prev.content[0].text.count("\n- "), 2)
        self.assertTrue(oups.is_error)


if __name__ == "__main__":
    unittest.main()
