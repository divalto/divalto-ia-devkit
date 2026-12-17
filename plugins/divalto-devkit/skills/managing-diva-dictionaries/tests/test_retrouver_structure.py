#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Retrouver une structure dans un dictionnaire : la casse du nom, le sens d'une ligne `Nom=`, quelle copie lire.

#606 : un partenaire a cherche la structure `Xz` de `gtfdd.dhsd` par `grep -n "^nom=xz,"` -- zero resultat, la
ligne s'ecrit `Nom=Xz,...` -- puis l'a cherchee dans la copie des dictionnaires que la synchronisation SQL garde
dans le chemin de la base. Decision gardee (cas 3) : lire le dictionnaire de l'implicite, jamais cette copie --
les structures memoire n'y sont pas, et elle peut ne pas etre a jour.

Le cas 1 EXECUTE la commande que la page documente sur un mini-dictionnaire fabrique (ISO-8859-1 + CRLF, dossier
temporaire supprime a la fin).

Lancer :
    py managing-diva-dictionaries/tests/test_retrouver_structure.py
"""
import io
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
PAGE = os.path.join(SKILL, "reference", "dhsd-5-zones.md")
TITRE = "### Retrouver une structure dans un dictionnaire"

DICO = """[CHAMP]
Version=1,20000101000000,AUTEUR              ,20000101000000,AUTEUR
Nom=Qte,Quantite,1
Gel=1
Nature=12,3
[CHAMP]
Version=1,20000101000000,AUTEUR              ,20000101000000,AUTEUR
Nom=GrZz,Groupe,1
Gel=1
Nature=20
[CHAMPR]
nom=GrZz
[CHAMPL]
Nom=Qte,1,0,0,N,1
[/CHAMPL]
[TABLE]
Version=1,20000101000000,AUTEUR              ,20000101000000,AUTEUR
Nom=Xq,Travail,1
Taille=100,100
Pack=0,0
[CHAMPS]
Nom=Qte,1,2,N,0,0,N,1
[/CHAMPS]
[TABLE]
Version=1,20000101000000,AUTEUR              ,20000101000000,AUTEUR
Nom=Xz,Communication zoom - programme,1
Taille=100,100
Pack=0,0
[CHAMPS]
Nom=Qte,1,2,N,0,0,N,1
Nom=GrZz,13,2,N,0,0,N,1
[/CHAMPS]
[BASE]
Version=1,20000101000000,AUTEUR              ,20000101000000,AUTEUR
Nom=TstJq,Fichier de travail,1
Fichier=I,0,TSTJQ.dhfi
[TABLES]
Nom=Xq,0
[/TABLES]
"""
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def section():
    t = lire(PAGE)
    i = t.find(TITRE)
    if i < 0:
        return ""
    j = t.find("\n### ", i + len(TITRE))
    return t[i:j if j > 0 else len(t)]


@cas("1. #606 -- la commande documentee, executee sur un dictionnaire fabrique, trouve `Nom=Xz,` sous son [TABLE] "
     "quand on la cherche en minuscules")
def cas1():
    s = section()
    assert s, "section « Retrouver une structure dans un dictionnaire » absente"
    assert ("Mesure sur les 27 dictionnaires du standard X.13 : 3 219 noms de structure sur 3 411 portent "
            "une majuscule") in plat(s), "mesure absente"
    # la commande du bloc de code (la prose cite aussi la forme fautive, comme contre-exemple)
    blocs = "\n".join(re.findall(r"(?s)```\w*\n(.*?)```", s))
    cmd = next((c for c in re.findall(r"grep[^\n`]*", blocs) if "nom=" in c.lower()), "")
    m = re.search(r"grep\s+((?:-\w+\s+)*)[\"']([^\"']+)[\"']", cmd)
    assert m, "aucune commande grep lisible dans la section : %r" % cmd
    motif = re.sub(r"<[^>]*>", "xz", m.group(2))
    drapeaux = re.I if re.search(r"-\w*i", m.group(1)) else 0
    d = tempfile.mkdtemp(prefix="dict606_")
    try:
        p = os.path.join(d, "zzfdd.dhsd")
        with open(p, "wb") as f:
            f.write(DICO.replace("\n", "\r\n").encode("iso-8859-1"))
        lignes = open(p, "rb").read().decode("iso-8859-1").split("\r\n")
        trouves = [i for i, l in enumerate(lignes) if re.search(motif, l, drapeaux)]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert trouves and any(lignes[i].startswith("Nom=Xz,") and lignes[i - 2] == "[TABLE]" for i in trouves), \
        "%r ne trouve pas l'en-tete de Xz (lignes %s)" % (cmd, trouves)
    return "%s -> ligne %d" % (cmd.strip(), trouves[0] + 1)


@cas("2. #606 -- la meme forme `Nom=` se lit selon la section au-dessus : [TABLE], [CHAMPS], [TABLES], [CHAMPR]")
def cas2():
    s = section()
    table = [l for l in s.splitlines() if l.startswith("| `[")]
    sections = [re.match(r"\| `(\[\w+\])`", l).group(1) for l in table]
    assert sections == ["[TABLE]", "[CHAMPS]", "[TABLES]", "[CHAMPR]"], sections
    assert "la meme forme Nom= se lit selon la section au-dessus" in plat(s), plat(s)[:600]
    return "quatre sections"


@cas("3. Decision -- lire le dictionnaire de l'implicite, jamais la copie de la synchronisation : les "
     "structures memoire n'y sont pas, elle peut ne pas etre a jour")
def cas3():
    p = plat(section())
    for attendu in ("Lire le dictionnaire que resout l'implicite", "jamais la copie des dictionnaires que la "
                    "synchronisation SQL garde dans le chemin de la base",
                    "Les structures memoire (une [TABLE] citee dans aucun [TABLES], sans table SQL, comme Xz) ne sont "
                    "pas synchronisees", "cette copie peut ne pas etre a jour",
                    "le dictionnaire de l'implicite, lui, est toujours juste"):
        assert attendu in p, "absent : %s" % attendu
    return "implicite"


@cas("4. Le SKILL.md mene a la section (ligne des references)")
def cas4():
    ligne = next((l for l in lire(SKILL_MD).splitlines() if l.startswith("- **Les 5 zones avec format et exemples**")), "")
    assert "[reference/dhsd-5-zones.md](reference/dhsd-5-zones.md)" in ligne and "retrouver une structure" in ligne, ligne
    assert TITRE in lire(PAGE), "section citee absente"
    return "renvoi resolu"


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
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
