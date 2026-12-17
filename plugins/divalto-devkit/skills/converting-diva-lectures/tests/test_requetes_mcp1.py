# -*- coding: utf-8 -*-
"""Requetes diva-mcp du skill sur le schema mcp-1, et lecture de leurs reponses.

Le schema mcp-1 a une etiquette par noeud (Routine, Alias, Constant, Define...) ; l'ancien supertype
DObj et ses proprietes (program, obj_type, decla_type, args, out_type) n'y existent plus, et les noms
y gardent leur casse d'origine (`Give_ART`). Une requete ecrite pour l'ancien schema ne rend rien,
sans erreur. Ces cas confrontent les requetes de scan.mcp_queries a un extrait fige du get_schema
(fixtures/schema_mcp1_extrait.json), et font lire a catalogue.from_mcp de vraies reponses du serveur
(fixtures/mcp1/, releve du 2026-11-05 en X.13).

    py tests/test_requetes_mcp1.py
"""
import json
import os
import re
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, SCRIPTS)
import catalogue as C  # noqa: E402
from scan import mcp_queries  # noqa: E402

SCHEMA = json.load(open(os.path.join(FIX, "schema_mcp1_extrait.json"), encoding="utf-8"))
NOMS = ["find_t037", "give_art", "seek_action_id"]
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def requetes():
    """Toutes les formes de requete que le skill emet : fonctions, alias, constantes, RecordSql, libelles."""
    return [q["cypher"] for q in mcp_queries(NOMS, NOMS, ["declaration_entetepiece"], ["get_t037_lib"],
                                             const_names=["c_table_depot"])]


def variables(q):
    """{variable: etiquette} des noeuds nommes d'une requete."""
    return dict(re.findall(r"\((\w+):(\w+)\)", q))


@cas("1. chaque noeud d'une requete porte une etiquette du schema mcp-1 (ni DObj, ni noeud anonyme)")
def _():
    connues = set(SCHEMA["toutes_les_etiquettes"])
    for q in requetes():
        for v, e in variables(q).items():
            assert e in connues, "etiquette %s absente du schema : %s" % (e, q)
        # un noeud sans etiquette, `(t)`, melange toutes les etiquettes et rend 0 ligne en chaine (ArcadeDB)
        nus = re.findall(r"\((\w+)\)", q.split("RETURN")[0])
        assert not nus, "noeud sans etiquette %s : %s" % (nus, q)


@cas("2. chaque propriete lue existe sur l'etiquette de sa variable (extrait fige du get_schema)")
def _():
    for q in requetes():
        vs = variables(q)
        for v, p in re.findall(r"\b(\w+)\.(\w+)\b", q):
            if v not in vs:
                continue
            props = SCHEMA["labels"].get(vs[v])
            assert props is not None, "etiquette %s hors extrait : %s" % (vs[v], q)
            assert p in props, "%s.%s : %s n'a pas de propriete %s -- %s" % (v, p, vs[v], p, q)


@cas("3. les noms se comparent en minuscules des deux cotes : toLower(x.name) IN [liste en minuscules]")
def _():
    for q in requetes():
        assert not re.search(r"(?<!toLower\()\b\w+\.name\s+IN\b", q), "nom compare sans toLower : %s" % q
        m = re.search(r"toLower\(\w+\.name\)\s+IN\s*\[([^\]]*)\]", q)
        assert m, "aucune comparaison toLower(x.name) IN [...] : %s" % q
        valeurs = re.findall(r"'([^']*)'", m.group(1))
        assert valeurs and all(v == v.lower() for v in valeurs), "liste pas en minuscules : %s" % q


@cas("4. la relation lue relie bien les etiquettes du schema (ALIAS_OF : Alias -> Routine)")
def _():
    vues = []
    for q in requetes():
        for a, rel, b in re.findall(r"\(\w+:(\w+)\)-\[:(\w+)\]->\(\w+:(\w+)\)", q):
            assert "%s->%s" % (a, b) in SCHEMA["relationships"].get(rel, []), "%s-[%s]->%s : %s" % (a, rel, b, q)
            vues.append(rel)
    # la requete des alias lit ALIAS_OF entre deux noeuds etiquetes ; sans ca, ce cas ne verifierait rien
    assert "ALIAS_OF" in vues, "aucune relation ALIAS_OF etiquetee des deux cotes dans les requetes"


@cas("5. garde de la phase 2 : chaque nom demande se relit dans la requete (noms en clair, pas en parametre)")
def _():
    # catalogue.py relit les noms deja demandes par cette expression pour ne pas boucler en phase 2
    for q in mcp_queries(["update_entetepiece", "declaration_entetepiece"], ["update_entetepiece"],
                         ["declaration_entetepiece"], [], prefix="p2_"):
        lus = set(re.findall(r"'([a-z0-9_]+)'", q["cypher"]))
        assert {"update_entetepiece"} <= lus or {"declaration_entetepiece"} <= lus, q["cypher"]


def cat_mcp1():
    return C.from_mcp(os.path.join(FIX, "mcp1"), "X.13")


@cas("6. reponses reelles mcp-1 : le programme est le nom nu (sans .dhsp), les arguments une liste")
def _():
    cat = cat_mcp1()
    give = cat["functions"]["give_art"]
    assert [e["program"] for e in give] == ["gttmchkart"], give
    assert give[0]["args"] == ["&ART", "Ref", "ArtInd"], give[0]
    assert give[0]["decla"] == "public" and give[0]["out_type"] == "int", give[0]
    assert cat["functions"]["get_t037_lib"][0]["args"] == [], cat["functions"]["get_t037_lib"]
    al = cat["aliases"]["seek_action_id"][0]
    assert al["program"] == "a5pmficsql" and al["target_program"] == "a5pmficsql", al
    assert al["args"] == ["InstanceRS", "ID"], al
    assert "give_t999_inexistant" not in cat["functions"]


@cas("7. reponses reelles mcp-1 : la Declaration_ du standard se resout sur l'include tcficsql")
def _():
    cat = cat_mcp1()
    assert C.recordsql_program(cat, "declaration_entetepiece") == "gttcficsql", cat["recordsql"]


@cas("8. reponses reelles mcp-1 : constante a valeur numerique gardee, valeur masquee ou texte ignoree")
def _():
    cat = cat_mcp1()
    # C_TABLE_DEPOT n'existe que dans un programme protege (ggppstr110) : valeur masquee (null) en base
    # partenaire, la constante ne se resout pas par diva-mcp
    assert cat["consts"].get("c_table_emplacement") == [18], cat["consts"]
    assert "c_table_depot" not in cat["consts"], cat["consts"]
    assert "c_table_ent" not in cat["consts"], cat["consts"]


@cas("9. reponses reelles mcp-1 : champ libelle lu dans le corps, fonction resolue sur l'objet metier")
def _():
    cat = cat_mcp1()
    assert cat["libfield"].get("get_t037_lib") == "Nom", cat["libfield"]
    r = C.resolve_fn(cat, "give_art")
    assert r and r["program"] == "gttmchkart" and r["decla"] == "public", r


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            fn()
            print("OK   %s" % titre)
        except Exception:
            echecs += 1
            print("FAIL %s" % titre)
            traceback.print_exc()
    print("\n%d cas, %d en echec" % (len(CAS), echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
