#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`extract_snippet` (_structural_parser.py, canonique) ne deborde pas de la procedure qu'il annonce.

#453 : un commentaire d'equivalence de touches (`case K_F10 ; = K_RETURN`) lu dans une AUTRE
procedure du meme fichier a ete pris pour une preuve sur la procedure etudiee. L'outil reproduisait
le piege : pour une procedure plus longue que la fenetre (30 lignes), le snippet etait centre sur la
ligne visee et borne au seul FICHIER -- presente sous le nom de la procedure englobante, il montrait
les lignes de la voisine. Mesure sur le standard X.13 : 212 640 lignes sur 1 889 474 (11,3 %).
Le snippet est desormais borne au bloc quand il est connu.

Ce que la suite garde :
  1. la fenetre s'arrete a la fin de la procedure (le commentaire de la voisine n'apparait pas) ;
  2. elle commence a sa declaration (rien de la procedure precedente) ;
  3. ce qui ne change pas : un bloc plus court que la fenetre est rendu en entier, une ligne hors de
     tout bloc garde une fenetre bornee au fichier ;
  4. les deux copies vendorees (`searching-erp-sources`, `reviewing-erp-doc`) sont identiques au
     canonique a l'octet : le vendoring copie, il ne reecrit pas ;
  5. un bloc non ferme (pas de `EndP`) s'arrete avant la declaration suivante : une ligne du bloc
     suivant porte le nom de celui-ci, et le snippet du bloc ouvert ne montre pas son voisin
     (variante fabriquee : 0 bloc non ferme sur les 4 541 `.dhsp` du standard X.13, sous-dossiers
     compris -- le compilateur refuse un `Procedure` sans `EndP` --, la borne reste defensive).

Fichier DIVA fabrique en ISO-8859-1 + CRLF, noms neutres, dans un repertoire temporaire supprime.

Lancer :
    py linting-diva-code/tests/test_snippet_borne.py
"""
import hashlib
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
RACINE_SKILLS = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.dont_write_bytecode = True
sys.path.insert(0, SCRIPTS)
import _structural_parser as sp  # noqa: E402

REMPLISSAGE = ["\tZzCompteur = ZzCompteur + %d" % i for i in range(1, 31)]
LIGNES = ([";* Fichier d'essai : deux procedures voisines", "Procedure Zz_Saisie"] + REMPLISSAGE
          + ["\tSwitch2 Harmony.Key", "\t\tcase K_F10", "\t\t\tZz_Controle", "\tendswitch", "endp",
             ";*", "Procedure Zz_Boucle", "\tSwitch2 Harmony.Key", "\t\tcase K_F10\t\t; = K_RETURN",
             "\t\t\tZzFini = 1", "\tendswitch"] + REMPLISSAGE + ["endp",
             ";*", "Procedure Zz_Courte"] + ["\tZzCourt = %d" % i for i in range(23)] + ["endp"])
# Un bloc non ferme (pas de EndP) suivi d'une procedure fermee : il s'arrete avant la declaration
# suivante -- sans cette borne, les lignes de Zz_Suivante etaient rendues sous le nom de Zz_Ouverte.
OUVERT = (["Procedure Zz_Ouverte"] + ["\tZzA = %d" % i for i in range(1, 21)]
          + ["Procedure Zz_Suivante", "BeginP"] + ["\tZzB = %d" % i for i in range(1, 21)] + ["EndP"])
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def fichier(contenu=None):
    """Les lignes relues par `read_diva_file`, depuis un fichier ISO-8859-1 + CRLF."""
    tmp = tempfile.mkdtemp(prefix="zz_snippet_")
    try:
        p = os.path.join(tmp, "zzdeux.dhsp")
        with open(p, "wb") as f:
            f.write(("\r\n".join(contenu or LIGNES) + "\r\n").encode("iso-8859-1"))
        return sp.read_diva_file(p)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def snippet(no, contenu=None):
    lignes = fichier(contenu)
    bloc = sp.find_enclosing_block(sp.parse_blocks(lignes), no)
    return bloc, sp.extract_snippet(lignes, no, 30, bloc)


@cas("1. #453 -- la fenetre s'arrete a la fin de la procedure : le commentaire de la voisine n'y est pas")
def cas1():
    no = LIGNES.index("\t\tcase K_F10") + 1
    bloc, (debut, fin, texte) = snippet(no)
    assert bloc and bloc.name == "Zz_Saisie", bloc
    assert bloc.decl_line <= debut and fin <= bloc.end_line, (
        "snippet l.%d-%d hors de Zz_Saisie (l.%d-%d)" % (debut, fin, bloc.decl_line, bloc.end_line))
    assert "K_RETURN" not in texte and "Zz_Boucle" not in texte, "la procedure voisine est montree"
    return "l.%d-%d dans Zz_Saisie (l.%d-%d)" % (debut, fin, bloc.decl_line, bloc.end_line)


@cas("2. #453 -- la fenetre commence a la declaration : rien de la procedure precedente")
def cas2():
    no = LIGNES.index("\t\tcase K_F10\t\t; = K_RETURN") + 1
    bloc, (debut, fin, texte) = snippet(no)
    assert bloc and bloc.name == "Zz_Boucle", bloc
    assert debut == bloc.decl_line and fin <= bloc.end_line, "snippet l.%d-%d" % (debut, fin)
    assert "Zz_Controle" not in texte, "la fin de Zz_Saisie est montree sous le nom de Zz_Boucle"
    return "l.%d-%d dans Zz_Boucle" % (debut, fin)


@cas("3. ce qui ne change pas : bloc court rendu entier, ligne hors bloc bornee au fichier")
def cas3():
    # 25 lignes : plus courte que la fenetre (30), plus longue qu'une demi-fenetre (15) ; la ligne
    # visee est la premiere du corps -- une fenetre bornee au bloc s'arreterait 15 lignes plus loin
    no = LIGNES.index("\tZzCourt = 0") + 1
    bloc, (debut, fin, texte) = snippet(no)
    assert bloc and bloc.name == "Zz_Courte" and bloc.end_line - bloc.decl_line + 1 == 25, bloc
    assert (debut, fin) == (bloc.decl_line, bloc.end_line), "bloc court non rendu entier : l.%d-%d" % (debut, fin)
    lignes = fichier()
    hors = LIGNES.index(";*") + 1
    assert sp.find_enclosing_block(sp.parse_blocks(lignes), hors) is None
    d, f, _t = sp.extract_snippet(lignes, hors, 30, None)
    assert (d, f) == (max(1, hors - 15), min(len(lignes), hors + 15)), (d, f)
    return "bloc court entier ; hors bloc l.%d-%d" % (d, f)


@cas("4. vendoring -- les deux copies sont identiques au canonique, a l'octet")
def cas4():
    def md5(p):
        with open(p, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    canon = md5(os.path.join(SCRIPTS, "_structural_parser.py"))
    ecarts = []
    for skill in ("searching-erp-sources", "reviewing-erp-doc"):
        copie = os.path.join(RACINE_SKILLS, skill, "scripts", "_structural_parser.py")
        assert os.path.isfile(copie), "copie absente : %s" % copie
        if md5(copie) != canon:
            ecarts.append(skill)
    assert not ecarts, "copie(s) differente(s) du canonique : %s -- recopier, verifier md5" % ecarts
    return "md5 %s x 3" % canon[:8]


@cas("5. #453 -- un bloc non ferme s'arrete avant la declaration suivante : nom et snippet justes")
def cas5():
    dans_suivante = OUVERT.index("\tZzB = 3") + 1
    bloc, (debut, fin, texte) = snippet(dans_suivante, OUVERT)
    assert bloc and bloc.name == "Zz_Suivante", "la ligne de Zz_Suivante est donnee a %s" % (bloc and bloc.name)
    assert "ZzA" not in texte, "le snippet de Zz_Suivante montre Zz_Ouverte : l.%d-%d" % (debut, fin)
    fin_ouverte = OUVERT.index("\tZzA = 18") + 1
    bloc, (debut, fin, texte) = snippet(fin_ouverte, OUVERT)
    decl_suivante = OUVERT.index("Procedure Zz_Suivante") + 1
    assert bloc and bloc.name == "Zz_Ouverte" and bloc.end_line is None, bloc
    assert fin < decl_suivante and "Zz_Suivante" not in texte and "ZzB" not in texte, (
        "le snippet de Zz_Ouverte (non fermee) deborde sur Zz_Suivante : l.%d-%d" % (debut, fin))
    return "Zz_Suivante nommee ; Zz_Ouverte bornee l.%d-%d" % (debut, fin)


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
