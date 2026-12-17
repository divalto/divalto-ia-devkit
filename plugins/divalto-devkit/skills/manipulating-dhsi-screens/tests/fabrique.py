#!/usr/bin/env python3
"""Fabrique de masques d'impression .dhsi pour les tests (ISO-8859-1 + CRLF).

Un masque fabrique a la forme du standard : en-tete `;>xwin4obj imprimante`, [masque],
[enregistrements], un bloc de fond qui porte un [tableau_imp] et ses [colonne], un bloc de type
tableau dont les objets sont rattaches par id_tableau_parent_xmi / id_colonne_xmi, un [diva] et
un [diva_base]. Aucun fichier du standard n'est recopie.

Par defaut : tableau 324 en x=2, largeur 393 ; colonne 325 = [2, 74[, colonne 326 = [74, 394[.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))

DIVA_DEFAUT = [
    "Public Procedure Bloc_Fond_Av",
    "BeginP",
    "\tXmiSetAttribut('Mont_total', AN_VISIBILITE, AV_CACHE)",
    "\t; XmiSetAttribut('commente', AN_VISIBILITE, AV_CACHE)",
    "\tXmiSetAttribut('Mont_total', AN_TITRE, 'a;b') ; XmiSetAttribut('fin_de_ligne', AN_TITRE, 'x')",
    "\tXmiSetAttribut('Ligne' & i, AN_VISIBILITE, AV_CACHE)",
    "EndP",
]


def objet(type_, id_, x, y=0, larg=20, donnee=None, texte=None, noms=None, parent=324,
          col=325, params=None):
    return {"type": type_, "id": id_, "x": x, "y": y, "larg": larg, "donnee": donnee,
            "texte": texte, "noms": noms, "parent": parent, "col": col, "params": params or {}}


def objets_defaut(col_rich=326, x_rich=80):
    return [
        objet("champ", 330, 5, donnee="zz,code,zz", noms="mont_total"),
        objet("rich_edit", 331, x_rich, larg=313, donnee="zz,rtf,zz,1", col=col_rich,
              params={"param_rich_edit": [("largeur", "160")]}),
        objet("obj_texte", 332, 80, y=10, texte='"Libelle"', col=326),
    ]


def fabriquer(objets=None, colonnes=((325, 72), (326, 320)), diva=None, diva_base=(),
              bloc2_numero=2, i=" ", largeur_tableau=393):
    """Le texte du masque (lignes jointes par CRLF). `i` : l'indentation d'un niveau."""
    objets = objets_defaut() if objets is None else objets
    diva = DIVA_DEFAUT if diva is None else diva
    L = [";>xwin4obj     imprimante               6.0       20260101120000",
         "[masque]",
         i + 'utilisateur="ZZ"',
         i + 'date_modification="01/01/2026"',
         i + 'feuille_style="fstyleimp.dhfi"',
         i + "taille_ligne=9",
         i + "taille_colonne=4",
         i + "nombre_lignes=66",
         i + "dernier_id=400",
         i + "dernier_id_page=3",
         "[defaut]",
         "[enregistrements]",
         i + '"zzdd.dhsd",,zz,zz,1000,0',
         "[bloc]",
         i + "numero=1",
         i + 'libelle="Fond"',
         i + "taille=0",
         i + "type_bloc=fond",
         i + "debut=1",
         i + "fin=66",
         i + 'diva_avant="Bloc_Fond_Av"',
         i + "ident_unique=1",
         i + "[tableau_imp]",
         i * 2 + "[presentation]",
         i * 3 + "position=20,2",
         i * 3 + "taille=100,%d" % largeur_tableau,
         i * 3 + "id=324",
         i * 3 + 'wstyle="STD"',
         i * 2 + "[param_tableau]",
         i * 3 + 'nom="Tableau"',
         i * 2 + "[bloc_tab_xmi]",
         i * 3 + "ident_unique_bloc=2"]
    for cid, larg in colonnes:
        L += [i * 2 + "[colonne]",
              i * 3 + "[presentation]",
              i * 4 + "position=0,0",
              i * 4 + "taille=0,0",
              i * 4 + "id=%d" % cid,
              i * 4 + 'wstyle="STD"',
              i * 3 + "[param_colonne]",
              i * 4 + "largeur_colonne=%d" % larg]
    L += ["[bloc]",
          i + "numero=%d" % bloc2_numero,
          i + 'libelle="Lignes"',
          i + "taille=1",
          i + "type_bloc=tableau",
          i + "debut=1",
          i + "fin=0",
          i + "ident_unique=2"]
    for o in objets:
        L += [i + "[%s]" % o["type"],
              i * 2 + "[presentation]",
              i * 3 + "position=%d,%d" % (o["y"], o["x"]),
              i * 3 + "taille=9,%d" % o["larg"]]
        if o["noms"]:
            L.append(i * 3 + 'noms="%s"' % o["noms"])
        L += [i * 3 + "id=%d" % o["id"], i * 3 + 'wstyle="STD"']
        if o["col"] is not None:
            L += [i * 3 + "id_tableau_parent_xmi=%d" % o["parent"],
                  i * 3 + "id_colonne_xmi=%d" % o["col"]]
        if o["donnee"]:
            L += [i * 2 + "[description]", i * 3 + "donnee=%s" % o["donnee"]]
        if o["texte"]:
            L += [i * 2 + "[texte]", i * 3 + "texte=%s" % o["texte"]]
        for sec, cles in o["params"].items():
            L.append(i * 2 + "[%s]" % sec)
            L += [i * 3 + "%s=%s" % (k, v) for k, v in cles]
    L += [i + "[diva]"] + list(diva) + ["[/diva]", i + "[diva_base]"] + list(diva_base) \
        + ["[/diva]"]
    return "\r\n".join(L) + "\r\n"


def ecrire(chemin, texte):
    with open(chemin, "wb") as f:
        f.write(texte.encode("latin-1"))
    return chemin


def lancer(script, *args):
    """(code de retour, stdout) d'un script du skill."""
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8",
                                                                                 "replace")


class Cas:
    """Petit registre de cas : chaque fonction decoree est un cas ; main() les joue."""

    def __init__(self):
        self.liste = []

    def __call__(self, titre):
        def deco(fn):
            self.liste.append((titre, fn))
            return fn
        return deco

    def jouer(self):
        echecs = []
        for titre, fn in self.liste:
            try:
                note = fn()
                print("  OK   %s" % titre)
                if note:
                    print("         -> %s" % note)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:600])
            except Exception as e:  # noqa: BLE001
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:400]))
        print("")
        if echecs:
            print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(self.liste)))
            return 1
        print("BILAN : %d/%d cas OK" % (len(self.liste), len(self.liste)))
        return 0
