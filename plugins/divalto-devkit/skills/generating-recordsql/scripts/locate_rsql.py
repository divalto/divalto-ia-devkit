#!/usr/bin/env python3
"""Trouver le bon RecordSql : qui lit une table, qui le consomme, qui le surcharge.

Lit les SOURCES, jamais les objets compiles : les .dhsq des racines donnees (les sources livrees du
standard, puis le workspace du partenaire), et les consommateurs -- le [enregistrements] d'un masque
(`"<x>.dhoq",,<nom>,<instance>,...`), les declarations `RecordSql "<x>.dhoq" <nom> [<instance>]` du
code (.dhsp, .dhsf, .dhsi, .dhse), les macros `Define ... = RecordSql ...` a part (le vrai consommateur
est l'endroit ou elles se developpent). Tout se compare sans casse : le compilateur l'ignore.

Une surcharge se reconnait a l'attribut `OverWrite=` de son <DictionarySql>, jamais a un nom en `u`
(deux fichiers du standard X.13 finissent ainsi sans en etre). Une base peut declarer dans
`OverWrittenBy=` une surcharge qui n'existe pas : c'est permis (documentation Divalto), l'outil dit
seulement « surcharge declaree, absente des racines lues ». Les fichiers de RecordSql de Divalto Search
(en-tete « RecordSQL pour Divalto Search ») servent a l'indexation de la recherche, hors du code et
des ecrans : un RecordSql sans consommateur y est utilise, et l'outil le dit.

Usage :
  py locate_rsql.py --table ART --source-root <sources livrees> [--source-root <workspace>] [--json]
  py locate_rsql.py --recordsql gtrsart.dhoq:Article --source-root <...> [--source-root <...>] [--json]
--table : les RecordSql qui lisent la table (FROM ou jointure), leurs consommateurs, leurs surcharges.
--recordsql : la definition du RecordSql et ce que porte chaque surcharge (des ajouts, et les seules
modifications que la documentation autorise), et tous ses consommateurs -- la liste a corriger avant de le renommer.
Code de retour : 0 trouve ; 1 rien trouve ; 2 racine illisible ou argument invalide.
"""
import argparse
import json
import os
import re
import sys

RE_DICT = re.compile(r"<DictionarySql\b([^>]*)>", re.I)
RE_RS = re.compile(r"<RecordSql\b([^>]*)>", re.I)
RE_NAME = re.compile(r"\bName\s*=\s*['\"]?(\w+)", re.I)
RE_OWB = re.compile(r"\boverwrittenby\s*=\s*['\"]?([\w.\-]+)", re.I)
RE_OW = re.compile(r"\boverwrite\s*=\s*['\"]?([\w.\-]+)", re.I)
RE_FROM = re.compile(r"^\s*<FROM\b[^>]*>", re.I)
RE_JOIN = re.compile(r"^\s*<(?:LEFT|RIGHT|INNER|FULL|OUTER|CROSS)?\s*JOIN\b[^>]*>", re.I)
RE_ENR = re.compile(r"^\s*\"([^\"]+\.dhoq)\"\s*,[^,]*,\s*(\w+)\s*,\s*([^,]+?)\s*,", re.I)
# Guillemets facultatifs autour du fichier : 1 130 declarations `RecordSql <x>.dhoq <nom>` des .dhsp du
# standard X.13 s'ecrivent sans (#551) -- les exiger faisait manquer ces consommateurs a la liste.
RE_DEFINE = re.compile(r"^\s*Define\s+(\w+)\s*=\s*RecordSql\s+['\"]?([\w.\-]+\.dhoq)['\"]?\s+(\w+)", re.I)
RE_DECL = re.compile(r"\bRecordSql\s+['\"]?([\w.\-]+\.dhoq)['\"]?\s+(\w+)(?:[ \t]+(\w+))?", re.I)
RE_SEARCH = re.compile(r"RecordSQL\s+pour\s+Divalto\s+Search", re.I)
RE_SECTION_DIVA = re.compile(r"^\s*\[(/?diva(?:_base)?)\]\s*$", re.I)
CODE_EXT = (".dhsp", ".dhsi", ".dhsf", ".dhse")


def sans_commentaire(ligne):
    """La ligne sans son commentaire DIVA : le premier `;` hors chaine et ce qui le suit."""
    quote = None
    for i, c in enumerate(ligne):
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == ";":
            return ligne[:i]
    return ligne


def lire(p):
    with open(p, "rb") as f:
        return f.read().decode("iso-8859-1").splitlines()


def fichiers(racines, exts):
    for r in racines:
        for d, _, fs in os.walk(r):
            for f in fs:
                if f.lower().endswith(exts):
                    yield os.path.join(d, f)


def table_de(ligne):
    """'ART' / 'ART AS X' / 'GTFDD.dhsd ART AS X' -> 'ART'."""
    t = ligne.split()
    if not t:
        return None
    if t[0].lower().endswith((".dhsd", ".dhfd")) and len(t) > 1:
        t = t[1:]
    return t[0].strip(",").upper()


def parse_dhsq(p):
    """-> (en-tete {overwrite, overwrittenby, divalto_search}, [RecordSql {nom, ligne, fin, from, join}])."""
    lignes = lire(p)
    entete = {"overwrite": None, "overwrittenby": None,
              "divalto_search": any(RE_SEARCH.search(l) for l in lignes[:15])}
    rs, cur, attendu = [], None, None
    for i, l in enumerate(lignes, 1):
        s = l.strip()
        if s.startswith(";"):
            continue
        m = RE_DICT.search(l)
        if m:
            mo, mb = RE_OW.search(m.group(1)), RE_OWB.search(m.group(1))
            entete["overwrite"] = mo.group(1).lower() if mo else None
            entete["overwrittenby"] = mb.group(1) if mb else None
        m = RE_RS.search(l)
        if m:
            if cur:
                cur["fin"] = i - 1
            mn = RE_NAME.search(m.group(1))
            cur = {"nom": mn.group(1) if mn else "?", "ligne": i, "fin": len(lignes), "from": [], "join": []}
            rs.append(cur)
            attendu = None
            continue
        if cur is None:
            continue
        if RE_FROM.match(l):
            attendu = "from"
            continue
        if RE_JOIN.match(l):
            attendu = "join"
            continue
        if attendu and s:
            t = table_de(s)
            if t and not t.startswith(("<", "(")):
                cur[attendu].append(t)
            attendu = None
    return entete, rs, lignes


def index(racines):
    """(definitions, consommations, sources : {nom de .dhsq en minuscules: chemin},
    parents : {<x>.dhoq: le .dhoq qu'il surcharge})."""
    defs, sources, parents = [], {}, {}
    for p in fichiers(racines, (".dhsq",)):
        entete, rs, lignes = parse_dhsq(p)
        base = os.path.splitext(os.path.basename(p))[0].lower()
        sources.setdefault(base, p)
        if entete["overwrite"]:
            parents[base + ".dhoq"] = entete["overwrite"]
        for r in rs:
            defs.append({"fichier": p, "dhoq": base + ".dhoq", "surcharge_de": entete["overwrite"],
                         "overwrittenby": entete["overwrittenby"],
                         "divalto_search": entete["divalto_search"],
                         "texte": [l.rstrip("\r") for l in lignes[r["ligne"] - 1:r["fin"]]], **r})
    conso = []
    for p in fichiers(racines, CODE_EXT):
        # Un masque : son [enregistrements] et son [diva] ; son [diva_base] est la copie figee du
        # standard -- compte a part, jamais parmi les consommateurs a corriger (comme le linter).
        masque, section = p.lower().endswith((".dhsf", ".dhsi")), None
        for i, l in enumerate(lire(p), 1):
            s = l.strip()
            if masque:
                m = RE_SECTION_DIVA.match(l)
                if m:
                    nom = m.group(1).lower()
                    section = None if nom.startswith("/") else nom
                    continue
                if s.startswith("[") and s.endswith("]") and section != "diva":
                    section = s[1:-1].lower()
                    continue
                if section == "enregistrements":
                    m = RE_ENR.match(l)
                    if m:
                        conso.append({"fichier": p, "ligne": i, "forme": "ecran ([enregistrements])",
                                      "dhoq": m.group(1).lower(), "nom": m.group(2),
                                      "instance": m.group(3), "copie_figee": False})
                    continue
                if section not in ("diva", "diva_base"):
                    continue
            if s.startswith(";"):
                continue
            code = sans_commentaire(l)
            figee = masque and section == "diva_base"
            m = RE_DEFINE.match(code)
            if m:
                conso.append({"fichier": p, "ligne": i, "forme": "macro (Define %s)" % m.group(1),
                              "dhoq": m.group(2).lower(), "nom": m.group(3), "instance": None,
                              "copie_figee": figee})
                continue
            for m in RE_DECL.finditer(code):
                conso.append({"fichier": p, "ligne": i, "forme": "code (RecordSql)",
                              "dhoq": m.group(1).lower(), "nom": m.group(2), "instance": m.group(3),
                              "copie_figee": figee})
    return defs, conso, sources, parents


def ancetres(dhoq, parents):
    """Les .dhoq que `dhoq` surcharge, sur plusieurs niveaux (un consommateur nomme la base)."""
    res, vus = [], {dhoq}
    while dhoq in parents and parents[dhoq] not in vus:
        dhoq = parents[dhoq]
        vus.add(dhoq)
        res.append(dhoq)
    return res


def surcharges_de(defs, d, parents):
    """Les definitions de meme nom dans les surcharges de `d`, sur plusieurs niveaux -- un niveau qui
    ne redefinit pas le nom n'interrompt pas la chaine des fichiers."""
    nom = d["nom"].lower()
    return [o for o in defs if o is not d and o["nom"].lower() == nom
            and d["dhoq"] in ancetres(o["dhoq"], parents)]


def etat_surcharge(d, sources):
    """« presente », « absente des racines lues » ou None (la base n'en declare aucune)."""
    if not d["overwrittenby"]:
        return None
    nom = os.path.splitext(os.path.basename(d["overwrittenby"]))[0].lower()
    return "presente" if nom in sources else "absente des racines lues"


def decrire(d, defs, conso, sources, parents):
    sur = surcharges_de(defs, d, parents)
    # Un consommateur nomme la base, jamais la surcharge : on cherche aussi sous les .dhoq surcharges.
    cles = {d["dhoq"]} | {s["dhoq"] for s in sur} | set(ancetres(d["dhoq"], parents))
    cs = [c for c in conso if c["dhoq"] in cles and c["nom"].lower() == d["nom"].lower()]
    return {"fichier": d["fichier"], "ligne": d["ligne"], "recordsql": d["nom"], "dhoq": d["dhoq"],
            "surcharge_de": d["surcharge_de"], "divalto_search": d["divalto_search"],
            "overwrittenby": d["overwrittenby"], "surcharge": etat_surcharge(d, sources),
            "surcharges": [{"fichier": s["fichier"], "ligne": s["ligne"], "texte": s["texte"]} for s in sur],
            "consommateurs": [{k: c[k] for k in ("fichier", "ligne", "forme", "instance")}
                              for c in cs if not c["copie_figee"]],
            "copies_figees": sum(1 for c in cs if c["copie_figee"]),
            "texte": d["texte"]}


def pour_table(defs, conso, sources, parents, table):
    table = table.upper()

    def roles_de(d):
        return ({"from"} if table in d["from"] else set()) | ({"join"} if table in d["join"] else set())

    lisent = [d for d in defs if table in d["from"] or table in d["join"]]
    retenus = {(d["dhoq"], d["nom"].lower()) for d in lisent}
    res = []
    for d in lisent:
        # Une surcharge dont un ancetre de meme nom lit aussi la table est listee sous lui (hors
        # boucle de surcharges, ou chacun serait l'ancetre de l'autre).
        if any((a, d["nom"].lower()) in retenus and d["dhoq"] not in ancetres(a, parents)
               for a in ancetres(d["dhoq"], parents)):
            continue
        r = decrire(d, defs, conso, sources, parents)
        roles = set(roles_de(d))
        for s in surcharges_de(defs, d, parents):
            roles |= roles_de(s)
        res.append(dict(r, role=[x for x in ("from", "join") if x in roles]))
    return res


def pour_recordsql(defs, conso, sources, parents, dhoq, nom):
    """Les definitions de BASE de ce RecordSql (une surcharge se lit sous sa base). Un RecordSql que
    seule une surcharge definit se trouve aussi par la base, que ses consommateurs nomment."""
    meme = [d for d in defs if d["nom"].lower() == nom.lower()]
    sous_base = [d for d in meme if dhoq in ancetres(d["dhoq"], parents)]
    trouves = [d for d in meme if d["dhoq"] == dhoq and not d["surcharge_de"]] or \
              [d for d in meme if d["dhoq"] == dhoq] or \
              [d for d in sous_base
               if not any(o["dhoq"] in ancetres(d["dhoq"], parents) for o in sous_base)]
    return [decrire(d, defs, conso, sources, parents) for d in trouves]


def ligne_consommateurs(r):
    if r["consommateurs"]:
        return "consommateurs : %d" % len(r["consommateurs"])
    if r["divalto_search"]:
        return ("aucun consommateur dans le code ni les ecrans -- fichier de Divalto Search : utilise "
                "par l'indexation de la recherche, a garder")
    return "aucun consommateur trouve dans les sources lues"


def afficher(r, complet):
    sur = " (surcharge de %s)" % r["surcharge_de"] if r["surcharge_de"] else ""
    role = " [%s]" % "/".join(r["role"]) if r.get("role") else ""
    print("%s%s  %s  %s:%d%s" % (r["recordsql"], role, r["dhoq"], r["fichier"], r["ligne"], sur))
    if r["surcharge"]:
        print("    surcharge declaree (%s) : %s" % (r["overwrittenby"], r["surcharge"]))
    for s in r["surcharges"]:
        print("    surcharge : %s:%d" % (s["fichier"], s["ligne"]))
    print("    " + ligne_consommateurs(r))
    for c in r["consommateurs"] if complet else r["consommateurs"][:5]:
        inst = " instance %s" % c["instance"] if c["instance"] else ""
        print("      <- %s:%d  %s%s" % (c["fichier"], c["ligne"], c["forme"], inst))
    if r["copies_figees"]:
        print("    + %d declaration(s) dans un [diva_base] ecartee(s) : copie figee du standard"
              % r["copies_figees"])
    if complet:
        titre = ("definition de base" if not r["surcharge_de"] else
                 "definition dans la surcharge de %s" % r["surcharge_de"])
        print("    == %s (%s:%d)" % (titre, r["fichier"], r["ligne"]))
        for l in r["texte"]:
            print("    | " + l)
        for s in r["surcharges"]:
            print("    == porte par la surcharge (%s:%d)" % (s["fichier"], s["ligne"]))
            for l in s["texte"]:
                print("    | " + l)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Quels RecordSql lisent une table, qui les consomme, qui les "
                                             "surcharge (sources seulement, casse ignoree).")
    ap.add_argument("--source-root", action="append", required=True,
                    help="racine a lire (repetable) : les sources livrees du standard, le workspace")
    groupe = ap.add_mutually_exclusive_group(required=True)
    groupe.add_argument("--table", help="table SQL lue en FROM ou en jointure")
    groupe.add_argument("--recordsql", metavar="X.DHOQ:NOM",
                        help="un RecordSql : sa definition, ses surcharges, tous ses consommateurs")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    for r in a.source_root:
        if not os.path.isdir(r):
            print("Erreur : racine illisible : %s" % r, file=sys.stderr)
            return 2
    defs, conso, sources, parents = index(a.source_root)
    if a.table:
        res = pour_table(defs, conso, sources, parents, a.table)
        vide = "Aucun RecordSql ne lit la table %s dans les racines lues." % a.table.upper()
    else:
        if ":" not in a.recordsql:
            print("Erreur : --recordsql attend <fichier>.dhoq:<nom>", file=sys.stderr)
            return 2
        dhoq, nom = a.recordsql.rsplit(":", 1)
        dhoq = os.path.basename(dhoq).lower()
        if not dhoq.endswith(".dhoq"):
            dhoq += ".dhoq"
        res = pour_recordsql(defs, conso, sources, parents, dhoq, nom)
        base = os.path.splitext(dhoq)[0]
        vide = ("Definition introuvable en source : %s.dhsq n'est dans aucune racine lue -- donner les "
                "sources livrees en --source-root." % base if base not in sources else
                "Aucun RecordSql %s dans %s." % (nom, sources[base]))
    if a.json:
        print(json.dumps({"resultats": res, "message": None if res else vide}, ensure_ascii=False, indent=1))
    elif not res:
        print(vide)
    else:
        for r in res:
            afficher(r, complet=bool(a.recordsql))
    return 0 if res else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    sys.exit(main())
