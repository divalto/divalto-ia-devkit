#!/usr/bin/env python3
"""Detecte les INSERT de migration qui vont planter a cause de la surcharge.

Principe : apres la synchro des dictionnaires, les champs specifiques ajoutes
dans la zone u d'une table (dico de surcharge du projet) sont devenus de vraies
colonnes SQL NOT NULL sans valeur par defaut. Un script standard du type
`insert into T (col1, col2, ...) values (...)` qui ne liste pas ces colonnes
plante. Ce script croise les INSERT des scripts de migration avec les colonnes
specifiques connues du dico de surcharge.

Source de verite des colonnes specifiques = les dico de surcharge *.dhsd du
projet (zones [CHAMPR] nom=U<Table> + [CHAMPL]). Une zone u peut etre decoupee en
sous-zones (UT020 -> Ut020_dav) : la table est celle de la zone RACINE, et la
hierarchie se lit dans l'overlay ET dans le dico complet du meme module
(gtfddu -> gtfdd), qui sert aussi de definition de repli. Le nom de colonne SQL est
le NOM DU CHAMP en majuscules, jamais son NomOdbc. Le nom de table SQL est compare
au nom de table Divalto en INSENSIBLE A LA CASSE (A5Adr <-> A5ADR).

Usage:
    # via un plan de migration (build_migration_plan.py)
    py check_overloads.py --plan plan.json --objets-std DIR --dico-dir DIR
                          [--out out/rapport.md]

    # verification ad-hoc d'un seul script
    py check_overloads.py --script fichier.sql --dico-dir DIR

Sortie JSON sur stdout ; markdown optionnel via --out.
Exit codes: 0 = aucun risque, 1 = erreur utilisateur, 3 = risques detectes.
"""

import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nature_to_size import default_value_for_nature, split_occurrences  # noqa: E402


def read_text(path):
    with open(path, "r", encoding="cp1252", errors="replace") as f:
        return f.read()


# ---- parsing du dico de surcharge ------------------------------------------

RE_TABLEU = re.compile(r"^Nom=(?P<name>[^,]+)", re.IGNORECASE)


def parse_container_parents(text):
    """{zone_lower: (zone, [champs])} depuis les [CHAMPR] d'un dico.

    Une zone u peut etre decoupee en sous-zones : `nom=UT020` place `Ut020_sav` et
    `Ut020_dav`, puis `nom=Ut020_dav` place les champs. Les champs d'un `[UNION]` sont
    lus comme les autres (`UG1T1` -> `U_Zones_Dist`).
    """
    zones = {}
    container = None
    in_champl = in_champr = False
    for raw in text.splitlines():
        ln = raw.strip()
        if ln == "[CHAMPR]":
            in_champr, container, in_champl = True, None, False
        elif ln == "[/CHAMPR]":
            in_champr = False
        elif not in_champr:
            continue
        elif ln.lower().startswith("nom=") and not in_champl:
            container = ln[len("nom="):].split(",", 1)[0].strip()
            zones.setdefault(container.lower(), (container, []))
        elif ln == "[CHAMPL]":
            in_champl = True
        elif ln == "[/CHAMPL]":
            in_champl = False
        elif in_champl and ln.startswith("Nom=") and container:
            zones[container.lower()][1].append(ln[len("Nom="):].split(",", 1)[0].strip())
    return zones


def build_parents(zones):
    """{sous_zone_lower: zone_parente} : tout champ place dans une zone et qui est
    lui-meme une zone."""
    parents = {}
    for name, children in zones.values():
        for ch in children:
            if ch.lower() in zones and ch.lower() != name.lower():
                parents[ch.lower()] = name
    return parents


def resolve_chain(container, parents):
    """[container, parent, ..., racine] (garde anti-boucle)."""
    chain = [container]
    seen = set()
    while container and container.lower() in parents and container.lower() not in seen:
        seen.add(container.lower())
        container = parents[container.lower()]
        chain.append(container)
    return chain


def parse_champ_defs(text):
    """{nom_lower: {field, nature, nomodbc, sql_masque}} depuis les blocs [CHAMP].

    `Flags=` : le 4e parametre est le masque SQL ('o' = masque, 'n' = visible). Un champ
    masque SQL n'est PAS une colonne de la table (ex. une sous-zone `Ut020_dav`,
    `Flags=n,1,o,o,...`). Le 3e parametre (masque ODBC) ne decide rien pour SQL. Un champ
    sans `Flags=` est visible.
    """
    defs = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[CHAMP]":
            name = nature = nomodbc = None
            flags = []
            j = i + 1
            while j < len(lines) and not lines[j].startswith("["):
                ln = lines[j]
                if ln.startswith("Nom="):
                    name = ln[len("Nom="):].split(",", 1)[0].strip()
                elif ln.startswith("Nature="):
                    nature = ln[len("Nature="):].strip()
                elif ln.startswith("NomOdbc="):
                    nomodbc = ln[len("NomOdbc="):].strip()
                elif ln.startswith("Flags="):
                    flags = [x.strip().lower() for x in ln[len("Flags="):].split(",")]
                j += 1
            if name:
                defs[name.lower()] = {"nature": nature, "nomodbc": nomodbc, "field": name,
                                      "sql_masque": len(flags) > 3 and flags[3] == "o"}
            i = j
        else:
            i += 1
    return defs


def parse_surcharge_dico(text, parents=None, fallback_defs=None):
    """Extrait {table_upper: {table, columns:[{field, sql_col, nature, ...}], masked:[...]}}.

    Lit les blocs [CHAMP] (definitions), les zones [CHAMPR] (nom=U<Table> + [CHAMPL] des
    champs places dans la zone u) et les [TABLEU] (noms canoniques de tables surchargees).

    `parents` ({sous_zone: zone}) ramene une sous-zone a sa zone racine ; `fallback_defs`
    donne la definition d'un champ absent de l'overlay (dico complet du meme module). Sans
    eux (overlay seul), une sous-zone `Ut020_dav` reste lue comme une table `T020_DAV`.
    """
    lines = text.splitlines()
    parents = parents or {}
    fallback_defs = fallback_defs or {}

    # 1) definitions de champs : celles de l'overlay, sinon celles du dico complet associe
    champ_defs = parse_champ_defs(text)

    def definition(name):
        return champ_defs.get(name.lower()) or fallback_defs.get(name.lower())

    # 2) noms canoniques de tables (TABLEU)
    tableu_names = {}
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[TABLEU]":
            j = i + 1
            while j < len(lines) and not lines[j].startswith("["):
                m = RE_TABLEU.match(lines[j])
                if m:
                    nm = m.group("name").strip()
                    tableu_names[nm.lower()] = nm
                    break
                j += 1
        i += 1

    # 3) zones [CHAMPR] : nom=U<Table> puis [CHAMPL] des champs
    tables = {}

    def attach(container, field_name):
        chain = resolve_chain(container, parents)
        root = chain[-1]
        # Seules les zones u (prefixe U) sont des champs specifiques distributeur.
        if not root or root[:1].lower() != "u":
            return
        # `Filler` = bourrage de l'enregistrement, pas une colonne SQL (aucun script std ne le cite).
        if field_name.lower() == "filler":
            return
        stripped = root[1:]
        canonical = tableu_names.get(stripped.lower(), stripped)
        key = canonical.upper()
        info = definition(field_name) or {"nature": None, "nomodbc": None,
                                          "field": field_name, "sql_masque": False}
        entry = tables.setdefault(key, {"table": canonical, "columns": [], "masked": []})
        if info["sql_masque"]:
            if info["field"] not in entry["masked"]:
                entry["masked"].append(info["field"])
            return
        # En SQL, la colonne porte le NOM du champ en MAJUSCULES -- jamais son NomOdbc.
        base_col = info["field"].upper()
        dv = default_value_for_nature(info["nature"])
        # Tableau : une colonne par indice, suffixee _0001.._000K. Le nombre d'indices vient
        # soit du champ (`TST_TAB` Nature 1,0*4 -> TST_TAB_0001..0004), soit d'une zone
        # tableau masquee qui le contient (`FamTb` 8*3 contenant `Fam` -> FAM_0001..0003).
        niveaux = [split_occurrences(d["nature"])[1]
                   for d in (definition(z) for z in chain[:-1]) if d and d["nature"]]
        niveaux = [k for k in niveaux if k > 1]
        if dv.get("occurrences", 1) > 1:
            niveaux.append(dv["occurrences"])
        if len(niveaux) > 1:
            # Tableau de tableau : nombre et nom des colonnes non decodes -> a verifier.
            sql_cols = [base_col]
            dv = {"type": None, "default": None, "confident": False}
        elif niveaux:
            sql_cols = [f"{base_col}_{n:04d}" for n in range(1, niveaux[0] + 1)]
        else:
            sql_cols = [base_col]
        for sql_col in sql_cols:
            col = {
                "field": info["field"],
                "sql_col": sql_col,
                "nature": info["nature"],
                "type": dv["type"],
                "default": dv["default"],
                "default_confident": dv["confident"],
            }
            if not any(c["sql_col"].lower() == sql_col.lower()
                       for c in entry["columns"]):
                entry["columns"].append(col)

    for name, children in parse_container_parents(text).values():
        for field in children:
            attach(name, field)

    # Une table dont tous les champs de zone u sont masques n'a aucune colonne a
    # exiger : la garder ferait signaler ses INSERT sans liste de colonnes.
    return {k: v for k, v in tables.items() if v["columns"]}


def is_surcharge_dico(text):
    """Un dico de surcharge declare ses tables via [TABLEU] (overlay zone u).

    Les dico complets (copies du standard ou modules custom complets) utilisent
    [TABLE] et n'ont aucun [TABLEU] : on n'en extrait aucune colonne, sinon on
    confondrait des champs standard avec des champs specifiques. Ils servent seulement
    a la hierarchie des zones et aux definitions de repli de leur module.
    """
    return re.search(r"(?m)^\[TABLEU\]", text) is not None


def companion_name(path):
    """Nom du dico complet du meme module qu'un overlay : gtfddu.dhsd -> gtfdd.dhsd."""
    stem, ext = os.path.splitext(os.path.basename(path).lower())
    return stem[:-1] + ext if stem.endswith("u") else None


def missing_companions(paths):
    """Overlays dont le dico complet du meme module n'est pas parmi `paths`."""
    texts = {os.path.basename(p).lower(): read_text(p) for p in paths}
    out = []
    for p in paths:
        base = os.path.basename(p).lower()
        if is_surcharge_dico(texts[base]):
            comp = companion_name(p)
            if comp and comp not in texts:
                out.append((os.path.basename(p), comp))
    return out


def merge_dicos(paths):
    """Fusionne les overlays de `paths`. Chaque overlay est lu avec le dico complet de
    SON module (hierarchie des zones + definitions de repli), jamais avec celui d'un
    autre module. Rend (carte, dico complets sans colonnes extraites)."""
    texts = {os.path.basename(p).lower(): read_text(p) for p in paths}
    merged = {}
    skipped = []
    for p in paths:
        base = os.path.basename(p).lower()
        text = texts[base]
        if not is_surcharge_dico(text):
            skipped.append(os.path.basename(p))
            continue
        comp = texts.get(companion_name(p) or "")
        zones = {}
        for t in ([comp] if comp else []) + [text]:
            for k, (name, children) in parse_container_parents(t).items():
                zones[k] = (zones[k][0], zones[k][1] + children) if k in zones else (name, children)
        tables = parse_surcharge_dico(text, build_parents(zones),
                                      parse_champ_defs(comp) if comp else None)
        for key, entry in tables.items():
            tgt = merged.setdefault(key, {"table": entry["table"], "columns": [], "masked": []})
            for col in entry["columns"]:
                if not any(c["sql_col"].lower() == col["sql_col"].lower()
                           for c in tgt["columns"]):
                    tgt["columns"].append(col)
            for m in entry["masked"]:
                if m not in tgt["masked"]:
                    tgt["masked"].append(m)
    return merged, skipped


# ---- parsing des INSERT ----------------------------------------------------

def mask_sql(text):
    """Copie de `text`, de MEME longueur, ou le contenu des commentaires (`--`, `/* */`) et
    des chaines `'...'` est remplace par des espaces. Les retours a la ligne sont conserves :
    offsets et numeros de ligne restent ceux du texte d'origine. Un `insert into` en commentaire
    ou dans une chaine n'est pas un INSERT, et un `);` dans une chaine ne termine pas un tuple.
    """
    out = list(text)
    n = len(text)

    def blanchir(debut, fin):
        for k in range(debut, min(fin, n)):
            if text[k] not in "\r\n":
                out[k] = " "

    i = 0
    while i < n:
        if text[i] == "'":
            j = text.find("'", i + 1)
            j = n if j == -1 else j
            blanchir(i + 1, j)  # `''` = deux chaines collees : meme resultat
            i = j + 1
        elif text.startswith("--", i):
            j = i
            while j < n and text[j] not in "\r\n":
                j += 1
            blanchir(i, j)
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            blanchir(i, j)
            i = j
        else:
            i += 1
    return "".join(out)


RE_INSERT_COLS = re.compile(
    r"(?is)insert\s+(?:into\s+)?(?P<table>[A-Za-z0-9_\.\[\]\x22]+)\s*\((?P<cols>[^)]*)\)"
)
RE_INSERT_NOCOLS = re.compile(
    r"(?is)insert\s+(?:into\s+)?(?P<table>[A-Za-z0-9_\.\[\]\x22]+)\s+values\b"
)


def norm_table(raw):
    return raw.split(".")[-1].strip().strip('[]"').upper()


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def find_inserts(text):
    """Retourne [{table, cols:set|None, line, has_cols}] pour chaque INSERT."""
    out = []
    text = mask_sql(text)
    for m in RE_INSERT_COLS.finditer(text):
        cols = {c.strip().strip('[]"').upper()
                for c in m.group("cols").split(",") if c.strip()}
        out.append({"table": norm_table(m.group("table")), "cols": cols,
                    "line": line_of(text, m.start()), "has_cols": True})
    for m in RE_INSERT_NOCOLS.finditer(text):
        out.append({"table": norm_table(m.group("table")), "cols": None,
                    "line": line_of(text, m.start()), "has_cols": False})
    out.sort(key=lambda x: x["line"])
    return out


def check_insert(insert, overload_map):
    """Verdict d'un INSERT face a la map de surcharge."""
    entry = overload_map.get(insert["table"])
    if not entry:
        return {"verdict": "ok", "missing": []}
    if not insert["has_cols"]:
        # insert sans liste de colonnes : valeurs positionnelles -> cassera aussi
        return {"verdict": "plante_sans_colonnes", "missing": entry["columns"]}
    missing = [c for c in entry["columns"]
               if c["sql_col"].upper() not in insert["cols"]]
    if missing:
        return {"verdict": "plante", "missing": missing}
    return {"verdict": "ok", "missing": []}


# ---- orchestration ----------------------------------------------------------

def index_dir(objets_std):
    """Index {nom_fichier_lower: chemin} du dossier des objets std."""
    idx = {}
    if objets_std and os.path.isdir(objets_std):
        for name in os.listdir(objets_std):
            idx[name.lower()] = os.path.join(objets_std, name)
    return idx


def analyze_script(path, overload_map):
    text = read_text(path)
    inserts = find_inserts(text)
    results = []
    risk = 0
    for ins in inserts:
        verdict = check_insert(ins, overload_map)
        if verdict["verdict"] != "ok":
            risk += 1
        results.append({
            "table": ins["table"],
            "line": ins["line"],
            "has_cols": ins["has_cols"],
            "verdict": verdict["verdict"],
            "missing": verdict["missing"],
        })
    return results, risk


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Detection des INSERT plantant a la migration")
    parser.add_argument("--plan", default=None, help="plan.json (build_migration_plan.py)")
    parser.add_argument("--script", default=None, help="Un seul fichier .sql a verifier")
    parser.add_argument("--objets-std", default=None,
                        help="Dossier des objets std de la version finale")
    parser.add_argument("--dico-dir", default=None,
                        help="Dossier des dico de surcharge du projet (*.dhsd)")
    parser.add_argument("--dico", action="append", default=[],
                        help="Fichier dico de surcharge precis (repetable)")
    parser.add_argument("--out", default=None, help="Ecrire un rapport markdown")
    parser.add_argument("--json-out", default=None,
                        help="Ecrire le rapport JSON (UTF-8) dans ce fichier")
    args = parser.parse_args()

    # dico de surcharge
    dico_paths = list(args.dico)
    if args.dico_dir:
        dico_paths += sorted(glob.glob(os.path.join(args.dico_dir, "*.dhsd")))
    if not dico_paths:
        print("Erreur : fournir --dico-dir ou --dico", file=sys.stderr)
        sys.exit(1)
    overload_map, skipped = merge_dicos(dico_paths)

    warnings = []
    if skipped:
        warnings.append(
            f"{len(skipped)} dico complet(s) sans colonne extraite (pas de [TABLEU], donc "
            f"pas un overlay de surcharge ; lus seulement pour les sous-zones et les "
            f"definitions de leur module) : {', '.join(skipped)}"
        )
    for overlay, comp in missing_companions(dico_paths):
        warnings.append(
            f"{overlay} : dico complet du meme module ({comp}) absent -- une sous-zone ou "
            f"une definition declaree seulement la ne sera pas lue (une sous-zone non "
            f"rattachee sort sous un faux nom de table)"
        )
    scripts_report = []

    if args.script:
        if not os.path.isfile(args.script):
            print(f"Erreur : script introuvable : {args.script}", file=sys.stderr)
            sys.exit(1)
        results, risk = analyze_script(args.script, overload_map)
        scripts_report.append({
            "version": None, "ordre": None,
            "script": os.path.basename(args.script),
            "path": os.path.abspath(args.script), "found": True,
            "inserts": results, "risk_count": risk,
        })
    elif args.plan:
        with open(args.plan, "r", encoding="utf-8") as f:
            plan = json.load(f)
        idx = index_dir(args.objets_std)
        if not idx:
            warnings.append("Dossier objets std vide ou absent : scripts non localises.")
        for s in plan.get("scripts", []):
            path = idx.get(s["script"].lower())
            if not path:
                scripts_report.append({**s, "path": None, "found": False,
                                       "inserts": [], "risk_count": 0})
                warnings.append(f"Script absent du dossier objets std : {s['script']}")
                continue
            results, risk = analyze_script(path, overload_map)
            scripts_report.append({**s, "path": path, "found": True,
                                   "inserts": results, "risk_count": risk})
    else:
        print("Erreur : fournir --plan ou --script", file=sys.stderr)
        sys.exit(1)

    inserts_total = sum(len(s["inserts"]) for s in scripts_report)
    inserts_risk = sum(s["risk_count"] for s in scripts_report)
    low_conf = any(
        not c["default_confident"]
        for s in scripts_report for ins in s["inserts"]
        for c in ins["missing"] if ins["verdict"] != "ok"
    )

    report = {
        "summary": {
            "scripts_total": len(scripts_report),
            "scripts_found": sum(1 for s in scripts_report if s["found"]),
            "scripts_missing": sum(1 for s in scripts_report if not s["found"]),
            "inserts_total": inserts_total,
            "inserts_risk": inserts_risk,
            "tables_overloaded": len(overload_map),
            "low_confidence_defaults": low_conf,
        },
        "overloaded_tables": {
            k: [c["sql_col"] for c in v["columns"]] for k, v in overload_map.items()
        },
        "scripts": scripts_report,
        "warnings": warnings,
    }

    payload = json.dumps(report, indent=2, ensure_ascii=False)
    print(payload)
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as f:
            f.write(payload + "\n")
    if args.out:
        write_markdown(args.out, report, overload_map)

    sys.exit(3 if inserts_risk else 0)


def write_markdown(out, report, overload_map):
    s = report["summary"]
    lines = [
        "# Rapport - controle surcharge des scripts SQL de migration",
        "",
        f"- Scripts analyses : **{s['scripts_total']}** "
        f"({s['scripts_found']} trouves, {s['scripts_missing']} manquants)",
        f"- INSERT analyses : **{s['inserts_total']}**",
        f"- INSERT a risque : **{s['inserts_risk']}**",
        f"- Tables surchargees connues : **{s['tables_overloaded']}**",
    ]
    if s["low_confidence_defaults"]:
        lines.append("- ⚠ Certaines colonnes ont un type indecodable / defaut incertain "
                     "(a verifier manuellement).")
    lines.append("")

    risky = [sc for sc in report["scripts"] if sc["risk_count"]]
    if risky:
        lines.append("## Scripts a risque")
        lines.append("")
        for sc in risky:
            head = sc["script"]
            if sc.get("version"):
                head += f"  (version {sc['version']}, ordre {sc.get('ordre')})"
            lines.append(f"### {head}")
            if sc.get("path"):
                lines.append(f"`{sc['path']}`")
            lines.append("")
            lines.append("| Ligne | Table | Verdict | Colonnes manquantes (col = defaut) |")
            lines.append("|------|-------|---------|-------------------------------------|")
            for ins in sc["inserts"]:
                if ins["verdict"] == "ok":
                    continue
                cols = ", ".join(
                    f"{c['sql_col']} = {c['default'] if c['default'] is not None else '?'}"
                    + ("" if c["default_confident"] else " ⚠")
                    for c in ins["missing"]
                )
                lines.append(f"| {ins['line']} | {ins['table']} | {ins['verdict']} | {cols} |")
            lines.append("")

    if report["warnings"]:
        lines.append("## Avertissements")
        for w in report["warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("## Tables surchargees prises en compte")
    for k, v in sorted(overload_map.items()):
        cols = ", ".join(c["sql_col"] for c in v["columns"])
        lines.append(f"- **{v['table']}** ({k}) : {cols}")
    lines.append("")

    masques = [(v["table"], v["masked"]) for _k, v in sorted(overload_map.items())
               if v.get("masked")]
    if masques:
        lines.append("## Champs de zone u masques SQL (4e parametre de Flags = o) : pas des colonnes")
        for t, ms in masques:
            lines.append(f"- **{t}** : {', '.join(ms)}")
        lines.append("")

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
