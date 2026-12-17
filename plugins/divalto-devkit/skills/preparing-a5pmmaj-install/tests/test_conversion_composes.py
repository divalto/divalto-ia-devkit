#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de la conversion d'un champ du specifique devenu sous-champ d'un champ compose du
standard (`FullBlNo` = `PrefBlno` + `BlNo`) : detection par `compare_spe_fields.py`, plan et
application par `align_spe_dictionary.py --convert`. Mini-dictionnaires synthetiques, sans xwin7.

Ce que ces cas gardent, et pourquoi (projet reel 7.5e -> X.13) :

- **La detection** (cas 1) : `blno` 8,0 sortait « A ALIGNER 8,0 -> 10,0 », comme un simple
  changement de Nature ; le standard l'a pourtant remplace par `FullBlNo` dans ses tables.
- **Independante de la Nature** (cas 2) : `fano` passait inapercu parce que le premier
  dictionnaire standard lu (`gafdd`) le declarait en `8` -- une erreur du standard 7.5e. Le
  critere ne regarde pas la Nature.
- **Les cas mixtes** (cas 3) : `Ref` est remplace par `FullRef` dans certaines tables du standard
  et garde seul dans d'autres : signale « a verifier », jamais converti.
- **Le plan** (cas 4) : champ remplace par le compose dans la table, positions suivantes
  decalees, `[CHAMP]` du compose et du prefixe, `[CHAMPL]`, Nature du sous-champ alignee.
- **L'application** (cas 5) : appliquee, la variante n'a plus rien a convertir.
- **Les refus** (cas 6) : champ present dans un `[INDEX]` du specifique, ou table trop petite
  pour le compose -- note explicite, aucune operation.
- **Le specifique place dans le dossier de version** (cas 7) : il n'est pas lu comme un
  dictionnaire standard.
- **Un cas « a verifier » seul** (cas 8) : code retour 1, comme un champ a aligner -- sinon la
  variante sort « alignee » alors qu'une decision reste a prendre.

Lancer :
    py <skill>/tests/test_conversion_composes.py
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
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import align_spe_dictionary as al  # noqa: E402
import compare_spe_fields as cf    # noqa: E402

V = "Version=1,20200101000000,ROOT                ,20200101000000,ROOT                "


def champ(nom, nature):
    return ["[CHAMP]", V, "Nom=%s,%s,1" % (nom, nom), "Gel=3", "Nature=%s" % nature, "Flags=n,1,n,n,n,n,n,n,n"]


def champl(nom, subs):
    return ["nom=" + nom, "[CHAMPL]"] + ["Nom=%s,%d,0,0,N,1" % (s, p) for s, p in subs] + ["[/CHAMPL]"]


def champr(*blocs):
    """Section [CHAMPR] : les [CHAMPL] y vivent, entre le dernier [CHAMP] et la premiere [TABLE]."""
    return ["[CHAMPR]"] + sum(blocs, []) + ["[/CHAMPR]"]


def table(nom, fields, taille=100):
    out = ["[TABLE]", V, "Nom=%s,%s,1" % (nom, nom), "Taille=%d,%d" % (taille, taille), "Pack=0,0", "[CHAMPS]"]
    pos = 1
    for f, size in fields:
        out.append("Nom=%s,%d,2,N,0,0,N,1" % (f, pos)); pos += size
    return out + ["[/CHAMPS]"]


def index(nom, fields):
    out = ["[INDEX]", V, "Nom=%s,%s,1" % (nom, nom), "CLE=MIFX,A,ce1,2,1,o,1,n", "[CHAMPS]"]
    pos = 1
    for f, size in fields:
        out.append("Nom=%s,%d,0," % (f, pos)); pos += size
    return out + ["[/CHAMPS]", "[/INDEX]"]


def base(nom, vb, tables):
    return ["[BASE]", V, "Nom=%s,%s,1" % (nom, nom), "Fichier=I,0,%s.dhfi" % nom, "Versionbase=%s" % vb, "[TABLES]"] + ["Nom=%s,0" % t for t in tables] + ["[/TABLES]"]


def write(path, blocks):
    with open(path, "w", encoding="cp1252", newline="\r\n") as fh:
        fh.write("\n".join(sum(blocks, [])) + "\n")


def lignes(path):
    with open(path, "r", encoding="cp1252", newline="") as fh:
        return fh.read()


class TestConversion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.frm = os.path.join(self.tmp, "Version75e"); os.makedirs(self.frm)
        self.to = os.path.join(self.tmp, "VersionX13"); os.makedirs(self.to)
        # standard initial : BlNo, FaNo et Ref simples ; FaNo en `8` dans gafdd (erreur du standard 7.5e)
        write(os.path.join(self.frm, "cofdd.dhsd"), [
            champ("BlNo", "8,0"), champ("Dos", "8"), champ("Ref", "25"),
            table("entete", [("Dos", 8), ("BlNo", 8), ("Ref", 25)]), table("ligne", [("Dos", 8), ("Ref", 25)])])
        write(os.path.join(self.frm, "gafdd.dhsd"), [champ("FaNo", "8")])
        write(os.path.join(self.frm, "gtfdd.dhsd"), [champ("FaNo", "8,0"), table("facture", [("FaNo", 8)])])
        # standard final : FullBlNo / FullFano remplacent BlNo / FaNo ; FullRef remplace Ref dans
        # `ligne` mais `entete` garde Ref seul (cas mixte)
        write(os.path.join(self.to, "cofdd.dhsd"), [
            champ("ArtInd", "8"), champ("BlNo", "10,0"), champ("Dos", "8"), champ("FullBlNo", "20"), champ("FullRef", "33"),
            champ("PrefBlno", "10"), champ("Ref", "25"),
            champr(champl("FullBlNo", [("PrefBlno", 1), ("BlNo", 11)]), champl("FullRef", [("Ref", 1), ("ArtInd", 26)])),
            table("entete", [("Dos", 8), ("FullBlNo", 20), ("Ref", 25)]), table("ligne", [("Dos", 8), ("FullRef", 33)])])
        write(os.path.join(self.to, "gafdd.dhsd"), [champ("FaNo", "10,0")])
        write(os.path.join(self.to, "gtfdd.dhsd"), [
            champ("FaNo", "10,0"), champ("FullFano", "20"), champ("PrefFano", "10"),
            champr(champl("FullFano", [("PrefFano", 1), ("FaNo", 11)])), table("facture", [("FullFano", 20)])])

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def spe(self, nom="mifdd.dhsd", taille=100, avec_index=False, dossier=None):
        p = os.path.join(dossier or self.tmp, nom)
        blocks = [champ("blno", "8,0"), champ("fano", "8,0"), champ("mtt", "12,2"), champ("ref", "25"),
                  table("stat", [("blno", 8), ("fano", 8), ("mtt", 12)], taille), table("art", [("ref", 25)]),
                  base("mifstat", "7.5", ["stat"])]
        if avec_index:
            blocks.append(index("Index_A", [("blno", 8)]))
        write(p, blocks); return p

    def lignes_compare(self, spe):
        return {l["champ"].lower(): l for l in cf.compare(spe, self.frm, self.to)["lignes"]}

    def test_1_detection(self):
        l = self.lignes_compare(self.spe())["blno"]
        self.assertTrue(l.get("a_convertir"), l)
        self.assertFalse(l["a_aligner"], "converti, pas simplement aligne")
        self.assertEqual(l["conversion"]["compose"], "FullBlNo")
        self.assertEqual(l["conversion"]["sous_champs"], ["PrefBlno", "BlNo"])
        self.assertEqual([t["table"] for t in l["tables"]], ["stat"])

    def test_2_independant_de_la_nature(self):
        l = self.lignes_compare(self.spe())["fano"]
        self.assertTrue(l.get("a_convertir"), "fano doit etre converti malgre le `8` de gafdd : %s" % l)
        self.assertEqual(l["conversion"]["compose"], "FullFano")

    def test_3_cas_mixte_a_verifier(self):
        l = self.lignes_compare(self.spe())["ref"]
        self.assertFalse(l.get("a_convertir"), "Ref est garde seul dans une table du standard")
        self.assertTrue(l.get("a_verifier"), l)
        self.assertEqual((l["conversion"]["remplace"], l["conversion"]["garde"]), (1, 1))

    def test_4_plan(self):
        p = self.spe()
        plan = al.build_plan(p, self.to, [], "223", "ROOT", stamp="20261023120000", convert=["blno", "fano"])
        whats = [o["what"] for o in plan["ops"]]
        tab = next(o for o in plan["ops"] if o["what"].startswith("[TABLE] stat"))
        self.assertEqual(tab["content"], ["Nom=FullBlNo,1,2,N,0,0,N,1", "Nom=FullFano,21,2,N,0,0,N,1", "Nom=mtt,41,2,N,0,0,N,1"])
        for attendu in ("[CHAMP] FullBlNo ajoute", "[CHAMP] PrefBlno ajoute", "[CHAMP] FullFano ajoute",
                        "[CHAMP] PrefFano ajoute"):
            self.assertTrue(any(w.startswith(attendu) for w in whats), "%s absent : %s" % (attendu, whats))
        # le specifique n'a pas de [CHAMPL] : une section [CHAMPR] est creee avant la premiere [TABLE]
        sec = next(o for o in plan["ops"] if o["what"].startswith("[CHAMPR] cree"))
        self.assertEqual(sec["content"], ["[CHAMPR]"] + champl("FullBlNo", [("PrefBlno", 1), ("BlNo", 11)])
                         + champl("FullFano", [("PrefFano", 1), ("FaNo", 11)]) + ["[/CHAMPR]"])
        nat = [o for o in plan["ops"] if o["what"].startswith("[CHAMP] blno : Nature")]
        self.assertEqual(nat[0]["content"], ["Nature=10,0"])
        self.assertTrue(any("Versionbase 7.5 -> 223" in w for w in whats), "la table stat est rattachee a une base")
        lines = [o.get("line") or o["line_range"][0] for o in plan["ops"]]
        self.assertEqual(lines, sorted(lines, reverse=True), "de bas en haut")

    def test_5_application(self):
        p = self.spe()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = al.main(["--spe", p, "--std-to-dir", self.to, "--convert", "blno,fano", "--pack", "223",
                            "--work-dir", os.path.join(self.tmp, "work"), "--apply"])
        self.assertEqual(code, 0, out.getvalue()[-600:])
        apres = self.lignes_compare(p)
        for f in ("blno", "fano"):
            self.assertFalse(apres.get(f, {}).get("a_convertir"), "%s encore a convertir apres application" % f)
            self.assertFalse(apres.get(f, {}).get("a_aligner"), "%s encore a aligner apres application" % f)
        t = lignes(p)
        self.assertIn("Nom=FullFano,21,2,N,0,0,N,1\r\n", t)
        self.assertIn("nom=FullBlNo\r\n[CHAMPL]\r\nNom=PrefBlno,1,0,0,N,1\r\nNom=BlNo,11,0,0,N,1\r\n[/CHAMPL]", t)

    def test_6_refus(self):
        p = self.spe(avec_index=True)
        plan = al.build_plan(p, self.to, [], "223", "ROOT", convert=["blno"])
        self.assertEqual(plan["ops"], [], "un champ d'index n'est pas converti")
        self.assertTrue(any("INDEX" in n.upper() and "blno" in n for n in plan["notes"]), plan["notes"])
        # largeur du dernier champ certaine (12,0) : la table de 30 ne tient pas le compose
        p = os.path.join(self.tmp, "petit.dhsd")
        write(p, [champ("blno", "8,0"), champ("mtt", "12,0"), table("stat", [("blno", 8), ("mtt", 12)], 30)])
        plan = al.build_plan(p, self.to, [], "223", "ROOT", convert=["blno"])
        self.assertEqual(plan["ops"], [], "table trop petite : aucune operation")
        self.assertTrue(any("Taille=30 insuffisante" in n for n in plan["notes"]), plan["notes"])
        # largeur du dernier champ incertaine (12,2) : conversion faite, Taille= declaree non verifiee
        plan = al.build_plan(self.spe(nom="incertain.dhsd"), self.to, [], "223", "ROOT", convert=["blno"])
        self.assertTrue(any(o["what"].startswith("[TABLE] stat") for o in plan["ops"]))
        self.assertTrue(any("Taille= non verifiee" in n for n in plan["notes"]), plan["notes"])

    def test_7_specifique_place_dans_la_version(self):
        p = self.spe(dossier=self.to)          # variante placee a cote du standard final
        l = self.lignes_compare(p)["blno"]
        self.assertTrue(l.get("a_convertir"), "le specifique ne doit pas se lire lui-meme comme standard")
        cli = io.StringIO()
        with contextlib.redirect_stdout(cli):
            code = cf.main(["--spe", p, "--std-from-dir", self.frm, "--std-to-dir", self.to, "--format", "json"])
        self.assertEqual(code, 1, "il reste des champs a convertir")
        r = json.loads(cli.getvalue())
        self.assertEqual(sorted(l["champ"] for l in r["lignes"] if l.get("a_convertir")), ["blno", "fano"])

    def test_8_a_verifier_seul_n_est_pas_aligne(self):
        p = os.path.join(self.tmp, "seulref.dhsd")
        write(p, [champ("ref", "25"), table("art", [("ref", 25)])])
        cli = io.StringIO()
        with contextlib.redirect_stdout(cli):
            code = cf.main(["--spe", p, "--std-from-dir", self.frm, "--std-to-dir", self.to])
        self.assertEqual(code, 1, "une decision reste a prendre : %s" % cli.getvalue())
        self.assertIn("1 a aligner, convertir ou verifier", cli.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
