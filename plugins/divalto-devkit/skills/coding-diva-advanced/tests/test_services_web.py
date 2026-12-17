#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le client des services web Diva que le standard livre, et ce que la page `reference/http-rest.md` en dit.

#785 : un partenaire cherchait comment appeler un service web Diva ; le standard livre un client complet
(`clientswdhub.dhsp`) que la page ne nommait pas, et la page disait que parametres et retours sont toujours au
format HMP -- le client du standard passe du XML. Decisions gardees : le module serveur `gtpmswdhub` est nomme
comme livre en objet seul, ses points d'entree dans `gttmswdhub.dhsp` (cas 2) ; la garde de version se reduit a
« livre en source au moins depuis X.5 » (cas 3).

Le cas 5 confronte les fichiers cites a un pack de sources reel, s'il est fourni : variable `DIVA_PACK_SOURCES`
(le dossier des sources du pack). Sans elle, il n'est pas joue, et la sortie le dit : il n'entre alors pas dans le
compte des cas (convention de ces suites : un cas compte est un cas execute).

Lancer :
    py coding-diva-advanced/tests/test_services_web.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(HERE), "reference", "http-rest.md")
CAS = []
PACK = os.environ.get("DIVA_PACK_SOURCES", "")
TITRE_PACK = "5. Les fichiers sources cites par la page existent dans le pack fourni (DIVA_PACK_SOURCES)"


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire():
    return io.open(PAGE, encoding="utf-8").read()


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def section():
    t = lire()
    i = t.find("### Programme standard d'exemple a lire")
    if i < 0:
        return ""
    j = t.find("\n## ", i)
    k = t.find("\n### ", i + 10)
    fins = [x for x in (j, k) if x > 0]
    return t[i:min(fins) if fins else len(t)]


@cas("1. #785 -- la page nomme le client d'exemple livre, ses routines, et ce qui porte l'operation demandee")
def cas1():
    s = plat(section())
    assert s, "section « Programme standard d'exemple a lire » absente"
    for attendu in ("clientswdhub.dhsp (et son masque clientswdhub.dhsf), client d'exemple du service web DataHub",
                    "| Appel_sw_dataset |", "envoyee par WebServiceDivaExecute (mode SOAP)",
                    "Les routines d'appel (Appel_sw_) passent toutes la meme action : <action>SYNCHRO_INFINITY_AGILEO "
                    "a WebServiceDivaExecute en mode SOAP",
                    "L'operation demandee est l'attribut nom de la balise <action>"):
        assert attendu in s, "absent : %s" % attendu
    return "client, routines, attribut nom"


@cas("2. Regle -- gtpmswdhub : livre en objet seul ; ses points d'entree dans gttmswdhub.dhsp")
def cas2():
    s = plat(section())
    for attendu in ("creer_dataset est traite par le module gtpmswdhub, livre en objet seul (gtpmswdhub.dhop, aucune "
                    "source dans le pack)", "Seuls ses points d'entree surchargeables se lisent, dans gttmswdhub.dhsp"):
        assert attendu in s, "absent : %s" % attendu
    return "objet seul"


@cas("3. Regle -- la garde de version : livre en source au moins depuis X.5")
def cas3():
    s = plat(section())
    assert "Il est livre en source au moins depuis X.5 ; pour une version plus ancienne, verifier sa presence dans " \
           "le pack." in s, s[:500]
    return "X.5"


@cas("4. Defaut ancien -- parametres et retours ne sont pas toujours au format HMP : le client du standard passe du XML")
def cas4():
    ligne = next((l for l in lire().splitlines() if l.startswith("Appel synchrone a un service web Divalto.")), "")
    assert "utilisent generalement le format HMP (voir json-xml.md) ; le client du standard passe du XML (ci-dessous)." \
        in ligne, ligne
    return "generalement"


@cas("6. ExecuterWebServiceRest est une procedure de clientswdhub.dhsp (RecordSQLRestOpen puis RecordSQLRestDiva), "
     "pas une instruction ; en REST l'action part sans <action>")
def cas6():
    t = lire()
    s = plat(section())
    assert "Toutes ces routines passent la" not in s, "l'ancienne affirmation (toutes les routines) est encore ecrite"
    for attendu in ("ou, en mode REST, par la procedure ExecuterWebServiceRest du meme fichier (RecordSQLRestOpen "
                    "puis RecordSQLRestDiva)",
                    "en mode REST (trois d'entre elles), ExecuterWebServiceRest passe SYNCHRO_INFINITY_AGILEO, sans "
                    "<action>, a RecordSQLRestDiva"):
        assert attendu in s, "absent : %s" % attendu
    assert "\n\n### Programme standard d'exemple a lire" in t, "le titre de la section suit le paragraphe sans ligne vide"
    return "procedure du fichier, forme REST"



def cas5():
    assert os.path.isdir(PACK), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % PACK
    presents = {n.lower() for n in os.listdir(PACK)}
    cites = sorted({m.lower() for m in re.findall(r"\b\w+\.dhs[pf]\b", lire(), re.I)})
    absents = [c for c in cites if c not in presents]
    assert cites and not absents, "cites absents du pack %s : %s" % (PACK, absents)
    # Le mode REST tel que la page le decrit : une procedure du fichier, qui envoie par RecordSQLRestDiva.
    client = open(os.path.join(PACK, "clientswdhub.dhsp"), "rb").read().decode("iso-8859-1")
    assert re.search(r"(?im)^\s*public\s+procedure\s+ExecuterWebServiceRest\b", client), "ExecuterWebServiceRest"
    assert re.search(r'RecordSQLRestDiva\([^)]*"SYNCHRO_INFINITY_AGILEO"', client), "RecordSQLRestDiva"
    n_rest = len(re.findall(r"(?im)^\s*ExecuterWebServiceRest\s*\(", client))
    assert n_rest == 3, "appels a ExecuterWebServiceRest : %d (la page dit trois)" % n_rest
    return "%d fichiers cites, tous presents ; mode REST conforme" % len(cites)


if PACK:
    CAS.append((TITRE_PACK, cas5))


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:400]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    if not PACK:
        print("  (non joue) %s : DIVA_PACK_SOURCES non defini, fichiers cites non confrontes a un pack" % TITRE_PACK)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
