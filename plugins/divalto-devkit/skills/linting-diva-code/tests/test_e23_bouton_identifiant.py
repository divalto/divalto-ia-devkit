#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E23 : un bouton de toolbar ou un choix de menu a traitement sans `wid_ressource`.

#832 : un bouton ajoute a la toolbar d'un zoom surcharge, sans `wid_ressource`. La documentation
impose l'identifiant (pages « Boutons » et « XmeToolbarAddButton ») ; aucun bouton a traitement du
standard X.13 n'en manque. Essai : sans `wid_ressource` ni `wnom`, le masque compile et s'ouvre --
la regle est un **warning**. L'erreur d'execution rapportee dans #832 n'a pas ete reproduite : ni le
message ni la fiche ne la citent (cas 1 et 7).

Ce que la suite garde :
  1. la situation du partenaire : un bouton de toolbar a `warret`, sans `wid_ressource`, a cote d'un
     bouton correct -> un seul E23, warning, a la ligne du bouton fautif, message sans « 73 » ;
  2. `wid_ressource=""` (present mais vide) -> E23 ;
  3. un choix de `[menu]` a `wtrait_chaine`, sans identifiant -> E23 ;
  4. un bouton pose dans une page (`[bouton_graphique]`) a `warret`, sans identifiant -> rien (le
     standard en porte 870 sur 892) ;
  5. un separateur de toolbar (sans traitement), sans identifiant -> rien ;
  6. le gabarit de zoom du skill `manipulating-dhsf-screens` -> rien ; le meme, prive du
     `wid_ressource` d'un bouton -> un constat a ce bouton : ses attributs ne sont indentes que d'un
     espace sous `[param_bouton]`, et une lecture qui les perdrait ne verrait aucun traitement ;
  7. la page de la regle : ligne de table et fiche, `warning`, « sa cause n'est pas etablie », le critere (`wetype_trait`) ;
  8. un bouton `wetype_trait=procedure` sans `wid_ressource` -> E23 ; `wtrait_diva` seul -> rien ;
  9. un `[param_bouton]` a `warret` sans `wid_ressource` ecrit dans le `[diva]` et le `[diva_base]` -> rien (le code
     n'est pas du masque) ; les memes lignes dans les ressources -> un constat.

Fichiers DIVA fabriques en ISO-8859-1 + CRLF, noms neutres, dans un repertoire temporaire supprime.

Lancer :
    py linting-diva-code/tests/test_e23_bouton_identifiant.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
PAGE = os.path.join(SKILL, "reference", "rules-project.md")
GABARIT = os.path.join(os.path.dirname(SKILL), "manipulating-dhsf-screens", "templates", "template_zoom_sql.dhsf")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def masque(ressources, page=()):
    """Un masque de zoom minimal : une page, ses objets (`page`), puis les ressources donnees."""
    return (["[masque]", ' feuille_style="fstylewpf.dhfi"', " type_masque=2",
             "[page]", " numero=1", " [champ]", "  [presentation]", "   position=10,10", "   id=2",
             "  [traitements]", "   microbol_click=8002"]
            + list(page)
            + ["[ressources]"] + list(ressources)
            + ["[diva]", "Public Record \"ddsys.dhsd\" rowinfo zoomselection", "[/diva]", "[diva_base]", "[/diva]"])


def lint(chemin_ou_lignes):
    """Les constats E23 du vrai linter : sur un fichier existant, ou sur un masque fabrique."""
    tmp = None
    try:
        if isinstance(chemin_ou_lignes, str):
            p = chemin_ou_lignes
        else:
            tmp = tempfile.mkdtemp(prefix="zz_e23_")
            p = os.path.join(tmp, "zzez832_sql.dhsf")
            with open(p, "wb") as f:
                f.write(("\r\n".join(chemin_ou_lignes) + "\r\n").encode("iso-8859-1"))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-B", LINT, "--path", p, "--rules", "E23", "--format", "json"],
                           capture_output=True, env=env, timeout=120)
        assert r.returncode in (0, 1), "lint_diva.py rc=%d : %s" % (
            r.returncode, r.stderr.decode("utf-8", "replace")[:300])
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        return [c for k in ("errors", "warnings", "infos") for c in js[k] if c.get("rule") == "E23"]
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


BOUTON_CORRECT = ["  [item]", "   [param_bouton]", '    wnom="PREMIER"', '    wid_ressource="PREMIER"',
                  "    wetype_trait=arret", "    warret=8"]


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`]", "", t).split())


@cas("1. #832 -- un bouton ajoute a la toolbar d'un zoom, a warret sans wid_ressource : un E23, warning, a sa "
     "ligne, message sans « 73 »")
def cas1():
    lignes = masque([" [toolbar]", '  ident="ZOOM"'] + BOUTON_CORRECT
                    + ["  [item]", "   [param_bouton]", '    wnom=".TOOLBAR"', '    wtexte="Action zz"',
                       "    wetype_trait=arret", "    warret=1001"])
    c = lint(lignes)
    attendu = len(lignes) - lignes[::-1].index("   [param_bouton]")
    assert len(c) == 1, "attendu un seul constat (le bouton correct ne compte pas) : %s" % c
    assert c[0]["severity"] == "warning", "decision : warning, pas %s" % c[0]["severity"]
    assert c[0]["line"] == attendu, "ligne %s, attendu %d (le [param_bouton] fautif)" % (c[0]["line"], attendu)
    assert "wid_ressource" in c[0]["message"] and "73" not in c[0]["message"], (
        "le message nomme wid_ressource et ne cite pas l'Erreur 73 (non reproduite) : %r" % c[0]["message"])
    return c[0]["message"][:70]


@cas("2. wid_ressource present mais vide : E23")
def cas2():
    c = lint(masque([" [toolbar]", '  ident="ZOOM"', "  [item]", "   [param_bouton]", '    wnom=".TOOLBAR"',
                     '    wid_ressource=""', "    wetype_trait=arret", "    warret=1001"]))
    assert len(c) == 1, c
    return "un constat"


@cas("3. un choix de [menu] a wtrait_chaine, sans identifiant : E23")
def cas3():
    c = lint(masque([" [menu]", '  ident="MENU"', "  [item]", "   [param_bouton]", '    wnom=".MENU"',
                     '    wtexte="Choix zz"', '    wtrait_chaine="#f5"']))
    assert len(c) == 1 and c[0]["severity"] == "warning", c
    return "un constat"


@cas("4. un [bouton_graphique] de page a warret, sans identifiant : rien (hors toolbar et menu)")
def cas4():
    page = [" [bouton_graphique]", "  [presentation]", "   position=40,10", "   id=3", "  [param_bouton]",
            '   wnom=".BOUTON"', '   wtexte="Zz"', "   warret=1002"]
    c = lint(masque([" [toolbar]", '  ident="ZOOM"'] + BOUTON_CORRECT, page=page))
    assert not c, "un bouton de page n'est pas vise : %s" % c
    return "aucun constat"


@cas("5. un separateur de toolbar, sans traitement ni identifiant : rien")
def cas5():
    c = lint(masque([" [toolbar]", '  ident="ZOOM"', "  [item]", "   type=sep", "   dessin=sep",
                     "   [param_bouton]", '    wnom=""'] + BOUTON_CORRECT))
    assert not c, "un bouton sans traitement n'est pas vise : %s" % c
    return "aucun constat"


@cas("6. le gabarit de zoom (attributs indentes d'un espace sous [param_bouton]) : rien tel quel, et un "
     "constat des qu'un de ses boutons perd son identifiant -- ses attributs sont bien lus")
def cas6():
    assert os.path.isfile(GABARIT), "gabarit introuvable : %s" % GABARIT
    texte = io.open(GABARIT, "rb").read().decode("iso-8859-1").replace("\r\n", "\n")
    assert re.search(r"(?m)^   \[param_bouton\]\n    wnom=", texte), (
        "le gabarit ne porte plus la forme que ce cas exerce (attributs a un espace sous [param_bouton])")
    c = lint(GABARIT)
    assert not c, "le gabarit identifie tous ses boutons : %s" % c
    # Sans ce second temps, le cas passerait aussi avec une lecture qui perd les attributs (aucun
    # traitement vu, donc aucun constat).
    lignes = texte.split("\n")
    assert lignes.count('    wid_ressource="PREMIER"') == 1, "bouton PREMIER du gabarit introuvable"
    i = lignes.index('    wid_ressource="PREMIER"')
    c = lint(lignes[:i] + lignes[i + 1:])
    assert len(c) == 1 and c[0]["line"] == i - 1, (
        "le bouton PREMIER prive de son identifiant doit donner un E23 a son [param_bouton] (ligne %d) : %s"
        % (i - 1, c))
    return "aucun constat tel quel ; un, a la bonne ligne, sans l'identifiant du bouton PREMIER"


@cas("7. la page de la regle : ligne de table et fiche, warning ; l'erreur rapportee dans #832, non "
     "reproduite, n'y est pas ecrite")
def cas7():
    t = io.open(PAGE, encoding="utf-8").read()
    assert re.search(r"(?m)^\| E23 \| warning \|.*wid_ressource", t), "ligne de table E23 absente"
    m = re.search(r"### E23.*?(?=\n### |\Z)", t, re.S)
    assert m, "fiche E23 introuvable"
    s = plat(m.group(0))
    for attendu in ("XmeToolbarAddButton", "Boutons", "[toolbar]", "[menu]", "[bouton_graphique]",
                    "Warning", "compile", "0 constat", "wetype_trait",
                    "la seule presence de wtrait_diva ne compte pas", "que le linter ne lit pas"):
        assert attendu in s, "fiche E23 -- absent : %s" % attendu
    assert not re.search(r"Erreur 73|non trouve|cas rapporte|rapportee a l'execution", s), (
        "fiche E23 -- l'erreur rapportee dans #832, non reproduite, est encore ecrite")
    return "table et fiche"


@cas("8. un bouton a procedure Diva (wetype_trait=procedure + wtrait_diva) sans wid_ressource : E23 ; wtrait_diva seul, "
     "sans wetype_trait ni autre traitement : rien")
def cas8():
    c = lint(masque([" [toolbar]", '  ident="ZOOM"', "  [item]", "   [param_bouton]", '    wnom=".TOOLBAR"',
                     '    wtexte="Action zz"', "    wetype_trait=procedure", '    wtrait_diva="Zz_Clic"']))
    assert len(c) == 1 and c[0]["severity"] == "warning", "bouton a procedure sans identifiant : %s" % c
    c = lint(masque([" [toolbar]", '  ident="ZOOM"', "  [item]", "   [param_bouton]", '    wnom=".TOOLBAR"',
                     '    wtrait_diva="Zz_Clic"']))
    assert not c, "wtrait_diva seul ne declare aucun traitement : %s" % c
    return "procedure signalee ; wtrait_diva seul muet"


@cas("9. un [toolbar] / [param_bouton] a warret sans wid_ressource ecrit dans le [diva] et le [diva_base] : rien -- "
     "le code n'est pas du masque ; les memes lignes dans les ressources : un constat")
def cas9():
    bouton = [" [toolbar]", '  ident="ZZ"', "  [item]", "   [param_bouton]", '    wnom=".TOOLBAR"',
              "    wetype_trait=arret", "    warret=1001"]
    lignes = masque([" [toolbar]", '  ident="ZOOM"'] + BOUTON_CORRECT)
    i = lignes.index("[/diva]")
    lignes = lignes[:i] + bouton + lignes[i:]
    j = lignes.index("[diva_base]") + 1
    lignes = lignes[:j] + bouton + lignes[j:]
    c = lint(lignes)
    assert not c, "les blocs [diva] / [diva_base] ne sont pas lus comme du masque : %s" % c
    c = lint(masque([" [toolbar]", '  ident="ZOOM"'] + BOUTON_CORRECT + bouton[2:]))
    assert len(c) == 1, "temoin : les memes lignes dans les ressources donnent un constat : %s" % c
    return "rien dans le code ; un constat dans les ressources"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
