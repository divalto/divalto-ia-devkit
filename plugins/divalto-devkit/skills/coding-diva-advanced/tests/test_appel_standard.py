#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'appel au standard dans une surcharge : reference/recordsql-advanced.md (explorateur) et
reference/overwrite-pattern.md (pattern canonique).

Venu de #935 : pour ajouter un critere a l'explorateur de pieces, on surcharge la procedure qui
construit ses filtres, `Initialiser_ClausesWhere_ListeNumeroPiece`. Elle n'est pas vide au standard :
elle pose les filtres sur la categorie de client et de fournisseur et celui des pieces inter-agences,
sous la condition `CATCOD` (`gtttpceexp.dhsp:143` et `:188`, pack X.13). Une surcharge qui ne la
rappelle pas les perd, sans message.

Regle : l'absence d'un `Standard.` dans une surcharge est souvent un oubli et doit
etre signalee en relecture -- sauf remplacement voulu et dit ; la regle 1 du pattern canonique dit
donc « par defaut » et non plus « toujours », comme la ligne de la liste « Regles » (qui disait
« systematiquement »). Ce n'est pas une regle absolue : le
contexte decide. Une garde a liste fermee de phrases relues le tient (meme conception que
`test_contrat_condition.py` et `test_explorateur.py`, dont elle reprend la decoupe et la
normalisation : voir l'en-tete de la garde).

Les numeros de ligne cites par la page sont gardes tels qu'ecrits, pas recalcules : le pack standard
n'est pas livre avec le skill.

Lancer :
    py coding-diva-advanced/tests/test_appel_standard.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import lire, section  # noqa: E402
# decoupe, normalisation, lecture par bloc et moteur de garde : ceux de test_explorateur.py, pour
# qu'une correction de l'un vaille pour l'autre
from test_explorateur import exiger, garde, liens_resolus, normaliser, phrases_entieres, porteur  # noqa: E402

EXPLORATEUR = os.path.join(SKILL, "reference", "recordsql-advanced.md")
SURCHARGE = os.path.join(SKILL, "reference", "overwrite-pattern.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


# --- garde : liste FERMEE des phrases sur l'ABSENCE d'appel au standard ------------------------------
# La decision dit ce que les pages ne font PAS : faire de l'absence de `Standard.` une regle absolue
# (« toujours une erreur », « ne compile pas », « interdit »), ou au contraire la declarer sans
# importance ; et la regle d'ecriture dit « par defaut », plus « toujours ». Toute phrase des pages du
# plugin qui nomme un appel au standard (`Standard.<x>`, « appel au standard », « (r)appelle(r) le
# standard ») ET son absence (« n'appelle pas », « ne pas l'appeler », « ne rappelle pas », « sans
# appel », « omettre », « oubli », « absence »...) OU une obligation (« toujours »,
# « systematiquement », « obligatoire », « imperativement ») doit etre l'une des phrases relues ; toute
# autre est refusee, fausse ou juste : elle se fait relire, puis s'ajoute a la liste. Une phrase relue
# disparue des pages est refusee aussi.
# `\bstandard\.` et non `standard\.` : `herites_du_standard.raison` (linting-diva-code) est un nom de
# champ JSON, pas un appel -- vu a la mesure du declencheur.
# Decoupe : la phrase ENTIERE, sans coupe sur `;` -- coupee, la regle 1 (« Par defaut, appeler
# `Standard.<proc>()` ... ; ne pas l'appeler doit etre un remplacement voulu et dit ») separait la
# moitie qui nomme le standard de celle qui parle de ne pas l'appeler, et la garde ne la voyait pas.
# Limite : une cellule, une ligne de code, une phrase sont des unites. « L'omettre cree une dette »
# apres une phrase qui nomme `Standard.` n'est pas vue (pronom) ; une absence ou une obligation dite
# sans ses mots (« la surcharge remplace le standard », « il faut appeler le standard ») non plus.
NOMME = re.compile(r"\bstandard\.[<a-z_]|appel (?:au|du) standard|(?:appelle|rappelle|appeler|rappeler) "
                   r"(?:pas |plus )?(?:le|au) standard")
ABSENCE = re.compile(r"n'appelle pas|ne l'appelle pas|ne rappelle pas|ne le rappelle pas|ne pas (?:l')?appeler|"
                     r"sans (?:l')?appel|\bomet|\bomis|omettre|oubli|absence|absent|manque")
OBLIGATION = re.compile(r"toujours|systematiquement|obligatoire|imperativement")


def sujet_absence(m):
    return bool(NOMME.search(m) and (ABSENCE.search(m) or OBLIGATION.search(m)))


RELUES_ABSENCE = {
    # la phrase de la decision : souvent un oubli, a verifier et signaler, sauf remplacement voulu et dit
    "**En relecture**, une procedure surchargee qui n'appelle pas `Standard.<proc>()` est souvent un "
    "oubli : a verifier et a signaler, sauf remplacement voulu et dit -- exemple, les filtres perdus de "
    "l'explorateur de pieces ([recordsql-advanced.md](recordsql-advanced.md), section « Explorateur »)",
    # le constat de l'explorateur : ce que perd CETTE surcharge, lu dans le standard
    "Une surcharge qui ne rappelle pas `Standard.Initialiser_ClausesWhere_ListeNumeroPiece` perd ces "
    "filtres, sans message (l'appel au standard dans une surcharge : [overwrite-pattern.md]"
    "(overwrite-pattern.md), « Pattern canonique de surcharge de procedure »)",
    # preexistantes, relues : une dette, pas une erreur ; le remplacement voulu est une forme admise
    "**Omettre `Standard.<hook>()`** -- meme si le standard est vide aujourd'hui, ca cree une dette de "
    "compatibilite ascendante (cf",
    "**Un traitement du standard se change en le surchargeant** dans le `[diva]` de la surcharge : une "
    "`Procedure` du meme nom, **sans** `Public` (le standard la declare `Public Procedure`), dont le corps "
    "appelle `Standard.<nom>` si le traitement standard doit garder son effet, ou ne l'appelle pas s'il "
    "doit etre remplace",
    # la regle 1 du pattern canonique et la ligne de la liste « Regles » : « par defaut », et ne pas
    # appeler le standard est un remplacement voulu et dit
    "par defaut, appeler standard.<proc>() -- meme si le standard est vide aujourd'hui ; ne pas l'appeler "
    "doit etre un remplacement voulu et dit",
    "appeler standard.<proc>() par defaut, en premier, et structurer le test sur le flag d'acceptation ; ne "
    "pas l'appeler doit etre un remplacement voulu et dit",
}
FORMES_ABSENCE = (
    # la regle d'ecriture remise a l'absolu (mutations)
    "1. **Toujours appeler `Standard.<proc>()`** -- meme si le standard est vide aujourd'hui.",
    "- Appeler `Standard.<proc>()` systematiquement, en premier, et structurer le test sur le flag "
    "d'acceptation",
    "1. **Toujours appeler `Standard.<proc>()`** -- meme si le standard est vide aujourd'hui (par defaut ; ne "
    "pas l'appeler doit etre un remplacement voulu et dit).",
    "Une surcharge qui n'appelle pas `Standard.<proc>()` est une erreur.",
    "Ne pas appeler `Standard.<X>` est toujours un oubli.",
    "L'absence de `Standard.<proc>()` est interdite dans une surcharge.",
    "Une procédure surchargée sans appel au standard ne compile pas.",
    "Signaler en erreur bloquante toute surcharge qui n'appelle pas `Standard.<X>`.",
    "Une surcharge qui n'appelle pas `Standard.<X>` est un remplacement voulu : rien à signaler.",
    "Omettre `Standard.<proc>()` n'a aucune conséquence tant que le standard est vide.",
    "| `Standard.<proc>()` absent | erreur |",
)
REFORMATE_ABSENCE = ("**En relecture**, une procedure surchargee qui n'appelle pas\n`Standard.<proc>()` est "
                     "*souvent* un oubli :  a verifier et a signaler, sauf remplacement voulu et dit -- "
                     "exemple, les filtres perdus de\nl'explorateur de pieces ([recordsql-advanced.md]"
                     "(recordsql-advanced.md), section « Explorateur »).\n")


# ------------------------------------------------------------------------------------------------

@cas("Regle (#935) -- la procedure du standard qui construit les filtres de "
     "l'explorateur pose ses propres filtres ; une surcharge qui ne rappelle pas Standard. les perd, "
     "sans message")
def cas_explorateur():
    s = section(lire(EXPLORATEUR), "## Explorateur")
    assert s, "section « Explorateur » absente"
    b = porteur(s, "Standard.Initialiser_ClausesWhere_ListeNumeroPiece")
    exiger(b, "n'est pas vide au standard", "gtttpceexp.dhsp:143", "categorie de client",
           "categorie de fournisseur", "inter-agences", "CATCOD", "gtttpceexp.dhsp:188",
           "ne rappelle pas", "perd ces filtres", "sans message", "overwrite-pattern.md")
    liens_resolus(EXPLORATEUR, porteur(s, "Standard.Initialiser_ClausesWhere_ListeNumeroPiece", brut=True))
    assert "## pattern canonique de surcharge de procedure" in lire(SURCHARGE).lower(), "section citee absente"
    return "procedure et lignes du standard, filtres perdus sans message, renvoi resolu"


@cas("Regle -- en relecture, une procedure surchargee sans Standard.<proc>() est "
     "souvent un oubli : a verifier et a signaler, sauf remplacement voulu et dit")
def cas_surcharge():
    s = section(lire(SURCHARGE), "## Pattern canonique de surcharge de procedure")
    assert s, "section « Pattern canonique de surcharge de procedure » absente"
    b = porteur(s, "souvent un oubli")
    exiger(b, "en relecture", "n'appelle pas Standard.<proc>()", "a verifier", "a signaler",
           "sauf remplacement voulu et dit", "recordsql-advanced.md")
    liens_resolus(SURCHARGE, porteur(s, "souvent un oubli", brut=True))
    return "phrase de relecture dans le pattern canonique, exemple de l'explorateur, lien resolu"


@cas("Regle 1 du pattern canonique : par defaut, appeler Standard.<proc>() ; "
     "ne pas l'appeler doit etre un remplacement voulu et dit")
def cas_regle1():
    # avant ce cas, aucune suite du skill ne lisait la regle 1 : y remettre « Toujours appeler »
    # laissait tout vert (mutation jouee contre run_all.py)
    s = section(lire(SURCHARGE), "## Pattern canonique de surcharge de procedure")
    assert s, "section « Pattern canonique de surcharge de procedure » absente"
    b = porteur(s, "Standard.<proc>()", "meme si le standard est vide")
    exiger(b, "par defaut", "ne pas l'appeler", "remplacement voulu et dit", "dette de compatibilite")
    refuser_obligation(porteur(s, "Standard.<proc>()", "meme si le standard est vide", brut=True))
    return "regle 1 : par defaut, remplacement voulu et dit, la dette gardee, ni « toujours » ni « systematiquement »"


def refuser_obligation(bloc_brut):
    """Refuse « toujours » / « systematiquement » / « obligatoire » / « imperativement » dans la
    PROPOSITION qui dit d'appeler `Standard.` (la phrase coupee sur `;`) : « Toujours appeler ... (par
    defaut ...) » porte les mots exiges et se contredit (mutation). Les autres propositions
    ne sont pas lues ici : « ne pas l'appeler doit toujours etre un remplacement voulu et dit » est juste
    -- elle renforce l'exigence sur le remplacement, pas sur l'appel ; la garde a liste fermee,
    elle, la fait relire comme toute reformulation."""
    assert bloc_brut, "bloc porteur absent"
    for p in phrases_entieres(bloc_brut):
        for prop in re.split(r"\s*;\s*", p):
            if re.search(r"\bstandard\.", prop) and re.search(r"\bappel", prop):
                assert not OBLIGATION.search(prop), (
                    "la proposition qui dit d'appeler Standard. le rend absolu (« toujours », « systematiquement »"
                    "...) : la regle d'ecriture dit « par defaut », ne pas l'appeler etant un remplacement voulu "
                    "et dit -- %s" % prop[:200])


@cas("Regle -- la liste « Regles » d'overwrite-pattern.md dit comme la regle 1 : par "
     "defaut, appeler Standard.<proc>() ; ne pas l'appeler doit etre un remplacement voulu et dit")
def cas_regles_liste():
    # la ligne a dit « systematiquement » ; aucun cas ne la lisait
    s = section(lire(SURCHARGE), "## Regles")
    assert s, "section « Regles » absente"
    b = porteur(s, "Appeler Standard.<proc>()", "flag d'acceptation")
    exiger(b, "par defaut", "en premier", "ne pas l'appeler", "remplacement voulu et dit")
    refuser_obligation(porteur(s, "Appeler Standard.<proc>()", "flag d'acceptation", brut=True))
    return "ligne de la liste « Regles » : par defaut, remplacement voulu et dit, sans obligation"


@cas("Pas de regle absolue : liste fermee des phrases qui parlent de "
     "l'absence d'appel au standard")
def cas_garde():
    n_pages, n_vues = garde(sujet_absence, RELUES_ABSENCE, FORMES_ABSENCE, REFORMATE_ABSENCE,
                            decoupe=phrases_entieres)
    return "%d pages lues, %d phrases sur l'absence d'appel au standard, toutes relues ; %d formes " \
           "refusees" % (n_pages, n_vues, len(FORMES_ABSENCE))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:900]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
