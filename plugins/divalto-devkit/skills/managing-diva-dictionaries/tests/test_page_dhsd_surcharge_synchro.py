#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La page `dhsd-surcharge-pattern.md` dit-elle vrai sur la verification d'une synchro ?

Un compte de colonnes inchange apres une synchro n'a pas pour premiere cause « le merge
surcharge/standard a echoue » : c'est la fausse piste que rapportait #1039 -- la synchro
etait partie sur un AUTRE environnement Harmony, donc sur une autre base. La page a
longtemps orienté vers le dictionnaire. Ces cas gardent son enonce corrige : ils tombent si
la page reprend la fausse piste, si elle renvoie lire le SCRIPT d'audit (qui ne porte ni la
base ni les erreurs SQL) ou si elle donne pour acquise une frequence de causes non mesuree.

Lancer :
    py managing-diva-dictionaries/tests/test_page_dhsd_surcharge_synchro.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

with io.open(os.path.join(SKILL, "reference", "dhsd-surcharge-pattern.md"), encoding="utf-8") as f:
    PAGE = f.read()

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def plat(texte):
    return re.sub(r"\s+", " ", texte)


def section(texte, titre):
    """Le corps d'une section markdown, du titre jusqu'au titre de meme niveau suivant."""
    m = re.search(r"(?m)^(#{2,3})\s*%s.*$" % re.escape(titre), texte)
    if not m:
        return ""
    fin = re.search(r"(?m)^#{1,%d}\s" % len(m.group(1)), texte[m.end():])
    return texte[m.end():m.end() + fin.start()] if fin else texte[m.end():]


VERIF = plat(section(PAGE, "Verification synchroauto"))
cas("la section « Verification synchroauto » existe et n'est pas vide", len(VERIF) > 300,
    "%d caracteres" % len(VERIF))

# Le script d'audit ne porte ni la base ni les erreurs SQL -- et, mesure sur des scripts
# reels, aucun SQL : y renvoyer « pour verifier » envoie lire un fichier qui ne dit pas ce
# qu'on cherche.
cas("ne fait plus verifier la synchro dans le SCRIPT d'audit",
    not re.search(r"(?i)verifier `?C:\\divalto\\DivaltoLog\\DhOdbcConfigSqlScript\.sql", PAGE))
cas("renvoie au JOURNAL et a la preuve en base (syncing-diva-sql)",
    "DhOdbcConfigSql.log" in PAGE and "syncing-diva-sql" in PAGE
    and bool(re.search(r"(?i)en base", plat(PAGE))))

# La premiere cause a ecarter est la base (l'environnement actif), avant le merge.
_i_base = min([i for i in (VERIF.find("DATABASE="), VERIF.lower().find("environnement")) if i >= 0]
              or [-1])
_i_merge = VERIF.find("[BASEU]")
cas("la base / l'environnement actif est la PREMIERE cause, avant [BASEU]/[TABLEU]",
    0 <= _i_base < _i_merge, "base=%d merge=%d" % (_i_base, _i_merge))
cas("ne conclut plus au merge rate au seul vu du compte de colonnes",
    "le merge surcharge/standard a echoue silencieusement -- verifier" not in VERIF)

# La frequence des causes n'est pas mesuree : la page ne la donne pas pour acquise.
cas("n'affirme aucune frequence non mesuree (« la plus frequente »), et le dit",
    "la plus frequente" not in VERIF and bool(re.search(r"(?i)n'est pas mesur", VERIF)))

# Le piege NomOdbc (la colonne SQL porte le nom du CHAMP) explique un SELECT qui ne trouve
# rien, pas un COUNT(*) inchange : il vient apres la liste des causes du compte.
cas("le piege NomOdbc (nom du champ) est dit, et n'est plus une cause du compte inchange",
    "NomOdbc" in VERIF and 0 <= VERIF.find("3. **Le merge") < VERIF.find("NomOdbc"))
# La condition (fiche parametre valide + numero de version) est dans la documentation Divalto,
# Xlan SQL, page « Description » de « Synchronisation du schema de la base » : la page la cite,
# elle ne la dit plus « non verifiee ».
cas("la fiche parametre figure parmi les causes, citee de la documentation Divalto",
    bool(re.search(r"(?i)fiche param(?:e|è)tre", VERIF))
    and "Synchronisation du schema de la base" in VERIF and "« Description »" in VERIF
    and "dont le numéro de version est renseigné" in VERIF
    and not re.search(r"(?i)non v(?:e|é)rifi", VERIF))

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS : " + ", ".join(echecs))
sys.exit(1 if echecs else 0)
