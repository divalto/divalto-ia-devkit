#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un verrou de masque vaut pour toutes les fiches ; une regle qui depend de la fiche se porte par programme.

#652 : une table a recu une nouvelle sorte de ligne (« desormais on gere aussi par reference ») ; les
`saisie=non` / `obligatoire=oui` de son masque, poses pour « une ligne par numero », la rendaient
inutilisable. La page du composant `champ` ne disait pas comment porter un obligatoire ou un verrou
conditionnel, et la page `XmeSetAttribut` ne disait pas que le halo n'est qu'un affichage.

Decisions gardees : l'audit des obligatoires signale un obligatoire sous condition, a verifier (cas 2) ;
sans appel au controle global de l'objet metier, les controles ne sont pas lances (cas 3). Defauts anciens
de la page `XmeSetAttribut` (cas 4) et de la section 8 du SKILL.md (cas 5) ; la valeur d'une case a cocher (#708, cas 6).

Lancer :
    py manipulating-dhsf-screens/tests/test_verrou_conditionnel.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CHAMP = os.path.join(SKILL, "reference", "composant-champ.md")
XME = os.path.join(SKILL, "reference", "xmesetattribut-dynamique.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
STRUCTURE = os.path.join(SKILL, "reference", "dhsf-structure.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def plat(t):
    return " ".join(re.sub(r"[*`]", "", re.sub(r"\n[ \t]*>", "\n", t)).split())


def section_verrou():
    """La sous-section « Verrou de masque ou regle conditionnelle », jusqu'au titre suivant ; '' si absente."""
    m = re.search(r"(?ms)^### Verrou de masque ou regle conditionnelle\s*$(.*?)(?=^#{2,3} |\Z)", lire(CHAMP))
    return m.group(1) if m else ""


@cas("1. #652 -- composant-champ.md : le verrou de masque vaut pour toutes les fiches ; obligatoire, verrou et "
     "valeur imposee conditionnels ; le halo n'est qu'un affichage (deux pages)")
def cas1():
    t = lire(CHAMP)
    i_dist = t.find("**Distinction `CHAMP_NON_SAISI` vs `CHAMP_AFF`**")
    i_verrou = t.find("### Verrou de masque ou regle conditionnelle")
    assert i_dist >= 0 and i_verrou > i_dist, "la sous-section doit suivre le paragraphe « Distinction » (%d, %d)" % (
        i_dist, i_verrou)
    s = plat(section_verrou())
    for attendu in ("saisie=non et obligatoire=oui valent pour toutes les fiches que montre le masque",
                    "| Champ obligatoire pour une partie des fiches |", "FieldIsMandatory = true sous un if",
                    "XmeSetAttribut(\"<objet>\", AN_VISIBILITE, AV_GRISE)", "| Valeur imposee |",
                    "obligatoire=oui ne peut pas etre leve par programme"):
        assert attendu in s, "composant-champ.md -- absent : %s" % attendu
    x = plat(lire(XME))
    for attendu in ("AN_HALO_CHAMP_OBLIGATOIRE | 33 | Halo \"champ obligatoire\" (TRUE / FALSE) -- attribut "
                    "d'affichage seul",
                    "AN_HALO_CHAMP_OBLIGATOIRE est un attribut d'affichage : il ne rend pas la saisie obligatoire.",
                    "il n'efface pas le halo d'un champ declare obligatoire=oui"):
        assert attendu in x, "xmesetattribut-dynamique.md -- absent : %s" % attendu
    return "page du champ et page XmeSetAttribut"


@cas("2. Decision -- la page dit que l'audit signale un obligatoire sous condition, a verifier")
def cas2():
    s = plat(section_verrou())
    assert "L'audit audit_champs_obligatoires.py signale un tel champ a part, a verifier : un halo conditionnel a " \
           "pu etre oublie" in s, s[:600]
    return "signale, a verifier"


@cas("3. Decision -- l'obligatoire de l'objet metier ne s'applique a l'ecran que si le zoom appelle "
     "le controle global")
def cas3():
    s = plat(section_verrou())
    assert "applique a l'ecran seulement si le zoom appelle le controle global de l'objet metier (Check_<E>)" in s, \
        s[:600]
    return "appel au controle global"


@cas("4. Defaut ancien -- AV_ILLISIBLE n'est pas « lecture seule » : objet illisible, pour texte, champ et "
     "multi-choix en affichage (documentation XmeSetAttribut)")
def cas4():
    ligne = next((l for l in lire(XME).splitlines() if l.startswith("| `AV_ILLISIBLE` |")), "")
    assert ligne, "ligne AV_ILLISIBLE absente"
    assert "Lecture seule" not in ligne, ligne
    assert "Objet illisible -- seulement pour un texte, un champ (hors champ cache) et un multi-choix (hors " \
           "tableau), en affichage uniquement" in ligne, ligne
    return "ligne corrigee"


@cas("5. Defaut ancien (decision) -- section 8 du SKILL.md : l'ecran ne refuse le champ vide que si le zoom appelle "
     "Check_<E> ; l'obligatoire sous condition est signale a part")
def cas5():
    t = lire(SKILL_MD)
    m = re.search(r"(?ms)^### 8\. audit_champs_obligatoires\.py.*?(?=^### |\Z)", t)
    assert m, "section 8 absente"
    s = plat(m.group(0))
    assert "L'ecran refuse quand meme le champ vide" not in s, "l'ancienne premisse est encore ecrite"
    for attendu in ("Si le zoom appelle le controle global (Check_<E>), l'ecran refuse le champ vide",
                    "sinon le controle n'est pas lance et le vide passe (appel_controle)",
                    "le tableau entite / champ / cle / masque / page / constat",
                    "Un obligatoire sous condition (sous un if du case) est signale a part, a verifier"):
        assert attendu in s, "absent : %s" % attendu
    n = len(t.splitlines())
    assert n < 500, "SKILL.md : %d lignes" % n
    return "%d lignes" % n


@cas("6. #708 (defaut ancien) -- la valeur cochee et la valeur non cochee se declarent case par case (valeur=) ; "
     "le standard ecrit valeur=\"2\",\"1\" (cochee = 2), 40 cases l'inverse")
def cas6():
    t = lire(STRUCTURE)
    s = plat(t)
    assert "coche = 2, jamais 0" not in s, "l'ancienne regle absolue est encore ecrite"
    for attendu in ("La valeur cochee et la valeur non cochee se declarent case par case, dans la ligne valeur= de "
                    "[param_case]", "documentation « Objet Case a cocher »",
                    "valeur=\"2\",\"1\" -- cochee = 2, non cochee = 1 -- sur 8 226 des 8 564 cases",
                    "mais 40 declarent valeur=\"1\",\"2\" : lire la ligne avant de juger un test"):
        assert attendu in s, "dhsf-structure.md -- absent : %s" % attendu
    return "case par case, mesure"



@cas("7. Defaut ancien -- les restrictions de AV_ILLISIBLE sont celles de la documentation (« XmeSetAttribut »), chacune "
     "une fois ; les autres valeurs de visibilite s'appliquent")
def cas7():
    t = lire(XME)
    m = re.search(r"(?ms)^`AV_ILLISIBLE` n'est pas applicable a :\s*\n(.*?)\n\n", t)
    assert m, "liste des restrictions introuvable"
    items = [re.sub(r"[*`]", "", l[2:]).strip().lower() for l in m.group(1).splitlines() if l.startswith("- ")]
    assert len(items) == len(set(items)), "item en double : %s" % items
    texte = " ; ".join(items)
    # Objets dont la documentation dit « AN_VISIBILITE (sauf AV_ILLISIBLE) », hors et dans un tableau.
    for attendu in ("bitmap_constante", "bitmap_variable", "cadres", "boutons", "cases a cocher", "multi-choix en saisie",
                    "groupes, groupes de radio-boutons", "onglets", "radio-boutons", "rich-text", "champs caches",
                    "dans un tableau : arbre, multi-choix"):
        assert attendu in texte, "absent de la liste : %s -- %s" % (attendu, items)
    assert sum(1 for i in items if "onglet" in i) == 1 and sum(1 for i in items if "rich-text" in i) == 1, items
    p = plat(t)
    assert "seul AV_ILLISIBLE est exclu : AV_VISIBLE, AV_GRISE et AV_CACHE s'appliquent" in p, "valeurs admises"
    assert "AV_CACHE uniquement" not in p, "l'ancienne consigne (AV_VISIBLE / AV_CACHE uniquement) est encore ecrite"
    return "%d restrictions, sans doublon" % len(items)


@cas("8. La mesure du SKILL.md dit pourquoi aucun obligatoire sous condition n'est signale : le standard en porte, hors "
     "de la comparaison")
def cas8():
    t = lire(SKILL_MD)
    ligne = plat(next((l for l in t.splitlines()
                       if l.startswith("Mesure au standard : 180 constats sur 806 couples")), ""))
    for attendu in ("dont 39 sans appel direct a Check_<E> dans le zoom",
                    "aucun obligatoire sous condition signale : le standard en porte 23 (6 objets metier), tous hors de "
                    "la comparaison", "17 en case a cocher, multi-choix ou groupe radio", "4 sans masque apparie",
                    "2 absents des masques apparies"):
        assert attendu in ligne, "absent : %s -- %s" % (attendu, ligne)
    n = len(t.splitlines())
    assert n < 500, "SKILL.md : %d lignes" % n
    return "%d lignes" % n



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
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
