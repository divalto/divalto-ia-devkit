#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Champ reel ou groupe : ce qui a une colonne SQL (`reference/dhsd-5-zones.md`).

#637 : un partenaire a cherche longtemps pourquoi `FullRef`, `GrRef` n'existaient pas en base :
ce sont des groupes, et ce sont leurs sous-champs qui ont une colonne. Aucune page ne le disait,
ni comment le savoir. Le cas 1 confronte l'exemple ecrit dans la page a la regle : le dictionnaire
fictif de la page, lu comme le fait le cas, doit donner exactement les colonnes que la page annonce.
Regle (cas 2) : la page dit que le 4e drapeau de `Flags=` est la case « Masque
pour SQL » -- verifie dans l'editeur de dictionnaire le 2026-10-12 : en global dans la declaration
du champ, en local dans un `[PROPLOC]` de la table ou le `Flags=` PRECEDE le `Nom=`.
Defaut ancien (cas 3) : six endroits de quatre pages disaient que
`NomOdbc=` est le nom de la colonne SQL ; la colonne porte le `Nom=` (mesure : sur 11 242 champs
de tables du standard X.13 dont le `NomOdbc` differe, aucune colonne ne porte le seul `NomOdbc`).

Lancer :
    py managing-diva-dictionaries/tests/test_colonne_sql.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
PLUGIN_SKILLS = os.path.dirname(SKILL)
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(*parties):
    with open(os.path.join(*parties), encoding="utf-8") as f:
        return f.read()


def plat(texte):
    return re.sub(r"\s+", " ", re.sub(r"(?m)^\s*>\s?", "", texte))


def section(texte, titre):
    i = texte.index(titre)
    fin = re.search(r"(?m)^#{2,3} ", texte[i + len(titre):])
    return texte[i:i + len(titre) + fin.start()] if fin else texte[i:]


PAGE = lire(SKILL, "reference", "dhsd-5-zones.md")
TITRE = "### Champ reel ou groupe : ce qui a une colonne SQL"


def colonnes(dico, table):
    """La regle de la page, appliquee a un extrait de dictionnaire : 4e drapeau effectif (local
    du [PROPLOC] s'il ne vaut pas `i`, sinon global) ; tout niveau qui n'est pas `o` a sa
    colonne, et on descend TOUJOURS dans la composition [CHAMPR] -- sous un niveau a `n` comme
    sous un niveau a `o` (essai de synchro : un groupe a `n` et ses deux sous-champs a `n` ont
    donne trois colonnes)."""
    globaux, locaux, champs, compo = {}, {}, [], {}
    bloc = sous = nom_courant = table_courante = compose = None
    attente = None
    for s in (l.strip() for l in dico.split("\n")):
        if s.startswith("[") and s.endswith("]"):
            t = s[1:-1].upper()
            if t in ("CHAMPS", "PROPLOC", "CHAMPL"):
                sous, attente = t, None
            elif t.startswith("/"):
                sous = None
            else:
                bloc, sous, nom_courant = t, None, None
                if t != "TABLE":
                    table_courante = None
            continue
        m = re.match(r"(?i)^nom\s*=\s*([A-Za-z_]\w*)", s)
        f = re.match(r"(?i)^flags\s*=\s*(.+)$", s)
        if bloc == "CHAMP":
            if m and nom_courant is None:
                nom_courant = m.group(1)
            if f and nom_courant:
                globaux[nom_courant.lower()] = f.group(1).split(",")[3].strip()
        elif bloc == "TABLE" and sous is None and m and table_courante is None:
            table_courante = m.group(1)
        elif bloc == "TABLE" and sous == "CHAMPS" and m and table_courante == table:
            champs.append(m.group(1))
        elif bloc == "TABLE" and sous == "PROPLOC" and table_courante == table:
            if f:
                attente = f.group(1).split(",")[3].strip()
            elif m:
                if attente and attente != "i":
                    locaux[m.group(1).lower()] = attente
                attente = None
        elif bloc == "CHAMPR" and sous is None and m:
            compose = m.group(1).lower()
        elif bloc == "CHAMPR" and sous == "CHAMPL" and m and compose:
            compo.setdefault(compose, []).append(m.group(1))
    res = []

    def descendre(nom, chemin=()):
        drapeau = locaux.get(nom.lower(), globaux.get(nom.lower()))
        if drapeau != "o":
            res.append(nom.upper())
        if nom.lower() in chemin:
            return
        for sousc in compo.get(nom.lower(), []):
            descendre(sousc, chemin + (nom.lower(),))
    for c in champs:
        descendre(c)
    return res


def exemples(sec):
    """Les paires (bloc ```ini, table et colonnes que la page annonce juste apres), dans l'ordre."""
    paires = []
    for m in re.finditer(r"```ini\n(.*?)```", sec, re.S):
        annonce = re.search(r"Colonnes de la table `(\w+)` : ((?:`\w+`(?:, )?)+)",
                            plat(sec[m.end():]))
        if annonce:
            paires.append((m.group(1), annonce.group(1), re.findall(r"`(\w+)`", annonce.group(2))))
    return paires


@cas("cas 1 -- #637 : chaque exemple de la page, lu par la regle, donne les colonnes que la page annonce")
def cas1():
    assert TITRE in PAGE, "la page ne dit pas ce qui a une colonne SQL : section absente"
    sec = section(PAGE, TITRE)
    paires = exemples(sec)
    assert paires, "aucun exemple de dictionnaire suivi de ses colonnes dans la section"
    for bloc, table, attendues in paires:
        obtenues = colonnes(bloc, table)
        assert obtenues == attendues, "%s : la page annonce %s, la regle donne %s" % (table, attendues, obtenues)
    assert "GrRef" in sec and "FullRef" in sec and "#637" in sec, "l'exemple du partenaire manque"


@cas("cas 4 -- essai de synchro : un groupe a `n` dont les sous-champs sont a `n` a sa colonne ET les leurs")
def cas4():
    sec = section(PAGE, TITRE)
    plate = plat(sec)
    assert "jamais les deux" not in plate and "n'en ont pas" not in plate, \
        "la page dit encore qu'un groupe a `n` exclut ses sous-champs"
    assert re.search(r"essai de synchro", plate) and re.search(r"\*\*trois\*\* colonnes", plate), \
        "la page ne cite pas l'essai de synchro (trois colonnes)"
    # Les deux sources : la documentation, citee par le titre de sa page, dit la regle champ par
    # champ ; l'essai la mesure sur UN niveau de composition.
    assert re.search(r"page « Champs », propriete « Masqué pour SQL »", plate) \
        and re.search(r"porte sur un seul niveau de composition", plate), \
        "la page ne cite pas la documentation par son titre, ou fait porter a l'essai plus d'un niveau"
    doubles = []
    for bloc, table, attendues in exemples(sec):
        groupes = re.findall(r"(?m)^nom=(\w+)$", bloc)
        for g in groupes:
            compo = re.search(r"(?ms)^nom=%s\n\[CHAMPL\]\n(.*?)\[/CHAMPL\]" % g, bloc).group(1)
            membres = [x.upper() for x in re.findall(r"(?m)^Nom=(\w+),", compo)]
            if g.upper() in attendues and membres and all(x in attendues for x in membres):
                doubles.append((table, g.upper(), membres))
    assert doubles, "aucun exemple de la page n'annonce un groupe ET ses sous-champs en colonnes"
    table, g, membres = doubles[0]
    bloc = [b for b, t, _ in exemples(sec) if t == table][0]
    obtenues = colonnes(bloc, table)
    assert g in obtenues and all(x in obtenues for x in membres) and len(membres) == 2, \
        "%s : la regle donne %s, attendu le groupe %s et ses deux sous-champs" % (table, obtenues, g)


@cas("cas 2 -- decision : le 4e drapeau est la case « Masque pour SQL » ; en local, Flags= avant Nom=, i = herite")
def cas2():
    sec = plat(section(PAGE, TITRE))
    assert re.search(r"4e drapeau de `Flags=` est la case « Masque pour SQL »", sec), "decision non ecrite"
    assert "herite" in sec and "precede" in sec, "la forme locale n'est pas dite"
    bloc = re.findall(r"```ini\n(.*?)```", section(PAGE, TITRE), re.S)[0]
    proploc = re.search(r"\[PROPLOC\]\n(.*?)\[/PROPLOC\]", bloc, re.S).group(1).strip().split("\n")
    assert proploc[0].startswith("Flags=") and proploc[1].startswith("Nom="), \
        "dans l'exemple, le Flags= du [PROPLOC] ne precede pas le Nom= : %s" % proploc


@cas("cas 3 -- defaut ancien : aucune page du plugin ne donne NomOdbc= pour le nom de la colonne SQL")
def cas3():
    # Toutes les pages du plugin : une cinquieme portait la meme erreur, dans un autre skill,
    # qu'une liste de pages nommees ne pouvait pas voir.
    # Deux formes de plus, dans les skills de migration : la colonne dite porteuse du NomOdbc, et le
    # NomOdbc pris pour critere d'un nom SQL qui differe (preparation et lancement d'A5PMMAJ).
    faux = re.compile(r"(?i)nom SQL (si different|a utiliser|a employer)|\{Nom_SQL\}"
                      r"|NomOdbc`? du dictionnaire est traduit en SQL"
                      r"|colonnes? SQL portent? le `?NomOdbc"
                      r"|sans `?NomOdbc`? vs standard avec `?NomOdbc")
    vues = 0
    for racine, _d, fichiers in os.walk(PLUGIN_SKILLS):
        for f in fichiers:
            if f.endswith(".md"):
                vues += 1
                chemin = os.path.join(racine, f)
                assert not faux.search(plat(lire(chemin))), \
                    "%s donne encore NomOdbc pour le nom SQL" % os.path.relpath(chemin, PLUGIN_SKILLS)
    assert vues > 100, "balayage trop court : %d pages" % vues
    ligne = [l for l in PAGE.split("\n") if l.startswith("| `NomOdbc=`")]
    assert ligne and "porte le `Nom=`" in ligne[0], ligne
    full = [l for l in lire(SKILL, "reference", "taxonomie-suffixes.md").split("\n") if l.startswith("| `Full`")]
    assert full and "groupe" in full[0] and "4e drapeau" in full[0], full


@cas("cas 5 -- meme defaut pour une TABLE : aucune page ni gabarit ne donne son NomOdbc pour le nom SQL")
def cas5():
    # Le graphe diva-mcp (schema mcp-1) porte `DictTable.nomodbc`, et son get_schema l'appelle « the SQL
    # name » ; get_table_schema le rend sous `sql_name`. Mesure (scripts SQL du standard X.13, 223c,
    # 1 310 fichiers) : une table y est toujours nommee par son nom (`CLI` 378 fois, `T017` 54,
    # `SOC` 1 615), jamais par son NomOdbc (`Client`, `Table_Depot`, `Societe` : 0). Les pages de
    # querying-diva-graph et un commentaire de creating-diva-entity disaient le contraire.
    faux = re.compile(r"(?i)`?nomodbc`?\)?\s*(?::|\(|--)\s*le nom SQL"
                      r"|nom SQL \(`?(?:DictTable\.)?nomodbc`?\)"
                      r"|nom SQL \(`(?:Client|Table_Depot)`\)"
                      r"|nom SQL \(`table_name=\"Table_Depot\""
                      r"|`table_name` son nom SQL"
                      r"|leur nom de dictionnaire ou leur nom SQL")
    vues = 0
    for racine, _d, fichiers in os.walk(PLUGIN_SKILLS):
        if os.sep + "tests" in racine:
            continue
        for f in fichiers:
            if f.endswith((".md", ".cypher")):
                vues += 1
                chemin = os.path.join(racine, f)
                m = faux.search(plat(lire(chemin)))
                assert not m, "%s donne le NomOdbc d'une table pour son nom SQL : %r" % (
                    os.path.relpath(chemin, PLUGIN_SKILLS), m.group(0))
    assert vues > 100, "balayage trop court : %d pages" % vues
    pieges = plat(lire(PLUGIN_SKILLS, "querying-diva-graph", "reference", "mcp-query-pitfalls.md"))
    assert "`nomodbc` n'est pas le nom SQL" in pieges and "1 310" in pieges, \
        "mcp-query-pitfalls.md ne dit plus pourquoi la regle differe de get_schema"


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    for titre, fn in CAS:
        try:
            fn()
            print("  OK   %s" % titre)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
