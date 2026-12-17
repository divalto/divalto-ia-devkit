#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ce que le SKILL.md et la doc partenaire disent du catalogue, confronte au catalogue lui-meme.

Trois defauts anciens, gardes ici (reponse a #648 : pas de page de passation entre sessions ; les
defauts de ce skill corriges) :
  * le SKILL.md listait les parcours sans `migrate` (le mode `workflow <id>`) ni « migration » (sa description),
    alors que le catalogue en porte neuf ;
  * il annoncait un script `build_catalog.py` et une re-installation « via le zip » : le catalogue est tenu a la
    main et livre avec le plugin, aucun script ne le regenere ;
  * `instructions/CATALOG.md`, tenu a la main lui aussi, rangeait `discovering-skills` dans un parcours
    « unknown » -- et aucun controle ne lisait cette colonne.

Lancer :
    py discovering-skills/tests/test_coherence_catalogue.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
CATALOGUE = os.path.join(SKILL, "reference", "catalog.json")
CATALOG_MD = os.path.join(os.path.dirname(os.path.dirname(SKILL)), "instructions", "CATALOG.md")
CAS = []


class Saute(Exception):
    """Fichier hors du skill absent : dit, pas compte comme un succes."""


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def catalogue():
    return json.loads(lire(CATALOGUE))


@cas("1. Defaut ancien -- les ids de parcours du mode `workflow <id>` sont ceux du catalogue ; la description cite "
     "autant de parcours, migration comprise")
def cas1():
    ids = [w["id"] for w in catalogue()["workflows"]]
    t = lire(SKILL_MD)
    m = re.search(r"Ids disponibles : (.*?)\.\n", t, re.S)
    assert m, "liste des ids introuvable"
    annonces = re.findall(r"`(\w+)`", m.group(1))
    assert annonces == ids, "SKILL.md : %s ; catalogue : %s" % (annonces, ids)
    d = re.search(r"(?ms)^description: >\n(.*?)^\w", t).group(1)
    parcours = re.search(r"vue panoramique par workflow \(([^)]*)\)", " ".join(d.split()))
    assert parcours, "liste des parcours absente de la description"
    noms = [x.strip() for x in parcours.group(1).split("/")]
    assert len(noms) == len(ids) and "migration" in noms, "description : %s ; %d parcours au catalogue" % (noms, len(ids))
    return "%d parcours" % len(ids)


@cas("2. Defaut ancien -- le catalogue est tenu a la main et livre avec les skills : ni script de generation, ni zip")
def cas2():
    t = lire(SKILL_MD)
    assert "build_catalog" not in t, "un script build_catalog est encore annonce"
    assert "via le zip" not in t, "« via le zip » encore ecrit"
    sect = re.search(r"(?ms)^## Catalog source de verite\s*$(.*?)\*\*Champs par skill\*\*", t)
    assert sect, "section « Catalog source de verite » introuvable"
    s = " ".join(sect.group(1).split())
    for attendu in ("Le catalog est tenu a la main", "il n'existe pas de script qui le regenere",
                    "le catalog est celui de la version installee ; il change avec une mise a jour du plugin"):
        assert attendu in s, "absent : %s" % attendu
    assert re.search(r"tenu a la main", t[:t.find("## Catalog source de verite")]), "le « voir plus haut » ne se resout pas"
    return "tenu a la main"


@cas("3. Defaut ancien -- la colonne de parcours de instructions/CATALOG.md est le libelle du parcours de chaque skill")
def cas3():
    if not os.path.isfile(CATALOG_MD):
        raise Saute("instructions/CATALOG.md absent : colonne non verifiable")
    c = catalogue()
    labels = {w["id"]: w["label"] for w in c["workflows"]}
    ecarts, vus = [], 0
    for l in lire(CATALOG_MD).splitlines():
        m = re.match(r"^\| `([a-z0-9-]+)` \| ([^|]+) \|", l)
        if not m or m.group(1) not in c["skills"]:
            continue
        vus += 1
        attendu = labels.get(c["skills"][m.group(1)]["workflow"])
        if m.group(2).strip() != attendu:
            ecarts.append("%s : %r au lieu de %r" % (m.group(1), m.group(2).strip(), attendu))
    assert vus >= 30, "trop peu de lignes lues (%d) : la table a change de forme ?" % vus
    assert not ecarts, "; ".join(ecarts)
    return "%d lignes conformes" % vus


@cas("4. Retrait -- les regles 2 et 3 ne racontent pas de cas vecu par un partenaire, non reproduit")
def cas4():
    t = " ".join(lire(SKILL_MD).split())
    trace = re.search(r"remontees de partenaires|Symptome RETEX|formes en cause", t)
    assert not trace, "cas vecu revenu dans le SKILL.md : %s" % trace.group(0)
    assert "jamais sous le nom de l'outil" in t and "n'est **pas** casse (#134)" in t, \
        "la regle (constat attribue a un outil) ou le diagnostic du skill « non execute » a disparu"
    return "regles gardees, sans cas vecu"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs, sautes = [], []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except Saute as e:
            sautes.append(titre)
            print("  SAUTE %s\n         %s" % (titre, e))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:500]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK%s" % (len(CAS) - len(sautes), len(CAS),
                                       " (%d saute(s), dit ci-dessus)" % len(sautes) if sautes else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
