#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Une surcharge de zoom n'est pas un zoom complet : le validateur ne juge que ce qu'elle porte.

« Un module de surcharge doit contenir l'instruction OverWrite "module-a-surcharger" », et une
procedure qu'il ne redefinit pas reste celle du module qu'il surcharge (Manuel Diva, « Surcharge des
fonctions/procedures »). Le validateur jugeait pourtant une surcharge minimale -- `OverWrite` plus
une `ZoomAbandon` chainee sur le standard -- comme un zoom complet : `valid: false`, exit 1, ZSQL01
« 26/27 procedures manquantes », ZSQL06 « OverWrittenBy absent ». Le standard X.13 ne contient
aucune surcharge (0 ligne `OverWrite`) ; il en declare le nom : 1 205 de ses 1 212 `*_sql.dhsp` portent
`OverWrittenBy`, et 1 194 de ces noms sont le sien, 3e lettre `t` changee en `u`. 84 de ces
directives s'ecrivent sans guillemets, et ZSQL06 les prenait pour absentes (cas 6).

Lancer :
    py generating-zoom-sql/tests/test_surcharge.py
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


def ecrire(rep, nom, lignes):
    p = os.path.join(rep, nom)
    with open(p, "wb") as fh:
        fh.write((CRLF.join(lignes) + CRLF).encode("iso-8859-1"))
    return p


def valider(path):
    r = subprocess.run([sys.executable, "-B", VAL, "--path", path], capture_output=True)
    return r.returncode, json.loads(r.stdout.decode("utf-8", "replace"))


def regles(rap):
    return sorted(c["rule"] for c in rap.get("checks") or [])


ABANDON = ["Procedure ZoomAbandon", "BeginP", "\tStandard.ZoomAbandon()", "EndP"]


@cas("1. surcharge minimale (OverWrite + ZoomAbandon) : valid, exit 0, ni ZSQL01 ni ZSQL06 ; "
     "surcharge nommee dans le rapport")
def cas1():
    rep = tempfile.mkdtemp(prefix="surcharge_")
    try:
        rc, rap = valider(ecrire(rep, "zzuz021_sql.dhsp", ["OverWrite 'zztz021_sql.dhop'", ""] + ABANDON))
        assert rc == 0 and rap["valid"] is True and not regles(rap), "rc=%s %s" % (rc, rap["checks"])
        assert rap.get("surcharge") == "zztz021_sql.dhop", rap.get("surcharge")
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "exit 0, aucun constat"


@cas("2. la directive s'ecrit avec guillemets doubles, simples ou sans, casse libre")
def cas2():
    rep = tempfile.mkdtemp(prefix="surcharge_")
    try:
        for i, directive in enumerate(['OverWrite "zztz021_sql.dhop"', "overwrite zztz021_sql.dhop",
                                       "  OVERWRITE\t'zztz021_sql.dhop'   ; surcharge"]):
            rc, rap = valider(ecrire(rep, "zzuz02%d_sql.dhsp" % i, [directive] + ABANDON))
            assert rc == 0 and rap.get("surcharge") == "zztz021_sql.dhop", "%r : rc=%s %s %s" % (
                directive, rc, rap.get("surcharge"), regles(rap))
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "trois graphies reconnues"


@cas("3. TEMOIN : la directive en commentaire, ou OverWrittenBy seul, ne fait pas une surcharge -- "
     "ZSQL01 revient")
def cas3():
    rep = tempfile.mkdtemp(prefix="surcharge_")
    try:
        for nom, directive in (("commentee", "; OverWrite 'zztz021_sql.dhop'"),
                               ("overwrittenby", "OverWrittenBy 'zzuz021_sql.dhop'")):
            rc, rap = valider(ecrire(rep, "zzuz03_sql.dhsp", [directive] + ABANDON))
            assert rc == 1 and "ZSQL01" in regles(rap) and rap.get("surcharge") is None, (
                "%s : rc=%s %s" % (nom, rc, regles(rap)))
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "ZSQL01, exit 1"


@cas("4. TEMOIN : ce que la surcharge redefinit reste juge -- PreUpdate sans majuser (ZSQL07), "
     "framework appele sans son Module (ZSQL04)")
def cas4():
    rep = tempfile.mkdtemp(prefix="surcharge_")
    try:
        rc, rap = valider(ecrire(rep, "zzuz04_sql.dhsp", [
            "OverWrite 'zztz021_sql.dhop'", "Procedure ZoomAvantRewrite", "BeginP",
            "\tStandard.ZoomAvantRewrite()", "\tGT_PreUpdate_recordSql(ZzVue)", "EndP"]))
        assert rc == 1 and regles(rap) == ["ZSQL04", "ZSQL07"], "rc=%s %s" % (rc, regles(rap))
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "ZSQL04 et ZSQL07, exit 1"


@cas("5. les conventions du gabarit (ZSQL02, ZSQL05, ZSQL08) ne visent pas une surcharge, meme avec "
     "--tokens ; TEMOIN : sans OverWrite, les memes lignes les levent")
def cas5():
    rep = tempfile.mkdtemp(prefix="surcharge_")
    try:
        tj = os.path.join(rep, "tokens.json")
        with open(tj, "w", encoding="utf-8") as fh:
            json.dump({"has_libelle": True}, fh)
        corps = ["Procedure ZoomValidation", "BeginP", "\tStandard.ZoomValidation()", "EndP",
                 "Procedure ZoomApresRead", "BeginP", "\tStandard.ZoomApresRead()", "\tZoom.Ok = 'I'", "EndP"]
        def regles_tj(lignes):
            r = subprocess.run([sys.executable, "-B", VAL, "--path", ecrire(rep, "zzuz05_sql.dhsp", lignes),
                                "--tokens", tj], capture_output=True)
            return regles(json.loads(r.stdout.decode("utf-8", "replace")))
        a = regles_tj(["OverWrite 'zztz021_sql.dhop'"] + corps)
        b = regles_tj(corps)
        assert not {"ZSQL02", "ZSQL05", "ZSQL08"} & set(a), "surcharge jugee sur le gabarit : %s" % a
        assert {"ZSQL02", "ZSQL05", "ZSQL08"} <= set(b), "temoin sans OverWrite : %s" % b
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "surcharge non jugee sur le gabarit, zoom complet juge"


@cas("6. OverWrittenBy sans guillemets (84 *_sql.dhsp du standard) compte : pas de ZSQL06 ; TEMOIN : "
     "absent ou en commentaire, ZSQL06")
def cas6():
    rep = tempfile.mkdtemp(prefix="surcharge_")
    try:
        def zsql06(tete):
            _, rap = valider(ecrire(rep, "zztz08_sql.dhsp", tete + ABANDON))
            return [c for c in rap["checks"] if c["rule"] == "ZSQL06"]
        assert not zsql06(["OverWrittenBy\tzzuz08_sql.dhop"]), "directive sans guillemets non reconnue"
        assert not zsql06(["OverWrittenBy 'zzuz08_sql.dhop'"]), "directive entre guillemets non reconnue"
        assert len(zsql06([])) == 1 and len(zsql06(["; OverWrittenBy 'zzuz08_sql.dhop'"])) == 1, (
            "absente ou commentee : ZSQL06 attendu")
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return "avec ou sans guillemets reconnue ; absente ou commentee signalee"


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
