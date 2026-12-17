#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le graphe interroge est celui de la version du projet, et chaque appel documente la porte.

Ces cas balaient TOUT le plugin pour les appels diva-mcp : ce skill execute le graphe, ses appelants
sont ailleurs. Ce que la suite refuse de laisser revenir :
  * #660 / #697 -- les appels de phase 2 etaient documentes sans `version` : le garde-fou les bloquait
    au milieu de l'analyse, hors de tout point de controle ; meme manque pour le test de connexion de
    la post-installation (`get_schema`) ;
  * regle -- le graphe interroge est celui de la version du projet quand le graphe la
    sert : la consolidation nomme la version interrogee, et aucune page n'affirme plus un « snapshot X.12 »
    (sauf une mesure datee, qui reste vraie).

Lancer : py querying-diva-graph/tests/test_version_du_graphe.py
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
PLUGIN = os.path.dirname(SKILLS)
SCRIPT = os.path.join(SKILL, "scripts", "query_neo4j.py")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def pages():
    for dossier, sous, noms in os.walk(PLUGIN):
        sous[:] = [s for s in sous if s not in ("__pycache__", "tests") and not s.startswith(".")]
        for nom in noms:
            if nom.endswith((".md", ".json", ".py", ".j2")):
                p = os.path.join(dossier, nom)
                try:
                    with open(p, encoding="utf-8") as f:
                        yield os.path.relpath(p, PLUGIN), f.read()
                except UnicodeDecodeError:
                    continue


APPEL = re.compile(r"diva-mcp__(\w+)\(([^)]*)\)")
# Une mesure datee faite sur le graphe X.12 reste vraie ; ce qui est refuse, c'est d'AFFIRMER que le
# graphe interroge est un snapshot X.12.
# Large a dessein : « snapshot de la version X.12 », « Disclaimers X.12 », « marquage X.12/X.13 »,
# « verification X.13 » passaient sous un motif colle.
# `candidates_x12` est un nom de fichier ; `X.12` entre accents graves est le code de statut interne.
# `x12-advisory-rules.md` est un nom de page ; « PAS un X.13 par defaut » est une negation.
AFFIRMATION = re.compile(r"(?:snapshot|disclaimers?|advisory|graphe|neo4j|marquage)[^.\n|]{0,30}"
                         r"(?<![_\w`\"])X\.?12(?!-advisory)"
                         r"|X\.?12 advisory|verification X\.?13"
                         r"|(?<!PAS un )(?<!jamais de )X\.?13 par defaut|confirme en X\.?13|Grep X\.?13", re.IGNORECASE)
# Provenances datees : elles disent sur quoi une mesure a ete faite, pas ce que le graphe est.
MESURES_DATEES = ("verifies contre le snapshot X.12 le 2026-08-20", "verifies sur le snapshot X.12",
                  "en date du **2026-04-17** (snapshot alors X.12)",
                  "Ce document est derive d'un **snapshot de la version X.12**")


def sans_accents(t):
    return t.replace("é", "e").replace("è", "e")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # Les formulations exactes reecrites : le motif general n'en voit qu'une partie
    # (7 lignes reinjectees sur 11 laissaient la suite verte).
    retirees = ("ecart de version X.12 / X.13", "modification X.13 sur la base d'une donnee X.12",
                "trancher par la phase 3 sur X.13", "decalage supplementaire X.12/X.13", "dans l'ERP X.13 local",
                "l'avertissement X.12 dans", "usage + reference X.12", "Non retrouves en X.13",
                "Fichier X.13 a lire en entier", "strategie hybride X.12 -> X.13", "' X.13/")
    # Decision : aucune phrase ne suppose que le standard du client est X.13 -- un chemin du poste de l'editeur,
    # une consigne (« la cible des migrations actuelles »), une sortie ecrite dans un livrable, une portee de
    # skill. Formulations exactes retirees ; un fait date (« releve sur X.13 », « concu sur le standard X.13 »)
    # reste vrai et n'est pas vise. Garde de formulations : elle ne voit pas une graphie neuve.
    presupposees = ("Standard/Version X.1", "Std\\Version X.", "la version X.13 courante",
                    "cible des migrations actuelles", "pas tous disponibles avant X.13", "la source X.13",
                    "code X.13 existant", "Usage X.13", "Infinity X.13", "recherche X.13 directe",
                    "explorer l'ERP X.13", "sources X.13 et le referentiel", "Racine des sources X.13",
                    "Racine X.13", "et code X.13", "signaux X.13", "auto X.13", "aucune source X.13",
                    "via les sources X.13", "chemins source X.13", "non sourcable depuis X.13",
                    "Sources ERP X.13", "minimaux des sources ERP X.13", "sources DIVA X.13.", "ExtraitsErp")
    revenues, supposees = [], []
    sans_version, affirmations, consolidations = [], [], []
    vus = {"appels": 0, "consolidations": 0}
    for rel, texte in pages():
        revenues += ["%s : %s" % (rel, r) for r in retirees if r in texte]
        supposees += ["%s : %s" % (rel, r) for r in presupposees if r in texte]
        for m in APPEL.finditer(texte):
            vus["appels"] += 1
            if "version" not in m.group(2):
                sans_version.append("%s : %s(%s)" % (rel, m.group(1), m.group(2)[:40]))
        # Les `corpus-patterns.md` sont des releves de mesure faits sur un corpus extrait a une date :
        # leur provenance (« snapshot X.12 ») est vraie, elle ne dit pas quel graphe on interroge.
        releve = os.path.basename(rel) == "corpus-patterns.md"
        for ligne in ([] if releve else texte.splitlines()):
            if AFFIRMATION.search(ligne) and not any(d in sans_accents(ligne) for d in MESURES_DATEES):
                if rel.endswith(".py") and re.search(r'"X\.12 advisory"', ligne):
                    continue  # code de statut interne, documente comme tel, jamais affiche
                affirmations.append("%s : %s" % (rel, ligne.strip()[:90]))
        for m in re.finditer(r"--mode consolidate[^`]*?(?=\n\s*>|\n```)", texte):
            bloc = m.group(0)
            vus["consolidations"] += 1
            if "--neo4j-status unavailable" not in bloc and "--version" not in bloc:
                consolidations.append(rel)

    # Un controle qui ne trouve rien a confronter reste vert : il faut qu'il ait vu quelque chose.
    cas("les motifs voient les appels et les consolidations documentes (3 et 5 mesures)",
        vus["appels"] >= 3 and vus["consolidations"] >= 5, "%r" % vus)
    cas("#660/#697 : chaque appel diva-mcp documente porte `version`", not sans_version, "%s" % sans_version)
    cas("decision : chaque consolidation documentee nomme la version interrogee (--version)",
        not consolidations, "%s" % consolidations)
    cas("decision : aucune page n'affirme que le graphe est un snapshot X.12", not affirmations,
        "%s" % affirmations[:5])
    cas("decision : les formulations « graphe X.12, projet X.13 » retirees ne reviennent pas",
        not revenues, "%s" % revenues)
    cas("decision : aucune phrase ne suppose que le standard du client est X.13 (chemins du poste de l'editeur, "
        "consignes, sorties d'un livrable, portees de skill : formulations retirees)", not supposees,
        "%s" % supposees[:8])

    # Defaut ancien : le README distribue disait « token fourni par <une personne> sur demande » -- un
    # prenom interne que le partenaire ne connait pas. La cle se saisit par configuring-diva-mcp.
    with open(os.path.join(PLUGIN, "instructions", "README.md"), encoding="utf-8") as f:
        ligne = [l for l in f if "MCP `diva-mcp`" in l and "Config `.mcp.json`" in l]
    cas("ancien : le README renvoie a configuring-diva-mcp pour la cle, pas a une personne",
        ligne and "configuring-diva-mcp" in ligne[0] and "fourni par" not in ligne[0], "%r" % ligne)

    with tempfile.TemporaryDirectory(prefix="qdg_") as tmp:
        req = os.path.join(tmp, "request.json")
        with open(req, "w", encoding="utf-8") as f:
            json.dump({"type": "ticket", "keywords_techniques": ["Remise"], "keywords_metier": []}, f)
        res = os.path.join(tmp, "raw.json")
        with open(res, "w", encoding="utf-8") as f:
            json.dump({}, f)

        def consolider(*extra):
            r = subprocess.run([sys.executable, "-B", SCRIPT, "--mode", "consolidate", "--request", req,
                                "--results", res] + list(extra), capture_output=True, env=ENV, timeout=60)
            return r.returncode, json.loads(r.stdout.decode("utf-8") or "{}")

        rc, out = consolider("--version", "X.11")
        disc = " ".join(out.get("disclaimers") or [])
        cas("decision : la consolidation nomme le graphe interroge (X.11), sans X.12 ni X.13 affirmes",
            rc == 0 and out.get("version_graphe") == "X.11" and "X.11" in disc
            and "X.12" not in disc and "X.13" not in disc, "rc=%s %r" % (rc, out.get("disclaimers")))
        r = subprocess.run([sys.executable, "-B", SCRIPT, "--mode", "consolidate", "--request", req,
                            "--neo4j-status", "unavailable", "--version", "X.11"],
                           capture_output=True, env=ENV, timeout=60)
        sortie = json.loads(r.stdout.decode("utf-8") or "{}")
        disc = " ".join(sortie.get("disclaimers") or [])
        cas("decision : graphe indisponible -> aucune version de graphe annoncee, ni « verification X.13 »",
            r.returncode == 0 and "non interroge" in disc and not re.search(r"X\.1\d", disc)
            and sortie.get("version_graphe") is None, disc[:200])
        rc, _ = consolider("--version", "X.99")
        cas("garde : une version que le graphe ne sert pas est refusee (X.99)", rc == 2, "rc=%s" % rc)

        rc, out = consolider()
        disc = " ".join(out.get("disclaimers") or [])
        cas("decision : version non dite -> la sortie le dit, sans en inventer une",
            rc == 0 and out.get("version_graphe") is None and "non dite" in disc
            and not re.search(r"X\.1\d", disc), "rc=%s %r" % (rc, out.get("disclaimers")))

    echecs = [n for n, ok in RESULTATS if not ok]
    print("\nBILAN : %d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
