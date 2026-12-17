#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de `align_spe_dictionary.py` sur un mini dictionnaire synthetique (sans xwin7, sans devkit).

Ce que ces cas gardent, et pourquoi :

- **Le plan complet** (cas 1) : un specifique dont `GrRef` a deja la Nature du standard final mais
  garde la decomposition de depart (`Ref,1` + `Sref,26`) recoit : le `[CHAMPL]` du standard
  (`FullRef,1` + `Sref,34`), les `[CHAMP]` manquants references en cascade (`FullRef`, puis
  `ArtInd` via le `[CHAMPL]` de `FullRef`) avec `Gel=1` et une ligne `Version=` du jour, et
  `Versionbase=<pack>` sur la base dont une table utilise le champ. Operations triees de bas en
  haut (numeros de ligne stables pendant l'application).
- **La Nature non alignee** (cas 2) : le script previent (`modify_field_nature.py` d'abord) mais
  planifie quand meme le reste.
- **L'idempotence** (cas 3) : un specifique deja aligne donne 0 operation.
- **La portee de Versionbase** (cas 4) : une table de travail (hors `[BASE]`) qui utilise le champ
  ne fait pas changer de version ; seule la base d'une table SQL est touchee.
- **L'application** (cas 5) : `--apply` passe par la copie de `patch_file.py` embarquee dans
  `scripts/` (regle d'autonomie : jamais le script d'un autre skill) et laisse un specifique
  aligne, en CRLF et sans BOM.

Lancer :
    py <skill>/tests/test_align_spe.py
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import align_spe_dictionary as al  # noqa: E402

V = "Version=1,20200101000000,ROOT                ,20200101000000,ROOT                "


def champ(nom, nature, gel="1", odbc=None):
    return ["[CHAMP]", V, "Nom=%s,%s,1" % (nom, nom), "Gel=%s" % gel, "Nature=%s" % nature] + (["NomOdbc=%s" % odbc] if odbc else []) + ["Flags=n,1,n,n,n,n,n,n,n"]


def champl(nom, subs, gel="1"):
    return ["nom=" + nom, "[CHAMPL]"] + ["Nom=%s,%d,0,0,N,%s" % (s, p, gel) for s, p in subs] + ["[/CHAMPL]"]


def table(nom, fields):
    out = ["[TABLE]", V, "Nom=%s,%s,1" % (nom, nom), "Taille=100,100", "Pack=0,0", "[CHAMPS]"]
    pos = 1
    for f, size in fields:
        out.append("Nom=%s,%d,2,N,0,0,N,1" % (f, pos)); pos += size
    return out + ["[/CHAMPS]"]


def base(nom, vb, tables):
    return ["[BASE]", V, "Nom=%s,%s,1" % (nom, nom), "Fichier=I,0,%s.dhfi" % nom, "Versionbase=%s" % vb, "[TABLES]"] + ["Nom=%s,0" % t for t in tables] + ["[/TABLES]"]


def write(path, blocks):
    with open(path, "w", encoding="cp1252", newline="\r\n") as fh:
        fh.write("\n".join(sum(blocks, [])) + "\n")


class TestAlign(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.std = os.path.join(self.tmp, "VersionX13"); os.makedirs(self.std)
        write(os.path.join(self.std, "gtfdd.dhsd"), [
            champ("ArtInd", "8", "3", "IndiceArticle"), champ("Dos", "8", "3"), champ("FullRef", "33", "3"), champ("GrRef", "49", "3"),
            champ("Ref", "25", "3"), champ("Sref", "16", "3"),
            champl("FullRef", [("Ref", 1), ("ArtInd", 26)], "3"), champl("GrRef", [("FullRef", 1), ("Sref", 34)], "3"), champl("Sref", [("Sref1", 1), ("Sref2", 9)], "3"),
            table("art", [("Dos", 8), ("GrRef", 49)]), base("gtfart", "223", ["art"])])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def spe(self, grref_nature="49", champl_grref=(("Ref", 1), ("Sref", 26)), vb="7.1", extra_blocks=()):
        p = os.path.join(self.tmp, "mifdd.dhsd")
        blocks = [champ("Dos", "8"), champ("GrRef", grref_nature), champ("Ref", "25"), champ("Sref", "16"), champ("Zz", "20"),
                  champl("GrRef", list(champl_grref)), champl("Sref", [("Sref1", 1), ("Sref2", 9)]),
                  table("ft", [("Dos", 8), ("GrRef", int(grref_nature))]), table("travail", [("GrRef", int(grref_nature))]),
                  base("mifft", vb, ["ft"]), base("miftab", "X.4", ["tab"])] + list(extra_blocks)
        write(p, blocks); return p

    def test_1_plan_complet(self):
        plan = al.build_plan(self.spe(), self.std, ["GrRef"], "223", "ROOT", stamp="20261020120000")
        whats = [o["what"] for o in plan["ops"]]
        self.assertEqual(len(plan["ops"]), 5, whats)
        self.assertTrue(any("Versionbase 7.1 -> 223" in w and "mifft" in w for w in whats))
        self.assertTrue(any(w.startswith("[CHAMPL] nom=GrRef") for w in whats))
        self.assertTrue(any("nom=FullRef ajoute" in w for w in whats))
        self.assertTrue(any("[CHAMP] FullRef ajoute" in w for w in whats)); self.assertTrue(any("[CHAMP] ArtInd ajoute" in w for w in whats))
        lines = [o.get("line") or o["line_range"][0] for o in plan["ops"]]
        self.assertEqual(lines, sorted(lines, reverse=True), "de bas en haut")
        artind = next(o for o in plan["ops"] if "[CHAMP] ArtInd" in o["what"])
        self.assertIn("Gel=1", artind["content"]); self.assertIn("NomOdbc=IndiceArticle", artind["content"])
        self.assertTrue(any(c.startswith("Version=1,20261020120000,ROOT") for c in artind["content"]))
        grref = next(o for o in plan["ops"] if o["what"].startswith("[CHAMPL] nom=GrRef"))
        self.assertEqual(grref["content"], ["nom=GrRef", "[CHAMPL]", "Nom=FullRef,1,0,0,N,1", "Nom=Sref,34,0,0,N,1", "[/CHAMPL]"])
        self.assertEqual(grref["expect"][2], "Nom=Ref,1,0,0,N,1")
        self.assertEqual(plan["notes"], [])
        # ArtInd s'insere avant Dos (ordre alphabetique), FullRef avant GrRef
        self.assertLess(artind["line"], next(o["line"] for o in plan["ops"] if "[CHAMP] FullRef" in o["what"]))

    def test_2_nature_non_alignee(self):
        plan = al.build_plan(self.spe(grref_nature="41"), self.std, ["GrRef"], "223", "ROOT")
        self.assertTrue(any("Nature specifique 41 <> standard 49" in n for n in plan["notes"]))
        self.assertEqual(len(plan["ops"]), 5)

    def test_3_idempotence(self):
        p = self.spe(champl_grref=(("FullRef", 1), ("Sref", 34)), vb="223",
                     extra_blocks=[champ("ArtInd", "8", "1", "IndiceArticle"), champ("FullRef", "33"), champl("FullRef", [("Ref", 1), ("ArtInd", 26)])])
        plan = al.build_plan(p, self.std, ["GrRef"], "223", "ROOT")
        self.assertEqual(plan["ops"], [])

    def test_4_versionbase_tables_sql_seulement(self):
        plan = al.build_plan(self.spe(), self.std, ["GrRef"], "223", "ROOT")
        vb = [o for o in plan["ops"] if o.get("base")]
        self.assertEqual([o["base"] for o in vb], ["mifft"], "la table de travail n'a pas de base ; miftab n'utilise pas GrRef")

    def test_5_apply_par_la_copie_embarquee(self):
        """--apply passe par le patch_file.py embarque dans scripts/, jamais par celui d'un autre
        skill ; applique, le plan laisse un specifique aligne (0 operation), en CRLF et sans BOM."""
        pf = al.find_patch_file()
        self.assertIsNotNone(pf, "copie embarquee de patch_file.py absente")
        self.assertEqual(os.path.dirname(os.path.abspath(pf)), os.path.abspath(os.path.dirname(al.__file__)))
        p = self.spe()
        code = al.main(["--spe", p, "--std-to-dir", self.std, "--fields", "GrRef", "--pack", "223",
                        "--work-dir", os.path.join(self.tmp, "work"), "--apply"])
        self.assertEqual(code, 0, "l'application du plan a echoue")
        self.assertEqual(al.build_plan(p, self.std, ["GrRef"], "223", "ROOT")["ops"], [], "plan applique, plus rien a faire")
        brut = open(p, "rb").read()
        self.assertNotIn(b"\n", brut.replace(b"\r\n", b""), "fins de ligne CRLF partout")
        self.assertFalse(brut.startswith(b"\xef\xbb\xbf"), "pas de BOM UTF-8 dans un fichier DIVA")


if __name__ == "__main__":
    unittest.main(verbosity=2)
