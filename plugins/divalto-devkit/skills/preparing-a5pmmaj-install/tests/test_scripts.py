#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests des scripts de `preparing-a5pmmaj-install` qui ne dependent pas de xwin7.

Ce que ces cas gardent, et pourquoi :

- **Le cheminement** (cas 1 a 4) : suivre les lignes `<DE>a<VERS>b` en ignorant les lignes
  identite, respecter la casse d'origine (`x.10`), produire les noms de dossier `VersionX10`,
  refuser une version inconnue ou non atteignable (branche `7.5e -> W.4` isolee). Une erreur ici
  ferait preparer les mauvais dossiers de version, silencieusement.
- **Le journal xwin7** (cas 5) : `[TOTAL_ERRORS]`, dedoublonnage des erreurs (chaque controle
  tourne deux fois), suppression du prefixe `Dictionnaire : <chemin>. `, encodage cp1252.
- **Les ruptures** (cas 6) : premiere version KO apres un OK, par dico.
- **Le placement** (cas 7 et 8) : variante active a partir de sa version de rupture et pour les
  suivantes, `.dhdt` vide cree quand la surcharge n'en a pas, dry-run qui n'ecrit rien,
  refus d'une version de rupture hors cheminement.
- **L'extraction** (cas 9) : reperage de `installationSql.txt` et des dossiers de version dans un
  `.zip` (le `.7z` reel passe par 7-Zip, non teste ici).

Lancer :
    py <skill>/tests/test_scripts.py
"""
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

import migration_path as mp          # noqa: E402
import xwin_fusiondico as xf         # noqa: E402
import check_overloads_matrix as cm  # noqa: E402
import place_overloads as po         # noqa: E402
import extract_install as ei         # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "installationSql_sample.txt")


class TestCheminement(unittest.TestCase):
    def setUp(self):
        self.transitions, self.packs, self.labels, self.warnings = mp.parse_installation_sql(FIXTURE)

    def test_1_x5_vers_x11(self):
        steps = mp.compute_path(self.transitions, self.labels, self.packs, "X.5", "x.11")
        self.assertEqual([s["version"] for s in steps], ["X.6", "X.7", "X.8", "X.9", "x.10", "x.11"])
        self.assertEqual([s["dossier"] for s in steps], ["VersionX6", "VersionX7", "VersionX8", "VersionX9", "VersionX10", "VersionX11"])
        self.assertEqual(steps[0]["pack"], "216c")
        self.assertEqual(steps[-1]["pack"], "221")      # <COMPSQLMANDATORY> ne pollue pas le pack
        self.assertEqual(self.warnings, [])

    def test_2_depart_75_passe_par_x2_sans_w4(self):
        steps = mp.compute_path(self.transitions, self.labels, self.packs, "7.5", "X.4")
        self.assertEqual([s["version"] for s in steps], ["7.5a", "7.5b", "X.2", "X.2a", "X.2b", "X.3", "X.4"])
        self.assertNotIn("W.4", [s["version"] for s in steps])

    def test_3_casse_ignoree_en_entree(self):
        steps = mp.compute_path(self.transitions, self.labels, self.packs, "x.5", "X.11")
        self.assertEqual(steps[-1]["version"], "x.11")   # ecriture d'origine conservee

    def test_4_versions_inconnues_ou_non_atteignables(self):
        with self.assertRaises(ValueError):
            mp.compute_path(self.transitions, self.labels, self.packs, "X.99", "x.11")
        with self.assertRaises(ValueError):
            mp.compute_path(self.transitions, self.labels, self.packs, "x.11", "X.5")   # pas de retour arriere
        with self.assertRaises(ValueError):
            mp.compute_path(self.transitions, self.labels, self.packs, "7.5e", "X.2")   # branche W.4 n'y mene pas


class TestJournalEtRuptures(unittest.TestCase):
    def test_5_parse_journal_dedoublonne_et_nettoie(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "xwin_gtfdd.txt")
            lines = [
                "[TOTAL_ERRORS]3",
                "[ERROR]Dictionnaire : \\dev\\versionx7\\gtfdd.dhsd. Dans le champ UArt, les champs DLUOMois et couleti se chevauchent.",
                "[ERROR]Dictionnaire : \\dev\\versionx7\\gtfdd.dhsd. Dans le champ UArt, les champs DLUOMois et couleti se chevauchent.",
                "[ERROR]Le champ <ClasCodBfa> existe déjà dans le dictionnaire ! Cette définition du champ est ignorée.",
            ]
            with open(path, "w", encoding="cp1252", newline="\r\n") as fh:
                fh.write("\n".join(lines) + "\n")
            total, errors = xf.parse_journal(path)
            self.assertEqual(total, 3)
            self.assertEqual(len(errors), 2)
            self.assertEqual(errors[0], "Dans le champ UArt, les champs DLUOMois et couleti se chevauchent.")
            self.assertTrue(errors[1].startswith("Le champ <ClasCodBfa> existe déjà"))
            self.assertEqual(xf.parse_journal(os.path.join(tmp, "absent.txt")), (None, []))
        finally:
            shutil.rmtree(tmp)

    def test_6_ruptures(self):
        versions = ["X6", "X7", "X8"]
        results = [
            {"version": "X6", "dico": "gtfdd", "statut": "OK"}, {"version": "X7", "dico": "gtfdd", "statut": "KO"},
            {"version": "X8", "dico": "gtfdd", "statut": "KO"},
            {"version": "X6", "dico": "a5dd", "statut": "OK"}, {"version": "X7", "dico": "a5dd", "statut": "OK"},
            {"version": "X8", "dico": "a5dd", "statut": "OK"},
            {"version": "X6", "dico": "ccfdd", "statut": "KO"},
        ]
        rup = cm.compute_ruptures(results, versions, ["a5dd", "ccfdd", "gtfdd"])
        self.assertEqual(rup["gtfdd"], {"version": "X7", "derniere_ok": "X6"})
        self.assertEqual(rup["ccfdd"], {"version": "X6", "derniere_ok": None})
        self.assertNotIn("a5dd", rup)


class TestPlacement(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.install = os.path.join(self.tmp, "erpdivalto")
        for v in ("X6", "X7", "X8"):
            os.makedirs(os.path.join(self.install, "Version" + v))
        self.sur = os.path.join(self.tmp, "fichiers")
        os.makedirs(self.sur)
        for name, content in (("a5ddu.dhsd", b"a5 origine"), ("a5ddu.dhdt", b""), ("gtfddu.dhsd", b"gt origine")):
            with open(os.path.join(self.sur, name), "wb") as fh:
                fh.write(content)
        self.variant = os.path.join(self.tmp, "surcharges", "X7")
        os.makedirs(self.variant)
        with open(os.path.join(self.variant, "gtfddu.dhsd"), "wb") as fh:
            fh.write(b"gt variante X7")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _read(self, v, name):
        with open(os.path.join(self.install, "Version" + v, name), "rb") as fh:
            return fh.read()

    def test_7_variante_active_a_partir_de_la_rupture(self):
        plan = po.plan_placement(self.install, ["X6", "X7", "X8"], self.sur, {"X7": self.variant})
        self.assertEqual(len(plan), 6)
        po.apply_plan(plan)
        self.assertEqual(self._read("X6", "gtfddu.dhsd"), b"gt origine")
        self.assertEqual(self._read("X7", "gtfddu.dhsd"), b"gt variante X7")
        self.assertEqual(self._read("X8", "gtfddu.dhsd"), b"gt variante X7")
        for v in ("X6", "X7", "X8"):
            self.assertEqual(self._read(v, "a5ddu.dhsd"), b"a5 origine")
            self.assertTrue(os.path.isfile(os.path.join(self.install, "Version" + v, "gtfddu.dhdt")))  # cree vide
            self.assertEqual(self._read(v, "gtfddu.dhdt"), b"")
        labels = {(p["version"], p["dico"]): p["variante"] for p in plan}
        self.assertEqual(labels[("X6", "gtfddu")], "origine")
        self.assertEqual(labels[("X8", "gtfddu")], "variante X7")
        self.assertTrue(all(p["type"] == "surcharge" for p in plan))

    def test_8_dry_run_et_refus(self):
        plan = po.plan_placement(self.install, ["X6", "X7"], self.sur, {})
        self.assertFalse(os.path.exists(os.path.join(self.install, "VersionX6", "a5ddu.dhsd")))  # rien ecrit sans apply
        self.assertEqual(len(plan), 4)
        with self.assertRaises(ValueError):
            po.plan_placement(self.install, ["X6"], self.sur, {"X9": self.variant})            # rupture hors cheminement
        with self.assertRaises(FileNotFoundError):
            po.plan_placement(self.install, ["X6", "X9"], self.sur, {})                         # dossier de version absent


class TestExtraction(unittest.TestCase):
    def test_9_zip_et_reperage(self):
        tmp = tempfile.mkdtemp()
        try:
            archive = os.path.join(tmp, "install_p999.zip")
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("install/erpdivalto/installationSql.txt", "<VERSIONUX>X.5<PACK>215\r\n")
                zf.writestr("install/erpdivalto/VersionX5/a5dd.dhsd", "x")
                zf.writestr("install/erpdivalto/VersionX6/a5dd.dhsd", "x")
            dest = os.path.join(tmp, "migration")
            ei.extract(archive, dest)
            install_dir, sql = ei.locate_install(dest)
            self.assertEqual(os.path.basename(install_dir), "erpdivalto")
            self.assertTrue(sql.endswith("installationSql.txt"))
            self.assertEqual(ei.locate_install(os.path.join(tmp, "vide")), (None, None))
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
