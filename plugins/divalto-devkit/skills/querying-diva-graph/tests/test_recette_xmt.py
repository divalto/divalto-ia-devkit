#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La recette `xmt_callers_of` interroge le graphe tel qu'il est -- et la page dit la meme requete.

Defaut ancien, releve en traitant #636 / #830 (appels transactionnels `TNT_Xmt_Call` invisibles a un
grep) : la recette cherchait des etiquettes `Function` / `Procedure` / `Program` et une relation
`XMT_CALL`. Mesure sur le serveur diva-mcp le 2026-10-20 : 0 noeud `Function`, `Procedure`,
`Program`, `DObj`, 0 relation `XMT_CALL` en X.13 (comme en X.12) ; les routines sont des `Routine`
(228 401 en X.13), dont le `name` garde sa casse (`Remplir_Wmtnt028`), et un appel transactionnel
est une relation `CALLS` de `mode` 'xmt' (13 588 en X.13), proprietes `xmt_function` et
`resolution`. L'ancienne requete rendait une liste vide pour `Remplir_Wmtnt028` ; la nouvelle, ses
2 appelants de `wmttrf028.dhsp`. Ces mesures sont citees, pas recalculees : le test n'a pas acces
au serveur.

Ce que la suite garde :
  1. le gabarit genere (`--mode generate`) interroge `Routine` / `CALLS` de mode 'xmt', compare les
     deux cotes en minuscules, et rend le fichier de l'appelant ;
  2. `--mode consolidate` lit une ligne de la forme reelle du serveur : l'appel sort avec son
     `call_kind` 'xmt', sa fonction de transaction et son fichier ;
  3. la page `reference/cypher-recipes.md` porte la meme requete que le gabarit, et dit pourquoi ;
  4. la recette ne coupe plus sans le dire, et nomme la declaration appelee (defaut ancien mesure le
     2026-11-03 au serveur, X.13 : triee par nom et coupee a 25, elle rendait 25 des 48 appelants de
     `ENT_Write_Av` sans `Maj_Entete` de `gtpppce000.dhsp`, et ne disait pas a laquelle des 24
     declarations de ce nom le graphe rattachait chaque appel) : le gabarit rend `total_appels` et
     `callee_file`, la consolidation porte la coupure (`coupee_sur`, `disclaimers`) et `callee_file`
     jusqu'a sa sortie, la page dit comment lire les deux colonnes.

Lancer :
    py querying-diva-graph/tests/test_recette_xmt.py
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
GABARIT = os.path.join(SKILL, "scripts", "templates", "queries", "xmt_callers_of.cypher")
PAGE = os.path.join(SKILL, "reference", "cypher-recipes.md")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def lancer(*args):
    r = subprocess.run([sys.executable, "-B", SCRIPT] + list(args), capture_output=True, env=ENV, timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def requete(texte):
    """Le texte d'une requete : commentaires `//` retires, blancs ramenes a une espace."""
    return " ".join(l.strip() for l in texte.replace("\r\n", "\n").split("\n")
                    if l.strip() and not l.strip().startswith("//"))


@cas("Defaut ancien -- le gabarit genere interroge Routine / CALLS de mode 'xmt', les deux cotes en minuscules")
def cas_gabarit():
    with tempfile.TemporaryDirectory(prefix="zzqx_") as d:
        req = os.path.join(d, "request.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"keywords_techniques": ["Remplir_Wmtnt028"], "donnees": []}, f)
        rc, out = lancer("--mode", "generate", "--request", req)
    assert rc == 0, "code %d" % rc
    q = [x for x in json.loads(out)["queries"] if x["template"] == "xmt_callers_of"]
    assert len(q) == 1, [x["template"] for x in json.loads(out)["queries"]]
    c = requete(q[0]["cypher"])
    for attendu in ("MATCH (callee:Routine)", "toLower(callee.name) = toLower('Remplir_Wmtnt028')",
                    "MATCH (callee)<-[r:CALLS]-(caller:Routine)", "r.mode = 'xmt'",
                    "caller.file AS program_name", "r.xmt_function AS xmt_function"):
        assert attendu in c, "gabarit -- absent : %s" % attendu
    for perime in ("XMT_CALL", ":Function", ":Procedure", ":Program", "target_sequence"):
        assert perime not in c, "gabarit -- forme de l'ancien schema : %s" % perime
    return "Routine, CALLS mode xmt, toLower des deux cotes"


@cas("Defaut ancien -- une ligne de la forme reelle du serveur se consolide en appel 'xmt'")
def cas_consolide():
    ligne = {"caller_name": "GetNextColis", "program_name": "wmttrf028.dhsp", "caller_kind": "function",
             "xmt_function": "tnt_xmt_call", "resolution": "local"}
    with tempfile.TemporaryDirectory(prefix="zzqx_") as d:
        req = os.path.join(d, "request.json")
        res = os.path.join(d, "raw_results.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"type": "ticket", "keywords_techniques": []}, f)
        with open(res, "w", encoding="utf-8") as f:
            json.dump({"xmt_callers_of:Remplir_Wmtnt028": {"rows": [ligne]}}, f)
        rc, out = lancer("--mode", "consolidate", "--request", req, "--results", res,
                         "--neo4j-status", "ok", "--version", "X.13")
    assert rc == 0, "code %d" % rc
    appels = json.loads(out)["relations"]["callers_of"]
    assert appels == [{"caller": "GetNextColis", "callee": "Remplir_Wmtnt028", "caller_program": "wmttrf028.dhsp",
                       "status": "X.12", "call_kind": "xmt", "xmt_function": "tnt_xmt_call"}], appels
    return "appel xmt, fonction de transaction et fichier"


@cas("Defaut ancien -- le gabarit rend le total des appels et la declaration appelee")
def cas_total_et_appele():
    with tempfile.TemporaryDirectory(prefix="zzqx_") as d:
        req = os.path.join(d, "request.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"keywords_techniques": ["ENT_Write_Av"], "donnees": []}, f)
        rc, out = lancer("--mode", "generate", "--request", req)
    assert rc == 0, "code %d" % rc
    q = [x for x in json.loads(out)["queries"] if x["template"] == "xmt_callers_of"]
    c = requete(q[0]["cypher"])
    for attendu in ("WITH count(r) AS total_appels", "callee.file AS callee_file", "total_appels ORDER BY"):
        assert attendu in c, "gabarit -- absent : %s" % attendu
    assert c.count("toLower(callee.name) = toLower('ENT_Write_Av')") == 2, "le nom n'est pas rendu dans les deux MATCH"
    return "total_appels et callee_file"


@cas("Defaut ancien -- une liste coupee le dit jusqu'a la sortie de la consolidation, avec la declaration appelee")
def cas_coupee():
    lignes = [{"caller_name": "Ent_Generer", "program_name": "ggppsti110.dhsp", "caller_kind": "procedure",
               "callee_file": "gtttpce000.dhsp", "xmt_function": "xmt_call", "resolution": "module",
               "total_appels": 48},
              {"caller_name": "BL_Interne_Enregistrer", "program_name": "ggppstr110.dhsp",
               "caller_kind": "procedure", "callee_file": "gtttpce000.dhsp", "xmt_function": "xmt_call",
               "resolution": "module", "total_appels": 48}]
    entieres = [dict(l, total_appels=2) for l in lignes]

    def consolide(rows):
        with tempfile.TemporaryDirectory(prefix="zzqx_") as d:
            req = os.path.join(d, "request.json")
            res = os.path.join(d, "raw_results.json")
            with open(req, "w", encoding="utf-8") as f:
                json.dump({"type": "ticket", "keywords_techniques": []}, f)
            with open(res, "w", encoding="utf-8") as f:
                json.dump({"xmt_callers_of:ENT_Write_Av": rows}, f)
            rc, out = lancer("--mode", "consolidate", "--request", req, "--results", res,
                             "--neo4j-status", "ok", "--version", "X.13")
        assert rc == 0, "code %d" % rc
        return json.loads(out)

    c = consolide(lignes)
    trace = c["query_trace"][0]
    assert trace.get("coupee_sur") == 48, "coupure non portee dans query_trace : %s" % trace
    assert any("coupee" in x and "2 ligne(s) sur 48" in x for x in c["disclaimers"]), c["disclaimers"]
    appels = c["relations"]["callers_of"]
    assert [a.get("callee_file") for a in appels] == ["gtttpce000.dhsp"] * 2, appels
    c = consolide(entieres)
    assert "coupee_sur" not in c["query_trace"][0], "liste entiere dite coupee : %s" % c["query_trace"]
    assert not any("coupee" in x for x in c["disclaimers"]), c["disclaimers"]
    return "coupee_sur 48, disclaimer, callee_file ; liste entiere : rien"


@cas("Defaut ancien -- la consolidation dit quand elle borne elle-meme la liste des appelants")
def cas_borne_consolidation():
    """Une relance a `LIMIT = total_appels` (48 pour ENT_Write_Av) repasse par la consolidation, qui
    garde 50 relations et 25 fonctions : au-dela, la coupe doit se dire, comme celle de la recette."""
    lignes = [{"caller_name": "Zz_Appelant_%02d" % k, "program_name": "zzpp%02d.dhsp" % k,
               "caller_kind": "procedure", "callee_file": "zztt000.dhsp", "xmt_function": "xmt_call",
               "resolution": "module", "total_appels": 60} for k in range(60)]
    with tempfile.TemporaryDirectory(prefix="zzqx_") as d:
        req = os.path.join(d, "request.json")
        res = os.path.join(d, "raw_results.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"type": "ticket", "keywords_techniques": []}, f)
        with open(res, "w", encoding="utf-8") as f:
            json.dump({"xmt_callers_of:Zz_Point": lignes}, f)
        rc, out = lancer("--mode", "consolidate", "--request", req, "--results", res,
                         "--neo4j-status", "ok", "--version", "X.13")
    assert rc == 0, "code %d" % rc
    c = json.loads(out)
    assert len(c["relations"]["callers_of"]) == 50, len(c["relations"]["callers_of"])
    bornes = [x for x in c["disclaimers"] if "bornee" in x]
    assert bornes and "relations.callers_of : 50 garde(s) sur 60" in bornes[0] \
        and "functions : 25 garde(s) sur 61" in bornes[0], c["disclaimers"]
    assert "coupee_sur" not in c["query_trace"][0], "la recette a rendu toutes ses lignes : %s" % c["query_trace"]
    return "50 sur 60 dit"


@cas("Defaut ancien -- la page porte la meme requete que le gabarit, et dit pourquoi l'ancienne ne rendait rien")
def cas_page():
    t = lire(PAGE)
    m = re.search(r"### xmt_callers_of.*?```cypher\n(.*?)```", t.replace("\r\n", "\n"), re.S)
    assert m, "recette xmt_callers_of introuvable"
    assert requete(m.group(1)) == requete(lire(GABARIT)), "page et gabarit divergent"
    note = " ".join(re.sub(r"[*`>]", "", t.split("### xmt_callers_of", 1)[1].split("\n### ", 1)[0]).split())
    for attendu in ("0 noeud, 0 relation en X.13 comme en X.12", "le name garde sa casse",
                    "CALLS de mode 'xmt'", "les 2 appelants de Remplir_Wmtnt028",
                    "total_appels compte tous les appels", "la liste est coupee par le LIMIT",
                    "Maj_Entete de gtpppce000.dhsp", "LIMIT egal a total_appels",
                    "callee_file nomme la declaration", "le graphe ne departage pas",
                    "24 fichiers declarent ce nom", "ggtt004.dhsp declare le meme nom"):
        assert attendu in note, "page -- absent : %s" % attendu
    return "page = gabarit, raison ecrite, coupure et homonymes"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
