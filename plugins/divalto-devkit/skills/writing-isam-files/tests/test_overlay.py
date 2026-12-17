#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests executables : cibler l'overlay `*u` et non le fichier standard (#228 et #250).

Aucune DLL requise : l'avertissement se decide sur le **nom** du fichier cible.

Le defaut rejoue : une ecriture custom qui vise un fichier livre par Divalto sera
**ecrasee** a la prochaine montee de version. Deux fichiers standard ont un **overlay**
(`a5f` -> `a5fu` pour les zooms, `g3f` -> `g3fu` pour le menu) ; pour tous les autres il
n'y a PAS d'overlay et le partenaire gere son **propre** fichier. Ce sont deux regles
distinctes -- les confondre donnerait un mauvais conseil, d'ou une liste **explicite**
plutot qu'une deduction sur le nom.

Lancer :
    py writing-isam-files/tests/run_all.py
"""
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")

_w = importlib.util.spec_from_file_location("_wi", os.path.join(SCRIPTS, "write_isam.py"))
W = importlib.util.module_from_spec(_w)
_w.loader.exec_module(W)

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


# --------------------------------------------------------------------------

@cas("1. #228 : viser a5f.dhfi ou g3f.dhfi declenche l'avertissement")
def cas1():
    for nom, overlay in (("a5f.dhfi", "a5fu"), ("g3f.dhfi", "g3fu")):
        m = W.avertissement_overlay(os.path.join("C:", "peu", "importe", nom))
        assert m, "aucun avertissement pour %s" % nom
        assert overlay in m, "l'overlay a viser doit etre nomme : %s" % m
        assert "ECRASEE" in m, "la consequence (ecrasement) doit etre dite : %s" % m
    return "le message nomme la cible correcte ET la consequence"


@cas("2. #228 : viser l'overlay lui-meme ne declenche RIEN")
def cas2():
    for nom in ("a5fu.dhfi", "g3fu.dhfi"):
        assert W.avertissement_overlay(nom) is None, (
            "%s est la bonne cible : aucun avertissement ne doit sortir" % nom)
    return "sinon l'avertissement crierait sur le cas correct et serait ignore"


@cas("3. L'overlay ne se DEDUIT pas du nom : les autres fichiers sont muets")
def cas3():
    for nom in ("gtfdmc.dhfi", "a5mf.dhfi", "c3f.dhfi", "xlog.dhfi", "gtfjq.dhfi"):
        assert W.avertissement_overlay(nom) is None, (
            "%s n'a pas d'overlay connu : la regle y est le fichier PROPRE du "
            "partenaire, pas un '*u' invente" % nom)
    return "liste explicite (a5f, g3f), pas de generalisation sur le suffixe"


@cas("4. La detection est insensible a la casse et au chemin")
def cas4():
    for chemin in (r"C:\ERP\Achat-Vente\fichier\G3F.DHFI",
                   "/mnt/erp/achat-vente/fichier/g3f.dhfi",
                   r"..\..\A5F.dhfi"):
        assert W.avertissement_overlay(chemin), "non detecte : %s" % chemin


@cas("5. La liste des fichiers a overlay est courte et explicite")
def cas5():
    assert W.FICHIERS_AVEC_OVERLAY == {"a5f": "a5fu", "g3f": "g3fu"}, (
        "toute addition doit etre justifiee par une confirmation, pas par analogie : %s"
        % W.FICHIERS_AVEC_OVERLAY)
    src = lire(os.path.join(SCRIPTS, "write_isam.py"))
    assert "PAS d'overlay" in src, (
        "le code doit rappeler que les autres fichiers n'ont pas d'overlay")


@cas("6. #250 : la reference du zoom dit d'ecrire dans a5fu, pas a5f")
def cas6():
    t = lire(os.path.join(SKILL, "reference", "a5f-zoom-record.md"))
    assert "a5fu.dhfi`, pas `a5f.dhfi" in t or "a5fu" in t and "Jamais modifie" in t
    assert "arborescence specifique" in t, "l'emplacement de l'overlay doit etre dit"
    assert "union" in t.lower(), "le lien avec l'allocation (union) doit etre fait"
    return "structure de l'enregistrement ET fichier cible, sur la meme page"


@cas("7. Les deux regles distinctes sont documentees, et atteignables du SKILL.md")
def cas7():
    """Le detail vit en `reference/` (progressive disclosure, SKILL.md < 500 lignes),
    mais le SKILL.md doit porter l'essentiel ET le lien."""
    skill = lire(os.path.join(SKILL, "SKILL.md"))
    assert "reference/cible-overlay.md" in skill, "la page de detail doit etre citee"
    assert "overlay" in skill.lower() and "propre" in skill.lower(), (
        "le SKILL.md doit deja opposer overlay et fichier propre du partenaire")
    assert "dry-run" in skill, "l'avertissement en dry-run doit etre annonce des le SKILL.md"

    page = lire(os.path.join(SKILL, "reference", "cible-overlay.md"))
    assert "pas refus" in page.lower(), (
        "la page doit dire que l'ecriture reste possible si elle est intentionnelle")
    assert "arborescence specifique" in page, "l'emplacement de l'overlay doit y figurer"
    return "essentiel + lien dans le SKILL.md, detail dans la page de reference"


@cas("8. #228 : le skill du menu documente l'union g3f + g3fu")
def cas8():
    p = os.path.abspath(os.path.join(SKILL, "..", "allocating-menu-enrno", "SKILL.md"))
    t = lire(p)
    assert "g3fu" in t, "le skill du menu ignorait totalement l'overlay"
    assert "UNION" in t or "union" in t, "le used-set doit etre dit union"
    assert "--g3fu" in t, "l'option doit etre montree"
    assert "Doublons" in t or "doublon" in t.lower(), (
        "les doublons g3f/g3fu sont normaux -- il faut le dire, sinon ils seront pris "
        "pour des collisions")
    return "meme traitement que a5f/a5fu chez son voisin, enfin aligne"


@cas("9. Les exemples du skill visent l'overlay : aucun ne declenche l'avertissement")
def cas9():
    """Les pages montraient des zooms et des choix de menu specifiques ecrits dans `a5f.dhfi` /
    `g3f.dhfi`, les fichiers du standard, que le script lui-meme signale : chaque `Fichier` des
    exemples (SKILL.md, pages, fichiers de donnees livres) passe par `avertissement_overlay`, la
    fonction que lance l'ecriture."""
    import glob
    import re
    sources = ([os.path.join(SKILL, "SKILL.md")] + sorted(glob.glob(os.path.join(SKILL, "reference", "*.md")))
               + sorted(glob.glob(os.path.join(SKILL, "scripts", "data", "*.json"))))
    cibles = [(os.path.basename(p), c) for p in sources
              for c in re.findall(r'"Fichier":\s*"([^"]+)"', lire(p))]
    noms = {n for n, _ in cibles}
    for attendu in ("SKILL.md", "json-formats.md", "a5f-zoom-record.md", "test_xmenuf_insert.json"):
        assert attendu in noms, "exemples de %s non trouves : la lecture ne voit plus rien" % attendu
    signales = [(n, c) for n, c in cibles
                if W.avertissement_overlay(c.replace("\\\\", "/").replace("\\", "/"))]
    assert not signales, "exemple qui vise un fichier du standard : %s" % signales
    # La declaration SQL d'un fichier specifique vit dans le fhsql.dhfi de la base, pas dans le
    # fhsqldivalto.dhfi du runtime (mesure sur trois bases X.13, cf. json-formats.md § 4).
    runtime = [(n, c) for n, c in cibles if "fhsqldivalto" in c.lower()]
    assert not runtime, "exemple qui ecrit dans le fhsqldivalto.dhfi du runtime : %s" % runtime
    jumelle = os.path.join(SKILL, "..", "reading-isam-files", "reference", "json-formats.md")
    if os.path.isfile(jumelle):                     # la page jumelle du skill de lecture, meme exemple
        assert "fhsqldivalto.dhfi\"" not in lire(jumelle), (
            "reading-isam-files/reference/json-formats.md ecrit encore dans le fhsqldivalto.dhfi du runtime")
    # Un multi-choix s'ecrit dans le XXfdmc PROPRE du partenaire, jamais dans un XXfdmc livre :
    # les 16 que livre le pack des sources X.13 (releve du pack, pas livre avec le skill).
    fdmc_standard = {"a5fdmc", "ccfdmc", "cofdmc", "dofdmc", "gafdmc", "gmfdmc", "grfdmc", "gtfdmc",
                     "mofdmc", "ppfdmc", "pvfdmc", "qufdmc", "rcfdmc", "rtfdmc", "spfdmc", "wmfdmc"}
    livres = [(n, c) for n, c in cibles if re.split(r"[\\/]+", c)[-1].lower()[:-5] in fdmc_standard]
    assert not livres, "exemple qui ecrit dans un XXfdmc du standard : %s" % livres
    t = lire(os.path.join(SKILL, "reference", "json-formats.md"))
    assert "a5fu.dhfi" in t and "[cible-overlay.md](cible-overlay.md)" in t, (
        "json-formats.md doit nommer l'overlay et renvoyer a la regle")
    assert os.path.isfile(os.path.join(SKILL, "reference", "cible-overlay.md")), "renvoi mort"
    import json
    evals = json.load(io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8"))["scenarios"]
    attendus = " ".join(" ".join(s["expected_behavior"]) for s in evals)
    assert "chemin vers a5f.dhfi" not in attendus, "une eval attend encore une ecriture dans a5f.dhfi"
    cas1 = next(s for s in evals if s["id"] == "case-1")
    assert any("a5fu.dhfi" in e and "Ne vise pas le a5f.dhfi" in e for e in cas1["expected_behavior"]), (
        "case-1 : la demande « dans a5f.dhfi » doit etre redirigee vers a5fu.dhfi")
    return "%d exemples dans %d fichiers, aucun sur un fichier du standard ; evals redirigees" % (
        len(cibles), len(noms))


# --------------------------------------------------------------------------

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
