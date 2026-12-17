#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Une commande xwin7 documentee ne passe jamais une variable PowerShell sans guillemets.

xwin7 coupe au premier tiret une valeur recue sans guillemets : `C:\\specifs\\client-x\\x.dhpt` est lu
`C:\\specifs\\client`. Mesure du 2026-11-05 (PowerShell 5.1, action `fusiondico`, dictionnaire dans un
dossier `x-y`) : `-dicoOrigine $Dico` n'ecrit ni journal ni fusion, code 0, aucun message ;
`-dicoOrigine ('"' + $Dico + '"')` passe. Or PowerShell 5.1 n'ajoute des guillemets qu'a une valeur qui
contient un espace, et `"$Projet"` n'en envoie aucun (mesure : ligne de commande identique a la forme
nue). La forme sure ecrit les guillemets DANS la valeur, en place ou dans une variable du meme bloc
(`$Sortie = '"' + $LogSynchro + '"'`).

Balaie toutes les pages du plugin (skills hors tests/, et instructions/) : chaque commande xwin7 d'un
bloc de code, lignes de suite (accent grave) recollees.

Lancer :
    py compiling-diva-projects/tests/test_guillemets_powershell.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
PLUGIN = os.path.dirname(SKILLS)
SYNTAXE = os.path.join(SKILL, "reference", "xwin7-syntax.md")
CAS = []

BLOC = re.compile(r"```[^\n]*\n(.*?)```", re.S)
# variable du bloc qui porte ses guillemets : $X = '"' + ... + '"'
GARDEE = re.compile(r"""\$(\w+)\s*=\s*'"'\s*\+""")
# option xwin7 suivie d'une variable nue (pas d'une expression entre parentheses)
NUE = re.compile(r"(?<!\w)-(\w+)\s+\$(\w+)\b")


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def commandes_xwin7(bloc):
    """Les commandes xwin7 d'un bloc de code, lignes de suite (accent grave en fin de ligne) recollees."""
    out, courante = [], None
    for l in bloc.splitlines():
        if courante is not None:
            courante += " " + l.strip()
        elif re.search(r"(?i)\bxwin7(\.exe)?\b", l) and not l.lstrip().startswith("#"):
            courante = l.strip()
        if courante is not None and not courante.endswith("`"):
            out.append(courante)
            courante = None
        elif courante is not None:
            courante = courante[:-1]
    return out


def fautes(texte):
    """(commande, option, variable) pour chaque variable PowerShell passee sans guillemets a xwin7."""
    res = []
    for bloc in BLOC.findall(texte):
        gardees = {m.lower() for m in GARDEE.findall(bloc)}
        for c in commandes_xwin7(bloc):
            for opt, var in NUE.findall(c):
                if var.lower() not in gardees:
                    res.append((c[:90], opt, var))
    return res


def pages():
    for racine in (SKILLS, os.path.join(PLUGIN, "instructions")):
        for d, sous, fs in os.walk(racine):
            sous[:] = [x for x in sous if x not in ("tests", "__pycache__") and not x.startswith(".")]
            for f in fs:
                if f.endswith(".md"):
                    yield os.path.join(d, f)


@cas("detecteur -- une variable nue est vue ; les guillemets dans la valeur, en place ou par une variable du "
     "bloc, passent ; une ligne de suite est recollee")
def cas_detecteur():
    nue = "```powershell\nxwin7 -action build `\n    -project $Projet -profile $Profil `\n    -output $Log -outputall\n```"
    assert [(o, v) for _c, o, v in fautes(nue)] == [("project", "Projet"), ("profile", "Profil"), ("output", "Log")], \
        fautes(nue)
    sure = ("```powershell\n$Sortie = '\"' + $Log + '\"'\nxwin7 -action build `\n    -project ('\"' + $Projet + '\"') "
            "-profile ('\"' + $Profil + '\"') `\n    -output $Sortie -outputall\n```")
    assert fautes(sure) == [], fautes(sure)
    hors = "```powershell\npy x.py --project $Projet\nRemove-Item $Log\n```"
    assert fautes(hors) == [], "une commande qui n'est pas xwin7 n'est pas lue : %s" % fautes(hors)
    return "3 formes"


@cas("defaut ancien -- aucune commande xwin7 documentee ne passe une variable PowerShell sans guillemets")
def cas_pages():
    vues, trouve = 0, []
    for p in pages():
        vues += 1
        for c, opt, var in fautes(open(p, encoding="utf-8").read()):
            trouve.append("%s : -%s $%s  [%s]" % (os.path.relpath(p, PLUGIN), opt, var, c))
    assert vues > 100, "balayage trop court : %d pages" % vues
    assert not trouve, "variable sans guillemets passee a xwin7 :\n  " + "\n  ".join(trouve)
    return "%d pages, aucune variable nue" % vues


@cas("la page de syntaxe dit la regle pour toutes les valeurs, la forme PowerShell, et ce qui n'est pas verifie")
def cas_syntaxe():
    t = re.sub(r"\s+", " ", open(SYNTAXE, encoding="utf-8").read())
    assert "'\"' + $" in t, "la forme PowerShell (guillemets dans la valeur) manque"
    assert re.search(r"(?i)coupe au premier tiret", t), "la cause mesuree manque"
    assert "PowerShell 7" in t, "la limite (PowerShell 7 non verifie) manque"
    return "regle, forme, limite"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %s\n         %s" % (titre, str(e)[:1500]))
    print("")
    print("BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)) if not echecs
          else "BILAN : %d/%d cas en ECHEC" % (echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
