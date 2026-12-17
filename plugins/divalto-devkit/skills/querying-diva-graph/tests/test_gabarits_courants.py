#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les sept gabarits interrogent le graphe tel qu'il est, la page dit les memes requetes, et une
ligne reelle du serveur se consolide en candidat.

Defaut ancien : six des sept gabarits interrogeaient un schema anterieur -- `Program`, `Function`,
`Procedure`, `DObj`, `DbTable`, `DbField`, la relation `DYNAMIC_CALL` --, a 0 en X.13 comme en X.12
(mesures des 2026-10-20 et 21) : toute la phase graphe de `analyzing-diva-request` rendait vide.

Les lignes ci-dessous sont celles que le serveur diva-mcp a rendues le 2026-10-21 (X.13) pour chaque
gabarit RENDU tel quel, sur l'exemple nomme -- celle de `xmt_callers_of` le 2026-11-03, quand le
gabarit a pris `callee_file` et `total_appels`. Elles sont citees, pas recalculees : le test n'a pas
acces au serveur.

Ce que la suite garde, pour chacun des sept gabarits :
  1. la page `reference/cypher-recipes.md` porte la meme requete que le gabarit ;
  2. il n'interroge que des etiquettes et des relations chargees (comptes de `get_schema`) ;
  3. aucune branche n'est ouverte : un `LIMIT` dans chaque branche d'un `UNION` ;
  4. une ligne reelle du serveur, consolidee par `query_neo4j.py`, devient un candidat.

Lancer :
    py querying-diva-graph/tests/test_gabarits_courants.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "query_neo4j.py")
GABARITS = os.path.join(SKILL, "scripts", "templates", "queries")
PAGE = os.path.join(SKILL, "reference", "cypher-recipes.md")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")

# Comptes de `get_schema` (X.13, 2026-10-21) des etiquettes et relations que les gabarits interrogent.
CHARGEES = {"Routine": 228401, "File": 10965, "DictTable": 30885, "DictChamp": 235017, "ERPModule": 14}
RELATIONS = {"CALLS": 363015, "CONTAINS": 912551, "ACCESSES_TABLE": 61785, "BELONGS_TO_MODULE": 10032,
             "HAS_FIELD": 752110}

# gabarit -> (parametre de l'exemple, une ligne rendue par le serveur, ce que la consolidation en tire)
REJEU = {
    "by_keyword": ("contremarque", {"name": "gtppctm310.dhsp", "domain": "achat-vente",
                                    "path_x12": "achat-vente/source/dav/gtppctm310.dhsp"},
                   ("programs", "gtppctm310.dhsp")),
    "by_module": ("GT_", {"name": "gtee005.dhsf", "domain": "achat-vente",
                          "path_x12": "achat-vente/source/dav/gtee005.dhsf"},
                  ("programs", "gtee005.dhsf")),
    "accesses_table": ("CLI", {"name": "a5pmapicrm.dhsp", "domain": "a5",
                               "path_x12": "a5/source/a5pmapicrm.dhsp", "dico": "gtfdd"},
                       ("accesses", "a5pmapicrm.dhsp")),
    "callers_of": ("A5_Log_Ano", {"caller_name": "A5_Fin_Abandon", "program_name": "a5pm000.dhsp",
                                  "caller_kind": "procedure", "resolution": "local"},
                   ("functions", "A5_Fin_Abandon")),
    "dynamic_callers_of": ("Sort_Liste_Ctax", {"caller_name": "Calculer_SoldeVtlTax",
                                               "program_name": "ccpmsaisecr.dhsp", "caller_kind": "function",
                                               "call_type": "function_call"},
                           ("functions", "Calculer_SoldeVtlTax")),
    "xmt_callers_of": ("Remplir_Wmtnt028", {"caller_name": "GetNextColis", "program_name": "wmttrf028.dhsp",
                                            "caller_kind": "function", "callee_file": "wmttrf028.dhsp",
                                            "xmt_function": "tnt_xmt_call", "resolution": "local",
                                            "total_appels": 2},
                       ("functions", "GetNextColis")),
    "similar_entity": ("DEPOT", {"entity_name": "T017", "nomodbc": "Table_Depot", "dico": "gtfdd",
                                 "fields": ["CeBin", "Dos", "TabNo", "Depo", "UserCr", "UserMo",
                                            "UserTrace", "CeNote", "Note", "Lib"]},
                       ("entities", "T017")),
}

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append(bool(condition))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom, ("  -- " + detail) if detail and not condition else ""))


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def requete(texte):
    """Le texte d'une requete : commentaires `//` retires, blancs ramenes a une espace."""
    return " ".join(l.strip() for l in texte.replace("\r\n", "\n").split("\n")
                    if l.strip() and not l.strip().startswith("//"))


def consolider(gabarit, parametre, ligne):
    with tempfile.TemporaryDirectory(prefix="zzqg_") as d:
        req = os.path.join(d, "request.json")
        res = os.path.join(d, "raw_results.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"type": "ticket", "keywords_techniques": []}, f)
        with open(res, "w", encoding="utf-8") as f:
            json.dump({"%s:%s" % (gabarit, parametre): [ligne]}, f)
        r = subprocess.run([sys.executable, "-B", SCRIPT, "--mode", "consolidate", "--request", req,
                            "--results", res, "--neo4j-status", "ok", "--version", "X.13"],
                           capture_output=True, env=ENV, timeout=120)
    return json.loads(r.stdout.decode("utf-8")) if r.returncode == 0 else {}


def noms(sortie, rubrique):
    if rubrique == "accesses":
        return [a["program"] for a in sortie.get("relations", {}).get("accesses", [])]
    return [x["name"] for x in sortie.get(rubrique, [])]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    page = lire(PAGE).replace("\r\n", "\n")
    for gabarit, (parametre, ligne, (rubrique, attendu)) in REJEU.items():
        texte = requete(lire(os.path.join(GABARITS, gabarit + ".cypher")))
        bloc = re.search(r"### %s\b.*?```cypher\n(.*?)```" % gabarit, page, re.S)
        cas("%s : la page porte la meme requete que le gabarit" % gabarit,
            bloc and requete(bloc.group(1)) == texte, "page et gabarit divergent")
        etiquettes = set(re.findall(r"\(\s*\w*\s*:\s*(\w+)", texte))
        relations = set(re.findall(r"\[\s*\w*\s*:\s*(\w+)", texte))
        cas("%s : n'interroge que des etiquettes et relations chargees" % gabarit,
            etiquettes and etiquettes <= set(CHARGEES) and relations <= set(RELATIONS),
            "hors schema courant : %s" % sorted((etiquettes - set(CHARGEES)) | (relations - set(RELATIONS))))
        # Un LIMIT final ne borne que la derniere branche d'un UNION : mesure du 2026-10-21, la branche
        # `File` de by_keyword rendait les 288 fichiers de `gtpp`. Chaque branche porte le sien.
        ouvertes = [b for b in re.split(r"\bUNION\b", texte) if not re.search(r"\bLIMIT\s+\d+", b)]
        cas("%s : aucune branche ouverte (LIMIT dans chaque branche)" % gabarit, not ouvertes,
            "%d branche(s) sans LIMIT" % len(ouvertes))
        sortie = consolider(gabarit, parametre, ligne)
        cas("%s : une ligne rendue par le serveur (%s) devient un candidat" % (gabarit, parametre),
            attendu in noms(sortie, rubrique), "%s = %s" % (rubrique, noms(sortie, rubrique)))
    ok = sum(RESULTATS)
    print("\n%d/%d cas" % (ok, len(RESULTATS)))
    return 0 if ok == len(RESULTATS) else 1


if __name__ == "__main__":
    sys.exit(main())
