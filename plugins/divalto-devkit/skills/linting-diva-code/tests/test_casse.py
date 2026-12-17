#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La casse du source ne change aucun constat (#677).

« Tous les caracteres en minuscule sont traduits en caracteres majuscules par le compilateur »
(Manuel de reference Diva, « Alphabet ») : `BeginP`, `Beginp` et `beginp` sont la meme instruction,
et le standard X.13 ecrit les trois. Quatre regles cherchaient leur mot dans une seule graphie :
S02, L02, L03, L04 perdaient leur constat sur un source recrit en minuscules. (S03, qui ne reconnaissait
que `EndP` / `EndF`, est retiree : la documentation permet ce qu'elle refusait.)

Lancer :
    py linting-diva-code/tests/test_casse.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import lint_diva  # noqa: E402

SOURCE = [
    "Procedure Essai",
    "\t1 Compteur 1,0",
    "BeginP",
    "\tCompteur = VRAI",
    "\tTry",
    "\tThread",
    "\tClass Truc",
    "EndP",
]
REGLES = ["S02", "L02", "L03", "L04"]


def constats(lignes):
    out = set()
    for r in REGLES:
        f = []
        getattr(lint_diva, "check_" + r)(lignes, f)
        out |= {(x["rule"], x["line"]) for x in f}
    return out


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    ref = constats(SOURCE)
    check("1. temoin : la source de reference leve les quatre regles (sinon les cas suivants ne mesurent rien)",
          {r for r, _ in ref} == set(REGLES), str(sorted(ref)))
    for nom, fn in (("minuscules", str.lower), ("majuscules", str.upper)):
        autre = constats([fn(l) for l in SOURCE])
        check("2. #677 -- %s : memes constats que la reference" % nom, autre == ref,
              "perdus %s gagnes %s" % (sorted(ref - autre), sorted(autre - ref)))
    f = []
    lint_diva.check_S02(["\tCompteur = vrai"], f)
    check("3. S02 sur `vrai` en minuscules : le message propose True",
          len(f) == 1 and "au lieu de True" in f[0]["message"], str(f))
    check("4. decision : S03 est retiree -- ni au catalogue, ni dans le moteur (la doc permet une declaration "
          "apres beginp)", "S03" not in lint_diva.RULES and not hasattr(lint_diva, "check_S03"),
          "RULES=%s check_S03=%s" % ("S03" in lint_diva.RULES, hasattr(lint_diva, "check_S03")))

    print()
    total = 5
    print("BILAN : %d/%d cas OK" % (total - len(echecs), total))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
