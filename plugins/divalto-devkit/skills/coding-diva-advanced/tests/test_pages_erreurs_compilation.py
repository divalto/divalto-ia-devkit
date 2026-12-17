#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ce que les pages de ce skill disent des erreurs de compilation que le catalogue de
`compiling-diva-projects` documente -- chaque affirmation lue dans le bloc qui la porte.

- Defaut ancien (#551) : `recordsql-advanced.md` donnait en exemple `1 RecordSql ...`, une
  declaration a numero de niveau que le standard X.13 n'ecrit jamais (0 sur 8 472 declarations).
- Defaut ancien (#922) : `overwrite-pattern.md`, section « Constantes », attribuait ce qu'une
  surcharge peut lire aux `Include` de son `.dhps` ; la documentation Divalto dit que ce dossier
  « est automatiquement garni par la construction du sous-projet ». La constante vient d'un
  `Include` du source.
- Regle (#594) : une structure publique portee par un module ne s'emploie pas
  telle quelle -- le programme la redefinit ; l'objet du module en porte la definition. La table
  « Visibilite et partage inter-module » disait « la structure n'est pas exportee ». Mesure par
  compilation (un fichier par build) : definie avant la ligne `Module` d'un module qui la porte, la
  structure donne l'Erreur 93 ; apres, plus d'erreur. La ligne prescrit cet ordre. Et
  un enregistrement public d'un module se redeclare par sa declaration classique ; la
  notation pointee `RecordDiva <module>.<Structure>` existe, mais n'est pas la forme a privilegier.
- #863 : renommer une `Public` -- trois appelants vivaient dans le `[diva]` de masques d'impression. La
  section « recenser ses appelants » nomme le code des modules et des masques, et l'outil. Essai de
  compilation (deux projets, un source chacun) : le build du module renomme ne signale pas le masque et ne
  le recompile pas ; recompiler le masque rend l'Erreur 99 sur un fichier temporaire.

Lancer :
    py coding-diva-advanced/tests/test_pages_erreurs_compilation.py
"""
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _communs import bloc, codes_diva, lire_si  # noqa: E402  (helpers partages, cf. _communs.py)

SKILL = os.path.abspath(os.path.join(HERE, ".."))
PAGE_RS = os.path.join(SKILL, "reference", "recordsql-advanced.md")
PAGE_SUR = os.path.join(SKILL, "reference", "overwrite-pattern.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


# --- gardes a liste FERMEE de phrases relues : l'ordre Module / definition, la forme classique -------------
# Une regex de negation a echoue ici : elle verifiait qu'une negation existe, pas
# QUELLE forme elle vise (« redeclarer avec sa declaration classique n'est pas la forme a privilegier »
# passait), et l'ordre inverse passait (« apres » trouve, puis le mot « module » plus loin). Meme conception
# que la garde `Init()` de ce skill (test_contrat_condition.py) et que celle de compiling-diva-projects
# (tests/test_catalogue_erreurs.py, qui garde les memes decisions sur TOUTES les pages du plugin) : ici, les
# pages de ce skill. Toute phrase qui nomme le declencheur doit etre l'une des phrases RELUES, sous sa forme
# normalisee ; toute autre est refusee (a faire relire, puis a ajouter a la liste) ; une phrase relue
# disparue des pages est refusee aussi. Declencheurs :
# - l'ordre : `Module(s)` ET (`Include(s)` ou « definition ») ET un mot d'ordre (avant, apres, ordre,
#   au-dessus, au-dessous, devant, precede, suit, en tete, en premier, en dernier) ;
# - la forme : (`RecordDiva`, « notation pointee » ou « declaration classique ») ET un mot de preference
#   (privilegi, recommand, classique, eviter, prefer).
# Unite et normalisation : celles de compiling-diva-projects (fonctions recopiees a l'identique -- une phrase
# relue doit etre la meme chaine dans les deux tests). Limite : la garde lit par phrase -- une affirmation
# repartie sur deux phrases, ou qui designe le module ou l'ordre sans les nommer (un pronom), n'est pas vue ;
# pages non lues : tests/, evals.json, gabarits, code des scripts ; la relecture reste humaine.
def normaliser(t):
    t = " ".join(re.sub(r"[*`]", "", sans_accents(t)).split())
    t = re.sub(r"^(?:[-+>]\s+|\d+\.\s+)+", "", t)
    return t.rstrip(" .;:")


def phrases_md(texte):
    """Les phrases de la prose : une ligne de table, un titre, une ligne de code, un element de liste et une
    citation commencent chacun une unite ; les lignes de suite y sont recollees ; l'unite est coupee aux
    points suivis d'un blanc."""
    unites, courant, etat = [], [], {"code": False, "citation": False}

    def vider():
        if courant:
            unites.append(" ".join(" ".join(courant).split()))
            del courant[:]

    for l in texte.splitlines():
        st = l.strip()
        if st.startswith("```"):
            vider()
            etat["code"] = not etat["code"]
            continue
        if etat["code"] or st.startswith(("|", "#")):
            vider()
            if st:
                unites.append(st)
            continue
        if not st:
            vider()
            etat["citation"] = False
            continue
        if st.startswith(">"):
            if not etat["citation"]:
                vider()
            etat["citation"] = True
            courant.append(st.lstrip(">").strip())
            continue
        if etat["citation"] or st.startswith(("- ", "* ")) or re.match(r"\d+\.\s", st):
            vider()
            etat["citation"] = False
        courant.append(st)
    vider()
    out = []
    for u in unites:
        out.extend(x for x in re.split(r"(?<=[.!?])\s+", u) if x)
    return out


def morceaux(texte):
    """Les phrases normalisees du texte (cellules de table prefixees de leur premiere cellule)."""
    lignes = texte.splitlines()
    out = []
    for l in lignes:
        if l.strip().startswith("|"):
            cellules = [normaliser(c) for c in l.strip().strip("|").split("|")]
            for c in cellules[1:]:
                for m in re.split(r"(?<=[.!?])\s+", c):
                    if normaliser(m):
                        out.append("%s | %s" % (cellules[0], normaliser(m)))
    reste = "\n".join(l for l in lignes if not l.strip().startswith("|"))
    out += [normaliser(p) for p in phrases_md(reste) if normaliser(p)]
    return out


def pages_du_plugin():
    racine_skills = os.path.dirname(SKILL)
    instructions = os.path.join(os.path.dirname(racine_skills), "instructions")
    pages = []
    for racine in [racine_skills] + ([instructions] if os.path.isdir(instructions) else []):
        for d, sous, fs in os.walk(racine):
            sous[:] = sorted(x for x in sous if x not in ("tests", "__pycache__") and not x.startswith("."))
            pages += [os.path.join(d, f) for f in sorted(fs) if f.endswith(".md")]
    return pages


def pages_du_skill():
    return [p for p in pages_du_plugin() if p.startswith(SKILL + os.sep)]


def ordre(m):
    return bool(re.search(r"\bmodules?\b", m, re.I) and re.search(r"\bincludes?\b|definition", m, re.I)
                and re.search(r"\bavant\b|\bapres\b|\bordre\b|au-dessus|au-dessous|\bdevant\b|\bpreced|\bsui(t|vent)\b"
                              r"|\ben tete\b|\ben premier\b|\ben dernier\b", m, re.I))


def forme(m):
    return bool(re.search(r"RecordDiva|notation pointee|declaration classique", m, re.I)
                and re.search(r"privilegi|recommand|classique|eviter|prefer", m, re.I))


def a_relire(texte, declencheur):
    return [m for m in morceaux(texte) if declencheur(m)]


# Chaque phrase relue, et pourquoi elle est juste -- la ligne `RecordDiva` de la
# table « Visibilite et partage » d'overwrite-pattern.md, une phrase par decision :
RELUES_ORDRE = {
    # L'objet porte la Public Structure (122 sur 122 mesurees) ; le programme la redefinit ; APRES la ligne
    # `Module` -- definie avant, Erreur 93 (essai de compilation, un fichier par build ; apres, 0 erreur).
    "RecordDiva StructureType Var local a une fonction d'un autre module | L'objet du module porte la "
    "definition d'une Public Structure, mais le programme ne l'emploie pas telle quelle : la redefinir chez soi, "
    "apres la ligne Module (avant, c'est l'Erreur 93 -- skill compiling-diva-projects), ou passer les champs en "
    "parametres",
}
RELUES_FORME = {
    # La notation pointee existe (page « RecordDiva » : `[module.]structure`) et n'est pas la forme a
    # privilegier ; un enregistrement public d'un module se redeclare par sa declaration classique ;
    # le renvoi nomme le paragraphe de l'Erreur 99 par son titre exact.
    "RecordDiva StructureType Var local a une fonction d'un autre module | La notation pointee RecordDiva "
    "<module>.<Structure> existe (page « RecordDiva ») mais n'est pas la forme a privilegier : un enregistrement "
    "public d'un module se redeclare avec sa declaration classique (skill compiling-diva-projects, Erreur 99, "
    "« Utiliser un enregistrement public declare dans un module »)",
}
_LIGNE = "| `RecordDiva StructureType Var` local a une fonction d'un autre module | \"table absente\" | %s %s |"
_ORDRE_JUSTE = ("L'objet du module porte la definition d'une `Public Structure`, mais le programme ne l'emploie "
                "pas telle quelle : la redefinir chez soi, **apres** la ligne `Module` (avant, c'est l'`Erreur 93` "
                "-- skill `compiling-diva-projects`), ou passer les champs en parametres.")
_FORME_JUSTE = ("La notation pointee `RecordDiva <module>.<Structure>` existe (page « RecordDiva ») mais n'est pas "
                "la forme a privilegier : un enregistrement public d'un module se redeclare avec sa declaration "
                "classique (skill `compiling-diva-projects`, Erreur 99, « Utiliser un enregistrement public declare "
                "dans un module »)")
# Formes connues, fausses, chacune dans la ligne
# entiere, l'autre phrase juste : toutes vues, aucune relue -- donc refusees.
FORMES_FAUSSES = (
    _LIGNE % (_ORDRE_JUSTE.replace("**apres** la ligne `Module` (avant,", "**avant** la ligne `Module` (apres,"),
              _FORME_JUSTE),
    _LIGNE % (_ORDRE_JUSTE, "La notation pointee `RecordDiva <module>.<Structure>` existe (page « RecordDiva ») et "
              "c'est elle qu'on retient : redeclarer avec sa declaration classique n'est pas la forme a privilegier"),
    _LIGNE % (_ORDRE_JUSTE, "La notation pointee `RecordDiva <module>.<Structure>` est recommandee : se redeclarer "
              "avec sa declaration classique, non recommande"),
    _LIGNE % (_ORDRE_JUSTE, _FORME_JUSTE.replace("mais n'est pas la forme", "et c'est la forme")),
)


@cas("defaut (#551) -- aucun exemple de recordsql-advanced.md ne declare un RecordSql par un numero de niveau")
def cas_niveau():
    page = lire_si(PAGE_RS)
    assert page, "page absente"
    fautifs = [l.strip() for c in codes_diva(page) for l in c.splitlines()
               if re.match(r"\s*\d+\s+RecordSql\b", l, re.I)]
    assert not fautifs, "forme absente du standard : %s" % fautifs
    assert re.search(r"(?m)^RecordSql '[\w.]+\.dhoq' \w+ \w+", page), \
        "l'exemple « methode d'instance ou fonction generee » doit garder sa declaration a trois mots"


@cas("defaut (#922) -- « Constantes » : la constante vient d'un Include du source, pas des [includes] du .dhps")
def cas_constantes():
    page = sans_accents(lire_si(PAGE_SUR))
    m = re.search(r"(?ms)^### Constantes.*?(?=^#{2,3} )", page)
    assert m, "section « Constantes » absente"
    s = " ".join(re.sub(r"[*`]", "", m.group(0)).split())
    assert not re.search(r"Include de son \.dhps\)? qui determine", s), \
        "la section attribue encore l'acces aux constantes aux Include du .dhps"
    assert not re.search(r"\.dhps n'inclut que", s), "l'exemple renvoie encore au .dhps"
    assert re.search(r"Include[^.]*propre source", s) and re.search(r"automatiquement garni", s), \
        "dire d'ou vient la constante, et ce que la documentation dit du dossier Includes"


@cas("decision (#594) -- la table « Visibilite et partage » : l'objet porte la structure, le programme la redefinit apres la ligne Module ; forme classique privilegiee, notation pointee non")
def cas_structure():
    ligne = sans_accents(bloc(lire_si(PAGE_SUR), "| `RecordDiva StructureType Var`"))
    assert ligne, "ligne RecordDiva absente de la table"
    assert "n'est pas exportee" not in ligne, "« n'est pas exportee » : l'objet en porte la definition"
    assert re.search(r"objet[^|]*porte[^|]*Public Structure", ligne) and re.search(r"redefini", ligne), ligne
    # Les deux decisions -- l'ordre (essai de compilation : definie avant la ligne `Module`, Erreur 93 ;
    # apres, plus d'erreur) et la forme classique -- se gardent par une liste
    # FERMEE de phrases relues (voir l'en-tete des gardes) : une regex lit un mot de sens, pas la negation.
    # Auto-controle : chaque forme fausse connue est vue, et refusee (une phrase vue n'est pas relue).
    for f in FORMES_FAUSSES:
        vues = a_relire(f, ordre) + a_relire(f, forme)
        assert vues and not all(m in RELUES_ORDRE | RELUES_FORME for m in vues), \
            "auto-controle : forme fausse non vue ou admise : %s" % f
    # Auto-controle : un reformatage (emphase, accents graves, accents, espaces) ne change rien.
    reformate = ("|  **`RecordDiva StructureType Var`**  local à une fonction d'un autre module | \"table absente\" "
                 "|  L'objet du module porte la définition d'une   `Public Structure`, mais le programme ne l'emploie "
                 "pas telle quelle : la redéfinir chez soi, **après** la ligne `Module` (avant, c'est l'`Erreur 93` "
                 "-- skill `compiling-diva-projects`), ou passer les champs en paramètres. La notation **pointée** "
                 "`RecordDiva <module>.<Structure>` existe (page « RecordDiva ») mais n'est **pas** la forme à "
                 "privilégier : un enregistrement public d'un module se redéclare avec sa déclaration classique "
                 "(skill `compiling-diva-projects`, Erreur 99, « Utiliser un enregistrement public déclaré dans un "
                 "module ») |")
    for declencheur, relues in ((ordre, RELUES_ORDRE), (forme, RELUES_FORME)):
        vu = a_relire(reformate, declencheur)
        assert vu and all(m in relues for m in vu), "auto-controle : reformatage refuse : %s" % vu
    # Les pages de ce skill (compiling-diva-projects garde les memes decisions sur tout le plugin).
    for nom, declencheur, relues in (("RELUES_ORDRE", ordre, RELUES_ORDRE), ("RELUES_FORME", forme, RELUES_FORME)):
        vues = {}
        for p in pages_du_skill():
            for m in a_relire(lire_si(p), declencheur):
                vues.setdefault(m, os.path.relpath(p, SKILL))
        hors = ["%s : %s" % (vues[m], m) for m in sorted(set(vues) - relues)]
        assert not hors, ("phrase(s) non relue(s) -- a faire relire (definition avant `Module` = Erreur 93 ; la "
                          "declaration classique est a privilegier, la notation pointee non), puis ajouter a %s : %s"
                          % (nom, hors))
        disparues = sorted(relues - set(vues))
        assert not disparues, "phrase(s) relue(s) absente(s) des pages -- la retirer de %s : %s" % (nom, disparues)


def section_appelants():
    """La sous-section « Avant de ... recenser ses appelants » d'overwrite-pattern.md, aplatie."""
    ls = lire_si(PAGE_SUR).splitlines()
    for i, l in enumerate(ls):
        if l.startswith("### ") and "recenser ses appelants" in l:
            out = [l]
            for s in ls[i + 1:]:
                if s.startswith(("### ", "## ", "---")):
                    break
                out.append(s)
            return " ".join(" ".join(out).split())
    return ""


@cas("#863 + essai -- renommer une Public : chercher dans les modules ET le [diva] des masques ecran et "
     "impression, avec l'outil ; ce que montre la compilation (essai), rien sur l'execution du renommage")
def cas_appelants_masques():
    s = section_appelants()
    assert s, "sous-section « recenser ses appelants » absente d'overwrite-pattern.md"
    assert s.startswith("### Avant de renommer, deplacer ou supprimer une `Public`"), "le renommage n'est pas nomme"
    manque = [m for m in ("`.dhsp`", "`[diva]`", "`.dhsf`", "`.dhsi`", "`[diva_base]`", "`x.dhsp.bak`", "`_back`",
                          "`find_callers.py --symbol <nom>`", "skill `searching-erp-sources`", "masques compris")
              if m not in s]
    assert not manque, "manque : %s" % manque
    outil = os.path.join(os.path.dirname(SKILL), "searching-erp-sources", "scripts", "find_callers.py")
    assert os.path.isfile(outil), "l'outil cite n'existe pas : %s" % outil
    # L'essai de compilation (deux projets jetables, un source chacun) : le build du module renomme ne dit
    # rien du masque et ne le recompile pas ; la recompilation du masque rend l'Erreur 99 sur un temporaire.
    # L'execution d'un renommage n'a pas ete essayee : le paragraphe de l'essai suit directement celui du
    # deplacement, sans phrase qui lui etendrait la « rupture a l'execution » (« le meme cas »).
    assert "qu'a **l'execution**. Pour un renommage, un essai de compilation (xwin7, X.13) montre ceci" in s, \
        "le paragraphe de l'essai ne suit pas directement celui du deplacement, ou son introduction a change"
    essai = re.search(r"Pour un renommage, (.*?)Avant tout renommage", s)
    assert essai, "le paragraphe de l'essai de compilation manque"
    e = essai.group(1)
    manque = [m for m in ("chacun dans son propre projet", "rend 0 erreur", "ne signale pas", "ne le recompile pas",
                          "Recompiler le masque signale l'appel disparu", "`Erreur 99 : Mot inconnu`",
                          "fichier temporaire") if m not in e]
    assert not manque, "essai : manque %s" % manque
    assert not re.search(r"execut|runtime|LINK", e, re.I), "l'execution n'a pas ete essayee : rien a en dire ici"


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    for titre, fn in CAS:
        try:
            fn()
            print("  OK    %s" % titre)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:300]))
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
