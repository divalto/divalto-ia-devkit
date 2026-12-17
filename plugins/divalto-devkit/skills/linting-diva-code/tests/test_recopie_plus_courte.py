#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S13 -- un champ de dictionnaire recopie dans un champ plus court.

Un compteur de 14 chiffres recopie dans un champ de 4 : sous 10 000 la valeur passe, au-dela
la destination recoit 0 -- ni erreur, ni message, ni valeur tronquee qui mettrait sur la piste
(#656 ; mesure : 9999999999 affecte a un 4,0 donne 0000). Le defaut n'apparait qu'en production,
quand le compteur franchit le seuil. Le champ de 4 portait le nom du champ standard, dans le
dictionnaire de l'integrateur : le controle du dictionnaire le voit (DICT16 de
managing-diva-dictionaries) ; renomme, il lui echappe, et seule la recopie le montre.

Les fixtures sont fabriquees (noms neutres), ISO-8859-1 + CRLF, et le linter est lance comme
un partenaire le lance (CLI, sortie JSON).

Lancer :
    py linting-diva-code/tests/test_recopie_plus_courte.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))


def champ(nom, nature):
    return ["[CHAMP]", "Nom=%s,%s,1" % (nom, nom), "Gel=3", "Nature=%s" % nature, ""]


def table(nom, champs):
    """champs : [(nom, taille)] -- positions cumulees a partir de 1."""
    pos, lignes = 1, []
    for n, t in champs:
        lignes.append("Nom=%s,%d,2,N,0,0,N,3" % (n, pos))
        pos += t
    return (["[TABLE]", "Nom=%s,%s,1" % (nom, nom), "Taille=%d,%d" % (pos - 1, pos - 1), "CE=Ce1,A",
             "[CHAMPS]"] + lignes + ["[/CHAMPS]", ""])


def ecrire(chemin, lignes):
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))


TRAITEMENT = [
    "Record xxfdd.dhsd Src",
    "Public Record spedd.dhsd Cible Cible",
    "Record xxfdd.dhsd Src Autre",          # 3  : une instance qui ne porte pas le nom de sa table
    "Public Procedure Recopie",
    "beginp",
    "\tCible.EnrNo = Src.EnrNo",            # 6  : 14,0 -> 4,0, meme nom
    "\tCible.SpeEnrNo = Src.EnrNo",         # 7  : 14,0 -> 4,0, champ renomme
    "\tCible.Lib = Src.Lib",                # 8  : 40 -> 20
    "\tCible.Mt = Src.Mt",                  # 9  : 10,2 -> 10,1 (decimales)
    "\tCible.Qte = Src.Qte",                # 10 : 12,D2 -> 8,D2 (decimales variables)
    "\tSrc.EnrNo = Cible.EnrNo",            # 11 : 4,0 -> 14,0 (elargit)
    "\tCible.EnrNo = Src.EnrNo A Debord",   # 12 : etiquette de depassement
    "\tInconnu.Lib = Src.Lib",              # 13 : enregistrement non declare dans le fichier
    "\tCible.Ce1 = Src.Ce1",                # 14 : meme Nature
    "\tCible.Px = Src.Px",                  # 15 : 10,0 -> 10,2 : 7 chiffres entiers contre 10
    "\tCible.EnrNo = Src.Lib",              # 16 : alphanumerique -> numerique (conversion)
    "\tCible.Lib = Src.Lib\t; libelle",     # 17 : commentaire en fin de ligne (651 fois au standard)
    "\t; Cible.EnrNo = Src.EnrNo",          # 18 : ligne commentee
    "\tCible.Lib = Autre.Lib",              # 19 : instance Autre de la table Src
    "\tCible.Ext = Src.Lib",                # 20 : champ du dictionnaire absent de la table
    "\tCible.Mnt = Src.Cpt",                # 21 : 8,0 -> 10,2 : 7 chiffres entiers contre 8
    "\tCible.Cpt = Src.Mnt",                # 22 : 10,2 -> 7,0 : 7 contre 7
    "\tCible.Lib(1) = Src.Lib",             # 23 : champ indice
    "endp",
    "",
    "Record xxfdd.dhsd Src Double",         # 26 : la meme instance sur deux tables
    "Record xxfdd.dhsd Src2 Double",        # 27
    "Public Procedure Recopie2",
    "beginp",
    "\tCible.Lib = Double.Lib",             # 30 : instance ambigue
    "endp",
]


def preparer(rep, standard_ailleurs=False):
    std = os.path.join(rep, "standard") if standard_ailleurs else rep
    os.makedirs(std, exist_ok=True)
    ecrire(os.path.join(std, "xxfdd.dhsd"),
           champ("Ce1", "1") + champ("EnrNo", "14,0") + champ("Lib", "40") + champ("Mt", "10,2")
           + champ("Qte", "12,D2") + champ("Px", "10,0") + champ("Cpt", "8,0") + champ("Mnt", "10,2")
           + table("Src", [("Ce1", 1), ("EnrNo", 14), ("Lib", 40), ("Mt", 10), ("Qte", 12), ("Px", 10),
                           ("Cpt", 8), ("Mnt", 10)])
           + table("Src2", [("Ce1", 1), ("Lib", 40)]))
    ecrire(os.path.join(rep, "spedd.dhsd"),
           champ("Ce1", "1") + champ("EnrNo", "4,0") + champ("SpeEnrNo", "4,0") + champ("Lib", "20")
           + champ("Mt", "10,1") + champ("Qte", "8,D2") + champ("Px", "10,2") + champ("Ext", "2")
           + champ("Mnt", "10,2") + champ("Cpt", "7,0")
           + table("Cible", [("Ce1", 1), ("EnrNo", 4), ("SpeEnrNo", 4), ("Lib", 20), ("Mt", 10),
                             ("Qte", 8), ("Px", 10), ("Mnt", 10), ("Cpt", 7)]))
    chemin = os.path.join(rep, "spetrt.dhsp")
    ecrire(chemin, TRAITEMENT)
    return chemin, std


def lancer(chemin, *options):
    r = subprocess.run([sys.executable, LINT, "--path", chemin, *options], capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, json.loads(r.stdout.decode("utf-8", "replace"))


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="s13_")
    try:
        chemin, _ = preparer(os.path.join(tmp, "a"))
        rc, js = lancer(chemin)
        s13 = {f["line"]: f for f in js.get("warnings", []) + js.get("errors", []) if f["rule"] == "S13"}
        nv = [n for n in js.get("non_verifie", []) if n["rule"] == "S13"]

        cas("#656 -- un compteur de 14 chiffres recopie dans un champ de 4 : S13, et le message dit 0 "
            "(des # sous SharpOnOverflow)",
            6 in s13 and "EnrNo (Nature 4,0" in s13[6]["message"] and "recue est 0" in s13[6]["message"]
            and "SharpOnOverflow" in s13[6]["message"], str(s13.get(6)))
        cas("#656 -- le meme compteur recopie dans un champ RENOMME (un champ neuf de l'integrateur) : "
            "S13 aussi", 7 in s13 and "SpeEnrNo" in s13[7]["message"], str(s13.get(7)))
        cas("decision -- S13 est un avertissement : il ne bloque pas",
            bool(s13) and all(f["severity"] == "warning" for f in s13.values()),
            str([f["severity"] for f in s13.values()]))
        cas("un libelle de 40 recopie dans un champ de 20 : S13, valeur tronquee a droite",
            8 in s13 and "tronquee a droite" in s13[8]["message"], str(s13.get(8)))
        cas("decision -- des decimales en moins (10,2 vers 10,1) ne sont pas signalees : l'arrondi est "
            "documente", 9 not in s13, str(s13.get(9)))
        cas("decision -- une Nature a decimales variables (12,D2 vers 8,D2) n'est pas comparee : elle "
            "est dite non verifiee", 10 not in s13 and any("1 sur une Nature a decimales variables" in n["raison"]
                                                           for n in nv), str(nv))
        cas("une recopie vers un champ plus large est muette", 11 not in s13, str(s13.get(11)))
        cas("une etiquette de depassement apres l'expression traite le depassement : muet",
            12 not in s13, str(s13.get(12)))
        cas("non verifiees, et comptees : un enregistrement non declare dans le fichier, un champ absent "
            "de sa table, une instance declaree sur deux tables",
            not {13, 20, 30} & set(s13)
            and any("3 dont un enregistrement ou un champ n'est pas resolu" in n["raison"] for n in nv),
            str(nv))
        cas("une recopie de meme Nature est muette", 14 not in s13, str(s13.get(14)))
        cas("la virgule occupe une position : 10,0 vers 10,2 garde 7 chiffres entiers sur 10",
            15 in s13 and "7 chiffre(s) entier(s)" in s13[15]["message"], str(s13.get(15)))
        cas("8,0 vers 10,2 : 7 chiffres entiers contre 8, S13", 21 in s13, str(s13.get(21)))
        cas("10,2 vers 7,0 : 7 chiffres entiers de part et d'autre, muet", 22 not in s13, str(s13.get(22)))
        cas("une recopie de champ indice n'est pas comparee : elle est comptee en non verifie",
            23 not in s13 and any("1 sur un champ indice" in n["raison"] for n in nv), str(nv))
        cas("un alphanumerique recopie dans un numerique n'est pas compare (conversion)",
            16 not in s13, str(s13.get(16)))
        cas("un commentaire en fin de ligne n'empeche pas la comparaison", 17 in s13, str(s13.get(17)))
        cas("une ligne commentee n'est pas lue", 18 not in s13, str(s13.get(18)))
        cas("une instance qui ne porte pas le nom de sa table est resolue", 19 in s13, str(s13.get(19)))
        cas("constats exacts : lignes 6, 7, 8, 15, 17, 19 et 21", sorted(s13) == [6, 7, 8, 15, 17, 19, 21],
            str(sorted(s13)))

        # Le dictionnaire du standard vit ailleurs (le cas d'un specifique) : --search-dir.
        chemin, std = preparer(os.path.join(tmp, "b"), standard_ailleurs=True)
        rc, sans = lancer(chemin)
        rc, avec = lancer(chemin, "--search-dir", std)
        nb = lambda js: sum(1 for f in js.get("warnings", []) if f["rule"] == "S13")
        cas("le dictionnaire du standard ailleurs : non verifie sans --search-dir, S13 avec",
            nb(sans) == 0 and any(n["rule"] == "S13" for n in sans["non_verifie"]) and nb(avec) == 7,
            "sans %d, avec %d" % (nb(sans), nb(avec)))

        # Defaut ancien : la fiche S13 ne donnait l'exemption que pour `A` ; le code accepte A, T ou S.
        fiche = " ".join(open(os.path.join(HERE, "..", "reference", "rules-syntax.md"), encoding="utf-8").read().split())
        cas("defaut ancien -- la fiche S13 donne l'exemption pour A, T ou S suivi d'une etiquette, comme le code",
            "(`= expression A etiquette`, ou `T` / `S` a la place de `A`)" in fiche, "")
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
