#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le catalogue des erreurs de compilation (`reference/compilation-errors.md`) : chaque entree ancree.

La suppression de l'entree `Erreur 105` ne faisait tomber aucun test : une entree du catalogue que rien
ne garde peut disparaitre, ou se retourner, sans bruit. Chaque cas lit la SECTION qui porte
l'affirmation (pas la page entiere) et exige le SENS -- les mots qui font la consigne --, pas un
libelle exact : un reformatage ou une reformulation juste ne le font pas tomber, une consigne
retiree ou inversee si. Accents ignores.

Un cas par retour de partenaire (le message qu'il a vu, la cause, le geste), un cas par regle
retenue, un cas par defaut ancien corrige :
- #551 Erreur fatale 9 (nom d'instance pris pour le nom du RecordSql) ; #594 Erreur 93 (structure
  publique portee par l'objet d'un module) ; #917 (objet perime d'un autre projet, mesure sous l'Erreur 99) ;
  #922 Erreur 99 (constante d'Include absente d'une surcharge) ; #947 Erreur 105 (nom canonique) ;
  l'Erreur 94 (mesuree par compilation) et la lecture de la premiere erreur d'une cascade ;
- rien de non reproduit ne s'ecrit : l'Erreur 87 de #991, l'Erreur 79 de #1027, la cascade de #1026,
  les Erreur 239 de #360, l'Erreur 41 de #1006, l'Erreur 101 et le Warning 5 de #646, observes chez
  des partenaires et jamais reproduits, sont retires et gardes absents ;
- decisions : une structure portee par un module ne s'emploie pas telle quelle, le programme la
  redefinit ; l'Erreur 93 vient de l'ordre -- la structure definie par un `Include` avant la ligne
  `Module` d'un module qui la porte (mesure par compilation, un fichier par build) --, le premier
  correctif place `Module` avant la definition -- pour la seule structure en double : hors de ce cas,
  l'ordre du standard est `Module` apres les `Include` --, et un build de
  plusieurs fichiers peut masquer l'erreur ; un enregistrement public declare dans un module se
  redeclare par sa declaration classique (la notation pointee existe, pas a privilegier), et ce n'est
  pas ecrit sous l'Erreur 93 ; un objet perime d'un autre projet est cherche sous l'Erreur 99
  (mesure) ; rien de non reproduit ne s'ecrit (le correctif rapporte de #594, l'Erreur 98 de #917) ; une surcharge de RecordSql mal nommee donne l'Erreur 56 (pas la 105) ; aucun
  controle outille de l'Erreur 93 ; seules les instructions du langage sont controlees, pas les
  fonctions natives ;
- defauts anciens : « Module n'apporte que des fonctions et des procedures » ; le `grep` ancre en
  debut de ligne ; la seconde cause de l'Erreur 106, ecrite sans appui ; l'eval de l'Erreur 99 qui
  annoncait « trois causes » ; l'erreur sur l'objet d'un module attribuee par `parse_compilation.py`
  a l'inclus nomme dans le message.

Lancer :
    py compiling-diva-projects/tests/test_catalogue_erreurs.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PAGE = os.path.join(SKILL, "reference", "compilation-errors.md")
PARSE = os.path.join(SKILL, "scripts", "parse_compilation.py")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def page():
    return io.open(PAGE, encoding="utf-8").read() if os.path.isfile(PAGE) else ""


def section(motif):
    """La section `### ...` dont le titre contient `motif` (regex, accents et casse ignores), jusqu'a la
    section suivante ; aplatie sur une ligne, accents et balisage `*` / `` ` `` retires. '' si absente."""
    texte = sans_accents(page())
    for m in re.finditer(r"(?m)^### (.*)$", texte):
        if re.search(motif, m.group(1), re.I):
            fin = re.search(r"(?m)^#{2,3} ", texte[m.end():])
            corps = texte[m.start(): m.end() + (fin.start() if fin else len(texte))]
            return " ".join(re.sub(r"[*`]", "", corps).split())
    return ""


def exige(texte, *motifs):
    """Chaque motif (regex, casse ignoree) doit se trouver dans le texte ; rend la liste des absents."""
    return [m for m in motifs if not re.search(m, texte, re.I)]


def section_brute(motif):
    """La section `### ...` dont le titre contient `motif`, telle quelle (markdown, lignes gardees)."""
    texte = page()
    for m in re.finditer(r"(?m)^### (.*)$", texte):
        if re.search(motif, sans_accents(m.group(1)), re.I):
            fin = re.search(r"(?m)^#{2,3} ", texte[m.end():])
            return texte[m.start(): m.end() + (fin.start() if fin else len(texte))]
    return ""


# --- garde a liste FERMEE de phrases relues : l'ordre Module / definition de l'Erreur 93 ------------------
# Deux gardes par mots ont echoue ici : une regex lit un mot de sens, pas
# la negation (« Ne pas placer la ligne Module avant la definition » passait), et elle refuse des
# formulations justes. Meme conception que la garde `Init()` de coding-diva-advanced
# (tests/test_contrat_condition.py) : on ferme la liste des PHRASES. Toute phrase des pages du plugin (tous
# les .md des skills hors tests/, et instructions/) qui nomme le module (`Module`, `Modules`), la definition
# (`Include`, `Includes` ou « definition ») et un ordre (« avant », « apres », « ordre », « au-dessus »,
# « au-dessous », « devant », « precede », « suit », « en tete », « en premier », « en dernier ») doit etre
# l'une des phrases RELUES ci-dessous, sous sa forme normalisee ; toute autre est refusee, fausse ou juste :
# elle se fait relire, puis s'ajoute a la liste. Une phrase relue disparue des pages est refusee aussi. La
# consigne de confirmation de l'Erreur 93 est gardee de la meme facon dans l'entree Erreur 93 : toute phrase
# qui parle de compilation ou de build y est relue (pluriel, « devant » et « build » compris : sans eux,
# « Les lignes Modules precedent toujours les Includes » et « Un build complet suffit pour
# confirmer » n'etaient pas vues).
# Unite : la phrase (lignes de suite recollees, coupure aux points) ; une ligne de table, cellule par
# cellule, precedee de sa premiere cellule. Normalisation : emphase et accents graves retires, accents
# retires, marque de puce, de numero ou de citation retiree, espaces et retours a la ligne ramenes a une
# espace, ponctuation finale retiree.
# Limite : la garde lit par phrase. Une affirmation repartie sur deux phrases (« Placer la ligne Module.
# Apres la definition. »), ou qui designe le module ou l'ordre sans les nommer (un pronom, « d'abord »),
# n'est pas vue. Pages non lues : tests/, evals.json, gabarits, code des scripts. Et la relecture reste
# humaine : la liste oblige a relire, elle ne prouve pas qu'une phrase relue est juste.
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


def ordre_93(m):
    return bool(re.search(r"\bmodules?\b", m, re.I) and re.search(r"\bincludes?\b|definition", m, re.I)
                and re.search(r"\bavant\b|\bapres\b|\bordre\b|au-dessus|au-dessous|\bdevant\b|\bpreced|\bsui(t|vent)\b"
                              r"|\ben tete\b|\ben premier\b|\ben dernier\b", m, re.I))


def consigne_93(m):
    return bool(re.search(r"compil|\bbuild", m, re.I))


def a_relire(texte, declencheur):
    return [m for m in morceaux(texte) if declencheur(m)]


def pages_du_plugin():
    racine_skills = os.path.dirname(SKILL)
    instructions = os.path.join(os.path.dirname(racine_skills), "instructions")
    pages = []
    for racine in [racine_skills] + ([instructions] if os.path.isdir(instructions) else []):
        for d, sous, fs in os.walk(racine):
            sous[:] = sorted(x for x in sous if x not in ("tests", "__pycache__") and not x.startswith("."))
            pages += [os.path.join(d, f) for f in sorted(fs) if f.endswith(".md")]
    return pages


# Chaque phrase relue, et pourquoi elle est juste :
RELUES_ORDRE_93 = {
    # Erreur 93, cause : essai de compilation, un fichier par build -- inclus du meme fichier, d'une copie,
    # ou structure definie par le module lui-meme : Erreur 93 + 99 sur l'objet du module.
    "Cause (mesuree par compilation) : le programme definit la structure -- par l'Include du source qui la "
    "declare -- avant la ligne Module d'un module dont l'objet porte la meme structure, que ce module inclue "
    "le meme fichier, en inclue une copie ou la definisse lui-meme",
    # Erreur 93, premier correctif : meme essai, `Module` avant l'`Include` -> 0 erreur (deux montages).
    "Placer la ligne Module avant la definition (avant l'Include) : mesure, l'erreur disparait",
    # Erreur 93, constat (mesure sur sources et objets, recomptee) : 11 programmes du standard X.13 -- 8 qui
    # definissent la structure eux-memes, 3 par un `Include` -- et 23 paires structure / module (20 + 3),
    # toutes `Module` avant la definition ; le commentaire est cite tel qu'il est ecrit dans l'un d'eux. Une
    # erreur a eviter : compter les paires sous le nom de programmes (« 23 programmes ... 20 ... 3 »).
    "C'est l'ordre des 11 programmes du standard X.13 qui definissent une structure (8 dans leur propre source, "
    "3 par un Include) et declarent un module dont l'objet porte la meme -- 23 paires structure / module ; l'un "
    "d'eux commente sa ligne Module : « a ne pas deplacer sinon probleme de compilation »",
    # Erreur 93, la norme du standard (regle : hors de la structure en double, `Module`
    # apres les `Include` est juste) : comptes mesures sur les sources du standard X.13, lignes non
    # commentees, deux scripts independants -- 3 703 / 3 619 / 3 532. Sans elle, le correctif 1 se lirait
    # comme une regle generale ; son retrait fait tomber ce cas (phrase relue disparue).
    "Hors de ce cas -- une Public Structure que le programme definit deja et que l'objet du module porte aussi "
    "--, l'ordre du standard est Module apres les Include (sur 3 703 .dhsp du standard X.13 qui portent les "
    "deux, 3 619 placent leur premier Module apres leur premier Include, 3 532 tous leurs Module apres le "
    "dernier) : le correctif 1 ne vaut que pour la structure en double",
    # coding-diva-advanced, table « Visibilite et partage » : redefinir APRES la ligne Module, avant = 93.
    "RecordDiva StructureType Var local a une fonction d'un autre module | L'objet du module porte la "
    "definition d'une Public Structure, mais le programme ne l'emploie pas telle quelle : la redefinir chez soi, "
    "apres la ligne Module (avant, c'est l'Erreur 93 -- skill compiling-diva-projects), ou passer les champs en "
    "parametres",
    # linting-diva-code, regle S14 (ligne de table et fiche) : « suit » y veut dire « parcourt », pas un ordre
    # -- vues par le declencheur elargi. Fideles au code : `check_S14` / `_porteur_module`
    # parcourent les `Include` recursivement (ensemble des fichiers vus contre les boucles), `trouver_fichier`
    # cherche dans le repertoire du fichier puis les `--search-dir`, et le constat est une ligne `Module`
    # dont le nom de base est `<lui>.dhop`.
    "S14 | Suit les Include a toute profondeur et cherche Module \"<lui>.dhop\" -- voir la fiche",
    "La regle le voit depuis le module seul : elle suit ses Include, a toute profondeur (repertoire du fichier, "
    "puis --search-dir), et cherche une ligne Module \"<lui>.dhop\"",
    # converting-diva-lectures : ou l'outil insere ses directives -- conforme a `header_lines` de
    # convert.py (Module : dernier Module, sinon dernier Include, sinon 1re ligne de code ; Include : dernier
    # Include, sinon avant le 1er Module, sinon 1re ligne de code). Relue le 2026-11-04 au merge de master,
    # qui retirait converting-diva-lectab et ses deux phrases.
    "Un Module s'insere apres le dernier Module existant (a defaut apres le dernier Include, sinon avant la "
    "premiere ligne de code), un Include apres le dernier Include (a defaut avant le premier Module, sinon avant "
    "la premiere ligne de code), dans le bloc [diva] pour un masque",
}
RELUES_CONSIGNE_93 = {
    # La consigne : essai 4 -- trois appelants dans un meme build, 0 erreur ; le fautif seul, Erreur 93
    # (et trois autres fautifs dans un meme build la donnent : « peut masquer », pas « masque »).
    "Pour confirmer, compiler le fichier seul : un build de plusieurs fichiers peut masquer l'erreur selon "
    "l'ordre de compilation",
    "Mesure : trois appelants dans un meme build, aucune erreur ; l'appelant fautif compile seul, l'Erreur 93",
}
# Formes connues, fausses : toutes vues, aucune relue -- donc refusees.
FORMES_93 = (
    "1. **Ne pas placer la ligne `Module` avant la definition** (avant l'`Include`) : mesure, l'erreur disparait.",
    "1. **Placer la ligne `Module` apres la definition** (avant l'`Include`) : mesure, l'erreur disparait.",
    "1. Placer la definition avant la ligne `Module` : mesure, l'erreur disparait.",
    "1. Placer l'`Include` avant `Module` : mesure, l'erreur disparait.",
    "**Inutile de compiler le fichier seul** : un build de plusieurs fichiers peut masquer l'erreur selon "
    "l'ordre de compilation.",
    "**Cause** (mesuree par compilation, un fichier par build) : le programme definit la structure -- par "
    "l'`Include` du source qui la declare -- **avant** la ligne `Module` d'un module dont l'objet porte la meme "
    "structure.",
    "**Cause** (supposee, jamais compilee) : le programme definit la structure -- par l'`Include` du source "
    "qui la declare -- **avant** la ligne `Module` d'un module dont l'objet porte la meme structure.",
    "| `RecordDiva StructureType Var` local a une fonction d'un autre module | \"table absente\" | L'objet du "
    "module porte la definition d'une `Public Structure`, mais le programme ne l'emploie pas telle quelle : la "
    "redefinir chez soi, **avant** la ligne `Module` (apres, c'est l'`Erreur 93`), ou passer les champs en "
    "parametres |",
    "Hors de ce cas, l'ordre du standard est `Module` **avant** les `Include` : le correctif 1 vaut pour tout "
    "programme.",
    # Declencheur elargi : pluriel, « precedent » / « devant » / « en tete », et « build » sans « compil ».
    "Les lignes Modules precedent toujours les Includes, dans tout programme.",
    "Toujours declarer chaque `Module` devant tout `Include`, en tete du source.",
    "Un build complet du projet suffit pour confirmer l'Erreur 93.",
)


# --- meme garde pour la forme classique d'un enregistrement public d'un module ----------------------------
# Regle : le programme le redeclare par sa declaration classique ; la notation
# pointee `RecordDiva <module>.<Structure>` existe, mais n'est pas la forme a privilegier. Declencheur : la
# phrase nomme la notation (`RecordDiva`, « notation pointee ») ou la « declaration classique », ET un mot de
# preference (« privilegi », « recommand », « classique », « eviter », « prefer »). C'est un sur-ensemble de
# la consigne (`RecordDiva` ou « notation pointee », ET privilegier / recommand / classique) : il voit aussi
# une phrase sur la forme classique qui ne nomme pas la notation pointee. Toutes les pages du plugin.
def forme_classique(m):
    return bool(re.search(r"RecordDiva|notation pointee|declaration classique", m, re.I)
                and re.search(r"privilegi|recommand|classique|eviter|prefer", m, re.I))


# Chaque phrase relue, et pourquoi elle est juste :
RELUES_FORME = {
    # Erreur 99 : la regle (redeclarer avec la meme declaration classique, donnee partagee) ;
    # l'exemple est la forme du standard (`gtrsart.dhsq` definit `Name=Article`, 70 declarations `Public
    # RecordSql 'gtrsart.dhoq' Article`) ; la citation est celle de la page « Public » de la documentation
    # Divalto, mot pour mot. La phrase s'arrete au point de la citation (decoupe aux points).
    "Utiliser un enregistrement public declare dans un module : le programme le redeclare lui-meme, avec la meme "
    "declaration classique -- par exemple Public RecordSql 'GTRSART.dhoq' Article (forme du standard) --, et la "
    "donnee est alors partagee (documentation Divalto, page « Public » : « A l'execution, les donnees publiques "
    "sont communes a tous les modules et masques qui ont declare ces donnees avec Public",
    # Erreur 99 : la notation existe (page « RecordDiva » : `[module.]structure` ; 338 emplois qualifies au
    # standard X.13, mesure sur les sources), et elle n'est pas la forme a privilegier (regle).
    "La notation pointee RecordDiva <module>.<Structure> <var> existe (page « RecordDiva » : [module.]structure ; "
    "338 emplois au standard X.13), mais ce n'est pas la forme a privilegier",
    # coding-diva-advanced, table « Visibilite et partage » : la meme decision, et le renvoi au paragraphe de
    # l'Erreur 99 ci-dessus (titre exact).
    "RecordDiva StructureType Var local a une fonction d'un autre module | La notation pointee RecordDiva "
    "<module>.<Structure> existe (page « RecordDiva ») mais n'est pas la forme a privilegier : un enregistrement "
    "public d'un module se redeclare avec sa declaration classique (skill compiling-diva-projects, Erreur 99, "
    "« Utiliser un enregistrement public declare dans un module »)",
}
# Formes connues, fausses : toutes vues, aucune relue.
FORMES_FORME = (
    "La notation pointee `RecordDiva <module>.<Structure>` existe (page « RecordDiva ») et c'est elle qu'on "
    "retient : redeclarer avec sa declaration classique n'est pas la forme a privilegier.",
    "La notation pointee `RecordDiva <module>.<Structure>` est recommandee : se redeclarer avec sa declaration "
    "classique, non recommande.",
    "| `RecordDiva StructureType Var` local a une fonction d'un autre module | \"table absente\" | La notation "
    "pointee `RecordDiva <module>.<Structure>` existe (page « RecordDiva ») et c'est la forme a privilegier : un "
    "enregistrement public d'un module se redeclare avec sa declaration classique |",
    "La notation pointee `RecordDiva <module>.<Structure> <var>` existe (page « RecordDiva » : "
    "`[module.]structure` ; 338 emplois au standard X.13), et c'est la forme a privilegier.",
    "**Utiliser un enregistrement public declare dans un module** : le programme ne le redeclare jamais avec "
    "la meme declaration classique.",
)


# --- un cas par retour de partenaire ------------------------------------------------------------

@cas("#551 -- Erreur fatale 9 : un nom d'instance pris pour le nom du RecordSql, la forme a trois mots")
def cas_551():
    s = section(r"Erreur fatale 9")
    assert s, "entree Erreur fatale 9 absente"
    manque = exige(s, r"RecordSql absent", r"instance",
                   r"(second|2e|deuxieme) (mot|jeton)[^.;]*nom du RecordSql",
                   r"troisieme|3e (mot|jeton)", r"RecordSql <x>\.dhoq <NomRecordSql> <\w+>", r"renomm", r"R09")
    assert not manque, "manque : %s" % manque


@cas("#594 -- Erreur 93 sur l'objet d'un module : la structure Public portee par l'objet ; le correctif "
     "non reproduit n'est plus ecrit")
def cas_594():
    s = section(r"Erreur 93")
    assert s, "entree Erreur 93 absente"
    manque = exige(s, r"Double definition", r"objet", r"\.dhop", r"EndStructure", r"Public Structure")
    assert not manque, "manque : %s" % manque
    # Rien de non confirme : le correctif rapporte (deplacer le code appele dans l'appelant) n'a
    # pas ete reproduit -- il ne s'ecrit plus ; seul le correctif mesure (l'ordre) reste.
    assert not re.search(r"code appele[^.]*appelant|correctif du partenaire", s, re.I), \
        "correctif non reproduit revenu dans l'entree Erreur 93"
    assert re.search(r"sans Public[^.]*ne figure pas", s, re.I), \
        "dire qu'une Structure sans Public ne figure pas dans l'objet"


@cas("decision -- Erreur 93 : l'ordre est la cause (mesuree) et le premier correctif ; compiler le fichier seul pour confirmer")
def cas_decision_ordre_93():
    """Essai de compilation, un fichier par build : la structure definie par un `Include` AVANT la ligne
    `Module` d'un module qui porte la meme structure donne l'Erreur 93 (puis l'Erreur 99 sur
    EndStructure), rattachee a l'objet du module ; `Module` avant l'`Include`, plus d'erreur. Un build de
    plusieurs fichiers l'a masquee : un premier essai avait conclu, a tort, que l'ordre ne comptait pas."""
    # Auto-controle : chaque forme connue est vue par la garde, et aucune n'est admise (aucune n'est relue).
    non_vues = [f for f in FORMES_93 if not (a_relire(f, ordre_93) + a_relire(f, consigne_93))]
    admises = [f for f in FORMES_93
               if all(m in RELUES_ORDRE_93 | RELUES_CONSIGNE_93 for m in a_relire(f, ordre_93) + a_relire(f, consigne_93))]
    assert not non_vues and not admises, "auto-controle : non vues %s / admises %s" % (non_vues, admises)
    # Auto-controle : un reformatage (emphase, coupure de ligne, accents graves, espaces) ne change rien.
    for reformate in ("1.   **Placer la ligne   `Module`\n   avant la definition** (avant l'`Include`) :\n"
                      "   mesure, l'erreur disparait.\n",
                      "Hors de ce cas -- une **`Public Structure`** que le programme définit déjà et que\nl'objet "
                      "du module porte aussi --,  l'ordre du standard est `Module` après les `Include`\n(sur 3 703 "
                      "`.dhsp` du standard X.13 qui portent les deux, 3 619 placent leur premier `Module` après "
                      "leur premier `Include`, 3 532 tous leurs `Module` après le dernier) : le correctif 1 ne "
                      "vaut que pour la structure **en double**.\n"):
        vu = a_relire(reformate, ordre_93)
        assert vu and all(m in RELUES_ORDRE_93 for m in vu), "reformatage refuse : %s" % vu
    # Les pages du plugin : l'ordre Module / definition, partout ; la consigne, dans l'entree Erreur 93.
    vues = {}
    for p in pages_du_plugin():
        for m in a_relire(io.open(p, encoding="utf-8").read(), ordre_93):
            vues.setdefault(m, os.path.relpath(p, os.path.dirname(SKILL)))
    hors = ["%s : %s" % (vues[m], m) for m in sorted(set(vues) - RELUES_ORDRE_93)]
    assert not hors, ("phrase(s) non relue(s) sur l'ordre Module / definition -- a faire relire (l'ordre mesure : "
                      "definition avant `Module` = Erreur 93 ; `Module` avant = plus d'erreur), puis ajouter a "
                      "RELUES_ORDRE_93 : %s" % hors)
    disparues = sorted(RELUES_ORDRE_93 - set(vues))
    assert not disparues, "phrase(s) relue(s) absente(s) des pages -- la retirer de RELUES_ORDRE_93 : %s" % disparues
    consigne = set(a_relire(section_brute(r"Erreur 93"), consigne_93))
    # Une phrase de l'entree qui parle de compilation ou de build est relue a l'un des deux titres.
    hors = sorted(consigne - RELUES_CONSIGNE_93 - RELUES_ORDRE_93)
    assert not hors, ("phrase(s) non relue(s) sur la confirmation de l'Erreur 93 -- a faire relire puis ajouter a "
                      "RELUES_CONSIGNE_93 : %s" % hors)
    disparues = sorted(RELUES_CONSIGNE_93 - consigne)
    assert not disparues, "consigne relue absente de l'entree Erreur 93 : %s" % disparues
    # La norme du standard, exigee par son sens : hors de la structure en double,
    # `Module` apres les `Include` est l'ordre du standard -- sans elle, le correctif 1 se lirait comme une
    # regle generale. Independant de la liste : retirer la phrase ET sa relecture fait encore tomber le cas.
    manque = exige(section(r"Erreur 93"), r"ordre du standard[^.]*Module apres (les|ses|tous les) Include",
                   r"\b3 619\b.{0,160}\b3 703\b|\b3 703\b.{0,160}\b3 619\b",
                   r"(ne vaut que|seulement|uniquement)[^.]*structure en double")
    assert not manque, ("Erreur 93 -- dire la norme du standard (Module apres les Include, avec la mesure) et que "
                        "le correctif 1 ne vaut que pour la structure en double ; manque : %s" % manque)
    # Le compte du constat, mesure : 11 programmes, 23 paires structure / module -- pas « 23 programmes ».
    s93 = section(r"Erreur 93")
    assert not exige(s93, r"\b11 programmes\b", r"\b23 paires\b") and not re.search(r"\b23 programmes\b", s93), \
        "Erreur 93 -- le constat compte 11 programmes et 23 paires structure / module (mesure sur sources et objets)"


@cas("#917 -- objet perime d'un autre projet : mesure sous l'Erreur 99, le projet proprietaire a compiler d'abord")
def cas_917():
    s = section(r"Erreur 98")
    assert s, "entree Erreur 98 absente"
    manque = exige(s, r"inconnue dans le module", r"appelant", r"perime", r"autre projet",
                   r"Erreur 99", r"controle par grep", r"--declarations", r"proprietaire", r"d'abord")
    assert not manque, "manque : %s" % manque


@cas("#922 -- Erreur 99 : la constante d'un Include absente d'une surcharge, que le lint ne voit pas")
def cas_922():
    s = section(r"Erreur 99")
    assert s, "entree Erreur 99 absente"
    lignes = [l for l in re.split(r"(?=\| \d+ \|)", s) if re.match(r"\| \d+ \|", l)]
    ligne = next((l for l in lignes if re.search(r"constante", l, re.I)), "")
    manque = exige(ligne, r"Include", r"surcharge", r"redeclaration|Const")
    assert ligne and not manque, "ligne de cause « constante » : %r, manque %s" % (ligne[:120], manque)
    assert re.search(r"(lint|linter)[^.]*(ne|n')[^.]*(resou|voit)|ne se voit qu'a la compilation", s, re.I), \
        "dire que le lint ne la voit pas (#922 : lint a 0, compilation en Erreur 99)"
    # Decision : le litteral (`= 2`) n'est pas presente comme le style du standard (`= OUI` y est
    # plus frequent que `= 2`).
    assert not re.search(r"style du standard", sans_accents(page()), re.I), \
        "le litteral n'est pas « le style du standard »"


@cas("#947 -- Erreur 105 : message, nom canonique deja pris, move_file -- et le grep sans ancrage")
def cas_947():
    s = section(r"Erreur 105")
    assert s, "entree Erreur 105 absente"
    manque = exige(s, r"ne peut etre surcharge que par", r"canonique", r"deja", r"move_file\.py",
                   r"OverWrittenBy")
    assert not manque, "manque : %s" % manque
    # Defaut ancien : `grep -i "^\s*OverWrittenBy"` ne voyait aucun .dhsq et contredisait la regle d'or.
    assert not re.search(r'grep[^"]*"\^', s), "le grep de la section est ancre en debut de ligne"
    assert re.search(r'grep -i "OverWrittenBy"', s), "la commande de lecture du nom impose"
    # Et la lecture pour un RecordSql : l'attribut vit dans la balise, qu'un grep ancre ne voit jamais.
    s56 = section(r"Erreur 56")
    assert re.search(r'grep -i "OverWrittenBy"\s*<base>\.dhsq', s56) and re.search(r"balise", s56), \
        "la lecture du nom de surcharge d'un .dhsq (dans la balise ouvrante)"


@cas("rien de non reproduit -- l'Erreur 87 de #991, observee chez un partenaire, ne s'ecrit plus")
def cas_991():
    assert not section(r"Erreur 87"), "l'entree Erreur 87 (#991, non reproduite) est revenue"
    assert not re.search(r"Erreur 87|#991", sans_accents(page())), \
        "l'Erreur 87 ou #991 (non reproduits) sont revenus dans la page"


@cas("rien de non reproduit -- l'Erreur 41 de #1006, observee chez un partenaire, ne s'ecrit plus")
def cas_1006():
    assert not section(r"Erreur 41"), "l'entree Erreur 41 (#1006, non reproduite) est revenue"
    assert not re.search(r"Erreur 41|#1006", sans_accents(page())), \
        "l'Erreur 41 ou #1006 (non reproduits) sont revenus dans la page"


@cas("rien de non reproduit -- l'Erreur 101 et le Warning 5 de #646, observes chez un partenaire, ne s'ecrivent plus")
def cas_646():
    assert not section(r"Erreur 101"), "l'entree Erreur 101 (#646, non reproduite) est revenue"
    assert not section(r"Warning 5"), "l'entree Warning 5 (#646, non reproduite) est revenue"
    assert not re.search(r"Erreur 101|Warning 5|#646", sans_accents(page())), \
        "l'Erreur 101, le Warning 5 ou #646 (non reproduits) sont revenus dans la page"


@cas("Erreur 94 (mesuree) : un identifiant au nom d'une instruction ; lire la PREMIERE erreur d'une cascade")
def cas_1026():
    s = section(r"Erreur 94")
    assert s, "entree Erreur 94 absente"
    manque = exige(s, r"Mot reserve du langage", r"instruction", r"renommer", r"S19",
                   r"Mesure par compilation", r"144 des 145")
    assert not manque, "manque : %s" % manque
    # Rien de non reproduit : la cascade de #1026 (dans une routine) n'a pas ete reproduite.
    assert not re.search(r"#1026|cascade", s, re.I), "Erreur 94 : la cascade de #1026 (non reproduite) est revenue"
    c = section(r"premiere erreur d'une cascade")
    assert c, "section « lire la premiere erreur d'une cascade » absente"
    manque = exige(c, r"(corriger|lire|traiter) (d'abord )?la premiere erreur", r"Erreur 93", r"Erreur 56",
                   r"Erreur 1\b")
    assert not manque, "manque : %s" % manque
    assert not re.search(r"vecu \(#(1026|991)\)|douzaine", c, re.I), \
        "cascade : une ligne vecue et non reproduite (#1026, #991) est revenue"


@cas("Date et Error ne sont pas des instructions ; les Erreur 239 de #360 (non reproduites) ne s'ecrivent plus")
def cas_360():
    s = section(r"Erreur 94")
    assert s, "entree Erreur 94 absente"
    manque = exige(s, r"Date et Error ne sont pas des instructions du langage", r"declare Date 40 fois")
    assert not manque, "manque : %s" % manque
    assert not re.search(r"Erreur 239|#360", s, re.I), "les Erreur 239 de #360 (non reproduites) sont revenues"


@cas("rien de non reproduit -- l'Erreur 79 de #1027, observee chez un partenaire, ne s'ecrit plus")
def cas_1027():
    assert not section(r"Erreur 79"), "l'entree Erreur 79 (#1027, non reproduite) est revenue"
    assert not re.search(r"Erreur 79|#1027", sans_accents(page())), \
        "l'Erreur 79 ou #1027 (non reproduits) sont revenus dans la page"


# --- un cas par decision -------------------------------------------------------------------------

@cas("decision -- une structure portee par un module ne s'emploie pas telle quelle : le programme la redefinit")
def cas_decision_structure():
    for titre in (r"Erreur 93", r"Erreur 99"):
        s = section(titre)
        assert re.search(r"Public Structure", s) and re.search(r"redefini", s, re.I), \
            "%s : dire que l'objet porte la Public Structure et que le programme la redefinit" % titre
    # Defaut ancien corrige : la page disait l'inverse d'un fait mesure.
    assert not re.search(r"n'apporte que des fonctions et des procedures", sans_accents(page()), re.I), \
        "« Module n'apporte que des fonctions et des procedures » : l'objet porte aussi ses Public Structure"


@cas("decision -- un enregistrement public d'un module se redeclare par sa declaration classique ; la notation pointee n'est pas a privilegier ; rien sous l'Erreur 93")
def cas_decision_forme_classique():
    s99 = section(r"Erreur 99")
    m = re.search(r"Utiliser un enregistrement public[^#]*?(?=Piege de la cause|$)", s99, re.I)
    bloc = m.group(0) if m else ""
    assert bloc, "passage « utiliser un enregistrement public declare dans un module » absent de l'Erreur 99"
    manque = exige(bloc, r"redeclar", r"Public RecordSql 'GTRSART\.dhoq' Article",
                   r"communes a tous les modules", r"(partage|commun)")
    assert not manque, "forme classique -- manque : %s" % manque
    # Ce que la page dit de la forme a privilegier : liste fermee de phrases relues (une regex de negation
    # a echoue ici -- « redeclarer avec sa declaration classique n'est pas la forme a privilegier » passait).
    non_vues = [f for f in FORMES_FORME if not a_relire(f, forme_classique)]
    admises = [f for f in FORMES_FORME if all(m in RELUES_FORME for m in a_relire(f, forme_classique))]
    assert not non_vues and not admises, "auto-controle : non vues %s / admises %s" % (non_vues, admises)
    reformate = ("La   notation pointée\n`RecordDiva <module>.<Structure> <var>` existe\n(page « RecordDiva » : "
                 "`[module.]structure` ; 338 emplois au standard X.13), mais ce n'est **pas** la\nforme à privilégier.\n")
    vu = a_relire(reformate, forme_classique)
    assert vu and all(m in RELUES_FORME for m in vu), "auto-controle : reformatage refuse : %s" % vu
    vues = {}
    for p in pages_du_plugin():
        for m in a_relire(io.open(p, encoding="utf-8").read(), forme_classique):
            vues.setdefault(m, os.path.relpath(p, os.path.dirname(SKILL)))
    hors = ["%s : %s" % (vues[m], m) for m in sorted(set(vues) - RELUES_FORME)]
    assert not hors, ("phrase(s) non relue(s) sur la forme classique / la notation pointee -- a faire relire (la "
                      "declaration classique est a privilegier, la notation pointee non), puis ajouter a "
                      "RELUES_FORME : %s" % hors)
    disparues = sorted(RELUES_FORME - set(vues))
    assert not disparues, "phrase(s) relue(s) absente(s) des pages -- la retirer de RELUES_FORME : %s" % disparues
    s93 = section(r"Erreur 93")
    assert s93 and not re.search(r"GTRSART|RecordDiva <module>|privilegi|forme classique", s93, re.I), \
        "la reponse sur la forme classique ne vit pas sous l'Erreur 93"


@cas("decision -- l'objet perime d'un autre projet figure sous l'Erreur 99 (mesure) ; l'Erreur 98 rapportee ne s'ecrit plus")
def cas_decision_objet_perime():
    s99 = section(r"Erreur 99")
    ligne = next((l for l in re.split(r"(?=\| \d+ \|)", s99) if re.search(r"perime[^|]*autre projet", l, re.I)), "")
    assert ligne, "Erreur 99 : cause « objet perime d'un autre projet »"
    # La portee de l'essai est ecrite la ou le resultat est repris : projets specifiques, appel direct.
    assert re.search(r"mesure", ligne, re.I) and re.search(r"specifiques", ligne, re.I) \
        and re.search(r"appel direct", ligne, re.I), "portee de l'essai absente de la ligne : %r" % ligne[:200]
    s98 = section(r"Erreur 98")
    manque = exige(s98, r"ne recompile (pas|jamais)", r"Erreur 99 : Mot inconnu", r"(cinq|5) formes",
                   r"specifiques", r"appel direct", r"projets? de surcharge", r"non mesure")
    assert not manque, "Erreur 98, ce qui est mesure et ce qui ne l'est pas -- manque : %s" % manque
    # Rien de non confirme : l'Erreur 98 observee par un partenaire, et la ligne « objet perime »
    # du tableau de l'Erreur 98 qui la portait, ne s'ecrivent plus.
    assert not re.search(r"observe par le partenaire|ecart 98 / 99|sous les deux numeros", s98, re.I) \
        and not [l for l in section_brute(r"Erreur 98").splitlines()
                 if l.startswith("|") and re.search(r"perime", sans_accents(l), re.I)], \
        "Erreur 98 : l'observation non reproduite est revenue"
    # Mesure de l'essai : une fonction propre a une surcharge ne se voit pas en declarant le module standard.
    assert re.search(r"surcharge[^|]*module standard[^|]*(ne la fait pas voir|ne se voit pas)", s99, re.I) \
        and re.search(r"la surcharge elle-meme", s99, re.I), \
        "Erreur 99 : une fonction propre a une surcharge -> declarer la surcharge elle-meme"


@cas("decision -- surcharge de RecordSql mal nommee : Erreur 56 (cascade en Erreur 1), la 105 reste aux modules")
def cas_decision_erreur_56():
    s = section(r"Erreur 56")
    assert s, "entree Erreur 56 absente"
    manque = exige(s, r"doit avoir .* comme surcharge et non pas", r"OverWrite", r"Erreur 1\b",
                   r"(pas|n'est pas) l'Erreur 105|105[^.]*modules", r"essai", r"canonique", r"R11")
    assert not manque, "manque : %s" % manque
    s105 = section(r"Erreur 105")
    assert not re.search(r"\.dhsq|\.dhoq|RecordSql", s105, re.I), "l'entree 105 reste aux modules"


@cas("decision -- aucun controle outille de l'Erreur 93 : l'entree ne renvoie a aucune regle du linter")
def cas_decision_pas_de_controle_93():
    s = section(r"Erreur 93")
    assert s and not re.search(r"linting-diva-code|\bregle [A-Z]{1,3}\d{2}\b", s, re.I), \
        "l'Erreur 93 n'a pas de controle avant compilation (decision) : l'entree n'en promet pas"


@cas("decision -- seules les instructions du langage sont controlees, pas les fonctions natives")
def cas_decision_fonctions_natives():
    s = section(r"Erreur 94")
    assert re.search(r"fonction native[^.]*n'est pas controle", s, re.I), \
        "dire qu'un nom de fonction native n'est pas controle (son refus n'est pas observe)"


# --- un cas par defaut ancien ----------------------------------------------------------------------

@cas("defaut -- Erreur 106 : la seconde cause, ecrite sans appui, est dite non verifiee")
def cas_defaut_106():
    s = section(r"Erreur 106")
    assert s, "entree Erreur 106 absente"
    assert re.search(r"OverWrittenBy", s) and re.search(r"PP", s), "la cause appuyee : aucun OverWrittenBy (PP)"
    phrases = re.split(r"(?<=[.;])\s+", s)
    for p in phrases:
        if re.search(r"OverWrite\b(?!dBy)", p) and re.search(r"absent|ne declare pas", p, re.I):
            assert re.search(r"pas verifie|non verifie", p, re.I), \
                "« OverWrite absent » donne comme cause sans etre verifie : %r" % p[:150]


@cas("defaut -- l'eval de l'Erreur 99 n'annonce plus « trois causes » et nomme celles du catalogue")
def cas_defaut_eval_99():
    evals = json.load(io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8"))
    liste = evals if isinstance(evals, list) else evals.get("scenarios", [])
    cas99 = next((e for e in liste if "Erreur 99" in json.dumps(e, ensure_ascii=False)
                  and "Mot inconnu" in json.dumps(e, ensure_ascii=False)), None)
    assert cas99, "eval de l'Erreur 99 absente"
    attendu = sans_accents(" ".join(cas99.get("expected_behavior") or []))
    assert not re.search(r"\b(deux|trois|quatre|cinq|six) causes\b", attendu, re.I), \
        "l'eval ecrit un compte de causes : %s" % attendu[:200]
    manque = exige(attendu, r"implicite", r"perime", r"Module manquant", r"enregistrement", r"constante")
    assert not manque, "causes absentes de l'eval : %s" % manque


@cas("defaut -- une erreur sur l'objet d'un module est attribuee a l'objet, pas a l'inclus nomme dans le message")
def cas_defaut_attribution_objet():
    tmp = tempfile.mkdtemp(prefix="zz_catalogue_")
    try:
        log = os.path.join(tmp, "rapport.txt")
        lignes = [
            "[TOTAL_ERRORS]2",
            "[INFO]</specifs/monworkspace/sources/monappelant.dhsp>  version : 7.1-203c",
            "[ERROR]/specifs/monworkspace/objets/monmodule.dhop (3) Erreur 93 : STRUCT_COMMUNE : "
            "Double definition. Defini en ligne 48 de moninclude.dhsp",
            "[ERROR]/specifs/monworkspace/objets/monmodule.dhop (7) Erreur 99 : Mot inconnu : EndStructure",
            "[INFO]",
            "========== Erreur(s)=2   Warning(s)=0 ==========",
        ]
        with open(log, "wb") as f:
            f.write("\r\n".join(lignes).encode("iso-8859-1") + b"\r\n")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-B", PARSE, "--path", log], capture_output=True, env=env)
        out = r.stdout.decode("utf-8", "replace")
        js = json.loads(out[out.index("{"):])
        attrib = [e.get("source_file") for e in js.get("errors", [])]
        assert attrib == ["monmodule.dhop", "monmodule.dhop"], \
            "attribue a %s : l'inclus du message n'est pas en faute, la ligne est celle de l'objet" % attrib
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@cas("#642 -- Erreur 99 : la cause 5 vaut aussi pour le [diva] d'un masque, qui ne voit que ses propres Include")
def cas_642():
    s = section(r"Erreur 99")
    assert s, "entree Erreur 99 absente"
    lignes = [l for l in re.split(r"(?=\| \d+ \|)", s) if re.match(r"\| \d+ \|", l)]
    ligne = next((l for l in lignes if re.search(r"constante", l, re.I)), "")
    manque = exige(ligne, r"\[diva\] d'un masque", r"ses propres Include", r"zoom compagnon compris",
                   r"en tete de son \[diva\]", r"manipulating-dhsf-screens", r"dhsf-structure\.md")
    assert ligne and not manque, "ligne de cause « constante » : %r, manque %s" % (ligne[:160], manque)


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
