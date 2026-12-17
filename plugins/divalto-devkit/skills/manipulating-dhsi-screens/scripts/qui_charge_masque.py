#!/usr/bin/env python3
"""Quels sous-projets declarent un masque d'impression, quels objets portent son nom -- lecture seule.

Usage :
    py qui_charge_masque.py <masque> --sources <rep> [--sources <rep> ...] [--objets <rep> ...]

<masque> : nom du masque, avec ou sans extension (`rciibord236`, `rciibord236.dhsi`).

Ce que le script cherche (chaque repertoire est lu a plat, sans ses sous-repertoires) :
- dans --sources : les sous-projets `.dhps` qui declarent le masque (`fic="<masque>.dhsi"`),
  et les sources `.dhsp` / `.dhsf` / `.dhsi` qui ecrivent son nom compile `<masque>.dhoi` ;
- dans --objets : les objets compiles `.dhop` qui portent `<masque>.dhoi` en litteral ;
- et, comme INDICE seulement, les litteraux d'un masque du meme prefixe suivi de chiffres
  (`<prefixe><chiffres>.dhoi`) : un programme qui construit le numero a l'execution ne garde
  souvent qu'un nom par defaut en litteral.

Ce que le script ne conclut JAMAIS : qu'un masque est inutilise. Au standard X.13 (pack 223a),
52 masques d'impression sur 811 seulement sont nommes en litteral dans un objet compile : le
nom est le plus souvent construit a l'execution. Le programme effectivement lance se lit dans le
menu du client.

Le nombre de fichiers lus est toujours rendu (`lus`) et redit sur la sortie d'erreur : un
repertoire qui existe mais n'est pas le bon rend sinon la meme reponse qu'une vraie absence.

Sortie : JSON sur stdout. Codes de retour : 0 recherche faite (meme sans resultat) ; 2 pas de
recherche (repertoire introuvable, arguments) ; 3 rien lu (aucun .dhps, aucun source, aucun
.dhop dans les repertoires donnes) ; 4 un masque d'impression .dhsi lu n'est pas en ISO-8859-1 +
CRLF (liste `masques_mal_encodes`, a reparer avec le skill writing-diva-files ; la recherche est
rendue quand meme).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dhsi_parser import defauts_encodage  # noqa: E402

SOURCES_TEXTE = (".dhsp", ".dhsf", ".dhsi")


def normaliser(nom):
    base = os.path.basename(nom.strip())
    for ext in (".dhsi", ".dhoi"):
        if base.lower().endswith(ext):
            base = base[:-len(ext)]
    return base


def lister(rep, extensions):
    for n in sorted(os.listdir(rep)):
        p = os.path.join(rep, n)
        if n.lower().endswith(extensions) and os.path.isfile(p):
            yield n, p


def chercher(masque, sources, objets):
    nom = normaliser(masque)
    exact_txt = re.compile(r"(?<![A-Za-z0-9_])%s\.dhoi" % re.escape(nom), re.I)
    decl = re.compile(r'^\s*fic\s*=\s*"%s\.dhsi"' % re.escape(nom), re.I)
    m = re.match(r"^(.*?[A-Za-z_])(\d+)$", nom)
    prefixe = m.group(1) if m else None
    famille = (re.compile(rb"(?<![A-Za-z0-9_])" + re.escape(prefixe.encode("latin-1"))
                          + rb"\d+\.dhoi", re.I) if prefixe else None)
    exact_oct = re.compile(rb"(?<![A-Za-z0-9_])" + re.escape(nom.encode("latin-1"))
                           + rb"\.dhoi", re.I)
    r = {"masque": nom, "declare_par": [], "litteraux_sources": [], "litteraux_objets": [],
         "meme_prefixe": [], "lus": {"dhps": 0, "sources": 0, "dhop": 0},
         "masques_mal_encodes": []}
    for rep in sources:
        for n, p in lister(rep, (".dhps",)):
            r["lus"]["dhps"] += 1
            with open(p, "rb") as f:
                for i, l in enumerate(f.read().decode("latin-1").split("\n"), 1):
                    if decl.match(l):
                        r["declare_par"].append({"sous_projet": n, "repertoire": rep,
                                                 "ligne": i})
        for n, p in lister(rep, SOURCES_TEXTE):
            r["lus"]["sources"] += 1
            with open(p, "rb") as f:
                octets = f.read()
            if n.lower().endswith(".dhsi"):
                defauts = defauts_encodage(octets)
                if defauts:
                    r["masques_mal_encodes"].append({"fichier": n, "repertoire": rep,
                                                     "defauts": defauts})
            for i, l in enumerate(octets.decode("latin-1").split("\n"), 1):
                if exact_txt.search(l):
                    r["litteraux_sources"].append({"fichier": n, "repertoire": rep,
                                                   "ligne": i, "texte": l.strip()[:160]})
    for rep in objets:
        for n, p in lister(rep, (".dhop",)):
            r["lus"]["dhop"] += 1
            with open(p, "rb") as f:
                octets = f.read()
            if exact_oct.search(octets):
                r["litteraux_objets"].append({"objet": n, "repertoire": rep})
            elif famille:
                vus = sorted({x.decode("latin-1") for x in famille.findall(octets)})
                if vus:
                    r["meme_prefixe"].append({"objet": n, "repertoire": rep,
                                              "litteraux": vus})
    if r["lus"]["dhps"] == 0:
        r["attention"] = ("aucun .dhps lu dans les repertoires --sources : la declaration par un "
                          "sous-projet n'a pas ete cherchee (passer aussi le repertoire des "
                          ".dhps du workspace, par exemple projets)")
    if objets and r["lus"]["dhop"] == 0:
        aucun_dhop = ("aucun .dhop lu dans les repertoires --objets : les litteraux compiles n'ont "
                      "pas ete cherches")
        r["attention"] = r["attention"] + " ; " + aucun_dhop if "attention" in r else aucun_dhop
    trouve =r["declare_par"] or r["litteraux_sources"] or r["litteraux_objets"]
    r["conclusion"] = (
        ("Trouve : voir declare_par / litteraux_*. " if trouve else
         "Aucune declaration ni aucun litteral trouves. ")
        + "Cela ne prouve pas que le masque est inutilise : son nom peut etre construit a "
          "l'execution (au standard X.13, 52 masques d'impression sur 811 seulement sont nommes "
          "en litteral dans un objet compile). meme_prefixe est un indice, pas une preuve. Le "
          "programme lance se lit dans le menu du client.")
    return r


def main():
    p = argparse.ArgumentParser(
        description="Sous-projets et objets qui designent un masque d'impression (lecture seule).")
    p.add_argument("masque", help="Nom du masque, ex. rciibord236 ou rciibord236.dhsi")
    p.add_argument("--sources", action="append", default=[], required=True,
                   help="Repertoire de sources ou de projets (.dhps, .dhsp, .dhsf, .dhsi), lu a "
                        "plat ; repetable -- passer aussi le repertoire des .dhps du workspace")
    p.add_argument("--objets", action="append", default=[],
                   help="Repertoire d'objets compiles (.dhop) ; repetable")
    a = p.parse_args()
    for rep in a.sources + a.objets:
        if not os.path.isdir(rep):
            print(json.dumps({"error": "repertoire introuvable : %s" % rep}))
            return 2
    r = chercher(a.masque, a.sources, a.objets)
    lus = r["lus"]
    if lus["dhps"] + lus["sources"] + lus["dhop"] == 0:
        r["error"] = ("rien lu : aucun .dhps, aucun source (.dhsp .dhsf .dhsi), aucun .dhop dans "
                      "les repertoires donnes -- verifier les repertoires ; aucune conclusion")
    print(json.dumps(r, indent=1))
    sys.stderr.write("lus : %d .dhps, %d sources, %d .dhop\n" % (
        lus["dhps"], lus["sources"], lus["dhop"]))
    if "attention" in r:
        sys.stderr.write("attention : %s\n" % r["attention"])
    if "error" in r:
        sys.stderr.write("%s\n" % r["error"])
        return 3
    if r["masques_mal_encodes"]:
        sys.stderr.write("%d masque(s) .dhsi lu(s) hors ISO-8859-1 + CRLF (%s) : les reparer avec "
                         "le skill writing-diva-files\n" % (
                             len(r["masques_mal_encodes"]),
                             ", ".join(m["fichier"] for m in r["masques_mal_encodes"][:5])))
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
