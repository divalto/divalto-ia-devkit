#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E3 sur un livrable aux noms SQL, et les index lus dans [INDEXL].

Deux defauts, chacun rendait E3 muet ou faux sur un vrai livrable :

- **La casse.** `documenting-erp` ecrit `schema.primary_table` (« nom table SQL », son
  `schemas/entity.yaml`) et prend `technical.fields` et `technical.indexes` dans
  l'export du schema SQL : `TMPBF`, `NOTEOLD`, `INDEX_A`. Le dictionnaire ecrit `TmpBf`,
  `NoteOld`, `Index_A`. Mesure sur le standard X.13 : 982 des 1 247 tables du
  dictionnaire presentes en base ne s'ecrivent pas en majuscules. E3 comparait en casse
  exacte : la table n'etait pas trouvee, la liste de reference etait vide, E3 restait vert.
- **Les index.** Un [INDEX] ne nomme pas sa table : le lien est la table [INDEXL]
  (`Nom=<fichier>,<table>,<index>,0`). Le lecteur prenait le premier [INDEX] du fichier
  apres la table, et les lignes `Nom=` de son [CHAMPS] comme des index. Mesure sur
  `a5dd.dhsd`, table `Calendrier` : il rendait `Index_A_M4`, `Ce`, `ZoomNum`.

Le dictionnaire de la suite a la forme du standard : un [INDEX] d'une autre table vient
en premier, puis [INDEXL]. Le livrable est l'IR que `ingest_deliverable.py` tire d'un
YAML de `extract_entity.py` : noms SQL en majuscules, `audit_fields` rempli.

Lancer :
    py reviewing-erp-doc/tests/test_index_et_casse.py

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
    "[CHAMP]",
    "Nom=FullPiNo,Piece avec son prefixe,1",
    "Nature=20",
    "Flags=n,1,n,o,n,n,n,n,n",
    "[CHAMP]",
    "Nom=Dim,Dimensions,1",
    "Nature=8,3*3",
    "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMP]",
    "Nom=CoeMtTb,Tableau des coefficients,1",
    "Nature=17,8*2",
    "Flags=n,1,o,o,n,n,n,n,n",
    "[CHAMP]",
    "Nom=ExoDDt,Date debut d'exercice,1",
    "Nature=D8",
    "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMP]",
    "Nom=Banque,Coordonnees bancaires,1",
    "Nature=30",
    "Flags=n,1,o,o,n,n,n,n,n",
    "[CHAMP]",
    "Nom=PlanTb,Plannings,1",
    "Nature=24*2",
    "Flags=n,1,o,o,n,n,n,n,n",
    "[CHAMP]",
    "Nom=Plan,Planning,1",
    "Nature=8*3",
    "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMP]",
    "Nom=AxeTb,Axes,1",
    "Nature=10*2*2",
    "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMPR]",
    "nom=PlanTb",
    "[CHAMPL]",
    "Nom=Plan,1,0,0,N,3",
    "[/CHAMPL]",
    "nom=FullPiNo",
    "[CHAMPL]",
    "Nom=PrefPiNo,1,0,0,N,3",
    "Nom=PiNo,11,0,0,N,3",
    "[/CHAMPL]",
    "nom=CoeMtTb",
    "[CHAMPL]",
    "Nom=CoeMt,1,0,0,N,3",
    "[/CHAMPL]",
    "nom=ExoDDt",
    "[CHAMPL]",
    "Nom=ExoDDtA,1,0,0,N,3",
    "Nom=ExoDDtM,5,0,0,N,3",
    "[/CHAMPL]",
    "nom=Banque",
    "[CHAMPL]",
    "[UNION]",
    "TailleUnion=1,30,N,3",
    "Nom=Rib,1,0,0,N,3",
    "Nom=Bban,1,0,0,N,3",
    "[/UNION]",
    "[/CHAMPL]",
    "[/CHAMPR]",
    "[TABLE]",
    "Nom=Autre,Autre table du fichier,1",
    "Taille=20,20",
    "[CHAMPS]",
    "Nom=AutreCode,1,2,N,0,0,N,1",
    "[/CHAMPS]",
    "[TABLE]",
    "Nom=TmpZz,Table d'essai,1",
    "Taille=100,100",
    "CE=Ce1,1",
    "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,1",
    "Nom=CE3,2,2,N,0,0,N,1",
    "Nom=Dos,3,2,N,0,0,N,1",
    "Nom=NoteOld,11,2,N,0,0,N,1",
    "Nom=PrioCod,31,2,N,0,0,N,1",
    "Nom=FullPiNo,51,2,N,0,0,N,1",
    "Nom=Dim,71,2,N,0,0,N,1",
    "Nom=CoeMtTb,95,2,N,0,0,N,1",
    "Nom=ExoDDt,129,2,N,0,0,N,1",
    "Nom=Banque,137,2,N,0,0,N,1",
    "Nom=Process,167,2,N,0,0,N,1",
    "Nom=PlanTb,177,2,N,0,0,N,1",
    "Nom=AxeTb,225,2,N,0,0,N,1",
    "[UNION]",
    "TailleUnion=265,20,N,1",
    "Nom=Categorie,1,2,N,0,0,N,1",
    "Nom=ContratTyp,1,2,N,0,0,N,1",
    "[/UNION]",
    "Nom=Filler,285,2,N,0,10,N,1",
    "Nom=UTmpZz,295,2,N,0,0,N,1",
    "[/CHAMPS]",
    "[BASE]",
    "Nom=GtfZz,Fichier d'essai,1",
    "Fichier=I,0,GTFZZ.dhfi",
    "[TABLES]",
    "Nom=Autre,0",
    "Nom=TmpZz,0",
    "[/TABLES]",
    "[INDEX]",
    "Nom=Index_X,Par code de l'autre table,1",
    "[CHAMPS]",
    "Nom=AutreCode,1,0,",
    "[/CHAMPS]",
    "[/INDEX]",
    "[INDEX]",
    "Nom=Index_A,Par note,1",
    "[CHAMPS]",
    "Nom=NoteOld,1,0,",
    "[/CHAMPS]",
    "[/INDEX]",
    "[INDEX]",
    "Nom=Index_B,Par priorite,1",
    "[CHAMPS]",
    "Nom=PrioCod,1,0,",
    "[/CHAMPS]",
    "[/INDEX]",
    "[INDEXL]",
    "Nom=GtfZz,Autre,Index_X,0",
    "Nom=GtfZz,TmpZz,Index_A,0",
    "Nom=GtfZz,TmpZz,Index_B,0",
    "[/INDEXL]",
]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def entite(code, table, champs, index, audit):
    """Forme de `extract_structures` (ingest_deliverable.py) sur un YAML d'extract_entity.py."""
    return {"code": code, "a_verifier": [],
            "structures": {"fields": [{"name": c, "nature": "?", "zoom": ""} for c in champs],
                           "indexes": index, "audit_fields": audit, "primary_key": [],
                           "primary_table": table, "dictionary_source": "gtfzz.dhsd",
                           "relations": []}}


# Colonnes que la base donne aux regroupements et tableaux de TmpZz (regle mesuree au
# standard X.13 : regroupement eclate si le 4e indicateur de Flags= vaut o, un tableau donne
# une colonne par element, une union de regroupement ne garde que son premier membre).
# PlanTb (tableau de 2, eclate) porte un membre lui-meme tableau de 3 : suffixe externe puis
# interne (`Plan_00010001`...). AxeTb est un tableau a deux dimensions. De l'union de table,
# la base ne garde ici que Categorie, comme `PPtCatDet` au standard.
ECLATEES = ["PrefPiNo", "PiNo", "Dim_0001", "Dim_0002", "Dim_0003", "CoeMt_0001", "CoeMt_0002",
            "ExoDDt", "Rib", "Process",
            "Plan_00010001", "Plan_00010002", "Plan_00010003",
            "Plan_00020001", "Plan_00020002", "Plan_00020003",
            "AxeTb_00010001", "AxeTb_00010002", "AxeTb_00020001", "AxeTb_00020002", "Categorie"]
# Livrable aux noms SQL : PRIOCOD et INDEX_B omis expres, CE3 resume par audit_fields.
SQL = entite("TMPZZ", "TMPZZ", ["CE1", "DOS", "NOTEOLD"] + [c.upper() for c in ECLATEES],
             ["INDEX_A"], ["CE1", "DOS"])
# Meme table, noms Divalto : isole le lecteur d'index de la question de casse.
DIVALTO = entite("ZZD", "TmpZz", ["Ce1", "CE3", "Dos", "NoteOld", "PrioCod", "FullPiNo", "Dim",
                                  "CoeMtTb", "ExoDDt", "Banque", "Process", "PlanTb", "AxeTb"],
                 ["Index_A"], [])
# Table trouvee meme en casse exacte, champs sous leurs noms de colonne : ce que la base
# rend, sans le Filler ni la zone U<table>, qu'elle n'a jamais.
COLONNES = entite("ZZC", "TmpZz", ["Ce1", "CE3", "Dos", "NoteOld", "PrioCod"] + ECLATEES,
                  ["Index_A", "Index_B"], [])


def lancer_e3(entites):
    d = tempfile.mkdtemp(prefix="e3_casse_")
    erp = os.path.join(d, "erp")
    os.makedirs(erp)
    with open(os.path.join(erp, "gtfzz.dhsd"), "wb") as f:
        f.write(("\r\n".join(DICTIONNAIRE) + "\r\n").encode("iso-8859-1"))
    ir = os.path.join(d, "ir.json")
    with open(ir, "w", encoding="utf-8") as f:
        json.dump({"entities": entites}, f)
    out = os.path.join(d, "e3.json")
    r = subprocess.run([sys.executable, DETECTEUR, "--ir", ir, "--erp-root", erp, "--out", out],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, "E3 sort en %d : %s" % (r.returncode, (r.stderr or "")[:200])
    with open(out, encoding="utf-8") as f:
        return json.load(f)["items"]


def erreurs(entite_ir):
    return {i["title"]: i for i in lancer_e3([entite_ir]) if i["severity"] == "erreur"}


# ======================================================================================
@cas("1. livrable aux noms SQL : la table est trouvee, les omissions sortent")
def cas1():
    obtenus = set(erreurs(SQL))
    attendus = {"Champ PrioCod absent du livrable", "Index Index_B absent du livrable"}
    assert obtenus == attendus, "manquants %s, en trop %s" % (
        sorted(attendus - obtenus), sorted(obtenus - attendus))
    return "PrioCod et Index_B, rien d'autre"


@cas("2. NOTEOLD, UTMPZZ et INDEX_A valent NoteOld, UTmpZz et Index_A")
def cas2():
    # Temoin du cas 1 en sens inverse : la casse ne doit pas fabriquer d'omission.
    e = erreurs(SQL)
    for nom in ("NoteOld", "UTmpZz", "Ce1", "Dos"):
        assert "Champ %s absent du livrable" % nom not in e, sorted(e)
    assert "Index Index_A absent du livrable" not in e, sorted(e)
    return "aucune fausse omission par la casse"


@cas("3. un champ d'audit ecrit en majuscules au dictionnaire est resume par audit_fields")
def cas3():
    # Au standard, `mCalenJour` declare `CE1`..`CE5` en majuscules.
    assert "Champ CE3 absent du livrable" not in erreurs(SQL), sorted(erreurs(SQL))
    return "CE3 couvert par audit_fields"


@cas("4. les index de la table sont ceux de [INDEXL], pas le premier [INDEX] venu")
def cas4():
    e = erreurs(DIVALTO)
    assert set(e) == {"Index Index_B absent du livrable"}, sorted(e)
    assert e["Index Index_B absent du livrable"]["excerpt_source"] == \
        "[INDEXL] Nom=GtfZz,TmpZz,Index_B...", e["Index Index_B absent du livrable"]["excerpt_source"]
    return "Index_B seul, cite dans [INDEXL]"


@cas("5. le lecteur d'index rend les index de la table, dans l'ordre de [INDEXL]")
def cas5():
    spec = importlib.util.spec_from_file_location("_dhsd_parser", os.path.join(SCRIPTS, "_dhsd_parser.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    texte = "\r\n".join(DICTIONNAIRE) + "\r\n"
    noms = [i["name"] for i in m.parse_dhsd_indexes(texte, "TMPZZ")]
    assert noms == ["Index_A", "Index_B"], noms
    assert [i["name"] for i in m.parse_dhsd_indexes(texte, "Autre")] == ["Index_X"]
    return "TmpZz : Index_A, Index_B ; Autre : Index_X"


@cas("6. un livrable aux colonnes de la base ne recoit aucune fausse omission")
def cas6():
    # FullPiNo, Dim, CoeMtTb et Banque ne sont pas des colonnes ; Filler et UTmpZz non plus.
    e = erreurs(COLONNES)
    assert e == {}, sorted(e)
    return "regroupements, tableaux, Filler et zone U couverts"


@cas("7. retirer une colonne d'un regroupement ou d'un tableau leve une omission")
def cas7():
    retire = dict(COLONNES, structures=dict(COLONNES["structures"], fields=[
        f for f in COLONNES["structures"]["fields"]
        if f["name"] not in ("PiNo", "Dim_0002", "Rib", "ExoDDt", "Plan_00020003",
                             "AxeTb_00020001", "Categorie")]))
    obtenus = set(erreurs(retire))
    # ExoDDt est un regroupement que la base n'eclate pas (4e indicateur a n) : c'est lui
    # qui manque, pas ExoDDtA ni ExoDDtM. Categorie, membre d'union de table, n'est pas
    # confronte (cf. Limites de cross-check-strategy.md).
    attendus = {"Champ PiNo absent du livrable", "Champ Dim_0002 absent du livrable",
                "Champ Rib absent du livrable", "Champ ExoDDt absent du livrable",
                "Champ Plan_00020003 absent du livrable", "Champ AxeTb_00020001 absent du livrable"}
    assert obtenus == attendus, "manquants %s, en trop %s" % (
        sorted(attendus - obtenus), sorted(obtenus - attendus))
    return "PiNo, Dim_0002, Rib, ExoDDt, Plan_00020003, AxeTb_00020001"


@cas("8. une omission n'est justifiee que par le nom en mot entier")
def cas8():
    # extract_entity.py ecrit d'office « Enrichir section business (role, criticality,
    # processes, ...) » : `processes` ne cite pas le champ `Process`.
    ent = dict(COLONNES, a_verifier=["Enrichir section business (role, criticality, processes)"],
               structures=dict(COLONNES["structures"], fields=[
                   f for f in COLONNES["structures"]["fields"] if f["name"] != "Process"]))
    assert set(erreurs(ent)) == {"Champ Process absent du livrable"}, sorted(erreurs(ent))
    ent["a_verifier"] = ["Process a confirmer"]
    assert erreurs(ent) == {}, sorted(erreurs(ent))
    return "processes ne justifie pas Process ; « Process a confirmer » oui"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("=" * 92)
    print("reviewing-erp-doc -- E3 sur noms SQL et index [INDEXL], %d cas" % len(CAS))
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
