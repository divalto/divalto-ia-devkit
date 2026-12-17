#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recenser avant de modifier : ce que la demande touche en plusieurs points, avant de proposer une action.

Six issues, une seule cause -- l'analyse ne traitait que l'exemplaire signale :
  * #644 -- une demande qui fixe la valeur d'un champ rend chaque test de ce champ constant, sans erreur ;
  * #652 -- une nouvelle sorte de ligne dans une table bute sur des verrous d'ecran poses pour toutes les fiches ;
  * #893 -- un libelle corrige sur un ecran existait en plusieurs exemplaires qui avaient derive ;
  * #901 -- le mecanisme demande pouvait deja etre programme, en plusieurs exemplaires ;
  * #634, #750, #635 -- le rappel du rapport (section 4.2, 4.4) renvoyait a « tous les callers de 4.1 ».

Decisions gardees ici : la requete de repartition est proposee, lancee en lecture apres accord ;
verrous d'ecran et valeurs imposees listes d'office ; les deux voies d'un mecanisme deja programme presentees
avec leur cout ; le conseil sur le fichier de messages est conditionnel (managing-diva-error-messages) ;
projet client ou add-on pour une cle partagee deplacee ; les ecrans qui portent un controle listes d'office.

Ce skill est pilote par Claude : ces cas verifient la CONSIGNE ecrite.

Lancer :
    py analyzing-diva-request/tests/test_recenser_avant_modifier.py
"""
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
WORKFLOW = os.path.join(SKILL, "reference", "workflow.md")
TEMPLATE = os.path.join(SKILL, "reference", "report-template.md")
CHAMP = os.path.join(SKILLS, "manipulating-dhsf-screens", "reference", "composant-champ.md")
MESSAGES = os.path.join(SKILLS, "managing-diva-error-messages", "SKILL.md")
CAS = []


class Saute(Exception):
    """Le cas ne peut pas etre joue ici (skill voisin absent) : dit, pas compte comme un succes."""


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read() if os.path.isfile(chemin) else ""


def plat(t):
    """Sans emphase, sans accents graves, sans accents, sur une ligne."""
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`]", "", t).split())


def section(texte, titre, niveau):
    """La section dont la ligne de titre est `titre` (de niveau `niveau`), jusqu'au titre de meme niveau ou de
    niveau superieur suivant ; '' si absente."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.strip() == titre:
            out = []
            for s in ls[i + 1:]:
                m = re.match(r"^(#+) ", s)
                if m and len(m.group(1)) <= niveau:
                    break
                out.append(s)
            return "\n".join(out)
    return ""


def recenser():
    return section(lire(WORKFLOW), "### Recenser avant de modifier", 3)


def sous_section(titre):
    return plat(section(recenser(), titre, 4))


@cas("#644 -- demande qui fixe la valeur d'un champ : toutes les formes de test, un verdict par site")
def cas_644():
    t = sous_section("#### Demande qui fixe la valeur d'un champ")
    assert t, "sous-section absente"
    for attendu in ("Switch / Case", "Condition(...)", "toujours vrai", "toujours faux", "inchange",
                    "Relire chaque verdict a la source", "(#644)"):
        assert attendu in t, "absent : %s" % attendu
    return "formes, verdicts, relecture"


@cas("Regle --la requete de repartition est proposee, et lancee en lecture apres accord")
def cas_requete():
    t = sous_section("#### Demande qui fixe la valeur d'un champ")
    for attendu in ("Proposer la requete (SELECT <CHAMP>, COUNT() FROM <TABLE> GROUP BY <CHAMP>",  # plat retire les *
                    "et ne la lancer, en lecture, qu'apres accord du developpeur sur la base"):
        assert attendu in t, "absent : %s" % attendu
    return "proposee, puis lancee apres accord"


@cas("#652 -- nouvelle sorte de ligne : verrous d'ecran et valeurs imposees listes d'office (decision) ; le renvoi "
     "a composant-champ.md se resout")
def cas_652():
    t = sous_section("#### Une nouvelle sorte de ligne dans une table")
    assert t, "sous-section absente"
    for attendu in ("Lister d'office", "saisie=non et obligatoire=oui de ses masques", "pour toutes les fiches",
                    "les valeurs que l'objet metier impose sans condition", "sa forme conditionnelle", "(#652)",
                    "manipulating-dhsf-screens, page reference/composant-champ.md, « Verrou de masque ou regle "
                    "conditionnelle »"):
        assert attendu in t, "absent : %s" % attendu
    page = lire(CHAMP)
    if not page:
        raise Saute("manipulating-dhsf-screens absent : renvoi non verifiable")
    assert re.search(r"(?m)^### Verrou de masque ou regle conditionnelle\s*$", page), \
        "la section citee n'existe pas dans composant-champ.md"
    return "liste d'office, renvoi resolu"


@cas("#893 -- libelle signale : le chercher soi-meme, compter les points d'emission avant de corriger")
def cas_893():
    t = sous_section("#### Un libelle signale par un ticket")
    assert t, "sous-section absente"
    for attendu in ("Ni parse_request.py ni verify_x13.py ne cherchent le texte d'un libelle", "fragment stable",
                    "Mes_Alert(<numero>)", "nombre de points d'emission et de formulations",
                    "une decision du developpeur", "managing-diva-error-messages", "(#893)"):
        assert attendu in t, "absent : %s" % attendu
    return "recherche, compte, renvoi"


@cas("#901 -- le mecanisme existe-t-il deja : chercher dans les declarations, compter les N exemplaires")
def cas_901():
    t = sous_section("#### Le mecanisme demande existe-t-il deja ?")
    assert t, "sous-section absente"
    for attendu in ("Chercher par le nom et par le commentaire", "verify_x13.py cherche les mots-cles en mot entier",
                    "dans declarations", "(4 caracteres au moins)", "Compter les exemplaires",
                    "couvert / a completer / non couvert", "(#901)"):
        assert attendu in t, "absent : %s" % attendu
    return "declarations, N exemplaires"


@cas("Regle --mecanisme deja programme : les deux voies avec leur cout, le developpeur choisit")
def cas_deux_voies():
    t = sous_section("#### Le mecanisme demande existe-t-il deja ?")
    for attendu in ("presente les deux voies, chacune avec son cout", "completer les N exemplaires",
                    "les faire appeler une fonction commune", "le developpeur choisit"):
        assert attendu in t, "absent : %s" % attendu
    tpl = plat(section(lire(TEMPLATE), "#### Mecanisme deja en place", 4))
    for attendu in ("presente les deux voies quand les copies ont diverge", "chacune avec son cout",
                    "« Recenser avant de modifier »"):
        assert attendu in tpl, "rappel du rapport -- absent : %s" % attendu
    return "page et rappel du rapport"


@cas("Rappel du rapport (section 4.2) aligne : cle partagee (decision projet / add-on), cle d'identite, valeur fixee")
def cas_rappel_42():
    t = plat(section(lire(TEMPLATE), "### Section 4.2 -- Propagation des changements", 3))
    for attendu in ("tous les appelants -- la section 4.1 n'en est qu'une recherche bornee", "Cle partagee deplacee",
                    "changer la signature dans le code d'un projet client",
                    "variante et retrait programme de l'ancienne pour une fonction publique d'add-on (#634)",
                    "Cle d'identite etendue", "Valeur d'un champ fixee", "« Recenser avant de modifier »",
                    "type 3 a forcer au CP5a"):
        assert attendu in t, "absent : %s" % attendu
    assert "tous les callers" not in lire(TEMPLATE), "« tous les callers » encore present"
    return "rappel aligne sur report-sections.md"


@cas("#635, decision -- la table et le rappel citent la section 4.4 (liste d'office des ecrans qui portent le controle)")
def cas_44():
    tpl = lire(TEMPLATE)
    assert re.search(r"(?m)^\| 4\.4 \| Autres points qui portent le meme controle \| -- \| \*\*Majeur\*\* : lister "
                     r"d'office tous les ecrans qui portent le controle \|$", tpl), "ligne 4.4 de la table absente"
    t = plat(section(tpl, "### Section 4.4 -- Autres points qui portent le meme controle", 3))
    for attendu in ("lister d'office tous les points qui le portent", "creation ET modification",
                    "la colonne que teste son Case", "(#635)"):
        assert attendu in t, "absent : %s" % attendu
    return "table et section 4.4"


@cas("Borne des propositions -- elle compte les actions, pas les sites (format et regle transverse)")
def cas_borne():
    tpl = lire(TEMPLATE)
    assert "Format par proposition (1-3 max ; la borne compte les actions, pas les sites -- une proposition liste " \
           "tous ses sites) :" in tpl, "format des propositions"
    assert re.search(r"(?m)^4\. \*\*Max 3 propositions en section 5\*\* : .*la borne compte les actions ; une "
                     r"proposition liste tous ses sites$", tpl), "regle transverse 4"
    return "deux endroits"


@cas("Le SKILL.md mene au bloc (etape 3a, ligne modifiee sur place) et reste sous 500 lignes")
def cas_skill():
    t = lire(SKILL_MD)
    ligne = next((l for l in t.splitlines() if l.startswith("**Etape 3a** --")), "")
    assert "`reference/workflow.md`, « Recenser avant de modifier »" in ligne, ligne[-200:]
    assert "### Recenser avant de modifier" in lire(WORKFLOW), "section cible absente"
    n = len(t.splitlines())
    assert n < 500, "SKILL.md : %d lignes" % n
    return "%d lignes" % n


@cas("Regle --fichier de messages : conseil conditionnel (managing-diva-error-messages)")
def cas_messages():
    t = lire(MESSAGES)
    if not t:
        raise Saute("managing-diva-error-messages absent : decision non verifiable ici")
    p = plat(t)
    for attendu in ("Ou placer un libelle emis en plusieurs points.",
                    "si le projet a deja un fichier de messages specifique (<prefixe>ferr), y placer le libelle",
                    "S'il n'en a pas, ne pas le creer en passant", "est un travail a part, a signaler au developpeur",
                    "(#893)"):
        assert attendu in p, "absent : %s" % attendu
    return "conditionnel"


@cas("Defaut ancien -- « UC » (sigle d'un document interne) quitte le rappel du rapport")
def cas_uc():
    tpl = lire(TEMPLATE)
    assert not re.search(r"\bUC\b", tpl), "« UC » encore present"
    assert "Recommandations courantes :" in tpl, "intitule de la liste des skills"
    return "retire"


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
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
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
