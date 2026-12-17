#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S15 -- un calcul ou un litteral passe a un parametre declare par adresse (#629).

Un calcul au 2e parametre de `XmeListSetOffset` est signale, comme pour une procedure DIVA
declaree avec `&` (decision : on ne peut pas passer de calcul a un parametre declare par
adresse). Le resultat d'une fonction, lui, compile (decision, vu au standard) : il n'est pas
signale. Les numeros d'erreur rapportes dans #629 et #819 n'ont pas ete reproduits : le message
ne les cite pas, la fiche non plus.

Fixtures fabriquees (noms neutres), ISO-8859-1 + CRLF ; le linter est lance par son CLI.

Lancer :
    py linting-diva-code/tests/test_parametre_adresse.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))

TRAITEMENT = [
    'Module "zzmcumul.dhop"',                                # 1
    "Public Procedure Zz_Cumuler(&wTotal, wAjout)",          # 2
    "beginp",
    "\twTotal = wTotal + wAjout",
    "endp",
    "Public Function int Zz_Valeur()",                       # 6
    "beginf",
    "\tfreturn(1)",
    "endf",
    "Public Procedure Appels",                               # 10
    "beginp",
    "\tZz_Cumuler(wA + wB, 1)",                              # 12 : calcul
    "\tZz_Cumuler(10, 1)",                                   # 13 : litteral
    "\tZz_Cumuler(wA, wB + 1)",                              # 14 : calcul sur un parametre par VALEUR
    "\tZz_Cumuler(Zz_Valeur(), 1)",                          # 15 : resultat de fonction
    "\tXmeListSetOffset(wId, wRang + 1)",                    # 16 : la primitive du partenaire
    "\tXmeListSetOffset(wId, wRang)",                        # 17 : variable
    "\tZz_Controle(wD wF, 1)",                               # 18 : arguments separes par une espace
    "\tZz_Ajouter([wA wB], 1, wD)",                          # 19 : concatenation entre crochets
    "\tZz_Ajouter(wC, 1, wD * 2)",                           # 20 : module declare, 3e par adresse
    "\tZz_Cumuler(wA +",                                     # 21 : appel sur deux lignes
    "\t\twB, 1)",
    "\tZz_Cumuler(wAjout = wB + 1, wTotal = wA)",            # 23 : arguments nommes, par adresse : wA
    "\tZz_Cumuler(wAjout = wB, wTotal = wA + 1)",            # 24 : arguments nommes, par adresse : calcul
    "\tZz_Prive(1)",                                         # 25 : routine PRIVEE du module
    "\tZz_Majer(wMode = 1, wC, wX + 1)",                     # 26 : positionnels apres un nomme
    "\twR = SortCompare(wA & wB, wC)",                       # 27 : prototype documente (&V1, &V2)
    "\tDictionaryNext(wId, wCle, wElt)",                     # 28 : prototype documente, variables
    "endp",
    "Public Procedure Zz_Controle(wDeb, &wFin, wType)",      # comme Controle_DonneeFin au standard
    "beginp",
    "endp",
    "Public Procedure Zz_Majer(wMode, &wCible, wValeur)",
    "beginp",
    "endp",
]
MODULE = [
    "Public Procedure Zz_Ajouter(wQuoi, wCombien, &wSortie)",
    "beginp",
    "endp",
    "Private Procedure Zz_Prive(&wX)",
    "beginp",
    "endp",
]


def ecrire(rep, nom, lignes):
    chemin = os.path.join(rep, nom)
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return chemin


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="s15_")
    try:
        ecrire(tmp, "zzmcumul.dhsp", MODULE)
        chemin = ecrire(tmp, "zztraitement.dhsp", TRAITEMENT)
        r = subprocess.run([sys.executable, LINT, "--path", chemin], capture_output=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        s15 = {f["line"]: f for k in ("errors", "warnings", "infos") for f in js.get(k, []) if f["rule"] == "S15"}
        nv = [n for n in js.get("non_verifie", []) if n["rule"] == "S15"]

        cas("#629 -- un calcul au 2e parametre de XmeListSetOffset : S15",
            16 in s15 and "un calcul" in s15[16]["message"], str(s15.get(16)))
        cas("decision -- un calcul passe au parametre & d'une procedure DIVA : S15",
            12 in s15 and "un calcul" in s15[12]["message"], str(s15.get(12)))
        cas("un litteral passe par adresse : S15", 13 in s15 and "un litteral" in s15[13]["message"],
            str(s15.get(13)))
        sans_numero = [l for l in (12, 13, 16) if l in s15 and re.search(r"\bErreur 3[35]\b", s15[l]["message"])]
        cas("retrait (#629, #819) -- ni le litteral ni le calcul : le message ne cite aucun numero d'erreur "
            "non reproduit, il dit le remede",
            all(l in s15 for l in (12, 13, 16)) and not sans_numero
            and all("Porter la valeur par une variable" in s15[l]["message"] for l in (12, 13, 16)),
            str(sans_numero or [s15.get(l) for l in (12, 13, 16)]))
        fiche = " ".join(open(os.path.join(HERE, "..", "reference", "rules-syntax.md"),
                              encoding="utf-8").read().split())
        s15_fiche = fiche[fiche.find("## S15"):]
        s15_fiche = s15_fiche[:s15_fiche.find("## S16")]
        cas("retrait (#629, #819) -- la ligne de table et la fiche S15 ne citent ni les messages rapportes ni "
            "un cas vecu",
            s15_fiche.startswith("## S15") and "| S15 |" in fiche
            and not re.search(r"\bErreur 3[35]\b|rapportes par des partenaires|cas vecu", fiche), "")
        cas("S15 est une erreur", bool(s15) and all(f["severity"] == "error" for f in s15.values()),
            str([f["severity"] for f in s15.values()]))
        cas("un calcul sur un parametre passe par VALEUR : muet", 14 not in s15, str(s15.get(14)))
        cas("decision -- le resultat d'une fonction passe par adresse compile : muet", 15 not in s15,
            str(s15.get(15)))
        cas("une variable passee a XmeListSetOffset : muet", 17 not in s15, str(s15.get(17)))
        cas("des arguments separes par une espace (Zz_Controle(wD wF, 1)) : trois arguments, le "
            "parametre par adresse recoit wF -- muet (le standard l'ecrit, et compile)",
            18 not in s15, str(s15.get(18)))
        cas("une concatenation entre crochets reste UN argument : le parametre par adresse recoit wD "
            "-- muet", 19 not in s15, str(s15.get(19)))
        cas("la signature d'un module declare (source trouve) : S15 sur son 3e parametre",
            20 in s15 and "parametre 3" in s15[20]["message"], str(s15.get(20)))
        cas("un appel ecrit sur deux lignes : non verifie, compte",
            21 not in s15 and any("1 appel(s) sur plusieurs lignes" in n["raison"] for n in nv), str(nv))
        cas("des arguments nommes se rattachent par leur nom : le parametre par adresse recoit wA -- muet",
            23 not in s15, str(s15.get(23)))
        cas("... et un calcul nomme pour le parametre par adresse, place en second : S15 sur le parametre 1",
            24 in s15 and "parametre 1" in s15[24]["message"], str(s15.get(24)))
        cas("une routine privee d'un module ne s'appelle pas d'ailleurs : sa signature n'est pas lue",
            25 not in s15, str(s15.get(25)))
        cas("un argument positionnel qui suit un argument nomme n'est pas rattache par son rang (le "
            "standard en ecrit, la page ne dit pas quel parametre le recoit) : muet", 26 not in s15,
            str(s15.get(26)))
        cas("une instruction native dont le prototype documente marque & (SortCompare(&V1, &V2)) : une "
            "concatenation au 1er parametre -- S15, la page l'interdit", 27 in s15 and "parametre 1" in s15[27]["message"],
            str(s15.get(27)))
        cas("la meme famille avec des variables (DictionaryNext(ident, &cle, &element)) : muet", 28 not in s15,
            str(s15.get(28)))
        cas("constats exacts : lignes 12, 13, 16, 20, 24 et 27", sorted(s15) == [12, 13, 16, 20, 24, 27],
            str(sorted(s15)))
        cas("module declare et source trouve : pas de non_verifie sur sa source",
            not any("source introuvable" in n["raison"] for n in nv), str(nv))

        # #559 : module du standard declare, source absent du depot -- le linter ne peut pas juger,
        # il doit le dire (avant : muet, ni constat ni non_verifie).
        seul = os.path.join(tmp, "seul")
        os.makedirs(seul)
        appelant = ecrire(seul, "zzappel.dhsp", [
            'Module "zzmabsent.dhop"', "Public Procedure P", "beginp",
            "\tZz_Find_Absent(1, wLieu, context=true)", "endp"])
        r = subprocess.run([sys.executable, LINT, "--path", appelant], capture_output=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        nv2 = [n for n in js.get("non_verifie", []) if n["rule"] == "S15"]
        cas("#559 -- module declare, source introuvable : non_verifie S15 qui nomme le module",
            any("zzmabsent.dhop" in n["raison"] and "--search-dir" in n["raison"] for n in nv2), str(nv2))

        # Defaut ancien : l'option --search-dir du SKILL.md ne citait pas S15 parmi les regles qui en dependent.
        lignes_skill = [l for l in open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read().splitlines()
                        if l.startswith("| `--search-dir` |")]
        cas("defaut ancien -- la ligne --search-dir du SKILL.md cite S15 (les sources des modules declares)",
            len(lignes_skill) == 1 and "les sources des modules declares (S15)" in lignes_skill[0], str(lignes_skill)[:200])

        # Le bloc [diva] d'un masque : c'est la que le standard ecrit le plus d'appels par adresse.
        masque = ecrire(tmp, "zzez001_sql.dhsf", [
            "xwin-masque 2.0", "[masque]", "[diva]",
            "Public Procedure Placer",                       # 4
            "beginp",
            "\tXmeListSetOffset(wId, wRang + 1)",            # 6
            "endp",
            "[/diva]", "[diva_base]",
            "\tXmeListSetOffset(wId, wRang + 2)",            # 10 : code de base, non juge
            "[/diva_base]"])
        r = subprocess.run([sys.executable, LINT, "--path", masque], capture_output=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        lignes = sorted(f["line"] for k in ("errors", "warnings", "infos") for f in js.get(k, []) if f["rule"] == "S15")
        cas("dans un masque, le bloc [diva] est lu, le [diva_base] non : S15 sur la ligne 6 seule",
            lignes == [6], str(lignes))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en ECHEC" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
