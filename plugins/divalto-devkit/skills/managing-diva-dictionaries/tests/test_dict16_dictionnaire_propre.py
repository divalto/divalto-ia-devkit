#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DICT16 sur le dictionnaire PROPRE de l'integrateur : ses homonymes plus courts qu'un champ standard.

Le contrôle des redeclarations ne valait que pour une surcharge. Sur le dictionnaire propre de
l'integrateur, un champ du meme nom qu'un champ standard mais plus court passait : c'est pourtant
le debut d'une recopie qui perd la valeur -- un compteur de 14 chiffres recopie dans un homonyme
de 4 recoit 0 au-dela de 9 999 (#656). DICT16 le dit desormais, en avertissement : le standard,
lui, ne change pas. Seule la Nature compte : Gel et Flags ne changent aucune valeur, et les
comparer donnait 3 873 constats sur 26 dictionnaires du standard confrontes a gtfdd, contre 138
homonymes plus courts. Sur une surcharge, la regle reste une erreur (option C) ; une surcharge se
reconnait a son en-tete, qui porte le nom du standard.

Fixtures fabriquees (noms neutres), ISO-8859-1 + CRLF ; le validateur est lance par son CLI.

Lancer :
    py managing-diva-dictionaries/tests/test_dict16_dictionnaire_propre.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATEUR = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_dhsd.py"))


def dictionnaire(nom_entete, champs, avant=0):
    lignes = [";>xwinobj      dictionnaire"] + [";"] * avant + [
        "[Dictionnaire]", "Nom=%s,%s,1" % (nom_entete, nom_entete), ""]
    for nom, nature, *gel in champs:
        lignes += ["[CHAMP]", "Nom=%s,%s,1" % (nom, nom), "Gel=%s" % (gel[0] if gel else "3"),
                   "Nature=%s" % nature, ""]
    # Un [CHAMPR], comme les 27 dictionnaires du standard : ce n'est pas une marque de surcharge.
    return lignes + ["[CHAMPR]", "nom=AlphaTb", "[CHAMPL]", "Nom=Alpha,1,0,0,N,1", "[/CHAMPL]", ""]


def ecrire(chemin, lignes):
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))


def valider(chemin, standard):
    r = subprocess.run([sys.executable, VALIDATEUR, "--path", chemin, "--dhsd-standard", standard],
                       capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, json.loads(r.stdout.decode("utf-8", "replace"))


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="dict16_")
    try:
        standard = os.path.join(tmp, "xxfdd.dhsd")
        ecrire(standard, dictionnaire("xxfdd.dhsd", [("EnrNo", "14,0"), ("Lib", "40"), ("Mt", "10,2"),
                                                     ("Code", "20"), ("Qte", "12,D2"), ("Ref", "8,0"),
                                                     ("Vol", "10,0"), ("Cpt", "8,0"), ("Mnt", "10,2")]))
        propre = os.path.join(tmp, "spedd.dhsd")
        ecrire(propre, dictionnaire("spedd.dhsd", [("EnrNo", "4,0"), ("Lib", "40"), ("SpeEnrNo", "4,0"),
                                                   ("Mt", "10,2", "1"), ("Code", "30"), ("Qte", "8,D2"),
                                                   ("Ref", "4"), ("Vol", "10,2"), ("Cpt", "10,2"),
                                                   ("Mnt", "7,0")]))
        surcharge = os.path.join(tmp, "xxfddu.dhsd")
        ecrire(surcharge, dictionnaire("xxfdd.dhsd", [("EnrNo", "4,0")]))
        os.makedirs(os.path.join(tmp, "autre"))
        homonyme = os.path.join(tmp, "autre", "xxfdd.dhsd")      # surcharge au nom du standard
        ecrire(homonyme, dictionnaire("xxfdd.dhsd", [("EnrNo", "4,0")]))
        tardive = os.path.join(tmp, "xxfddt.dhsd")               # en-tete apres 40 lignes
        ecrire(tardive, dictionnaire("xxfdd.dhsd", [("EnrNo", "4,0")], avant=45))
        renomme = os.path.join(tmp, "spedd_v2.dhsd")             # propre, renomme
        ecrire(renomme, dictionnaire("spedd.dhsd", [("EnrNo", "4,0")]))

        rc, js = valider(propre, standard)
        d16 = [w for w in js.get("warnings", []) + js.get("errors", []) if w.get("rule") == "DICT16"]
        enr = [w for w in d16 if "'EnrNo'" in w["message"]]
        cas("#656 -- dictionnaire propre : l'homonyme EnrNo 4,0 du standard 14,0 est signale comme plus "
            "court, pas comme une surcharge interdite",
            len(enr) == 1 and "14,0" in enr[0]["message"] and "plus court" in enr[0]["message"]
            and "Option C" not in enr[0]["message"], str(d16))
        cas("decision -- sur un dictionnaire propre, c'est un avertissement : le rapport reste valide",
            bool(d16) and all(w["severity"] == "warning" for w in d16) and js.get("valid") is True
            and rc == 0, "rc %d, %s" % (rc, d16))
        cas("le message dit le risque de la recopie, et ce qui le voit a l'affectation (S13)",
            bool(d16) and "recopie" in d16[0]["message"] and "S13" in d16[0]["message"], str(d16))
        cas("un homonyme de meme Nature (Lib 40) et un champ neuf (SpeEnrNo) ne sont pas signales",
            not [w for w in d16 if "'Lib'" in w["message"] or "SpeEnrNo" in w["message"]], str(d16))
        cas("Gel ou Flags differents seuls (Mt) ne sont pas signales : ils ne changent aucune valeur",
            not [w for w in d16 if "'Mt'" in w["message"]], str(d16))
        cas("un homonyme plus long (Code 30, standard 20) n'est pas signale : il recoit le standard sans perte",
            not [w for w in d16 if "'Code'" in w["message"]], str(d16))
        cas("une Nature a decimales variables (Qte 8,D2, standard 12,D2) ne se compare pas",
            not [w for w in d16 if "'Qte'" in w["message"]], str(d16))
        cas("un alphanumerique face a un numerique (Ref 4, standard 8,0) ne se compare pas",
            not [w for w in d16 if "'Ref'" in w["message"]], str(d16))
        cas("la virgule occupe une position : Vol 10,2 face a 10,0 (7 chiffres entiers sur 10) est plus court",
            bool([w for w in d16 if "'Vol'" in w["message"]]), str(d16))
        cas("Cpt 10,2 face a 8,0 : 7 chiffres entiers contre 8, plus court",
            bool([w for w in d16 if "'Cpt'" in w["message"]]), str(d16))
        cas("Mnt 7,0 face a 10,2 : 7 chiffres entiers de part et d'autre, pas signale",
            not [w for w in d16 if "'Mnt'" in w["message"]], str(d16))
        noms = sorted(w["message"].split("'")[1] for w in d16)
        cas("constats exacts : Cpt, EnrNo et Vol", noms == ["Cpt", "EnrNo", "Vol"], str(noms))

        rc, js = valider(surcharge, standard)
        d16 = [e for e in js.get("errors", []) if e.get("rule") == "DICT16"]
        cas("temoin -- sur une SURCHARGE, la meme redeclaration reste une erreur (option C)",
            len(d16) == 1 and d16[0]["severity"] == "error" and js.get("valid") is False
            and "Option C interdite" in d16[0]["message"], str(js.get("errors")))

        # Ce qui fait une surcharge : l'en-tete qui porte le nom du standard, pas le nom du fichier.
        for titre, chemin, attendu in [
                ("une surcharge qui porte le nom du fichier standard (autre repertoire) reste une surcharge",
                 homonyme, "error"),
                ("une surcharge dont l'en-tete vient apres 40 lignes reste une surcharge", tardive, "error"),
                ("un dictionnaire propre renomme (en-tete different du nom du fichier) reste un dictionnaire "
                 "propre", renomme, "warning")]:
            rc, js = valider(chemin, standard)
            d16 = [w for w in js.get("warnings", []) + js.get("errors", []) if w.get("rule") == "DICT16"]
            cas(titre, len(d16) == 1 and d16[0]["severity"] == attendu, str(d16))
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
