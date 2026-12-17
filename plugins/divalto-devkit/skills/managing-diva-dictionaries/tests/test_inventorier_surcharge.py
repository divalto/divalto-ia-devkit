#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`inventorier_surcharge.py` -- quelles tables standard un dictionnaire de surcharge etend-il ?

#906 : pour savoir si une table client etait deja etendue, un partenaire a compte les `[TABLE]`
de son dictionnaire de surcharge -- 3 tables de travail -- et conclu a tort qu'elle ne l'etait
pas : les tables standard surchargees sont des `[TABLEU]`, et leurs champs ajoutes vivent dans
le `[CHAMPL]` de la zone `U<Table>`. Le cas 1 rejoue sa recherche sur une surcharge fabriquee
d'apres la page du skill.
Defaut ancien (cas 2) : `validate_dhsd.py` (DICT15) prenait tout
`nom=U...` du `[CHAMPR]` pour une zone `U<Table>` -- un record `UtilSel` declare par la
surcharge donnait « la table 'tilSel' n'existe pas ». Le cas 3 garde la meme distinction dans
l'inventaire, le cas 4 les entrees qui ne sont pas une surcharge.

Aucun poste Divalto requis : dictionnaires fabriques (prefixe zz/xx), ISO-8859-1 + CRLF.

Lancer :
    py managing-diva-dictionaries/tests/test_inventorier_surcharge.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
INVENTAIRE = os.path.join(SKILL, "scripts", "inventorier_surcharge.py")
VALIDATE = os.path.join(SKILL, "scripts", "validate_dhsd.py")
TMP = tempfile.mkdtemp(prefix="zz_inventaire_")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(nom, texte):
    chemin = os.path.join(TMP, nom)
    with open(chemin, "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
    return chemin


def lancer(script, *args):
    r = subprocess.run([sys.executable, "-B", script] + list(args), capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=120)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    return r.returncode, js, out + r.stderr.decode("utf-8", "replace")


def champ(nom, nature, flags="n,1,n,n,n,n,n,n,n"):
    return ("[CHAMP]\nVersion=1,20260101000000,ZZ,20260101000000,ZZ\nNom=%s,%s,1\nGel=1\n"
            "Nature=%s\nFlags=%s\n" % (nom, nom, nature, flags))


def table(nom, champs, bloc="TABLE"):
    lignes = "".join("Nom=%s,%d,2,N,0,0,N,3\n" % (c, i + 1) for i, c in enumerate(champs))
    return ("[%s]\nVersion=1,20260101000000,ZZ,20260101000000,ZZ\nNom=%s,%s,1\n"
            "DateM=0102030405060708,0102030405060708\nTaille=201\n[CHAMPS]\n%s[/CHAMPS]\n"
            % (bloc, nom, nom, lignes))


def tableu(nom):
    return ("[TABLEU]\nVersion=1,20260101000000,ZZ,20260101000000,ZZ\nNom=%s,%s,1\n"
            "DateM=0102030405060708,1112131415161718\n" % (nom, nom))


ENTETE = ";>xwinobj      dictionnaire\n[Dictionnaire]\nVersion=1,,,20260101000000,ZZ\nNom=xxfdd.dhsd,xxfdd.dhsd,1\n"
# Le standard : trois tables, chacune avec sa zone U<Table>.
BASE = (ENTETE + champ("Ce1", "1") + champ("UArt", "200") + champ("UCli", "200") + champ("UT143", "100")
        + table("Art", ["Ce1", "UArt"]) + table("Cli", ["Ce1", "UCli"]) + table("T143", ["Ce1", "UT143"])
        + "[CHAMPR]\nnom=RecBase\n[CHAMPL]\nNom=Ce1,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
# La surcharge, dans la forme de reference/dhsd-surcharge-pattern.md : une table propre, trois
# [TABLEU], un seul [CHAMPR] (zones UArt et UCli, un record logique RecSelSpe).
SURCHARGE = (ENTETE + champ("speFlagA", "1,0") + champ("speDateB", "D8") + champ("speLibC", "20")
             + champ("speCleT", "10") + table("SpeTravail", ["Ce1", "speCleT"])
             + "[CHAMPR]\nnom=UArt\n[CHAMPL]\nNom=speFlagA,1,0,0,N,1\nNom=speDateB,2,0,0,N,1\n[/CHAMPL]\n"
             "nom=UCli\n[CHAMPL]\nNom=speLibC,1,0,0,N,1\nNom=speFlagA,21,0,0,N,1\n[/CHAMPL]\n"
             "nom=RecSelSpe\n[CHAMPL]\nNom=speLibC,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n"
             + tableu("Art") + tableu("Cli") + tableu("T143"))


@cas("cas 1 -- #906 : la recherche sur [TABLE] voit 1 table ; l'inventaire rend les 3 tables standard etendues et leurs champs")
def cas1():
    assert os.path.isfile(INVENTAIRE), "aucun script d'inventaire : %s absent" % INVENTAIRE
    chemin = ecrire("xxfddu.dhsd", SURCHARGE)
    brut = open(chemin, "rb").read().decode("iso-8859-1")
    assert brut.count("[TABLE]\r\n") == 1, "la fixture ne rejoue plus la recherche du partenaire"
    rc, js, txt = lancer(INVENTAIRE, "--path", chemin, "--format", "json")
    assert rc == 0 and js, (rc, txt)
    assert js["est_surcharge"] is True and js["compte"] == {"TABLE": 1, "TABLEU": 3}, js["compte"]
    assert js["tables_propres"] == ["SpeTravail"], js["tables_propres"]
    vu = {t: [(c["champ"], c["offset"]) for c in v] for t, v in js["tables_etendues"].items()}
    assert vu == {"Art": [("speFlagA", 1), ("speDateB", 2)], "Cli": [("speLibC", 1), ("speFlagA", 21)],
                  "T143": []}, vu
    assert js["tables_etendues_sans_champ"] == ["T143"] and js["autres_composes"] == ["RecSelSpe"], js
    rc, js, txt = lancer(INVENTAIRE, "--path", chemin)
    assert rc == 0 and "[TABLEU] : 3" in txt and "Cli : 2 champ(s) ajoute(s) dans UCli" in txt, txt
    for page in ("SKILL.md", os.path.join("reference", "dhsd-surcharge-pattern.md")):
        texte = open(os.path.join(SKILL, page), encoding="utf-8").read()
        assert "inventorier_surcharge.py" in texte, "%s ne cite pas l'inventaire" % page


SURCHARGE_RECORD_U = (ENTETE + champ("speFlagA", "1,0") + champ("UtilSel", "20")
                      + "[CHAMPR]\nnom=UArt\n[CHAMPL]\nNom=speFlagA,1,0,0,N,1\n[/CHAMPL]\n"
                      "nom=UtilSel\n[CHAMPL]\nNom=speFlagA,1,0,0,N,1\n[/CHAMPL]\n"
                      "nom=UZzz\n[CHAMPL]\nNom=speFlagA,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n" + tableu("Art"))


@cas("cas 2 -- defaut ancien : un record `U...` declare par la surcharge n'est pas une zone U (DICT15)")
def cas2():
    std = ecrire("xxfdd.dhsd", BASE)
    su = ecrire("xxfddu_rec.dhsd", SURCHARGE_RECORD_U)
    rc, js, txt = lancer(VALIDATE, "--path", su, "--dhsd-standard", std)
    assert js is not None, txt
    dict15 = [e["message"] for e in js["errors"] if e.get("rule") == "DICT15"]
    assert not any("UtilSel" in m for m in dict15), "record pris pour une zone : %s" % dict15
    # Garde : une vraie zone sans table standard reste une erreur.
    assert any("UZzz" in m for m in dict15), "la zone UZzz sans table n'est plus signalee : %s" % dict15


@cas("cas 3 -- l'inventaire range un record `U...` declare a part, et signale une zone U sans [TABLEU]")
def cas3():
    su = ecrire("xxfddu_rec2.dhsd", SURCHARGE_RECORD_U)
    rc, js, txt = lancer(INVENTAIRE, "--path", su, "--format", "json")
    assert rc == 0 and js, (rc, txt)
    assert js["autres_composes"] == ["UtilSel"], js["autres_composes"]
    assert [z["zone"] for z in js["zones_u_sans_tableu"]] == ["UZzz"], js["zones_u_sans_tableu"]
    assert [c["champ"] for c in js["tables_etendues"]["Art"]] == ["speFlagA"], js["tables_etendues"]
    # Deux formes relevees sur une surcharge reelle : la zone n'a pas la casse de la table
    # (`GTZZ` / `UGtZz`) ; et un second [CHAMPR], ignore a la compilation, rendu a part.
    su = ecrire("xxfddu_casse.dhsd", ENTETE + champ("speFlagA", "1,0")
                + "[CHAMPR]\nnom=UGtZz\n[CHAMPL]\nNom=speFlagA,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n"
                + "[CHAMPR]\nnom=UArt\n[CHAMPL]\nNom=speFlagA,5,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n"
                + tableu("GTZZ") + tableu("Art"))
    rc, js, txt = lancer(INVENTAIRE, "--path", su, "--format", "json")
    assert rc == 0 and js["zones"]["GTZZ"] == "UGtZz", (rc, js and js.get("zones"))
    assert [c["champ"] for c in js["tables_etendues"]["GTZZ"]] == ["speFlagA"], js["tables_etendues"]
    assert js["tables_etendues"]["Art"] == [] and js["champr_ignores"] == ["UArt"], js
    rc, js, txt = lancer(INVENTAIRE, "--path", su)
    assert "dans UGtZz" in txt and "Second bloc [CHAMPR]" in txt, txt


@cas("cas 4 -- un dictionnaire de base n'est pas une surcharge ; un fichier qui n'est pas un dictionnaire sort en 2")
def cas4():
    std = ecrire("xxfdd_seul.dhsd", BASE)
    rc, js, txt = lancer(INVENTAIRE, "--path", std, "--format", "json")
    assert rc == 0 and js["est_surcharge"] is False and js["tables_etendues"] == {}, (rc, js)
    assert js["tables_propres"] == ["Art", "Cli", "T143"] and js["zones_u_sans_tableu"] == [], js
    autre = ecrire("zz_pas_un_dico.txt", "ceci n'est pas un dictionnaire\n")
    rc, js, txt = lancer(INVENTAIRE, "--path", autre)
    assert rc == 2 and "[Dictionnaire]" in txt, (rc, txt)
    rc, js, txt = lancer(INVENTAIRE, "--path", os.path.join(TMP, "zz_absent.dhsd"))
    assert rc == 2 and "introuvable" in txt, (rc, txt)


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                fn()
                print("  OK   %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:400])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
