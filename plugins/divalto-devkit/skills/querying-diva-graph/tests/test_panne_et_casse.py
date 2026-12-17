#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le graphe tel qu'il est : panne partielle, echec a lire, noms en minuscules, proprietes reelles.

Chaque cas rejoue une situation vecue, mesuree sur le serveur diva-mcp (X.13, X.12, X.9) :
  * #659 / #661 -- une panne PARTIELLE jetait ce qui avait repondu (`partial` traite comme
    `unavailable`), une reponse d'erreur rangee telle quelle faisait planter la consolidation,
    et notee `[]` elle laissait le statut a `ok` ;
  * #663 -- le plugin fabriquait lui-meme la requete qui ne trouve rien : `callee.name =
    'MenuBoutonNote'`, alors que les noms du graphe sont en minuscules (0 majuscule mesuree) ;
    et un nom a soulignes (`Piece_Imprimer`) ne declenchait jamais la recherche d'appelants ;
    (2026-10-21 : sur le graphe courant, le `name` d'une `Routine` garde sa casse -- `Remplir_Wmtnt028` ;
    les trois gabarits d'appelants comparent les deux cotes en minuscules) ;
  * #956 -- `collect(...)[..10]` dans un WITH rend `null` : la recette `similar_entity` rendait
    une colonne toujours vide ; et une page affirmait que `get_schema` decrit `DbTable` ;
  * #662 -- aucune page ne disait quoi passer a `get_table_schema` ni comment s'en passer ;
  * #786 -- le message opaque « An error occurred invoking » vient d'arguments refuses : aucune
    page ne le disait, ni comment charger le schema d'un outil differe ;
  * #659 -- la verification apres installation testait par un outil en panne : une bonne cle
    passait pour mauvaise.

Les invariants balaient toutes les requetes Cypher LIVREES (gabarits `.cypher`, blocs de code des
pages, chaines des scripts) : aucune ne doit refaire l'une de ces erreurs ailleurs.

Lancer : py querying-diva-graph/tests/test_panne_et_casse.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
SCRIPT = os.path.join(SKILL, "scripts", "query_neo4j.py")
PIEGES = os.path.join(SKILL, "reference", "mcp-query-pitfalls.md")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def lancer(*args, entree=None):
    r = subprocess.run([sys.executable, "-B", SCRIPT] + list(args), capture_output=True, env=ENV)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def consolider(resultats, statut="ok"):
    with tempfile.TemporaryDirectory(prefix="zzqg_") as d:
        req = os.path.join(d, "request.json")
        res = os.path.join(d, "raw_results.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"type": "ticket", "keywords_techniques": []}, f)
        with open(res, "w", encoding="utf-8") as f:
            json.dump(resultats, f)
        rc, sortie, err = lancer("--mode", "consolidate", "--request", req, "--results", res,
                                 "--neo4j-status", statut, "--version", "X.13")
    return rc, (json.loads(sortie) if rc == 0 else {}), err


def generer(request):
    with tempfile.TemporaryDirectory(prefix="zzqg_") as d:
        req = os.path.join(d, "request.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump(request, f)
        rc, sortie, err = lancer("--mode", "generate", "--request", req)
    return json.loads(sortie)["queries"] if rc == 0 else []


# Les motifs s'appliquent a UNE requete (les blocs sont decoupes sur `;` et les lignes vides) :
# une variable ne traverse pas d'une requete a la suivante.
COMPARE = r"\s*(?:=(?!~)|CONTAINS|STARTS WITH|ENDS WITH)\s*"
# Etiquettes hors regle de casse. Il n'y en a plus : les 14 `ERPModule.name` sont en minuscules
# (`achat-vente`, `a5`, mesure du 2026-10-21) ; `Achat-Vente` ne trouve rien.
CASSE_LIBRE = ()
# Etiquettes et relations VIDES de la base : `count(n)`, une etiquette par requete, a 0 en X.13 comme
# en X.12 (mesures des 2026-10-20 et 2026-10-21) -- un schema anterieur. Chargees, a ne pas confondre :
# Routine 228 401, File 10 965, DictTable 30 885, DictChamp 235 017, Constant 43 772, QueryFile 254.
ETIQUETTES_VIDES = ("Program", "Function", "Procedure", "DObj", "DbTable", "DbField", "RecordSQL",
                    "Const", "DomainEntity")
RELATIONS_VIDES = ("XMT_CALL", "DYNAMIC_CALL")


def _vars(requete, etiquettes):
    return {v for v, e in re.findall(r"\((\w+):(\w+)", requete) if e in etiquettes}


def _pas_minuscule(valeur):
    return valeur[:1] in ("$", "<") or valeur != valeur.lower()


def _casse(q):
    # un nom compare a une valeur qui n'est pas en minuscules : CamelCase ecrit en dur, valeur
    # SAISIE telle quelle (`'$x'`, `'<x>'`), ou propriete abaissee comparee a une telle valeur
    libres = _vars(q, CASSE_LIBRE)
    out = []
    for m in re.finditer(r"\b(\w+)\.name" + COMPARE + r"(['\"])([^'\"]*)\2", q):
        if m.group(1) not in libres and _pas_minuscule(m.group(3)):
            out.append(m.group(0))
    for m in re.finditer(r"toLower\((\w+)\.name\)" + COMPARE + r"(['\"])([^'\"]*)\2", q):
        if m.group(1) not in libres and _pas_minuscule(m.group(3)):
            out.append(m.group(0))
    # `=~` sans `(?i)` : une regex sensible a la casse, sur des noms en minuscules
    for m in re.finditer(r"\b(\w+)\.name\s*=~\s*(['\"])([^'\"]*)\2", q):
        if m.group(1) not in libres and not m.group(3).startswith("(?i)") and m.group(3) != m.group(3).lower():
            out.append(m.group(0))
    # liste de valeurs : `n.name IN ['Piece_Imprimer']`
    for m in re.finditer(r"\b(\w+)\.name\s+IN\s*\[([^\]]*)\]", q):
        if m.group(1) not in libres and any(_pas_minuscule(v) for _, v in re.findall(r"(['\"])([^'\"]*)\1", m.group(2))):
            out.append(m.group(0))
    return out


def _carte(q):
    # carte de proprietes : une valeur saisie, en CamelCase, ou une expression n'y matche rien
    return [m.group(0) for m in re.finditer(r"\(\w*:(\w+)\s*\{[^}]*?\bname\s*:\s*(\$\w+|toLower\(|['\"][^'\"]*['\"])", q)
            if m.group(1) not in CASSE_LIBRE and (not m.group(2)[:1] in "'\"" or _pas_minuscule(m.group(2)[1:-1]))]


def _par_variable(etiquette, suite):
    def f(q):
        return [m.group(0) for v in _vars(q, (etiquette,)) for m in re.finditer(r"\b%s\.%s" % (v, suite), q)]
    return f


def _tranche(q):
    # `collect(x)[..N]` rend null dans un WITH ; dans un RETURN, la tranche marche
    out = []
    for m in re.finditer(r"collect\([^)]*\)\s*\[", q):
        clauses = re.findall(r"\b(WITH|RETURN)\b", q[:m.start()])
        if clauses and clauses[-1] == "WITH":
            out.append(m.group(0))
    return out


def _motif(regex):
    return lambda q: [m.group(0) for m in re.finditer(regex, q)]


MOTIFS = {
    "casse": _casse,
    "carte": _carte,
    # DictTable n'a ni `entity`, ni libelle, ni les `table_name` / `dico_file` de l'ancien DbTable
    "DictTable.entity": _par_variable("DictTable", r"(?:entity|label|table_name|dico_file)\b"),
    "toLowerCase": _motif(r"toLowerCase\s*\("),
    # etiquette ou relation VIDE de la base (ETIQUETTES_VIDES, RELATIONS_VIDES), avec ou sans
    # variable, en motif ou en predicat. Elle couvre ce que gardaient « egalite DObj », « DbTable.name »
    # et « vue RecordSql » : une requete sur DObj, DbTable ou RecordSQL ne rend rien, quoi qu'elle filtre.
    "etiquette vide": _motif(r"(?:\(\s*\w*|\b\w+)\s*:\s*(?:%s)\b|\[\s*\w*\s*:\s*(?:%s)\b"
                             % ("|".join(ETIQUETTES_VIDES), "|".join(RELATIONS_VIDES))),
    "tranche": _tranche,
}
# Formes justes, sur le graphe courant, qu'un motif trop large refuserait : aucune ne doit rien
# declencher (une cle `Function:File:...`, `Constant`, `QueryFile`, `RecordSqlDef`, `[c:CALLS]`).
LEGITIMES = [
    "MATCH (r:Routine) WHERE r.name =~ '(?i).*Creation_Init.*' RETURN r.name",
    "MATCH (m:ERPModule) WHERE m.name = 'achat-vente' RETURN m",
    "MATCH (m:ERPModule {name: 'achat-vente'}) RETURN m.key",
    "MATCH (r:Routine) WHERE toLower(r.name) = 'piece_imprimer' RETURN r",
    "MATCH (t:DictTable)-[:HAS_FIELD]->(c:DictChamp) RETURN collect(c.label)[..3]",
    "MATCH (t:DictTable) WHERE t.is_version = false AND toLower(t.nomodbc) = 'table_depot' RETURN t.name\n\n"
    "MATCH (f:File) WHERE f.name = 'gtpm000.dhsp' RETURN f.name",
    "MATCH (r:Routine {key: 'Function:File:gtpmpce.dhsp:piece_imprimer'}) RETURN r.file",
    "MATCH (f:File {key: 'File:gttz502_sql.dhsp'})-[:CONTAINS]->(c:Constant) RETURN c.name",
    "MATCH (r:Routine)-[:USES_QUERY]->(q:QueryFile) RETURN q.name",
    "MATCH (d:RecordSqlDef) WHERE toLower(d.name) = toLower('Avenant') RETURN d.dhsq_file",
    "MATCH (r:Routine) WHERE r.name IN ['piece_imprimer', 'menuboutonnote'] RETURN r.file",
    "MATCH (callee:Routine)<-[c:CALLS]-(caller:Routine) WHERE c.mode = 'xmt' RETURN caller.name",
    "MATCH (r:Routine)-[p:HAS_PARAM]->(v:Variable) RETURN v.type_raw",
    "MATCH (:Routine)-[:CALLS]->(f)",
    "MATCH (n) WHERE n:Routine AND n.kind = 'function'",
    "MATCH (f:File {key: 'File:gtpm000.dhsp'})",
    "MATCH (callee:Routine) WHERE toLower(callee.name) = toLower('$function_name')",
]


def decouper(bloc):
    """Les requetes d'un bloc : separees par `;`, ou par une ligne vide suivie d'un nouveau MATCH --
    une ligne vide au milieu d'une requete ne la coupe pas."""
    return [r.strip() for r in re.split(r";|\n\s*\n(?=\s*(?:OPTIONAL\s+)?MATCH\b)", bloc) if r.strip()]
FAUTIFS = {
    "casse": ["callee.name = '$function_name'", "WHERE n.name CONTAINS 'Creation_Init'",
              'WHERE n.name = "MenuBoutonNote"', 'AND toLower(n.name) CONTAINS "<keyword>"',
              "toLower(f.name) = '<la_routine_protegee>'", "MATCH (n:Function) WHERE n.name =~ '.*Creation_Init.*'",
              "MATCH (n) WHERE n.name IN ['Piece_Imprimer', 'menuboutonnote']",
              "MATCH (m:ERPModule) WHERE m.name = 'Achat-Vente' RETURN m"],
    "carte": ["MATCH (rs:RecordSQL {name: $nom_vue})", "MATCH (n:DObj {name: 'MenuBoutonNote'})",
              "MATCH (n:DObj {name: toLower('Piece_Imprimer')})",
              "MATCH (n:DObj {program: 'gtpmpce', name: 'Piece_Imprimer'})",
              "MATCH (r:Routine {name: toLower('Piece_Imprimer')})",
              "MATCH (m:ERPModule {name: 'Achat-Vente'})"],
    "DictTable.entity": ["MATCH (t:DictTable) RETURN t.entity LIMIT 15",
                         "MATCH (t:DictTable) WHERE t.table_name = 'ENT' RETURN t.label"],
    "toLowerCase": ["WHERE toLowerCase(t.entity) CONTAINS 'depot'"],
    # chaque etiquette et chaque relation de la liste, sous les formes des anciennes requetes livrees
    "etiquette vide": ["MATCH (e:DomainEntity) WHERE toLower(e.name) = 'x'",
                       "MATCH (n) WHERE n:DomainEntity RETURN n",
                       "MATCH (callee:Function) WHERE callee.name = toLower('$function_name')",
                       "MATCH (caller)-[:CALLS]->(callee:Procedure)",
                       "MATCH (p:Program)-[:CONTAINS]->(caller)",
                       "MATCH (n) WHERE (n:Program OR n:DObj OR n:Procedure) AND n.name CONTAINS 'x'",
                       "MATCH (n:DObj) WHERE n.name = 'menuboutonnote' RETURN n",
                       "MATCH (t:DbTable)-[:HAS_FIELD]->(f:DbField)",
                       "MATCH (t:DbTable) RETURN t.name, t.label LIMIT 15",
                       "MATCH (rs:RecordSQL)-[:USES_QUERY]->(q:QueryFile)\nWHERE rs.name = toLower($nom_vue)",
                       "MATCH (c:Const) WHERE c.program = toLower($nom_zoom_programme)",
                       "MATCH (caller)-[r:XMT_CALL]->(callee)",
                       "MATCH (caller)-[:DYNAMIC_CALL]->(callee)"],
    "tranche": ["WITH t, collect(DISTINCT f.field_name)[..10] AS fields",
                "WITH proc, count(DISTINCT caller) AS n,\n     collect(DISTINCT caller.program)[..15] AS sample_programs"],
}


def sans_commentaires(cypher):
    return "\n".join(l for l in cypher.splitlines() if not l.lstrip().startswith("//"))


def requetes_livrees():
    """(fichier, texte) de chaque requete Cypher livree : gabarits, blocs de code des pages qui
    contiennent un MATCH, chaines des scripts qui en contiennent un. La prose et les commentaires
    `//` sont exclus : une page ou un gabarit qui DOCUMENTE un piege doit pouvoir le citer."""
    for dossier, sous, noms in os.walk(SKILLS):
        sous[:] = [s for s in sous if s not in ("__pycache__", "tests") and not s.startswith(".")]
        for nom in noms:
            p = os.path.join(dossier, nom)
            rel = os.path.relpath(p, SKILLS)
            if nom.endswith(".cypher"):
                for r in decouper(sans_commentaires(lire(p))):
                    yield rel, r
            elif nom.endswith(".md"):
                for bloc in re.findall(r"```[a-z]*\n(.*?)```", lire(p), re.S):
                    if "MATCH" in bloc:
                        for r in decouper(sans_commentaires(bloc)):
                            yield rel, r
            elif nom.endswith(".py"):
                for ligne in lire(p).splitlines():
                    if "MATCH (" in ligne and not ligne.lstrip().startswith("#"):
                        yield rel, ligne


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # --- #659 / #661 : panne partielle ------------------------------------------------------
    rc, c, err = consolider({"by_module:GT_": [{"name": "gtpm000", "domain": "Achat-Vente"}],
                             "by_keyword:edition": {"error": "ArcadeDB 500 ... Type with name 'File' was not found"},
                             "callers_of:X": "An error occurred invoking 'query_cypher'."})
    cas("#659 : une panne partielle garde ce qui a repondu", rc == 0 and
        [p["name"] for p in c.get("programs", [])] == ["gtpm000"], "rc=%s err=%s c=%s" % (rc, err[-200:], c))
    cas("#659 : le statut passe de lui-meme a partial, et le dit", c.get("neo4j_status") == "partial"
        and any("2 requete(s) en echec sur 3" in d for d in c.get("disclaimers", [])), "%s" % c.get("disclaimers"))
    trace = {t["template"]: t for t in c.get("query_trace", [])}
    cas("#659 : chaque echec est trace avec son message, pas compte comme 0 ligne",
        trace.get("by_keyword", {}).get("row_count") is None and "File" in trace.get("by_keyword", {}).get("error", ""),
        "%s" % trace)
    rc, c, err = consolider({"a:b": {"error": "x"}, "c:d": "An error occurred invoking"})
    cas("#659 : toutes en echec -> unavailable, sans plantage", rc == 0 and c.get("neo4j_status") == "unavailable",
        "rc=%s err=%s" % (rc, err[-200:]))
    rc, c, err = consolider({"by_module:GT_": [{"name": "gtpm000"}]}, statut="partial")
    cas("#661 : partial declare par l'orchestrateur ne jette plus les candidats",
        rc == 0 and [p["name"] for p in c.get("programs", [])] == ["gtpm000"], "%s" % c)
    rc, c, err = consolider({"by_module:GT_": [{"name": "gtpm000"}]}, statut="unavailable")
    cas("decision : unavailable vide toujours les candidats", rc == 0 and c.get("programs") == [], "%s" % c)
    rc, c, err = consolider({"a:b": {"error": "x"}})
    cas("toutes en echec : meme sortie qu'unavailable declare (version non nommee)",
        rc == 0 and c.get("version_graphe") is None and "sans reponse" in c.get("disclaimers", [""])[0]
        and any("devient source principale" in d for d in c.get("disclaimers", [])), "%s" % c)
    rc, c, err = consolider({"by_module:GT_": {"rows": [{"name": "gtpm000"}], "row_count": 1500, "_truncated": True}})
    cas("une reponse tronquee de query_cypher n'est pas un echec, et la trace le dit",
        rc == 0 and c.get("neo4j_status") == "ok" and [p["name"] for p in c.get("programs", [])] == ["gtpm000"]
        and c.get("query_trace", [{}])[0].get("tronquee_sur") == 1500, "%s" % c)

    # --- #663 : noms en minuscules, et noms a soulignes ---------------------------------------
    q = generer({"keywords_techniques": ["MenuBoutonNote", "Piece_Imprimer"], "donnees": []})
    appel = [x for x in q if x["template"] in ("callers_of", "dynamic_callers_of", "xmt_callers_of")]
    # Sur le graphe courant, le `name` d'une Routine garde sa casse (mesure du 2026-10-21 :
    # `Remplir_Wmtnt028`) : les trois gabarits comparent les DEUX cotes en minuscules -- fidele a #663
    def compare_minuscules(x):
        return "toLower(callee.name) = toLower('" + x["parameter"] + "')" in x["cypher"]
    cas("#663 : les trois gabarits d'appelants comparent la valeur en minuscules",
        len(appel) == 6 and all(compare_minuscules(x) for x in appel),
        "%s" % [(x["template"], x["parameter"]) for x in appel])
    cas("#663 : un nom de routine a soulignes declenche la recherche d'appelants",
        any(x["parameter"] == "Piece_Imprimer" for x in appel), "%s" % [x["parameter"] for x in appel])
    # Chaque motif doit reconnaitre ses exemples fautifs (formes de l'etat d'avant, et formes
    # voisines qu'un premier jeu de motifs laissait passer) : un motif qui ne voit rien reste vert.
    for nom, motif in MOTIFS.items():
        exemples = FAUTIFS[nom]
        rates = [e for e in exemples if not any(motif(r) for r in decouper(e))]
        cas("motif « %s » : reconnait ses %d exemples fautifs" % (nom, len(exemples)), not rates, "%s" % rates)
    # ... et aucun ne refuse une forme juste : un motif trop large se fait desactiver.
    faux = [(nom, r) for legit in LEGITIMES for r in decouper(legit) for nom, motif in MOTIFS.items() if motif(r)]
    cas("aucun motif ne refuse les %d formes justes" % len(LEGITIMES), not faux, "%s" % faux[:5])
    listees = set(ETIQUETTES_VIDES + RELATIONS_VIDES)
    vues = {e for x in FAUTIFS["etiquette vide"] for r in decouper(x) for m in MOTIFS["etiquette vide"](r)
            for e in listees if re.search(r"\b%s\b" % e, m)}
    cas("etiquette vide : chacune des %d etiquettes et relations listees est reconnue" % len(listees),
        vues == listees, "sans exemple reconnu : %s" % sorted(listees - vues))
    for nom, issue in (("casse", "#663"), ("carte", "#663"), ("DictTable.entity", "#956"),
                       ("toLowerCase", "#956")):
        trouves = [(f, x) for f, t in requetes_livrees() for x in MOTIFS[nom](t)]
        cas("%s : aucune requete livree -- %s" % (issue, nom), not trouves, "%s" % trouves[:5])

    # --- #956 : agregat tranche, proprietes reelles -------------------------------------------
    tranches = [(f, x) for f, t in requetes_livrees() for x in MOTIFS["tranche"](t)]
    cas("#956 : aucune requete livree ne tranche un agregat (collect(...)[..N] rend null)", not tranches,
        "%s" % tranches[:5])
    q = generer({"keywords_techniques": [], "donnees": ["DEPOT"]})
    sim = [x["cypher"] for x in q if x["template"] == "similar_entity"]
    cas("#956 : similar_entity agrege puis tranche", sim and "all_fields[..10] AS fields" in sim[0], "%s" % sim)
    cas("similar_entity met la table ou l'entite de ce nom en tete (ENT n'est plus noye)",
        sim and "ORDER BY CASE WHEN toLower(nomodbc) = toLower('DEPOT') THEN 0" in sim[0]
        and sim[0].index("ORDER BY") < sim[0].index("LIMIT"), "%s" % sim)
    pieges = lire(PIEGES)
    plat = " ".join(pieges.split())
    cas("piege 5.4 : la page dit qu'une expression dans une carte de proprietes ne trouve rien",
        "`{key: 'File:' + 'gtpm000.dhsp'}` rend 0 ligne" in plat
        and "jamais d'expression dans `{name: ...}`" in plat)
    cas("#956 : la page ne dit plus que get_schema decrit DbTable",
        "`DbTable`, `DbField`, `NativeKeyword`\nremontent" not in pieges
        and "remontent, eux, leurs propriétés correctement" not in pieges)
    cas("#956 : la page nomme les proprietes reelles de DictTable et ou est le libelle d'une table",
        all(m in plat for m in ("`nomodbc`", "`dico`", "**pas** de propriété `entity`", "`label`"))
        and "libellé d'une table n'est pas dans le graphe" in plat and "`.dhsd`" in plat)
    # La page decrit le schema courant (mesure du 2026-10-21) : `get_schema` n'a plus de `drift`, la
    # signature est dans `HAS_PARAM`, le NomOdbc local dans le `sql_name` de `get_table_schema`.
    renvoient = [p for p in (PIEGES, os.path.join(SKILL, "SKILL.md"),
                             os.path.join(SKILLS, "analyzing-diva-request", "SKILL.md"),
                             os.path.join(SKILLS, "searching-erp-sources", "reference", "search-strategies.md"))
                 if "drift" in lire(p)]
    cas("schema courant : aucune page ne renvoie a un `drift` que get_schema n'a plus", not renvoient,
        "%s" % [os.path.relpath(p, SKILLS) for p in renvoient])
    cas("schema courant : la signature d'une routine protegee se lit par HAS_PARAM",
        "[p:HAS_PARAM]->(v:Variable)" in pieges and "`params_raw`" in plat
        and "vaut **`[]` partout**" not in plat)
    cas("schema courant : le NomOdbc local d'un CEx est le sql_name de get_table_schema",
        "`sql_name`" in plat and "`IndicateurLettrage`" in plat and "**n'est pas renvoyé**" not in plat)
    absentes = [(f, x) for f, t in requetes_livrees() for x in MOTIFS["etiquette vide"](t)]
    cas("#956 / #663 : aucune requete livree n'interroge une etiquette vide de la base", not absentes,
        "%s" % absentes[:5])

    # --- #662 : get_table_schema --------------------------------------------------------------
    cas("#662 : la page dit quoi passer a get_table_schema, et qu'un not found ne prouve rien",
        "`Record gtfdd.dhsd Ent ent`" in plat and "Un `not found` ne prouve pas" in plat)
    cas("#662 : la recette de repli lit le schema d'une table par query_cypher",
        "-[h:HAS_FIELD]->(c:DictChamp)" in pieges and "{key: 'DictTable:gtfdd:ent'}" in pieges)

    # --- #786 : outils differes, message opaque -----------------------------------------------
    skill = lire(os.path.join(SKILL, "SKILL.md"))
    cas("#786 : le skill dit de charger le schema d'un outil differe avant de l'appeler",
        "ToolSearch" in skill and "Ne jamais deviner le nom d'un parametre" in skill)
    cas("#786 : le message opaque est rattache aux arguments, pas a une panne",
        "`An error occurred invoking '<outil>'.` sans detail : appel mal forme" in skill
        and "appel mal formé" in pieges)
    orch = lire(os.path.join(SKILLS, "analyzing-diva-request", "SKILL.md"))
    cas("#786 : le mode direct de l'orchestrateur exclut le message opaque",
        "`An error occurred invoking` sans detail : verifier les arguments" in orch)

    # --- #659 : la post-installation teste par l'outil qui repond -----------------------------
    post = lire(os.path.join(SKILLS, "configuring-diva-mcp", "reference", "post-install-checks.md"))
    cas("#659 : la verification apres installation ne recommande plus un outil d'apercu",
        "via\n`get_program_overview`" not in post and "Tester par `get_schema` seul" in post)

    # --- #957 : une reponse a 0 champ de get_table_schema est une vue homonyme -----------------------
    cas("#957 : la page dit qu'une reponse a 0 champ de get_table_schema designe une vue homonyme (depot -> gtrstab, pas T017)",
        "vue homonyme" in pieges and "gtrstab" in pieges and "0 champ" in pieges and "`T017`" in pieges)

    # --- get_screen_commands : un item sans stop_handlers n'est pas un item non cable --------------
    s6 = re.search(r"(?ms)^## 6\. `get_screen_commands`.*?(?=^## )", pieges)
    s6 = " ".join(s6.group(0).split()) if s6 else ""
    cas("get_screen_commands : la page nomme l'outil et dit sa limite, datee -- un item sans stop_handlers n'est pas "
        "un item non cable, et un compte fait sur une reponse tronquee n'est pas celui de l'ecran",
        "un item sans `stop_handlers` n'est pas un item non câblé" in s6 and "`_truncated`" in s6
        and "`summary`" in s6 and "2026-10-23" in s6 and "gteepce000" in s6)
    ok = sum(1 for _, r in RESULTATS if r)
    print("\n%d/%d cas" % (ok, len(RESULTATS)))
    return 0 if ok == len(RESULTATS) else 1


if __name__ == "__main__":
    sys.exit(main())
