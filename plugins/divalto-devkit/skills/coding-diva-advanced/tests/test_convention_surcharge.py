#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La convention de nommage des surcharges, confrontee a la mesure.

La page enseignait le suffixe `u` comme LA convention. Mesure sur le pack
`v2026_erpX13_p223a` : les **4 193** modules `.dhsp` qui declarent un `OverWrittenBy` le
font a **99,4 %** par SUBSTITUTION `t` -> `u`, et les **267** RecordSql `.dhsq` a **100 %**
par SUFFIXE `u`. C'est donc le **type de fichier** qui tranche.

**Pourquoi cette suite a laisse passer une regle fausse.** Ses cas ancraient des
formulations, pas des mesures : ils verifiaient que « 99,7 % » figurait quelque part dans
la page, sans savoir a quelle famille ce chiffre etait attache. Echanger les deux
pourcentages entre les lignes du tableau les laissait tous verts. Ils lisent desormais
**la ligne de chaque famille**, ce qui rend l'inversion detectable.

Ce que ces cas gardent :

- **2 a 2d** : chaque famille porte SA part, sur SA ligne -- l'inversion tombe.
- **3, 3b** : les deux formulations d'autorite de l'ancienne page ne reviennent pas.
- **4** : la reserve sur les `.dhoq` est levee **dans le bon sens**, avec le compte.
- **5c** : la page citee porte reellement ce qu'on lui attribue, pas seulement elle existe.
- **7, 7b** : l'`evals.json` n'attend plus la mauvaise reponse.

Lancer :
    py coding-diva-advanced/tests/test_convention_surcharge.py
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PAGE = os.path.join(SKILL, "reference", "overwrite-pattern.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
EVALS = os.path.join(SKILL, "evals.json")


def main():
    # Sortie forcee en UTF-8 : ces lignes portent des guillemets francais et la
    # console Windows est en cp1252.
    try:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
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

    page = io.open(PAGE, encoding="utf-8").read()

    # --- 1. la regle d'or, et elle donne la commande ---------------------------------
    check("1. la regle d'or est en tete de la page",
          "Regle d'or -- le nom de la surcharge se LIT" in page)
    # La commande ne doit PAS etre ancree : c'est l'ancrage `^` qui a rendu la
    # premiere mesure aveugle a 81 % des modules. Et il en faut une seconde pour
    # les `.dhsq`, dont l'attribut vit dans la balise ouvrante.
    check("1b. elle donne une commande NON ancree pour les modules",
          'grep -i "OverWrittenBy"' in page
          and 'grep -i "^\\s*OverWrittenBy"' not in page)
    check("1c. et une commande pour les RecordSql",
          "head -1" in page and ".dhsq" in page)
    i_or = page.find("Regle d'or")
    i_h1 = page.find("# ")
    check("1d. elle est AVANT la hierarchie de surcharge",
          0 <= i_or < page.find("## Hierarchie de surcharge"),
          "or=%d hier=%d" % (i_or, page.find("## Hierarchie de surcharge")))
    # Le cout mesure chez un partenaire (lignes detruites, recuperation) n'a pas ete reproduit : la
    # regle d'or garde le mecanisme (nom deja pris, renommage qui ecrase, compilation verte), pas le cout.
    check("1e. la regle d'or dit le mecanisme, sans le cout mesure chez un partenaire",
          "la compilation reste verte" in page
          and not any(r in page for r in ("chez un partenaire", "307 lignes", "via SVN")))

    # --- 2. les deux familles, chacune sur SA ligne ------------------------------------
    # Lire la page entiere laissait passer l'inversion des deux pourcentages : le chiffre
    # etait present, mais rien ne disait a quelle famille il appartenait.
    def ligne_de(motif):
        return next((l for l in page.splitlines()
                     if l.startswith("|") and motif in l), "")

    l_dhsp = ligne_de("`.dhsp`")
    l_dhsq = ligne_de("`.dhsq`")
    check("2. la ligne .dhsp porte la SUBSTITUTION et sa part",
          "substitution" in l_dhsp.lower() and "99,4 %" in l_dhsp, l_dhsp[:120])
    check("2b. et le sens de la substitution est dit",
          "`t` -> `u`" in l_dhsp or "`t` -> `u`" in page, l_dhsp[:120])
    check("2c. la ligne .dhsq porte le SUFFIXE et sa part",
          "suffixe" in l_dhsq.lower() and "100 %" in l_dhsq, l_dhsq[:120])
    check("2d. les deux parts ne sont pas interverties",
          "100 %" not in l_dhsp and "99,4 %" not in l_dhsq,
          "dhsp=%r dhsq=%r" % (l_dhsp[:60], l_dhsq[:60]))
    check("2e. le corpus est NOMME, et ce n'est pas un chemin de poste",
          "v2026_erpX13_p223a" in page and "DGS" not in page)
    check("2f. les exceptions sont nommees, pas seulement comptees",
          "divaltouser" in page and "clientswdhub" in page)

    # --- 3. les enonces faux ont disparu -----------------------------------------------
    check("3. plus de « convention documentee, pas une simple habitude »",
          "convention documentee" not in page)
    check("3b. plus de « Convention stricte ... suffixe `U` »",
          "Convention stricte sur le nommage : suffixe" not in page)

    # --- 4. ce qui n'est pas mesure est marque ------------------------------------------
    check("4. la reserve sur les .dhoq est levee, avec le compte",
          "**Verifie.**" in page and "267" in page
          and "Aucun `.dhsq`" not in page)
    check("4b. le niveau 2 est declare non mesure, sans etre nie",
          "niveau 2" in page and "n'est pas mesure" in page
          and "aucune source" not in page.lower())

    # --- 5. le renvoi au skill qui applique deja la regle --------------------------------
    check("5. la page renvoie a naming-diva-entities",
          "naming-diva-entities/reference/domain-prefixes.md" in page)
    cible = os.path.normpath(os.path.join(
        SKILL, "..", "naming-diva-entities", "reference", "domain-prefixes.md"))
    check("5b. et cette page existe vraiment", os.path.isfile(cible), cible)
    # Une cible qui existe ne prouve pas qu'elle PORTE ce qu'on lui attribue. La page
    # est citee pour la distinction prefixe module / prefixe surcharge : on l'exige.
    contenu = io.open(cible, encoding="utf-8").read() if os.path.isfile(cible) else ""
    check("5c. et elle porte bien la distinction qu'on lui attribue",
          "surcharge" in contenu.lower()
          and ("gtu" in contenu.lower() or "prefixe surcharge" in contenu.lower()),
          "page de %d octets" % len(contenu))

    # --- 6. le SKILL.md ne relaie plus la regle fausse -----------------------------------
    sk = io.open(SKILL_MD, encoding="utf-8").read()
    check("6. le sommaire ne dit plus « convention nommage U/UU »",
          "convention nommage U/UU" not in sk and "convention U," not in sk)
    check("6b. il dit que le nom se LIT",
          "le nom se LIT" in sk)

    # --- 7. l'eval n'attend plus la mauvaise reponse --------------------------------------
    ev = json.loads(io.open(EVALS, encoding="utf-8").read())
    brut = json.dumps(ev, ensure_ascii=False)
    check("7. l'eval n'attend plus « gtpz099u.dhsp (suffixe U) »",
          "gtpz099u.dhsp (suffixe U)" not in brut)
    check("7b. elle attend desormais un nom LU dans OverWrittenBy",
          "lu dans OverWrittenBy" in brut or "lu dans `OverWrittenBy`" in brut,
          brut[:0])

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
