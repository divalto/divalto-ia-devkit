#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La chaine d'appels sur les noms du graphe courant.

Le graphe courant (schema `mcp-1`) nomme le programme d'un appelant par son fichier, extension
comprise : `program_name` = `wmttrf028.dhsp` (mesure du 2026-10-21, appelants de
`Remplir_Wmtnt028`). La chaine d'appels ajoutait `.dhsp` a ce nom : `wmttrf028.dhsp.dhsp`.

Lancer : py -m unittest building-preaction-report/scripts/tests/test_graphe_courant.py
"""
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from build_report import _build_chain_of_blame  # noqa: E402


def _chaine(programme):
    candidates = {
        "relations": {"callers_of": [{"caller": "GetNextColis", "callee": "Remplir_Wmtnt028",
                                      "caller_program": programme, "call_kind": "xmt"}]},
        "functions": [{"name": "GetNextColis", "program": programme}],
    }
    return _build_chain_of_blame({"message_erreur": ""}, candidates, {"confirmed": []})


class TestNomsDuGrapheCourant(unittest.TestCase):

    def test_programme_nomme_avec_son_extension(self):
        noeuds = _chaine("wmttrf028.dhsp")["nodes"]
        appelant = [n for n in noeuds if n.get("name") == "GetNextColis"]
        self.assertEqual(["wmttrf028.dhsp"], [n["file"] for n in appelant])

    def test_programme_nomme_sans_extension(self):
        noeuds = _chaine("gtpm000")["nodes"]
        appelant = [n for n in noeuds if n.get("name") == "GetNextColis"]
        self.assertEqual(["gtpm000.dhsp"], [n["file"] for n in appelant])

    def test_aucun_fichier_a_double_extension(self):
        noeuds = _chaine("wmttrf028.dhsp")["nodes"]
        self.assertFalse([n for n in noeuds if str(n.get("file", "")).lower().endswith(".dhsp.dhsp")])


if __name__ == "__main__":
    unittest.main()
