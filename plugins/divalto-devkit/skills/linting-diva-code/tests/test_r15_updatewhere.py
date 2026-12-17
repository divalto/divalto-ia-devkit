#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R15 -- `UpdateWhere` sans `InitForUpdateWhere` sur la meme instance (#579).

La documentation Divalto : `InitForUpdateWhere` « initialise un RecordSql a $0 » et « n'est a utiliser
qu'avec la methode UpdateWhere ». L'erreur d'execution rapportee dans #579 n'a pas ete reproduite : ni le
message de R15 ni sa fiche ne la citent.
Les trois formes d'appel (methode, fonction generee, alias de domaine) et les deux formes d'init (methode,
fonction de domaine) ; l'init se compte par routine ; l'en-tete d'une routine et un commentaire ne sont pas
des appels. Le standard X.13 : 32 UpdateWhere, tous precedes de leur init -- 0 constat (mesure citee, le pack
n'est pas livre avec le skill).

Fixture fabriquee (noms neutres), ISO-8859-1 + CRLF ; le linter est lance par son CLI.

Lancer :
    py linting-diva-code/tests/test_r15_updatewhere.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))

SOURCE = [
    "Public Procedure Zz_Sans_Init",                          # 1
    "beginp",
    "\tZzVue.Where.Cle(wCle)",
    "\tZzVue.Champ = 1",
    "\tZzVue.UpdateWhere()",                                  # 5 : methode, sans init -> R15
    "endp",
    "Public Procedure Zz_Avec_Init",                          # 7
    "beginp",
    "\tZzVue.Where.Cle(wCle)",
    "\tZzVue.InitForUpdateWhere()",
    "\tZzVue.Champ = 1",
    "\tZzVue.UpdateWhere()",                                  # 12 : init plus haut -> muet
    "endp",
    "Public Procedure Zz_Fonction_Generee",                   # 14
    "beginp",
    "\tUpdateWhere_ZzVue(ZzVue_loc, true)",                   # 16 : fonction generee, sans init -> R15
    "endp",
    "Public Procedure Zz_Alias_Domaine",                      # 18
    "beginp",
    "\tGT_InitForUpdateWhere(ZzVue_loc)",
    "\tZzVue_loc.Champ = 1",
    "\tGT_UpdateWhere_recordSql(ZzVue_loc, true)",            # 22 : init de domaine plus haut -> muet
    "\tGT_UpdateWhere_recordSql(Autre_loc, true)",            # 23 : autre instance -> R15
    "endp",
    "Public Procedure Zz_Init_Ailleurs",                      # 25
    "beginp",
    "\tupDateWhere_ZzVue(ZzVue)",                             # 27 : l'init de Zz_Avec_Init ne compte pas ; casse -> R15
    "endp",
    "Public function int UpdateWhere_ZzVue_Av(&ZzVue, wCle)", # 29 : en-tete d'une routine, pas un appel
    "beginf",
    "\tfreturn(0)",
    "endf",
    "Public Procedure Zz_Divers",                             # 33
    "beginp",
    "\t; ZzVue.UpdateWhere()",                                # 35 : commentaire -> muet
    "\tZzVue.InitForUpdateWhere() | ZzVue.UpdateWhere()",     # 36 : init plus haut sur la ligne -> muet
    "endp",
    "Public Procedure Zz_Init_Dans_Un_Si",                    # 38
    "beginp",
    "\tIf wMode = 1",
    "\t\tZzVue.InitForUpdateWhere()",
    "\tEndif",
    "\tZzVue.Champ = 1",
    "\tZzVue.UpdateWhere()",                                  # 44 : init dans une branche -> muet (silence connu)
    "endp",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="r15_")
    try:
        chemin = os.path.join(tmp, "zzmaj.dhsp")
        with open(chemin, "wb") as f:
            f.write(("\r\n".join(SOURCE) + "\r\n").encode("iso-8859-1"))
        r = subprocess.run([sys.executable, LINT, "--path", chemin], capture_output=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        r15 = {f["line"]: f for k in ("errors", "warnings", "infos") for f in js.get(k, []) if f["rule"] == "R15"}

        cas("#579 -- <inst>.UpdateWhere() sans InitForUpdateWhere : R15, qui dit l'appel a faire sans citer "
            "l'erreur d'execution non reproduite",
            5 in r15 and "InitForUpdateWhere()" in r15[5]["message"] and "0x3049" not in r15[5]["message"],
            str(r15.get(5)))
        cas("R15 est un avertissement", bool(r15) and all(f["severity"] == "warning" for f in r15.values()),
            str([f["severity"] for f in r15.values()]))
        cas("init plus haut dans la routine (Where avant l'init) : muet", 12 not in r15, str(r15.get(12)))
        cas("la fonction generee UpdateWhere_<Vue>(inst, ...) sans init : R15", 16 in r15, str(r15.get(16)))
        cas("l'init de domaine GT_InitForUpdateWhere(inst) vaut init : muet", 22 not in r15, str(r15.get(22)))
        cas("l'alias de domaine sur une AUTRE instance que celle de l'init : R15", 23 in r15, str(r15.get(23)))
        cas("l'init d'une autre routine ne compte pas ; casse ignoree (upDateWhere_) : R15", 27 in r15,
            str(r15.get(27)))
        cas("l'en-tete d'une routine nommee UpdateWhere_<Vue>_Av n'est pas un appel : muet", 29 not in r15,
            str(r15.get(29)))
        cas("un commentaire n'est pas un appel ; init puis UpdateWhere sur la meme ligne : muet",
            35 not in r15 and 36 not in r15, str([r15.get(35), r15.get(36)]))
        cas("constats exacts : lignes 5, 16, 23 et 27", sorted(r15) == [5, 16, 23, 27], str(sorted(r15)))
        cas("silence connu, ecrit dans la fiche : une init posee dans un If compte pour toute la suite de la "
            "routine -- muet, meme si la branche n'est pas prise a l'execution", 44 not in r15, str(r15.get(44)))
        fiche = " ".join(open(os.path.join(HERE, "..", "reference", "rules-recordsql.md"),
                              encoding="utf-8").read().split())
        cas("la fiche R15 dit ce que la regle signale a tort (init faite ailleurs), ce qu'elle ne voit pas, et le "
            "32e appel du standard",
            all(x in fiche for x in ("Ce qu'elle signale a tort", "(`Preparer(Inst)` puis `Inst.UpdateWhere()`)",
                                      "Ce qu'elle ne voit pas", "(`Rec.Inst.UpdateWhere()`)", "(`UpdateWhere_(inst)`)",
                                      "le 32e (`gttmchkbexent.dhsp`)",
                                      "une init posee dans une branche (`If`, `Switch`)")), "")
        r15_fiche = fiche[fiche.find("## R15"):]
        cas("retrait -- ni la page (ligne de table et fiche) ni le message ne citent l'erreur rapportee dans #579",
            r15_fiche.startswith("## R15") and "0x3049" not in fiche and "rapporte" not in r15_fiche
            and not any("0x3049" in f["message"] for f in r15.values()), "")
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
