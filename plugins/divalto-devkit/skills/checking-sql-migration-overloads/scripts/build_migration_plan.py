#!/usr/bin/env python3
"""Construit le plan de migration BDD a partir de installationSql.txt.

- Deduit la version d'origine depuis l'implicite du projet (token de pack du
  chemin standard, ex: v2019_erpX2b_sp212c -> X.2b). A CONFIRMER par l'humain.
- Parse la section "<COMMENTAIRE>Chemins de migration" (graphe oriente
  <DE>a<VERS>b), ignore les auto-boucles, et calcule par BFS le chemin
  origine -> finale.
- Collecte, pour chaque version intermediaire (destination) du chemin, la liste
  ordonnee des scripts SQL (<ORDRE>n<VERSION>v<SCRIPT>f.sql<COMMENTAIRE>cat).
  Par defaut on se limite a la BASE PRINCIPALE (sections situees avant le
  marqueur "<COMMENTAIRE>BASE DECISIONNEL").

Usage:
    py build_migration_plan.py --installation-sql PATH --to x.13 [--from X.2b]
                               [--implicite PATH] [--include-decisionnel]
                               [--out plan.json]

Sortie JSON sur stdout (et --out) :
    {origin, origin_source, origin_pack_token, final, found_path,
     path, versions_to_pass, scripts:[{version,ordre,script,comment}],
     decisionnel_scripts:[...], warnings:[...]}

Exit codes: 0 = chemin trouve, 1 = erreur utilisateur, 2 = pas de chemin.
"""

import argparse
import json
import os
import re
import sys
from collections import deque


def read_text(path):
    """Lit un fichier Divalto en CP1252 (ANSI Windows), tolerant."""
    with open(path, "r", encoding="cp1252", errors="replace") as f:
        return f.read()


def derive_origin_from_implicite(implicite_path):
    """Deduit (version, pack_token) depuis les chemins du standard de l'implicite.

    Cherche un token 'erpX<digits><suffix>' dans les chemins standard.
    Regle: minor < 10 -> 'X.<n><suffix>' ; minor >= 10 -> 'x.<n><suffix>'.
    """
    text = read_text(implicite_path)
    m = re.search(r"erp([Xx])(\d+)([A-Za-z]*)", text)
    if not m:
        return None, None
    pack_token = m.group(0)
    minor = int(m.group(2))
    suffix = m.group(3).lower()
    prefix = "x." if minor >= 10 else "X."
    version = f"{prefix}{minor}{suffix}"
    return version, pack_token


# ---- parsing installationSql.txt -------------------------------------------

PATHS_MARKER = "Chemins de migration"
DECISIONNEL_MARKER = "BASE DECISIONNEL"

RE_DE_VERS = re.compile(r"^<DE>(?P<de>.+?)<VERS>(?P<vers>.+?)\s*$")
RE_SCRIPT = re.compile(
    r"^<ORDRE>(?P<ordre>\d+)<VERSION>(?P<version>.+?)"
    r"<SCRIPT>(?P<script>.+?)<COMMENTAIRE>(?P<comment>.*?)\s*$"
)
RE_VERSION_SECTION = re.compile(r"^<COMMENTAIRE>Version\s+(?P<version>\S+)")


def split_sections(text):
    """Decoupe le fichier en (titre_commentaire, [lignes]) par <COMMENTAIRE>."""
    sections = []
    current_title = None
    current_lines = []
    for line in text.splitlines():
        if line.startswith("<COMMENTAIRE>"):
            if current_title is not None:
                sections.append((current_title, current_lines))
            current_title = line[len("<COMMENTAIRE>"):]
            current_lines = []
        else:
            current_lines.append(line)
    if current_title is not None:
        sections.append((current_title, current_lines))
    return sections


def parse_graph(sections):
    """Construit le graphe {de: set(vers)} depuis la section des chemins."""
    graph = {}
    for title, lines in sections:
        if title.strip() != PATHS_MARKER:
            continue
        for line in lines:
            m = RE_DE_VERS.match(line)
            if not m:
                continue
            de = m.group("de").strip()
            vers = m.group("vers").strip()
            if de == vers:
                continue  # auto-boucle ignoree
            graph.setdefault(de, set()).add(vers)
    return graph


def bfs_path(graph, origin, final):
    """Plus court chemin origine -> finale (liste de versions, origine incluse)."""
    if origin == final:
        return [origin]
    seen = {origin}
    queue = deque([[origin]])
    while queue:
        path = queue.popleft()
        last = path[-1]
        for nxt in sorted(graph.get(last, ())):
            if nxt in seen:
                continue
            new_path = path + [nxt]
            if nxt == final:
                return new_path
            seen.add(nxt)
            queue.append(new_path)
    return None


def version_token_matches(section_version, target):
    """Compare le token de version d'une section au token cible (insensible casse)."""
    return section_version.strip().lower() == target.strip().lower()


def collect_scripts(sections, versions, include_decisionnel):
    """Collecte les scripts des sections 'Version <v>' pour v dans `versions`.

    Retourne (scripts_principaux, scripts_decisionnel). On bascule en zone
    decisionnel des qu'on croise le marqueur BASE DECISIONNEL.
    """
    wanted = {v.lower() for v in versions}
    principal, decisionnel = [], []
    in_decisionnel = False
    for title, lines in sections:
        t = title.strip()
        if t == DECISIONNEL_MARKER:
            in_decisionnel = True
            continue
        m = RE_VERSION_SECTION.match("<COMMENTAIRE>" + title)
        if not m:
            continue
        sec_version = m.group("version")
        if sec_version.lower() not in wanted:
            continue
        bucket = decisionnel if in_decisionnel else principal
        for line in lines:
            ms = RE_SCRIPT.match(line)
            if not ms:
                continue
            bucket.append({
                "version": ms.group("version").strip(),
                "ordre": int(ms.group("ordre")),
                "script": ms.group("script").strip(),
                "comment": ms.group("comment").strip(),
            })
    # La graphie des versions melange majuscules et minuscules (X.9, x.10) : on ordonne sur la
    # forme minuscule, comme le filtre de sections ci-dessus.
    rang = {v.lower(): i for i, v in enumerate(versions)}
    principal.sort(key=lambda s: (rang.get(s["version"].lower(), 999), s["ordre"]))
    return principal, decisionnel


def canonical_version(graph, version):
    """Graphie de `version` telle qu'ecrite dans le graphe (X.13 -> x.13), sinon inchangee."""
    for v in set(graph) | {w for vs in graph.values() for w in vs}:
        if v.lower() == version.lower():
            return v
    return version


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Plan de migration BDD Divalto")
    parser.add_argument("--installation-sql", required=True,
                        help="Chemin de erpdivalto/installationSql.txt")
    parser.add_argument("--to", required=True, help="Version finale (ex: x.13)")
    parser.add_argument("--from", dest="from_version", default=None,
                        help="Version d'origine (ex: X.2b). Sinon deduite de --implicite")
    parser.add_argument("--implicite", default=None,
                        help="Chemin de l'implicite projet (implicites*.txt)")
    parser.add_argument("--include-decisionnel", action="store_true",
                        help="Inclure aussi les scripts de la BASE DECISIONNEL")
    parser.add_argument("--out", default=None, help="Ecrire le JSON dans ce fichier")
    args = parser.parse_args()

    warnings = []

    origin = args.from_version
    origin_source = "argument"
    pack_token = None
    if not origin:
        if not args.implicite:
            print("Erreur : fournir --from OU --implicite", file=sys.stderr)
            sys.exit(1)
        origin, pack_token = derive_origin_from_implicite(args.implicite)
        origin_source = "implicite"
        if not origin:
            print("Erreur : version d'origine introuvable dans l'implicite "
                  "(aucun token erpX<n> dans ses chemins)", file=sys.stderr)
            sys.exit(1)
        warnings.append(
            f"Version d'origine '{origin}' DEDUITE du token '{pack_token}'. "
            "A CONFIRMER avant de continuer (conversion fragile)."
        )

    final = args.to.strip()

    try:
        text = read_text(args.installation_sql)
    except OSError as e:
        print(f"Erreur lecture installationSql : {e}", file=sys.stderr)
        sys.exit(1)

    sections = split_sections(text)
    graph = parse_graph(sections)
    # Les versions se comparent sans tenir compte de la casse : `--to X.13` doit trouver `x.13`.
    origin = canonical_version(graph, origin)
    final = canonical_version(graph, final)

    if origin not in graph and not any(origin in v for v in graph.values()):
        warnings.append(f"Version d'origine '{origin}' absente du graphe de migration.")
    path = bfs_path(graph, origin, final)

    result = {
        "origin": origin,
        "origin_source": origin_source,
        "origin_pack_token": pack_token,
        "final": final,
        "found_path": path is not None,
        "path": path or [],
        "versions_to_pass": (path[1:] if path else []),
        "scripts": [],
        "decisionnel_scripts": [],
        "warnings": warnings,
    }

    if path is None:
        result["warnings"].append(
            f"Aucun chemin de migration trouve de '{origin}' vers '{final}'."
        )
        _emit(result, args.out)
        sys.exit(2)

    versions_to_pass = path[1:]
    principal, decisionnel = collect_scripts(sections, versions_to_pass,
                                             args.include_decisionnel)
    result["scripts"] = principal
    result["decisionnel_scripts"] = decisionnel
    if decisionnel and not args.include_decisionnel:
        result["warnings"].append(
            f"{len(decisionnel)} script(s) BASE DECISIONNEL ignore(s) "
            "(relancer avec --include-decisionnel pour les inclure)."
        )

    _emit(result, args.out)
    sys.exit(0)


def _emit(result, out):
    payload = json.dumps(result, indent=2, ensure_ascii=False)
    if out:
        parent = os.path.dirname(os.path.abspath(out))
        os.makedirs(parent, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(payload + "\n")
    print(payload)


if __name__ == "__main__":
    main()
