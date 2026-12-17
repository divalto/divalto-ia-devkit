#!/usr/bin/env python3
"""Fin de migration : chaque source du repertoire des sources a-t-elle son objet ?

Derniere etape du processus de migration. Une source sans objet n'a pas ete compilee :
c'est ainsi que passent a cote les sources qui ne sont declarees nulle part, ou dans un
`.dhps` que le `.dhpt` ne liste pas. Le controle sort leur LISTE.

Usage :
    py migrating-erp-downgrade/scripts/check_sources_objets.py \\
        --sources "<repertoire des sources du projet>" \\
        [--sources "<autre repertoire de sources, ex. celui des dictionnaires>"] \\
        --objets "<repertoire d'objets du projet>"

Les repertoires se lisent dans le `.dhpt` du projet (cf. understanding-integrator-workspace) ;
le script ne les devine pas.

Correspondance source -> objet (mesuree le 2026-09-29 sur un projet de surcharge X.13 : le
`buildall` compile 72 sources, dont 71 ont leur objet dans le projet -- la 72e, un dictionnaire
du pack standard, est compilee depuis son repertoire d'origine) : objet de meme nom, casse
ignoree, dans le repertoire d'objets, avec l'extension ci-dessous (CORRESPONDANCE).

Ecartes, et annonces en TETE du rapport :
- les copies `<nom>_base.dhsf` et `<nom>_base.dhsi` -- le standard d'origine d'un masque
  surcharge, garde pour le re-merge, jamais compile (22 sur 22 dans le meme projet) ;
- les includes (`.dhsp` compile DANS son hote, jamais seul) : nom `<xx>pc...` / `<xx>tc...`,
  ou en-tete `;>include` (mesure du 2026-09-30 sur le pack X.13 livre : 291 `.dhsp` nommes
  ainsi et 6 portant l'en-tete, aucun avec un objet).

Ce que le controle NE fait PAS, et le dit dans sa sortie (`ne_verifie_pas`) : il ne compare
aucune date, il ne dit pas si un objet est a jour de sa source, il ne lit pas le contenu
des objets, il ne parcourt pas les sous-repertoires (il les liste dans `non_controle`).

Sortie JSON sur stdout, resume lisible sur stderr.
Exit : 0 = chaque source controlee a son objet
       1 = au moins une source sans objet, ou aucune source trouvee (rien n'a ete controle)
       2 = erreur d'usage (repertoire absent)
"""

import argparse
import json
import os
import re
import sys

# Extension de la source -> extension de son objet. Mesure du 2026-09-29 : 71 sources du
# projet sur 71.
CORRESPONDANCE = {
    ".dhsp": ".dhop",
    ".dhsf": ".dhof",
    ".dhsi": ".dhoi",
    ".dhsq": ".dhoq",
    ".dhsd": ".dhod",
}

# Copies du standard d'origine d'un masque surcharge : jamais compilees (22 sur 22).
EXTENSIONS_BASE = (".dhsf", ".dhsi")
SUFFIXE_BASE = "_base"

# Includes : compiles dans leur hote, jamais seuls -- ils n'ont pas d'objet. Mesure du
# 2026-09-30 sur le pack X.13 livre : 291 `.dhsp` nommes `<xx>pc...` / `<xx>tc...`, aucun avec
# un `.dhop` (32 portent pourtant des procedures) ; 6 portant l'en-tete `;>include`, aucun non
# plus. « Declarations communes » et `Public Record` ne les distinguent pas : 964 et 2 705
# fichiers qui les portent ONT un objet.
NOM_INCLUDE = re.compile(r"(?i)^[a-z0-9]{2}(pc|tc)")
EN_TETE_INCLUDE = re.compile(r"(?i)^\s*;\s*>\s*include\b")

NE_VERIFIE_PAS = [
    "aucune date n'est comparee : un objet present peut etre plus ancien que sa source",
    "le contenu des objets n'est pas lu : un objet present n'est pas un objet valide",
    "les sous-repertoires ne sont pas parcourus (ils sont listes dans non_controle)",
    "seules les extensions de CORRESPONDANCE sont controlees (les autres sont comptees "
    "dans non_controle)",
]


def lister(repertoire):
    """(fichiers, sous-repertoires) du repertoire, sans descendre."""
    fichiers, sous = [], []
    for nom in sorted(os.listdir(repertoire), key=str.lower):
        (sous if os.path.isdir(os.path.join(repertoire, nom)) else fichiers).append(nom)
    return fichiers, sous


def est_include(chemin, nom):
    """'nom', 'en-tete' ou None : ce qui fait reconnaitre un include."""
    if NOM_INCLUDE.match(nom):
        return "nom"
    try:
        with open(chemin, "r", encoding="latin-1") as f:
            lues = 0
            for ligne in f:
                if not ligne.strip():
                    continue
                if EN_TETE_INCLUDE.match(ligne):
                    return "en-tete"
                lues += 1
                if lues >= 5:
                    break
    except OSError:
        return None
    return None


def controler(sources, objets):
    objets_presents = {n.lower() for n in lister(objets)[0]}
    trouvees, ecartees, avec_objet_base, sans_objet = 0, [], [], []
    includes, avec_objet_include = [], []
    par_ext = {e: {"sources": 0, "sans_objet": 0} for e in CORRESPONDANCE}
    autres, sous_reps = {}, []

    for rep in sources:
        fichiers, sous = lister(rep)
        sous_reps += [os.path.join(rep, s) for s in sous]
        for nom in fichiers:
            tige, ext = os.path.splitext(nom)
            ext = ext.lower()
            if ext not in CORRESPONDANCE:
                cle = ext or "(sans extension)"
                autres[cle] = autres.get(cle, 0) + 1
                continue
            trouvees += 1
            objet = (tige + CORRESPONDANCE[ext]).lower()
            if ext in EXTENSIONS_BASE and tige.lower().endswith(SUFFIXE_BASE):
                ecartees.append(os.path.join(rep, nom))
                if objet in objets_presents:
                    # La regle d'exclusion est mesuree (22 sur 22 sans objet) : une copie
                    # _base QUI a un objet la contredit, et l'exclusion ne doit pas la taire.
                    avec_objet_base.append(os.path.join(rep, nom))
                continue
            if ext == ".dhsp":
                motif = est_include(os.path.join(rep, nom), nom)
                if motif:
                    includes.append({"source": os.path.join(rep, nom), "reconnu_par": motif})
                    if objet in objets_presents:
                        # Mesure : aucun include n'a d'objet. Celui-ci la contredit : dit.
                        avec_objet_include.append(os.path.join(rep, nom))
                    continue
            par_ext[ext]["sources"] += 1
            if objet not in objets_presents:
                par_ext[ext]["sans_objet"] += 1
                sans_objet.append({"source": os.path.join(rep, nom),
                                   "objet_attendu": tige + CORRESPONDANCE[ext]})

    controlees = trouvees - len(ecartees) - len(includes)
    if controlees == 0:
        verdict = "rien a controler"
    elif sans_objet:
        verdict = "sources sans objet"
    else:
        verdict = "chaque source a son objet"
    return {
        "ok": controlees > 0 and not sans_objet,
        "verdict": verdict,
        # En TETE : ce qui a ete ecarte, et pourquoi, avant tout decompte.
        "ecartees_base": {
            "nombre": len(ecartees),
            "raison": "copie <nom>_base.dhsf / _base.dhsi : standard d'origine d'un masque "
                      "surcharge, gardee pour le re-merge, jamais compilee",
            "fichiers": ecartees,
            "dont_avec_objet": avec_objet_base,
        },
        "ecartes_includes": {
            "nombre": len(includes),
            "raison": "include : compile dans le programme qui l'inclut, jamais seul -- il n'a "
                      "pas d'objet",
            "critere": "nom <xx>pc... / <xx>tc..., ou en-tete ;>include dans les 5 premieres "
                       "lignes non vides",
            "fichiers": includes,
            "dont_avec_objet": avec_objet_include,
        },
        "sources_trouvees": trouvees,
        "sources_controlees": controlees,
        "sans_objet": sans_objet,
        "par_extension": {e: v for e, v in par_ext.items() if v["sources"]},
        "repertoires_sources": list(sources),
        "repertoire_objets": objets,
        "non_controle": {"sous_repertoires": sous_reps, "autres_fichiers": autres},
        "ne_verifie_pas": NE_VERIFIE_PAS,
    }


def resumer(r):
    """Le resume lisible, sur stderr : les ecartees d'abord, comme dans le JSON."""
    e = r["ecartees_base"]
    lignes = ["%d copie(s) _base ecartee(s) (standard d'origine d'un masque surcharge, "
              "jamais compile)." % e["nombre"]]
    if e["dont_avec_objet"]:
        lignes.append("  ATTENTION : %d de ces copies ONT un objet -- a examiner : %s"
                      % (len(e["dont_avec_objet"]), ", ".join(e["dont_avec_objet"][:5])))
    i = r["ecartes_includes"]
    lignes.append("%d include(s) ecarte(s) (compile(s) dans leur hote, jamais seul(s))."
                  % i["nombre"])
    if i["dont_avec_objet"]:
        lignes.append("  ATTENTION : %d de ces includes ONT un objet -- a examiner : %s"
                      % (len(i["dont_avec_objet"]), ", ".join(i["dont_avec_objet"][:5])))
    lignes.append("%d source(s) trouvee(s), %d controlee(s)."
                  % (r["sources_trouvees"], r["sources_controlees"]))
    if r["verdict"] == "rien a controler":
        lignes.append("RIEN N'A ETE CONTROLE : aucune source %s dans %s -- verifier le "
                      "chemin passe a --sources."
                      % ("/".join(CORRESPONDANCE), ", ".join(r["repertoires_sources"])))
    elif r["sans_objet"]:
        lignes.append("%d source(s) SANS objet (non compilee(s)) :" % len(r["sans_objet"]))
        lignes += ["  - %s  (objet attendu : %s)" % (s["source"], s["objet_attendu"])
                   for s in r["sans_objet"]]
    else:
        lignes.append("Chaque source controlee a son objet.")
    if r["non_controle"]["sous_repertoires"]:
        lignes.append("Sous-repertoires NON parcourus : %s"
                      % ", ".join(r["non_controle"]["sous_repertoires"][:5]))
    lignes.append("Non verifie : les dates, et le contenu des objets.")
    return "\n".join(lignes)


def main():
    p = argparse.ArgumentParser(
        description="Fin de migration : chaque source du repertoire des sources a-t-elle "
                    "son objet ? (liste des sources sans objet)")
    p.add_argument("--sources", action="append", required=True,
                   help="Repertoire des sources du projet (repetable)")
    p.add_argument("--objets", required=True, help="Repertoire d'objets du projet")
    args = p.parse_args()

    absents = [d for d in args.sources + [args.objets] if not os.path.isdir(d)]
    if absents:
        print("Repertoire introuvable : %s" % ", ".join(absents), file=sys.stderr)
        sys.exit(2)

    r = controler(args.sources, args.objets)
    json.dump(r, sys.stdout, indent=2, ensure_ascii=False)
    print()
    print(resumer(r), file=sys.stderr)
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
