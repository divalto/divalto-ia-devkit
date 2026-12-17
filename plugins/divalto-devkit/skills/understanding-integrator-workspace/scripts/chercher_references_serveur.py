#!/usr/bin/env python3
"""Avant de retirer une entree de `divaltoserver.cfg` : ou ce nom de serveur est-il cite ? (#1020)

Un nom de fichier reseau Harmony commence par `//<serveur>/` (doc Harmony, « Noms de fichier en
reseau Xlan ») : retirer l'entree rend orphelins tous les noms qui la citent.

Usage :
    py understanding-integrator-workspace/scripts/chercher_references_serveur.py \
        --nom <serveur> --dossier <workspace> [--dossier <DIVA_ROOT>/sys ...]

Ce que fait la recherche, et pourquoi :
  * casse ignoree : Harmony ne distingue pas les majuscules, serveur compris (doc Harmony,
    « Regles generales applicables aux noms de fichier Harmony ») ;
  * en 8 bits ET en UTF-16 : une recherche de texte ordinaire ne voit pas un fichier UTF-16,
    l'outil de recherche de Claude ecarte les fichiers binaires -- mesure, aucun des deux ne
    trouve tout ;
  * objets compiles ecartes PAR EXTENSION (`.dhop`, `.dhof`, `.dhoi`, `.dhoq`, `.dhod`) : ils
    portent le chemin de leur compilation, trace sans valeur de configuration (625 objets sur
    625 lus du standard X.13) ;
  * fichiers de donnees (`.dhfi`, `.dhfd`) GARDES et signales a part : ils peuvent contenir
    n'importe quelle donnee, un chemin vers un serveur compris.

Ne lit pas les donnees d'une base SQL, qui peuvent elles aussi citer le serveur.

Sortie JSON : {nom, dossiers, references[{fichier, nature, encodage}], fichiers_lus,
               objets_compiles_ignores, illisibles[]}
    nature   : "texte", "donnees" (`.dhfi`, `.dhfd`), ou "table" -- la table des serveurs
               elle-meme, dans le `<DIVA_ROOT>/sys` passe en `--dossier` (`divaltoserver.cfg` ;
               fconfig quand les deux `.cfg` sont la), qui porte l'entree a retirer : attendue,
               elle ne compte pas ;
    encodage : "8 bits" ou "utf-16".
    illisibles : fichiers ou dossiers que la recherche n'a pas pu lire (verrou, droits) -- un
               `.dhfi` tenu ouvert par Harmony en fait partie.
Exit : 0 = aucune reference et tout a ete lu ; 1 = references, ou fichiers non lus, a presenter
       au collaborateur ; 2 = erreur d'usage. Lecture seule : rien n'est ecrit.
"""
import argparse
import json
import os
import sys

OBJETS_COMPILES = (".dhop", ".dhof", ".dhoi", ".dhoq", ".dhod")
DONNEES = (".dhfi", ".dhfd")
BLOC = 8 * 1024 * 1024


def est_table(racine, dossier, nom):
    """La table des serveurs que lit Harmony, dans `<DIVA_ROOT>/sys` passe lui-meme en `--dossier`
    (un dossier `sys` trouve plus bas -- une sauvegarde -- n'en est pas un) : `divaltoserver.cfg`,
    et fconfig seulement quand les deux `.cfg` sont la -- Harmony ne le lit alors plus. Sans
    `.cfg`, fconfig porte aussi la table des CHEMINS, ou un `//<serveur>/` est une vraie
    reference : il compte. Une copie de la table rangee ailleurs compte aussi."""
    d = os.path.normpath(dossier)
    if d != os.path.normpath(racine) or os.path.basename(d).lower() != "sys":
        return False
    n = nom.lower()
    if n == "divaltoserver.cfg":
        return True
    return n in ("fconfig.dhfd", "fconfig.dhfi") and all(
        os.path.isfile(os.path.join(dossier, c)) for c in ("divaltopath.cfg", "divaltoserver.cfg"))


def aiguilles(nom):
    """(encodage, octets en minuscules) du nom, dans chaque encodage cherche."""
    n = nom.lower()
    res = []
    for etiquette, codec in (("8 bits", "latin-1"), ("8 bits", "utf-8"),
                             ("utf-16", "utf-16-le"), ("utf-16", "utf-16-be")):
        try:
            octets = n.encode(codec)
        except UnicodeEncodeError:
            continue
        if (etiquette, octets) not in res:
            res.append((etiquette, octets))
    return res


def chercher_fichier(chemin, cherchees):
    """Les encodages sous lesquels le nom apparait dans le fichier (casse ASCII ignoree)."""
    marge = max(len(a) for _, a in cherchees) - 1
    trouves, reste = set(), b""
    with open(chemin, "rb") as f:
        while True:
            bloc = f.read(BLOC)
            if not bloc:
                break
            fenetre = (reste + bloc).lower()
            for etiquette, a in cherchees:
                if a in fenetre:
                    trouves.add(etiquette)
            reste = (reste + bloc)[-marge:] if marge > 0 else b""
    return sorted(trouves)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Ou un nom de serveur est-il cite, avant de retirer "
                                "son entree de divaltoserver.cfg ?")
    p.add_argument("--nom", required=True, help="nom du serveur, tel qu'en <NAME> de divaltoserver.cfg")
    p.add_argument("--dossier", action="append", required=True,
                   help="dossier a parcourir (le workspace, <DIVA_ROOT>/sys...) ; repetable")
    a = p.parse_args(argv)
    if not a.nom.strip():
        p.error("--nom est vide")
    for d in a.dossier:
        if not os.path.isdir(d):
            p.error("dossier introuvable : %s" % d)

    cherchees = aiguilles(a.nom.strip())
    references, illisibles = [], []
    lus = ignores = 0
    def noter(e):  # un dossier illisible n'est pas saute en silence
        illisibles.append({"fichier": getattr(e, "filename", None) or str(e), "erreur": str(e)})

    for racine in a.dossier:
        for dossier, _sous, fichiers in os.walk(racine, onerror=noter):
            for nom in sorted(fichiers):
                chemin = os.path.join(dossier, nom)
                ext = os.path.splitext(nom)[1].lower()
                if ext in OBJETS_COMPILES:
                    ignores += 1
                    continue
                try:
                    encodages = chercher_fichier(chemin, cherchees)
                except OSError as e:
                    illisibles.append({"fichier": chemin, "erreur": str(e)})
                    continue
                lus += 1
                nature = ("table" if est_table(racine, dossier, nom)
                          else "donnees" if ext in DONNEES else "texte")
                for enc in encodages:
                    references.append({"fichier": chemin, "nature": nature, "encodage": enc})
    sortie = {"nom": a.nom.strip(), "dossiers": a.dossier, "references": references,
              "fichiers_lus": lus, "objets_compiles_ignores": ignores, "illisibles": illisibles}
    print(json.dumps(sortie, ensure_ascii=False, indent=2))
    a_presenter = [r for r in references if r["nature"] != "table"]
    return 1 if a_presenter or illisibles else 0


if __name__ == "__main__":
    sys.exit(main())
