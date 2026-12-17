"""
verify_x13.py -- Verifie les candidats du graphe dans les sources SUR DISQUE et
produit evidence_x13.json.

Source de verite : le filesystem ERP (`--erp-root`). Toute info du graphe passe en
[CONFIRME], [DISPARU] ou est completee par [NOUVEAU].

**Les statuts ne portent PAS de numero de version, et c'est delibere.** Le script est
generique : il lit la racine qu'on lui donne, sans aucun moyen de savoir quelle version
d'ERP elle contient. Il annoncait pourtant "X.13" en dur, alors qu'un partenaire peut
parfaitement travailler contre une autre version -- le checkpoint CP1 du skill
`analyzing-diva-request` le dit lui-meme : « le defaut X.13 n'est PAS forcement la
cible (un projet peut compiler contre X.12) ». La version reellement lue est desormais
rapportee dans `scope` (`version_verifiee`, alimentee par `--version`), jamais dans le
statut.

Ne PAS remettre la version dans le statut : le consommateur aval (`build_facts.py`)
teste "X.12" AVANT "CONFIRME" dans sa normalisation, donc un statut "CONFIRME X.12"
serait retrograde en simple piste advisory "X.12" -- la confirmation sur disque serait
PERDUE. Verifie par execution.

**Le perimetre est le specifique ET le standard, lus comme un tout** (#732, #899) :
`--spec-root` (repetable) puis `--erp-root` (repetable), dans l'ordre de l'implicite. Chaque
trouvaille porte `origine` (`specifique` / `standard`) ; `scope.racines` les liste.

Bornes : --max-matches, --max-files, --timeout pour gerer la volumetrie (pack X.13 p223a :
8 075 sources `.dhs*`, dont 8 040 a la racine).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# Vendored
sys.path.insert(0, str(Path(__file__).parent))
from _structural_parser import (  # noqa: E402
    parse_blocks, find_enclosing_block, extract_snippet, read_diva_file,
)

# --- Mapping prefix module -> sous-repertoires ERP ----------------------

# Cette table EST la reference du mapping prefixe -> sous-repertoires ERP. Ces sous-repertoires
# sont ceux des chemins du graphe `diva-mcp` (`achat-vente/source/dav/gttmaction.dhsp`) -- sauf pour
# `PV_`, que le graphe range sous `point de vente/point de vente 1.0/source` --, pas ceux du
# pack des sources livre : mesure sur le pack X.13 p223a, il est a plat (8 040 de ses 8 075 sources a
# la racine, 35 dans `ExtraitErp`, aucun sous-repertoire `source`), et le cadrage y retombe sur toute
# la racine.
MODULE_DIRS = {
    "GT_": ["Achat-Vente/source/Dav", "Achat-Vente/source"],
    "RT_": ["Achat-Vente/source/Retail"],
    "GG_": ["Achat-Vente/source/Prod", "Achat-Vente/source/Atelier"],
    "CC_": ["Comptabilite/source", "Comptabilit\u00e9/source"],
    "RC_": ["Reglement/source", "R\u00e8glement/source"],
    "PP_": ["Paie/source"],
    "GA_": ["Affaires/source"],
    "CO_": ["Controle/source", "Contr\u00f4le/source"],
    "GM_": ["Gestion Ressources Materiels/source", "Gestion Ressources Mat\u00e9riels/source"],
    "PV_": ["Point de vente/source"],
    "QU_": ["Qualite/source", "Qualit\u00e9/source"],
    "GR_": ["Relation-Tiers/source"],
    "DO_": ["Documentation/source"],
    "SP_": ["Processus/source"],
    "MO_": ["Mobilite/source", "Mobilit\u00e9/source"],
    "A5": ["A5/source"],
}

# Mapping NOM DE DOMAINE COMPLET -> sous-repertoires ERP. Utilise en mode "auto"
# quand les candidats Neo4j remontent plusieurs domaines (ex: mix Relation-Tiers + Achat-Vente).
# Les variantes accentuees / non-accentuees pointent vers les 2 formes du repertoire
# (l'existence est verifiee a l'execution par .exists()).
DOMAIN_NAME_DIRS = {
    "Achat-Vente": ["Achat-Vente/source/Dav", "Achat-Vente/source",
                    "Achat-Vente/source/Retail", "Achat-Vente/source/Prod",
                    "Achat-Vente/source/Atelier", "Achat-Vente/source/Wms"],
    "Relation-Tiers": ["Relation-Tiers/source"],
    "Comptabilite": ["Comptabilite/source", "Comptabilit\u00e9/source"],
    "Comptabilit\u00e9": ["Comptabilite/source", "Comptabilit\u00e9/source"],
    "Reglement": ["Reglement/source", "R\u00e8glement/source"],
    "R\u00e8glement": ["Reglement/source", "R\u00e8glement/source"],
    "Paie": ["Paie/source"],
    "Affaires": ["Affaires/source"],
    "Controle": ["Controle/source", "Contr\u00f4le/source"],
    "Contr\u00f4le": ["Controle/source", "Contr\u00f4le/source"],
    "Qualite": ["Qualite/source", "Qualit\u00e9/source"],
    "Qualit\u00e9": ["Qualite/source", "Qualit\u00e9/source"],
    "Mobilite": ["Mobilite/source", "Mobilit\u00e9/source"],
    "Mobilit\u00e9": ["Mobilite/source", "Mobilit\u00e9/source"],
    "A5": ["A5/source"],
    "Documentation": ["Documentation/source"],
    "Processus": ["Processus/source"],
    "Point de vente": ["Point de vente/source"],
    "Gestion Ressources Materiels": ["Gestion Ressources Materiels/source",
                                      "Gestion Ressources Mat\u00e9riels/source"],
    "Gestion Ressources Mat\u00e9riels": ["Gestion Ressources Materiels/source",
                                           "Gestion Ressources Mat\u00e9riels/source"],
    # Nom du module dans le graphe ; ses fichiers sont sous `point de vente/point de vente 1.0/source`.
    "Point de vente 1.0": ["Point de vente/Point de vente 1.0/source", "Point de vente/source"],
}
_DOMAINES_SANS_CASSE = {nom.lower(): dirs for nom, dirs in DOMAIN_NAME_DIRS.items()}

# --- Utilitaires ---------------------------------------------------------


# Appelants (impact.callers) : cherches pour les 5 premieres fonctions candidates seulement ; les
# suivantes sont nommees dans `scope.fonctions_appelants_ecartees`.
MAX_FONCTIONS_APPELANTS = 5

# Un source DIVA finit par `.dhs<lettre>`. `rglob("*.dhs*")` ramasse aussi une sauvegarde
# (`x.dhsp.bak`) : ce n'est ni un appelant ni un programme du workspace.
_EST_SOURCE = re.compile(r"\.dhs[a-z]$", re.IGNORECASE)


def est_source(path: Path) -> bool:
    return bool(_EST_SOURCE.search(path.name))


@dataclass
class Deadline:
    end_time: float

    def expired(self) -> bool:
        return time.time() >= self.end_time


def domain_scope_dirs(erp_root: Path, domain: str | None, mode: str,
                       candidate_domain_names: list[str] | None = None
                       ) -> tuple[list[Path], dict]:
    """Retourne (sous-repertoires a explorer, diagnostic du cadrage).

    Mode "auto" : union des sous-repertoires de **tous** les domaines presents parmi
    les candidats Neo4j (via `candidate_domain_names`) + le domaine pressenti. Evite
    les faux "DISPARU" quand les candidats sont repartis sur plusieurs domaines
    alors que `domaine_pressenti` ne couvre que l'un d'eux.

    **Le diagnostic dit si le cadrage a echoue.** `MODULE_DIRS` decrit une arborescence
    par sous-repertoire de module (`Achat-Vente/source/Dav`, ...), celle des chemins du
    graphe. Une arborescence PLATE n'en contient aucun : le pack des sources livre (mesure
    sur X.13 p223a : 8 040 de ses 8 075 sources a la racine) comme un specifique partenaire (des
    `<prefixe>_*.dhs*` et des surcharges `gt*u.dhs*` a la racine). On retombait alors
    silencieusement sur `[erp_root]`, soit le comportement de `--domain-scope all`. Avec un
    budget bas, la recherche peut ne RIEN trouver tout en paraissant cadree (#329). Le
    diagnostic remonte desormais dans `scope`.
    """
    diag = {"mode_demande": mode, "cadrage_effectif": mode, "repli_sur_erp_root": False,
            "raison_repli": None, "sous_repertoires_absents": []}
    if mode == "all":
        return [erp_root], diag
    if mode == "auto":
        seen: set[str] = set()
        result: list[Path] = []
        absents: list[str] = []
        # 1. Domaine pressenti (compatibilite ascendante : garde le comportement historique)
        if domain and domain in MODULE_DIRS:
            for d in MODULE_DIRS[domain]:
                p = erp_root / d
                if d in seen:
                    continue
                if p.exists():
                    seen.add(d)
                    result.append(p)
                else:
                    absents.append(d)
        # 2. Tous les domaines extraits des candidats (correctif bug faux DISPARU)
        for name in candidate_domain_names or []:
            # Le graphe nomme les modules en minuscules (`achat-vente`) : comparer sans la casse.
            for d in _DOMAINES_SANS_CASSE.get(name.lower(), []):
                p = erp_root / d
                if d in seen:
                    continue
                if p.exists():
                    seen.add(d)
                    result.append(p)
                else:
                    absents.append(d)
        diag["sous_repertoires_absents"] = sorted(set(absents))
        if result:
            return result, diag
        diag.update(
            cadrage_effectif="all (repli)", repli_sur_erp_root=True,
            raison_repli=("aucun sous-repertoire de domaine trouve sous erp_root -- "
                          "arborescence plate (pack des sources livre, specifique partenaire) ou racine "
                          "inattendue. La recherche a porte sur TOUT erp_root, "
                          "comme --domain-scope all."))
        return [erp_root], diag
    # Mode custom. L'aide CLI annonce `auto|all|<prefix>` -- or un PREFIXE de module
    # (`GT_`, `CC_`, ...) n'est pas un nom de repertoire : traite litteralement, il ne
    # correspond a rien et le cadrage retombait TOUJOURS sur tout l'ERP, y compris sur
    # une arborescence par module ou `GT_` est une cle valide de MODULE_DIRS. C'est la
    # forme que l'auteur de #329 utilisait. On resout donc d'abord le prefixe, puis on
    # retombe sur l'interpretation "nom de sous-repertoire".
    if mode in MODULE_DIRS:
        result = [erp_root / d for d in MODULE_DIRS[mode] if (erp_root / d).exists()]
        absents = [d for d in MODULE_DIRS[mode] if not (erp_root / d).exists()]
        diag["sous_repertoires_absents"] = absents
        if result:
            diag["cadrage_effectif"] = f"prefixe {mode}"
            return result, diag
        diag.update(
            cadrage_effectif="all (repli)", repli_sur_erp_root=True,
            raison_repli=(f"le prefixe de module '{mode}' est connu, mais aucun de ses "
                          f"sous-repertoires n'existe sous erp_root ({', '.join(absents)}) "
                          f"-- arborescence plate (pack des sources livre, specifique partenaire) ou racine "
                          f"inattendue. La recherche a porte sur TOUT erp_root."))
        return [erp_root], diag
    custom = erp_root / mode
    if custom.exists():
        diag["cadrage_effectif"] = f"sous-repertoire {mode}"
        return [custom], diag
    diag.update(
        cadrage_effectif="all (repli)", repli_sur_erp_root=True,
        sous_repertoires_absents=[mode],
        raison_repli=(f"le sous-repertoire demande '{mode}' n'existe pas sous erp_root. "
                      f"La recherche a porte sur TOUT erp_root, comme "
                      f"--domain-scope all."))
    return [erp_root], diag


def find_program_file(dirs: list[Path], program_name: str,
                       max_dirs: int = 50, deadline: Deadline | None = None) -> Path | None:
    """Cherche <program_name>.dhsp dans les sous-repertoires. Le graphe nomme un programme par son
    fichier, extension comprise (`gtpm000.dhsp`, `wmez039_sql.dhsf`) : ce nom-la se cherche tel quel."""
    noms = ([program_name] if re.search(r"\.dhs[a-z]$", program_name, re.IGNORECASE)
            else [f"{program_name}{ext}" for ext in (".dhsp", ".dhsq")])
    for base in dirs:
        if deadline and deadline.expired():
            return None
        for nom in noms:
            for path in base.rglob(nom):
                return path
    return None


def grep_text(dirs: list[Path], pattern: re.Pattern, max_files: int, max_matches: int,
               deadline: Deadline, etat: dict | None = None) -> list[dict]:
    """Grep recursif avec bornes strictes. Retourne liste de {file, line, text}.

    `etat["budget_atteint"]` passe a True quand `max_files` arrete la lecture alors qu'il
    restait des fichiers : la recherche n'a pas tout lu, et le consommateur doit le savoir.
    `etat["lus"]` recoit le chemin de chaque fichier ouvert."""
    results: list[dict] = []
    files_examined = 0
    for base in dirs:
        if deadline.expired():
            break
        for path in base.rglob("*.dhs*"):
            if not est_source(path):
                continue
            if files_examined >= max_files and etat is not None:
                etat["budget_atteint"] = True
            if deadline.expired() or files_examined >= max_files:
                break
            if len(results) >= max_matches:
                break
            files_examined += 1
            if etat is not None:
                etat.setdefault("lus", set()).add(str(path))
            try:
                with open(path, "r", encoding="iso-8859-1", errors="replace") as f:
                    for lineno, line in enumerate(f, start=1):
                        if pattern.search(line):
                            results.append({
                                "file_path": str(path),
                                "line": lineno,
                                "text": line.rstrip("\r\n")[:200],
                            })
                            if len(results) >= max_matches:
                                break
            except OSError:
                continue
    if len(results) >= max_matches and etat is not None:
        etat["plafond_atteint"] = True
    return results


def grep_perimetre(groupes: list[tuple[str, list[Path]]], pattern: re.Pattern, max_files: int,
                   max_matches: int, deadline: Deadline, atteints: set,
                   plafonds: set | None = None, lus: dict | None = None) -> list[dict]:
    """`grep_text` origine par origine, chacune avec son budget (`max_files`, `max_matches`).

    Un budget commun laissait le specifique, lu en premier, l'epuiser : au-dela de
    `max_files` fichiers de specifique, aucun mot n'etait jamais cherche dans le standard,
    et la sortie se disait complete. `atteints` recoit les origines tronquees par
    `max_files`, `plafonds` celles ou `max_matches` a arrete la recherche, `lus` (origine ->
    ensemble de chemins) les fichiers ouverts."""
    results: list[dict] = []
    for origine, dossiers in groupes:
        if not dossiers:
            continue
        etat: dict = {}
        results.extend(grep_text(dossiers, pattern, max_files=max_files,
                                 max_matches=max_matches, deadline=deadline, etat=etat))
        if lus is not None:
            lus.setdefault(origine, set()).update(etat.get("lus", ()))
        if etat.get("budget_atteint"):
            atteints.add(origine)
        if etat.get("plafond_atteint") and plafonds is not None:
            plafonds.add(origine)
    return results


def extract_context_for(file_path: Path, line_no: int | None = None,
                         window: int = 30) -> dict:
    """Retourne un snippet + bloc englobant. Si line_no is None, prend la ligne milieu."""
    try:
        lines = read_diva_file(file_path)
    except OSError:
        return {}
    total = len(lines)
    target = line_no if line_no is not None else min(total, max(1, total // 2))
    blocks = parse_blocks(lines)
    block = find_enclosing_block(blocks, target)
    start, end, snippet = extract_snippet(lines, target, window=window, block=block)
    return {
        "line": target,
        "enclosing_block": (
            {"kind": block.kind, "name": block.name,
             "decl_line": block.decl_line, "end_line": block.end_line}
            if block else None
        ),
        "snippet_start": start,
        "snippet_end": end,
        "snippet": snippet,
    }


def find_symbol_decl_line(file_path: Path, symbol_names: list[str]) -> tuple[int, str] | None:
    """Cherche le premier symbole (Function/Procedure/DObj) dont le nom matche (case-insensitive).

    Retourne (decl_line, symbol_matche) ou None si aucun. Le match est insensible a la casse,
    le premier symbole trouve dans l'ordre de declaration gagne.
    """
    if not symbol_names:
        return None
    try:
        lines = read_diva_file(file_path)
    except OSError:
        return None
    blocks = parse_blocks(lines)
    wanted = {s.lower() for s in symbol_names}
    for block in blocks:
        if block.name and block.name.lower() in wanted:
            return (block.decl_line, block.name)
    return None


def symbols_declared(file_path: Path, symbol_names: list[str]) -> set[str]:
    """Les symboles de `symbol_names` (minuscules) que le fichier declare -- TOUS, pas le premier :
    `find_symbol_decl_line` s'arrete au premier, un second symbole du meme fichier passerait absent."""
    try:
        lines = read_diva_file(file_path)
    except OSError:
        return set()
    wanted = {s.lower() for s in symbol_names}
    return {b.name.lower() for b in parse_blocks(lines) if b.name and b.name.lower() in wanted}


_HEADER_LINE_PAT = re.compile(
    r"^\s*(?://|;|SetModuleInfo|Include\b|ProtectedSpace|Protected\s+Space|xmeload\b)",
    re.IGNORECASE,
)


def _is_header_line(line: str) -> bool:
    """Vrai si la ligne est administrative (commentaire, SetModuleInfo, Include, ...).

    Le nom d'un programme (ex: grpp001) apparait systematiquement dans l'en-tete
    via `SetModuleInfo('$Id: grpp001.dhsp ...')` et les commentaires de cartouche,
    ce qui polluait l'ancrage du snippet (tous les snippets tombaient en L1-16).
    """
    return bool(_HEADER_LINE_PAT.match(line)) or not line.strip()


def _build_term_pattern(term: str) -> re.Pattern:
    """Construit le regex d'un terme : \\b...\\b si le terme est purement alphanum,
    sinon grep litteral sans word-boundaries (car `\\b` ne s'applique pas autour
    de `(`, `.`, `:` qui sont non-word)."""
    if re.fullmatch(r"\w+", term):
        return re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)
    return re.compile(re.escape(term), re.IGNORECASE)


def find_candidate_anchor_line(file_path: Path, candidate_name: str,
                                keywords_techniques: list[str]) -> int | None:
    """Cherche une ligne d'ancrage significative dans un fichier DIVA.

    Utilise quand aucun --symbols explicite n'est cible : evite que le snippet
    tombe sur l'en-tete du fichier ou au milieu aleatoire (constate en analyse pre-action :
    snippets hors-sujet a L1-16 parce que le nom du programme apparait dans
    `SetModuleInfo('$Id: ...')` et les commentaires).

    Strategie :
    1. Priorite aux keywords techniques du request (plus specifiques que le nom du program).
    2. Fallback sur le nom du candidat. Dans les deux cas, les lignes d'en-tete
       administratif (commentaires, SetModuleInfo, Include, xmeload, ProtectedSpace)
       sont ignorees pour eviter l'ancrage en L1-16.
    3. Si rien ne matche en dehors de l'en-tete, retourne None (fallback milieu).
    """
    try:
        lines = read_diva_file(file_path)
    except OSError:
        return None

    # 1. Keywords techniques du request (plus specifiques au sujet)
    for kw in keywords_techniques or []:
        if not kw:
            continue
        pat = _build_term_pattern(kw)
        for i, line in enumerate(lines, start=1):
            if _is_header_line(line):
                continue
            if pat.search(line):
                return i

    # 2. Nom du candidat, hors en-tete
    if candidate_name:
        pat = _build_term_pattern(candidate_name)
        for i, line in enumerate(lines, start=1):
            if _is_header_line(line):
                continue
            if pat.search(line):
                return i
    return None


# --- Coeur du workflow ---------------------------------------------------


def _origine(chemin: str, racines: list[tuple[Path, str]]) -> str | None:
    """`specifique` ou `standard` : la racine la plus longue qui contient `chemin`."""
    c = str(chemin).replace("\\", "/").lower().rstrip("/")
    meilleure, origine = -1, None
    for racine, nom in racines:
        r = str(racine).replace("\\", "/").lower().rstrip("/")
        if (c == r or c.startswith(r + "/")) and len(r) > meilleure:
            meilleure, origine = len(r), nom
    return origine


def verify(candidates: dict, request: dict, erp_root, domain_scope: str,
            max_matches: int, max_files: int, timeout: int,
            target_symbols: list[str] | None = None,
            version: str | None = None,
            spec_roots: list[Path] | None = None) -> dict:
    deadline = Deadline(time.time() + timeout)
    start_wall = time.time()

    neo4j_status = candidates.get("neo4j_status", "ok")
    domain = request.get("domaine_pressenti")
    # Extraire tous les domaines distincts presents parmi les candidats Neo4j :
    # en mode "auto", le scan doit couvrir tous ces domaines, pas seulement le pressenti
    # (sinon faux "DISPARU X.13" sur les candidats hors domaine pressenti).
    candidate_domain_names = sorted({
        p.get("domain") for p in candidates.get("programs", [])
        if p.get("domain") and p.get("domain") != "unknown"
    })
    # Le perimetre d'un workspace integrateur est son specifique ET le standard qu'il
    # surcharge, lus comme un tout (#732, #899). Le specifique passe d'abord, comme dans
    # l'implicite : une surcharge masque le standard. Chaque trouvaille dit d'ou elle vient.
    # Le seul --erp-root unique qui couvrait les deux etait leur ancetre commun, qui contient
    # aussi les autres projets.
    std_roots = list(erp_root) if isinstance(erp_root, (list, tuple)) else [erp_root]
    spec_roots = list(spec_roots or [])
    racines = [(Path(r), "specifique") for r in spec_roots] + [(Path(r), "standard") for r in std_roots]
    dirs = [Path(r) for r in spec_roots]
    std_dirs: list[Path] = []
    diags = []
    for racine in std_roots:
        d, diag = domain_scope_dirs(Path(racine), domain, domain_scope, candidate_domain_names)
        std_dirs.extend(d)
        diags.append(dict(diag, racine=str(racine)))
    dirs.extend(std_dirs)
    groupes = [("specifique", [Path(r) for r in spec_roots]), ("standard", std_dirs)]
    budget_atteint: set = set()
    plafond_atteint: set = set()
    par_origine: dict = {}
    index_spec: dict = {}

    def _masque(chemin, origine) -> dict:
        """`{"masque_par": <fichier du specifique>}` pour la copie standard d'un fichier que le
        specifique porte sous le meme nom : ce code-la ne s'execute pas chez le client (le
        specifique passe avant, comme dans l'implicite). La trouvaille reste, marquee."""
        if origine != "standard" or not spec_roots:
            return {}
        if not index_spec:
            index_spec[""] = ""
            for r in spec_roots:
                for p in Path(r).rglob("*.dhs*"):
                    if est_source(p):
                        index_spec.setdefault(p.name.lower(), str(p))
        par = index_spec.get(Path(chemin).name.lower())
        return {"masque_par": par} if par else {}
    scope_diag = diags[0] if len(diags) == 1 else {
        "par_racine": diags,
        "repli_sur_erp_root": any(x.get("repli_sur_erp_root") for x in diags)}

    confirmed: list[dict] = []
    disappeared: list[dict] = []
    new_findings: list[dict] = []
    impact_callers: list[dict] = []
    # Declarations de procedure ou de fonction qui CONTIENNENT un mot-cle (#901), a part.
    declarations: list[dict] = []

    # Fichiers ouverts, par origine : programmes candidats trouves ET sources lus par les
    # recherches. Ne compter que les premiers laissait `files_examined` a 0 en recherche directe,
    # a cote d'un `budget_fichiers_atteint` qui disait la lecture arretee par `--max-files`.
    lus_par_origine: dict[str, set] = {}
    matches_total = 0             # correspondances de mots-cles ramenees
    # Symboles --symbols declares dans au moins un programme confirme. Un symbole cible absent
    # (point d'accroche qui n'existe pas dans cette version) laissait le programme CONFIRME, sans
    # que rien ne nomme le symbole : il est rendu dans `symbols_absents`.
    symboles_trouves: set[str] = set()

    # 1. Verifier l'existence des programs candidats
    for program in candidates.get("programs", []):
        if deadline.expired():
            break
        name = program.get("name")
        if not name:
            continue
        path = find_program_file(dirs, name, deadline=deadline)
        if path is not None:
            lus_par_origine.setdefault(_origine(str(path), racines) or "inconnue", set()).add(str(path))
            # Si des symboles sont cibles, extraire le snippet autour de leur declaration
            # plutot qu'au milieu du fichier.
            targeted_line = None
            targeted_symbol = None
            if target_symbols:
                hit = find_symbol_decl_line(path, target_symbols)
                if hit is not None:
                    targeted_line, targeted_symbol = hit
                symboles_trouves |= symbols_declared(path, target_symbols)
            if targeted_line is None:
                targeted_line = find_candidate_anchor_line(
                    path, name, request.get("keywords_techniques", []))
            context = extract_context_for(path, line_no=targeted_line)
            entry = {
                "from_x12": name,
                "file_path": str(path),
                "line_range": [context.get("snippet_start", 1),
                                context.get("snippet_end", 0)],
                "status": "CONFIRME",
                "origine": _origine(path, racines),
                "context_sample": context,
                "domain": program.get("domain"),
            }
            if targeted_symbol:
                entry["targeted_symbol"] = targeted_symbol
            confirmed.append(entry)
        else:
            disappeared.append({
                "from_x12": name,
                "status": "DISPARU",
                "reason_hypothesis": "non_trouve_via_glob",
                "domain": program.get("domain"),
            })

    # 2. Rechercher les keywords techniques (mode direct si Neo4j indispo, sinon complement).
    #    Une panne PARTIELLE elargit comme une panne totale : les requetes en echec ont laisse
    #    un trou que seuls les mots metier couvrent.
    keywords = request.get("keywords_techniques", [])
    if neo4j_status in ("unavailable", "partial"):
        keywords = keywords + request.get("keywords_metier", [])[:5]

    # Budget : seuls les LIMITE_KEYWORDS premiers mots sont cherches. Auparavant la
    # troncature etait muette : un 6e mot n'etait jamais cherche et RIEN ne le disait,
    # ce qui laissait croire a une recherche exhaustive (#327). Les ecartes sont
    # desormais remontes dans `scope`.
    LIMITE_KEYWORDS = 5
    kw_cherches = keywords[:LIMITE_KEYWORDS]
    kw_ecartes = keywords[LIMITE_KEYWORDS:]
    kw_non_atteints: list[str] = []

    confirmed_files = {c["file_path"] for c in confirmed}
    for i_kw, kw in enumerate(kw_cherches):
        if deadline.expired():
            # Le temps imparti est ecoule : les mots restants ne seront pas cherches.
            kw_non_atteints = kw_cherches[i_kw:]
            break
        # `_build_term_pattern` entoure un terme purement alphanumerique de
        # word-boundaries. La boucle utilisait `re.escape` NU, donc un mot court comme
        # "AB" matchait a l'interieur d'autres mots (MABSENT, TABLE, $Join.AbstCod) et
        # saturait son quota de 50 correspondances sur un seul fichier de dictionnaire,
        # gaspillant 1 des 5 emplacements de recherche pour ne ramener que du bruit
        # (#328). Mesure sur le standard : "AB" nu = 50 resultats dont AUCUN ne contient
        # "AB" comme mot ; en mot entier = 0 resultat.
        pattern = _build_term_pattern(kw)
        matches = grep_perimetre(groupes, pattern, max_files=max_files,
                                 max_matches=max_matches, deadline=deadline, atteints=budget_atteint,
                                 plafonds=plafond_atteint, lus=lus_par_origine)
        matches_total += len(matches)
        # Declarations (#901) : le mot entier ne trouve pas `impression` dans `Complement_Impression`
        # (`_` fait partie du mot). Pour un terme de 4 caracteres ou plus, les lignes de declaration de
        # procedure ou de fonction qui le CONTIENNENT sont rendues a part, dans `declarations`, avec le
        # meme plafond par origine. `new_findings` et la recherche en mot entier (#328) ne changent pas.
        if re.fullmatch(r"\w{4,}", kw):
            decl_pat = re.compile(r"^\s*(?:public\s+|private\s+|protected\s+)?(?:procedure|function)\b[^;]*"
                                  + re.escape(kw), re.IGNORECASE)
            for d in grep_perimetre(groupes, decl_pat, max_files=max_files, max_matches=max_matches,
                                    deadline=deadline, atteints=budget_atteint, plafonds=plafond_atteint,
                                    lus=lus_par_origine):
                declarations.append({
                    "file_path": d["file_path"],
                    "line": d["line"],
                    "text": d["text"],
                    "terme": kw,
                    "origine": _origine(d["file_path"], racines),
                })
        for m in matches:
            if m["file_path"] in confirmed_files:
                continue
            context = extract_context_for(Path(m["file_path"]), line_no=m["line"])
            # --- Scoring de pertinence ---
            # relevance_score = somme des keywords distincts trouves dans le snippet.
            # Permet au consommateur de trier et garder le top N pertinent au lieu
            # du premier N chronologique (qui noyait le signal).
            snippet = context.get("snippet", "") or ""
            all_kws = request.get("keywords_techniques", []) + request.get("keywords_metier", [])[:5]
            rel = sum(
                1 for k in all_kws
                if k and re.search(re.escape(k), snippet, re.IGNORECASE)
            )
            # Bonus : pattern d'affectation Ce4 = 'X' ou ENT.field = 'X' = signal fort
            if re.search(r"\b(?:ENT|MOUV|CLI|FOU)\.\w+\s*=\s*['\"]\w", snippet):
                rel += 1
            origine = _origine(m["file_path"], racines)
            # Plafond par origine, comme le budget de fichiers : un plafond commun laissait
            # les trouvailles du specifique, rangees en premier, evincer celles du standard.
            if par_origine.get(origine, 0) >= max_matches:
                plafond_atteint.add(origine)
                continue
            par_origine[origine] = par_origine.get(origine, 0) + 1
            new_findings.append({
                "file_path": m["file_path"],
                "line_range": [context.get("snippet_start", m["line"]),
                                context.get("snippet_end", m["line"])],
                "pattern": kw,
                "status": "NOUVEAU",
                "origine": origine,
                **_masque(m["file_path"], origine),
                "relevance_score": rel,
                "context_sample": context,
            })

    # Tri decroissant par relevance_score pour mettre le signal en tete
    new_findings.sort(key=lambda f: f.get("relevance_score", 0), reverse=True)

    # 3. Impact analysis : chercher les callers des functions candidates.
    #    Formes cherchees, rendues dans `forme` (le `status` reste CONFIRME : build_report le reprend
    #    et build_facts le normalise) :
    #      `Call` / `Execute` suivi du nom, ou `nom(`                -> "appel"
    #      `nom a, b` en tete d'instruction (procedure sans parentheses) -> "appel sans parentheses"
    #      "nom" entre guillemets (GetAdressFunction, Xmt_Call...)     -> "appel par le nom" : un site
    #      a lire, pas la preuve que la fonction s'execute la (#634, #750).
    #    La ligne de declaration de la fonction n'est pas un appelant, ni un appel ecrit apres un `;`.
    #    Les MAX_FONCTIONS_APPELANTS premieres fonctions candidates seulement : les autres ne sont pas
    #    cherchees, et `scope.fonctions_appelants_ecartees` les nomme (elles l'etaient en silence).
    fonctions_ecartees = [f.get("name") for f in
                          candidates.get("functions", [])[MAX_FONCTIONS_APPELANTS:]]
    for fn in candidates.get("functions", [])[:MAX_FONCTIONS_APPELANTS]:
        if deadline.expired():
            break
        fn_name = fn.get("name")
        if not fn_name:
            continue
        nom = re.escape(fn_name)
        formes = (
            ("appel", rf'\b(?:Call|Execute)\s+[\'"]?{nom}[\'"]?|\b{nom}\s*\('),
            ("appel sans parentheses", rf'(?:^|\|)\s*{nom}\b(?!\s*(?::?=|\(|\.))'),
            ("appel par le nom", rf'[\'"]{nom}[\'"]'),
        )
        # Hors commentaire : rien d'un `;` avant le nom sur la ligne.
        call_pat = re.compile(r'^[^;]*?(?:' + "|".join("(?:%s)" % p for _, p in formes) + ')', re.IGNORECASE)
        par_forme = [(f, re.compile(r'^[^;]*?(?:%s)' % p, re.IGNORECASE)) for f, p in formes]
        definition = re.compile(
            rf'^\s*(?:public\s+|private\s+|protected\s+)?(?:procedure|function)\b[^;(]*\b{nom}\b\s*(?:\(|$)',
            re.IGNORECASE)
        # 20 appelants par fonction et par origine ; le plafond atteint est dit dans
        # `scope.plafond_trouvailles_atteint` (il l'etait en silence). Un recensement exhaustif
        # avant de renommer ou deplacer une routine : `find_callers.py`, sans plafond.
        matches = grep_perimetre(groupes, call_pat, max_files=max_files,
                                 max_matches=20, deadline=deadline, atteints=budget_atteint,
                                 plafonds=plafond_atteint, lus=lus_par_origine)
        for m in matches:
            if definition.match(m["text"]):
                continue
            # Le texte rendu est tronque a 200 caracteres : un appel au-dela n'y est plus lisible.
            forme = next((f for f, p in par_forme if p.search(m["text"])), "non lue (ligne tronquee)")
            impact_callers.append({
                "file_path": m["file_path"],
                "line": m["line"],
                "text": m["text"],
                "callee": fn_name,
                "forme": forme,
                "status": "CONFIRME",
                "origine": _origine(m["file_path"], racines),
                **_masque(m["file_path"], _origine(m["file_path"], racines)),
            })

    duration = time.time() - start_wall
    # Le bloc `scope` doit dire ce que la recherche a REELLEMENT fait, pas ce
    # qu'on lui a demande. Trois defauts corriges ici partageaient la meme cause --
    # la sortie affirmait plus que le travail accompli : mots-cles tronques en
    # silence (#327), cadrage retombe sur tout l'ERP sans le dire (#329), version
    # "X.13" annoncee quelle que soit la racine reellement lue.
    scope_dict = {
        # Une chaine pour une racine standard (forme d'avant, lue telle quelle en aval), une
        # liste pour plusieurs.
        "erp_root": str(std_roots[0]) if len(std_roots) == 1 else [str(r) for r in std_roots],
        "spec_roots": [str(r) for r in spec_roots],
        "racines": [{"chemin": str(r), "origine": o} for r, o in racines],
        "version_verifiee": version,          # version du STANDARD ; None = NE RIEN AFFIRMER
        "domains_searched": [str(d) for d in dirs],
        "domain_scope_mode": domain_scope,
        "cadrage": scope_diag,                # dont repli_sur_erp_root + raison
        "keywords_recherches": kw_cherches,
        "keywords_ecartes": kw_ecartes,       # au-dela du budget : JAMAIS cherches
        "keywords_non_atteints": kw_non_atteints,  # temps ecoule avant de les traiter
        # Origines ou --max-files a arrete la lecture avant la fin : pas exhaustif.
        "budget_fichiers_atteint": sorted(budget_atteint),
        # Origines ou --max-matches a ecarte des trouvailles : pas exhaustif non plus.
        "plafond_trouvailles_atteint": sorted(plafond_atteint),
        # Fonctions candidates au-dela des MAX_FONCTIONS_APPELANTS premieres : leurs appelants
        # n'ont PAS ete cherches (impact.callers ne les couvre pas).
        "fonctions_appelants_ecartees": fonctions_ecartees,
        "couverture_keywords_complete": not kw_ecartes and not kw_non_atteints,
        # Deux compteurs DISTINCTS : l'unique champ d'avant additionnait des fichiers
        # sondes ET des correspondances, donc il ne comptait ni l'un ni l'autre -- il
        # affichait 0 alors que 20 fichiers avaient ete lus.
        # `files_examined` : fichiers distincts ouverts (programmes candidats et recherches) ;
        # `fichiers_lus` : le meme compte par origine. Une origine de `budget_fichiers_atteint`
        # n'a ete lue qu'en partie : son compte est celui d'un echantillon.
        "files_examined": len(set().union(*lus_par_origine.values())),
        "fichiers_lus": {o: len(p) for o, p in sorted(lus_par_origine.items())},
        "matches_total": matches_total,
        "matches_truncated": deadline.expired(),
        "duration_seconds": round(duration, 2),
        "neo4j_status_upstream": neo4j_status,
    }
    non_trouves = [s for s in (target_symbols or []) if s.lower() not in symboles_trouves]
    # Recherche coupee par --timeout : un symbole non trouve n'est pas absent, la verification
    # n'est pas concluante -- il n'est jamais annonce absent.
    coupee = scope_dict["matches_truncated"]
    symbols_absents = [] if coupee else non_trouves
    return {
        "scope": scope_dict,
        "confirmed": confirmed,
        "disappeared": disappeared,
        "symbols_absents": symbols_absents,
        "symbols_non_concluants": non_trouves if coupee else [],
        "new_findings": new_findings,
        "declarations": declarations,
        "impact": {"callers": impact_callers},
    }


# --- CLI -----------------------------------------------------------------


def _cli() -> int:
    # Windows : stdout par defaut cp1252 -> corrompt les caracteres DIVA (e avec accent).
    # On force UTF-8 pour coherence avec les downstream scripts.
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(
        description="Verifie les candidats du graphe dans le specifique et le standard du"
                    " workspace (sur disque) et extrait le contexte.")
    ap.add_argument("--candidates", required=True, help="Chemin candidates_x12.json.")
    ap.add_argument("--request", required=True, help="Chemin request.json.")
    ap.add_argument("--erp-root", required=True, action="append",
                    help="Racine du STANDARD a verifier. PAS forcement X.13 : le projet"
                         " peut compiler contre une autre version. Repetable : chaque"
                         " ligne STANDARD du contrat de session du workspace (sources et"
                         " fichiers, correctifs compris), jamais un ancetre commun qui"
                         " contiendrait d'autres projets.")
    ap.add_argument("--spec-root", action="append", default=[],
                    help="Racine du SPECIFIQUE du workspace (repetable, lignes SPECIFIQUE du"
                         " contrat de session). Cherchee AVANT le standard, comme dans"
                         " l'implicite ; chaque trouvaille porte son `origine`.")
    ap.add_argument("--version", default=None,
                    help="Version ERP de --erp-root (ex: X.13, X.12). Purement"
                         " declaratif : rapportee dans scope.version_verifiee pour que"
                         " le rapport sache sur quoi la verification a porte. Omise ="
                         " non precisee, et rien ne sera affirme.")
    ap.add_argument("--domain-scope", default="auto", help="auto|all|<prefix>")
    ap.add_argument("--max-matches", type=int, default=50)
    ap.add_argument("--max-files", type=int, default=20)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--symbols", default="",
                    help="Liste CSV de symboles (Function/Procedure/DObj) a cibler pour le snippet. "
                         "Si fourni, le context_sample d'un program confirme est extrait autour "
                         "de la declaration du premier symbole trouve plutot qu'au milieu du fichier.")
    args = ap.parse_args()

    std_roots = [Path(r) for r in args.erp_root]
    spec_roots = [Path(r) for r in args.spec_root]
    for racine in spec_roots + std_roots:
        if not racine.exists():
            print(f"ERP root introuvable : {racine}", file=sys.stderr)
            return 2
    erp_root = std_roots[0] if len(std_roots) == 1 else std_roots

    candidates = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))

    target_symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] or None

    out = verify(
        candidates=candidates, request=request, erp_root=erp_root,
        domain_scope=args.domain_scope,
        max_matches=args.max_matches, max_files=args.max_files, timeout=args.timeout,
        target_symbols=target_symbols,
        version=args.version,
        spec_roots=spec_roots,
    )
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    if out["symbols_absents"]:
        print("ATTENTION : symbole(s) --symbols declare(s) dans aucun programme confirme : "
              + ", ".join(out["symbols_absents"]), file=sys.stderr)
    if out["symbols_non_concluants"]:
        print("ATTENTION : verification coupee par --timeout, non concluante pour : "
              + ", ".join(out["symbols_non_concluants"]) + " (ni trouve(s) ni absent(s))",
              file=sys.stderr)
    tronquees = out["scope"].get("budget_fichiers_atteint")
    if tronquees:
        lus = out["scope"].get("fichiers_lus") or {}
        print("ATTENTION : --max-files %d a arrete la lecture ; recherche faite sur un echantillon, pas "
              "sur toute l'origine -- %s" % (
                  args.max_files, ", ".join("%s : %d source(s) lu(s)" % (o, lus.get(o, 0)) for o in tronquees)),
              file=sys.stderr)
    ecartees = out["scope"].get("fonctions_appelants_ecartees")
    if ecartees:
        print("ATTENTION : appelants cherches pour les %d premieres fonctions candidates seulement ; "
              "non cherches : %s%s" % (
                  MAX_FONCTIONS_APPELANTS, ", ".join(str(x) for x in ecartees),
                  " (verification coupee par --timeout : non concluant)"
                  if out["scope"]["matches_truncated"] else ""),
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
