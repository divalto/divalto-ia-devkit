#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E20 -- la formule du groupbox compte des LIGNES, pas des enfants.

La formule canonique est `NbLignes * espacement (10/12/14) + 18`. Le linter comptait le
nombre d'ENFANTS : sur une grille 2x2, il exigeait 4*10+18 = 58 la ou 2 lignes n'en
demandent que 38, et rejetait donc une disposition parfaitement correcte. Le message
d'erreur citait la bonne formule tout en appliquant la mauvaise.

Ce que ces cas gardent :

- **cas 1** : la grille 2x2 passe. C'est celui qui tombe sur le code d'avant.
- **cas 2** : un vrai sous-dimensionnement est toujours attrape -- corriger un faux
  positif en desarmant la regle serait pire que le defaut.
- **cas 3** : l'extracteur rend bien `n_lines` distinct de `n_children`. Sans lui, un
  `n_lines` qui vaudrait toujours `n_children` ferait passer les cas 1 et 2 par accident.
- **cas 4** : le temoin. Il rejoue la LECTURE FAUTIVE (compter les enfants) et exige
  qu'elle donne un verdict DIFFERENT sur le fixture du cas 1. Si les deux lectures
  concordaient, le cas 1 ne prouverait rien.
- **cas 5** : un enfant sans `position=` lisible ne fait pas disparaitre la regle -- on
  retombe sur l'ancien comptage plutot que sur zero.

Lancer :
    py linting-diva-code/tests/test_formule_groupbox.py
"""
import importlib.util
import io
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))

spec = importlib.util.spec_from_file_location("lint_diva", LINT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def masque(hauteur, positions):
    """Un .dhsf minimal : un groupbox imbriquant un enfant par position donnee.

    La forme IMBRIQUEE est la seule ou l'extracteur voit des enfants. Elle est rare dans
    le corpus reel -- c'est un constat separe, ecrit dans `reference/rules-dhsf-normes.md`
    -- mais c'est bien elle que la regle traite.
    """
    L = ["[masque]", " [page]", "  numero=3", "  [groupbox]", "   [presentation]",
         "    position=0,0", "    taille=%d,200" % hauteur]
    for i, (y, x) in enumerate(positions):
        L += ["   [champ]", "    id=%d" % (100 + i), "    [presentation]",
              "     position=%d,%d" % (y, x), "     taille=10,40"]
    L += [" [/page]", "[/masque]"]
    return "\r\n".join(L) + "\r\n"


def ecrire(tmp, nom, contenu):
    p = os.path.join(tmp, nom)
    io.open(p, "w", encoding="iso-8859-1", newline="").write(contenu)
    return p


def e20(chemin):
    """Rend (declenche, min_attendu) pour E20 sur ce fichier."""
    lines = io.open(chemin, encoding="iso-8859-1").read().splitlines()
    findings = []
    mod.check_E20(None, lines, findings)
    f = [x for x in findings if x.get("rule") == "E20"]
    return (bool(f), f[0]["message"] if f else "")


def main():
    # Sortie forcee en UTF-8 : ces lignes portent des guillemets francais et la
    # console Windows est en cp1252.
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="groupbox_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    try:
        # --- 1. grille 2x2 : 4 enfants, 2 lignes -> min 38, H=40 passe ------------------
        grille = ecrire(tmp, "grille.dhsf",
                        masque(40, [(9, 5), (9, 100), (23, 5), (23, 100)]))
        decl, msg = e20(grille)
        check("1. grille 2x2 (4 enfants, 2 lignes, H=40) n'est pas signalee",
              not decl, msg)

        # --- 2. 4 lignes distinctes, H=40 -> min 58, doit etre signale -----------------
        empile = ecrire(tmp, "empile.dhsf",
                        masque(40, [(9, 5), (23, 5), (37, 5), (51, 5)]))
        decl, msg = e20(empile)
        check("2. 4 lignes distinctes avec H=40 est bien signalee", decl, msg)
        check("2b. le message annonce 4 lignes et non 4 enfants seulement",
              "4 ligne(s)" in msg, msg)

        # --- 3. l'extracteur distingue les deux comptes --------------------------------
        lines = io.open(grille, encoding="iso-8859-1").read().splitlines()
        gb = mod._extract_all_groupboxes(lines)
        check("3. l'extracteur rend un groupbox", len(gb) == 1, str(gb))
        if gb:
            check("3b. n_children=4 et n_lines=2 sur la grille",
                  gb[0]["n_children"] == 4 and gb[0].get("n_lines") == 2,
                  "n_children=%s n_lines=%s" % (gb[0]["n_children"], gb[0].get("n_lines")))

        # --- 4. TEMOIN : la lecture fautive donne un verdict different -----------------
        # On rejoue « compter les enfants » sur le fixture du cas 1. Si cette lecture
        # concluait comme la bonne, le cas 1 ne discriminerait rien.
        if gb:
            min_faux = gb[0]["n_children"] * 10 + 18          # l'ancien calcul : 58
            min_bon = gb[0]["n_lines"] * 10 + 18              # le bon : 38
            check("4. temoin : l'ancienne lecture rejetait ce que la bonne accepte",
                  gb[0]["h"] < min_faux and gb[0]["h"] >= min_bon,
                  "H=%d min_faux=%d min_bon=%d" % (gb[0]["h"], min_faux, min_bon))

        # --- 5. enfant sans position lisible : repli, pas disparition ------------------
        sans_pos = ("[masque]\r\n [page]\r\n  numero=3\r\n  [groupbox]\r\n"
                    "   [presentation]\r\n    position=0,0\r\n    taille=20,200\r\n"
                    "   [champ]\r\n    id=100\r\n"
                    "   [champ]\r\n    id=101\r\n"
                    " [/page]\r\n[/masque]\r\n")
        p5 = ecrire(tmp, "sans_pos.dhsf", sans_pos)
        lines5 = io.open(p5, encoding="iso-8859-1").read().splitlines()
        gb5 = mod._extract_all_groupboxes(lines5)
        check("5. sans position lisible, n_lines retombe sur n_children",
              len(gb5) == 1 and gb5[0].get("n_lines") == gb5[0]["n_children"] == 2,
              str(gb5))
        decl5, _ = e20(p5)
        check("5b. et la regle se declenche toujours (H=20 < 2*10+18)", decl5)

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
