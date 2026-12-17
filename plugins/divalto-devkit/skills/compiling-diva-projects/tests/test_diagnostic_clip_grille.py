#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le diagnostic d'un « Objet en dehors de la clip grille » juge la page comme DHSF04/DHSF05.

La borne de `manipulating-dhsf-screens` (DHSF05) est `9 x nb_lig`, mesuree sur les masques du
standard X.13 ; le diagnostic de ce skill disait `14 x nb_lig` : un objet entre les deux etait
annonce sans saturation alors que xwin7 le signale. Et il comptait ce qui est sous un tableau
(ses colonnes, dans le repere du tableau) : au standard, 1 316 masques accuses a tort. Le masque
fabrique (noms neutres) porte une colonne et une taille 65530 hors bornes, qui ne doivent pas compter ;
un bouton de groupe radio pose apres le tableau, en coordonnees de page, compte.

Lancer :
    py compiling-diva-projects/tests/test_diagnostic_clip_grille.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "scripts")))
sys.dont_write_bytecode = True
from parse_compilation import compute_dhsf_bounds, diagnose_clip_grille  # noqa: E402

MASQUE = """[masque]
 nom="ZZEXEMPLE"
[page]
 numero=1
 nb_lig=30
 nb_col=120
 [tableau]
  [presentation]
   position=72,6
   taille=%d,100
   id=2
  [champ_tableau]
   [presentation]
    position=300,600
    taille=8,40
    id=3
 [panel_wpf]
  [presentation]
   position=200,6
   taille=65530,65530
   id=4
"""
# Apres le tableau : un groupe radio, son bouton un cran plus bas (en coordonnees de page)
RADIO = """ [groupe_radio]
  [presentation]
   position=200,6
   taille=30,100
   id=5
  [radio_bouton]
   [presentation]
    position=265,10
    taille=9,74
    id=6
"""


def page(h, apres=""):
    tmp = tempfile.mkdtemp(prefix="clipdiag_")
    try:
        p = os.path.join(tmp, "zzexemple.dhsf")
        with open(p, "wb") as f:
            f.write(((MASQUE % h) + apres).replace("\n", "\r\n").encode("iso-8859-1"))
        pages = compute_dhsf_bounds(p)
        diag = diagnose_clip_grille({"message": "Page 1. Warning : 8 , Objet en dehors de la clip grille",
                                     "source_file": "zzexemple.dhsf"}, base_dir=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return pages[0], diag


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    p, d = page(208)                     # 72 + 208 = 280 : au-dela de 270, en deca de 420
    ok = p["bound_y"] == 270 and p["saturation_y"] is True and d["cause"] == "Y" and "nb_lig*9=270" in d["detail"]
    print("  %s 280 sur une page de 30 lignes : saturation en hauteur, borne 9 x 30 = 270" % ("OK  " if ok else "ECHEC"))
    echecs += not ok
    p, d = page(198)                     # 72 + 198 = 270 : la borne, incluse
    ok = p["saturation_y"] is False and p["saturation_x"] is False
    print("  %s 270 exactement : pas de saturation (borne incluse) ; la colonne et la taille 65530 "
          "hors bornes ne comptent pas" % ("OK  " if ok else "ECHEC"))
    echecs += not ok
    p, d = page(100, apres=RADIO)        # tableau court (172) ; le bouton descend a 265 + 9 = 274
    ok = p["saturation_y"] is True and p["saturation_x"] is False and d["cause"] == "Y"
    print("  %s un bouton de groupe radio pose apres le tableau compte : 274 > 270" % ("OK  " if ok else "ECHEC"))
    echecs += not ok
    print("")
    print("BILAN : %s" % ("3/3 cas OK" if not echecs else "%d/3 cas en ECHEC" % echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
