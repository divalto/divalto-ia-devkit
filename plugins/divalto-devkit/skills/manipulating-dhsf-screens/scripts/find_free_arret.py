#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Propose le premier numero de point d'arret libre d'une plage, pour un masque et ses sources.

Un numero d'arret arrive dans `Harmony.DataArret` quel que soit son canal : bouton de toolbar ou
choix de menu (`warret=`), clic (`microbol_click=`), point d'arret avant / apres un champ
(`microbol_avant=`, `microbol_apres=`), `point_arret=`, `arret=`, `arret_dem_saisie=`, touche de
`[touches]`. Un numero ajoute doit donc etre libre dans TOUS ces canaux, et dans le code qui les
traite. La plage reservee au specifique est 1000..1999 (reference/bouton-toolbar-arret.md).

Numeros pris, lus :
  - dans les masques (`--masque`, repetable : le masque standard et sa surcharge) : les attributs
    ci-dessus, et les valeurs numeriques des sections `[touches]` ;
  - dans le code (`--source`, repetable : le module du zoom, sa surcharge, ses inclus utiles ; et
    les blocs `[diva]` / `[diva_base]` des masques) : `Harmony.DataArret` ou `Harmony.Arret` compare
    a un numero (`= 5001`), les `Case` d'un `Switch` ou d'un `Switch2` sur `Harmony.DataArret`
    (`Case <n>`, `Case Vsw = <n>`, `Vsw in (...)` -- `Vsw` est la valeur du `Switch`), les gardes de
    plage `Harmony.DataArret in(a..b, c)` (toute la plage est prise) et les numeros `<Arret>n` des
    boutons ajoutes par `XmeToolbarAddButton`.
Ce qui est reconnu sans pouvoir etre resolu -- une constante (`= C_ARRET_X`, `Case C_ARRET_X`), un
`<Arret>` calcule (`"<Arret>" ToString(...)`), une comparaison `>=`, `<=`, `<>`, `>`, `<` -- est rendu dans
`non_resolus`, a verifier a la main, jamais decide ; les numeros proposes (`libres`) n'en tiennent pas compte.

Le numero propose est libre DANS LES FICHIERS LUS : un source non passe peut le prendre.

Usage :
    py find_free_arret.py --masque <masque standard .dhsf> [--masque <surcharge u.dhsf>]
        --source <module du zoom .dhsp> [--source <surcharge .dhsp>] [--plage 1000-1999] [--count 1]

Sortie JSON (stdout) : success, plage, libres, pris_dans_la_plage, gardes_de_plage, non_resolus,
fichiers_lus, limites. Exit codes : 0 = au moins un numero libre, 1 = aucun dans la plage,
2 = erreur (fichier introuvable, plage invalide).
"""
import argparse
import json
import os
import re
import sys

PLAGE_DEFAUT = (1000, 1999)
# Page « XmeToolbarAddButton » de la documentation Divalto : numero d'arret « compris entre 1 et 65535 ».
NUMERO_MIN, NUMERO_MAX = 1, 65535

ATTRIBUTS_ARRET = ("warret", "microbol_click", "microbol_avant", "microbol_apres", "point_arret", "arret",
                   "arret_dem_saisie")

SECTION = re.compile(r"^(\s*)\[([^\]/]+)\]\s*$")
ATTRIBUT = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
BLOC_CODE = re.compile(r"^\s*\[(/?diva(?:_base)?)\]\s*$", re.IGNORECASE)

CHAMP = r"Harmony\.(?:Data)?Arret\b"
EGAL = re.compile(CHAMP + r"\s*=(?![=<>])\s*([A-Za-z_]\w*|\d+)", re.IGNORECASE)
GARDE = re.compile(CHAMP + r"\s+in\s*\(([^)]*)\)", re.IGNORECASE)
SWITCH = re.compile(r"^\s*switch(?:2|string)?\b(.*)$", re.IGNORECASE)
SWITCH_ARRET = re.compile(r"^\s*(switch2?)\s+" + CHAMP, re.IGNORECASE)
FIN_SWITCH = re.compile(r"^\s*endswitch\b", re.IGNORECASE)
CASE = re.compile(r"^\s*case\b(.*)$", re.IGNORECASE)
COMPARAISON = re.compile(CHAMP + r"\s*(>=|<=|<>|>|<)", re.IGNORECASE)
VSW_EGAL = re.compile(r"\bvsw\s*=(?![=<>])\s*([A-Za-z_]\w*|\d+)", re.IGNORECASE)
VSW_IN = re.compile(r"\bvsw\s+in\s*\(([^)]*)\)", re.IGNORECASE)
VSW_COMPARAISON = re.compile(r"\bvsw\s*(>=|<=|<>|>|<)", re.IGNORECASE)
LISTE_DE_VALEURS = re.compile(r"^\s*(?:\d+(?:\s*\.\.\s*\d+)?|[A-Za-z_]\w*)(?:\s*,\s*(?:\d+(?:\s*\.\.\s*\d+)?|[A-Za-z_]\w*))*\s*$")
ARRET_HMP = re.compile(r"<arret>(\s*\d+)?", re.IGNORECASE)

LIMITES = [
    "Commentaire `;` retire du code : un `;` dans une chaine coupe la ligne, la suite n'est pas lue.",
    "Une constante, un `<Arret>` calcule ou une comparaison (`>=`, `<=`, `<>`, `>`, `<`) n'est pas resolu : il est "
    "rendu dans non_resolus -- chercher la valeur a la main.",
    "Les numeros proposes (libres) ne tiennent pas compte de non_resolus : les relire avant de retenir un "
    "numero.",
    "Seuls les fichiers passes sont lus : un source non fourni (surcharge, inclus) peut prendre un numero.",
]


def lire(chemin):
    with open(chemin, "rb") as f:
        texte = f.read().decode("iso-8859-1")
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def sans_commentaire(ligne):
    return ligne.split(";", 1)[0]


def valeurs(liste, fichier, no, canal, releve):
    """Les elements d'une liste `a..b, c, IDENT` : plages, numeros, constantes non resolues."""
    for brut in liste.split(","):
        el = brut.strip()
        if not el:
            continue
        m = re.match(r"^(\d+)\s*\.\.\s*(\d+)$", el)
        if m:
            releve["gardes"].append({"de": int(m.group(1)), "a": int(m.group(2)), "fichier": fichier,
                                     "ligne": no})
        elif el.isdigit():
            releve["pris"].append({"numero": int(el), "canal": canal, "fichier": fichier, "ligne": no})
        else:
            releve["non_resolus"].append({"fichier": fichier, "ligne": no, "texte": el, "canal": canal})


def lire_code(lignes, fichier, releve):
    """Le code : (numero de ligne, texte) ; une pile de Switch dit si un `Case` porte sur l'arret, et comment."""
    pile = []  # par Switch ouvert : None (pas sur l'arret), "switch" ou "switch2"
    for no, brut in lignes:
        code = sans_commentaire(brut)
        if not code.strip():
            continue
        for m in EGAL.finditer(code):
            canal = "Harmony.%s =" % ("DataArret" if "data" in m.group(0).lower() else "Arret")
            v = m.group(1)
            if v.isdigit():
                releve["pris"].append({"numero": int(v), "canal": canal, "fichier": fichier, "ligne": no})
            else:
                releve["non_resolus"].append({"fichier": fichier, "ligne": no, "texte": brut.strip(),
                                              "canal": canal})
        for m in COMPARAISON.finditer(code):
            releve["non_resolus"].append({"fichier": fichier, "ligne": no, "texte": brut.strip(),
                                          "canal": "comparaison %s" % m.group(1)})
        for m in GARDE.finditer(code):
            valeurs(m.group(1), fichier, no, "garde in(...)", releve)
        for m in ARRET_HMP.finditer(code):
            if m.group(1):
                releve["pris"].append({"numero": int(m.group(1)), "canal": "<Arret> (XmeToolbarAddButton)",
                                       "fichier": fichier, "ligne": no})
            else:
                releve["non_resolus"].append({"fichier": fichier, "ligne": no, "texte": brut.strip(),
                                              "canal": "<Arret> calcule"})
        premier = code.split("|", 1)[0]
        s = SWITCH_ARRET.match(premier)
        if SWITCH.match(premier):
            pile.append(s.group(1).lower() if s else None)
        elif FIN_SWITCH.match(premier):
            if pile:
                pile.pop()
        else:
            c = CASE.match(premier)
            if c and pile and pile[-1]:
                lire_case(c.group(1), pile[-1], fichier, no, brut, releve)


def lire_case(texte, genre, fichier, no, brut, releve):
    """Un `Case` sous un Switch sur l'arret. `Switch2` : une liste de valeurs. `Switch` : une liste de valeurs, ou
    une condition qui nomme `Vsw` (la valeur du Switch)."""
    canal = "Case (%s Harmony.DataArret)" % ("Switch2" if genre == "switch2" else "Switch")
    if genre == "switch2" or LISTE_DE_VALEURS.match(texte):
        valeurs(texte, fichier, no, canal, releve)
        return
    for m in VSW_EGAL.finditer(texte):
        v = m.group(1)
        if v.isdigit():
            releve["pris"].append({"numero": int(v), "canal": canal + " Vsw =", "fichier": fichier, "ligne": no})
        else:
            releve["non_resolus"].append({"fichier": fichier, "ligne": no, "texte": brut.strip(), "canal": canal})
    for m in VSW_IN.finditer(texte):
        valeurs(m.group(1), fichier, no, canal + " Vsw in", releve)
    for m in VSW_COMPARAISON.finditer(texte):
        releve["non_resolus"].append({"fichier": fichier, "ligne": no, "texte": brut.strip(),
                                      "canal": canal + " Vsw %s" % m.group(1)})


def lire_masque(chemin, releve):
    """Les attributs d'arret et les `[touches]` hors code ; le code des blocs `[diva]` / `[diva_base]`."""
    pile, bloc, code = [], None, []
    for no, brut in enumerate(lire(chemin), 1):
        b = BLOC_CODE.match(brut)
        if b:
            if b.group(1).startswith("/"):
                lire_code(code, chemin, releve)
                bloc, code = None, []
            else:
                if bloc is not None:
                    lire_code(code, chemin, releve)
                bloc, code = b.group(1).lower(), []
            continue
        if bloc is not None:
            code.append((no, brut))
            continue
        m = SECTION.match(brut)
        if m:
            ind = len(m.group(1).expandtabs(1))
            while pile and pile[-1][0] >= ind:
                pile.pop()
            pile.append((ind, m.group(2).strip().lower()))
            continue
        a = ATTRIBUT.match(brut)
        if not a:
            continue
        cle, val = a.group(2).lower(), a.group(3).strip().strip('"').strip()
        ind = len(a.group(1).expandtabs(1))
        if pile and pile[-1][1] == "touches" and ind > pile[-1][0]:
            canal = "[touches] %s" % cle
        elif cle in ATTRIBUTS_ARRET:
            canal = cle
        else:
            continue
        if val.isdigit():
            releve["pris"].append({"numero": int(val), "canal": canal, "fichier": chemin, "ligne": no})
        elif val and canal in ATTRIBUTS_ARRET:
            releve["non_resolus"].append({"fichier": chemin, "ligne": no, "texte": brut.strip(), "canal": canal})
    if bloc is not None:
        lire_code(code, chemin, releve)


def plage(texte):
    m = re.match(r"^\s*(\d+)\s*-\s*(\d+)\s*$", texte or "")
    if not m:
        raise ValueError("plage illisible : %r (attendu A-B, par exemple 1000-1999)" % texte)
    de, a = int(m.group(1)), int(m.group(2))
    if not (NUMERO_MIN <= de <= a <= NUMERO_MAX):
        raise ValueError("plage %d-%d refusee : un numero d'arret est compris entre %d et %d (page "
                         "« XmeToolbarAddButton » de la documentation Divalto)" % (de, a, NUMERO_MIN, NUMERO_MAX))
    return de, a


def sortir(resultat, code):
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    sys.exit(code)


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Premier numero de point d'arret libre d'une plage, pour un masque et "
                                            "ses sources (sortie JSON).")
    p.add_argument("--masque", action="append", required=True, metavar="DHSF",
                   help="masque a lire (repetable : le masque standard et sa surcharge)")
    p.add_argument("--source", action="append", default=[], metavar="DHSP",
                   help="source de code a lire (repetable : le module du zoom, sa surcharge, ses inclus utiles)")
    p.add_argument("--plage", default="%d-%d" % PLAGE_DEFAUT,
                   help="plage cherchee, A-B (defaut %d-%d, la plage du specifique)" % PLAGE_DEFAUT)
    p.add_argument("--count", type=int, default=1, help="nombre de numeros libres a proposer (defaut 1)")
    args = p.parse_args()

    try:
        de, a = plage(args.plage)
    except ValueError as e:
        sortir({"success": False, "error": str(e)}, 2)
    if args.count < 1:
        sortir({"success": False, "error": "--count doit valoir au moins 1"}, 2)
    absents = [f for f in args.masque + args.source if not os.path.isfile(f)]
    if absents:
        sortir({"success": False, "error": "fichier(s) introuvable(s) : %s" % ", ".join(absents)}, 2)
    # Un point d'arret est celui d'un masque ecran : un masque d'impression passe en --masque est refuse.
    impressions = [f for f in args.masque if os.path.splitext(f)[1].lower() == ".dhsi"]
    if impressions:
        sortir({"success": False, "error": "%s : masque(s) d'impression (.dhsi), que ce skill ne lit pas. "
                "Utiliser le skill manipulating-dhsi-screens." % ", ".join(impressions)}, 2)

    releve = {"pris": [], "gardes": [], "non_resolus": []}
    lus = []
    for f in args.masque:
        lire_masque(f, releve)
        lus.append({"fichier": f, "lu_comme": "masque"})
    for f in args.source:
        lire_code(list(enumerate(lire(f), 1)), f, releve)
        lus.append({"fichier": f, "lu_comme": "source"})

    pris = {r["numero"] for r in releve["pris"]}
    for g in releve["gardes"]:
        pris.update(range(g["de"], g["a"] + 1))
    libres = [n for n in range(de, a + 1) if n not in pris][:args.count]
    resultat = {
        "success": True,
        "plage": "%d-%d" % (de, a),
        "libres": libres,
        "pris_dans_la_plage": sorted((r for r in releve["pris"] if de <= r["numero"] <= a),
                                     key=lambda r: (r["numero"], r["fichier"], r["ligne"])),
        "gardes_de_plage": [g for g in releve["gardes"] if g["de"] <= a and g["a"] >= de],
        "non_resolus": releve["non_resolus"],
        "fichiers_lus": lus,
        "limites": LIMITES,
    }
    sortir(resultat, 0 if libres else 1)


if __name__ == "__main__":
    main()
