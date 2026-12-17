#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests des scripts de post-migration, sans SQL Server (fonctions pures).

- **Nettoyage** (cas 1) : script de suppression garde par `IF OBJECT_ID`, une ligne par table, total
  des lignes ; script de reduction du journal avec le fichier et la cible.
- **Unites de reference** (cas 2) : seuls les dossiers avec des articles `STCOD = 2` entrent dans la
  table de decision ; `SOC.REFUN` existant repris, sinon `<UNITE>` ; unites `T023` listees en commentaire.
- **Fichiers hors pack** (cas 3) : standard et specifiques separes ; un specifique reste au pack
  cible seulement s'il a ete migre.

Lancer :
    py <skill>/tests/test_post.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import post_cleanup as pc        # noqa: E402
import post_units_check as pu    # noqa: E402
import compare_fhsql as cf       # noqa: E402


class TestPost(unittest.TestCase):
    def test_1_nettoyage(self):
        s = pc.drop_script("MA_BASE", [{"name": "CP_oldcolumns", "rows": 801786}, {"name": "DSO_old", "rows": 0}], "2026-10-20T11:40")
        self.assertIn("IF OBJECT_ID('dbo.[CP_oldcolumns]', 'U') IS NOT NULL DROP TABLE dbo.[CP_oldcolumns];", s)
        self.assertIn("-- 2 tables, 801786 lignes", s); self.assertIn("tables_copie_restantes", s)
        t = pc.shrink_script("MA_BASE", "ERPDIVALTO_log", 512, "SIMPLE")
        self.assertIn("DBCC SHRINKFILE (N'ERPDIVALTO_log', 512);", t); self.assertIn("CHECKPOINT;", t)

    def test_2_unites(self):
        etat = [{"DOS": "100     ", "STCOD": 2, "nb": 28, "sans_aucune_unite": 28}, {"DOS": "100     ", "STCOD": 1, "nb": 5, "sans_aucune_unite": 5},
                {"DOS": "998     ", "STCOD": 2, "nb": 443, "sans_aucune_unite": 443}, {"DOS": "996     ", "STCOD": 1, "nb": 3, "sans_aucune_unite": 3}]
        soc = [{"DOS": "100     ", "REFUN": "P   "}, {"DOS": "998     ", "REFUN": "    "}, {"DOS": "996     ", "REFUN": ""}]
        t023 = [{"DOS": "998     ", "REFUN": "P   ", "nb": 1}, {"DOS": "998     ", "REFUN": "M3  ", "nb": 1}]
        tpl, concerned = pu.build_template(etat, soc, t023, "2026-10-20")
        self.assertEqual(concerned, ["100", "998"], "996 n'a que du hors stock")
        self.assertIn("('100', 'P')", tpl); self.assertIn("('998', '<UNITE>')", tpl)
        self.assertIn("unites T023 : P M3", tpl); self.assertIn("dossier 998 STCOD 2 : 443 articles", tpl)
        self.assertIn("WHERE a.STCOD = 2 AND a.REFUN = ''", tpl)

    def test_3_hors_pack(self):
        after = [{"FichierHarmony": "gtfart.dhfi", "Dico": "gtfdd.dhsd", "Version": "223"},
                 {"FichierHarmony": "ppfx.dhfi", "Dico": "ppfdsndd.dhsd", "Version": "2101"},
                 {"FichierHarmony": "mifft.dhfi", "Dico": "mifdd.dhsd", "Version": "7.1"},
                 {"FichierHarmony": "miftab.dhfi", "Dico": "mifdd.dhsd", "Version": "223"}]
        hp = cf.files_not_at_pack(after, "223")
        self.assertEqual(hp["standard"], [("ppfx.dhfi", "2101")])
        self.assertEqual(hp["specifiques"], [("mifft.dhfi", "7.1")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
