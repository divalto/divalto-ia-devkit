#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de la paire surcharge / standard -- #966.

Le skill affirmait qu'une surcharge `OverWrite` est **fusionnee dans l'objet standard** a la
compilation, et qu'on l'efface en recompilant le standard apres elle. Un script entier,
`check_overwrite_order.py`, cherchait cette fusion sur le disque.

Rien de cela n'existe chez un partenaire :

- hors downgrade, il ne recompile pas le standard, livre compile par Divalto ;
- il n'y a **aucune** fusion de sources ni de binaires : le runtime charge les deux objets et
  les appelle dans le bon ordre, **en memoire**.

Mesure du 2026-09-28 sur un projet de surcharge reel : apres un `buildall` complet, l'objet
standard garde sa date de livraison ; seul l'objet de surcharge est reecrit, dans son propre
repertoire. Le script rendait alors soit `pairs_found: 0` -- un vert qui n'avait rien vu --,
soit 1 841 procedures « perdues » sur une surcharge saine.

**Ce que ces cas gardent, et ce qu'ils refusent :**

- que l'affirmation d'une fusion sur disque **revienne** (cas 1) -- sous ses formes
  affirmatives, pas sous le mot « fusion », que la correction emploie elle-meme en la niant ;
- que le script, ou un renvoi vers lui, **reapparaisse** (cas 2) ;
- que la page cesse de dire **ce qui reste vrai** : deux sources, deux objets, un lien declare
  des deux cotes, une paire a l'execution (cas 3). C'est la moitie qu'on ne doit pas perdre en
  retirant l'autre ;
- qu'un scenario d'evaluation **prescrive a nouveau** la fusion (cas 5).

Toute recherche se fait sur le texte **debarrasse des accents graves** : la page ecrit
« Pour une source `.dhsp` », qu'un motif litteral « pour une source .dhsp » ne voit pas. Et
les enonces se cherchent **dans leur section**, jamais dans la page entiere : un mot present
ailleurs satisfait un `in` sur tout le fichier sans rien prouver.

**La limite de ces cas, mesuree** : ce sont des gardes LITTERALES. Une fusion reaffirmee en
d'autres mots, ou l'ancien ordre de compilation reformule, les traversent (mesure : trois
mutations de ce type survivent). Elles empechent le retour des phrases retirees ; elles ne
remplacent pas la relecture.

Lancer :
    py migrating-erp-downgrade/tests/test_paire_surcharge.py
"""
import io
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PLUGIN = os.path.dirname(os.path.dirname(SKILL))
SKILL_MD = os.path.join(SKILL, "SKILL.md")
ORDRE = os.path.join(SKILL, "reference", "migration-build-order.md")
MONTEE = os.path.join(SKILL, "reference", "montee-version-surcharge.md")
EVALS = os.path.join(SKILL, "evals.json")
CATALOG_JSON = os.path.join(PLUGIN, "skills", "discovering-skills", "reference",
                            "catalog.json")
CATALOG_MD = os.path.join(PLUGIN, "instructions", "CATALOG.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def nu(t):
    """Le texte sans accents graves NI accents de lettres, en minuscules.

    Les accents de lettres se retirent aussi : les pages livrees sont accentuees (70 sur 266
    en portent), et « fusionne ses procedures » ne voyait pas « fusionne ses procédures ».
    Une affirmation retiree revenait donc simplement en l'ecrivant correctement (mesure).
    """
    plat = unicodedata.normalize("NFD", t.replace(chr(96), ""))
    return "".join(c for c in plat if unicodedata.category(c) != "Mn").lower()


def section(t, titre):
    """Le corps de la section `## <titre...>`, jusqu'a la section suivante de meme niveau."""
    m = re.search(r"(?m)^## " + re.escape(titre) + r".*$", t)
    assert m, "section introuvable : ## %s" % titre
    suite = re.search(r"(?m)^## ", t[m.end():])
    return t[m.end(): m.end() + suite.start()] if suite else t[m.end():]


# Les formes AFFIRMATIVES de la fusion sur disque. Le mot « fusion » seul n'y est pas : la
# correction l'emploie en le niant (« il n'y a aucune fusion sur disque »). Ces formes-ci ne
# servent qu'a la fusion : elles se cherchent dans TOUT le plugin -- l'affirmation a vecu
# dans d'autres skills que celui-ci, et une mutation qui la reposait dans
# compiling-diva-projects passait.
AFFIRMATIONS_FUSION = (
    "fusionne ses procedures",
    "procedures sont fusionnees",
    "fusionnees dans",
    "efface la fusion",
    "efface la surcharge",
    "efface les procedures",
    "bases standard d'abord",
    "recompiler le standard <base> apres",
)
# Trop generique pour le plugin entier (mesure : une page de compiling-diva-projects dit
# legitimement qu'un projet standard « recompile le standard ») : cherchee dans les pages
# de ce skill seulement. « Regle d'or » n'est plus cherchee du tout : le plugin l'emploie
# six fois pour d'autres regles, vraies, et l'interdire refusait une phrase juste.
AFFIRMATIONS_SKILL = AFFIRMATIONS_FUSION + ("recompile le standard",)


def pages_du_plugin():
    """Les pages livrees (.md, .json) de tout le plugin, hors repertoires de tests."""
    for dossier, sous, noms in os.walk(PLUGIN):
        sous[:] = [d for d in sous if d not in ("tests", "__pycache__")]
        for n in noms:
            if n.endswith((".md", ".json")):
                yield os.path.join(dossier, n)


@cas("1. Aucune page n'affirme plus la fusion sur disque -- ni ici, ni ailleurs dans le plugin")
def cas1():
    trouve = []
    for p in (SKILL_MD, ORDRE, MONTEE):
        t = nu(lire(p))
        for a in AFFIRMATIONS_SKILL:
            if a in t:
                trouve.append("%s : « %s »" % (os.path.basename(p), a))
    n = 0
    for p in pages_du_plugin():
        n += 1
        t = nu(io.open(p, encoding="utf-8", errors="replace").read())
        for a in AFFIRMATIONS_FUSION:
            if a in t:
                trouve.append("%s : « %s »" % (os.path.relpath(p, PLUGIN), a))
    assert not trouve, "l'affirmation d'une fusion sur disque est revenue : %s" % trouve
    return "%d formes dans les 3 pages du skill, %d dans %d pages du plugin : aucune" % (
        len(AFFIRMATIONS_SKILL), len(AFFIRMATIONS_FUSION), n)


# Ce que les descriptions disaient de la verification retiree. Le nom du script n'etait pas
# la seule trace : cinq lignes de catalogue et une page d'un autre skill la decrivaient
# encore, et le cas, qui ne cherchait que le NOM, restait vert.
DESCRIPTIONS_PERIMEES = (
    "verificateur overwrite",
    "integrite des surcharges",
    "piege overwrite",
    "verification post-migration",
)


@cas("2. Le script et tout renvoi vers lui ont disparu -- nom et description")
def cas2():
    assert not os.path.exists(os.path.join(SKILL, "scripts", "check_overwrite_order.py")), \
        "le script est revenu : il cherche sur le disque une fusion qui n'existe qu'en memoire"
    reste = [os.path.relpath(p, PLUGIN) for p in
             (SKILL_MD, ORDRE, MONTEE, EVALS, CATALOG_JSON, CATALOG_MD)
             if "check_overwrite_order" in lire(p)]
    assert not reste, "un renvoi vers le script supprime subsiste : %s" % reste
    e = json.loads(lire(CATALOG_JSON))["skills"]["migrating-erp-downgrade"]
    # Le skill a de nouveau un script (le controle de fin de migration) : on exige que
    # l'ANCIEN n'y soit plus, pas une liste vide.
    assert "check_overwrite_order.py" not in e["scripts"], \
        "le catalogue declare encore le script supprime : %s" % e["scripts"]
    perimees = []
    for p in pages_du_plugin():
        t = nu(io.open(p, encoding="utf-8", errors="replace").read())
        perimees += ["%s : « %s »" % (os.path.relpath(p, PLUGIN), d)
                     for d in DESCRIPTIONS_PERIMEES if d in t]
    assert not perimees, ("une description de la verification retiree subsiste : %s"
                          % perimees)
    return "script absent, 0 renvoi, 0 description perimee dans le plugin"


@cas("3. La paire est dite en entier, dans sa section -- SKILL.md et page de reference")
def cas3():
    # Chacun des sept elements, et SEULEMENT dans la section : un mot pris ailleurs dans
    # la page ne prouve pas que la paire est expliquee.
    REQUIS = ("deux sources", "deux objets", "overwrite <base>.dhop",
              "overwrittenby", "en memoire", "repobjet", "repobjetsurcharge")
    for p in (SKILL_MD, ORDRE):
        corps = nu(section(lire(p), "Sources `.dhsp`"))
        manque = [r for r in REQUIS if r not in corps]
        assert not manque, ("%s : la section de la paire ne dit plus %s -- c'est la moitie "
                            "vraie qu'on ne doit pas perdre" % (os.path.basename(p), manque))
    return "7 elements presents dans la section, sur les 2 pages"


@cas("4. Hors downgrade, le partenaire ne recompile pas le standard -- dans la section de la paire")
def cas4():
    corps = nu(section(lire(SKILL_MD), "Sources `.dhsp`"))
    assert "hors downgrade, le partenaire ne recompile pas le standard" in corps, \
        "la raison pour laquelle aucune fusion n'est possible a disparu de la section"
    assert "livre compile par divalto" in corps, "l'origine du standard n'est plus dite"
    return "enonce present et situe"


@cas("5. L'evaluation fait CORRIGER la premisse, elle ne la prescrit plus")
def cas5():
    ev = json.loads(lire(EVALS))
    cible = [s for s in ev if "fusionnee" in s.get("query", "").lower()]
    assert len(cible) == 1, "le scenario qui pose la premisse fausse a disparu ou s'est dedouble"
    attendu = [nu(x) for x in cible[0]["expected_behavior"]]
    assert any("aucune fusion" in a and "corrige" in a for a in attendu), \
        "le scenario ne demande plus de CORRIGER la premisse"
    # Toute mention d'une recherche dans l'objet standard doit etre une INTERDICTION.
    for a in attendu:
        if "objet standard" in a and ("cherche" in a or "procedures" in a):
            assert a.startswith("ne propose pas"), \
                "un attendu prescrit a nouveau de chercher dans l'objet standard : %s" % a
    for s in ev:
        blob = nu(json.dumps(s, ensure_ascii=False))
        assert "check_overwrite_order" not in blob, "un scenario prescrit le script supprime"
    return "1 scenario de correction, aucune prescription de la fusion"


@cas("7. La section se restreint aux .dhsp et nomme l'exception des masques")
def cas7():
    # Sans restriction, « deux sources, deux objets, rien sur le disque » est FAUX pour un
    # masque : sa surcharge est un seul fichier portant standard et specifique, avec une
    # copie _base. La restriction doit tenir dans les deux pages qui portent la section.
    for p in (SKILL_MD, ORDRE):
        corps = nu(section(lire(p), "Sources `.dhsp`"))
        assert "pour une source .dhsp" in corps, \
            "%s : la section ne dit plus qu'elle ne vaut que pour les .dhsp" % os.path.basename(p)
        for requis in ("masques ecran et impression", "autre mecanique", "_base",
                       "manipulating-dhsf-screens"):
            assert requis in corps, ("%s : l'exception des masques a perdu « %s »"
                                     % (os.path.basename(p), requis))
    return "restriction et exception presentes dans les 2 pages"


@cas("6. La mesure qui fonde la correction est dans les DEUX pages qui portent la paire")
def cas6():
    # SKILL.md seul ne suffisait pas : retirer la mesure de la page de reference passait.
    for p in (SKILL_MD, ORDRE):
        corps = nu(section(lire(p), "Sources `.dhsp`"))
        assert "garde sa date de livraison" in corps, \
            ("%s : la mesure a disparu -- la correction redevient une affirmation sur "
             "parole" % os.path.basename(p))
    return "la date de l'objet standard apres buildall est citee dans les 2 pages"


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
    print()
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - %s" % t)
        sys.exit(1)
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))


if __name__ == "__main__":
    main()
