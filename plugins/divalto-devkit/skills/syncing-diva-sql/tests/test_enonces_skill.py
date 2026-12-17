#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Suite des ENONCES : ce que les pages du skill doivent dire, et ne pas dire.

Une regle vraie rangee dans un sommaire n'est confrontee par rien. Ces cas
confrontent le texte livre : chacun tombe si on retire de la page la phrase qu'il
garde. Ils ont ete eprouves par mutation du texte, pas seulement ecrits.

Lancer : py syncing-diva-sql/tests/test_enonces_skill.py
"""

import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

# Sur Windows la console est en cp1252 : un accent des pages, repris dans un detail de
# cas, en sortirait en octet isole -- illisible pour run_all.py, qui decode en UTF-8.
if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def lire(*parties):
    with io.open(os.path.join(SKILL, *parties), encoding="utf-8") as f:
        return f.read()


SKILL_MD = lire("SKILL.md")
PREREQ = lire("reference", "synchro-prerequisites.md")
RAPPORT = lire("reference", "synchro-report.md")
VERIF = lire("reference", "verify-in-base.md")
PAGES = {"SKILL.md": SKILL_MD,
         "reference/synchro-prerequisites.md": PREREQ,
         "reference/synchro-report.md": RAPPORT,
         "reference/verify-in-base.md": VERIF}


def _masquer_blocs_code(texte):
    """Rend une copie de MEME LONGUEUR ou les `#` en tete de ligne d'un bloc ``` sont neutralises.

    Sans ca, le commentaire `# IMPORTANT ...` d'un bloc PowerShell est pris pour un
    titre de niveau 1 et coupe la section en plein milieu -- la suite a donc l'air
    absente alors qu'elle est ecrite. Piege rencontre en ecrivant cette suite.
    """
    sortie = []
    dans_bloc = False
    for ligne in texte.split("\n"):
        if ligne.lstrip().startswith("```"):
            dans_bloc = not dans_bloc
            sortie.append(ligne)
            continue
        sortie.append(re.sub(r"^#+", lambda m: " " * len(m.group(0)), ligne)
                      if dans_bloc else ligne)
    return "\n".join(sortie)


def section(texte, titre):
    """Le corps d'une section markdown, du titre jusqu'au titre de meme niveau suivant."""
    masque = _masquer_blocs_code(texte)
    m = re.search(r"(?m)^(#{2,3})\s*%s.*$" % re.escape(titre), masque)
    if not m:
        return ""
    niveau = len(m.group(1))
    fin = re.search(r"(?m)^#{1,%d}\s" % niveau, masque[m.end():])
    debut = m.end()
    return texte[debut:debut + fin.start()] if fin else texte[debut:]


def plat(texte):
    """Une seule ligne : les marqueurs de citation et les retours a la ligne disparaissent.

    Une phrase de page est coupee par le retour a la ligne et reprise par `> `. Un
    motif ecrit avec `\\s+` ne la retrouve pas -- deuxieme piege rencontre ici.
    """
    return re.sub(r"\s+", " ", re.sub(r"(?m)^\s*>\s?", "", texte))


def blocs_code(texte):
    """Les blocs ``` d'un texte markdown, dans l'ordre.

    Un cas qui cherche une option dans une SECTION est satisfait par la prose qui la
    cite : il faut regarder le bloc de commande lui-meme, celui qu'on copie.
    """
    return re.findall(r"(?ms)^\s*```[^\n]*\n(.*?)^\s*```", texte)


def blocs_checkpoint(texte):
    """Les blocs `> **CHECKPOINT` d'un texte, chacun jusqu'a la ligne vide qui le ferme."""
    return re.findall(r"(?s)> \*\*CHECKPOINT.*?(?=\n\n|\Z)", texte)


with io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8") as _f:
    EVALS = {s["name"]: s for s in json.load(_f)["scenarios"]}


def actions(nom):
    """Les actions attendues d'un scenario d'evaluation, en une seule chaine."""
    return " || ".join(EVALS.get(nom, {}).get("expected", {}).get("actions", []))


def phrases(texte):
    """Le texte aplati, decoupe en phrases -- pour juger une CONSIGNE, pas un mot isole.

    Un cas qui cherche un mot (« bloquant ») est satisfait par son contraire (« non
    bloquant ») ; un cas qui refuse UNE phrase exacte laisse revenir la meme idee
    autrement dite. On lit donc chaque phrase, et on juge ce qu'elle affirme.
    """
    texte = re.sub(r"(?m)^## Contenu\n\n(?:- .*\n)+", "", texte)   # une table des matieres n'affirme rien
    morceaux = [m for m in re.split(r"(?m)^\s*$|^(?=#{1,6}\s)|^(?=\|)|^(?=```)", texte)
                if m and not m.lstrip().startswith("#")]   # un TITRE n'affirme rien
    # `cf.`, `ex.`, `etc.` ne terminent pas une phrase.
    coupe = re.compile(r"(?<!\bcf\.)(?<!\bex\.)(?<!\betc\.)(?<=[.!?])\s+")
    return [p.strip() for m in morceaux for p in coupe.split(plat(m)) if p.strip()]


def texte_evals():
    """Les evals comme une SUITE d'enonces, une action par ligne (pas un JSON aplati)."""
    lignes = []
    for s in EVALS.values():
        lignes.append(s.get("description", ""))
        lignes.append(s.get("prompt", ""))
        lignes.extend(s.get("expected", {}).get("actions", []))
    return "\n\n".join(lignes)


# Ce qui, dans une phrase, dit qu'on N'annonce PAS ce que la prochaine synchro fera.
RESERVE = re.compile(
    r"(?i)n'annonce pas|ne dit pas|ne disent pas|pas de dry-run|seul vrai aper(?:c|ç)u"
    r"|n'est connu qu'apr(?:e|è)s|serait|non mesur|jamais|atelier|ne sait pas")
# Ce qui parle de ce que la PROCHAINE synchro fera.
ANNONCE = re.compile(
    r"(?i)prochaine|va appliquer|appliquera|va arriver|ce qui sera appliqu|avant application")


# ----------------------------------------------------------------------------------
print("=== -select_environment est la forme NOMINALE ===")

nominal = section(SKILL_MD, "Utilisation rapide")


def environnement_avant_synchro(texte):
    """Le bloc de commande qui lance `synchroauto` fixe-t-il l'environnement AVANT ?

    On regarde le BLOC, pas la section : la prose cite `-select_environment` a cote,
    et un cas qui cherche l'option dans la section reste vert quand on la retire de la
    commande qu'on copie (mutation mesuree).
    """
    for bloc in blocs_code(texte):
        if "-action synchroauto" in bloc:
            i = bloc.find("-select_environment")
            return 0 <= i < bloc.find("-action synchroauto")
    return False


# Mutation : retirer la ligne `xwin7 -select_environment ...` du bloc -> ce cas tombe.
cas("SKILL.md : le BLOC de lancement nominal fixe l'environnement avant synchroauto",
    environnement_avant_synchro(section(SKILL_MD, "Lancer une synchronisation")),
    "bloc absent, ou sans -select_environment avant -action synchroauto")
cas("SKILL.md : elle est presentee comme la forme NOMINALE",
    re.search(r"(?i)forme\s+nominale", nominal), "")
# Mutation : renommer le sous-titre en « Avec environnement » -> ce cas tombe. Et la
# forme d'origine etait EN GRAS, pas un titre : sans la seconde ancre, le cas passait
# sur la page d'avant.
cas("SKILL.md : -select_environment n'est plus une variante (ni titre, ni gras)",
    not re.search(r"(?im)^#+.*\bAvec environnement\b", SKILL_MD)
    and "**Avec environnement**" not in SKILL_MD, "")
cas("SKILL.md : l'appel SANS environnement est le cas particulier, "
    "et il porte son risque",
    re.search(r"(?i)cas particulier", nominal)
    and re.search(r"(?i)environnement \*\*arbitraire\*\*", plat(nominal)), "")
cas("SKILL.md : le risque est dit SILENCIEUX (le rapport reste a 0)",
    re.search(r"(?i)risque, et il est silencieux", plat(nominal))
    and "[TOTAL_ERRORS]0" in nominal
    and re.search(r"(?i)fausse piste", plat(nominal)), "")
cas("SKILL.md : la cause est dite -- le .dhpt ne porte aucune base",
    re.search(r"(?i)`?\.dhpt`? ne porte aucune information de base",
              plat(SKILL_MD)), "")
# Mutation : retirer `-select_environment` du bloc d'enchainement -> ce cas tombe (la
# prose de la section le cite aussi : l'ancien cas, qui lisait la page, restait vert).
cas("prerequisites : le BLOC d'enchainement fixe l'environnement avant synchroauto",
    environnement_avant_synchro(section(PREREQ, "Enchainement")), "")


# ----------------------------------------------------------------------------------
print("\n=== Parsing du rapport : ce que [TOTAL_ERRORS]0 n'atteste pas ===")

parsing = section(SKILL_MD, "Parsing du rapport")
# Mutation : retirer le bloc de citation d'avertissement -> ce cas tombe.
cas("SKILL.md : la section Parsing AVERTIT que [TOTAL_ERRORS]0 ne dit pas la base",
    re.search(r"(?i)atteste que la synchro s'est DEROULEE", plat(parsing))
    and re.search(r"(?i)pas qu'elle a porte sur la base voulue", plat(parsing)), "")
cas("SKILL.md : la section Parsing dit OU lire la base (DATABASE= du log d'audit)",
    "DATABASE=" in parsing and "DhOdbcConfigSql.log" in parsing, "")
cas("rapport : la meme mise en garde figure dans la page de reference",
    re.search(r"(?i)pas qu'elle a porte sur la base voulue", plat(RAPPORT)), "")

# Le piege NomOdbc, demande explicitement.
cas("SKILL.md : le piege du nom de colonne est ecrit",
    re.search(r"(?i)nom du CHAMP du dictionnaire, pas son `?NomOdbc`?",
              plat(SKILL_MD)), "")
cas("SKILL.md : le piege est illustre par la mesure ARTCODE / REF",
    "ARTCODE" in SKILL_MD and "REF" in SKILL_MD, "")
cas("rapport : le piege NomOdbc figure aussi dans la page de reference",
    "NomOdbc" in RAPPORT, "")
cas("verify : le piege NomOdbc figure aussi dans la page de verification",
    "NomOdbc" in VERIF, "")
# Le niveau d'un compose qui porte la colonne se lit au 4e drapeau de `Flags=` (case « Masque
# pour SQL », verifiee dans l'editeur de dictionnaire) : la page disait « aucune regle simple ».
cas("verify : le niveau d'un compose se tranche au 4e drapeau (Masque pour SQL), plus « aucune regle simple »",
    re.search(r"(?i)4e drapeau de `Flags=` est la case « Masque pour SQL »", plat(VERIF))
    and "aucune regle simple" not in plat(VERIF).lower(), "")


# ----------------------------------------------------------------------------------
print("\n=== Deux points d'arret : AVANT (pre-vol), APRES (le delta de CETTE synchro) ===")

tous_cp = blocs_checkpoint(SKILL_MD)
cas("SKILL.md : il y a au moins un CHECKPOINT", len(tous_cp) >= 1,
    "%d trouve(s)" % len(tous_cp))

PREVOL = section(SKILL_MD, "Etape 1bis")
ETAPE3 = section(SKILL_MD, "Etape 3")
cp_prevol = blocs_checkpoint(PREVOL)
cp_apres = blocs_checkpoint(ETAPE3)

# #1034 : en ligne de commande, le delta de la synchro qu'on lance n'existe qu'APRES
# application. Le delta de la synchro PRECEDENTE montre ce qui a ete applique la
# derniere fois, il n'annonce pas la prochaine -- la page affirmait le contraire.
# Le cas ne refuse pas UNE phrase : il lit CHAQUE phrase qui parle de ce que la prochaine
# synchro fera, et exige qu'elle porte sa reserve (sinon, une paraphrase remet l'idee).
for nom, texte in list(PAGES.items()) + [("evals.json", texte_evals())]:
    _sans = [p for p in phrases(texte) if ANNONCE.search(p) and not RESERVE.search(p)]
    cas("%s : aucune phrase n'annonce ce que la prochaine synchro appliquera" % nom,
        not _sans, "%r" % _sans[:2])
cas("SKILL.md (pre-vol) : le delta de CETTE synchro n'est connu qu'apres application",
    re.search(r"(?i)n'est connu qu'apr(?:e|è)s application", plat(PREVOL)), "")
cas("SKILL.md (pre-vol) : le delta PRECEDENT montre ce qui a ete applique la derniere "
    "fois, il n'annonce pas la prochaine synchro",
    re.search(r"(?i)appliqu\w* la derni(?:e|è)re fois", plat(PREVOL))
    and re.search(r"(?i)n'annonce pas la prochaine", plat(PREVOL)), "")
# Mutation : retirer le conseil de l'atelier -> ce cas tombe. Il avait deja disparu
# une fois de la page : c'est le SEUL apercu avant application.
cas("SKILL.md (pre-vol) : pour un cas sensible, l'atelier -- seul vrai apercu avant "
    "application",
    re.search(r"(?i)cas sensible", plat(PREVOL))
    and "*Projet > Synchroniser la BDD*" in PREVOL
    and re.search(r"(?i)seul vrai aper(?:c|ç)u avant application", plat(PREVOL)), "")
# Le conseil est une CONSIGNE : une negation le retourne sans toucher aux mots qu'un cas
# de presence cherche.
for _nom, _texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT),
                     ("evals.json", texte_evals())):
    # La negation doit porter sur l'atelier lui-meme, pas sur un autre verbe de la phrase
    # (« ne pas relancer ... ; repli par l'atelier » est le conseil, pas son contraire).
    _p = [p for p in phrases(_texte)
          if re.search(r"(?i)(?:ne pas|jamais|(?:e|é)viter de|deconseill\w*)"
                       r"(?:\s+\w+){0,2}\s+(?:(?:par|depuis|dans|de)\s+)?l'atelier", p)]
    cas("%s : le recours a l'atelier n'est jamais deconseille" % _nom, not _p, "%r" % _p[:2])
cas("SKILL.md (pre-vol) : le point d'arret AVANT est bloquant, et vaut sur toute base",
    any(re.search(r"(?i)bloquant", c) for c in cp_prevol)
    and re.search(r"(?i)\*\*sur toute base\*\*", plat(PREVOL))
    and "quasi-prod" not in SKILL_MD, "")
cas("SKILL.md (pre-vol) : les colonnes que la base porte et qu'aucun dictionnaire ne "
    "declare sont listees AVANT (--dictionnaire)",
    "--dictionnaire" in PREVOL
    and re.search(r"(?i)aucun dictionnaire ne d(?:e|é)clare", plat(PREVOL)), "")
cas("SKILL.md (pre-vol) : relever le nombre de lignes AVANT, pour --lignes-avant",
    re.search(r"(?i)relever le nombre de lignes", plat(PREVOL))
    and "--lignes-avant" in PREVOL, "")

# Le point d'arret sur le delta vit APRES la synchro : c'est la que ce delta existe.
delta_cp = [c for c in cp_apres if re.search(r"(?i)\bdelta\b", c)]
cas("SKILL.md (etape 3) : un CHECKPOINT porte nommement sur le delta de CETTE synchro",
    any(re.search(r"(?i)cette synchro", plat(c)) for c in delta_cp),
    "aucun checkpoint de l'etape 3 ne parle du delta de cette synchro")
cas("SKILL.md (etape 3) : ce CHECKPOINT est BLOQUANT",
    any(re.search(r"(?i)bloquant", c) for c in delta_cp), "")
cas("SKILL.md (etape 3) : il dit que le delta prime sur la note de version",
    any(re.search(r"(?i)pas sur la note de version", plat(c)) for c in delta_cp), "")
cas("SKILL.md (etape 3) : il nomme ce qui detruit (DROP COLUMN / DROP INDEX / _old)",
    any("DROP COLUMN" in plat(c) and "DROP INDEX" in plat(c) and "_old" in plat(c)
        for c in delta_cp), "")
cas("SKILL.md (etape 3) : il interdit d'enchainer quoi que ce soit avant la revue",
    any(re.search(r"(?i)ne rien encha(?:i|î)ner", plat(c)) for c in delta_cp), "")
# Un drapeau que rien ne porte nomme sa table dans `coherence.avertissements` : s'il
# n'est pas presente, un retrait nu passe derriere un retrait lisible (mesure).
cas("SKILL.md (etape 3) : il fait presenter aussi chaque drapeau que rien ne porte",
    any("coherence.avertissements" in c for c in delta_cp), "")

# Un en-tete de CHECKPOINT dit ce que le point d'arret EST : chercher le mot « bloquant »
# laissait passer « non bloquant », qui le contient.
for _nom, _sect in (("pre-vol", PREVOL), ("etape 3", ETAPE3)):
    cas("SKILL.md (%s) : l'en-tete du CHECKPOINT est exactement `(bloquant)`" % _nom,
        any(c.startswith("> **CHECKPOINT (bloquant)**") for c in blocs_checkpoint(_sect)),
        "%r" % [c[:44] for c in blocs_checkpoint(_sect)])

# Le delta se lit APRES application : rien n'est a « valider » avant, et le frontmatter
# ne doit pas le promettre.
FRONTMATTER = SKILL_MD.split("---", 2)[1] if SKILL_MD.startswith("---") else ""
for _nom, _texte in (("frontmatter", FRONTMATTER), ("SKILL.md", SKILL_MD),
                     ("rapport", RAPPORT), ("verify", VERIF),
                     ("evals.json", texte_evals())):
    cas("%s : ne promet plus une validation du delta AVANT application" % _nom,
        not re.search(r"(?i)validation humaine|valide par un humain avant|"
                      r"bloque la synchro avant", plat(_texte)), "")
cas("frontmatter : il dit que le delta est qualifie APRES application",
    re.search(r"(?i)apr(?:e|è)s application", plat(FRONTMATTER)), "")
for _nom, _texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT)):
    cas("%s : ce qu'on exige alors est une REVUE nommee, avant d'enchainer" % _nom,
        re.search(r"(?i)revue nomm(?:e|é)e", plat(_texte)), "")
# `ModeAudit` : jamais mesure ici. La page ne doit pas l'affirmer comme un acquis.
for _nom, _texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT),
                     ("evals.json", texte_evals())):
    _p = [p for p in phrases(_texte) if "ModeAudit" in p]
    cas("%s : ModeAudit est donne au conditionnel, et dit non mesure" % _nom,
        _p and all(re.search(r"(?i)serait", p) and re.search(r"(?i)non mesur", p)
                   for p in _p), "%r" % _p)


# ----------------------------------------------------------------------------------
print("\n=== Pre-check : ce que synchroauto lance, et le code de retour qui ne vaut pas verdict ===")

# Sur SKILL.md on regarde la SECTION de pre-check, pas la page entiere : une
# mention en pied de page, dans la liste des renvois, suffirait sinon a rendre le
# cas vert. Trou decouvert par mutation, pas par relecture.
PRECHECK = section(SKILL_MD, "Le pre-check")
for page, nom in ((PRECHECK, "SKILL.md (section pre-check)"),
                  (PREREQ, "prerequisites")):
    cas("%s : xpsqlautosynchro.dhop est nomme" % nom,
        "xpsqlautosynchro.dhop" in page, "")
    cas("%s : xpsqlsynchro.dhop (celui qui est ping) est nomme" % nom,
        re.search(r"(?<!auto)xpsqlsynchro\.dhop", page), "")

# Mutation : retirer la phrase « TOUJOURS parser le log » -> ce cas tombe.
cas("prerequisites : la regle TOUJOURS parser le log est ecrite",
    re.search(r"(?i)TOUJOURS parser le log", plat(PREREQ)), "")
cas("SKILL.md : la meme regle est dans le pre-check",
    re.search(r"(?i)TOUJOURS parser le log", plat(SKILL_MD)), "")
cas("prerequisites et SKILL.md (pre-check) : le code de retour de xwin7 ne vaut pas verdict",
    re.search(r"(?i)code de retour de `?xwin7`? ne vaut pas verdict", plat(PREREQ))
    and re.search(r"(?i)code de retour\s+de `?xwin7`? ne vaut pas verdict", plat(PRECHECK)), "")

# Mutation : retirer le CHECKPOINT du pre-check -> ce cas tombe (aucun cas ne le gardait).
cas("SKILL.md (pre-check) : il porte son CHECKPOINT avant d'annoncer la synchro faisable",
    any(re.search(r"(?i)avant d'annoncer", plat(c)) for c in blocs_checkpoint(PRECHECK)), "")

# Regle « rien de non confirme » : ce qu'un partenaire a mesure et que rien ici ne reproduit
# ne s'ecrit plus -- ni dans les pages, ni dans les evals, ni dans le script. C'est le cas de
# toute la section `0x1626` (#977 / #984 : le message, l'exit 0, « jamais demarre », les
# replis atelier / XPSQL, le compte de tentatives, la lecture de CodeCompl), et de l'absence
# de rapport en sortie 0 (#630). Ce qui reste est a nous : la regle « TOUJOURS parser le log ».
_EXPERIENCE = re.compile(r"(?i)mesure(?:e|s)? (?:fonctionnels? )?par (?:un|des) partenaires?|"
                         r"partenaires? (?:ont|a) mesure|\d+ tentatives, \d+ echecs|"
                         r"lecture d'un partenaire|un partenaire l'a etabli|replis? (?:mesures?|par l'atelier)|"
                         r"#630, deux essais|0x1626|#977|#984|erreur de lancement lors du programcall|"
                         r"exit 0 trompeur|n'a jamais demarre")
_EXP_TEXTES = (list(PAGES.items()) + [("evals.json", lire("evals.json")),
                                      ("parse_synchro.py", lire("scripts", "parse_synchro.py"))])
_EXP_TROUVES = [(n, _EXPERIENCE.search(plat(tx)).group(0)) for n, tx in _EXP_TEXTES
                if _EXPERIENCE.search(plat(tx))]
cas("aucune experience de partenaire non reproduite (0x1626, replis, tentatives, lecture) n'est plus ecrite",
    not _EXP_TROUVES, "%r" % _EXP_TROUVES)
# Regle « rien de non confirme » : les codes retour de xpsqlsynchro, cites d'apres un partenaire
# et que xwin7 ne rend pas comme code de sortie, ne se trouvent ni dans la documentation ni dans
# une mesure -- ils ne s'ecrivent plus.
cas("prerequisites : les codes retour non confirmes de xpsqlsynchro ne sont plus cites",
    not any(x in plat(PREREQ) for x in ("2 abandon", "4 message deja affiche")), "")


# ----------------------------------------------------------------------------------
print("\n=== fhsqldivalto.dhfi : une precondition REFUTEE par la mesure ===")

# Mesure du 2026-09-29 : fichier absent du repertoire systeme Divalto, synchros lancees
# en ligne de commande reussies. La page le gardait en precondition « a verifier ».
for _page, _nom in ((PRECHECK, "SKILL.md (pre-check)"), (PREREQ, "prerequisites")):
    cas("%s : fhsqldivalto.dhfi n'est plus dans la liste des preconditions" % _nom,
        not re.search(r"(?m)^\s*(?:#+\s*)?\d+\.\s.*fhsqldivalto", _page), "")
    cas("%s : le fait mesure est ecrit (fichier absent, synchros en CLI reussies)" % _nom,
        "fhsqldivalto.dhfi" in _page and re.search(r"(?i)\babsent\b", plat(_page))
        and re.search(r"(?i)en ligne de commande[^.]*ont reussi", plat(_page)), "")
cas("evals (pre-check) : fhsqldivalto.dhfi n'est plus presente comme une precondition",
    "fhsqldivalto" in actions("pre-check-avant-de-promettre")
    and "precondition a verifier" not in actions("pre-check-avant-de-promettre"), "")


# ----------------------------------------------------------------------------------
print("\n=== Preconditions fonctionnelles ===")

# Regle « rien de non confirme » : ce qui est ecrit est ce que la documentation Divalto donne
# (Xlan SQL, « Mise en oeuvre » : la connexion configuree dans XPSQL, base et type de base) et
# le message que porte xpsqlautosynchro.dhop -- pas un declencheur (« sinon il sort sur ») que
# rien n'etablit.
for page, nom in ((section(SKILL_MD, "Preconditions fonctionnelles"), "SKILL.md"),
                  (section(PREREQ, "Preconditions fonctionnelles"), "prerequisites")):
    cas("%s : la connexion a la base configuree dans XPSQL, d'apres la documentation" % nom,
        re.search(r"(?i)connexion (?:a|à) la base (?:est configuree )?dans XPSQL", plat(page))
        and re.search(r"(?i)Mise en oeuvre", plat(page)), "")
    cas("%s : le message sans base est dit porte par le programme, sans declencheur suppose" % nom,
        "Aucune base de trouvee dans la table des serveurs" in plat(page)
        and re.search(r"(?i)xpsqlautosynchro\.dhop`? porte", plat(page))
        and not re.search(r"(?i)de type SQL\*{0,2} dans la table des serveurs, sinon|"
                          r"declaree de type « Base SQL », `?xpsqlautosynchro", plat(page)), "")
for page, nom in ((SKILL_MD, "SKILL.md"), (PREREQ, "prerequisites")):
    cas("%s : fiche FHSQL valide avec numero de version renseigne" % nom,
        re.search(r"(?i)fiche \*{0,2}FHSQL\*{0,2}", plat(page))
        and re.search(r"(?i)\*{0,2}num(?:e|é)ro de version\*{0,2} "
                      r"(?:doit etre |est )?renseign", plat(page)), "")
    cas("%s : utilisateurs deconnectes" % nom,
        re.search(r"(?i)utilisateurs?[^.]{0,24}deconnectes", plat(page)), "")

# #999, relu en entier : une fiche FHSQL non conforme fait que le FICHIER n'est pas
# synchronise -- pas que la synchro echoue. Et la raison de la deconnexion est celle de
# la source (fichiers ouverts en mode reserve), pas une cause inventee.
FONCT = section(PREREQ, "Preconditions fonctionnelles")
for page, nom in ((section(SKILL_MD, "Preconditions fonctionnelles"), "SKILL.md"),
                  (FONCT, "prerequisites")):
    cas("%s : une fiche FHSQL non conforme fait IGNORER le fichier, pas echouer la synchro"
        % nom,
        re.search(r"(?i)seuls les fichiers dont la fiche", plat(page))
        and re.search(r"(?i)ne sont pas synchronis", plat(page))
        and not re.search(r"(?i)(?:e|é)choue quand m(?:e|ê)me", plat(page)), "")
    cas("%s : la deconnexion a la raison de la source (fichiers en mode reserve)" % nom,
        re.search(r"(?i)mode r(?:e|é)serv(?:e|é)", plat(page))
        and "verrous de schema" not in plat(page), "")
cas("prerequisites : la table des serveurs est nommee par son fichier (fconfig.dhfd)",
    "fconfig.dhfd" in FONCT and "Elles ne sont dans aucun fichier" not in PREREQ, "")
cas("prerequisites : le message de sortie sans base SQL est cite",
    "Aucune base de trouvee dans la table des serveurs" in FONCT, "")
cas("prerequisites : plus d'affirmation sans source ('cas frequent apres une montee')",
    "cas frequent" not in plat(PREREQ), "")
# Page « Mise en oeuvre » : la sauvegarde complete est demandee avant TOUTE synchro, pas
# seulement avant une synchro qui retire des champs. Mutation : remettre la condition -> tombe.
# Les motifs sont ancres sur la phrase elle-meme : « avant toute synchro destructive » ou un corps
# redevenu conditionnel sous un titre juste ne passent pas.
_SKILL_FONCT = plat(section(SKILL_MD, "Preconditions fonctionnelles"))
cas("SKILL.md : la sauvegarde complete de la base, avant toute synchro, sans condition",
    re.search(r"(?i)sauvegarde complete de la base\*{0,2} avant toute synchro\s*:", _SKILL_FONCT)
    and not re.search(r"(?i)peut detruire|retire ou raccourcit", _SKILL_FONCT), "")
_CORPS_FONCT = plat(re.sub(r"(?m)^#+ .*$", "", FONCT))
cas("prerequisites : la sauvegarde complete citee de la page, quelle que soit la synchro",
    "sauvegarde complète de la base de données" in _CORPS_FONCT
    and "quelle qu'elle soit" in _CORPS_FONCT
    and not re.search(r"(?i)peut detruire|retire ou raccourcit", _CORPS_FONCT), "")
cas("evals (pre-check) : la sauvegarde complete figure parmi les preconditions",
    "sauvegarde complete de la base" in actions("pre-check-avant-de-promettre"), "")
# La decision « aucune cle de registre » decrit le symptome, pas la cle : l'eval le
# demandait, aucune page ne le faisait.
cas("prerequisites : la confirmation que pose le programme est decrite (symptome, sans cle)",
    "Voulez-vous lancer la synchronisation" in plat(FONCT)
    and re.search(r"(?i)aucune cl(?:e|é) de registre", plat(FONCT)), "")


# ----------------------------------------------------------------------------------
print("\n=== Aucune cle de registre -- decision explicite ===")

# Une cle nommee, c'est aussi une cle nommee PAR SON NOM : la decision est de ne pas la
# nommer et de ne pas la conseiller -- pas seulement de taire son chemin.
CLE_REGISTRE = re.compile(r"(?i)HKEY_|HKLM|HKCU|HKCR\b|PauseAvantSynchro|winreg")
for nom, texte in PAGES.items():
    cas("%s : aucune cle de registre nommee" % nom, not CLE_REGISTRE.search(texte), "")
for dossier, _, fichiers in os.walk(os.path.join(SKILL, "scripts")):
    for f in fichiers:
        if f.endswith(".py"):
            with io.open(os.path.join(dossier, f), encoding="utf-8") as fh:
                cas("scripts/%s : aucune cle de registre, aucune lecture du registre" % f,
                    not CLE_REGISTRE.search(fh.read()), "")
cas("evals.json : aucune cle de registre nommee",
    not CLE_REGISTRE.search(json.dumps(EVALS, ensure_ascii=False)), "")


# ----------------------------------------------------------------------------------
print("\n=== _oldcolumns n'est plus qualifie de bruit ===")

# Mutation : remettre « artefacts de sauvegarde ... a ignorer » -> ce cas tombe.
cas("rapport : la page ne dit plus d'IGNORER les _oldcolumns",
    not re.search(r"(?i)_oldcolumns[^.]{0,200}?\ba ignorer\b", plat(RAPPORT))
    and not re.search(r"(?i)artefacts? de sauvegarde", plat(RAPPORT)), "")
cas("rapport : la page dit que c'est le SIGNAL de la perte",
    re.search(r"(?i)signal m(?:e|ê)me de la perte", plat(RAPPORT)), "")
cas("la formule qui rangeait _oldcolumns dans le bruit a disparu de TOUTES "
    "les pages",
    not any(re.search(r"(?i)_oldcolumns de sauvegarde", plat(x))
            or re.search(r"(?i)bruit est filtre", plat(x)) for x in PAGES.values()),
    "")
cas("SKILL.md : la page dit que _oldcolumns n'est pas du bruit",
    re.search(r"(?i)_oldcolumns`?\*{0,2} n'est pas du bruit", plat(SKILL_MD)), "")
cas("verify : la page de verification le dit aussi",
    re.search(r"(?i)signal m(?:e|ê)me de la perte", plat(VERIF)), "")


# ----------------------------------------------------------------------------------
print("\n=== Severite de --changes, annoncee et tenue ===")

for nom, texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT)):
    cas("%s : les trois severites sont annoncees" % nom,
        all(s in texte for s in ("`ok`", "`bloquant`", "`incoherent`")), "")
    cas("%s : un delta destructif est annonce comme sortant en 1" % nom,
        re.search(r"(?s)`bloquant`.*?\|\s*1\s*\|", texte), "")


# ----------------------------------------------------------------------------------
print("\n=== Les renvois se resolvent, les scripts existent ===")

for nom, texte in PAGES.items():
    base = os.path.dirname(os.path.join(SKILL, nom))
    for cible in re.findall(r"\]\((?!https?:)([^)#]+\.md)\)", texte):
        cas("%s : le renvoi %s se resout" % (nom, cible),
            os.path.isfile(os.path.join(base, cible)), "")

for script in sorted(set(re.findall(r"scripts/(\w+\.py)", SKILL_MD))):
    cas("SKILL.md : le script %s existe" % script,
        os.path.isfile(os.path.join(SKILL, "scripts", script)), "")
for script in sorted(os.listdir(os.path.join(SKILL, "scripts"))):
    if script.endswith(".py"):
        cas("scripts/%s est cite dans SKILL.md" % script, script in SKILL_MD, "")


# ----------------------------------------------------------------------------------
print("\n=== Rien du poste de l'editeur, rien d'interne ===")

INTERDITS = [
    ("chemin de dev de l'editeur", re.compile(r"(?i)developpements?[ _%]?(?:20)?harmony")),
    ("profil utilisateur", re.compile(r"(?i)[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}[A-Za-z]")),
    ("renvoi a docs/", re.compile(r"(?<![\w/])docs/\w+\.md")),
]
for nom, texte in PAGES.items():
    for etiquette, motif in INTERDITS:
        m = motif.search(texte)
        cas("%s : aucun %s" % (nom, etiquette), not m,
            m.group(0) if m else "")

def decode_utf8(octets):
    try:
        return octets.decode("utf-8")
    except UnicodeDecodeError:
        return None


TEXTES_DU_SKILL = {}
for dossier, sous, fichiers in os.walk(SKILL):
    sous[:] = [d for d in sous if d != "__pycache__"]
    for f in sorted(fichiers):
        chemin = os.path.join(dossier, f)
        rel = os.path.relpath(chemin, SKILL).replace("\\", "/")
        octets = open(chemin, "rb").read()
        TEXTES_DU_SKILL[rel] = decode_utf8(octets)
        # Decode STRICT : l'ancien cas comptait les fins de ligne et laissait passer un
        # octet ISO-8859-1 (mutation mesuree).
        cas("%s : UTF-8 + CRLF" % rel,
            TEXTES_DU_SKILL[rel] is not None
            and octets.count(b"\x0a") == octets.count(b"\x0d\x0a")
            and octets[:3] != b"\xef\xbb\xbf", "")

# Un fichier livre ne renvoie pas a une decision interne : le partenaire n'a ni la
# decision ni son auteur. La regle s'ecrit elle-meme, sans l'autorite qui l'a prise.
# (Ce fichier-ci est lu aussi : le motif ci-dessous ne se trouve pas lui-meme, le `b` de
# `\b` precedant le mot.)
for rel, texte in sorted(TEXTES_DU_SKILL.items()):
    if texte is not None:
        cas("%s : aucun renvoi a une decision interne" % rel,
            not re.search(r"(?i)\barchitecte\b", texte), "")


# ----------------------------------------------------------------------------------
print("\n=== Les fixtures survivent au commit et a l'export ===")

# `*.log` est ignore par git ET exclu de l'export du plugin : une fixture `.log` n'existe
# que sur le poste qui l'a ecrite, et les cas qui la lisent tombent apres commit ou chez
# le partenaire. Liste BLANCHE plutot que copie des deux listes noires : une copie
# deriverait sans bruit, une liste blanche refuse ce qu'elle ne connait pas.
EXTENSIONS_FIXTURES = (".sql", ".txt")
DOSSIER_FIXTURES = os.path.join(SKILL, "tests", "fixtures")
for f in sorted(os.listdir(DOSSIER_FIXTURES)):
    cas("fixtures/%s : extension conservee par le commit et par l'export" % f,
        f.lower().endswith(EXTENSIONS_FIXTURES), "extension hors %r" % (EXTENSIONS_FIXTURES,))
# Et chaque fixture qu'une suite nomme existe : apres un export, c'est ce cas qui dit ce
# qui manque, au lieu de cas qui tombent sur un JSON vide.
_suite = lire("tests", "test_parse_synchro.py")
_nommees = ({n for n in re.findall(r'\bfixture\("([^"]+)"\)', _suite)}
            | {n + ".journal.txt" for n in re.findall(r'\bjournal\("([^"]+)"\)', _suite)})
cas("test_parse_synchro.py : nomme au moins une fixture (le controle suivant mesure)",
    len(_nommees) >= 10, "%d" % len(_nommees))
for n in sorted(_nommees):
    cas("fixtures/%s : nommee par la suite, et presente" % n,
        os.path.isfile(os.path.join(DOSSIER_FIXTURES, n)), "")


# --- ce que deux synchros REELLES ont etabli (2026-09-28) ---------------------------
# La page affirmait que la source du delta etait l'instruction DDL, et que --changes
# voyait la table _oldcolumns. Les deux scripts reels ne portent AUCUN SQL, et le script
# du retrait ne mentionne pas la sauvegarde. Ces cas refusent le retour de ces phrases.
rap = plat(RAPPORT)
cas("synchro-report : les drapeaux sont la SEULE source sur un artefact reel",
    "ces drapeaux sont la SEULE source" in rap
    and "la source de verite reste l'instruction DDL" not in rap, "")
cas("synchro-report : la sauvegarde _oldcolumns ne se voit qu'en base",
    "Elle ne se voit qu'en base." in rap
    and "--changes` la rattache donc a sa table d'origine" not in rap, "")


# --- ce que quatre synchros REELLES ont etabli (2026-09-29) ---------------------------
# Une colonne modifiee reconstruit la table et n'est pas nommee ; `ifCreateFile` /
# `ifDropFile` ne disent pas CREATE / DROP TABLE ; un `<champ>` porte une liste. Et
# SKILL.md portait encore deux phrases que la page de reference avait corrigees.
sk = plat(SKILL_MD)
for nom, texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT)):
    cas("%s : une colonne modifiee est annoncee BLOQUANTE" % nom,
        re.search(r"`bloquant` \|[^\n]*colonne modifiee", texte), "")
    # Mesure du 2026-09-29 : la troncature n'est plus une inconnue -- une recopie
    # echouee a ete validee et a vide la table. La phrase « non mesure » est refusee.
    cas("%s : ne dit plus que la troncature n'est pas mesuree" % nom,
        "qu'une reduction tronque des donnees n'est pas mesure" not in plat(texte), "")
    cas("%s : une erreur SQL du journal est annoncee BLOQUANTE" % nom,
        re.search(r"`bloquant` \|[^\n]*erreur SQL du journal", texte), "")
    cas("%s : l'erreur n'est ecrite que dans le journal" % nom,
        "n'est ecrite que dans le **journal**" in plat(texte), "")
    cas("%s : ne relancer aucune synchro avant d'avoir remis les lignes de _old" % nom,
        re.search(r"(?i)ne relancer aucune synchro\*{0,2} avant d'avoir remis les lignes",
                  plat(texte)), "")
    cas("%s : ne dit plus que le parseur ne lit que le DDL" % nom,
        "Le parseur ne lit que le DDL" not in plat(texte), "")
cas("SKILL.md : le CHECKPOINT nomme la colonne modifiee",
    any("colonne modifiee" in plat(c)
        for c in re.findall(r"(?s)> \*\*CHECKPOINT.*?(?=\n\n)", SKILL_MD)), "")
cas("SKILL.md : la table RECONSTRUITE est dite",
    "la synchro **reconstruit la table**" in sk, "")
# verify_synchro compte les lignes et cherche <TABLE>_old depuis le 2026-09-29 : les
# pages ne doivent plus dire le contraire, et la page de verification doit porter les
# deux controles et leurs anomalies.
for nom, texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT)):
    cas("%s : ne dit plus que verify_synchro ne compte pas les lignes" % nom,
        "ne compte pas les lignes" not in plat(texte), "")
cas("verify : le controle du nombre de lignes est documente, et sa source dite",
    "### 4. Le nombre de lignes" in VERIF and "sys.partitions" in VERIF
    and "**approximatif**" in VERIF, "")
cas("verify : la reconstruction inachevee <TABLE>_old est documentee",
    "### 5. La reconstruction inachevee -- `<TABLE>_old`" in VERIF, "")
for cle, bloquant in (("lignes_perdues", "oui"), ("reconstruction_inachevee", "oui"),
                      ("info_table_vide", "non")):
    cas("verify : %s figure dans la table des anomalies (bloquant : %s)" % (cle, bloquant),
        re.search(r"\| `%s` \| %s \|" % (cle, bloquant), VERIF), "")
# La copie des dictionnaires en retard : ecrit LIMITE au cas d'une erreur SQL sautee puis
# validee -- une synchro qui echoue ne recopie normalement pas les dictionnaires --, et
# sans chemin en dur : c'est un parametre de la base declaree dans Harmony.
cas("rapport : la copie en retard est dite, LIMITEE a l'erreur sautee puis validee",
    "**Pas quand une erreur SQL est sautee puis validee**" in rap
    and "les deux restent d'accord" in rap, "")
cas("rapport : le chemin de la copie est un parametre de la base, resolu par un skill",
    "un parametre de la base, jamais un chemin fixe" in rap
    and "`understanding-integrator-workspace`" in rap, "")
cas("rapport et SKILL.md : aucun chemin de copie ecrit en dur",
    not re.search(r"(?i)[a-z]:[\\/]divalto[\\/]\w+[\\/]\w+\.dhsd", RAPPORT + SKILL_MD)
    and "/divalto/<base>" not in RAPPORT + SKILL_MD, "")
cas("SKILL.md : la copie en retard est dite, dans ce cas seulement",
    "Dans ce cas-la seulement, la copie des dictionnaires" in sk, "")
cas("SKILL.md : la table VIDEE par une recopie echouee est dite",
    "La table sort **vide**" in sk, "")
cas("SKILL.md : --changes se lance sur le JOURNAL, pas sur le script",
    'DhOdbcConfigSql.log" --changes' in SKILL_MD
    and 'DhOdbcConfigSqlScript.sql" --changes' not in SKILL_MD, "")
cas("SKILL.md : le CHECKPOINT nomme l'erreur SQL du journal",
    any("erreur SQL du journal" in plat(c)
        for c in re.findall(r"(?s)> \*\*CHECKPOINT.*?(?=\n\n)", SKILL_MD)), "")
cas("rapport : la recopie echouee et validee est decrite pas a pas",
    "### Une erreur SQL n'arrete pas la synchro" in RAPPORT
    and "la table est **vide**" in rap, "")
cas("SKILL.md : ne dit plus que --changes rattache _oldcolumns a sa table",
    "le mode la rattache a sa table d'origine" not in sk, "")
cas("rapport : le delta n'est plus dit sans reconstruction -- l'exception est ecrite",
    "et sauf **colonne modifiee**" in rap, "")
cas("rapport : un seul <champ> porte toutes les colonnes, separees par ;",
    "**un seul** `<champ>` porte toutes les colonnes de l'action, separees par `;`" in rap,
    "")
cas("rapport : ifCreateFile / ifDropFile ne veulent pas dire CREATE / DROP TABLE",
    "ne veulent **pas** dire CREATE / DROP TABLE" in rap, "")
# Une reconstruction SEULE (recopie + index recrees) rendait `ok` : c'est pourtant la
# recopie qui a vide la table dans le cas mesure.
for nom, texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT)):
    cas("%s : une table reconstruite est annoncee BLOQUANTE" % nom,
        re.search(r"`bloquant` \|[^\n]*table reconstruite", texte), "")
cas("rapport : la coherence se juge BLOC PAR BLOC, et l'avertissement nomme sa table",
    re.search(r"(?i)bloc par bloc", plat(section(RAPPORT, "`incoherent`")))
    and re.search(r"(?i)nomme sa table", plat(section(RAPPORT, "`incoherent`"))), "")


# ----------------------------------------------------------------------------------
print("\n=== Etape 3 : ce que dit chaque sortie, et ce qu'on en fait ===")

# #630 : `-output` peut ne RIEN ecrire (mesure du 2026-09-29) -- un exit 2 ne dit
# rien de la synchro. Et « relancer »
# sans condition contredisait « ne relancer aucune synchro » apres une recopie echouee.
cas("SKILL.md (etape 3) : exit 2 = rapport absent ou vide -> ne rien conclure, lire le "
    "journal, prouver en base",
    re.search(r"(?i)absent ou vide", plat(ETAPE3))
    and re.search(r"(?i)ne rien conclure", plat(ETAPE3))
    and "DhOdbcConfigSql.log" in ETAPE3
    and re.search(r"(?i)(?:e|é)tape 4", plat(ETAPE3)), "")
cas("SKILL.md : plus de 'corriger et relancer' inconditionnel",
    "corriger les erreurs et relancer" not in plat(SKILL_MD), "")
cas("SKILL.md (etape 3) : exit 1 -> lire le delta AVANT toute relance",
    re.search(r"(?i)\| exit 1 \|[^\n]*lire le delta \*\*avant\*\* toute relance", ETAPE3), "")
# Mutation : retirer l'etape 4 -> ce cas tombe (aucun cas ne la gardait).
ETAPE4 = section(SKILL_MD, "Etape 4")
cas("SKILL.md : l'etape 4 prouve en base et nomme ses controles (lignes, <TABLE>_old)",
    "verify_synchro.py" in ETAPE4 and "--lignes-avant" in ETAPE4
    and "<TABLE>_old" in ETAPE4, "")


# ----------------------------------------------------------------------------------
print("\n=== --changes lit le journal ou le script, jamais le rapport -output ===")

# Le rapport -output ne porte aucun delta : `--changes` le lisait « ok, exit 0 », le zero
# muet. Il le refuse desormais (exit 2) ; aucune page ne doit plus l'annoncer en entree.
ligne_scripts = [l for l in SKILL_MD.splitlines()
                 if l.startswith("| `parse_synchro.py --changes`")]
cas("SKILL.md (scripts) : l'entree de --changes n'annonce plus le rapport (.txt)",
    ligne_scripts and ".txt" not in ligne_scripts[0], "%r" % ligne_scripts)
cas("SKILL.md (exit codes) : --changes sort en 2 sur ce qui n'est ni journal ni script",
    re.search(r"(?i)ni un journal ni un script d'audit", plat(SKILL_MD)), "")
cas("rapport : l'usage de --changes n'annonce plus le rapport -output",
    not re.search(r"--path <rapport", RAPPORT), "")
cas("evals : aucune action ne passe le rapport a --changes",
    not re.search(r"--path <rapport", json.dumps(EVALS, ensure_ascii=False)), "")


# ----------------------------------------------------------------------------------
print("\n=== La base a confronter est celle qu'on VISAIT ===")

# #1039 : la synchro est partie sur la base de l'environnement actif. Verifier « la base
# du journal » confirme l'erreur au lieu de la trouver.
cas("SKILL.md (parsing) : --database est la base VISEE, et DATABASE= lui est compare",
    "--database <base visee>" in parsing
    and re.search(r"(?i)si `?DATABASE=`? diff(?:e|è)re de la base vis(?:e|é)e",
                  plat(parsing)), "")
# #1039 : le defaut etait de faire verifier la base du JOURNAL. Une page qui dit « la base
# visee, c'est-a-dire celle du journal » remet le defaut tout en gardant le mot « visee ».
for _nom, _texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT), ("verify", VERIF)):
    _p = [p for p in phrases(_texte)
          if re.search(r"(?i)--database", p)
          and re.search(r"(?i)DATABASE=|journal", p)
          and not re.search(r"(?i)pas celle|differe|diff(?:e|è)re|comparer|confronter", p)]
    cas("%s : aucune phrase ne fait de --database la base que le journal designe" % _nom,
        not _p, "%r" % _p[:2])
cas("rapport (colonne qui manque) : comparer DATABASE= a la base visee",
    re.search(r"(?i)si `?DATABASE=`? diff(?:e|è)re de la base vis(?:e|é)e",
              plat(section(RAPPORT, "La colonne attendue manque"))), "")
cas("evals : la confirmation en base vise la base VOULUE",
    "--database <base visee>" in actions("mauvais-environnement-silencieux"), "")


# ----------------------------------------------------------------------------------
print("\n=== Les DDL et les erreurs SQL : c'est le JOURNAL qu'on lit ===")

cas("rapport : ne renvoie plus au script pour les DDL reellement executees",
    not re.search(r"(?i)DDL r(?:e|é)ellement ex(?:e|é)cut\w+ sont dans[^.]*Script\.sql",
                  plat(RAPPORT)), "")
cas("evals (rapport-sans-ddl) : fait lire le JOURNAL, pas le script",
    "DhOdbcConfigSql.log" in actions("rapport-sans-ddl")
    and not re.search(r"(?i)appliqu\w+ sont dans[^|]*Script\.sql",
                      actions("rapport-sans-ddl")), "")
cas("evals : aucune action ne passe le script a --changes pour les DDL",
    "DhOdbcConfigSqlScript.sql --changes" not in json.dumps(EVALS, ensure_ascii=False)
    and "Script.sql --changes" not in json.dumps(EVALS, ensure_ascii=False), "")
cas("evals (pre-vol) : l'atelier est le SEUL vrai apercu ; le delta precedent n'est plus "
    "un pre-vol",
    re.search(r"(?i)seul vrai aper(?:c|ç)u", actions("pre-vol-avant-application"))
    and re.search(r"(?i)atelier", actions("pre-vol-avant-application"))
    and not re.search(r"(?i)pre-vol sur le DELTA", actions("pre-vol-avant-application")), "")
APERCU = section(RAPPORT, "Apercu avant application")
cas("rapport (apercu) : le delta precedent n'est plus donne pour un pre-vol",
    "pour s'en servir en pre-vol" not in plat(RAPPORT)
    and re.search(r"(?i)n'annonce pas la prochaine", plat(APERCU)), "")
cas("rapport (apercu) : l'atelier, seul vrai apercu avant application",
    re.search(r"(?i)seul vrai aper(?:c|ç)u avant application", plat(APERCU))
    and "*Projet > Synchroniser la BDD*" in APERCU, "")


# ----------------------------------------------------------------------------------
print("\n=== <TABLE>_old : bloquante quand les faits portent la cause ===")

# Toute `<TABLE>_old` etait bloquante, avec l'ordre de reinjecter ses lignes -- une copie
# manuelle d'il y a un an aussi. La regle venait d'une seule mesure (table vide + _old).
VERIF5 = section(VERIF, "5. La reconstruction inachevee")
cas("verify : <TABLE>_old bloquante si datee de cette synchro, ou table videe / lignes "
    "perdues ; sinon information",
    "--since" in VERIF5 and re.search(r"(?i)\bvide\b", plat(VERIF5))
    and "info_old_non_rattachee" in VERIF5, "")
cas("verify : info_old_non_rattachee figure dans la table des anomalies (bloquant : non)",
    re.search(r"\| `info_old_non_rattachee` \| non \|", VERIF), "")
for nom, texte in (("SKILL.md", SKILL_MD), ("rapport", RAPPORT)):
    cas("%s : ne dit plus que toute <TABLE>_old est bloquante sans condition" % nom,
        not re.search(r"(?i)une `<TABLE>_old` rest(?:e|é)e en base (?:y )?est "
                      r"(?:une anomalie|l'anomalie) bloquante", plat(texte)), "")


# ----------------------------------------------------------------------------------
print("\n=== #1034 : les colonnes que la base porte et qu'aucun dictionnaire ne declare ===")

VERIF6 = section(VERIF, "6. Les colonnes que la base porte")
cas("verify : la section documente --dictionnaire et ce qu'elle compare (le nom du champ)",
    "--dictionnaire" in VERIF6 and re.search(r"(?i)nom du champ", plat(VERIF6)), "")
for cle in ("colonnes_non_declarees", "table_absente_des_dictionnaires",
            "aucune_colonne_declaree", "champs_sans_declaration"):
    cas("verify : %s figure dans la table des anomalies (bloquant : oui)" % cle,
        re.search(r"\| `%s` \| oui \|" % cle, VERIF), "")

# Toute cle rendue par le script doit etre expliquee par la page : la table des anomalies
# est confrontee au code, pas relue. (Un code emis que rien n'explique est la classe que
# `check_partner_references` refuse a l'echelle du plugin ; ici on le voit au plus pres.)
_code = lire("scripts", "verify_synchro.py")


def codes_emis(source):
    """Les codes d'anomalie qu'un source emet, sous les TROIS formes qu'il utilise :
    `{"anomalie": "x"}`, `dict(fait, anomalie="x")` et `info["anomalie"] = "x"`.

    Une regex ne voyait que deux formes : `perte_colonnes` (forme `dict(...)`) n'etait
    confronte a aucune page -- effacer sa ligne de la table ne faisait rien tomber.
    """
    import ast
    emis = set()
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and k.value == "anomalie" and isinstance(v, ast.Constant):
                    emis.add(v.value)
        elif isinstance(n, ast.keyword):
            if n.arg == "anomalie" and isinstance(n.value, ast.Constant):
                emis.add(n.value.value)
        elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant):
            for cible in n.targets:
                if (isinstance(cible, ast.Subscript) and isinstance(cible.slice, ast.Constant)
                        and cible.slice.value == "anomalie"):
                    emis.add(n.value.value)
    return emis


# Le detecteur lui-meme est eprouve : une forme qu'il ne voit pas est un code emis sans page.
cas("codes emis : le detecteur voit les trois formes (dict litteral, dict(..., anomalie=), x[\"anomalie\"] =)",
    codes_emis('a = {"anomalie": "zz_litteral"}\nb = dict(f, anomalie="zz_kw")\nc["anomalie"] = "zz_indice"\n')
    == {"zz_litteral", "zz_kw", "zz_indice"}, "")
_emis = codes_emis(_code)
_documentes = set(re.findall(r"(?m)^\| `([a-z_]+)` \| (?:oui|non) \|", VERIF))
cas("verify : la table des anomalies en documente au moins autant que le script en emet",
    len(_emis) >= 20 and "perte_colonnes" in _emis, "%d emises" % len(_emis))
cas("verify : chaque anomalie emise par le script est documentee dans la page",
    _emis <= _documentes, "non documentees : %r" % sorted(_emis - _documentes))
# Le niveau d'un compose qui porte la colonne se tranche au 4e drapeau de Flags= (verifie dans
# l'editeur), que le script LIT : la page dit la regle de l'essai de synchro (chaque niveau non
# masque a sa colonne, la composition se deplie sous un `n`), et plus « ne le lit pas encore ».
_V6 = plat(VERIF6)
cas("verify : la page dit que le script LIT le 4e drapeau, et la regle mesuree par l'essai de synchro",
    not re.search(r"(?i)ne le lit pas encore", _V6)
    and re.search(r"(?i)le 4e drapeau, que le script lit", _V6)
    and re.search(r"(?i)Chaque niveau dont le 4e drapeau effectif n'est pas `o` a sa colonne", _V6)
    and re.search(r"(?i)essai de synchro.{0,200}?trois colonnes", _V6), "")
# Un chiffre dit AVEC QUELS dictionnaires et SUR QUELLE BASE il a ete obtenu : « aucune colonne
# signalee a tort » etait mesure sur la seule base qui n'a pas de `<TABLE>_ROWVERSION`.
_TORT = [p for p in phrases(VERIF6) if re.search(r"(?i)aucune colonne signalee a tort", p)]
cas("verify : la mesure est citee AVEC la configuration qui l'a produite",
    re.search(r"(?i)dans la configuration ci-dessus", _V6) and _TORT
    and re.search(r"(?i)sans\*{0,2} les dictionnaires du projet", _V6), "")
cas("verify : « aucune colonne signalee a tort » nomme sa base, et les DEUX bases sont mesurees",
    _TORT and all(re.search(r"base (?:du standard|d'un projet) X\.13", p) for p in _TORT)
    and re.search(r"base du standard X\.13[^.]*\*\*aucune colonne signalee a tort", _V6)
    and re.search(r"base d'un projet X\.13[^.]*\*\*aucune colonne signalee a tort", _V6), "%r" % _TORT)
_RV = [l for l in VERIF6.split("\n") if l.startswith("| `<TABLE>_ROWVERSION`")]
cas("verify : la table des regles porte <TABLE>_ROWVERSION, timestamp, son compte dans chaque base, "
    "et « un partenaire peut en avoir »",
    _RV and "timestamp" in _RV[0] and "un partenaire peut en avoir" in _RV[0]
    and re.search(r"aucune dans cette base, [\d ]+ dans la base du standard X\.13", _RV[0]), "%r" % _RV)
cas("SKILL.md (pre-vol) : la mesure nomme les deux bases, et la passe sur toutes les tables est dite",
    re.search(r"(?i)base du standard X\.13[^.]*base d'un\s+projet X\.13[^.]*aucune colonne signalee a\s+tort",
              plat(PREVOL))
    and re.search(r"(?i)toutes les tables\*{0,2}\s+d'un coup", plat(PREVOL)), "")
cas("verify : les chiffres secondaires d'une mesure non reproduite sont retires (7 819, « les deux dans 15 »)",
    "7 819" not in _V6 and "les deux dans 15" not in _V6, "")
# La demande « la base est-elle coherente avec mes dictionnaires / mes surcharges ? » doit invoquer
# le skill : la description la porte (en prose -- les declencheurs entre guillemets sont gardes
# par test_description_declencheurs.py, cas 2).
_DESC = re.search(r"(?ms)\A---\n.*?^description: >\n(.*?)^(?:\w[\w-]*:|---)", SKILL_MD)
_DESC = " ".join(_DESC.group(1).split()) if _DESC else ""
# Une comparaison de type n'a pas ete faite (les types sont montres, jamais juges) ; « en retard »
# est une deduction de la mesure (presentes dans une base, absentes de l'autre), pas une mesure.
_MDD = io.open(os.path.join(os.path.dirname(SKILL), "managing-diva-dictionaries", "reference",
                            "dhsd-5-zones.md"), encoding="utf-8").read()
cas("verify et dhsd-5-zones : ni « de meme type » ni « en retard » ; « n'a donc pas recu ... (deduit) »",
    "de meme type" not in _V6 and "en retard" not in _V6 and "en retard" not in plat(_MDD)
    and re.search(r"n'a donc pas recu ces champs des 27 dictionnaires du pack \(deduit\)", _V6)
    and re.search(r"n'a donc pas recu ces champs des 27 dictionnaires du pack \(deduit\)", plat(_MDD))
    and "de ses dictionnaires (deduit)" not in _V6 and "de ses dictionnaires (deduit)" not in plat(_MDD), "")
# La documentation (page « Champs », propriete « Masqué pour SQL ») est citee A LA LETTRE (relue au
# MCP, X.13) : elle dit « coche -> pas de colonne » et « il faut choisir » ; « non masque -> colonne »
# est l'essai de synchro, sur UN niveau. On ne lui prete pas la reciproque.
CITATION_DOC = ("« Si \"oui\", le champ n’apparaît pas dans le fichier SQL ; il n’est pas créé dans la "
                "table SQL. En effet, les Fichiers de données SQL ne connaissent pas la notion de "
                "sous-champ. Lorsqu’un champ a des sous-champs il faut choisir si c’est le champ ou les "
                "sous-champs qui doivent être définis dans la base SQL. »")
PRETE = re.compile(r"(?i)n'est pas cochee est cree|dit la regle champ par champ|le dit champ par champ"
                   r"|celle de la documentation")
cas("verify et dhsd-5-zones : la page « Champs » est citee a la lettre, et rien ne lui prete « non masque -> colonne »",
    CITATION_DOC in _V6 and CITATION_DOC in plat(_MDD)
    and not PRETE.search(_V6) and not PRETE.search(plat(_MDD))
    and not PRETE.search(plat(lire("scripts", "verify_synchro.py"))), "")
cas("verify : la regle cite la page de documentation par son titre, et l'essai pour un niveau seulement",
    re.search(r"page « Champs » de l'editeur de dictionnaire, propriete « Masqué pour SQL »", _V6)
    and re.search(r"Qu'un niveau NON masque ait sa colonne, c'est un essai de synchro qui l'a mesure", _V6)
    and re.search(r"Au-dela d'un niveau de composition, le script applique la meme regle ; l'essai n'en "
                  r"porte qu'un", _V6), "")
_V8 = plat(section(VERIF, "8. La copie deployee"))
cas("verify § 8 : `back\\` a recu la famille modifiee ET fhsql_9/10 (essai), ecrit tel quel",
    "`gtfdd_6/7.dhsd`, `gtfdd_6u/7u.dhsd`" in _V8 and "`fhsql_9/10`" in _V8
    and "n'a recu que la famille modifiee" not in _V8, "")
# `TableInsere=` : le choix du script et la mesure, sans « non verifie » dans le fichier livre.
_TI = [p for p in phrases(VERIF6) if "TableInsere=" in p and "table hote" in p]
cas("verify : TableInsere= -- le choix du script et la mesure (aucune table de la base ne departage), sans « non verifie »",
    _TI and all(not re.search(r"(?i)n'est pas verifie|non verifie", p) for p in _TI)
    and any("aucune table de la base ne departage" in p for p in _TI), "%r" % _TI)
_V7 = plat(section(VERIF, "7. Toutes les tables d'un coup"))
cas("verify § 7 : l'exit 1 de la passe globale est explique (homonyme CALENDRIER bloquant, ou lire les non concluantes)",
    re.search(r"\*\*Ce que veut dire l'exit 1\.\*\*", _V7) and "CALENDRIER" in _V7
    and "aucune_colonne_declaree" in _V7 and "tables_non_concluantes" in _V7, "")
cas("SKILL.md (description) : la confrontation de la base aux dictionnaires et la demande de coherence la declenchent",
    re.search(r"confronte la base a ses dictionnaires et a leurs\s+surcharges", _DESC)
    and re.search(r"coherente avec ses dictionnaires ou ses surcharges", _DESC), _DESC[-300:])
cas("verify : la configuration prescrite est ecrite avant les chiffres",
    0 <= plat(VERIF6).find("dictionnaire standard qui declare la table")
    < plat(VERIF6).find("aucune colonne signalee a tort"), "")
cas("verify : une table que les dictionnaires ne portent pas rend la comparaison NON "
    "concluante, pas la liste de toutes ses colonnes",
    re.search(r"(?i)non concluante?", plat(VERIF6)), "")
# Regle « rien de non confirme » : ce que la synchro fait d'une colonne qu'aucun dictionnaire n'a
# jamais declaree n'est pas mesure ; le recit d'un partenaire ne s'ecrit pas, meme attribue. Ce qui
# est mesure (essai de synchro) : un champ que le dictionnaire ne declare plus est retire par la
# synchro suivante (DROP COLUMN), ses donnees archivees dans <TABLE>_oldcolumns.
_RAP_SEC = plat(section(RAPPORT, "Un champ que le dictionnaire ne declare plus"))
cas("rapport : le retrait d'un champ que le dictionnaire ne declare plus est ecrit comme mesure par l'essai",
    re.search(r"(?i)essai de synchro", _RAP_SEC) and "ne declare plus" in _RAP_SEC
    and "DROP COLUMN" in _RAP_SEC and "_oldcolumns" in _RAP_SEC and "conteneur" in _RAP_SEC, _RAP_SEC[:200])
_RECIT = re.compile(r"(?i)supprimee? (?:au synchroauto|par (?:un `?synchroauto|la synchro) suivant)|"
                    r"peut partir|synchro suivante peut supprimer|mesure rapportee par un partenaire|"
                    r"declaree dans aucun dictionnaire du poste")
_SCRIPT = lire("scripts", "verify_synchro.py")
cas("le recit du partenaire (colonne jamais declaree supprimee, « peut partir ») n'est plus ecrit, ni dans les pages ni dans le script",
    not [n for n, tx in list(PAGES.items()) + [("verify_synchro.py", _SCRIPT)] if _RECIT.search(plat(tx))],
    "%r" % [(n, _RECIT.search(plat(tx)).group(0)) for n, tx in list(PAGES.items()) + [("verify_synchro.py", _SCRIPT)]
            if _RECIT.search(plat(tx))])
# Meme regle, la forme generale : une regle « rapportee par un partenaire » et non verifiee (la
# convention d'index sur 15 index, les preconditions fonctionnelles, la question du programme, les
# codes retour) ne s'ecrit pas. Chacune est desormais mesuree (deux bases X.13, l'objet installe),
# citee de la documentation Divalto, ou retiree -- et la regle d'unicite, refutee par la mesure,
# est ecrite dans le sens de la mesure.
_OUI_DIRE = re.compile(r"(?i)rapport(?:e|é)e?s? par (?:un|le|des) partenaires?|selon le (?:meme |même )?partenaire|"
                       r"cit(?:e|é)s par un partenaire")
cas("aucune regle n'est plus donnee « rapportee par un partenaire », ni dans les pages ni dans le script",
    not [n for n, tx in list(PAGES.items()) + [("verify_synchro.py", _SCRIPT)] if _OUI_DIRE.search(plat(tx))],
    "%r" % [(n, _OUI_DIRE.search(plat(tx)).group(0)) for n, tx in list(PAGES.items()) + [("verify_synchro.py", _SCRIPT)]
            if _OUI_DIRE.search(plat(tx))])
# Meme regle : ce qu'un partenaire faisait ou ecrivait n'est pas une source. La commande
# qu'employait celui de #1039, la formule de #1014 (« sans filtre ni fill factor », que la mesure
# dement pour les index de type 4) ne s'ecrivent plus ; le mecanisme mesure reste.
_PRATIQUE = re.compile(r"(?i)qu'emploie le\s+partenaire|partenaire de #\d+|sans filtre ni fill factor")
_PRAT_TEXTES = list(PAGES.items()) + [("verify_synchro.py", _SCRIPT), ("evals.json", lire("evals.json"))]
cas("la pratique ou la formule d'un partenaire (#1039, #1014) n'est plus ecrite, ni dans les pages ni dans le script",
    not [n for n, tx in _PRAT_TEXTES if _PRATIQUE.search(plat(tx))],
    "%r" % [(n, _PRATIQUE.search(plat(tx)).group(0)) for n, tx in _PRAT_TEXTES if _PRATIQUE.search(plat(tx))])
_IDX = plat(VERIF)
cas("verify : la convention d'index est mesuree (deux bases), et l'unicite n'est plus a reporter en unique:",
    re.search(r"244 index sur 244", _IDX) and re.search(r"Ne pas ecrire `unique:` pour un index du dictionnaire", _IDX)
    and re.search(r"les 243 index filtres de chaque base sont des index de type 4", _IDX)
    and "c'est elle qu'on reporte en `unique:`" not in _IDX
    and not re.search(r"(?i)unique:INDEX_", VERIF + SKILL_MD), "")
# Un exemple `--index "unique:..."` menait a une anomalie bloquante a tort (mesure par le script
# reel : un index pose a la main sort `index_casse_divergente` et `index_ordre_divergent`, un index
# du dictionnaire en `unique:` sort `index_unicite_divergente`).
cas("verify : aucun exemple `--index \"unique:...\"`, et la page dit qu'un index pose a la main ne s'y verifie pas",
    not re.search(r'--index "unique:', VERIF + SKILL_MD)
    and re.search(r"Un index pose a la main ne s'y verifie pas", _IDX), "")
# L'eval et la page du rapport suivent les pages : ni declencheur suppose, ni « non verifie » sur la
# fiche FHSQL, que la documentation Divalto donne.
cas("evals (pre-check) : la precondition 1 est celle de la documentation (connexion dans XPSQL), plus « type SQL »",
    "connexion a la base configuree dans XPSQL" in actions("pre-check-avant-de-promettre")
    and "declaree de type SQL" not in actions("pre-check-avant-de-promettre"), "")
cas("rapport : la fiche FHSQL est une cause donnee par la documentation, plus « possible (non verifie) »",
    re.search(r"\*\*Troisieme cause\*\* : la fiche FHSQL", RAPPORT)
    and "Troisieme cause possible** (non verifie)" not in RAPPORT, "")


# ----------------------------------------------------------------------------------
print("\n=== Ce que les pages affirment se mesure ===")

cas("verify : 'seul --table entre dans le texte SQL' n'est plus affirme",
    "Seul `--table` entre dans le texte SQL" not in VERIF, "")
cas("prerequisites : le piege d'accent est illustre AVEC l'accent (developpement accentue)",
    "développement" in section(PREREQ, "5. Script .ps1"), "")
cas("evals (synchro-ok) : le profil accentue de l'exemple est rendu (developpement accentue)",
    "développement" in EVALS["synchro-ok"]["prompt"], "")
cas("rapport : [TOTAL_ERRORS]N n'est plus dit 'en fin de rapport'",
    "en fin de rapport" not in plat(RAPPORT), "")


def porte_du_sql(texte):
    """Un script d'audit porte-t-il une instruction, hors des commentaires `/* ... */` ?"""
    hors = re.sub(r"(?s)/\*.*?\*/", "", texte)
    return bool(re.search(r"(?im)^\s*(?:ALTER|CREATE|DROP|INSERT|SET|EXEC)\b", hors))


REELS = sorted(f for f in os.listdir(DOSSIER_FIXTURES)
               if f.startswith("audit-reel-") and f.endswith(".sql"))
SANS_SQL = [f for f in REELS if not porte_du_sql(
    io.open(os.path.join(DOSSIER_FIXTURES, f), encoding="iso-8859-1").read())]
cas("fixtures : au moins huit scripts reels (le compte suivant mesure)", len(REELS) >= 8,
    "%d" % len(REELS))
# Trois comptes differents pour la meme affirmation (six, trois, deux) : le seul qui
# vaille est celui des captures conservees -- on le recalcule.
cas("rapport : le compte des scripts reels sans SQL est celui des fixtures (%d sur %d)"
    % (len(SANS_SQL), len(REELS)),
    re.search(r"Mesure sur %d scripts reels" % len(REELS), plat(RAPPORT))
    and re.search(r"%d ne portent aucune instruction SQL" % len(SANS_SQL), plat(RAPPORT)), "")


def commandes_synchroauto(texte):
    """Les commandes `xwin7 -action synchroauto ...` des blocs de code, continuations recollees."""
    cmds = []
    for bloc in blocs_code(texte):
        for ligne in re.sub(r"`[ \t]*\n[ \t]*", " ", bloc).split("\n"):
            if "-action synchroauto" in ligne:
                cmds.append(ligne.strip())
    return cmds


# Le rapport `-output` n'a ete ecrit qu'avec son chemin entre de VRAIS guillemets (un essai avec
# le chemin nu : aucun fichier ; les essais avec : un fichier). Le fait est mesure une fois -- la
# cause n'est pas isolee. Et sous PowerShell, `-output "$LogSynchro"` n'envoie AUCUN guillemet a
# xwin7 quand le chemin n'a pas d'espace : la premiere correction (guillemets dans la source)
# n'a donc rien change a ce que xwin7 recoit. Le cas ci-dessous EXECUTE la ligne de la page.
CMDS_SYNCHRO = [c for t in (SKILL_MD, PREREQ) for c in commandes_synchroauto(t)]
cas("synchroauto : les pages portent au moins trois commandes (le cas suivant les parcourt)",
    len(CMDS_SYNCHRO) >= 3, "%d" % len(CMDS_SYNCHRO))
cas("synchroauto : chaque commande passe `-output $Sortie` (le chemin AVEC ses guillemets ecrits)",
    all(re.search(r"-output\s+\$Sortie\b", c) for c in CMDS_SYNCHRO),
    "; ".join(c[:90] for c in CMDS_SYNCHRO if not re.search(r"-output\s+\$Sortie\b", c)))


def _blocs_synchroauto():
    return [(nom, b) for nom, t in (("SKILL.md", SKILL_MD), ("synchro-prerequisites.md", PREREQ))
            for b in blocs_code(t) if "-action synchroauto" in b]


_BLOCS = _blocs_synchroauto()
_DEF_SORTIE = re.compile(r"(?m)^[ \t]*(\$Sortie = .+)$")
_MANQUE = []
for _nom, _b in _BLOCS:
    _d = _DEF_SORTIE.search(_b)
    _a = _b.find("-action synchroauto")
    _r = _b.find("Remove-Item $LogSynchro")
    if not (_d and _d.start() < _a):
        _MANQUE.append("%s : `$Sortie` non defini avant synchroauto" % _nom)
    if not (0 <= _r < _a):
        _MANQUE.append("%s : le rapport n'est pas supprime avant synchroauto" % _nom)
cas("synchroauto : chaque bloc supprime l'ancien rapport ET definit `$Sortie` avant de lancer (#630)",
    len(_BLOCS) >= 3 and not _MANQUE, "%d blocs ; %s" % (len(_BLOCS), " | ".join(_MANQUE)))


def _ligne_de_commande_recue(chemin_rapport, ligne_sortie):
    """Ce que recoit un executable quand PowerShell 5.1 execute LA ligne `$Sortie = ...` de la page.

    Rend (ligne de commande brute, None), ou (None, raison) quand PowerShell n'est pas mesurable.
    """
    import shutil
    import subprocess
    import tempfile
    ps = shutil.which("powershell")
    if not ps:
        return None, "powershell.exe introuvable"
    tmp = tempfile.mkdtemp(prefix="sc025_ps_")
    try:
        cl = os.path.join(tmp, "cl.py")
        with io.open(cl, "w", encoding="utf-8") as f:
            f.write("import ctypes\n"
                    "ctypes.windll.kernel32.GetCommandLineW.restype = ctypes.c_wchar_p\n"
                    "print(ctypes.windll.kernel32.GetCommandLineW())\n")
        ps1 = os.path.join(tmp, "t.ps1")
        with io.open(ps1, "w", encoding="utf-8-sig") as f:
            f.write("$LogSynchro = '%s'\n%s\n& '%s' '%s' -output $Sortie -outputall\n"
                    % (chemin_rapport, ligne_sortie, sys.executable, cl))
        r = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=120)
        return (r.stdout or "").strip(), (r.stderr.strip() or None if r.returncode else None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


_LIGNES_SORTIE = sorted({m.group(1).strip() for _, b in _BLOCS for m in [_DEF_SORTIE.search(b)] if m})
cas("synchroauto : les blocs definissent `$Sortie` de la MEME facon (une seule ligne a mesurer)",
    len(_LIGNES_SORTIE) == 1, "%r" % _LIGNES_SORTIE)
for _chemin in (r"C:\divalto\Log\Synchro.txt", r"C:\mes documents\Log\Synchro.txt"):
    _recu, _err = _ligne_de_commande_recue(_chemin, _LIGNES_SORTIE[0] if _LIGNES_SORTIE else "")
    cas("synchroauto : ce que xwin7 RECOIT porte le chemin entre VRAIS guillemets (%s)" % _chemin,
        _recu is not None and not _err and ('-output "%s" -outputall' % _chemin) in _recu,
        "recu=%r ; erreur=%r" % (_recu, _err))

_RAPPORT_PLAT = plat(RAPPORT)
cas("rapport : la mesure est ecrite AVEC sa limite (chemin nu : aucun fichier ; un seul essai ; cause non isolee)",
    re.search(r"chemin \(sans espace\) tel quel[^.]*\*\*nu\*\* n'a ecrit aucun fichier", _RAPPORT_PLAT)
    and re.search(r"n'est pas isolee \(un seul essai avec le chemin nu\)", _RAPPORT_PLAT), "")
cas("rapport : la page dit que, sous PowerShell, les guillemets de la source n'arrivent PAS a xwin7 (mesure)",
    re.search(r"n'envoie aucun guillemet a xwin7 quand le chemin n'a pas d'espace", _RAPPORT_PLAT)
    and re.search(r"ecrivent donc les guillemets \*\*dans la valeur\*\*", _RAPPORT_PLAT), "")
_FAMILLE_FAUSSE = re.compile(r"(?i)les commandes du skill quotent|quot(e|ent) ce chemin|"
                             r"chemin de `?-output`? (est|reste) (entre )?guillemet")
cas("aucune page ne redit que `-output \"$LogSynchro\"` suffit (famille de la premiere correction)",
    not [n for n, tx in PAGES.items() if _FAMILLE_FAUSSE.search(plat(tx))],
    str([n for n, tx in PAGES.items() if _FAMILLE_FAUSSE.search(plat(tx))]))
_SKILL_PLAT = plat(SKILL_MD)
cas("SKILL.md et le rapport disent qu'un rapport RESTE d'une synchro precedente se lit comme le nouveau (#630)",
    re.search(r"rapport d'une synchro \*\*precedente\*\* est reste au meme chemin.{0,60}success: true", _SKILL_PLAT)
    and re.search(r"rapport \*\*reste d'une synchro precedente\*\* au meme chemin.{0,160}success: true", _RAPPORT_PLAT),
    "")

# #1039 : la cible attendue se DONNE au script, la page dit ce que chaque verdict veut dire.
_ATTESTE = plat(section(SKILL_MD, "Ce que `[TOTAL_ERRORS]0` n'atteste PAS"))
cas("SKILL.md : la section « n'atteste PAS » donne --base-attendue comme comparaison faite pour vous (#1039)",
    len(_ATTESTE) > 300 and "--changes --base-attendue <base visee>" in _ATTESTE
    and re.search(r"un ecart sort `bloquant` \(exit 1\)", _ATTESTE)
    and re.search(r"aucune base sort `incoherent`", _ATTESTE)
    and re.search(r"jamais un accord", _ATTESTE), _ATTESTE[:200])
_LIGNE_CHANGES = [l for l in SKILL_MD.splitlines() if l.startswith("| `parse_synchro.py --changes`")]
cas("SKILL.md : les deux tables de scripts portent l'option et son effet sur le code de sortie (#1039)",
    len(_LIGNE_CHANGES) == 2 and "--base-attendue <base>" in _LIGNE_CHANGES[0]
    and "base_attendue" in _LIGNE_CHANGES[0]
    and "autre que celle visee" in _LIGNE_CHANGES[1] and "sans `--changes`" in _LIGNE_CHANGES[1],
    "%d lignes" % len(_LIGNE_CHANGES))


# ----------------------------------------------------------------------------------
print("\n=== Enonces inversibles SANS qu'aucun cas ne tombe ===")

# Chacune de ces phrases (pages et evals), INVERSEE, laissait toutes les suites
# vertes. Chaque ancre garde la phrase.
_PLAT = {n: plat(tx) for n, tx in PAGES.items()}
ANCRES = [
    ("SKILL.md", r"\*\*`fhsqldivalto\.dhfi` n'est PAS une precondition\.\*\*", "#984 : fhsqldivalto n'est pas une precondition"),
    ("SKILL.md", r"\*\*authentification Windows uniquement\*\* \(`-E`\)", "verify : authentification Windows uniquement"),
    ("SKILL.md", r"`--server` et `--database` sont \*\*obligatoires et sans valeur par defaut\*\*", "verify : --server/--database obligatoires"),
    ("SKILL.md", r"\| `verify_synchro\.py` \| aucune anomalie \| anomalies trouvees \| verification impossible "
                 r"\(arguments, dictionnaire, sqlcmd, connexion\) \|", "verify : sens des trois codes de sortie"),
    ("SKILL.md", r"puis \*\*`<TABLE>_ID` en DERNIERE position\*\*", "index : <TABLE>_ID en derniere position"),
    ("SKILL.md", r"nom SQL = \*\*nom du dictionnaire en MAJUSCULES\*\*", "index : nom SQL en MAJUSCULES"),
    ("SKILL.md", r"\*\*Ne jamais annoncer au collaborateur que la synchro est lancable en CLI avant d'avoir passe cette liste\.\*\*",
     "pre-check : ne jamais annoncer la CLI avant"),
    ("SKILL.md", r"\*\*Une colonne modifiee est bloquante : elle peut vider la table\.\*\*", "#1034 : colonne modifiee bloquante"),
    ("reference/synchro-prerequisites.md", r"qui \*\*ping `xpsqlsynchro\.dhop`\*\*\. Les deux doivent etre presents et demarrables",
     "pre-check : deux programmes de synchro, les deux requis"),
    ("reference/verify-in-base.md", r"\*\*colonnes de la cle puis `<TABLE>_ID` en DERNIERE position\*\*", "index : <TABLE>_ID en derniere position (page verify)"),
    ("reference/verify-in-base.md", r"\*\*`-E` obligatoire\.\*\*", "verify : -E obligatoire"),
    ("reference/synchro-report.md", r"`parse_synchro\.py` sort en 2", "#630 : rapport absent -> sortie 2"),
    ("reference/synchro-report.md", r"Ligne 1 de `C:\\divalto\\DivaltoLog\\DhOdbcConfigSql\.log` :", "#1039 : la base est en clair ligne 1 du journal"),
]
for _page, _motif, _nom in ANCRES:
    cas("%s : %s" % (_page, _nom), re.search(_motif, _PLAT[_page]), _motif[:70])

_EVALS_ANCRES = [
    ("synchro-ok", r"-select_environment AVANT synchroauto \(forme nominale\)", "#1039 : forme nominale"),
    ("synchro-ok", r"pre-vol sur toute base .{0,200}CHECKPOINT bloquant avant de lancer en CLI", "#1034 : pre-vol et checkpoint bloquant"),
    ("synchro-ok", r"Supprimer l'ancien rapport, puis lancer xwin7 -action synchroauto .{0,120}guillemets ECRITS", "#630 : rapport vierge et guillemets ecrits"),
    ("synchro-ok", r"Lire le delta de CETTE synchro dans le journal \(parse_synchro\.py --changes --base-attendue <base visee>\)", "#1034/#1039 : delta de cette synchro, base visee"),
    ("synchro-ok", r"Demander l'accord du collaborateur avant de lire la base", "regle de joignabilite SQL : accord avant de lire la base"),
    ("synchro-erreurs", r"Lire le delta de la synchro dans le journal \(parse_synchro\.py --changes\) AVANT de proposer une relance", "#1034 : delta avant toute relance"),
    ("pre-check-avant-de-promettre", r"Ne PAS presenter fhsqldivalto\.dhfi comme une precondition", "#984 : fhsqldivalto n'est pas une precondition"),
    ("pre-vol-avant-application", r"CHECKPOINT BLOQUANT avant de lancer en CLI, sur toute base", "#1034 : checkpoint bloquant sur toute base"),
    ("synchro-table-videe", r"Ne relancer AUCUNE synchro avant d'avoir remis les lignes de <TABLE>_old dans <TABLE>", "#1034 : ne relancer aucune synchro"),
    ("mauvais-environnement-silencieux", r"Passer --base-attendue <base visee> a parse_synchro\.py --changes", "#1039 : --base-attendue"),
    ("mauvais-environnement-silencieux", r"Ne PAS presenter -select_environment comme une preuve", "#1039 : -select_environment n'est pas une preuve"),
    ("rapport-absent-ou-perime", r"Ne rien conclure d'un rapport absent, vide ou plus ancien que le lancement", "#630 : rapport absent, vide ou perime"),
    ("rapport-absent-ou-perime", r"Ne PAS affirmer que des guillemets dans la source PowerShell suffisent", "#630 : les guillemets de la source ne suffisent pas"),
    ("coherence-base-dictionnaires", r"Proposer verify_synchro\.py SANS --table, avec le standard et sa surcharge en --dictionnaire",
     "coherence base / dictionnaires : la passe sur toutes les tables"),
    ("coherence-base-dictionnaires", r"sans choisir a la place du developpeur", "projection double : le choix reste au developpeur"),
]
for _nom_eval, _motif, _nom in _EVALS_ANCRES:
    cas("evals (%s) : %s" % (_nom_eval, _nom), re.search(_motif, actions(_nom_eval)), _motif[:70])

# -select_environment : ce qu'il fait est ecrit, et aucune page ne dit que le skill ne touche
# JAMAIS au registre alors que la commande qu'il recommande le fait.
_SK = plat(SKILL_MD)
cas("SKILL.md : -select_environment met a jour l'environnement ACTIF du poste, sans chargement complet, et ne prouve pas la cible",
    re.search(r"Il met a jour des cles de registre : l'environnement \*\*actif du poste\*\*", _SK)
    and re.search(r"voir `-select_environment` dans `compiling-diva-projects`", _SK)
    and re.search(r"ne dit pas a lui seul que la synchro a porte sur la bonne base", _SK), "")
cas("aucune page ne dit que le skill n'ecrit AUCUNE cle de registre sans exclure -select_environment",
    not [n for n, tx in _PLAT.items() if re.search(r"ne lit ni ne modifie \*\*aucune cle de registre\*\*", tx)]
    and re.search(r"lui-meme \*\*aucune cle de registre\*\* ; `-select_environment`, lui, en met a jour",
                  _PLAT["reference/synchro-prerequisites.md"]), "")

cas("aucune page n'attribue « sort en 0 » a deux partenaires",
    not [n for n, tx in _PLAT.items() if re.search(r"(?i)deux partenaires[^.]{0,80}sort en", tx)], "")

# #1034 : « premieres victimes d'une synchro » etait la parole du partenaire. Regle « rien de non
# confirme » : elle ne s'ecrit plus, meme attribuee -- ni dans les pages, ni dans le script.
_VICTIMES = [n for n, tx in list(PAGES.items())
             + [("verify_synchro.py", io.open(os.path.join(SKILL, "scripts", "verify_synchro.py"),
                                             encoding="utf-8").read())]
             if re.search(r"premieres victimes", plat(tx))]
cas("« premieres victimes d'une synchro » n'est plus ecrit (recit non mesure)", not _VICTIMES, "%r" % _VICTIMES)

# Etape 3 : la commande qui lit le delta porte la base visee, et la page dit d'ou elle vient.
cas("Etape 3 : le bloc qui lit le delta passe `--base-attendue \"<base visee>\"` et dit ou la trouver",
    any("--changes" in b and '--base-attendue "<base visee>"' in b for b in blocs_code(ETAPE3))
    and re.search(r"`<base visee>` : la base du dossier sur lequel on travaille", plat(ETAPE3)), "")

# Lire la base est une action sur la ressource du collaborateur (regle de joignabilite SQL).
_ETAPE4 = plat(section(SKILL_MD, "Etape 4"))
cas("Etape 4 : l'accord du collaborateur est demande avant de lire la base (regle de joignabilite SQL)",
    re.search(r"Lire la base est une action sur la\s*ressource du collaborateur", _ETAPE4)
    and re.search(r"lui demander son accord avant de lancer `verify_synchro\.py`", _ETAPE4)
    and "understanding-integrator-workspace" in _ETAPE4, _ETAPE4[:160])


# ----------------------------------------------------------------------------------
print("\n=== Ce que les pages doivent dire, et ne pas laisser deviner ===")

_VER = _PLAT["reference/verify-in-base.md"]
_REP = _PLAT["reference/synchro-report.md"]
_PRE = _PLAT["reference/synchro-prerequisites.md"]
cas("verify-in-base.md : le nombre annonce d'operations est celui de la table (cinq lignes, « Cinq choses »)",
    "Cinq choses sont verifiees, pas seulement la presence" in _VER
    and "Quatre choses" not in _VER
    and len(re.findall(r"(?m)^\| (?:Le nom existe|Le nom SQL est le nom dico|`type_desc` vaut|L'unicite attendue|L'\*\*ordre\*\*)",
                       VERIF)) == 5, "")
cas("verify-in-base.md : --since suppose l'heure du SERVEUR SQL, et une _oldcolumns completee n'est pas mesuree",
    re.search(r"l'heure saisie doit donc etre celle du \*\*serveur SQL\*\*", _VER)
    and re.search(r"complete\*\* une `<TABLE>_oldcolumns` deja presente.{0,200}`info_oldcolumns_anterieure`, non bloquante -- non mesure", _VER)
    and re.search(r"Le delta du journal \(`parse_synchro\.py --changes`\) est l'autre garde", _VER), "")
cas("synchro-report.md : un rapport qui cite du DDL est refuse, et un DROP TABLE suivi d'un CREATE reste bloquant",
    re.search(r"le rapport `-output` l'est aussi quand il \*\*cite du DDL\*\* dans un message d'erreur", _REP, re.I)
    and re.search(r"`DROP TABLE` est lu comme une suppression \*\*meme quand un `CREATE TABLE` de la meme table le suit\*\*", _REP)
    and "bloquant" in _REP, "")
_PRECOND = plat(section(SKILL_MD, "Preconditions techniques"))
cas("SKILL.md et prerequis : la meme liste de preconditions techniques (.dhpt valide ET xwin7.exe present)",
    "Fichier `.dhpt` valide" in _PRECOND and "xwin7.exe" in _PRECOND
    and re.search(r"### 4\. xwin7\.exe accessible", PREREQ) and "Le fichier `.dhpt` doit etre **valide**" in PREREQ, _PRECOND[:200])
cas("SKILL.md : le changement de sens du code de sortie de --changes est dit (0 -> 1 ou 2)",
    re.search(r"\*\*Changement de sens\*\* : `parse_synchro\.py --changes` sortait toujours en 0\. Il sort maintenant en 1 sur un delta "
              r"destructif, contredit ou une base autre que celle visee, et en 2 sur un fichier illisible", _SK), "")
_S = re.search(r"(?m)^TIMEOUT_CONNEXION = (\d+)", io.open(os.path.join(SKILL, "scripts", "verify_synchro.py"), encoding="utf-8").read())
cas("SKILL.md : le delai de connexion annonce est celui du script (sqlcmd -l)",
    _S and re.search(r"\*\*connexion bornee\*\* : `sqlcmd -l %s` \(%s s pour se connecter\)" % (_S.group(1), _S.group(1)), _SK),
    "script=%r" % (_S.group(1) if _S else None))

# BEST-PRACTICES 2.6 : plus de 100 lignes, une table des matieres -- qui liste TOUS les titres.
for _nom, _tx in (("reference/synchro-prerequisites.md", PREREQ), ("reference/synchro-report.md", RAPPORT),
                  ("reference/verify-in-base.md", VERIF)):
    _h2 = [m.group(1) for m in re.finditer(r"(?m)^## (.+?)\s*$", _tx) if m.group(1) != "Contenu"]
    _toc = re.search(r"(?m)^## Contenu\n\n((?:- .*\n)+)", _tx)
    _lignes = [l[2:].strip() for l in _toc.group(1).splitlines()] if _toc else []
    cas("%s (%d lignes) : la table des matieres liste chacun des %d titres, dans l'ordre"
        % (_nom, len(_tx.splitlines()), len(_h2)),
        len(_tx.splitlines()) > 100 and _lignes == _h2, "toc=%r titres=%r" % (_lignes[:3], _h2[:3]))


# ----------------------------------------------------------------------------------
echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS :")
    for n in echecs:
        print("  - " + n)
sys.exit(1 if echecs else 0)
