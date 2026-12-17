#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La page `dhsq-overwrite-pattern.md` renvoie-t-elle au bon endroit pour verifier une synchro ?

Le script d'audit `DhOdbcConfigSqlScript.sql` ne porte ni la base visee ni les erreurs SQL --
et, mesure sur des scripts reels de synchro, aucune instruction SQL, seulement des drapeaux.
Une page qui renvoie « verifier ce script » envoie lire un fichier qui ne dit pas ce qu'on
cherche. Ces cas tombent si la page y renvoie a nouveau, ou si elle cesse de nommer le journal
et la preuve en base (skill `syncing-diva-sql`).

Lancer :
    py generating-recordsql/tests/test_page_dhsq_synchro.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

with io.open(os.path.join(SKILL, "reference", "dhsq-overwrite-pattern.md"), encoding="utf-8") as f:
    PAGE = f.read()

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


cas("la page existe et n'est pas vide", len(PAGE) > 500, "%d caracteres" % len(PAGE))
cas("ne fait plus verifier la synchro dans le SCRIPT d'audit",
    not re.search(r"(?i)verifier `?C:\\divalto\\DivaltoLog\\DhOdbcConfigSqlScript\.sql", PAGE))
cas("renvoie au JOURNAL et a la preuve en base (syncing-diva-sql)",
    "DhOdbcConfigSql.log" in PAGE and "syncing-diva-sql" in PAGE
    and bool(re.search(r"(?i)en base", re.sub(r"\s+", " ", PAGE))))

# Defaut ancien (#947) : le bloc « La surcharge n'est chargee que si la base la nomme » disait, par
# deduction, qu'une surcharge mal nommee « compile et ne s'execute jamais ». Un essai de compilation
# montre l'inverse : l'Erreur 56, qui nomme le seul nom accepte.
_bloc = next((b for b in re.split(r"\n[ \t]*>?[ \t]*\n", PAGE)
              if "La surcharge n'est chargee que si la base la nomme" in b), "")
_bloc = re.sub(r"\s+", " ", _bloc.replace(">", " "))
cas("une surcharge mal nommee : l'Erreur 56 a la compilation, plus « elle compile »",
    "Erreur 56" in _bloc and "linting-diva-code" in _bloc and "R11" in _bloc  # regle R11 de linting-diva-code
    and not re.search(r"(?i)\bcompile \(la base existe\)", _bloc),
    _bloc[:200])

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS : " + ", ".join(echecs))
sys.exit(1 if echecs else 0)
