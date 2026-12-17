#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les enonces de la reference masque, confrontes a ce que l'outillage produit.

Des pages affirmaient le contraire de la realite ; elles sont corrigees. Deux enonces
sont confrontables ici, et c'est ce qui distingue ces cas d'un simple ancrage de phrase :

- **Le terminateur `[/diva]`** (cas 1 a 3). La page affirmait un terminateur UNIQUE pour
  les deux sections. Les trois templates livres et la sortie de `surcharge_mask.py` en
  portent DEUX. Ces cas confrontent la page a la production reelle : ils auraient fait
  tomber l'enonce faux le jour ou il a ete ecrit.
- **`colonnes_saisie`** (cas 4 a 6). Celui-la ne se confronte pas a du code : aucun script
  du skill n'emet cet attribut. Ce sont donc des **ancrages de phrase**, et il faut le dire
  plutot que le maquiller en test de comportement. Ce qui les justifie est ailleurs : une
  mesure sur les masques livres -- 63 720 occurrences de `colonnes_saisie` sur les
  2 438 masques du pack X.13, 324 570 sur les 13 161 de l'ensemble des packs --
  montre que Divalto fait massivement ce que la page interdisait.

  La page a ensuite affirme `colonnes_saisie >= longueur du champ` comme une
  contrainte de compilation. Le corpus la contredit : **4 594 champs livres sont
  en dessous**, dans 1 021 masques sur 2 024, et ces masques compilent. Les cas ne
  gardent donc plus une inegalite mais la MESURE, et ils refusent que la regle
  generale revienne -- c'est elle qui s'etait reintroduite, pas son sens.

Lancer :
    py manipulating-dhsf-screens/tests/test_enonces_masque.py
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SURCHARGE = os.path.join(SKILL, "scripts", "surcharge_mask.py")
TEMPLATES = os.path.join(SKILL, "templates")
CHAMP_MD = os.path.join(SKILL, "reference", "composant-champ.md")
SURCH_MD = os.path.join(SKILL, "reference", "dhsf-overwrite-pattern.md")


def lire(p):
    return io.open(p, encoding="iso-8859-1").read()


def compter(texte, balise):
    return sum(1 for l in texte.splitlines() if l.strip() == balise)


def main():
    # Sortie forcee en UTF-8 : ces lignes portent des guillemets francais et la
    # console Windows est en cp1252.
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="enonces_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    try:
        # --- 1. les templates livres portent DEUX terminateurs -------------------------
        for nom in sorted(os.listdir(TEMPLATES)):
            if not nom.endswith(".dhsf"):
                continue
            t = lire(os.path.join(TEMPLATES, nom))
            n = compter(t, "[/diva]")
            check("1. %s porte 2 terminateurs [/diva]" % nom, n == 2, "compte=%d" % n)

        # --- 2. surcharge_mask.py en produit DEUX --------------------------------------
        src = os.path.join(tmp, "gtez000_sql.dhsf")
        shutil.copy(os.path.join(TEMPLATES, "template_zoom_sql.dhsf"), src)
        sortie = os.path.join(tmp, "out")
        os.makedirs(sortie)
        r = subprocess.run([sys.executable, SURCHARGE, "--standard", src,
                            "--output-dir", sortie], capture_output=True)
        produits = [f for f in os.listdir(sortie) if f.endswith(".dhsf")]
        check("2. surcharge_mask.py produit un masque de surcharge",
              r.returncode == 0 and produits,
              (r.stdout + r.stderr).decode("cp1252", "replace")[-200:])
        if produits:
            t = lire(os.path.join(sortie, produits[0]))
            n = compter(t, "[/diva]")
            check("2b. la surcharge produite porte 2 terminateurs", n == 2,
                  "compte=%d dans %s" % (n, produits[0]))
            check("2c. et elle porte bien [diva] ET [diva_base]",
                  compter(t, "[diva]") == 1 and compter(t, "[diva_base]") == 1,
                  "diva=%d diva_base=%d"
                  % (compter(t, "[diva]"), compter(t, "[diva_base]")))

        # --- 3. la page ne doit plus annoncer un terminateur unique --------------------
        page = io.open(SURCH_MD, encoding="utf-8").read()
        check("3. la page n'annonce plus un `[/diva]` unique",
              "unique** `[/diva]`" not in page and "un **unique** `[/diva]`" not in page)
        check("3b. et elle dit que chaque section porte le sien",
              "chaque section porte son propre `[/diva]`" in page)

        # --- 4 a 6e. colonnes_saisie : ancrage de MESURE ------------------------------
        # Les deux premiers refusent l'enonce dangereux d'origine (plafonner sur la
        # Nature) ; les suivants refusent son remplacant, une inegalite generale que
        # le corpus livre contredit 4 594 fois.
        champ = io.open(CHAMP_MD, encoding="utf-8").read()
        check("4. la page n'enseigne plus `<= Nature`",
              "<= Nature" not in champ and "&lt;= Nature" not in champ)
        check("5. elle n'enseigne plus de plafonner sur la Nature",
              "Plafonner a la Nature" not in champ)
        check("6. elle n'affirme plus l'inegalite comme une regle generale",
              "Doit etre **>= la longueur du champ**" not in champ
              and "doit etre >= longueur du champ" not in champ)
        check("6b. elle dit que la regle generale n'est pas etablie",
              "La regle generale n'est pas etablie" in champ)
        check("6c. et elle porte le contre-exemple CHIFFRE du corpus",
              "4 594 champs" in champ and "1 021 masques" in champ)
        # L'Erreur 34 d'un integrateur n'a jamais ete reproduite (#767) : ni fait, ni
        # incident, ni « seul declencheur connu ». Le reste du skill : test_vecu_non_reproduit.
        check("6d. l'Erreur 34 rapportee, non reproduite, n'est plus ecrite",
              "Erreur numero 34" not in champ and "Erreur 34" not in champ
              and "incident reel" not in champ and "seul declencheur" not in champ)
        check("6e. la nature temporelle suit la largeur formatee",
              "largeur formatee" in champ and "jj/mm/aaaa" in champ)
        # L'interdiction du controle automatique est le seul enonce
        # ACTIONNABLE de la section : sans lui, on rejouerait la regle.
        check("6f. elle interdit d'ecrire un controle sur cette cle",
              "Ne pas ecrire de controle automatique" in champ)

        # --- 7. l'ordre de saisie est une section, plus une incise --------------------
        check("7. la section « Ordre de saisie » existe",
              "## Ordre de saisie" in champ)
        check("7b. elle dit que `id=` n'y joue aucun role",
              "n'y joue aucun role" in champ)
        check("7c. elle avertit sur add-field avec y_pos force",
              "y_pos" in champ and "fin de page" in champ)

        # --- 8 a 8d. la SECONDE implementation de la formule groupbox ------------------
        # Deux implementations suivent la page normative ; celle de
        # `lint_diva.py` a ses cas, celle-ci n'en avait AUCUN. Remettre « nombre
        # d'enfants » a la place de « lignes distinctes » laissait les deux skills verts.
        #
        # On appelle la fonction en unitaire : `dhsf_parser` ne declare pas `groupbox`
        # comme conteneur, donc passer par lui ne l'atteindrait jamais (c'est le constat
        # ecrit dans `linting-diva-code/reference/rules-dhsf-normes.md`).
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location(
            "dhsf_modify", os.path.join(SKILL, "scripts", "dhsf_modify.py"))
        _dm = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(_dm)

        def _arbre(hauteur, ys):
            return {"pages": [{"numero": 3, "elements": [{
                "type": "groupbox", "id": 5,
                "position": [0, 0], "taille": [hauteur, 200],
                "children": [{"type": "champ", "id": 100 + i,
                              "position": [y, 5 + 95 * (i % 2)], "taille": [10, 40]}
                             for i, y in enumerate(ys)],
            }]}]}

        def _dhsf01(res):
            return [v for v in (res or {}).get("violations", [])
                    if v.get("rule") == "DHSF01"]

        # grille 2x2 : 4 enfants, 2 lignes -> min 38, H=40 passe
        r = _dm.validate_groupbox_layout(_arbre(40, [9, 9, 23, 23]))
        check("8. grille 2x2 (4 enfants, 2 lignes, H=40) n'est pas signalee",
              not _dhsf01(r), str(_dhsf01(r))[:150])

        # 4 lignes distinctes : min 58, H=40 est bien signale
        r = _dm.validate_groupbox_layout(_arbre(40, [9, 23, 37, 51]))
        check("8b. 4 lignes distinctes avec H=40 est signalee", _dhsf01(r),
              "aucune violation DHSF01")

        # TEMOIN : les deux lectures donnent des verdicts DIFFERENTS sur le meme fixture.
        # Si elles concordaient, le cas 8 ne prouverait rien.
        # Le temoin precedent etait une IDENTITE sur les memes constantes : changer
        # `GROUPBOX_OVERHEAD` de 18 a 20 le laissait vrai. On confronte le code a la page
        # NORMATIVE, seule source de la formule.
        import re as _re
        norme_txt = io.open(os.path.join(SKILL, "reference", "normes-graphiques.md"),
                            encoding="utf-8").read()
        m_esp = _re.search(r"NbLignes \* espacement \((\d+)/", norme_txt)
        m_ovh = _re.search(r"espacement \([\d/]+\) \+ (\d+)", norme_txt)
        check("8c. le code applique les constantes de la page normative",
              m_esp and m_ovh
              and _dm.GROUPBOX_MIN_ESPACEMENT == int(m_esp.group(1))
              and _dm.GROUPBOX_OVERHEAD == int(m_ovh.group(1)),
              "page=%s/%s code=%s/%s"
              % (m_esp.group(1) if m_esp else None, m_ovh.group(1) if m_ovh else None,
                 _dm.GROUPBOX_MIN_ESPACEMENT, _dm.GROUPBOX_OVERHEAD))
        check("8c2. temoin : compter les enfants rejetterait la grille 2x2",
              4 * _dm.GROUPBOX_MIN_ESPACEMENT + _dm.GROUPBOX_OVERHEAD > 40
              >= 2 * _dm.GROUPBOX_MIN_ESPACEMENT + _dm.GROUPBOX_OVERHEAD)

        # DHSF02 : la reserve de titre n'etait mesuree par aucun cas.
        r2 = _dm.validate_groupbox_layout(_arbre(60, [14, 28]))
        r3 = _dm.validate_groupbox_layout(_arbre(60, [15, 29]))
        d2 = lambda x: [v for v in (x or {}).get("violations", [])
                        if v.get("rule") == "DHSF02"]
        check("8e. DHSF02 : Y(premier enfant) a 14 est signale, a 15 non",
              d2(r2) and not d2(r3),
              "a14=%s a15=%s" % (bool(d2(r2)), bool(d2(r3))))

        # et la formule reste celle de la page normative
        norme = io.open(os.path.join(SKILL, "reference", "normes-graphiques.md"),
                        encoding="utf-8").read()
        check("8d. la page normative dit toujours NbLignes",
              "NbLignes * espacement" in norme)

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
