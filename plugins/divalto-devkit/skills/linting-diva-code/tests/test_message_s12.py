#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S12 -- le message de remediation doit nommer le bon caractere.

Le message conseillait « couper la ligne logique avec le caractere de continuation DIVA »
sans le nommer. Une remontee a rapporte `Erreur 37` sur un `If` multi-ligne en employant
`_`, qui n'est **pas** le caractere de continuation DIVA -- un reflexe venu d'un autre
langage ; une autre a obtenu la meme erreur par `(*)`. Un conseil qui ne nomme pas le
caractere laisse ce reflexe intact.

Mesure (2026-09-25) : `\\` fonctionne **dans un `If`**, qui est pourtant
le cas le plus frequent de ligne longue. Le conseil est donc juste ; il lui manquait
seulement d'etre precis.

Le cas 3 est le coeur : le comptage est **brut**. Une ligne de 250 caracteres bruts riche
en tabulations depasse 251 en rendu `expandtabs(4)` -- la signaler serait le defaut que
le partenaire de #633 a vecu dans son propre outillage.

Lancer :
    py linting-diva-code/tests/test_message_s12.py
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))

spec = importlib.util.spec_from_file_location("lint_diva", LINT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def s12(lignes):
    f = []
    mod.check_S12(lignes, f)
    return [x for x in f if x.get("rule") == "S12"]


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    # --- 1. la regle se declenche toujours -------------------------------------------
    f = s12(["a" * 260])
    check("1. une ligne de 260 caracteres est signalee", len(f) == 1, str(f))

    # --- 2. le message NOMME le caractere, une seule fois -----------------------------
    msg = f[0]["message"] if f else ""
    check("2. le message nomme le caractere de continuation",
          "'" + chr(92) + "'" in msg, msg)
    check("2b. et il ne le double pas",
          chr(92) * 2 not in msg, msg)
    check("2c. il dit qu'il fonctionne dans un If", "dans un If" in msg, msg)

    # --- 3. le comptage est BRUT, pas le rendu ----------------------------------------
    ligne = "\t" * 60 + "a" * 190          # 250 bruts, 430 en expandtabs(4)
    check("3. temoin : le fixture est sous la limite en brut, au-dessus en rendu",
          len(ligne) == 250 and len(ligne.expandtabs(4)) > 251,
          "brut=%d rendu=%d" % (len(ligne), len(ligne.expandtabs(4))))
    check("3b. et S12 ne la signale pas", not s12([ligne]))

    # --- 4. la fin de ligne ne compte pas ----------------------------------------------
    check("4. le CRLF final n'entre pas dans le compte",
          not s12(["a" * 251 + "\r\n"]),
          "251 caracteres + CRLF ne doit pas depasser")
    check("4b. mais 252 caracteres, si", len(s12(["a" * 252 + "\r\n"])) == 1)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
