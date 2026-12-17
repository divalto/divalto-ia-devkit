#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deux tables d'un meme fichier ne portent jamais le meme identifiant (#751).

Le cas du partenaire : une table complementaire ajoutee dans le fichier ISAM qui porte deja
la table principale, lue par un identifiant (`Ce`). Le dictionnaire acceptait de rattacher la
nouvelle table au fichier avec la MEME valeur `CE=` que la principale : rien ne les aurait
plus distinguees dans le fichier.

Regle : deux tables d'un meme fichier (bloc [BASE]) ne doivent pas avoir
la meme valeur d'identifiant -- le doublon du standard (fichier de la TVA) est une erreur.
Deux fichiers differents peuvent porter la meme valeur (CLI dans GTFPCF et DAR dans GTFAT
valent 3 toutes deux). Et une table specifique ne s'ajoute jamais a un fichier du standard :
on cree un fichier specifique.

Lancer :
    py managing-diva-dictionaries/tests/test_identifiant_fichier.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
GEN = os.path.join(SCRIPTS, "generate_dhsd_block.py")
INS = os.path.join(SCRIPTS, "insert_dhsd_blocks.py")
CRLF = chr(13) + chr(10)
ENC = "iso-8859-1"
V = "Version=1,20260101120000,ZZROOT              ,20260101120000,ZZROOT              "

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def table(nom, ce):
    return ["[TABLE]", V, "Nom=%s,%s,1" % (nom, nom), "Taille=9,9", "Pack=0,0",
            "CE=%s" % ce, "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3",
            "[/CHAMPS]"]


def base(nom, tables, entete="[BASE]"):
    return [entete, V, "Nom=%s,%s,1" % (nom, nom), "DateM=0011223344556677",
            "Fichier=I,0,%s.dhfi" % nom.upper(), "Versionbase=223",
            "DateMIndex=0011223344556677", "[TABLES]"] + \
        ["Nom=%s,0" % t for t in tables] + ["[/TABLES]"]


def dictionnaire(extra_bases=()):
    """Fichier Zzfic (ZzPrinc, identifiant 1) et fichier Zzautre (ZzAutre, identifiant 3)."""
    L = [";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzdd.dhsd,zzdd.dhsd,1",
         "[CHAMP]", V, "Nom=Dos,Dossier,1", "Gel=3", "Nature=8", "Flags=o,1,n,n,n,n,n,n,n"]
    L += table("ZzPrinc", "Ce1,1") + table("ZzAutre", "Ce1,3") + table("ZzBin", "CeBin,002")
    L += base("Zzautre", ["ZzAutre"]) + base("Zzbin", ["ZzBin"]) + base("Zzfic", ["ZzPrinc"])
    for b in extra_bases:
        L += b
    L += ["[INDEX]", V, "Nom=Index_A,Index_A,1", "DateM=0011223344556677",
          "CLE=Zzfic,A,Ce1,2,1,n,1,n", "[CHAMPS]", "Nom=Dos,1,0,", "[/CHAMPS]", "[/INDEX]",
          "[INDEXL]", "Nom=Zzfic,ZzPrinc,Index_A,0", "[/INDEXL]"]
    return L


def ecrire(tmp, lignes):
    p = os.path.join(tmp, "zzdd.dhsd")
    with open(p, "wb") as fh:
        fh.write((CRLF.join(lignes) + CRLF).encode(ENC))
    return p


def empreinte(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def run(args, entree=None):
    r = subprocess.run([sys.executable] + args, capture_output=True,
                       input=None if entree is None else entree.encode("utf-8"))
    out = r.stdout.decode("utf-8", "replace")
    i = out.find("{")
    return r.returncode, (json.loads(out[i:]) if i >= 0 else None), r.stderr.decode("utf-8", "replace")


def blocs(tmp, base_nom, ce):
    """Blocs generes pour la table ZzCompl (identifiant `ce`) referencant `base_nom`."""
    p = os.path.join(tmp, "blocs.json")
    params = {"table": "ZzCompl", "ce_value": ce, "base": base_nom, "dict_name": "zzdd",
              "fields": [{"name": "ZzVal", "nature": "10", "description": "Valeur"}],
              "indexes": [{"name": "Index_B", "fields": ["Dos", "ZzVal"]}]}
    code, _js, err = run([GEN, "--stdin", "--output", p, "--user", "zzdev"], json.dumps(params))
    assert code == 0, "generateur : " + err[:300]
    return p


def rattacher(dico, pblocs, base_nom):
    return run([INS, "--dhsd", dico, "--blocks", pblocs, "--attach-to-base", base_nom,
                "--no-backup"])


@cas("1. #751 : la table complementaire avec l'identifiant de la principale est REFUSEE, rien ecrit")
def cas1(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = empreinte(dico)
    code, js, err = rattacher(dico, blocs(tmp, "Zzfic", "1"), "Zzfic")
    assert code == 1, "exit %d : le rattachement est passe (%s)" % (code, js and js.get("insertions"))
    msg = " ".join(js["errors"])
    assert "ZzPrinc" in msg and "'1'" in msg and "Zzfic" in msg, msg
    assert empreinte(dico) == avant, "le dictionnaire a ete modifie malgre le refus"
    return msg


@cas("2. Decision : une valeur libre dans le fichier est acceptee")
def cas2(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = rattacher(dico, blocs(tmp, "Zzfic", "2"), "Zzfic")
    assert code == 0, js and js.get("errors")


@cas("3. Decision : la meme valeur dans un AUTRE fichier ne gene pas (CLI et DAR valent 3)")
def cas3(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = rattacher(dico, blocs(tmp, "Zzfic", "3"), "Zzfic")
    assert code == 0, js and js.get("errors")
    return "ZzAutre porte 3 dans Zzautre : rattacher ZzCompl a 3 dans Zzfic est accepte"


@cas("4. Un identifiant ecrit sur trois chiffres (CeBin,002) est compare EN ENTIER : 002 et 003 different")
def cas4(tmp):
    dico = ecrire(tmp, dictionnaire())
    pb = blocs(tmp, "Zzbin", "2")
    with open(pb, encoding="utf-8") as fh:
        js = json.load(fh)
    for valeur, attendu in (("002", 1), ("003", 0)):
        js2 = json.loads(json.dumps(js))
        js2["blocks"]["table"] = js2["blocks"]["table"].replace("CE=Ce1,2", "CE=CeBin," + valeur)
        assert "CE=CeBin," + valeur in js2["blocks"]["table"]
        with open(pb, "w", encoding="utf-8") as fh:
            json.dump(js2, fh)
        code, r, err = rattacher(ecrire(tmp, dictionnaire()), pb, "Zzbin")
        assert code == attendu, (valeur, code, r and r.get("errors"))


@cas("4b. L'identifiant espace (CE=Ce1, ) est lu, et une espace de fin ne cree pas une autre valeur")
def cas4b(tmp):
    pb = blocs(tmp, "Zzfic", "2")
    with open(pb, encoding="utf-8") as fh:
        js = json.load(fh)
    lignes = dictionnaire()
    k = lignes.index("CE=Ce1,1")
    for existante, nouvelle in (("Ce1, ", "Ce1, "), ("Ce1,1", "Ce1,1 ")):
        lignes[k] = "CE=" + existante
        js2 = json.loads(json.dumps(js))
        js2["blocks"]["table"] = js2["blocks"]["table"].replace("CE=Ce1,2", "CE=" + nouvelle)
        with open(pb, "w", encoding="utf-8") as fh:
            json.dump(js2, fh)
        code, r, err = rattacher(ecrire(tmp, lignes), pb, "Zzfic")
        assert code == 1, (existante, nouvelle, code, r and r.get("errors"))


@cas("4c. Decision prudente : la casse n'en fait pas une autre valeur (A pris, a refuse)")
def cas4c(tmp):
    pb = blocs(tmp, "Zzfic", "2")
    with open(pb, encoding="utf-8") as fh:
        js = json.load(fh)
    lignes = dictionnaire()
    lignes[lignes.index("CE=Ce1,1")] = "CE=Ce1,A"
    js["blocks"]["table"] = js["blocks"]["table"].replace("CE=Ce1,2", "CE=Ce1,a")
    with open(pb, "w", encoding="utf-8") as fh:
        json.dump(js, fh)
    code, r, err = rattacher(ecrire(tmp, lignes), pb, "Zzfic")
    assert code == 1, (code, r and r.get("errors"))


@cas("5. Bonne pratique : rattacher a un fichier du standard (surcharge, [BASEU]) -- le refus dit pourquoi")
def cas5(tmp):
    dico = ecrire(tmp, dictionnaire([base("Zzstd", [], entete="[BASEU]")]))
    avant = empreinte(dico)
    code, js, err = rattacher(dico, blocs(tmp, "Zzstd", "5"), "Zzstd")
    msg = " ".join(js["errors"])
    assert code == 1 and "fichier du standard" in msg and "fichier specifique" in msg, msg
    assert empreinte(dico) == avant


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="dhsd_ident_")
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
