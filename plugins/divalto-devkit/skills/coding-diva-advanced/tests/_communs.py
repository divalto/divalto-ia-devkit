# -*- coding: utf-8 -*-
"""Helpers partages par les suites de tests de ce skill.

**Pourquoi un module partage plutot qu'un copier-coller.** Ces deux fonctions ont ete
dupliquees dans deux suites, et le meme defaut a ete corrige deux fois. A la troisieme
suite, la divergence devenait certaine -- c'est exactement le motif tracé
(une amelioration livree dans une copie ne se propage pas a sa voisine). Les suites de ce
skill importent donc ici.
"""
import io
import os
import re


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def nu(texte):
    """Texte depouille du balisage d'emphase Markdown.

    ATTENTION -- ne PAS ajouter `_` a la classe supprimee. Defaut ancien : l'y ajouter
    (pour les italiques `_texte_`) **mutilait tous les identifiants** : `H_EOF` devenait
    `HEOF`, `ZOOM_SQL_CONDITION_NORMALE` devenait `ZOOMSQLCONDITIONNORMALE`, et trois cas
    echouaient sur des chaines pourtant presentes dans la page. Dans ces pages l'emphase
    s'ecrit avec `*`, jamais avec `_` -- et l'underscore est partout dans les noms DIVA.
    """
    return re.sub(r"[*`]", "", texte)


def plat(chemin):
    """Texte du fichier, aplati sur une seule ligne.

    Deux normalisations, chacune venue d'un test qui echouait a tort :

    - la prose est **enveloppee** : chercher une chaine litterale casse au moindre
      reformatage, donc on replie tout sur une ligne ;
    - le marqueur de citation `>` est retire **apres une indentation eventuelle** -- une
      citation imbriquee dans une liste s'ecrit `  > ...`, et ne retirer que le `>` collé
      au saut de ligne laissait des fragments comme « rien a > voir ».
    """
    return " ".join(re.sub(r"\n[ \t]*>", "\n", lire(chemin)).split())



def lire_si(chemin):
    """Comme `lire`, mais '' si le fichier n'existe pas : rejouee sur l'etat d'avant une page neuve,
    une suite echoue cas par cas au lieu de s'arreter a la lecture."""
    return lire(chemin) if os.path.isfile(chemin) else ""


def section(texte, titre):
    """La section de niveau 2 dont la ligne de titre commence par `titre`, jusqu'au titre de niveau 2
    suivant (ses sous-sections `###` comprises) ; '' si elle n'existe pas."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.strip().startswith(titre):
            out = [l]
            for s in ls[i + 1:]:
                if s.startswith("## "):
                    break
                out.append(s)
            return "\n".join(out)
    return ""


def bloc(texte, debut):
    """Le bloc qui commence par `debut` -- ligne de table, puce, element numerote, paragraphe ou
    citation -- avec ses lignes de suite, aplati sur une ligne ; '' s'il n'existe pas. Une ligne de
    table est un bloc a elle seule ; une citation va jusqu'au dernier `>`."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.lstrip().startswith(debut):
            citation = l.lstrip().startswith(">")
            out = [l.strip()]
            for s in ls[i + 1:]:
                st = s.strip()
                if citation:
                    if not st.startswith(">") or st == ">":
                        break
                    out.append(st.lstrip("> ").strip())
                elif (not st or st.startswith(("- ", "#", "|", ">", "```"))
                      or re.match(r"\d+\.\s", st)):
                    break
                else:
                    out.append(st)
            return " ".join(out)
    return ""


def codes_diva(texte):
    """Les blocs de code ```diva du texte, chacun en une chaine."""
    return re.findall(r"```diva\n(.*?)```", texte, re.S)



def phrases(texte):
    """Les phrases de la prose, pour les gardes de relecture. Une ligne de table, un titre, une ligne
    de code, un element de liste et une citation commencent chacun une unite ; les lignes de suite d'un
    paragraphe, d'un element ou d'une citation y sont recollees, puis l'unite est coupee aux points.
    (Recoller une table ou une liste entiere en une seule phrase y faisait voisiner des mots de lignes
    differentes : une garde y lisait une affirmation que personne n'a ecrite.)"""
    unites, courant, etat = [], [], {"code": False, "citation": False}

    def vider():
        if courant:
            unites.append(" ".join(" ".join(courant).split()))
            del courant[:]

    for l in texte.splitlines():
        st = l.strip()
        if st.startswith("```"):
            vider()
            etat["code"] = not etat["code"]
            continue
        if etat["code"] or st.startswith(("|", "#")):
            vider()
            if st:
                unites.append(st)
            continue
        if not st:
            vider()
            etat["citation"] = False
            continue
        if st.startswith(">"):
            if not etat["citation"]:
                vider()
            etat["citation"] = True
            courant.append(st.lstrip(">").strip())
            continue
        if etat["citation"] or st.startswith(("- ", "* ")) or re.match(r"\d+\.\s", st):
            vider()
            etat["citation"] = False
        courant.append(st)
    vider()
    out = []
    for u in unites:
        out.extend(x for x in re.split(r"(?<=[.!?])\s+", u) if x)
    return out
