#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests des scripts de `running-a5pmmaj-migration` qui ne dependent ni de SQL Server,
ni d'Xwpf, ni du registre.

Ce que ces cas gardent, et pourquoi :

- **Le journal A5PMMAJ** (cas 1 et 2) : synchros reussies dans l'ordre, scripts comptes une fois
  malgre la ligne doublee, verdict TERMINEE AVEC SUCCES / EN COURS, encodage cp1252. Une erreur ici
  ferait croire a une migration finie ou en echec.
- **Les scripts SQL corriges** (cas 3b) : leur dossier entre dans les implicites apres scripts_std
  et avant le pack, sans recopie.
- **Les implicites de migration** (cas 3 et 4) : les sept lignes dans l'ordre de la procedure (scripts_std
  avant le pack), activation qui sauvegarde l'actuel, pas de double sauvegarde, restauration.
- **Le controle des scripts du cheminement** (cas 5) : scripts d'installationSql.txt des versions
  demandees, manquants dans le dossier objets (cas du fix absent du pack local).
- **La comparaison de FHSQL** (cas 6) : nouveaux, disparus, specifiques conserves, changements de
  version ; `--expect-identical`.
- **L'empreinte du schema** (cas 7) : deterministe, insensible a l'ordre des lignes, sensible a
  une colonne.
- **Les variables MIGRATION_*** (cas 8) : slash final retire, PARAM = DICO par defaut.
- **Le plan de remise a l'etat de depart** (cas 9) : chemins et etapes, sans rien copier.
- **Les petits analyseurs du poste** (cas 10) : xlib.txt, chaine CONNECT sans secret.
- **L'autonomie** (cas 11) : le FHSQL se lit par la copie de `read_isam.py` embarquee dans
  `scripts/`, jamais par celle d'un autre skill.

Lancer :
    py <skill>/tests/test_scripts.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, SCRIPTS)

import watch_a5pmmaj as watch          # noqa: E402
import activate_implicites as ai       # noqa: E402
import setup_migration_dir as sm       # noqa: E402
import compare_fhsql as cf             # noqa: E402
import sqlhelper                       # noqa: E402
import run_a5pmmaj as run              # noqa: E402
import reset_fhsql as rf               # noqa: E402
import check_workstation as cw         # noqa: E402


class TestJournal(unittest.TestCase):
    def test_1_journal_complet(self):
        st = watch.parse(os.path.join(FIX, "a5pmmaj_sql_sample_journal.txt"))   # pas en .log : ignore par git et par l'export
        self.assertEqual(st["de"], "X.5"); self.assertEqual(st["vers"], "223")
        self.assertEqual(st["synchros_ok"], ["X6", "X7", "X8", "X9", "X10", "X11", "X12", "X13"])
        self.assertEqual(st["synchros_ko"], []); self.assertEqual(st["scripts_ko"], [])
        self.assertGreater(st["scripts_ok"], 0)
        self.assertTrue(st["termine"]); self.assertTrue(st["succes"])
        self.assertEqual(watch.etat(st), "TERMINEE AVEC SUCCES")
        self.assertIn("ma_base", st["chemins"]["Chemin du dossier des dictionnaires actuels"].lower())

    def test_2_journal_en_cours_et_erreur(self):
        tmp = tempfile.mkdtemp()
        try:
            p = os.path.join(tmp, "a5pmmaj_sql_x.log")
            lines = ["20/10/2026 10:04:16                      *** Debut du programme de migration ***",
                     "20/10/2026 10:04:16                      Migration d'une version X.5  vers une version 223",
                     "20/10/2026 10:05:37                     Synchronisation r\xe9ussie vers /x/versionx6",
                     "20/10/2026 10:06:00                     Script /objets/p/a.sql ex\xe9cut\xe9 avec succ\xe8s",
                     "20/10/2026 10:06:00                     Script /objets/p/a.sql ex\xe9cut\xe9 avec succ\xe8s",
                     "20/10/2026 10:06:01                     Script /objets/p/b.sql ex\xe9cut\xe9 avec succ\xe8s"]
            with open(p, "w", encoding="cp1252") as fh:
                fh.write("\n".join(lines) + "\n")
            st = watch.parse(p)
            self.assertEqual(st["scripts_ok"], 2, "ligne doublee comptee une fois")
            self.assertEqual(watch.etat(st), "EN COURS"); self.assertIsNone(st["succes"])
            with open(p, "a", encoding="cp1252") as fh:
                fh.write("20/10/2026 10:27:46                     ===> Erreur code 3 lors de la synchronisation vers /x/versionx12\n"
                         "20/10/2026 10:27:46                     ===> Il y a eu des erreurs lors de la migration\n"
                         "20/10/2026 10:27:46                      *** Fin du programme de migration ***\n")
            st = watch.parse(p)
            self.assertEqual(len(st["synchros_ko"]), 1); self.assertTrue(st["termine"]); self.assertFalse(st["succes"])
            self.assertEqual(watch.etat(st), "TERMINEE AVEC ERREURS")
        finally:
            shutil.rmtree(tmp)


class TestImplicites(unittest.TestCase):
    def test_3_sept_lignes(self):
        l = sm.build_impltmp("/divalto/migration/MA_BASE/install/erpdivalto", "/specifs/proj/migration/scripts_std", "MA_BASE", "v2026_erpX13_sp223c")
        self.assertEqual(l, ["/divalto/migration/MA_BASE/install/erpdivalto/", "/specifs/proj/migration/scripts_std/", "//localhost/MA_BASE",
                             "/Divalto/sys/", "/sources/v2026_erpX13_sp223c/", "/objets/v2026_erpX13_sp223c/", "/fichiers/v2026_erpX13_sp223c/"])

    def test_3b_scripts_sql_corriges(self):
        """Les scripts corriges par checking-sql-migration-overloads restent dans leur dossier :
        A5PMMAJ les prend par les implicites (premier trouve), apres scripts_std et avant le pack."""
        sept = sm.build_impltmp("/divalto/migration/MA_BASE/install/erpdivalto", "/specifs/p/migration/scripts_std",
                                "MA_BASE", "v2026_erpX13_sp223c")
        huit = sm.build_impltmp("/divalto/migration/MA_BASE/install/erpdivalto", "/specifs/p/migration/scripts_std",
                                "MA_BASE", "v2026_erpX13_sp223c",
                                impl_sql_corriges="/specifs/p/out/migration/sql-corriges")
        self.assertEqual(len(sept), 7)
        self.assertEqual(len(huit), 8)
        sc = huit.index("/specifs/p/out/migration/sql-corriges/")
        self.assertLess(huit.index("/specifs/p/migration/scripts_std/"), sc, "scripts_std garde la main")
        self.assertLess(sc, huit.index("/objets/v2026_erpX13_sp223c/"), "avant le pack")
        self.assertEqual([l for l in huit if l != "/specifs/p/out/migration/sql-corriges/"], sept)
        # par la ligne de commande, en dry-run (rien n'est ecrit)
        tmp = tempfile.mkdtemp()
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                sm.main(["--migration-dir", tmp, "--base", "MA_BASE", "--fhsql-dir", tmp,
                         "--install-dir", tmp, "--impl-install", "/divalto/migration/MA_BASE/install/erpdivalto/",
                         "--impl-scripts", "/specifs/p/migration/scripts_std/", "--pack", "v2026_erpX13_sp223c",
                         "--impl-sql-corriges", "/specifs/p/out/migration/sql-corriges/", "--dry-run", "--json"])
            res = json.loads(buf.getvalue())
        finally:
            shutil.rmtree(tmp)
        self.assertIn("/specifs/p/out/migration/sql-corriges/", res["impltmp"])

    def test_4_activation_restauration(self):
        tmp = tempfile.mkdtemp()
        try:
            sysd = os.path.join(tmp, "sys"); mig = os.path.join(tmp, "migration"); os.makedirs(sysd); os.makedirs(mig)
            with open(os.path.join(sysd, "impltmp.txt"), "w") as fh:
                fh.write("/specifs/proj/\n//localhost/MA_BASE\n")
            with open(os.path.join(mig, "impltmp.txt"), "w") as fh:
                fh.write("\n".join(sm.build_impltmp("/a", "/b", "MA_BASE", "p")) + "\n")
            self.assertEqual(ai.status(sysd, mig), "AUTRES (sys differe de la migration et de la sauvegarde)")
            rc, msg = ai.activate(sysd, mig); self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(os.path.join(mig, ai.BACKUP_NAME)))
            self.assertEqual(ai.status(sysd, mig), "ACTIFS (sys = implicites de migration)")
            rc, msg = ai.activate(sysd, mig); self.assertIn("deja actifs", msg)
            self.assertEqual(ai.read_lines(os.path.join(mig, ai.BACKUP_NAME)), ["/specifs/proj/", "//localhost/MA_BASE"], "la sauvegarde n'est pas ecrasee")
            rc, msg = ai.restore(sysd, mig); self.assertEqual(rc, 0)
            self.assertEqual(ai.status(sysd, mig), "PROJET (sys = sauvegarde d'avant migration)")
        finally:
            shutil.rmtree(tmp)


class TestScripts(unittest.TestCase):
    def test_5_scripts_du_cheminement(self):
        inst = os.path.join(FIX, "installationSql_sample.txt")
        scripts = sm.scripts_of_versions(inst, ["x.13"])
        self.assertGreater(len(scripts), 10)
        self.assertTrue(all(v.lower() == "x.13" for v, _, _ in scripts))
        tmp = tempfile.mkdtemp()
        try:
            names = [s for _, _, s in scripts]
            for s in names[:-2]:
                open(os.path.join(tmp, s.upper()), "w").close()   # casse differente : doit etre trouve
            chk = sm.check_scripts(inst, ["x.13"], tmp)
            self.assertEqual(chk["nb_scripts"], len(scripts))
            self.assertEqual([s for _, _, s in chk["manquants"]], names[-2:])
        finally:
            shutil.rmtree(tmp)


class TestFhsql(unittest.TestCase):
    def test_6_comparaison(self):
        before = [{"FichierHarmony": "gtfart.dhfi", "Dico": "gtfdd.dhsd", "Version": "X.5"},
                  {"FichierHarmony": "mifft.dhfi", "Dico": "mifdd.dhsd", "Version": "7.1"},
                  {"FichierHarmony": "gtfold.dhfi", "Dico": "gtfdd.dhsd", "Version": "X.5"}]
        after = [{"FichierHarmony": "GTFART.dhfi", "Dico": "gtfdd.dhsd", "Version": "223"},
                 {"FichierHarmony": "mifft.dhfi", "Dico": "mifdd.dhsd", "Version": "7.1"},
                 {"FichierHarmony": "gtfcfg.dhfi", "Dico": "gtfdd.dhsd", "Version": "223"}]
        r = cf.compare_records(before, after)
        self.assertEqual(r["nouveaux"], ["gtfcfg.dhfi"]); self.assertEqual(r["disparus"], ["gtfold.dhfi"])
        self.assertEqual(r["specifiques"], ["mifft.dhfi"]); self.assertEqual(r["specifiques_version_changee"], [])
        self.assertEqual(r["changements_version"], {"X.5 -> 223": 1}); self.assertFalse(r["identiques"])
        self.assertTrue(cf.compare_records(before, before)["identiques"])


class TestEmpreinte(unittest.TestCase):
    def test_7_empreinte(self):
        rows = [{"TABLE_NAME": "ART", "COLUMN_NAME": "REF", "DATA_TYPE": "char", "CHARACTER_MAXIMUM_LENGTH": 20},
                {"TABLE_NAME": "ART", "COLUMN_NAME": "DOS", "DATA_TYPE": "char", "CHARACTER_MAXIMUM_LENGTH": 3}]
        a = sqlhelper.fingerprint_from_rows(rows); b = sqlhelper.fingerprint_from_rows(list(reversed(rows)))
        self.assertEqual(a, b); self.assertEqual(a["nb_tables"], 1); self.assertEqual(a["nb_colonnes"], 2)
        c = sqlhelper.fingerprint_from_rows(rows + [{"TABLE_NAME": "T085", "COLUMN_NAME": "VATEXCOD", "DATA_TYPE": "char", "CHARACTER_MAXIMUM_LENGTH": 20}])
        self.assertNotEqual(a["empreinte"], c["empreinte"]); self.assertEqual(c["nb_tables"], 2)


class TestLancement(unittest.TestCase):
    def test_8_variables(self):
        env = run.build_env("MA_BASE", "223", "/divalto/migration/MA_BASE/install/erpdivalto/")
        self.assertEqual(env["MIGRATION_DICO"], "/divalto/migration/MA_BASE/install/erpdivalto")
        self.assertEqual(env["MIGRATION_PARAM"], env["MIGRATION_DICO"]); self.assertEqual(env["MIGRATION_SURCHARGE"], "")
        self.assertEqual(env["MIGRATION_VERSION"], "223")

    def test_9_plan_reset(self):
        p = rf.plan(r"C:\proj\migration", "MA_BASE", r"C:\divalto\MA_BASE", stamp="20260101000000")
        self.assertTrue(p["depart"].endswith(os.path.join("FHSQL_depart", "MA_BASE")))
        self.assertIn("FHSQL_apres_20260101000000", p["sauvegarde_courant"]); self.assertEqual(len(p["etapes"]), 3)

    def test_10_analyseurs_poste(self):
        self.assertTrue(cw.check_xlib("ligne1\nMA_BASE;SRV;...\n", "ma_base")); self.assertFalse(cw.check_xlib("AUTRE\n", "MA_BASE"))
        c = cw.parse_connect("DSN=IMPLTMP;Trusted_Connection=Yes;APP=Divalto;DATABASE=MA_BASE;PWD=secret")
        self.assertEqual(c, {"DSN": "IMPLTMP", "TRUSTED_CONNECTION": "Yes", "DATABASE": "MA_BASE"})


class TestAutonomie(unittest.TestCase):
    def test_11_read_isam_embarque(self):
        """Le FHSQL se lit par la copie de read_isam.py embarquee dans scripts/, jamais par celle
        d'un autre skill trouvee dans le cache du plugin."""
        ancien = os.environ.pop("READ_ISAM", None)
        try:
            ri = cf.find_read_isam()
        finally:
            if ancien is not None:
                os.environ["READ_ISAM"] = ancien
        self.assertIsNotNone(ri, "copie embarquee de read_isam.py absente")
        self.assertEqual(os.path.dirname(os.path.abspath(ri)), os.path.abspath(SCRIPTS))
        # check_workstation : la lecture de la chaine CONNECT part bien du script embarque
        # (un FHSQL vide fait echouer read_isam lui-meme, pas sa recherche)
        tmp = tempfile.mkdtemp()
        try:
            res, err = cw.read_connect(tmp)
        finally:
            shutil.rmtree(tmp)
        self.assertIsNone(res)
        self.assertNotIn("introuvable a cote du script", err or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
