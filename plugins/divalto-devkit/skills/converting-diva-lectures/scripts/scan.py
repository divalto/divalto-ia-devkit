# -*- coding: utf-8 -*-
"""Phase 1 : reperage des lectures a convertir et generation des requetes diva-mcp.

  py scan.py --src <sources_specifiques> --out <dossier_travail> --version-source <v>
             [--extensions dhsp,dhsf,dhsi] [--exclude _base.]

Produit dans <dossier_travail> :
  besoins.json               tables Lectab, entites seek_, entites Rewrite_, helpers locaux
  requetes_mcp.json          requetes Cypher a executer sur diva-mcp, version CIBLE
  requetes_mcp_source.json   requetes Cypher a executer sur diva-mcp, version SOURCE (signatures des
                             seek_ / Rewrite_ du lot, constantes de table) ; absent si la version
                             source a des signatures figees (reference/signatures, versions
                             anterieures a X.7) ou si elle est inconnue
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import divaparse as dp  # noqa: E402
import regles as R  # noqa: E402

BATCH = 150


def iter_sources(src, exts, exclude):
    for dirpath, _, files in os.walk(src):
        for fn in sorted(files):
            ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if ext not in exts:
                continue
            if exclude and any(x.lower() in fn.lower() for x in exclude):
                continue
            yield os.path.join(dirpath, fn)


CONST_RE = re.compile(r"^\s*(?:public\s+)?(?:const|define)\s+(\w+)\s*=\s*(\d+)\b", re.I)


def local_constants(texts):
    """Constantes numeriques definies dans les sources du lot : {nom_minuscule: valeur}."""
    out = {}
    for lines in texts:
        for l in lines:
            if dp.is_comment_line(l):
                continue
            m = CONST_RE.match(dp.split_code_comment(l)[0])
            if m:
                out.setdefault(m.group(1).lower(), int(m.group(2)))
    return out


def scan(src, exts, exclude):
    local = set()
    files = list(iter_sources(src, exts, exclude))
    texts = {}
    for p in files:
        lines, _, _ = dp.read_file(p)
        texts[p] = lines
        local |= dp.defined_names(lines)
    tables, seeks, rewrites, hooks, consts = set(), set(), set(), set(), set()
    nb = {"lectab": 0, "seek": 0, "rewrite": 0}
    for p, lines in texts.items():
        for l in lines:
            if dp.is_comment_line(l):
                continue
            code = dp.split_code_comment(l)[0]
            if "lectab" not in local:
                for (s, op, e, nm) in dp.find_calls(code, r"lectab"):
                    nb["lectab"] += 1
                    if e:
                        args = dp.call_args(code, op, e)
                        if args and re.fullmatch(r"\d+", args[0].strip()):
                            tables.add(int(args[0]))
                        elif args and re.fullmatch(r"[A-Za-z_]\w*", args[0].strip()):
                            consts.add(args[0].strip().lower())
            for (s, op, e, nm) in dp.find_calls(code, r"seek_\w+"):
                if nm.lower() in local:
                    continue
                nb["seek"] += 1
                seeks.add(nm.lower()[5:])
            for (s, op, e, nm) in dp.find_calls(code, r"rewrite_\w+"):
                if nm.lower() not in local:
                    nb["rewrite"] += 1
                    rewrites.add(nm.lower()[8:])
            for (s, e, nm) in dp.find_bare_names(code, r"rewrite_\w+"):
                if nm.lower() not in local:
                    nb["rewrite"] += 1
                    rewrites.add(nm.lower()[8:])
    for n in local:
        m = re.match(r"(\w+)_rewrite_av$", n)
        if m:
            hooks.add(n)
    local_consts = local_constants(texts.values())
    for c in list(consts):
        if c in local_consts:
            tables.add(local_consts[c])
            consts.discard(c)
    return {"fichiers": len(files), "occurrences": nb, "tables": sorted(tables),
            "constantes_table": sorted(consts),
            "entites_seek": sorted(seeks), "entites_maj": sorted(rewrites),
            "hooks_rewrite_av": sorted(hooks), "helpers_locaux": sorted(local)}


def needed_names(b):
    fn, libs = set(), set()
    for t in b["tables"]:
        s = "t%03d" % t
        fn |= {"give_" + s, "find_" + s, "get_%s_lib" % s, "get_%s_record" % s}
        libs.add("get_%s_lib" % s)
    for e in b["entites_seek"]:
        fn |= {"seek_" + e, "give_" + e, "load_%s_record" % e, "rewrite_" + e}
        d = R.SEEK_DISPARUS.get(e, {})
        if d.get("cible"):
            fn.add(d["cible"])
    for e in b["entites_maj"]:
        fn |= {"rewrite_" + e, "load_%s_record" % e, "seek_" + e}
    return sorted(fn), sorted(libs)


def signatures_figees(version):
    """Chemin des signatures figees d'une version anterieure a X.7 (absente de diva-mcp), ou None.
    Une sous-version X.nL sans fichier propre prend celui de X.n (X.2b -> X.2)."""
    if not version or version.lower() == "inconnue":
        return None
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference", "signatures")
    for v in (version, re.sub(r"^(X\.\d+)[a-z]$", r"\1", version, flags=re.I)):
        p = os.path.join(base, v + ".json")
        if os.path.exists(p):
            return p
    return None


def source_names(b):
    """Noms dont la signature de la version source sert a la conversion (seek_ / Rewrite_ du lot)."""
    out = set()
    for e in b["entites_seek"]:
        out |= {"seek_" + e, "rewrite_" + e}
    for e in b["entites_maj"]:
        out |= {"seek_" + e, "rewrite_" + e}
    return sorted(out)


def _in(names):
    return "[" + ", ".join("'%s'" % n for n in names) + "]"


def mcp_queries(fn_names, alias_names, recordsql_names, lib_names, prefix="", const_names=()):
    """Requetes Cypher sur le schema mcp-1 de diva-mcp (une etiquette par noeud : Routine, Alias,
    Constant, Define). Les noms y gardent leur casse d'origine (`Give_ART`) : on compare toLower(nom)
    a la liste en minuscules -- `nom IN [...]` en minuscules ne rend rien. Les colonnes portent les noms
    que lit catalogue.from_mcp (`program` est le fichier, `Routine.file`, extension comprise : from_mcp
    la retire). Les noms restent ecrits en clair : catalogue.py les relit pour ne pas redemander en
    phase 2 ce qui a deja ete demande."""
    qs = []
    const_names = sorted(const_names)
    for i in range(0, len(const_names), BATCH):
        chunk = const_names[i:i + BATCH]
        qs.append({"fichier": "%sconsts_%02d.json" % (prefix, i // BATCH + 1),
                   "cypher": "MATCH (c:Constant) WHERE toLower(c.name) IN %s "
                             "RETURN DISTINCT c.name AS name, c.value AS value" % _in(chunk)})
    for i in range(0, len(fn_names), BATCH):
        chunk = fn_names[i:i + BATCH]
        qs.append({"fichier": "%sfunctions_%02d.json" % (prefix, i // BATCH + 1),
                   "cypher": "MATCH (f:Routine) WHERE toLower(f.name) IN %s AND f.kind IN ['function','procedure'] "
                             "RETURN f.file AS program, f.name AS name, f.kind AS obj_type, "
                             "f.visibility AS decla, f.params_raw AS args, f.return_type AS out_type" % _in(chunk)})
    for i in range(0, len(alias_names), BATCH):
        chunk = alias_names[i:i + BATCH]
        qs.append({"fichier": "%saliases_%02d.json" % (prefix, i // BATCH + 1),
                   "cypher": "MATCH (a:Alias)-[:ALIAS_OF]->(t:Routine) WHERE toLower(a.name) IN %s "
                             "RETURN a.file AS program, a.name AS name, t.name AS target, "
                             "t.file AS target_program, t.params_raw AS args" % _in(chunk)})
    # Une Declaration_<RS> du standard est un Define (`Define Declaration_EntetePiece = RecordSql
    # 'gtrspce.dhoq' EntetePiece`, gttcficsql). Les Record `recordsql` de meme nom sont des copies locales
    # a un programme (a5pmswedc), qu'il ne faut pas inclure ; dans un programme protege, la valeur du
    # Define est masquee et la copie ne remonte pas non plus.
    for i in range(0, len(recordsql_names), BATCH):
        chunk = recordsql_names[i:i + BATCH]
        qs.append({"fichier": "%srecordsql_%02d.json" % (prefix, i // BATCH + 1),
                   "cypher": "MATCH (d:Define) WHERE toLower(d.name) IN %s AND toLower(d.value) STARTS WITH 'recordsql' "
                             "RETURN DISTINCT d.file AS program, d.name AS name" % _in(chunk)})
    for i in range(0, len(lib_names), BATCH):
        chunk = lib_names[i:i + BATCH]
        qs.append({"fichier": "%slibs_%02d.json" % (prefix, i // BATCH + 1),
                   "cypher": "MATCH (f:Routine) WHERE toLower(f.name) IN %s AND f.kind = 'function' "
                             "RETURN f.file AS program, f.name AS name, "
                             "substring(f.body, 0, 300) AS body" % _in(chunk)})
    return qs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--extensions", default="dhsp,dhsf,dhsi")
    ap.add_argument("--exclude", default="_base.")
    ap.add_argument("--version-source", required=True,
                    help="version d'origine des sources (ex. X.3, X.9, 7.5f) ou 'inconnue' : signatures figees "
                         "avant X.7, requetes diva-mcp a partir de X.7")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON non ASCII (accents des sources)
    os.makedirs(a.out, exist_ok=True)
    exts = {x.strip().lower() for x in a.extensions.split(",") if x.strip()}
    excl = [x for x in a.exclude.split(",") if x]
    b = scan(a.src, exts, excl)
    ref = signatures_figees(a.version_source)
    if ref:
        sc = json.load(open(ref, encoding="utf-8")).get("consts", {})
        for c in list(b["constantes_table"]):
            if len(sc.get(c, [])) == 1:
                b["tables"] = sorted(set(b["tables"]) | {sc[c][0]})
                b["constantes_table"].remove(c)
    fn, libs = needed_names(b)
    b["noms_a_resoudre"] = fn
    json.dump(b, open(os.path.join(a.out, "besoins.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    qs = mcp_queries(fn, fn, [], libs, const_names=b["constantes_table"])
    json.dump(qs, open(os.path.join(a.out, "requetes_mcp.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    # Version source : signatures figees (avant X.7), sinon interrogee en direct dans diva-mcp.
    qs_src, src_path = [], os.path.join(a.out, "requetes_mcp_source.json")
    if ref:
        source = "signatures figees : " + os.path.basename(ref)
    elif a.version_source.lower() == "inconnue":
        source = "inconnue"
    else:
        sn = source_names(b)
        qs_src = mcp_queries(sn, sn, [], [], prefix="src_", const_names=b["constantes_table"])
        source = "diva-mcp"
    if qs_src:
        json.dump(qs_src, open(src_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    elif os.path.exists(src_path):
        os.remove(src_path)
    print(json.dumps({"status": "ok", "fichiers": b["fichiers"], "occurrences": b["occurrences"],
                      "tables": len(b["tables"]), "entites_seek": len(b["entites_seek"]),
                      "entites_maj": len(b["entites_maj"]), "hooks_rewrite_av": b["hooks_rewrite_av"],
                      "noms_a_resoudre": len(fn), "requetes": len(qs),
                      "version_source": source, "requetes_source": len(qs_src)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
