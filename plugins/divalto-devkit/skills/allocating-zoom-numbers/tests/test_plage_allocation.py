#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La plage d'allocation par defaut d'un zoom specifique.

La constante centrale du skill est la plage par defaut : elle demarre a 60000, sans borne
haute de convention (elle remplace `90000-99999`). Elle touche la doc, le script et les
evals ; sans garde, les trois peuvent diverger sans que rien ne le dise.

Le cas 5 est le plus utile, et ce n'est pas celui de la plage : il refuse la reapparition
d'une justification **fausse** qui circule (« >= 90000 est reserve a Divalto »). Reprendre
une raison fausse pour arriver a la bonne conclusion laisse la fausse raison se propager.

Lancer :
    py allocating-zoom-numbers/tests/test_plage_allocation.py
"""
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "find_free_zoom.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
EVALS = os.path.join(SKILL, "evals.json")
PATTERNS = os.path.join(SKILL, "reference", "zoom-number-patterns.md")

spec = importlib.util.spec_from_file_location("find_free_zoom", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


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

    md = io.open(SKILL_MD, encoding="utf-8").read()
    ev = io.open(EVALS, encoding="utf-8").read()
    pat = io.open(PATTERNS, encoding="utf-8").read()

    # --- 1. la constante ---------------------------------------------------------------
    # La convention fixe un POINT DE DEPART, pas un intervalle ferme : 60000 sans borne
    # haute. Le haut de la plage n'est donc pas
    # une convention mais le plafond technique -- ce que garde le cas 7.
    check("1. l'allocation par defaut demarre a 60000",
          mod.PARTNER_DEFAULT_RANGE[0] == 60000,
          str(mod.PARTNER_DEFAULT_RANGE))
    check("1b. et ne s'arrete pas a une borne de convention",
          mod.PARTNER_DEFAULT_RANGE[1] == 99999,
          "haut de plage = %s, attendu le plafond technique 99999"
          % (mod.PARTNER_DEFAULT_RANGE[1],))

    # --- 2. le plafond TECHNIQUE, lui, ne bouge pas ------------------------------------
    # 99999 n'est pas une convention : ZoomNum fait 5 caracteres dans la structure M4.
    # Confondre les deux ferait sauter la borne dure en meme temps que la convention.
    src = io.open(SCRIPT, encoding="utf-8").read()
    check("2. le plafond dur 99999 est toujours applique par --range",
          "> 99999 or start > 99999" in src, "garde-fou M4 absent")
    check("2b. et sa raison est ecrite (5 caracteres, structure M4)",
          "5 caracteres" in src and "M4" in src)

    # --- 3. les trois surfaces disent la meme chose --------------------------------------
    check("3. le SKILL.md annonce 60000", "Convention de numerotation (60000)" in md)
    check("3b. l'evals attend la nouvelle plage",
          "[[60000, 99999]]" in ev and "90000" not in ev, "reste du 90000 dans evals")
    check("3c. le script rend la nouvelle origine",
          "partenaire 60000+ (convention par defaut)" in src)

    # --- 4. la detection reste GLOBALE ---------------------------------------------------
    # La convention borne l'allocation, jamais la detection : un zoom specifique hors
    # plage doit rester vu, sinon on realloue un numero deja pris.
    check("4. la page rappelle que la detection reste globale",
          "detection** du used-set" in md and "globale" in md)

    # --- 5. la justification FAUSSE ne doit pas revenir -----------------------------------
    faux = [l for l in md.splitlines()
            if "reserve" in l.lower() and "90000" in l and "PAS" not in l]
    check("5. nulle part le skill n'affirme que 90000+ est reserve a Divalto",
          not faux, str(faux[:2]))
    check("5b. et il dit explicitement le contraire",
          "n'est PAS reserve a Divalto" in md)

    # --- 6. la consequence, et sa nuance --------------------------------------------------
    # La garde du standard (104 dans 100 sources X.13) teste in(9000..9999,11000..65000). Avec une plage qui demarre
    # a 60000 sans borne haute, un candidat entre 60000 et 65000 y tombe, un candidat
    # au-dela n'y tombe pas. La page doit dire cela -- et pas « tout candidat y tombe »,
    # qui etait vrai de la plage fermee 60000-65000 et ne l'est plus.
    check("6. la page dit sur QUELLE PART de la plage les gardes se declenchent",
          "60000 et 65000 y tombe" in pat and "au-dela n'y tombe pas" in pat)

    # --- 6b. la garde est celle du STANDARD, pas d'un client (#833) -------------------------
    # La page la disait « le specifique d'un seul client » : le standard X.13 en porte 104 dans 100
    # sources (procedure englobante : ZoomArret 99 fois, ZoomConsult 5). Une garde du standard se
    # retrouve dans le ZoomArret de tout zoom surcharge : ce n'est pas un cas isole.
    ligne_f8 = next((l for l in pat.splitlines() if l.startswith("| Garde de plage F8 |")), "")
    check("6b. la garde in(9000..9999,11000..65000) est dite du standard, avec sa mesure",
          "un seul** client" not in md and "104 gardes" in md and "du standard" in ligne_f8,
          "SKILL.md : 'un seul** client' %s, '104 gardes' %s ; ligne Garde de plage F8 : 'du standard' %s"
          % ("present" if "un seul** client" in md else "absent",
             "present" if "104 gardes" in md else "absent",
             "present" if "du standard" in ligne_f8 else "absent"))

    # --- 7. TEMOIN : les deux expressions du plafond technique ne peuvent pas diverger -----
    # Le haut de la plage par defaut et le plafond applique a `--range` sont le MEME
    # plafond : ZoomNum = 5 caracteres dans la structure M4. Rien ne les reliait, et
    # changer l'un sans l'autre se serait fait en silence. Ce cas les relie.
    #
    # (Il remplace un temoin devenu impossible : il verifiait que l'ancienne plage
    # 90000-99999 et la nouvelle etaient DISJOINTES. Sans borne haute, la nouvelle
    # contient l'ancienne -- le garder aurait mis la suite au rouge pour une raison fausse.)
    import re as _re
    m = _re.search(r"> (\d+) or start > (\d+)", src)
    check("7. temoin : le haut de plage par defaut EST le plafond de --range",
          m is not None
          and int(m.group(1)) == int(m.group(2)) == mod.PARTNER_DEFAULT_RANGE[1],
          "garde --range=%s, haut de plage=%s"
          % (m.groups() if m else None, mod.PARTNER_DEFAULT_RANGE[1]))

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
