# -*- coding: utf-8 -*-
"""Catalogue de la version cible (et optionnellement source) des fonctions ERP.

Deux modes de construction, meme format de sortie :

  1. A partir des resultats bruts des requetes diva-mcp (mode normal) :
       py catalogue.py --mcp-dir <dossier_resultats> --version X.13 --out catalogue.json
     Le dossier contient les reponses JSON des requetes generees par scan.py,
     enregistrees telles quelles : functions_*.json, aliases_*.json,
     recordsql_*.json, libs_*.json.

  2. A partir du pack de sources livre de la version cible (repli sans diva-mcp) :
       py catalogue.py --from-sources "<pack de sources X.13>" --version X.13 --out cat.json
     Les programmes livres seulement compiles (.dhop) n'y figurent pas.

Option --besoins besoins.json : liste les noms de phase 2 (RecordSql des entites
a mettre a jour) encore absents du catalogue et ecrit les requetes a lancer.

Format :
{ "version": "X.13", "origine": "...",
  "functions": { "<nom_minuscule>": [ {program, name, obj_type, decla, args, out_type} ] },
  "aliases":   { "<nom_minuscule>": [ {program, target, target_program, args} ] },
  "recordsql": { "<nom_minuscule>": [ "<program>" ] },
  "libfield":  { "get_t017_lib": "Lib" } }
"""
import argparse
import ast
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import divaparse as dp  # noqa: E402

LIB_RE = re.compile(r"freturn\s*\(\s*(?:TranslateData\s*\()?\s*RS_\w+\.(\w+)\s*\)?\s*\)", re.I)


def parse_args_field(v):
    """Le MCP renvoie args sous forme de texte "['&depo', 'ctrEtb']"."""
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v]
    try:
        r = ast.literal_eval(v)
        return [str(x) for x in r] if isinstance(r, (list, tuple)) else []
    except Exception:
        return [a.strip(" '\"") for a in str(v).strip("[]").split(",") if a.strip()]


def empty(version, origine):
    return {"version": version, "origine": origine, "functions": {}, "aliases": {},
            "recordsql": {}, "libfield": {}, "consts": {}}


def programme(v):
    """Nom de programme sans extension, en minuscules. Le schema mcp-1 donne le fichier (`Routine.file`,
    `gttmchkart.dhsp`) ; la suite attend le nom nu, dont elle fait `Module "<nom>.dhop"` et
    `Include "<nom>.dhsp"`, et sur lequel elle reconnait les includes `tcficsql`."""
    p = (v or "").strip().lower()
    return os.path.splitext(p)[0] if re.search(r"\.dh\w+$", p) else p


def add_fn(cat, program, name, obj_type, decla, args, out_type):
    key = name.lower()
    lst = cat["functions"].setdefault(key, [])
    e = {"program": programme(program), "name": name, "obj_type": obj_type,
         "decla": decla, "args": args, "out_type": out_type}
    if e not in lst:
        lst.append(e)


# ------------------------------------------------------------------ mode MCP
def load_json_any(path):
    txt = open(path, encoding="utf-8-sig").read().strip()
    data = json.loads(txt)
    if isinstance(data, dict):
        for k in ("result", "results", "records", "data"):
            if isinstance(data.get(k), list):
                return data[k]
        return [data]
    return data


def from_mcp(mcp_dir, version):
    cat = empty(version, "diva-mcp")
    for f in sorted(glob.glob(os.path.join(mcp_dir, "*functions_*.json"))):
        for r in load_json_any(f):
            if not r.get("name"):
                continue
            # mcp-1 garde la casse du type de retour (`Int`) : en minuscules, comme le mode sources
            add_fn(cat, r.get("program"), r["name"], r.get("obj_type"), r.get("decla"),
                   parse_args_field(r.get("args")), (r.get("out_type") or "").lower() or None)
    for f in sorted(glob.glob(os.path.join(mcp_dir, "*aliases_*.json"))):
        for r in load_json_any(f):
            if not r.get("name"):
                continue
            lst = cat["aliases"].setdefault(r["name"].lower(), [])
            e = {"program": programme(r.get("program")), "target": r.get("target"),
                 "target_program": programme(r.get("target_program")),
                 "args": parse_args_field(r.get("args"))}
            if e not in lst:
                lst.append(e)
    for f in sorted(glob.glob(os.path.join(mcp_dir, "*recordsql_*.json"))):
        for r in load_json_any(f):
            if not r.get("name"):
                continue
            lst = cat["recordsql"].setdefault(r["name"].lower(), [])
            p = programme(r.get("program"))
            if p not in lst:
                lst.append(p)
    for f in sorted(glob.glob(os.path.join(mcp_dir, "*consts_*.json"))):
        for r in load_json_any(f):
            v = str(r.get("value") or "").strip()
            if r.get("name") and re.fullmatch(r"\d+", v):
                lst = cat["consts"].setdefault(r["name"].lower(), [])
                if int(v) not in lst:
                    lst.append(int(v))
    for f in sorted(glob.glob(os.path.join(mcp_dir, "*libs_*.json"))):
        for r in load_json_any(f):
            m = LIB_RE.search(r.get("body") or r.get("head") or "")
            if r.get("name") and m:
                cat["libfield"][r["name"].lower()] = m.group(1)
    return cat


# -------------------------------------------------------------- mode sources
ALIAS_RE = re.compile(r"^\s*(?:public\s+)?alias\s+(\w+)\s+(\w+)\s*$", re.I)
DECL_RE = re.compile(r"^\s*define\s+(declaration_\w+)\s*=\s*recordsql\b", re.I)
CONST_RE = re.compile(r"^\s*(?:public\s+)?(?:const|define)\s+(c_tab\w*)\s*=\s*(\d+)\b", re.I)
HDR_RE = re.compile(r"^\s*(public\s+)?(function|procedure)\s+(.*)$", re.I)


def from_sources(root, version):
    cat = empty(version, "sources:" + root)
    pending_alias = []
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if not fn.lower().endswith(".dhsp"):
                continue
            prog = os.path.splitext(fn)[0].lower()
            try:
                lines, _, _ = dp.read_file(os.path.join(dirpath, fn))
            except Exception:
                continue
            cur_lib = None
            for l in lines:
                if dp.is_comment_line(l):
                    continue
                code = dp.split_code_comment(l)[0]
                m = HDR_RE.match(code)
                if m:
                    kind = m.group(2).lower()
                    toks = re.match(r"^\s*(\w+)(?:\s+(\w+))?\s*(\(([^)]*)\))?", m.group(3))
                    if not toks:
                        continue
                    if toks.group(2):
                        out_type, name = toks.group(1), toks.group(2)
                    else:
                        out_type, name = None, toks.group(1)
                    args = [a.strip() for a in (toks.group(4) or "").split(",") if a.strip()]
                    add_fn(cat, prog, name, kind, "public" if m.group(1) else "local", args,
                           out_type.lower() if out_type else None)
                    cur_lib = name.lower() if re.match(r"get_t\d{3}_lib$", name, re.I) else None
                    continue
                if cur_lib:
                    lm = LIB_RE.search(code)
                    if lm:
                        cat["libfield"][cur_lib] = lm.group(1)
                        cur_lib = None
                    elif dp.END_RE.match(code):
                        cur_lib = None
                am = ALIAS_RE.match(code)
                if am:
                    pending_alias.append((prog, am.group(2), am.group(1)))
                cm = CONST_RE.match(code)
                if cm:
                    lst = cat["consts"].setdefault(cm.group(1).lower(), [])
                    if int(cm.group(2)) not in lst:
                        lst.append(int(cm.group(2)))
                dm = DECL_RE.match(code)
                if dm:
                    lst = cat["recordsql"].setdefault(dm.group(1).lower(), [])
                    if prog not in lst:
                        lst.append(prog)
    for prog, alias, target in pending_alias:
        tgt = resolve_fn(cat, target)
        lst = cat["aliases"].setdefault(alias.lower(), [])
        e = {"program": prog, "target": target,
             "target_program": tgt["program"] if tgt else prog,
             "args": tgt["args"] if tgt else []}
        if e not in lst:
            lst.append(e)
    return cat


# ---------------------------------------------------------------- resolution
def resolve_fn(cat, name, want_public=True):
    """Meilleure definition d'une fonction (ou d'un alias) dans le catalogue.

    Retourne dict {program, name, args, decla, kind, ambiguous} ou None.
    Preference : publique, puis programme objet metier (*tmchk*), puis tri alpha.
    """
    key = name.lower()
    cands = []
    for e in cat.get("functions", {}).get(key, []):
        cands.append(dict(e, kind="function"))
    for a in cat.get("aliases", {}).get(key, []):
        cands.append({"program": a["program"], "name": name, "args": a.get("args", []),
                      "decla": "public", "kind": "alias", "target": a.get("target"),
                      "obj_type": "alias", "out_type": None})
    if not cands:
        return None
    pub = [c for c in cands if c.get("decla") == "public"]
    pool = pub if (pub or not want_public) else []
    if not pool:
        best = sorted(cands, key=lambda c: c["program"])[0]
        return dict(best, ambiguous=False, public=False)
    pool.sort(key=lambda c: (1 if c["program"].startswith("als_") else 0,
                             0 if "tmchk" in c["program"] else 1, c["program"]))
    best = dict(pool[0])
    best["ambiguous"] = len({c["program"] for c in pool}) > 1
    best["public"] = True
    return best


def exists_public(cat, name):
    r = resolve_fn(cat, name)
    return bool(r and r.get("public"))


def recordsql_program(cat, decl_name):
    """Fichier a inclure pour une Declaration_<RS>. Les declarations du standard vivent dans les includes
    <module>tcficsql ; un programme peut en definir une copie (X.13 : declaration_entetepiece aussi dans
    a5pmswedc) qu'il ne faut pas inclure."""
    lst = cat.get("recordsql", {}).get(decl_name.lower(), [])
    lst = sorted(lst, key=lambda p: (0 if p.endswith("tcficsql") else 1, 1 if p.startswith("als_") else 0, p))
    return lst[0] if lst else None


def load(path):
    return json.load(open(path, encoding="utf-8"))


# --------------------------------------------------------------- phase 2
def table_of_const(cat, name):
    vals = cat.get("consts", {}).get(name.lower(), [])
    return vals[0] if len(vals) == 1 else None


def phase2_names(cat, besoins):
    """Noms a resoudre en 2e passe : RecordSql des entites mises a jour, objets metier des
    tables designees par une constante (C_TABLE_xxx) resolue en 1re passe."""
    out = set()
    for c in besoins.get("constantes_table", []):
        v = table_of_const(cat, c)
        if v is not None:
            t = "t%03d" % v
            for n in ("give_" + t, "find_" + t, "get_%s_lib" % t, "get_%s_record" % t):
                if n not in cat["functions"]:
                    out.add(n)
    for e in besoins.get("entites_maj", []):
        lr = resolve_fn(cat, "load_%s_record" % e)
        if not lr or not lr["args"]:
            continue
        rs = lr["args"][0].lstrip("&").strip()
        for n in ("declaration_%s" % rs, "update_%s" % rs, "seek_%s" % rs):
            if n.lower() not in cat["functions"] and n.lower() not in cat["aliases"] \
                    and n.lower() not in cat["recordsql"]:
                out.add(n.lower())
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mcp-dir")
    ap.add_argument("--from-sources")
    ap.add_argument("--version", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--besoins", help="besoins.json produit par scan.py (calcul de la phase 2)")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON non ASCII (accents des sources)
    if bool(a.mcp_dir) == bool(a.from_sources):
        ap.error("indiquer --mcp-dir OU --from-sources")
    cat = from_mcp(a.mcp_dir, a.version) if a.mcp_dir else from_sources(a.from_sources, a.version)
    json.dump(cat, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    res = {"status": "ok", "out": a.out, "functions": len(cat["functions"]),
           "aliases": len(cat["aliases"]), "recordsql": len(cat["recordsql"]),
           "libfield": len(cat["libfield"])}
    if a.besoins:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from scan import mcp_queries  # noqa: E402
        b = json.load(open(a.besoins, encoding="utf-8"))
        names = phase2_names(cat, b)
        res["phase2_a_resoudre"] = names
        # Phase 2 deja jouee (reponses p2_* presentes) sans nouveau nom : ce qui reste n'existe pas dans la
        # cible ; le redemander ferait tourner la boucle sans fin.
        qpath = os.path.join(a.mcp_dir or "", "requetes_phase2.json")
        deja = set()
        if a.mcp_dir and os.path.exists(qpath) and glob.glob(os.path.join(a.mcp_dir, "p2_*.json")):
            for q in json.load(open(qpath, encoding="utf-8")):
                deja |= set(re.findall(r"'([a-z0-9_]+)'", q.get("cypher", "")))
        if names and deja and set(names) <= deja:
            res["phase2_introuvables"] = names
            names = []
        if names and a.mcp_dir:
            qs = mcp_queries(names, [n for n in names if n.startswith("update_")],
                             [n for n in names if n.startswith("declaration_")],
                             [n for n in names if re.match(r"get_t\d{3}_lib$", n)], prefix="p2_")
            qpath = os.path.join(a.mcp_dir, "requetes_phase2.json")
            json.dump(qs, open(qpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            res["requetes_phase2"] = qpath
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
