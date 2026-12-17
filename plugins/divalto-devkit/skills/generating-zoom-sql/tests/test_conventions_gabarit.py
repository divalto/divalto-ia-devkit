#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZSQL02, ZSQL05, ZSQL08 : des conventions du gabarit, pas du standard -- jugees avec --tokens.

ZSQL05. La regle levait sur tout fichier sans `Mid(ZOOM.Scevaleur` : 958 des 1 212 `*_sql.dhsp` du
standard X.13. Mesure sur le pack : 666 fichiers ne lisent pas Scevaleur, 359 le lisent sans tester
le tiret, 187 le testent (`Mid(...,1,1) = '-'` ou `Left(...,1) = '-'`). Pour la documentation
Divalto, Zoom.SceValeur permet « de passer une valeur en parametre au zoom » (page Zoom.SceValeur) ;
aucune page ne decrit le prefixe '-'. Le motif lui-meme
se trompait : `Mid(zoom.scevaleur,1,8)` est une troncature, `Left(...) = '-'` un vrai test. Elle ne
juge plus que ce que le gabarit promet : avec --tokens et `has_libelle` vrai, la branche '-'.

ZSQL08. Pour la documentation, ZoomValidation est facultative ; elle « permet de renvoyer une
valeur a l'appelant », par Zoom.ValRetour ou par Pong : au standard, 193 ZoomValidation sont vides et 14
renvoient par Pong. ZSQL02. La documentation ne demande pas de preturn apres Zoom.Ok ; au standard,
l'affectation est suivie d'un Else, Endif, EndP... dans 1 080 cas sur 1 157. Les deux regles levaient
sur le standard (201 et 1 242 constats) et ne jugent plus que le zoom genere, avec ses tokens.

Chaque cas qui ne leve plus a un temoin qui leve encore.

Lancer :
    py generating-zoom-sql/tests/test_conventions_gabarit.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
GEN = os.path.join(SCRIPTS, "generate_zoom.py")
VAL = os.path.join(SCRIPTS, "validate_zoom.py")
sys.path.insert(0, SCRIPTS)
from _naming import compute_names  # noqa: E402

CRLF = "\r\n"
TEST_TIRET = "If Mid (ZOOM.Scevaleur, 1, 1) = '-'"
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(rep, nom, texte):
    p = os.path.join(rep, nom)
    with open(p, "wb") as fh:
        fh.write(texte.replace("\r\n", "\n").replace("\n", CRLF).encode("iso-8859-1"))
    return p


def tokens(rep, has_libelle):
    t, err = compute_names(domaine="Retail", entite="FamRglt", table_sql="RtlFamRglt",
                           champ_cle="RgltFam", description="Famille", has_libelle=has_libelle)
    assert not err, err
    p = os.path.join(rep, "tokens_%s.json" % has_libelle)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(t, fh)
    return p


def generer(rep, tj):
    p = os.path.join(rep, "rtez01_sql.dhsp")
    if os.path.exists(p):
        os.remove(p)
    r = subprocess.run([sys.executable, "-B", GEN, "--file", tj, "--output", p], capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[:300]
    return io.open(p, encoding="iso-8859-1", newline="").read()


def constats(path, tj=None, regle="ZSQL05"):
    cmd = [sys.executable, "-B", VAL, "--path", path] + (["--tokens", tj] if tj else [])
    rap = json.loads(subprocess.run(cmd, capture_output=True).stdout.decode("utf-8", "replace"))
    return [c for c in rap.get("checks") or [] if c.get("rule") == regle]


def zsql05(path, tj=None):
    return constats(path, tj, "ZSQL05")


# Deux zooms de la forme du standard : l'un ne lit pas Scevaleur (666 au standard), l'autre le lit
# sans tester le tiret (359).
SANS_SCEVALEUR = "Procedure ZoomDebut\nBeginP\n    Zoom.TitreFixe = 'Zz'\nEndP\n"
SANS_TIRET = ("Procedure ZoomDebut\nBeginP\n    If zoom.Scevaleur <> ' '\n"
              "        ZzVue_Sel.Cod = zoom.Scevaleur\n    Endif\nEndP\n")


@cas("1. le standard n'est plus accuse : sans --tokens, pas de ZSQL05 (zoom qui ne lit pas "
     "Scevaleur, zoom qui le lit sans tiret)")
def cas1():
    rep = tempfile.mkdtemp(prefix="zsql05_")
    try:
        a = zsql05(ecrire(rep, "zztz01_sql.dhsp", SANS_SCEVALEUR))
        b = zsql05(ecrire(rep, "zztz02_sql.dhsp", SANS_TIRET))
        assert not a and not b, "zoom de la forme du standard accuse : %s %s" % (a, b)
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "aucun constat"


@cas("2. INVARIANT : genere puis valide avec ses tokens, has_libelle vrai puis faux, pas de ZSQL05")
def cas2():
    rep = tempfile.mkdtemp(prefix="zsql05_")
    try:
        for lib in (True, False):
            tj = tokens(rep, lib)
            texte = generer(rep, tj)
            assert (TEST_TIRET in texte) is lib, "gabarit : branche '-' %s pour has_libelle=%s" % (
                TEST_TIRET in texte, lib)
            c = zsql05(os.path.join(rep, "rtez01_sql.dhsp"), tj)
            assert not c, "has_libelle=%s : le zoom genere est accuse : %s" % (lib, c)
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "has_libelle vrai et faux : aucun ZSQL05"


@cas("3. TEMOIN : avec has_libelle, la branche '-' retiree leve ZSQL05 -- retiree tout a fait, "
     "remplacee par une troncature Mid(), ou laissee en commentaire")
def cas3():
    rep = tempfile.mkdtemp(prefix="zsql05_")
    try:
        tj = tokens(rep, True)
        texte = generer(rep, tj)
        lignes = texte.split(CRLF)
        i = next(k for k, l in enumerate(lignes) if TEST_TIRET in l)
        # If / affectation du libelle / Else / affectation du code / Endif : on garde le code.
        assert lignes[i + 2].strip() == "Else" and lignes[i + 4].strip() == "Endif", lignes[i:i + 5]
        retiree = lignes[:i] + [lignes[i + 3]] + lignes[i + 5:]
        troncature = lignes[:i] + ["\t\tZzVue_Sel.Cod = Mid(ZOOM.Scevaleur, 1, 8)"] + lignes[i + 5:]
        commentee = lignes[:i] + ["; " + l for l in lignes[i:i + 5]] + [lignes[i + 3]] + lignes[i + 5:]
        for nom, variante in (("retiree", retiree), ("troncature", troncature), ("commentee", commentee)):
            c = zsql05(ecrire(rep, "rtez02_sql.dhsp", CRLF.join(variante)), tj)
            assert len(c) == 1 and c[0]["severity"] == "warning", "%s : %s" % (nom, c)
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "les trois variantes levent"


@cas("4. le test du tiret par Left() compte (forme de 9 lignes du standard)")
def cas4():
    rep = tempfile.mkdtemp(prefix="zsql05_")
    try:
        tj = tokens(rep, True)
        texte = generer(rep, tj).replace(TEST_TIRET, 'if left(zoom.Scevaleur,1) = "-"')
        assert TEST_TIRET not in texte
        texte = texte.replace("Mid(ZOOM.Scevaleur, 2)", "Right(ZOOM.Scevaleur, 39)")
        assert not re.search(r"(?i)Mid\s*\(\s*ZOOM\.Scevaleur", texte), "un Mid() reste : le cas ne mesure rien"
        c = zsql05(ecrire(rep, "rtez03_sql.dhsp", texte), tj)
        assert not c, "test du tiret par Left() non reconnu : %s" % c
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "Left(...) = \"-\" reconnu"


# Trois formes du standard : ZoomValidation vide (193 au standard), ZoomValidation qui renvoie par
# Pong (14), Zoom.Ok = 'I' suivi d'un Endif, sans preturn.
FORMES_STANDARD = ("Procedure ZoomValidation\nBeginP\nEndP\n"
                   "Procedure ZoomFin\nBeginP\nEndP\n")
PONG = "Procedure ZoomValidation\nBeginP\n    Pong(\"zz\", ZzRec)\nEndP\n"
SANS_PRETURN = ("Procedure ZoomApresRead\nBeginP\n    If ZzVue.Cod = ' '\n        Zoom.Ok = 'I'\n"
                "    Endif\nEndP\n")


@cas("5. le standard n'est plus accuse : sans --tokens, ni ZSQL08 (ZoomValidation vide, ou qui "
     "renvoie par Pong) ni ZSQL02 (Zoom.Ok = 'I' puis Endif)")
def cas5():
    rep = tempfile.mkdtemp(prefix="zsql0208_")
    try:
        a = constats(ecrire(rep, "zztz05_sql.dhsp", FORMES_STANDARD), None, "ZSQL08")
        b = constats(ecrire(rep, "zztz06_sql.dhsp", PONG), None, "ZSQL08")
        c = constats(ecrire(rep, "zztz07_sql.dhsp", SANS_PRETURN), None, "ZSQL02")
        assert not a and not b and not c, "forme du standard accusee : %s %s %s" % (a, b, c)
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "aucun constat"


@cas("6. TEMOIN : avec ses tokens, le zoom genere sans Zoom.Valretour leve ZSQL08 ; les memes formes "
     "validees avec des tokens levent ZSQL02 et ZSQL08")
def cas6():
    rep = tempfile.mkdtemp(prefix="zsql0208_")
    try:
        tj = tokens(rep, True)
        texte = generer(rep, tj)
        lignes = texte.split(CRLF)
        i = next(k for k, l in enumerate(lignes) if l.strip().startswith("Zoom.Valretour"))
        sans = CRLF.join(lignes[:i] + lignes[i + 1:])
        assert len(constats(ecrire(rep, "rtez04_sql.dhsp", sans), tj, "ZSQL08")) == 1
        assert not constats(os.path.join(rep, "rtez01_sql.dhsp"), tj, "ZSQL08"), "genere intact accuse"
        assert len(constats(ecrire(rep, "zztz05_sql.dhsp", FORMES_STANDARD), tj, "ZSQL08")) == 1
        assert len(constats(ecrire(rep, "zztz07_sql.dhsp", SANS_PRETURN), tj, "ZSQL02")) == 1
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "ZSQL08 et ZSQL02 levent avec --tokens"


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
