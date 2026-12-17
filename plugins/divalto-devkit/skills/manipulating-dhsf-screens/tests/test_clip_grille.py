#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clip grille : la borne mesuree (9 x nb_lig), ce qui est sous un tableau, et ce qu'une
modification ajoute.

Le validateur bornait la hauteur a 14 x nb_lig - 30 : un masque que xwin7 signale ensuite
sortait valide (#1048). Il exemptait le [tableau] par son type et controlait ses colonnes,
qui sont dans le repere du tableau : 273 faux constats au standard X.13, et de vieux constats
noyaient les nouveaux apres une modification (#699). Masques fabriques aux noms neutres,
ISO-8859-1 + CRLF.

Lancer :
    py manipulating-dhsf-screens/tests/test_clip_grille.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MODIF = os.path.abspath(os.path.join(HERE, "..", "scripts", "dhsf_modify.py"))
CAS = []
TMP = None


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def masque(nom, h=195, entete="", objets="", coupure=""):
    """Une page de 30 lignes et 120 colonnes : un [groupbox], un [tableau] de hauteur `h` en
    Y=72 (descend jusqu'a 72 + h) ; sous lui, dans son repere, un [obj_texte], trois colonnes
    (X=6, 500, 530) et un [arbre], au-dela des bornes de la page. `coupure` s'insere avant la
    deuxieme colonne."""
    texte = """;>xwin4obj 1.0 20260101000000
[masque]
 nom="ZZEXEMPLE"
[page]
 numero=1
 libelle="Page exemple"
 nb_lig=30
 nb_col=120
 ident_unique=1
 offset_lig=0
 offset_col=0
%s [groupbox]
  [presentation]
   position=6,6
   taille=58,467
   id=1
   wstyle="GROUPE"
  [param_groupbox]
   texte="Groupe"
 [tableau]
  [presentation]
   position=72,6
   taille=%d,467
   id=2
   wstyle="TABLEAU_SAISI"
  [param_tableau]
   nom="ZZEXEMPLE_T"
  [obj_texte]
   [presentation]
    position=300,600
    taille=8,40
    id=11
  [champ_tableau]
   [presentation]
    position=10,6
    taille=8,40
    id=3
   [param_colonne]
    titre="Colonne A"
%s  [case_a_cocher_tableau]
   [presentation]
    position=10,500
    taille=8,20
    id=4
   [param_colonne]
    titre="Colonne B"
  [bitmap_variable_tab]
   [presentation]
    position=10,530
    taille=8,20
    id=6
   [param_colonne]
    titre="Colonne C"
  [arbre]
   [presentation]
    position=280,560
    taille=40,40
    id=10
%s""" % (entete, h, coupure, objets)
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def lancer(p, action="validate", params="{}"):
    r = subprocess.run([sys.executable, MODIF, "--path", p, "--action", action, "--params", params,
                        "--no-backup"], capture_output=True)
    return r.returncode, json.loads(r.stdout.decode("utf-8", "replace"))


def clip(js, champ="violations"):
    return [(v["rule"], v["type"], v["severity"]) for v in js[champ] if v["rule"] in ("DHSF04", "DHSF05")]


@cas("#1048 -- un tableau qui descend sous 9 x nb_lig : DHSF05 sur le tableau (388 > 270) ; il "
     "s'arrete a 270 : rien ; un de plus : DHSF05")
def cas1():
    rc, js = lancer(masque("zzh316.dhsf", h=316))
    assert clip(js) == [("DHSF05", "tableau", "warning")], js["violations"]
    assert "388" in js["violations"][0]["detail"] and "270" in js["violations"][0]["detail"], js["violations"][0]
    rc, js = lancer(masque("zzh198.dhsf", h=198))
    assert not clip(js), "borne incluse : 72 + 198 = 270 (%s)" % js["violations"]
    rc, js = lancer(masque("zzh199.dhsf", h=199))
    assert clip(js) == [("DHSF05", "tableau", "warning")], js["violations"]
    return "316 et 199 signales, 198 accepte"


@cas("#699 -- ce qui est sous un tableau (colonnes de tous types, un arbre, un texte), dans le "
     "repere du tableau, n'est pas juge contre la page, y compris apres un [commentaires] ecrit en "
     "colonne 0 ; un champ de la page qui deborde l'est (DHSF04), un bouton de groupe radio aussi "
     "(DHSF05)")
def cas2():
    rc, js = lancer(masque("zzcols.dhsf"))
    assert not clip(js), "colonnes exemptees : %s" % js["violations"]
    # Le contenu d'un [commentaires] est du texte libre en colonne 0 (les 29 du standard). Le
    # parseur le prenait pour la fin du tableau, et les colonnes qui suivent remontaient a la
    # page ; il le lit maintenant comme du texte : elles restent sous le tableau.
    p = masque("zzdetache.dhsf", coupure="  [commentaires]\n1\n")
    sys.dont_write_bytecode = True
    sys.path.insert(0, HERE_SCRIPTS)
    from dhsf_parser import parse_dhsf
    page = [e["type"] for e in parse_dhsf(p)["pages"][0]["elements"]]
    assert page == ["groupbox", "tableau"], page
    rc, js = lancer(p)
    assert not clip(js), "colonnes apres un [commentaires] exemptees : %s" % js["violations"]
    deborde = """ [champ]
  [presentation]
   position=200,470
   taille=8,20
   id=8
  [param_champ]
   nom="ZZV.Zz"
"""
    rc, js = lancer(masque("zzvrai.dhsf", objets=deborde))
    assert clip(js) == [("DHSF04", "champ", "warning")], js["violations"]
    # Un bouton radio est imbrique sous son groupe, en coordonnees de page : il est juge.
    radio = """ [groupe_radio]
  [presentation]
   position=200,6
   taille=30,100
   id=7
  [radio_bouton]
   [presentation]
    position=265,10
    taille=9,74
    id=9
"""
    rc, js = lancer(masque("zzradio.dhsf", objets=radio))
    assert clip(js) == [("DHSF05", "radio_bouton", "warning")], js["violations"]
    return "colonnes muettes, attachees ou detachees ; vrais debordements signales (champ, bouton radio)"


@cas("decision -- le clip grille est un avertissement, comme pour xwin7 : le masque reste valide "
     "et --action validate sort en 0")
def cas3():
    rc, js = lancer(masque("zzaverti.dhsf", h=316))
    assert rc == 0 and js["valid"] is True and js["success"] is True and clip(js), (rc, js)
    return "valid, exit 0, avertissement dit"


@cas("decision -- apres une modification, tout est liste, ce qu'elle ajoute en tete -- un ancien "
     "constat de meme regle et meme page reste ancien ; elle est valide si elle n'ajoute aucune "
     "erreur, et le verdict du masque (masque_valide) dit qu'il en portait deja une")
def cas4():
    au_bord = """ [champ]
  [presentation]
   position=120,440
   taille=8,36
   id=5
  [param_champ]
   nom="ZZV.Zz"
"""
    deja_hors = """ [champ]
  [presentation]
   position=200,470
   taille=8,20
   id=8
  [param_champ]
   nom="ZZV.Zw"
"""
    # erreur DHSF06 et avertissement DHSF04 (champ id 8, meme regle, meme page) deja la
    p = masque("zzmodif.dhsf", entete=" suiv=9\n", objets=au_bord + deja_hors)
    rc, js = lancer(p, "add-groupbox", json.dumps({"page_numero": 1, "texte": "G", "champs": [5]}))
    pv = js["post_validation"]
    assert js["success"] and pv["valid"] is True and pv["masque_valide"] is False and pv["preexistantes"] == 2, pv
    assert [(v["rule"], v["type"]) for v in pv["nouvelles"]] == [("DHSF04", "groupbox")] \
        and pv["violations"][0] == pv["nouvelles"][0], pv["violations"]
    assert sorted(v["rule"] for v in pv["violations"][1:]) == ["DHSF04", "DHSF06"], pv["violations"]
    temoin = masque("zzmodif2.dhsf", objets=au_bord)
    rc, js = lancer(temoin, "add-groupbox", json.dumps({"page_numero": 1, "texte": "G", "champs": [5]}))
    assert js["post_validation"]["preexistantes"] == 0, js["post_validation"]
    return "DHSF04 neuf (groupbox) en tete, DHSF04 et DHSF06 anciens a la suite ; modification valide, masque non"


@cas("decision -- une taille de 65530 (-6 en entier signe 16 bits : taille automatique), en hauteur "
     "comme en largeur, ne fait pas depasser la page ; un panel de taille reelle qui deborde est juge")
def cas5():
    panel = """ [panel_wpf]
  [presentation]
   position=200,6
   taille=65530,100
   id=9
 [panel_wpf]
  [presentation]
   position=200,6
   taille=20,65530
   id=12
"""
    rc, js = lancer(masque("zzpanel.dhsf", objets=panel))
    assert not clip(js), js["violations"]
    # Le panel est un objet de la page, il n'est pas exempte par son type : seule sa taille
    # automatique l'est. Temoin : de taille reelle, il deborde (200 + 80 = 280 > 270).
    reel = """ [panel_wpf]
  [presentation]
   position=200,6
   taille=80,100
   id=9
"""
    rc, js = lancer(masque("zzpanel2.dhsf", objets=reel))
    assert clip(js) == [("DHSF05", "panel_wpf", "warning")], js["violations"]
    return "axe en taille automatique non controle ; le panel lui-meme reste juge"


HERE_SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
GABARITS = os.path.abspath(os.path.join(HERE, "..", "templates"))


@cas("decision -- dhsf_add_fk suit la meme regle : les avertissements que le masque portait deja "
     "sont comptes a part, pas annonces comme ajoutes par la modification")
def cas6():
    import re
    p = os.path.join(TMP, "zzfk.dhsf")
    with open(os.path.join(GABARITS, "template_zoom_sql.dhsf"), "rb") as f:
        texte = f.read().decode("iso-8859-1")
    texte = re.sub(r"(?m)^(\s*nb_col=)\d+", r"\g<1>1", texte)      # chaque page : 1 colonne -> DHSF04
    with open(p, "wb") as f:
        f.write(texte.encode("iso-8859-1"))
    r = subprocess.run([sys.executable, os.path.join(HERE_SCRIPTS, "dhsf_add_fk.py"), "--path", p,
                        "--rsql", "RaceChienSQL", "--src-table", "RaceChien", "--fk", "Pay:T013:9053",
                        "--no-backup"], capture_output=True)
    js = json.loads(r.stdout.decode("utf-8", "replace"))
    pv = js["post_validation"]
    assert pv["preexistantes"] > 0 and pv["nouvelles"] == [] and pv["valid"] is True, pv
    return "%d avertissement(s) preexistant(s), aucun annonce comme nouveau" % pv["preexistantes"]


def main():
    global TMP
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        TMP = tempfile.mkdtemp(prefix="clip_")
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:600])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
        finally:
            shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
