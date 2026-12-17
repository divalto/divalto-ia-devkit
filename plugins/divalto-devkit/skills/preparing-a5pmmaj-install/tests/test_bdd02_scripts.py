#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests des scripts de preparation des repertoires de version (passe standard, cannibalisations,
dictionnaires specifiques, placement des specifiques). Fixtures synthetiques en repertoire
temporaire : de petits `.dhsd` cp1252 + CRLF qui reproduisent les cas rencontres sur un projet reel.

Ce que ces cas gardent, et pourquoi :

- **La regle de xwin7** (cas 1) : `taille memoire >= taille + 2 x LgPack`, avec le piege du
  script devkit qui n'augmente que la premiere valeur de `Taille=`.
- **Une cannibalisation reconnue par ses lignes fonctionnelles** (cas 2), pas par les lignes
  `Version=`/`DateM=` ; la copie identique est "sans objet" ; le rattrapage par le standard se lit
  a la premiere version qui contient les lignes ajoutees.
- **Les champs homonymes d'un specifique** (cas 3) : seul un champ dont la Nature suit le
  standard initial et change dans le standard final est "a aligner" ; un champ a semantique
  propre ne l'est pas.
- **Le placement d'un specifique** (cas 4) : `<dico>.dhsd` et sa variante active des sa version
  de rupture, a cote des surcharges `<dico>u.dhsd`.

Lancer :
    py <skill>/tests/test_bdd02_scripts.py
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import check_std_memory as csm       # noqa: E402
import find_cannibalisations as fc   # noqa: E402
import compare_spe_fields as csf     # noqa: E402
import place_overloads as po         # noqa: E402


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="cp1252", newline="\r\n") as fh:
        fh.write(text)


def std_dico(grref=41, proploc=False, bad_table=False):
    out = [";>xwinobj      dictionnaire", "[Dictionnaire]", "Version=6,,,20220101000000,ROOT", "Nom=gtfdd.dhsd,gtfdd.dhsd,1",
           "[CHAMP]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=GrRef,Reference,1", "Gel=3", "Nature=%d" % grref, "Flags=n,1,n,n,n,n,n,n,n",
           "[CHAMP]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=Lib80,Libelle,1", "Gel=3", "Nature=80", "Flags=n,1,n,n,n,n,n,n,n",
           "[TABLE]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=PrdtAssor,Assortiment,1", "DateM=0000000000000000",
           "Taille=%s" % ("100,90" if bad_table else "200,200"), "Pack=0,0", "[CHAMPS]", "Nom=GrRef,1,2,N,0,0,N,3", "Nom=Lib80,%d,2,N,0,0,N,3" % (grref + 1), "[/CHAMPS]"]
    if proploc:
        out += ["[PROPLOC]", "ZoomRes=1", "Nom=Lib80", "[/PROPLOC]"]
    out += ["[BASE]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=GtfPrdt,Produits,1", "[TABLES]", "Nom=PrdtAssor,0", "[/TABLES]"]
    return "\n".join(out) + "\n"


def spe_dico(grref=41):
    return "\n".join([
        ";>xwinobj      dictionnaire", "[Dictionnaire]", "Version=6,,,20220101000000,ROOT", "Nom=mifdd.dhsd,mifdd.dhsd,1",
        "[CHAMP]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=GrRef,Reference,1", "Gel=1", "Nature=%d" % grref, "Flags=n,1,n,n,n,n,n,n,n",
        "[CHAMP]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=Lib80,Mon libelle,1", "Gel=1", "Nature=20", "Flags=n,1,n,n,n,n,n,n,n",
        "[CHAMP]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=MiCode,Code,1", "Gel=1", "Nature=10", "Flags=n,1,n,n,n,n,n,n,n",
        "[TABLE]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=ft,Fiche travail,1", "Taille=500,500", "Pack=0,0",
        "[CHAMPS]", "Nom=MiCode,1,2,N,0,0,N,1", "Nom=GrRef,11,2,N,0,0,N,1", "[/CHAMPS]",
        "[TABLE]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=wrk,Travail,1", "Taille=100,100", "Pack=0,0",
        "[CHAMPS]", "Nom=Lib80,1,2,N,0,0,N,1", "[/CHAMPS]",
        "[BASE]", "Version=1,20200101000000,ROOT,20200101000000,ROOT", "Nom=Mif,Fichier mi,1", "[TABLES]", "Nom=ft,0", "[/TABLES]",
    ]) + "\n"


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pack = os.path.join(self.tmp, "pack"); self.files = os.path.join(self.tmp, "fichiers")
        self.fhsql = os.path.join(self.tmp, "fhsql"); self.inst = os.path.join(self.tmp, "erpdivalto")
        w(os.path.join(self.pack, "gtfdd.dhsd"), std_dico())
        w(os.path.join(self.pack, "ggfdd.dhsd"), std_dico().replace("gtfdd", "ggfdd"))
        w(os.path.join(self.files, "gtfdd.dhsd"), std_dico(proploc=True).replace("20220101000000", "20220301000000"))  # cannibalisation
        w(os.path.join(self.files, "ggfdd.dhsd"), std_dico().replace("gtfdd", "ggfdd"))                                   # copie sans objet
        w(os.path.join(self.files, "mifdd.dhsd"), spe_dico())                                                             # specifique
        w(os.path.join(self.files, "gtfddu.dhsd"), "[CHAMPR]\r\n")                                                        # surcharge (hors sujet ici)
        w(os.path.join(self.fhsql, "gtfdd.dhsd"), std_dico(proploc=True))                                                # en service
        w(os.path.join(self.fhsql, "mifdd.dhsd"), spe_dico())
        w(os.path.join(self.fhsql, "ppfdsndd.dhsd"), std_dico().replace("gtfdd", "ppfdsndd"))                            # hors pack
        w(os.path.join(self.inst, "VersionX5", "gtfdd.dhsd"), std_dico())
        w(os.path.join(self.inst, "VersionX6", "gtfdd.dhsd"), std_dico())
        w(os.path.join(self.inst, "VersionX6", "a5dd.dhsd"), std_dico(bad_table=True).replace("gtfdd", "a5dd"))
        w(os.path.join(self.inst, "VersionX7", "gtfdd.dhsd"), std_dico(grref=49))
        w(os.path.join(self.inst, "VersionX9", "gtfdd.dhsd"), std_dico(grref=49, proploc=True))
        w(os.path.join(self.inst, "VersionX13", "gtfdd.dhsd"), std_dico(grref=49, proploc=True))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_1_taille_memoire(self):
        n, pb = csm.check_dhsd(os.path.join(self.inst, "VersionX6", "gtfdd.dhsd"))
        self.assertEqual((n, pb), (1, []))
        n, pb = csm.check_dhsd(os.path.join(self.inst, "VersionX6", "a5dd.dhsd"))
        self.assertEqual(len(pb), 1)
        self.assertEqual((pb[0]["table"], pb[0]["taille"], pb[0]["taille_memoire"], pb[0]["minimum"]), ("PrdtAssor", 100, 90, 100))
        # le cas du script devkit : Taille=5008,5000 avec LgPack 0
        p = os.path.join(self.tmp, "mif.dhsd")
        w(p, spe_dico().replace("Taille=500,500", "Taille=508,500"))
        self.assertEqual(csm.check_dhsd(p)[1][0]["table"], "ft")

    def test_2_cannibalisations(self):
        r = fc.inventory(self.pack, self.files, self.fhsql, self.inst, ["X6", "X7", "X9", "X13"])
        self.assertEqual([c["dictionnaire"] for c in r["cannibalisations"]], ["gtfdd.dhsd"])
        c = r["cannibalisations"][0]
        self.assertEqual(c["lignes_ajoutees"], ["Nom=Lib80", "ZoomRes=1", "[/PROPLOC]", "[PROPLOC]"])   # Version= ignoree
        self.assertEqual(c["lignes_retirees"], [])
        self.assertTrue(c["en_service"])
        self.assertEqual(c["rattrapee_des"], "X9")
        self.assertEqual([c["dictionnaire"] for c in r["copies_sans_objet"]], ["ggfdd.dhsd"])
        self.assertEqual([s["dictionnaire"] for s in r["specifiques"]], ["mifdd.dhsd"])
        self.assertEqual([s["dictionnaire"] for s in r["hors_pack"]], ["ppfdsndd.dhsd"])
        self.assertEqual(r["en_service_differents"], [])

    def test_2b_pack_sans_dictionnaire_refuse(self):
        # Un dossier sources ou objets du pack n'a pas de .dhsd : sans refus, tous les
        # dictionnaires du projet passaient en "specifiques" sans un mot (vu sur un projet reel).
        vide = os.path.join(self.tmp, "sources_pack")
        os.makedirs(vide)
        w(os.path.join(vide, "gtpm000.dhsp"), "; source\n")
        with self.assertRaises(FileNotFoundError) as ctx:
            fc.inventory(vide, self.files, self.fhsql, self.inst, ["X6"])
        self.assertIn("fichiers", str(ctx.exception))
        self.assertEqual(fc.main(["--pack-dir", vide, "--project-files", self.files]), 2)

    def test_3_champs_specifiques(self):
        r = csf.compare(os.path.join(self.files, "mifdd.dhsd"), os.path.join(self.inst, "VersionX5"), os.path.join(self.inst, "VersionX13"))
        self.assertEqual(r["champs"], 3)
        self.assertEqual(r["homonymes"], 2)
        rows = {l["champ"]: l for l in r["lignes"]}
        self.assertTrue(rows["GrRef"]["a_aligner"])
        self.assertEqual((rows["GrRef"]["nature_std_initiale"], rows["GrRef"]["nature_std_finale"]), ("41", "49"))
        self.assertEqual(rows["GrRef"]["tables"], [{"table": "ft", "rattachee_sql": True}])
        self.assertFalse(rows["Lib80"]["a_aligner"]); self.assertTrue(rows["Lib80"]["semantique_propre"])
        self.assertEqual(rows["Lib80"]["tables"], [{"table": "wrk", "rattachee_sql": False}])

    def test_4_placement_specifique(self):
        variant = os.path.join(self.tmp, "surcharges", "X7")
        w(os.path.join(variant, "mifdd.dhsd"), spe_dico(grref=49))
        plan = po.plan_placement(self.inst, ["X6", "X7", "X9"], self.files, {"X7": variant}, None, ["mifdd"])
        kinds = {(p["version"], p["dico"]): p["variante"] for p in plan}
        self.assertEqual(kinds[("X6", "mifdd")], "origine")
        self.assertEqual(kinds[("X7", "mifdd")], "variante X7")
        self.assertEqual(kinds[("X9", "mifdd")], "variante X7")
        self.assertEqual(kinds[("X9", "gtfddu")], "origine")
        self.assertEqual(sum(1 for p in plan if p["type"] == "specifique"), 3)
        po.apply_plan(plan)
        with open(os.path.join(self.inst, "VersionX9", "mifdd.dhsd"), encoding="cp1252") as fh:
            self.assertIn("Nature=49", fh.read())
        self.assertTrue(os.path.isfile(os.path.join(self.inst, "VersionX9", "mifdd.dhdt")))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
