#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un champ deja ancre dans la zone U dont la taille est inconnue : refus, pas 0 octet.

`generate_surcharge_field.py --append-to` place le champ ajoute apres le dernier champ deja
ancre dans la zone `U<Table>` de la surcharge. Pour un champ ancre dont la Nature n'etait pas
reconnue (`DM`), ou qui n'avait aucune declaration `[CHAMP]`, il comptait 0 octet : le champ
ajoute etait pose a son offset, par-dessus lui, et le script rendait `status: ok`.

Il refuse desormais, avant toute ecriture (`--dry-run` compris). Un champ ancre declare
seulement dans le dictionnaire standard (option A : reutiliser le champ standard tel quel) a
une taille connue : il compte pour sa Nature standard, sans refus.

Lancer :
    py managing-diva-dictionaries/tests/test_champ_ancre_taille_inconnue.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SURCH = os.path.abspath(os.path.join(HERE, "..", "scripts", "generate_surcharge_field.py"))
CRLF = chr(13) + chr(10)
ENC = "iso-8859-1"
V = "Version=1,20260101000000,ZZROOT,20260101000000,ZZROOT"

# Table standard ZzTab : zone utilisateur UZZTAB de 50 octets ; ZzCode (10) est declare au standard.
STANDARD = [
    "[DICTIONNAIRE]", "Nom=zzstd,Dictionnaire de test",
    "[CHAMP]", "Nom=UZZTAB,Zone utilisateur,1", "Gel=3", "Nature=50",
    "[CHAMP]", "Nom=ZzCode,Code,1", "Gel=3", "Nature=10",
    "[TABLE]", V, "DateM=AA01", "Nom=ZzTab,Table de test", "Taille=60,60", "[CHAMPS]",
    "Nom=ZzCode,1,2,N,0,0,N,3", "Nom=UZZTAB,11,2,N,0,0,N,3", "[/CHAMPS]",
    "[BASE]", V, "DateM=BB02", "Nom=ZzBase,Fichier de test,1", "Fichier=I,0,ZZBASE.dhfi",
    "[TABLES]", "Nom=ZzTab,0", "[/TABLES]",
]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(chemin, lignes):
    with open(chemin, "wb") as fh:
        fh.write((CRLF.join(lignes) + CRLF).encode(ENC))
    return chemin


def empreinte(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def surcharge(tmp, second, nature_second=None, offset_second="21"):
    """Surcharge qui ancre zzA (20 octets) en 1, puis `second` en `offset_second`. `second` est
    declare en [CHAMP] avec `nature_second`, ou pas du tout si `nature_second` est None."""
    std = ecrire(os.path.join(tmp, "zzstd.dhsd"), STANDARD)
    lignes = [";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzstd,zzstd,1",
              "[CHAMP]", V, "Nom=zzA,Premier,1", "Gel=1", "Nature=20",
              "Flags=n,1,n,n,n,n,n,n,n"]
    if nature_second is not None:
        lignes += ["[CHAMP]", V, "Nom=%s,Second,1" % second, "Gel=1",
                   "Nature=%s" % nature_second, "Flags=n,1,n,n,n,n,n,n,n"]
    lignes += ["[CHAMPR]", "nom=UZZTAB", "[CHAMPL]", "Nom=zzA,1,0,0,N,1",
               "Nom=%s,%s,0,0,N,1" % (second, offset_second), "[/CHAMPL]", "[/CHAMPR]",
               "[TABLEU]", V, "Nom=ZzTab,Table de test", "DateM=AA01,0011223344556677",
               "[BASEU]", V, "Nom=ZzBase,Fichier de test,1", "DateM=BB02",
               "DateMIndex=0011223344556677", "[TABLES]", "[/TABLES]"]
    return std, ecrire(os.path.join(tmp, "zzstdu.dhsd"), lignes)


def ajouter(std, sur, *extra):
    r = subprocess.run([sys.executable, SURCH, "--dhsd-standard", std, "--table", "ZzTab",
                        "--field-name", "zzNouveau", "--nature", "4", "--label", "Nouveau",
                        "--user", "zzdev", "--append-to", sur] + list(extra),
                       capture_output=True)
    sortie = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    i = sortie.find("{")
    return r.returncode, (json.loads(sortie[i:]) if i >= 0 else None), sortie


@cas("1. TEMOIN : second champ de Nature connue (8 en 21) -> le champ ajoute part en 29")
def cas1(tmp):
    code, js, txt = ajouter(*surcharge(tmp, "zzB", "8"), "--dry-run")
    assert code == 0, txt[-300:]
    assert js["offset_in_container"] == 29, js["offset_in_container"]


@cas("2. Nature non reconnue (DM) sur un champ ancre : REFUS, surcharge intacte, aucune sauvegarde")
def cas2(tmp):
    std, sur = surcharge(tmp, "zzB", "DM")
    avant = empreinte(sur)
    code, js, txt = ajouter(std, sur)
    assert code == 2, "exit %d : le champ ajoute est pose en %s, par-dessus zzB" % (
        code, js and js.get("offset_in_container"))
    assert js["status"] == "error" and "zzB" in js["error"] and "DM" in js["error"], js
    assert empreinte(sur) == avant, "la surcharge a ete modifiee malgre le refus"
    assert not os.path.exists(sur + ".devkit.bak"), "sauvegarde creee pour un refus"
    return js["error"][:160]


@cas("3. Champ ancre sans declaration [CHAMP] (ni surcharge ni standard) : REFUS, --dry-run compris")
def cas3(tmp):
    code, js, txt = ajouter(*surcharge(tmp, "zzB", None), "--dry-run")
    assert code == 2, "exit %d : offset %s rendu sans connaitre la taille de zzB" % (
        code, js and js.get("offset_in_container"))
    assert "zzB" in js["error"], js


@cas("4. Champ ancre declare seulement au standard (option A) : sa Nature standard compte")
def cas4(tmp):
    # ZzCode fait 10 octets au standard : ancre en 21, le suivant part en 31.
    code, js, txt = ajouter(*surcharge(tmp, "ZzCode", None), "--dry-run")
    assert code == 0, txt[-300:]
    assert js["offset_in_container"] == 31, js["offset_in_container"]


@cas("5. Champ ancre a l'offset illisible : REFUS (il etait ignore, le suivant pose par-dessus)")
def cas5(tmp):
    code, js, txt = ajouter(*surcharge(tmp, "zzB", "8", offset_second="x21"), "--dry-run")
    assert code == 2, "exit %d : offset %s rendu en ignorant zzB" % (
        code, js and js.get("offset_in_container"))
    assert "zzB" in js["error"], js


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="dhsd_ancre_")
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
