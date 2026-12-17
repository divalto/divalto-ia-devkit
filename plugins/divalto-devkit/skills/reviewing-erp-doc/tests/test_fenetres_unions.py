#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E3 sur une table a fenetre `TableInsere=` et a `[UNION]`.

Le [CHAMPS] d'une table du standard porte deux constructions qui ne sont pas des lignes
`Nom=` : la fenetre `TableInsere=<table>,<position>,<longueur>,...`, qui insere les champs
d'une autre table, et l'union `[UNION]` / `TailleUnion=` / membres / `[/UNION]`, dont les
membres sont a positions relatives. Mesure sur les 27 dictionnaires du standard X.13
(3 411 tables) : 635 fenetres dans 634 tables, 10 unions dans 5 tables.

Le relecteur ne lisait que les lignes `Nom=` : les champs d'une fenetre n'entraient pas
dans la liste de reference, et E3 ne pouvait pas signaler leur omission. Sur `TmpBf` a
`TmpBl`, tables a fenetre presentes en base, les noms communs avec les colonnes SQL
passent de 36 a 339 une fois les fenetres developpees.

Le dictionnaire de la suite est construit a la main, a l'image du standard : une fenetre
dont la cible est ecrite dans une autre casse (248 des 635), une fenetre dans la table
inseree (15 au standard), une union, une fenetre sans table et une fenetre qui reboucle
(aucune au standard), et une table sans [CHAMPS] (3 au standard) suivie d'une table qui
en a un : le relecteur lui pretait les champs de la suivante.

Lancer :
    py reviewing-erp-doc/tests/test_fenetres_unions.py

Exit 0 = tous les verdicts attendus ; exit 1 = au moins un ecart.
"""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
DETECTEUR = os.path.join(SCRIPTS, "detect_omissions.py")

DICTIONNAIRE = [
    "[TABLE]",
    "Nom=FEN,Table a fenetres,1",
    "Taille=300,300",
    "[CHAMPS]",
    "TableInsere=mbase,1,100,0,1",
    "Nom=Propre,101,2,N,0,0,N,1",
    "[UNION]",
    "TailleUnion=111,20,N,1",
    "Nom=MembreA,1,2,N,0,0,N,1",
    "Nom=MembreB,1,2,N,0,0,N,1",
    "[/UNION]",
    "TableInsere=Absente,131,50,0,1",
    "Nom=FinFen,181,2,N,0,0,N,1",
    "[/CHAMPS]",
    "[TABLE]",
    "Nom=MBase,Table inseree,1",
    "Taille=100,100",
    "[CHAMPS]",
    "Nom=BaseCode,1,2,N,0,0,N,1",
    "TableInsere=MNiveau2,21,30,0,1",
    "Nom=BaseLib,51,2,N,0,0,N,1",
    "Nom=UMBase,90,2,N,0,0,N,1",
    "[/CHAMPS]",
    "[TABLE]",
    "Nom=MNiveau2,Table inseree dans la table inseree,1",
    "Taille=30,30",
    "[CHAMPS]",
    "Nom=Niv2Code,1,2,N,0,0,N,1",
    "[/CHAMPS]",
    "[TABLE]",
    "Nom=SansChamps,Table sans liste de champs,1",
    "Taille=10,10",
    "Pack=0,0",
    "[TABLE]",
    "Nom=Suivante,Table qui suit,1",
    "Taille=10,10",
    "[CHAMPS]",
    "Nom=PasAMoi,1,2,N,0,0,N,1",
    "[/CHAMPS]",
    "[TABLE]",
    "Nom=Boucle,Table qui s'insere elle-meme,1",
    "Taille=20,20",
    "[CHAMPS]",
    "TableInsere=boucle,1,10,0,1",
    "Nom=BoucleCode,11,2,N,0,0,N,1",
    "[/CHAMPS]",
]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def entite(code, table, champs):
    return {"code": code, "a_verifier": [],
            "structures": {"fields": [{"name": c} for c in champs], "indexes": [],
                           "audit_fields": [], "primary_table": table,
                           "dictionary_source": "Gttfen.dhsd"}}


ENTITES = [
    # FinFen, champ propre a la table, est omis expres : c'est le temoin, signale avant comme apres.
    entite("FEN", "FEN", ["Propre", "MembreA", "MembreB"]),
    entite("SCH", "SansChamps", []),
    entite("BCL", "Boucle", ["BoucleCode"]),
]


def preparer():
    d = tempfile.mkdtemp(prefix="e3_fen_")
    erp = os.path.join(d, "erp")
    os.makedirs(erp)
    with open(os.path.join(erp, "Gttfen.dhsd"), "wb") as f:
        f.write(("\r\n".join(DICTIONNAIRE) + "\r\n").encode("iso-8859-1"))
    ir = os.path.join(d, "ir.json")
    with open(ir, "w", encoding="utf-8") as f:
        json.dump({"entities": ENTITES}, f)
    return d, erp, ir


def lancer_e3():
    d, erp, ir = preparer()
    out = os.path.join(d, "e3.json")
    r = subprocess.run([sys.executable, DETECTEUR, "--ir", ir, "--erp-root", erp, "--out", out],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, "E3 sort en %d : %s" % (r.returncode, (r.stderr or "")[:200])
    with open(out, encoding="utf-8") as f:
        return json.load(f)["items"]


def items(entity, severite):
    return {i["title"]: i for i in lancer_e3() if i["entity"] == entity and i["severity"] == severite}


def parseur():
    spec = importlib.util.spec_from_file_location("_dhsd_parser", os.path.join(SCRIPTS, "_dhsd_parser.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _, erp, _ = preparer()
    return m, os.path.join(erp, "Gttfen.dhsd")


# ======================================================================================
@cas("1. les champs d'une fenetre sont confrontes au livrable")
def cas1():
    # La fenetre ecrit `mbase`, la table s'appelle `MBase` : la casse ne compte pas.
    # Niv2Code vient de la fenetre de la table inseree. FinFen est le temoin. UMBase, zone U
    # de la table inseree, n'est pas une colonne de la base : jamais signalee.
    obtenus = set(items("FEN", "erreur"))
    attendus = {"Champ BaseCode absent du livrable", "Champ BaseLib absent du livrable",
                "Champ Niv2Code absent du livrable", "Champ FinFen absent du livrable"}
    assert obtenus == attendus, "manquants %s, en trop %s" % (
        sorted(attendus - obtenus), sorted(obtenus - attendus))
    return "BaseCode, BaseLib, Niv2Code et le temoin FinFen"


@cas("2. l'extrait source d'un champ de fenetre cite le chemin des fenetres")
def cas2():
    # Invariant « pas d'invention » : `[CHAMPS] Nom=Niv2Code` n'est pas une ligne de FEN.
    e = items("FEN", "erreur")
    attendus = {
        "Champ Niv2Code absent du livrable":
            "TableInsere=mbase -> TableInsere=MNiveau2 -> [CHAMPS] Nom=Niv2Code...",
        "Champ BaseCode absent du livrable": "TableInsere=mbase -> [CHAMPS] Nom=BaseCode...",
        "Champ FinFen absent du livrable": "[CHAMPS] Nom=FinFen...",
    }
    for titre, extrait in attendus.items():
        assert titre in e, "%s absent" % titre
        assert e[titre]["excerpt_source"] == extrait, "%s : %r" % (titre, e[titre]["excerpt_source"])
    return "chaine des fenetres dans excerpt_source"


@cas("3. une fenetre que le dictionnaire ne resout pas est dite, pas devinee")
def cas3():
    fen = items("FEN", "info")
    assert set(fen) == {"Fenetre TableInsere=Absente non resolue"}, sorted(fen)
    bcl = items("BCL", "info")
    assert set(bcl) == {"Fenetre TableInsere=boucle non resolue"}, sorted(bcl)
    assert "reboucle" in bcl["Fenetre TableInsere=boucle non resolue"]["challenge"], bcl
    assert items("BCL", "erreur") == {}, sorted(items("BCL", "erreur"))
    return "table absente et boucle en info, sans erreur inventee"


@cas("4. les membres d'une union restent des champs, a leur position absolue")
def cas4():
    # Les membres sont declares par le livrable : aucune erreur, avant comme apres. Leur
    # position etait la position RELATIVE (1) ; elle vaut debut de l'union + 1 - 1.
    assert not any("Membre" in t for t in items("FEN", "erreur")), sorted(items("FEN", "erreur"))
    m, chemin = parseur()
    champs = {c["name"]: c for c in m.parse_dhsd_file(pathlib.Path(chemin), "FEN")["fields"]}
    for nom in ("MembreA", "MembreB"):
        assert champs[nom].get("position") == 111, "%s : %r" % (nom, champs[nom])
        assert champs[nom].get("dans_union") is True, "%s : %r" % (nom, champs[nom])
    assert champs["Niv2Code"].get("position") == 21, champs["Niv2Code"]
    assert champs["Propre"].get("position") == 101 and not champs["Propre"].get("dans_union"), \
        champs["Propre"]
    return "MembreA et MembreB en 111, Niv2Code en 21"


@cas("5. une table sans [CHAMPS] ne prend pas les champs de la suivante")
def cas5():
    e = items("SCH", "erreur")
    assert e == {}, "champs pretes par la table suivante : %s" % sorted(e)
    return "aucun champ pour SansChamps"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("=" * 92)
    print("reviewing-erp-doc -- E3 sur fenetres et unions, %d cas" % len(CAS))
    print("=" * 92)
    ok = 0
    for titre, fn in CAS:
        try:
            detail = fn()
            print("  OK    %-62s %s" % (titre[:62], detail))
            ok += 1
        except AssertionError as e:
            print("  ECHEC %-62s %s" % (titre[:62], str(e)[:180]))
        except Exception as e:
            print("  ERREUR %-61s %s: %s" % (titre[:61], type(e).__name__, str(e)[:150]))
    print("\n  %d/%d" % (ok, len(CAS)))
    sys.exit(0 if ok == len(CAS) else 1)


if __name__ == "__main__":
    main()
