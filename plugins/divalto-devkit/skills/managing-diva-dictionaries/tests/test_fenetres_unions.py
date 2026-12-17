#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les positions d'une table a fenetre (`TableInsere=`) ou a union (`[UNION]`).

Le [CHAMPS] d'une table porte deux constructions qui ne sont pas des lignes de champ. Une
fenetre `TableInsere=<table>,<position>,<longueur>,0,<gel>` occupe `longueur` octets ; une union
`[UNION]` / `TailleUnion=<position>,<longueur>,...` / membres / `[/UNION]` aussi, ses membres
etant superposes, a positions RELATIVES a l'union. `validate_dhsd.py` ne lisait ni l'une ni
l'autre : sur les 27 dictionnaires du standard X.13, il rendait un trou (DICT02) sur 30 tables
a fenetre -- le « trou » etait la fenetre -- et des chevauchements (DICT01) et trous sur les 5
tables a union, toutes valides.

Les cas 3 a 5 sont les temoins en sens inverse : un vrai trou apres une fenetre ou une union, et
un membre d'union sans declaration, restent des erreurs.

Lancer :
    py managing-diva-dictionaries/tests/test_fenetres_unions.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_dhsd.py"))
CRLF = chr(13) + chr(10)
ENC = "iso-8859-1"
V = "Version=1,20260101120000,ZZROOT              ,20260101120000,ZZROOT              "

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def champ(nom, nature):
    return ["[CHAMP]", V, "Nom=%s,%s,1" % (nom, nom), "Gel=3", "Nature=%s" % nature,
            "Flags=o,1,n,n,n,n,n,n,n"]


def table(nom, lignes_champs):
    return (["[TABLE]", V, "Nom=%s,%s,1" % (nom, nom), "Taille=999,999", "Pack=0,0",
             "CE=Ce1,1", "[CHAMPS]"] + lignes_champs + ["[/CHAMPS]"])


def n(nom, pos):
    return "Nom=%s,%d,2,N,0,0,N,3" % (nom, pos)


def valider(tmp, lignes_champs, declares=None):
    """Valide la table ZzT dont le [CHAMPS] est `lignes_champs` : (code, rapport)."""
    declares = declares if declares is not None else (
        ("ZzInfo", "256"), ("ZzId", "10"), ("ZzMbA", "20"), ("ZzMbB", "8"), ("ZzApres", "5"))
    L = [";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzdd.dhsd,zzdd.dhsd,1"]
    for nom, nature in declares:
        L += champ(nom, nature)
    L += table("ZzEmb", [n("Ce1", 1), n("Dos", 2)])          # 9 octets, inseree ailleurs
    L += table("ZzT", lignes_champs)
    p = os.path.join(tmp, "zzdd.dhsd")
    with open(p, "wb") as fh:
        fh.write((CRLF.join(L) + CRLF).encode(ENC))
    r = subprocess.run([sys.executable, VAL, "--path", p, "--table", "ZzT"], capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    i = out.find("{")
    assert i >= 0, "pas de JSON (exit %d) : %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[-300:])
    return r.returncode, json.loads(out[i:])


def regles(rep):
    return [e["rule"] for e in rep["errors"]]


FENETRE = [n("ZzInfo", 1), "TableInsere=ZzEmb,257,9,0,1", n("ZzId", 266)]
UNION = [n("Ce1", 1), n("Dos", 2), "[UNION]", "TailleUnion=10,20,N,1", n("ZzMbA", 1),
         n("ZzMbB", 1), "[/UNION]", n("ZzApres", 30)]


@cas("1. Un champ avant une fenetre TableInsere= : la fenetre occupe sa longueur, pas de trou")
def cas1(tmp):
    code, rep = valider(tmp, FENETRE)
    assert code == 0 and not rep["errors"], rep["errors"]
    return "ZzInfo (1, 256) + fenetre (257, 9) -> ZzId en 266"


@cas("2. Une union : ses membres superposes ne se chevauchent pas, l'union occupe TailleUnion")
def cas2(tmp):
    code, rep = valider(tmp, UNION)
    assert code == 0 and not rep["errors"], rep["errors"]


@cas("3. TEMOIN : un vrai trou apres la fenetre reste un DICT02, qui nomme la fenetre")
def cas3(tmp):
    code, rep = valider(tmp, FENETRE[:2] + [n("ZzId", 267)])
    assert code == 1 and regles(rep) == ["DICT02"], rep["errors"]
    assert "TableInsere=ZzEmb" in rep["errors"][0]["message"], rep["errors"][0]["message"]
    # Fenetre en tete de table (la forme la plus courante) suivie d'un champ mal place : vu
    # aussi -- avant, rien ne precedait le champ, donc rien n'etait compare.
    code, rep = valider(tmp, ["TableInsere=ZzEmb,1,9,0,1", n("ZzId", 11)])
    assert code == 1 and regles(rep) == ["DICT02"], rep["errors"]
    return rep["errors"][0]["message"]


@cas("4. TEMOIN : un champ mal place apres une union reste une erreur")
def cas4(tmp):
    code, rep = valider(tmp, UNION[:-1] + [n("ZzApres", 31)])
    assert code == 1 and regles(rep) == ["DICT02"], rep["errors"]
    code, rep = valider(tmp, UNION[:-1] + [n("ZzApres", 29)])
    assert code == 1 and regles(rep) == ["DICT01"], rep["errors"]


@cas("5. TEMOIN : un membre d'union sans declaration [CHAMP] reste un DICT04")
def cas5(tmp):
    declares = (("ZzMbA", "20"), ("ZzApres", "5"))
    code, rep = valider(tmp, UNION, declares)
    assert code == 1 and regles(rep) == ["DICT04"], rep["errors"]
    assert "ZzMbB" in rep["errors"][0]["message"], rep["errors"][0]["message"]


@cas("6. Union sans TailleUnion, ou jamais fermee : dite dans non_verifie, pas devinee")
def cas6(tmp):
    for lignes, attendu in (
            ([l for l in UNION if not l.startswith("TailleUnion=")], "sans position"),
            ([l for l in UNION if l != "[/UNION]"], "sans [/UNION]")):
        code, rep = valider(tmp, lignes)
        assert not [e for e in rep["errors"] if e["rule"] in ("DICT01", "DICT02")], rep["errors"]
        raisons = " ".join(x["raison"] for x in rep["non_verifie"])
        assert "[UNION]" in raisons and attendu in raisons, rep["non_verifie"]


@cas("7. Fenetre a la position illisible : dite dans non_verifie, sans trace d'exception")
def cas7(tmp):
    code, rep = valider(tmp, [n("ZzInfo", 1), "TableInsere=ZzEmb,x,9,0,1", n("ZzId", 266)])
    assert not regles(rep), rep["errors"]
    assert "TableInsere=ZzEmb" in " ".join(x["raison"] for x in rep["non_verifie"]), rep


@cas("8. Une table sans [CHAMPS] ne prend pas le [CHAMPS] de la table qui la suit")
def cas8(tmp):
    # 3 tables du standard X.13 n'ont pas de [CHAMPS] (NoteTexte, Xml, Xqe). La table qui suit
    # porte ici un vrai trou : la table vide etait validee sur elle, et en heritait.
    L = [";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzdd.dhsd,zzdd.dhsd,1"]
    L += champ("ZzInfo", "256") + champ("ZzId", "10")
    L += ["[TABLE]", V, "Nom=ZzVide,ZzVide,1", "Taille=1000,1000", "Pack=0,0"]
    L += table("ZzSuiv", [n("ZzInfo", 1), n("ZzId", 300)])
    p = os.path.join(tmp, "zzdd.dhsd")
    with open(p, "wb") as fh:
        fh.write((CRLF.join(L) + CRLF).encode(ENC))
    reps = {}
    for t in ("ZzVide", "ZzSuiv"):
        r = subprocess.run([sys.executable, VAL, "--path", p, "--table", t], capture_output=True)
        out = r.stdout.decode("utf-8", "replace")
        reps[t] = (r.returncode, json.loads(out[out.find("{"):]))
    code, rep = reps["ZzVide"]
    assert code == 0 and not rep["errors"], "ZzVide jugee sur ZzSuiv : %s" % rep["errors"]
    code, rep = reps["ZzSuiv"]
    assert code == 1 and regles(rep) == ["DICT02"], rep["errors"]     # temoin : ZzSuiv, elle, a son trou


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="dhsd_fenetre_")
        try:
            note = fn(tmp)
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
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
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
