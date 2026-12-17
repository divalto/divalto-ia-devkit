#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Ce que les pages du skill affirment, et qu'une mesure a etabli.

R-8 (`reference/sql-resolution.md`) : la position du chemin de la base dans un
enregistrement de la cle B de `fconfig.dhfd`. Mesuree le 2026-09-29 par une saisie
temoin : la page ne doit ni la perdre, ni la presenter comme generale, ni revenir au
marqueur `C 5XX`, qui varie.

Lancer : py understanding-integrator-workspace/tests/test_enonces_resolution.py
"""

import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def section(texte, titre):
    """Le corps d'une section, du titre jusqu'au titre de meme niveau suivant."""
    debut = texte.find(titre)
    if debut < 0:
        return ""
    suite = texte.find("\n### ", debut + len(titre))
    return texte[debut:suite if suite > 0 else len(texte)]


PAGE = io.open(os.path.join(SKILL, "reference", "sql-resolution.md"),
               encoding="utf-8").read()
R8 = section(PAGE, "### R-8 --")
plat = re.sub(r"\s+", " ", R8)

print("=== R-8 : le chemin de la base dans la cle B de fconfig ===")
cas("R-8 : la section existe", bool(R8))
cas("R-8 : le chemin est a +172, sur la ligne SQLPATH du tableau",
    re.search(r"\| \*\*\+172\*\* \| \*\*`SQLPATH`\*\*", R8), "")
cas("R-8 : le nom est a +6, sur la ligne NAME du tableau",
    re.search(r"\| \+6 \| `NAME`", R8), "")
cas("R-8 : la longueur des 2 octets qui precedent est dite, et sa lecture exigee",
    "2 octets gros-boutiens" in plat
    and "lire la longueur (les 2 octets qui precedent le `C`)" in plat, "")
cas("R-8 : la mesure est dite faite sur UN SEUL enregistrement",
    "**Mesure sur un seul enregistrement**" in plat, "")
cas("R-8 : la methode de mesure est ecrite (saisie temoin relue)",
    "saisie temoin" in plat and "relue a +172" in plat, "")
cas("R-8 : `C 5XX` n'est plus donne comme le marqueur des enregistrements",
    "portent un prefixe `C 5XX`" not in plat
    and "ne pas s'en servir comme marqueur" in plat, "")
cas("R-8 : le repli vide -> <DIVA_ROOT>/<db>/ reste ecrit",
    "vide -> `<DIVA_ROOT>/<db>/`" in plat, "")
cas("R-8 : la page dit le repli implemente, avec le type de serveur exige",
    "`scripts/_resolver.py` l'implemente" in plat and "de type **4**" in plat, "")
cas("R-8 : le type de serveur a +70 est dans le tableau",
    re.search(r"\| \+70 \| type de serveur", R8), "")
cas("R-8 : l'entree et la procedure parlent du `.dhfd`, pas d'un parcours du `.dhfi`",
    "Ouvrir `fconfig.dhfi` en parcours sequentiel" not in plat
    and "chemin de `fconfig.dhfi`" not in plat and "`fconfig.dhfd`" in plat, "")
cas("R-8 : le type se filtre avant le doublon -- et la page le dit dans cet ordre",
    "ne retient que les enregistrements `C` de type **4**, refuse une base declaree deux fois"
    in plat, "")


def section_n2(texte, titre):
    """Le corps d'une section de niveau 2, du titre jusqu'au titre `## ` suivant."""
    debut = texte.find(titre)
    if debut < 0:
        return ""
    suite = texte.find("\n## ", debut + len(titre))
    return texte[debut:suite if suite > 0 else len(texte)]


print("\n=== R-4 : l'alias de chemin dans fconfig (harmony-paths.md) ===")
CHEMINS = io.open(os.path.join(SKILL, "reference", "harmony-paths.md"),
                  encoding="utf-8").read()
R4 = re.sub(r"\s+", " ", section_n2(CHEMINS, "## R-4 --"))
cas("R-4 : la section existe", bool(R4))
cas("R-4 : les positions mesurees sont dites (alias +1 a +32, chemin a partir de +33)",
    "l'alias de +1 a +32, le chemin a partir de +33" in R4, "")
cas("R-4 : l'ancienne lecture par octets `^Y` est ecartee, avec sa raison",
    "**Ne pas chercher les octets `^Y`**" in R4 and "octet bas de la longueur" in R4, "")
cas("R-4 : l'entree est `fconfig.dhfd` -- le `.dhfi` n'est plus l'entree de la regle",
    "chemin de `fconfig.dhfi`" not in R4 and "le chemin de `fconfig.dhfd`" in R4, "")
# Interdire UNE formulation laisse passer toutes les autres : on exige que la seule
# mention du skill dans R-4 soit celle qui l'ECARTE.
cas("R-4 : la seule mention de `reading-isam-files` est celle qui l'ecarte",
    R4.count("reading-isam-files") == 1
    and "`reading-isam-files` n'a pas de structure pour `fconfig`" in R4, "")
cas("R-4 : un fconfig illisible est refuse, et le refus remonte a la sortie des scripts",
    "le refus remonte jusqu'a la sortie des scripts" in R4
    and "jamais « alias non trouve »" in R4, "")
# Proposition entiere : « refus » seul survit a « pas de refus, le premier gagne ».
cas("R-4 : un alias declare deux fois avec des chemins differents est refuse",
    "**deux fois avec des chemins differents** : refus -- on ne choisit pas au hasard"
    in R4 and "le premier gagne" not in R4, "")

print("\n=== R-9 : la chaine BCONNECT de fhsql.dhfd (sql-resolution.md) ===")
R9 = re.sub(r"\s+", " ", section(PAGE, "### R-9 --"))
cas("R-9 : la section existe", bool(R9))
cas("R-9 : le titre nomme `fhsql.dhfd`, plus « `fhsql.dhfi` cle C »",
    "`fhsql.dhfi` cle C" not in R9[:160] and "`fhsql.dhfd`" in R9[:160], R9[:160])
cas("R-9 : la procedure ne lit plus par regex d'octets ni par parcours ISAM du `.dhfi`",
    "suffisamment textuelle pour etre trouvee par regex" not in R9
    and "via le skill `reading-isam-files`" not in R9, "")
cas("R-9 : la lecture decrite est celle du code (enregistrement par enregistrement)",
    "enregistrement par enregistrement" in R9 and "type espace" in R9, "")
cas("R-9 : plusieurs chaines distinctes -> refus, et la page le dit implemente",
    "plusieurs chaines `BCONNECT` distinctes" in R9 and "`scripts/_resolver.py` refuse" in R9, "")

cas("precedence : les tables designent le `.dhfd` comme source de R-4 et de R-8",
    # Tables reecrites avec la regle « les deux .cfg, ou fconfig seul » : la ligne de R-4 et
    # celle de R-8 nomment toujours le `.dhfd`.
    re.search(r"^\| [^\n]*fconfig\.dhfd` [^\n]*\| R-4 \|", CHEMINS, re.M)
    and re.search(r"^\| [^\n]*fconfig\.dhfd` [^\n]*\| R-8 \|", PAGE, re.M)
    and "fconfig.dhfi` (cle" not in CHEMINS + PAGE, "")
cas("vue d'ensemble : la porte Harmony ne dit plus « `fhsql.dhfi/.dhfd` cle C »",
    "`fhsql.dhfi/.dhfd` cle C" not in PAGE, "")

SKILL_MD = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
cas("SKILL.md : la ligne R-9 nomme `fhsql.dhfd`",
    re.search(r"\| R-9 \| [^\n]*`fhsql\.dhfd`", SKILL_MD)
    and not re.search(r"\| R-9 \| [^\n]*`fhsql\.dhfi` cle C", SKILL_MD), "")
EVALS = io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8").read()
cas("evals.json : R-9 n'est plus decrit comme « fhsql.dhfi cle C »",
    "R-9 (fhsql.dhfi cle C)" not in EVALS, "")

# #1039 : un synchroauto reussi ne dit pas QUELLE base est joignable -- celle de l'environnement
# actif, pas forcement la base visee. La page disait « Erreur(s)=0 -> la base est joignable ».
_PLAT_PAGE = re.sub(r"\s+", " ", PAGE)
cas("sql-resolution : un synchroauto reussi prouve UNE base joignable (celle de l'environnement actif) (#1039)",
    "Un `synchroauto` reussi (`[TOTAL_ERRORS]0`) prouve qu'**une** base est joignable" in _PLAT_PAGE
    and "celle de l'environnement Harmony actif, pas forcement la base visee" in _PLAT_PAGE, "")
cas("sql-resolution : la phrase d'avant (« la base est joignable -- pas besoin de test additionnel ») a disparu",
    "la base est joignable -- pas besoin de test additionnel" not in _PLAT_PAGE
    and "(`Erreur(s)=0`), la base est joignable" not in _PLAT_PAGE, "")

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
sys.exit(1 if echecs else 0)
