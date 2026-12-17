#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Appelants d'une routine DIVA dans le code du workspace, code des masques compris.

A lancer avant de renommer, deplacer ou supprimer une routine `Public` : la liste dit chaque
source a corriger puis a recompiler. Le code se lit la ou il vit :

  * les modules `.dhsp`, les RecordSql `.dhsq` et les `.dhse`, en entier ;
  * dans un masque ecran `.dhsf` ou imprimante `.dhsi`, sa zone de code propre, entre `[diva]`
    et le premier `[/diva]` ; le `[diva_base]` d'une surcharge (copie du code standard) est
    rendu a part, dans `diva_base`.

Sans plafond : chaque fichier source des racines donnees est lu. Ce qui est ecarte est nomme :
une sauvegarde (nom qui ne finit pas par `.dhs<lettre>`, comme `x.dhsp.bak`) dans
`sauvegardes_ecartees`, un repertoire `_back` (sauvegardes de xwin) dans `repertoires_back`.

Une occurrence est le nom en mot entier, casse ignoree, hors commentaire (apres `;`) et hors
chaine. Elle est un appel, ou un homonyme a lire. La ligne qui declare la routine
(`Procedure`, `Function`, `proto`) va dans `declarations`. Le nom ecrit entre guillemets
(appel par le nom : `GetAdressFunction`, `Xmt_Call`...) va dans `par_le_nom` : un site a lire,
pas un appel ecrit.

Usage :
    py find_callers.py --symbol <nom> --root <rep> [--root <rep> ...] [--format json|text]

Codes de retour : 0 recherche faite (avec ou sans appelant) ; 2 usage, ou repertoire introuvable.
"""
import argparse
import json
import os
import re
import sys

EXTS = (".dhsp", ".dhsq", ".dhse", ".dhsf", ".dhsi")
MASQUES = (".dhsf", ".dhsi")
SOURCE = re.compile(r"\.dhs[a-z]$", re.IGNORECASE)
REPERTOIRE_SAUVEGARDES_XWIN = "_back"
OUVRE = re.compile(r"^\s*\[(diva|diva_base)\]\s*$", re.IGNORECASE)


def code_et_chaines(ligne):
    """(code hors commentaire et hors chaines, [chaines]) : le premier `;` hors chaine ouvre le
    commentaire ; une chaine s'ecrit entre `"` ou entre `'`."""
    code, chaines, quote, courant = [], [], None, []
    for c in ligne:
        if quote:
            if c == quote:
                chaines.append("".join(courant))
                courant, quote = [], None
                code.append('""')
            else:
                courant.append(c)
        elif c in "\"'":
            quote = c
        elif c == ";":
            break
        else:
            code.append(c)
    return "".join(code), chaines


def chercher(symbole, racines):
    nom = re.escape(symbole)
    cle = symbole.lower()
    mot = re.compile(r"\b%s\b" % nom, re.IGNORECASE)
    exact = re.compile(r"^\s*%s\s*$" % nom, re.IGNORECASE)
    declaration = re.compile(r"^\s*(?:(?:public|private|protected)\s+)?(?:procedure|function|proto)\b"
                             r"[^(]*\b%s\b" % nom, re.IGNORECASE)
    res = {"symbole": symbole, "racines": list(racines), "appels": [], "diva_base": [], "par_le_nom": [],
           "declarations": [], "sauvegardes_ecartees": [], "repertoires_back": [], "fichiers_lus": 0}
    for racine in racines:
        for rep, sous, fichiers in os.walk(racine):
            for d in sorted(sous):
                if d.lower() == REPERTOIRE_SAUVEGARDES_XWIN:
                    res["repertoires_back"].append(os.path.join(rep, d))
            sous[:] = sorted(d for d in sous if d.lower() != REPERTOIRE_SAUVEGARDES_XWIN)
            for f in sorted(fichiers):
                chemin = os.path.join(rep, f)
                if not SOURCE.search(f):
                    if ".dhs" in f.lower():
                        res["sauvegardes_ecartees"].append(chemin)
                    continue
                ext = os.path.splitext(f)[1].lower()
                if ext not in EXTS:
                    continue
                res["fichiers_lus"] += 1
                masque = ext in MASQUES
                zone = None if masque else "code"
                with open(chemin, encoding="iso-8859-1", errors="replace") as h:
                    for n, ligne in enumerate(h, 1):
                        ligne = ligne.rstrip("\r\n")
                        if masque:
                            if zone is None:
                                m = OUVRE.match(ligne)
                                if m:
                                    zone = m.group(1).lower()
                                continue
                            # [diva] comme [diva_base] se ferment par [/diva] (forme du standard).
                            if re.match(r"^\s*\[/diva(?:_base)?\]\s*$", ligne, re.IGNORECASE):
                                zone = None
                                continue
                        if cle not in ligne.lower():
                            continue
                        code, chaines = code_et_chaines(ligne)
                        site = {"fichier": chemin, "ligne": n, "zone": zone, "texte": ligne.strip()[:200]}
                        if mot.search(code):
                            if declaration.match(code):
                                res["declarations"].append(site)
                            elif zone == "diva_base":
                                res["diva_base"].append(site)
                            else:
                                res["appels"].append(site)
                        elif any(exact.match(c) for c in chaines):
                            res["par_le_nom"].append(site)
    return res


def main():
    ap = argparse.ArgumentParser(description="Appelants d'une routine DIVA : modules, RecordSql et code "
                                             "des masques ecran et imprimante, sans plafond.")
    ap.add_argument("--symbol", required=True, help="Nom de la routine (casse ignoree)")
    ap.add_argument("--root", required=True, action="append",
                    help="Racine a lire (repetable : le specifique, puis le standard)")
    ap.add_argument("--format", choices=["json", "text"], default="json")
    a = ap.parse_args()
    for r in a.root:
        if not os.path.isdir(r):
            print("Repertoire introuvable : %s" % r, file=sys.stderr)
            return 2
    res = chercher(a.symbol, a.root)
    if a.format == "json":
        json.dump(res, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0
    for cle, titre in (("appels", "Appels"), ("par_le_nom", "Nom entre guillemets (a lire)"),
                       ("diva_base", "Dans un [diva_base] (copie du standard)"),
                       ("declarations", "Declarations")):
        print("%s : %d" % (titre, len(res[cle])))
        for s in res[cle]:
            print("  %s:%d  %s" % (s["fichier"], s["ligne"], s["texte"]))
    print("%d fichier(s) lu(s) ; %d sauvegarde(s) ecartee(s) ; %d repertoire(s) _back non lu(s)"
          % (res["fichiers_lus"], len(res["sauvegardes_ecartees"]), len(res["repertoires_back"])))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
