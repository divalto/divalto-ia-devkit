#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le bloc depose dans le CLAUDE.md ne porte que les conventions de LECTURE SQL.

Decision (#868, #869) : la regle d'ecriture SQL -- gabarit, base confirmee par le collaborateur,
annulation d'abord, qui lance la commande -- vit dans le skill `querying-client-sql`, lue quand le
skill est invoque. Elle n'entre pas dans le bloc que `install.py` depose chez chaque partenaire.
Ce cas passe aussi sur l'etat d'avant : il garde la decision, il ne mesure pas un defaut.

Lancer :
    py instructions/tests/test_bloc_sql_lecture.py
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("install", os.path.join(HERE, "..", "install.py"))
install = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(install)


def paragraphe_sql():
    bloc = install.RULE_BLOCK
    m = re.search(r"\*\*Requetes SQL sur la base client\.\*\*\n(.*?)(?=\n\*\*|\Z)", bloc, re.S)
    assert m, "paragraphe « Requetes SQL sur la base client » introuvable dans RULE_BLOCK"
    return m.group(1)


def cas_d4_pas_de_regle_d_ecriture():
    """Decision : le bloc du CLAUDE.md ne dit rien de l'ecriture de donnees ; son paragraphe SQL renvoie au skill."""
    bloc = install.RULE_BLOCK
    for interdit in ("INSERT", "QUOTED_IDENTIFIER", "jeu de test", "retour arriere", "ANNULER", "ROLLBACK",
                     "annulation d'abord", "MODE_ECRITURE", "-I -b", "sql-client-ecriture", "ecrire des donnees",
                     "ecriture SQL"):
        assert interdit not in bloc, "le bloc du CLAUDE.md porte la regle d'ecriture : %s" % interdit
    for paragraphe in re.split(r"\n\s*\n", bloc):
        if "base client" in paragraphe:
            for ordre in ("UPDATE", "DELETE"):
                assert ordre not in paragraphe, "un paragraphe sur la base client parle de %s" % ordre
    assert "querying-client-sql" in paragraphe_sql(), "le paragraphe SQL ne renvoie plus au skill"


CAS = [("D4", cas_d4_pas_de_regle_d_ecriture)]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for nom, fn in CAS:
        try:
            fn()
            print("[OK]   cas %-3s %s" % (nom, fn.__doc__.split("\n")[0]))
        except Exception as e:
            echecs += 1
            print("[FAIL] cas %-3s %s\n       %s: %s" % (nom, fn.__doc__.split("\n")[0], type(e).__name__, e))
    print("\n%d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
