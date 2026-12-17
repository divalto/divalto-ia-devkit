"""
query_neo4j.py -- Produit des requetes Cypher parametrees (mode generate) ou consolide
les resultats bruts du MCP diva-mcp (mode consolidate).

N'invoque jamais le MCP directement : c'est la responsabilite de l'orchestrateur LLM
(principe "scripts pour determinisme, LLM pour appels MCP").

Le graphe diva-mcp est servi PAR VERSION (X.7 a X.13) : on interroge celui de la version du
projet, confirmee par l'utilisateur, et `--version` la nomme dans la sortie (`version_graphe`,
disclaimers). Les resultats restent advisory jusqu'a verification par searching-erp-sources.
Les champs `source: "diva-mcp-x12"` / `status: "X.12"` sont des CODES historiques du statut
« vu dans le graphe », quelle que soit la version interrogee -- pas une version.

Couche "query" du pipeline d'analyse pre-action (parse / query / verify).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

TEMPLATES_DIR = Path(__file__).parent / "templates" / "queries"

# --- Chargement des templates --------------------------------------------


def load_template(name: str) -> str:
    path = TEMPLATES_DIR / f"{name}.cypher"
    if not path.exists():
        raise FileNotFoundError(f"Template Cypher introuvable : {path}")
    return path.read_text(encoding="utf-8")


def render_template(name: str, **params) -> str:
    """Remplace $var par les valeurs fournies. Echappement simple des quotes."""
    tpl = load_template(name)
    for key, value in params.items():
        safe = str(value).replace("'", "\\'") if isinstance(value, str) else value
        tpl = tpl.replace(f"${key}", str(safe))
    return tpl


# --- Mode generate -------------------------------------------------------


def _is_upper_table_name(token: str) -> bool:
    return token.isupper() and len(token) >= 3 and token.isalpha()


def _is_pascal_case(token: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][a-z]+(?:[A-Z][a-z]+)+", token))


def _ressemble_a_une_routine(token: str) -> bool:
    """`MenuBoutonNote`, mais aussi `Piece_Imprimer` / `Ent_Creation_Init` : la plupart des
    routines DIVA ont des soulignes, et le seul PascalCase ne les reconnaissait jamais."""
    return _is_pascal_case(token) or bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+", token))


def generate_queries(request: dict) -> list[dict]:
    """Selectionne les templates pertinents et produit les requetes Cypher."""
    queries: list[dict] = []

    # 1. by_keyword : un appel par keyword technique (max 5 pour borner le volume)
    for kw in request.get("keywords_techniques", [])[:5]:
        queries.append({
            "template": "by_keyword",
            "parameter": kw,
            "cypher": render_template("by_keyword", keyword=kw),
        })

    # 2. by_module : si domaine_pressenti identifie
    domaine = request.get("domaine_pressenti")
    if domaine:
        queries.append({
            "template": "by_module",
            "parameter": domaine,
            "cypher": render_template("by_module", module_prefix=domaine),
        })

    # 3. accesses_table : pour chaque nom en MAJUSCULE dans donnees (likely table name)
    for d in request.get("donnees", []):
        if _is_upper_table_name(d):
            queries.append({
                "template": "accesses_table",
                "parameter": d,
                "cypher": render_template("accesses_table", table_name=d),
            })

    # 4. callers_of + dynamic_callers_of + xmt_callers_of : pour chaque nom de routine
    #    dans keywords_techniques. Les trois modes de la relation CALLS (static, dynamic, xmt)
    #    couvrent les invocations statiques, dynamiques et transactionnelles.
    for kw in request.get("keywords_techniques", [])[:3]:
        if _ressemble_a_une_routine(kw):
            for tpl in ("callers_of", "dynamic_callers_of", "xmt_callers_of"):
                queries.append({
                    "template": tpl,
                    "parameter": kw,
                    "cypher": render_template(tpl, function_name=kw),
                })

    # 5. similar_entity : pour chaque PascalCase dans donnees (likely entity/table name)
    for d in request.get("donnees", [])[:3]:
        if _is_pascal_case(d) or _is_upper_table_name(d):
            queries.append({
                "template": "similar_entity",
                "parameter": d,
                "cypher": render_template("similar_entity", entity_pattern=d),
            })

    return queries


# --- Mode consolidate ----------------------------------------------------


def _base_disclaimers(version: str | None = None) -> list[str]:
    return [
        (f"Graphe diva-mcp du standard {version} (advisory)" if version else
         "Graphe diva-mcp (advisory) -- version interrogee non dite"),
        "Toute recommandation d'action doit etre verifiee par searching-erp-sources",
    ]


def consolidate(results_by_key: dict, neo4j_status: str = "ok", version: str | None = None) -> dict:
    """Fusionne les resultats bruts en candidates_x12.json.

    results_by_key : cles de forme `<template>:<parameter>`, valeurs = liste de rows Neo4j, ou
    la reponse d'erreur du MCP rangee telle quelle (`{"error": ...}`) pour une requete en echec.

    Une panne PARTIELLE garde ce qui a repondu : le statut passe de lui-meme a `partial` (une
    partie a repondu) ou `unavailable` (aucune). Seul `unavailable` vide les candidats -- avant,
    tout statut autre que `ok` les jetait, y compris ce qui avait repondu.
    """
    candidates = {
        "neo4j_status": neo4j_status,
        "version_graphe": version,
        "disclaimers": _base_disclaimers(version),
        "programs": [],
        "functions": [],
        "tables": [],
        "entities": [],
        "relations": {"callers_of": [], "accesses": []},
        "query_trace": [],
    }

    if neo4j_status == "unavailable":
        # Aucun graphe n'a ete interroge : ne pas en nommer la version.
        candidates["disclaimers"][0] = "Graphe diva-mcp non interroge (indisponible)"
        candidates["version_graphe"] = None
        candidates["disclaimers"].append(
            f"Neo4j status = {neo4j_status}. La phase de verification dans le code du workspace devient "
            "source principale (searching-erp-sources en mode direct).")
        return candidates

    # Index pour deduplication / scoring
    programs: dict[str, dict] = {}
    functions: dict[str, dict] = {}
    tables: dict[str, dict] = {}
    entities: dict[str, dict] = {}
    callers: list[dict] = []
    accesses: list[dict] = []
    en_echec: list[str] = []
    coupees: list[str] = []

    for key, rows in results_by_key.items():
        template, _, parameter = key.partition(":")
        tronquee = None
        if isinstance(rows, dict) and isinstance(rows.get("rows"), list):
            # Reponse tronquee de query_cypher (au-dela de 1 000 lignes) : `{rows, row_count,
            # _truncated}`. Ce n'est pas un echec : on garde les lignes rendues, et la trace le dit.
            tronquee = rows.get("row_count")
            rows = rows["rows"]
        if not isinstance(rows, list):
            # Requete en echec : sa reponse d'erreur, pas un resultat vide. Avant, elle faisait
            # planter la consolidation (`.get` sur une chaine) ; notee `[]`, elle passait pour
            # « rien trouve » et laissait le statut a `ok`.
            message = rows.get("error", rows) if isinstance(rows, dict) else rows
            candidates["query_trace"].append({
                "template": template, "parameter": parameter, "row_count": None,
                "error": str(message)[:300],
            })
            en_echec.append(key)
            continue
        candidates["query_trace"].append({
            "template": template, "parameter": parameter, "row_count": len(rows)
        })
        if tronquee is not None:
            candidates["query_trace"][-1]["tronquee_sur"] = tronquee
        # Une recette qui rend son total (`total_appels`, xmt_callers_of) dit si son LIMIT l'a coupee :
        # avant, 25 lignes sur 48 passaient pour la liste entiere, sans rien qui le signale.
        totaux = [r.get("total_appels") for r in rows if isinstance(r, dict)]
        total = max((t for t in totaux if isinstance(t, int)), default=None)
        if total is not None and total > len(rows):
            candidates["query_trace"][-1]["coupee_sur"] = total
            coupees.append(f"{key} : {len(rows)} ligne(s) sur {total} appel(s)")

        for row in rows:
            # Convention : les rows Neo4j exposent des proprietes selon la requete.
            # On tente plusieurs noms de champ communs pour chaque categorie.
            name = row.get("name") or row.get("program_name") or row.get("p_name")
            domain = row.get("domain") or row.get("module") or row.get("m_name")

            if template in ("by_keyword", "by_module") and name:
                if name not in programs:
                    programs[name] = {
                        "name": name, "domain": domain, "score": 0,
                        "source": "diva-mcp-x12", "status": "X.12",
                    }
                programs[name]["score"] += 1

            if template in ("callers_of", "dynamic_callers_of", "xmt_callers_of"):
                # Tolerant aux variations de cle : caller_name / caller_function / caller / c_name
                caller = (row.get("caller_name") or row.get("caller_function")
                          or row.get("caller") or row.get("c_name"))
                callee = (row.get("callee_name") or row.get("callee_function")
                          or row.get("callee") or parameter)
                caller_prog = (row.get("program_name") or row.get("caller_program")
                               or row.get("p_name"))
                call_kind = {
                    "callers_of": "static",
                    "dynamic_callers_of": "dynamic",
                    "xmt_callers_of": "xmt",
                }[template]
                if caller:
                    if caller not in functions:
                        functions[caller] = {
                            "name": caller, "program": caller_prog,
                            "score": 0, "source": "diva-mcp-x12", "status": "X.12",
                        }
                    functions[caller]["score"] += 1
                    # Aussi ajouter le callee comme function candidate (c'est souvent
                    # le plus pertinent -- ex : select_sumpcentsituation pour un controle
                    # de somme, devis_travaux_controle_existence_situation pour un controle
                    # d'existence).
                    if callee and callee not in functions:
                        functions[callee] = {
                            "name": callee, "program": None,
                            "score": 0, "source": "diva-mcp-x12-callee", "status": "X.12",
                        }
                    if callee in functions:
                        functions[callee]["score"] += 1
                    entry = {
                        "caller": caller, "callee": callee,
                        "caller_program": caller_prog, "status": "X.12",
                        "call_kind": call_kind,
                    }
                    if call_kind == "xmt" and row.get("xmt_function"):
                        entry["xmt_function"] = row.get("xmt_function")
                    if row.get("callee_file"):
                        # la declaration a laquelle le graphe rattache l'appel : un meme nom peut etre
                        # declare par plusieurs fichiers, et le graphe ne departage pas
                        entry["callee_file"] = row.get("callee_file")
                    callers.append(entry)

            if template == "accesses_table":
                table = parameter
                if table not in tables:
                    tables[table] = {
                        "name": table, "accessed_by_count": 0,
                        "source": "diva-mcp-x12", "status": "X.12",
                    }
                tables[table]["accessed_by_count"] += 1
                if name:
                    accesses.append({"program": name, "table": table, "status": "X.12"})

            if template == "similar_entity":
                ename = row.get("entity_name") or parameter
                if ename not in entities:
                    entities[ename] = {
                        "name": ename,
                        "similar_fields": row.get("fields", []),
                        "source": "diva-mcp-x12", "status": "X.12",
                    }

    candidates["programs"] = sorted(programs.values(), key=lambda p: -p["score"])[:25]
    candidates["functions"] = sorted(functions.values(), key=lambda f: -f["score"])[:25]
    candidates["tables"] = list(tables.values())
    candidates["entities"] = list(entities.values())
    candidates["relations"]["callers_of"] = callers[:50]
    candidates["relations"]["accesses"] = accesses[:50]
    # La consolidation borne elle aussi ses listes : une coupe se dit, sinon une relance a
    # `LIMIT = total_appels` perdrait ici, en silence, l'appelant qu'elle venait de rendre.
    bornes = [("programs", len(programs), 25), ("functions", len(functions), 25),
              ("relations.callers_of", len(callers), 50), ("relations.accesses", len(accesses), 50)]
    coupes = ["%s : %d garde(s) sur %d" % (nom, borne, n) for nom, n, borne in bornes if n > borne]
    if coupes:
        candidates["disclaimers"].append(
            "Liste(s) bornee(s) par la consolidation -- " + " ; ".join(coupes)
            + ". Les lignes ecartees sont dans les resultats bruts (raw_results.json).")

    if coupees:
        candidates["disclaimers"].append(
            "Liste d'appelants coupee par le LIMIT de la recette -- " + " ; ".join(coupees)
            + ". Relancer la requete avec un LIMIT egal au total (querying-diva-graph, "
            "reference/cypher-recipes.md, xmt_callers_of).")
    if en_echec:
        candidates["neo4j_status"] = "unavailable" if len(en_echec) == len(results_by_key) else "partial"
    if en_echec and candidates["neo4j_status"] == "unavailable":
        # Meme sortie qu'un `unavailable` declare : aucun graphe n'a reellement repondu.
        candidates["disclaimers"][0] = "Graphe diva-mcp interroge sans reponse (toutes les requetes en echec)"
        candidates["version_graphe"] = None
    if candidates["neo4j_status"] == "unavailable":
        candidates["disclaimers"].append(
            f"Neo4j status = unavailable : {len(en_echec)} requete(s) en echec sur {len(results_by_key)}. "
            "La phase de verification dans le code du workspace devient source principale "
            "(searching-erp-sources en mode direct).")
    elif candidates["neo4j_status"] != "ok":
        combien = (f"{len(en_echec)} requete(s) en echec sur {len(results_by_key)}" if en_echec
                   else "panne partielle declaree par l'orchestrateur")
        candidates["disclaimers"].append(
            f"Neo4j status = {candidates['neo4j_status']} : {combien}. Les candidats ne couvrent que les "
            "requetes qui ont repondu ; la verification dans le code du workspace couvre le reste "
            "(searching-erp-sources, recherche elargie comme en mode direct).")

    return candidates


# --- CLI -----------------------------------------------------------------


def _cli() -> int:
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(
        description="Generate Cypher queries or consolidate Neo4j results (diva-mcp).")
    ap.add_argument("--mode", required=True, choices=["generate", "consolidate"])
    ap.add_argument("--request", required=True, help="Chemin request.json (parsing-diva-request).")
    ap.add_argument("--results", help="Chemin raw_results.json (mode consolidate).")
    ap.add_argument("--neo4j-status", default="ok",
                    choices=["ok", "unavailable", "partial"],
                    help="Etat du MCP diva-mcp (mode consolidate).")
    ap.add_argument("--version", default=None,
                    help="Version du graphe interroge (celle du projet, confirmee par l'utilisateur) :"
                         " nommee dans la sortie. Sans elle, la sortie dit qu'elle n'est pas dite.")
    args = ap.parse_args()

    if args.version is not None and not re.fullmatch(r"X\.(?:[7-9]|1[0-3])", args.version):
        print(f"--version {args.version} : le graphe est servi de X.7 a X.13 (forme X.NN).", file=sys.stderr)
        return 2

    request_path = Path(args.request)
    if not request_path.exists():
        print(f"Fichier request introuvable : {request_path}", file=sys.stderr)
        return 2
    request = json.loads(request_path.read_text(encoding="utf-8"))

    if args.mode == "generate":
        queries = generate_queries(request)
        out = {
            "neo4j_status": "pending",
            "queries": queries,
            "version_graphe": args.version,
            "disclaimers": _base_disclaimers(args.version),
        }
        json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0

    # consolidate
    if args.neo4j_status == "unavailable":
        results: dict = {}
    else:
        if not args.results:
            print("--results requis pour --mode consolidate (sauf si --neo4j-status unavailable)",
                  file=sys.stderr)
            return 2
        results = json.loads(Path(args.results).read_text(encoding="utf-8"))

    out = consolidate(results, neo4j_status=args.neo4j_status, version=args.version)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
