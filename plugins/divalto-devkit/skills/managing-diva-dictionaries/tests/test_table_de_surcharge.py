#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Une table propre a l'integrateur, dans un dictionnaire de surcharge.

Une table fonctionnelle, en production, sortait `valid: false` avec trois erreurs (#430) : un
chevauchement sur son discriminant `Ce` (le validateur lui pretait 10 octets), une zone U
exigee d'une table qui n'en a pas besoin, et le champ du socle `Zonei` dit non declare. Et un
champ declare seulement dans le dictionnaire de base passait pour une erreur. Noms neutres ;
dictionnaires ISO-8859-1 + CRLF.

Lancer :
    py managing-diva-dictionaries/tests/test_table_de_surcharge.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_dhsd.py"))
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(chemin, lignes):
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return chemin


def entete(nom):
    return [";>xwinobj      dictionnaire", "[Dictionnaire]",
            "Version=1,,,20260101120000,ROOT", "Nom=%s,%s,1" % (nom, nom)]


def champ(nom, nature):
    return ["[CHAMP]", "Version=1,20260101120000,ROOT,20260101120000,ROOT",
            "Nom=%s,%s,1" % (nom, nom), "Gel=1", "Nature=%s" % nature,
            "Flags=n,1,n,n,n,n,n,n,n", "[/CHAMP]"]


# Table propre : discriminant `Ce` (non declare dans le fichier), Dos, un champ local, un champ
# declare seulement dans la base, et Zonei ; pas de zone U.
TABLE = ["[TABLE]", "Version=1,20260101120000,ROOT,20260101120000,ROOT",
         "Nom=ZzSerie,Serie,1", "Taille=33,33", "Pack=0,0", "CE=Ce,2", "[CHAMPS]",
         "Nom=Ce,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=ZzCode,10,2,N,0,0,N,3",
         "Nom=ZzHerite,30,2,N,0,0,N,3", "Nom=Zonei,34,2,N,0,0,N,3", "[/CHAMPS]", "[/TABLE]"]


def valider(*args):
    r = subprocess.run([sys.executable, VAL] + list(args), capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    return json.loads(out[out.find("{"):])


@cas("#430 -- table propre d'une surcharge : discriminant de 1 octet, pas de zone U exigee, Zonei "
     "du socle ; un champ de la base est « non verifie » sans la base, accepte avec elle")
def cas1():
    tmp = tempfile.mkdtemp(prefix="dhsd_")
    try:
        base = ecrire(os.path.join(tmp, "zzfdd.dhsd"), entete("zzfdd.dhsd") + champ("ZzHerite", "4"))
        surcharge = ecrire(os.path.join(tmp, "zzfddu.dhsd"),
                           entete("zzfdd.dhsd") + champ("ZzCode", "20") + TABLE)
        sans = valider("--path", surcharge, "--table", "ZzSerie")
        avec = valider("--path", surcharge, "--table", "ZzSerie", "--dhsd-standard", base)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert sans["valid"] is True and not sans["errors"], "sans la base : %s" % sans["errors"]
    nv = {n["rule"]: n["raison"] for n in sans.get("non_verifie") or []}
    assert sorted(nv) == ["DICT01", "DICT04"] and "ZzHerite" in nv["DICT04"] and "zzfdd.dhsd" in nv["DICT04"] \
        and "'Zonei'" in nv["DICT01"], "non_verifie : declaration de ZzHerite et position du suivant (%s)" % nv
    assert avec["valid"] is True and not avec["errors"] and not avec.get("non_verifie"), \
        "avec la base : %s %s" % (avec["errors"], avec.get("non_verifie"))
    return "valide ; ZzHerite non verifie sans la base, accepte avec elle"


@cas("chevauchement -- un champ de la base suivi d'un chevauchement : sans la base, la position "
     "du suivant est « non verifiee » (pas un silence) ; avec la base, DICT01")
def cas3():
    tmp = tempfile.mkdtemp(prefix="dhsd_")
    try:
        base = ecrire(os.path.join(tmp, "zzfdd.dhsd"), entete("zzfdd.dhsd") + champ("ZzHerite", "4"))
        chev = [l.replace("Nom=Zonei,34,", "Nom=Zonei,31,").replace("Taille=33,33", "Taille=30,30") for l in TABLE]
        surcharge = ecrire(os.path.join(tmp, "zzfddu.dhsd"), entete("zzfdd.dhsd") + champ("ZzCode", "20") + chev)
        sans = valider("--path", surcharge, "--table", "ZzSerie")
        avec = valider("--path", surcharge, "--table", "ZzSerie", "--dhsd-standard", base)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert "DICT01" in [n["rule"] for n in sans.get("non_verifie") or []], "sans la base : %s" % sans
    assert "DICT01" in [e["rule"] for e in avec["errors"]], "avec la base : %s" % avec["errors"]
    return "position non verifiee sans la base, chevauchement signale avec"


MODIF = os.path.abspath(os.path.join(HERE, "..", "scripts", "modify_field_nature.py"))


@cas("non verifie -- modify_field_nature sur une surcharge : sa validation garde le "
     "« non verifie » du validateur au lieu de le jeter")
def cas4():
    tmp = tempfile.mkdtemp(prefix="dhsd_")
    try:
        surcharge = ecrire(os.path.join(tmp, "zzfddu.dhsd"), entete("zzfdd.dhsd") + champ("ZzCode", "20") + TABLE)
        r = subprocess.run([sys.executable, MODIF, "--path", surcharge, "--field", "ZzCode",
                            "--new-nature", "25", "--no-backup"], capture_output=True)
        out = r.stdout.decode("utf-8", "replace")
        js = json.loads(out[out.find("{"):])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    v = js.get("validation") or []
    nv = [n for e in v for n in e.get("non_verifie") or []]
    assert v and any(n["rule"] == "DICT04" and "ZzHerite" in n["raison"] for n in nv), \
        "validation : %s" % v
    return "DICT04 de ZzHerite rendu non verifie dans validation[]"


@cas("temoin -- dans un dictionnaire qui n'est pas une surcharge, un champ non declare reste une "
     "erreur, et un vrai chevauchement aussi")
def cas2():
    tmp = tempfile.mkdtemp(prefix="dhsd_")
    try:
        propre = ecrire(os.path.join(tmp, "zzpdd.dhsd"), entete("zzpdd.dhsd") + champ("ZzCode", "20") + TABLE)
        r = valider("--path", propre, "--table", "ZzSerie")
        decale = [l.replace("Nom=ZzCode,10,", "Nom=ZzCode,9,") for l in TABLE]
        chev = ecrire(os.path.join(tmp, "zzqdd.dhsd"), entete("zzqdd.dhsd") + champ("ZzCode", "20")
                      + champ("ZzHerite", "4") + decale)
        r2 = valider("--path", chev, "--table", "ZzSerie")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert [e["rule"] for e in r["errors"]] == ["DICT04"] and "ZzHerite" in r["errors"][0]["message"], r
    assert "DICT01" in [e["rule"] for e in r2["errors"]], r2
    return "champ non declare et chevauchement toujours signales hors surcharge"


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
            print("         %s" % str(e)[:600])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
