#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_sources_parser.py : l'exemple de la docstring d'`extract_check_procedure_targets` dit ce que la fonction rend.

La docstring donnait, « pour CLI », PAY -> T004, DEV -> DEVISE et LANG -> LANGUE ; lue sur `gttmchkcli.dhsp` du
standard, la fonction rend T013, T007 et T016 (`Find_T013(CLI.Pay, ...)`, `Find_T007(CLI.Dev, ...)`,
`Find_T016(CLI.Lang, ...)`). Un exemple faux enseigne une table fausse au lecteur du code.

Le cas pack se joue quand `DIVA_PACK_SOURCES` designe les sources d'un pack (dossier plat qui contient
`gttmchkcli.dhsp`) ; sans elle il n'est pas joue, la sortie le dit, et il n'entre pas dans le compte. Un cas sans pack
garde que l'exemple se lit.

Lancer :
    py documenting-erp/tests/test_exemple_cibles_fk.py
"""
import ast
import importlib.util
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
PARSER = os.path.join(SCRIPTS, "_sources_parser.py")
SOURCES = os.environ.get("DIVA_PACK_SOURCES", "")
CAS, NON_JOUES = [], []


def exemple():
    """{CHAMP: TABLE} : le dictionnaire d'exemple de la docstring, lu par ast (sans importer le script)."""
    arbre = ast.parse(io.open(PARSER, encoding="utf-8").read())
    fn = next(n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == "extract_check_procedure_targets")
    doc = ast.get_docstring(fn) or ""
    retour = doc.split("Retourne :", 1)[1] if "Retourne :" in doc else ""
    return dict(re.findall(r'"(\w+)":\s*"(\w+)"', retour))


def cas_lisible():
    ex = exemple()
    assert len(ex) >= 6 and "PAY" in ex and "CPT" in ex, "exemple illisible ou tronque : %s" % ex
    return "%d champs d'exemple" % len(ex)


def cas_pack():
    noms = {n.lower(): n for n in os.listdir(SOURCES)}
    assert "gttmchkcli.dhsp" in noms, "gttmchkcli.dhsp absent de DIVA_PACK_SOURCES (%s)" % SOURCES
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("_sources_parser", PARSER)
    sp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sp)
    rendu = sp.extract_check_procedure_targets(os.path.join(SOURCES, noms["gttmchkcli.dhsp"]), "CLI")
    ex = exemple()
    ecarts = ["%s : la docstring dit %s, la fonction rend %s" % (k, v, rendu.get(k)) for k, v in sorted(ex.items())
              if rendu.get(k) != v]
    assert not ecarts, ecarts
    return "%d champs conformes a la lecture de gttmchkcli.dhsp" % len(ex)


CAS.append(("l'exemple de la docstring se lit (au moins six champs, dont PAY et CPT)", cas_lisible))
if SOURCES:
    CAS.append(("Pack -- l'exemple « pour CLI » est ce que rend la fonction sur gttmchkcli.dhsp (DIVA_PACK_SOURCES)",
                cas_pack))
else:
    NON_JOUES.append("exemple confronte a gttmchkcli.dhsp : DIVA_PACK_SOURCES non defini")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:500]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:500]))
    for n in NON_JOUES:
        print("  (non joue) %s" % n)
    print("\nBILAN : %d/%d cas OK" % (len(CAS), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
