#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZSQL01 : seules les procedures que la documentation Divalto declare obligatoires.

Page « Module Diva du Zoom » : « Les procedures suivantes sont obligatoires. Toutes les autres
sont facultatives. ZoomDebut. ZoomApresCle. ZoomApresCleCreation (si la creation est autorisee). »
Le validateur exigeait les 27 procedures du gabarit, en erreur : 910 des 1 212 `*_sql.dhsp` du
standard X.13 etaient invalides. Au pack, les 1 121 fichiers qui portent une procedure Zoom*
definissent tous ZoomDebut et ZoomApresCle ; 181 n'ont pas ZoomApresCleCreation -- obligatoire si
la creation est autorisee, ce que le fichier ne dit pas : rendu dans `non_verifie`.

Lancer :
    py generating-zoom-sql/tests/test_procedures_obligatoires.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_zoom.py"))
CRLF = "\r\n"
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def proc(nom, public=False):
    return [("Public " if public else "") + "Procedure " + nom, "BeginP", "EndP"]


def valider(rep, nom, lignes):
    p = os.path.join(rep, nom)
    with open(p, "wb") as fh:
        fh.write((CRLF.join(lignes) + CRLF).encode("iso-8859-1"))
    r = subprocess.run([sys.executable, "-B", VAL, "--path", p], capture_output=True)
    rap = json.loads(r.stdout.decode("utf-8", "replace"))
    z01 = [c for c in rap["checks"] if c["rule"] == "ZSQL01"]
    nv = [n for n in rap.get("non_verifie") or [] if n.get("rule") == "ZSQL01"]
    return r.returncode, z01, nv


TROIS = proc("ZoomDebut", True) + proc("ZoomApresCle", True) + proc("ZoomApresCleCreation")


@cas("1. un zoom qui definit les obligatoires de la documentation, sans les 24 autres procedures du "
     "gabarit : pas de ZSQL01, exit 0, rien dans non_verifie")
def cas1():
    rep = tempfile.mkdtemp(prefix="zsql01_")
    try:
        rc, z01, nv = valider(rep, "zztz01_sql.dhsp", TROIS)
        assert rc == 0 and not z01 and not nv, "rc=%s %s %s" % (rc, z01, nv)
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "exit 0"


@cas("2. TEMOIN : ZoomDebut ou ZoomApresCle absente -- ou seulement en commentaire -- : ZSQL01 en "
     "erreur, exit 1, la procedure nommee")
def cas2():
    rep = tempfile.mkdtemp(prefix="zsql01_")
    try:
        for manque in ("ZoomDebut", "ZoomApresCle"):
            reste = [l for l in TROIS]
            i = next(k for k, l in enumerate(reste) if l.endswith("Procedure " + manque))
            for variante, lignes in (("absente", reste[:i] + reste[i + 3:]),
                                     ("commentee", reste[:i] + ["; " + reste[i]] + reste[i + 1:])):
                rc, z01, _ = valider(rep, "zztz02_sql.dhsp", lignes)
                assert rc == 1 and len(z01) == 1 and z01[0]["severity"] == "error", (
                    "%s %s : rc=%s %s" % (manque, variante, rc, z01))
                assert manque in z01[0]["message"], "%s %s : %s" % (manque, variante, z01[0]["message"])
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "les deux absences, et leurs versions commentees, levent"


@cas("3. ZoomApresCleCreation absente : pas d'erreur (obligatoire si la creation est autorisee), "
     "rendue dans non_verifie")
def cas3():
    rep = tempfile.mkdtemp(prefix="zsql01_")
    try:
        rc, z01, nv = valider(rep, "zztz03_sql.dhsp", proc("ZoomDebut") + proc("ZoomApresCle"))
        assert rc == 0 and not z01, "rc=%s %s" % (rc, z01)
        assert len(nv) == 1 and "ZoomApresCleCreation" in nv[0]["raison"], nv
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "non_verifie, sans effet sur valid"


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
