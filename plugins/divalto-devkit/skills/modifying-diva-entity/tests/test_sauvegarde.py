#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`modify_dhsd_table.py` sauvegarde comme les autres scripts qui ecrivent un dictionnaire.

Regle de sauvegarde (la meme que pour l'ecriture des sources) :
`<fichier>.devkit.bak`, une seule par fichier, remplacee a chaque ecriture ; une copie
`<fichier>.bak` faite a la main n'est JAMAIS touchee. Le script ecrivait `<fichier>.bak` --
donc ecrasait la copie du collaborateur -- et ne nommait pas sa sauvegarde dans son JSON.

Lancer :
    py modifying-diva-entity/tests/test_sauvegarde.py
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MODIFIEUR = os.path.abspath(os.path.join(HERE, "..", "scripts", "modify_dhsd_table.py"))
CRLF = chr(13) + chr(10)
V = "Version=1,20260101000000,ZZROOT              ,20260101000000,ZZROOT              "
DICTIONNAIRE = [
    "[DICTIONNAIRE]", "Nom=zzdd,Dictionnaire de test",
    "[CHAMP]", V, "Nom=ZzCode,Code,1", "Gel=3", "Nature=10", "Flags=n,1,n,n,n,n,n,n,n",
    "[TABLE]", "Nom=ZzPoste,Poste de test", "Taille=34,34", "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=ZzCode,5,2,N,0,0,N,3",
    "Nom=Filler,15,2,N,0,20,N,3", "[/CHAMPS]",
]


def octets(p):
    """Le contenu du fichier, ou None s'il n'existe pas."""
    if not os.path.isfile(p):
        return None
    with open(p, "rb") as fh:
        return fh.read()


def ajouter(dico, nom, *extra):
    r = subprocess.run([sys.executable, MODIFIEUR, "--action", "add-field", "--dhsd", dico,
                        "--table", "ZzPoste", "--name", nom, "--nature", "5"] + list(extra),
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    i = out.find("{")
    return r.returncode, (json.loads(out[i:]) if i >= 0 else None), \
        out + r.stderr.decode("utf-8", "replace")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="mdt_sauv_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" if cond else "  ECHEC %s  " + str(detail)[:300]) % titre)
        if not cond:
            echecs.append(titre)

    try:
        dico = os.path.join(tmp, "zzdd.dhsd")
        with open(dico, "wb") as fh:
            fh.write((CRLF.join(DICTIONNAIRE) + CRLF).encode("iso-8859-1"))
        with open(dico + ".bak", "wb") as fh:
            fh.write(b"copie du collaborateur")
        avant = octets(dico)
        code, js, txt = ajouter(dico, "ZzUn")
        check("1. la sauvegarde s'appelle <fichier>.devkit.bak et porte l'etat d'avant",
              code == 0 and os.path.exists(dico + ".devkit.bak")
              and octets(dico + ".devkit.bak") == avant, txt[-300:])
        check("1b. le JSON la nomme, et dit qu'aucune n'a ete remplacee",
              js and (js.get("backup") or "").endswith("zzdd.dhsd.devkit.bak")
              and js.get("backup_replaced") is False, js)
        check("1c. la copie .bak du collaborateur n'est pas touchee",
              octets(dico + ".bak") == b"copie du collaborateur")
        entre_deux = octets(dico)
        code, js, txt = ajouter(dico, "ZzDeux")
        check("2. une seconde ecriture remplace la sauvegarde, et le dit",
              code == 0 and js.get("backup_replaced") is True
              and octets(dico + ".devkit.bak") == entre_deux, txt[-300:])
        code, js, txt = ajouter(dico, "ZzTrois", "--dry-run")
        check("3. --dry-run : pas de sauvegarde, et le JSON le dit",
              code == 0 and js.get("backup") is None
              and octets(dico + ".devkit.bak") == entre_deux, txt[-300:])
        if os.path.isfile(dico + ".devkit.bak"):
            os.remove(dico + ".devkit.bak")
        os.makedirs(os.path.join(dico + ".devkit.bak", "occupe"))
        avant = octets(dico)
        code, js, txt = ajouter(dico, "ZzQuatre")
        check("4. sauvegarde impossible : ecriture refusee, fichier intact",
              code == 1 and octets(dico) == avant and "INTACT" in txt, (code, txt[-300:]))
        shutil.rmtree(dico + ".devkit.bak")
        os.chmod(dico, stat.S_IREAD)
        try:
            code, js, txt = ajouter(dico, "ZzCinq")
            code2, js2, txt2 = ajouter(dico, "ZzSix", "--no-backup")
        finally:
            os.chmod(dico, stat.S_IWRITE)
        check("5. dictionnaire en lecture seule : refus propre, avec ou sans sauvegarde",
              code == 1 and "lecture seule" in txt and code2 == 1 and "INTACT" in txt2
              and "Erreur interne" not in txt2 and octets(dico) == avant
              and not os.path.exists(dico + ".devkit.bak"), (code, code2, txt2[-300:]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
