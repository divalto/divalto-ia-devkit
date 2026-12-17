#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZSQL04 : le module du framework, la ou il est vraiment declare.

L'ancien controle exigeait `Module '*pmficsql.dhop'` dans le zoom lui-meme, entre quotes, meme
quand le zoom n'appelait aucune fonction du framework. Sur les 1 212 `*_sql.dhsp` du standard X.13, il
levait 534 erreurs, aucune fondee : le module etait declare dans un fichier inclus, ou sans
quotes, ou le zoom n'appelait rien. Noms neutres ; chaque cas porte un temoin qui leve.

Lancer :
    py generating-zoom-sql/tests/test_zsql04_module.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_zoom.py"))
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(rep, nom, lignes):
    os.makedirs(rep, exist_ok=True)
    p = os.path.join(rep, nom)
    with open(p, "wb") as fh:
        fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return p


def zsql04(path, *repertoires):
    """(constats ZSQL04, non_verifie ZSQL04) du validateur sur ce zoom."""
    cmd = [sys.executable, VAL, "--path", path]
    for rep in repertoires:
        cmd += ["--search-dir", rep]
    rap = json.loads(subprocess.run(cmd, capture_output=True).stdout.decode("utf-8", "replace"))
    return ([c for c in rap.get("checks") or [] if c.get("rule") == "ZSQL04"],
            [n for n in rap.get("non_verifie") or [] if n.get("rule") == "ZSQL04"])


APPEL = ["Procedure ZoomAvantWrite", "BeginP", "    GT_PreInsert_recordSql(ZzVue)", "EndP"]


@cas("#763 -- module declare dans un fichier inclus : rien ; inclus introuvable : non_verifie ; "
     "module declare nulle part : ZSQL04, y compris pour un appel hors XX_..._RecordSql")
def cas1():
    tmp = tempfile.mkdtemp(prefix="zsql04_")
    try:
        inclus = os.path.join(tmp, "standard")
        ecrire(inclus, "zztcz00.dhsp", ["Module GTPMFICSQL.dhop"])
        zoom = ecrire(os.path.join(tmp, "specifique"), "zzez01_sql.dhsp", ["Include 'ZZTCZ00.dhsp'"] + APPEL)
        a, na = zsql04(zoom, inclus)
        assert not a and not na, "module dans l'inclus, trouve : %s %s" % (a, na)
        b, nb = zsql04(zoom)
        assert not b and len(nb) == 1 and "zztcz00.dhsp" in nb[0]["raison"], (
            "inclus introuvable : %s %s" % (b, nb))
        c, _ = zsql04(ecrire(tmp, "zzez02_sql.dhsp", APPEL))
        assert len(c) == 1 and "gtpmficsql.dhop" in c[0]["message"], "temoin sans module : %s" % c
        d, _ = zsql04(ecrire(tmp, "zzez04_sql.dhsp", ["Procedure ZoomDebut", "BeginP",
                                                      "    GT_ClearAllCondition(ZzVue)", "EndP"]))
        assert len(d) == 1, "framework appele hors XX_..._RecordSql, sans module : %s" % d
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "inclus lu, introuvable dit, absence signalee"


@cas("decision -- un zoom qui n'appelle pas le framework n'a pas a declarer son module (une routine "
     "qu'il definit lui-meme n'est pas le framework)")
def cas2():
    tmp = tempfile.mkdtemp(prefix="zsql04_")
    try:
        a, _ = zsql04(ecrire(tmp, "zzez03_sql.dhsp", ["Procedure ZoomFin", "BeginP", "EndP"]))
        assert not a, "zoom sans appel au framework : %s" % a
        b, _ = zsql04(ecrire(tmp, "zzez05_sql.dhsp", ["Procedure ZZ_Preparer_RecordSql", "BeginP", "EndP",
                                                      "Procedure ZoomFin", "BeginP",
                                                      "    ZZ_Preparer_RecordSql", "EndP"]))
        assert not b, "routine du zoom lui-meme, pas du framework : %s" % b
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "aucun appel, aucun constat"


@cas("#746 -- un 0x85 dans un commentaire : sa suite n'est ni une declaration de module, ni un "
     "appel du framework")
def cas3():
    tmp = tempfile.mkdtemp(prefix="zsql04_")
    try:
        comptes = {}
        for tag, e in (("nel", "\x85"), ("temoin", "x")):
            rep = os.path.join(tmp, tag)
            inclus = os.path.join(rep, "standard")
            ecrire(inclus, "zztcz00.dhsp", ['; zz voir%s Module "gtpmficsql.dhop"' % e])
            z1 = ecrire(os.path.join(rep, "specifique"), "zzez01_sql.dhsp", ["Include 'ZZTCZ00.dhsp'"] + APPEL)
            z2 = ecrire(rep, "zzez05_sql.dhsp", ["Procedure ZoomDebut", "BeginP",
                                                 ";* zz remplace%s GT_Select_RecordSql(Rs)" % e, "EndP"])
            (a, na), (b, nb) = zsql04(z1, inclus), zsql04(z2)
            comptes[tag] = (len(a), len(na), len(b), len(nb))
        assert comptes["temoin"] == (1, 0, 0, 0), "temoins : %s" % (comptes["temoin"],)
        assert comptes["nel"] == comptes["temoin"], comptes
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "module commente non compte, appel commente non juge"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - " + t)
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
