#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Le protocole de session et ce qu'il prescrit (#1019), et deux defauts anciens de pages.

  * #1019 -- le protocole faisait chercher l'implicite (R-1) AVANT de lire les `.dhpt`, alors
    que la cle `implicites=` des profils donne la reponse ; la page de detail (heuristique (a))
    et l'eval lisaient deja la cle en premier : le SKILL.md contredisait sa propre page. Quand
    plusieurs noms sont declares, l'implicite actif est celui du profil courant (doc Harmony).
  * #1019 -- le modele avait teste des ports TCP de lui-meme (instance nommee, port dynamique :
    faux negatif). La regle R-12 n'en teste aucun ; elle dit desormais qu'un test de port ne
    prouve rien.
  * Defauts anciens : R-12 visait un « niveau (d) » d'une echelle (a)-(c) definie nulle part ;
    le garde-fou de R-6 parlait de « trois types » de lignes quand la page en liste quatre.

Ces cas lisent les pages : ils prouvent que la consigne est ecrite au bon endroit, pas que
Claude la suit (cela releve des evals).

Lancer : py understanding-integrator-workspace/tests/test_protocole_session.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)

if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def lire(*p):
    return io.open(os.path.join(SKILL, *p), encoding="utf-8").read()


t = lire("SKILL.md")
i = t.index("## Workflow -- protocole de session")
proto = t[i:t.index("\n## ", i + 1)]
etapes = {int(n): txt for n, txt in re.findall(r"^(\d+)\. (.*)$", proto, re.M)}

cas("#1019 : l'etape 1 lit les .dhpt et la cle implicites= de leurs profils",
    "`.dhpt`" in etapes.get(1, "") and "implicites=" in etapes.get(1, ""), etapes.get(1, "")[:120])
cas("#1019 : R-1 vient apres, et part des noms releves a l'etape 1",
    "R-1" in etapes.get(2, "") and "etape 1" in etapes.get(2, "")
    and not any("R-1" in etapes[k] for k in etapes if k < 2), etapes.get(2, "")[:120])
cas("#1019 : plusieurs implicites declares -> demander le profil courant",
    "profil courant" in etapes.get(2, ""), etapes.get(2, "")[:160])
cas("#1019 : le cas special renvoie a l'etape qui lit les .dhpt (1), plus a l'etape 3",
    "si l'etape 1 ne trouve aucun `.dhpt`" in proto and "si l'etape 3" not in proto, "")

cl = lire("reference", "classification.md")
cas("#1019 : classification.md ne refait plus le pre-check avec son propre filtre",
    "xwin-s-projet 2.0`). Cela" not in cl and "l'etape 1 du protocole de session" in cl, "")
ev = json.load(io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8"))
c1 = [s for s in ev["scenarios"] if s["id"] == "case-1-session-opening"][0]["expected_behavior"]
cas("#1019 : l'eval d'ouverture lit d'abord les .dhpt (implicites=), puis R-1",
    "implicites=" in c1[0] and "R-1" in c1[1], "%r" % c1[:2])
im = lire("reference", "implicit-file.md")
cas("#1019 : la page de R-1 dit que l'implicite actif est celui du profil courant, citation a l'appui",
    "profil courant" in im and "Xwin utilise un seul profil" in im, "")

sq = lire("reference", "sql-resolution.md")
j = sq.index("## R-12")
r12 = sq[j:j + 2500]
cas("#1019 : R-12 dit qu'un test de port ne prouve rien, seule la requete de lecture fait foi",
    "Un test de port ne prouve rien" in r12 and "seule la requete de lecture fait foi" in r12, r12[:200])
cas("defaut ancien : R-12 ne vise plus un « niveau (d) » d'une echelle definie nulle part",
    not re.search(r"niveau \*\*\(d\)\*\*", sq), "")
cas("defaut ancien : le garde-fou de R-6 compte les quatre types de lignes, chemin reseau compris",
    re.search(r"aucun des quatre types listes \([^)]*chemin reseau\)", im) is not None
    and "aucun des trois types" not in im, "")

hp = lire("reference", "harmony-paths.md")
# Aucune ligne ne lie `sources` a fconfig, hors la phrase qui dit justement qu'il n'y a pas de
# regle : une reformulation du repli (« sources manque d'ordinaire au .cfg, fconfig le fournit »)
# tomberait aussi. Et `sources` figure parmi les exemples d'alias, comme les autres.
liees = [l for l in hp.splitlines() if "sources" in l.lower() and "fconfig" in l.lower()
         and "Aucun alias n'a de place attitree" not in l]
cas("decision : aucun alias n'a de place attitree (sources pas plus qu'un autre) ; la table du poste decide",
    "Aucun alias n'a de place attitree" in hp and not liees
    and re.search(r"^\| `sources` \|", hp, re.M), "%r" % liees)

lignes = {m.group(1): m.group(0) for m in re.finditer(r"^\| `scripts/(\w+\.py)` \|[^\n]*$", t, re.M)}
cas("SKILL.md : les codes de sortie annonces sont ceux des scripts (variable, illisibles, table)",
    "'variable'" in lignes.get("parse_implicit.py", "")
    and "illisibles" in lignes.get("chercher_references_serveur.py", "")
    and "nature: table" in lignes.get("chercher_references_serveur.py", ""), "%r" % list(lignes))

# Rien de non reproduit : un vecu de partenaire (ports fermes d'une base joignable, #1019 ; points
# d'arret du Studio orphelins, #1020 ; 55 avertissements d'un workspace, #972 ; « constate
# terrain ») ne s'ecrit pas tant que rien ici ne le reproduit. Lu dans TOUS les fichiers livres du
# skill, hors tests/ : une reformulation survit a une correction faite page par page.
# Ancre sur les phrases retirees, pas sur le mot « vecu » : un vecu REPRODUIT reste permis.
VECU = re.compile(r"(?i)v[eé]cu \(#972\)|v[eé]cu : des points d'arret|v[eé]cu : deux ports|"
                  r"constat[eé] terrain|observ[eé] en terrain|cas courant \(poste portable|"
                  r"deux ports ferm|parfaitement joignable|decouverts apres coup|55 sur (?:un|le) workspace")
livres = {}
for racine, dossiers, fichiers in os.walk(SKILL):
    dossiers[:] = [d for d in dossiers if d not in ("tests", "__pycache__") and not d.startswith(".")]
    for nom in fichiers:
        if nom.endswith((".md", ".py", ".json")):
            chemin = os.path.join(racine, nom)
            livres[os.path.relpath(chemin, SKILL)] = " ".join(
                re.sub(r"(?m)^\s*(?:#|>)\s?", "", io.open(chemin, encoding="utf-8").read()).split())
restes = sorted({"%s : %s" % (n, m.group(0)) for n, tx in livres.items() for m in VECU.finditer(tx)})
cas("aucun vecu de partenaire non reproduit (#972, #1019, #1020, « constate terrain ») dans les %d fichiers livres"
    % len(livres), livres and not restes, "%r" % restes[:4])
# Le message de #1007 (sqlcmd -S localhost sur un poste en instance nommee) a ete reproduit : il reste,
# et la page le dit.
cas("#1007 : le message Named Pipes reste ecrit, et la page dit qu'il est reproduit par essai",
    re.search(r"Named Pipes Provider: Could not open a connection[^\n]*\(#1007, reproduit par essai\)", im), "")

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
