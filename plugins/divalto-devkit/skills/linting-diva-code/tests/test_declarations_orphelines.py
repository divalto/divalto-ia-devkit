#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S17 et E13 -- les declarations jamais citees.

- S17 (#1031) : dans un `.dhsp`, une declaration de portee module (HFile, Record, variable) que
  rien ne cite. Information, lancee a la demande (decision) : `--rules S17`. Le piege du
  partenaire : `s1.` et `S1_SQL.` -- un nom qui en prefixe un autre ne doit pas passer pour cite.
- E13 : dans un masque, l'alias d'un enregistrement jamais cite. La regle le cherchait dans tout
  le fichier, sa propre declaration comprise : elle ne se declenchait jamais.

Fixtures fabriquees (noms neutres), ISO-8859-1 + CRLF ; le linter est lance par son CLI.

Lancer :
    py linting-diva-code/tests/test_declarations_orphelines.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))

TRAITEMENT = [
    'HFile "zzfdd.dhsd" ZZT hs1',                    # 1 : HFile jamais cite
    'Record "zzfdd.dhsd" ZZT s1',                    # 2 : s1 jamais cite (S1_SQL l'est)
    'Record "zzfdd.dhsd" ZZT S1_SQL',                # 3
    "1 inutile 10,0",                                # 4 : variable jamais citee
    "1 compteur 10,0",                               # 5
    'Public Record "zzfdd.dhsd" ZZT pub',            # 6 : publique, non jugee
    "1 InitModule 1,0 = Init_Module()",              # 7 : initialiseur qui appelle
    "1 groupe",                                      # 8 : cite par son sous-champ
    "2 sousChamp 10,0",                              # 9
    "1 fourni",                                      # 10 : cite dans l'inclus
    'Include "zzinclus.dhsp"',                       # 11
    "Public Structure ZzSt",                         # 12 : une structure decrit un type
    "1 membre 10,0",                                 # 13
    "EndStructure",
    "Structure ZzSt2",                               # 15
    "1 membre2 5",                                   # 16
    "EndStructure",
    "1 apres 10,0",                                  # 18 : apres une Structure, jugee
    "",
    "Procedure Traiter",
    "beginp",
    "\tS1_SQL.Champ = 1",
    "\tcompteur = compteur + 1",
    "\tsousChamp = 0",
    "endp",
]


def ecrire(rep, nom, lignes):
    os.makedirs(rep, exist_ok=True)
    chemin = os.path.join(rep, nom)
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return chemin


def lancer(chemin, *options):
    r = subprocess.run([sys.executable, LINT, "--path", chemin, *options], capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    js = json.loads(r.stdout.decode("utf-8", "replace"))
    return [f for k in ("errors", "warnings", "infos") for f in js.get(k, [])], js.get("non_verifie", [])


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="orph_")
    try:
        rep = os.path.join(tmp, "a")
        ecrire(rep, "zzinclus.dhsp", ["; fourni par l'inclus", "Procedure Lire", "beginp", "\tfourni = 1", "endp"])
        chemin = ecrire(rep, "zztraitement.dhsp", TRAITEMENT)
        defaut, _ = lancer(chemin)
        cas("decision -- S17 est hors jeu par defaut : rien sans --rules S17",
            not [f for f in defaut if f["rule"] == "S17"], str([f for f in defaut if f["rule"] == "S17"]))
        c, _ = lancer(chemin, "--rules", "S17")
        s17 = {f["line"]: f for f in c if f["rule"] == "S17"}
        cas("#1031 -- un Record jamais cite (s1), alors que S1_SQL l'est : S17 sur s1, pas sur S1_SQL",
            2 in s17 and 3 not in s17, str(sorted(s17)))
        cas("une variable jamais citee : S17 ; une variable citee : muet", 4 in s17 and 5 not in s17,
            str(sorted(s17)))
        cas("un HFile jamais cite : S17, qui conseille de verifier avant de le retirer",
            1 in s17 and "controle la version" in s17[1]["message"], str(s17.get(1)))
        cas("S17 est une information", bool(s17) and all(f["severity"] == "info" for f in s17.values()),
            str([f["severity"] for f in s17.values()]))
        cas("une declaration Public n'est pas jugee", 6 not in s17, str(s17.get(6)))
        cas("une variable dont l'initialiseur appelle une fonction n'est pas jugee", 7 not in s17,
            str(s17.get(7)))
        cas("une variable citee par son sous-champ : muet", 8 not in s17, str(s17.get(8)))
        cas("une variable que cite l'inclus : muet", 10 not in s17, str(s17.get(10)))
        cas("les membres d'une Structure (publique ou non) ne sont pas des donnees du module : muets ; "
            "la declaration qui suit la Structure reste jugee",
            13 not in s17 and 16 not in s17 and 18 in s17, str(sorted(s17)))
        cas("constats exacts : lignes 1, 2, 4 et 18", sorted(s17) == [1, 2, 4, 18], str(sorted(s17)))
        seul = ["1 seule 10,0", "Procedure Lire", "beginp", "endp"]
        c, _ = lancer(ecrire(os.path.join(tmp, "e"), "zzlocal.dhsp", seul), "--rules", "S17")
        cas("temoin -- un fichier a routine, seul : sa variable jamais citee est signalee",
            [f["line"] for f in c if f["rule"] == "S17"] == [1], str(c))
        ecrire(os.path.join(tmp, "f"), "zzhote.dhsp", ['Include "zzlocal.dhsp"', "Procedure P", "beginp",
                                                      "\tseule = 1", "endp"])
        c, _ = lancer(ecrire(os.path.join(tmp, "f"), "zzlocal.dhsp", seul), "--rules", "S17")
        cas("le meme fichier, inclus par un autre source du repertoire : il fournit ses declarations, "
            "il n'est pas juge", not [f for f in c if f["rule"] == "S17"], str(c))
        inclus_seul = ecrire(os.path.join(tmp, "b"), "zzcommun.dhsp", ["1 partage 10,0", "1 autre 5"])
        c, _ = lancer(inclus_seul, "--rules", "S17")
        cas("un fichier sans procedure ni fonction (un fichier inclus) n'est pas juge",
            not [f for f in c if f["rule"] == "S17"], str(c))
        sans_inclus = ecrire(os.path.join(tmp, "c"), "zztraitement.dhsp", TRAITEMENT)
        c, nv = lancer(sans_inclus, "--rules", "S17")
        cas("un inclus introuvable : non verifie, pas de constat",
            not [f for f in c if f["rule"] == "S17"] and any(n["rule"] == "S17" for n in nv), str(nv))

        # --- E13 -----------------------------------------------------------------------------
        masque = ["xwin-masque 2.0", "[masque]", "[enregistrements]",
                  '"zzfdd.dhsd",,zzt,ZZT,0,0',               # 4 : cite plus bas
                  '"zzfdd.dhsd",,zzt,ORPHELIN,0,0',          # 5 : jamais cite
                  '"zzfdd.dhsd",,zzt,ZZ,0,0',                # 6 : contenu dans ZZT, jamais cite seul
                  "[page]", " [champ]", "  [description]", "   donnee=zzt,code,ZZT",
                  "[diva_base]", "[diva]"]
        c, _ = lancer(ecrire(os.path.join(tmp, "d"), "zzez001_sql.dhsf", masque))
        e13 = {f["line"]: f for f in c if f["rule"] == "E13"}
        cas("E13 -- un alias jamais cite hors de [enregistrements] : signale (la regle ne se "
            "declenchait jamais)", 5 in e13 and "ORPHELIN" in e13[5]["message"], str(e13))
        cas("E13 -- un alias cite dans un donnee= : muet", 4 not in e13, str(e13.get(4)))
        cas("E13 -- un alias seulement contenu dans un autre nom (ZZ dans ZZT) : signale -- le mot entier "
            "compte", 6 in e13, str(sorted(e13)))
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
