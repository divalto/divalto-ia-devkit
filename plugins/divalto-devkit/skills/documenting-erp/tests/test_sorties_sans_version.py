#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les textes que le skill ecrit dans un livrable ne supposent pas la version du standard du client.

Le rendu externe remplacait un chemin de source par « la source X.13 », l'annexe d'audit parlait des
« chemins source X.13 », la note d'une cle etrangere confirmee sans canal disait « confirmee via les
sources X.13 » : un livrable fait pour un client en X.7 annoncait X.13. La version du client se lit dans
son workspace ; un texte de livrable n'en ecrit aucune.

Les scripts importent PyYAML, que les fonctions verifiees ici n'emploient pas : si elle manque, un module
factice la remplace le temps du chargement (la suite le dit).

Lancer :
    py documenting-erp/tests/test_sorties_sans_version.py
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
VERSION = re.compile(r"X\.?1\d")
CAS = []
try:
    import yaml  # noqa: F401
    YAML_FACTICE = False
except ImportError:
    import types
    sys.modules["yaml"] = types.ModuleType("yaml")
    YAML_FACTICE = True


def module(nom):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(nom, os.path.join(SCRIPTS, nom + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cas_sanitize():
    rm = module("render_markdown")
    rendu = rm._sanitize_narrative("voir C:/x/y.dhsp", "externe")
    assert not VERSION.search(rendu), "le rendu externe ecrit une version : %r" % rendu
    assert "C:/x/y.dhsp" not in rendu and rendu.startswith("voir "), "le chemin n'est plus retire : %r" % rendu
    assert rm._sanitize_narrative("voir C:/x/y.dhsp", "interne") == "voir C:/x/y.dhsp", "l'interne garde le chemin"
    return repr(rendu)


def cas_annexe():
    rm = module("render_markdown")
    annexe = rm.render_sources_annexe({}, [])
    assert "Sources consultees" in annexe and not VERSION.search(annexe), annexe[:300]
    return "annexe d'audit sans version"


def cas_note_fk():
    mn = module("merge_narrative")
    note = mn._format_fk_note({})
    assert note.startswith("FK confirmee") and not VERSION.search(note), note
    return repr(note)


CAS += [("rendu externe : un chemin de source devient un renvoi sans version (« voir C:/x/y.dhsp »)", cas_sanitize),
        ("annexe d'audit : son en-tete n'ecrit aucune version", cas_annexe),
        ("note d'une cle etrangere confirmee sans canal detecte : aucune version", cas_note_fk)]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    if YAML_FACTICE:
        print("  (PyYAML absente : module factice charge, inutilise par les fonctions verifiees)")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:400]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
