#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La description du skill porte les phrases par lesquelles le collaborateur le demande.

#620 : un partenaire disait « compile le projet » / « synchronise la base » et le skill n'etait pas invoque : la
description ne portait que le moment ou l'utiliser, aucune formulation d'entree. Decision gardee (cas 2) : les
declencheurs disent l'intention du collaborateur ; aucun ne nomme l'outil -- xwin7 sert a beaucoup de choses,
« lance xwin7 » ne dit pas laquelle.

Lancer :
    py <skill>/tests/test_description_declencheurs.py   (meme fichier dans les deux skills)
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_MD = os.path.join(os.path.dirname(HERE), "SKILL.md")
# Un seul fichier, copie a l'identique dans les deux skills : les phrases attendues dependent du skill qui le porte.
ATTENDUES_PAR_SKILL = {
    "compiling-diva-projects": ["compile le projet", "compile tous les projets", "fais un buildall", "recompile tout",
                                "lance la compilation", "il y a des erreurs de compilation"],
    "syncing-diva-sql": ["synchronise la base", "fais la synchro SQL", "lance synchroauto"],
}
ATTENDUES = ATTENDUES_PAR_SKILL[os.path.basename(os.path.dirname(HERE))]


def description():
    """La description du frontmatter (bloc replie `description: >`), sur une ligne."""
    t = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"(?ms)\A---\n.*?^description: >\n(.*?)^(?:\w[\w-]*:|---)", t)
    assert m, "frontmatter illisible"
    return " ".join(m.group(1).split())


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    d = description()
    phrases = re.findall(r'"([^"]+)"', d)
    fails = []

    def check(label, cond, detail=""):
        print(("  OK   " if cond else "  ECHEC ") + label + ("" if cond else "\n         " + str(detail)[:400]))
        if not cond:
            fails.append(label)

    check("1. #620 -- la description porte les phrases du collaborateur qui declenchent le skill",
          all(p in phrases for p in ATTENDUES), "phrases : %s" % phrases)
    check("2. Decision -- les declencheurs sont exactement ceux-la : l'intention du collaborateur, "
          "aucun ne nomme l'outil", phrases == ATTENDUES, "phrases : %s" % phrases)
    check("3. la description tient en 1024 caracteres", len(d) <= 1024, "%d caracteres" % len(d))
    print("")
    print("BILAN : %s" % ("%d cas en ECHEC" % len(fails) if fails else "3/3 cas OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
