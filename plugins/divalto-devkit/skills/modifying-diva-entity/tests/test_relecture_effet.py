#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`modify_dhsd_table.py` -- le verdict se deduit de la relecture, il ne s'annonce pas.

Les trois actions ecrivantes rendaient `"success": True` en dur, place juste apres
l'appel d'ecriture et sans aucune condition. `write_dhsd` ecrit et ne retourne rien :
le champ etait donc vrai par construction. Il restait vrai si le fichier n'avait pas
ete ecrit, s'il l'avait ete en UTF-8 ou en LF, si la modification n'y figurait pas,
ou si la `Taille=` relue n'etait pas celle qui venait d'etre calculee.

COMMENT CES CAS FONT LEUR PREUVE
--------------------------------
Sur le chemin nominal, un `success` litteral et un `success` relu disent la MEME chose
-- c'est ce qui rend le defaut invisible. Il faut donc faire mentir l'ecriture. Les cas
3 a 7, 9, 11 et 11b remplacent `write_dhsd` par une version qui annonce avoir ecrit et
pose autre chose (rien du tout, de l'UTF-8, du LF, un fichier efface, une `Taille=`
faussee, une place reservee qui ne vaut plus la Nature du champ) et exigent que le
rapport le VOIE : `success: false`, motif sur stderr, exit 3.

Le cas 2 garde l'autre bord : en `--dry-run` rien n'est ecrit, et le script ne doit pas
revendiquer une relecture qui n'a pas eu lieu.

Aucun poste Divalto requis : le dictionnaire de test est ecrit dans un repertoire
temporaire, en ISO-8859-1 + CRLF comme un vrai `.dhsd`.

Lancer :
    py modifying-diva-entity/tests/test_relecture_effet.py
"""
import ast
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
MODIFIEUR = os.path.join(SCRIPTS, "modify_dhsd_table.py")
ACTIONS_ECRIVANTES = ("action_add_field", "action_modify_field", "action_remove_field")

# Un .dhsd minimal mais realiste. La description accentuee n'est pas decorative :
# c'est elle qui rend l'ecriture en UTF-8 distinguable de l'ISO-8859-1.
DICTIONNAIRE = [
    "[DICTIONNAIRE]",
    "Nom=tst,Dictionnaire de test",
    "[CHAMP]",
    "Version=1,20260101000000,ESSAI               ,20260101000000,ESSAI               ",
    "Nom=Code,Code du poste,1",
    "Gel=3",
    "Nature=10",
    "Flags=n,1,n,n,n,n,n,n,n",
    "[CHAMP]",
    "Version=1,20260101000000,ESSAI               ,20260101000000,ESSAI               ",
    "Nom=Libelle,Libellé du poste,1",
    "Gel=3",
    "Nature=30",
    "Flags=n,1,n,n,n,n,n,n,n",
    "[TABLE]",
    "Nom=TstPoste,Poste de test",
    "Taille=64,64",
    "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3",
    "Nom=Dos,2,2,N,0,0,N,3",
    "Nom=Code,5,2,N,0,0,N,3",
    "Nom=Libelle,15,2,N,0,0,N,3",
    "Nom=Filler,45,2,N,0,20,N,3",
    "[/CHAMPS]",
    "[INDEX]",
    "Nom=TstPosteCle,Cle principale",
    "Table=TstPoste",
    "[CHAMPS]",
    "Nom=Ce1,1,1",
    "Nom=Dos,2,3",
    "Nom=Code,5,10",
    "[/CHAMPS]",
]

# Le pilote de detournement : il charge le modifieur, remplace son ecriture par une
# version qui ANNONCE avoir ecrit et pose autre chose, puis lance main().
DETOURNEMENT = '''
import importlib.util, os, sys

SCRIPTS, MODE = sys.argv[1], sys.argv[2]
ARGS = sys.argv[3:]
sys.path.insert(0, SCRIPTS)
_spec = importlib.util.spec_from_file_location(
    "modify_dhsd_table", os.path.join(SCRIPTS, "modify_dhsd_table.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

_vraie_ecriture = _mod.write_dhsd


def _ecriture_qui_ment(path, lines, backup=True):
    if MODE == "rien":
        return                      # on n ecrit pas -- et on ne le dit pas
    _vraie_ecriture(path, lines, backup=backup)
    if MODE == "absent":
        os.remove(path)
        return
    with open(path, "rb") as fh:
        donnees = fh.read()
    if MODE == "utf8":
        donnees = donnees.decode("iso-8859-1").encode("utf-8")
    elif MODE == "lf":
        donnees = donnees.replace(bytes([13, 10]), bytes([10]))
    elif MODE == "taille":
        donnees = donnees.replace(b"Taille=64,64", b"Taille=999,999")
    elif MODE == "decale":
        # Le champ qui suit l'ajout (le Filler) recule d'un octet : la table reserve 9
        # octets au champ ajoute, sa Nature en demande 8. Ni la Taille=, ni la Nature,
        # ni la presence ne changent -- seule la confrontation place / Nature le voit.
        donnees = donnees.replace(b"Nom=Filler,53,", b"Nom=Filler,54,")
    elif MODE == "nature":
        # La declaration PREEXISTANTE du champ ajoute change de Nature, a taille egale
        # (`8` -> `8,0`, 8 octets tous deux) : seule la confrontation de la Nature le voit.
        donnees = donnees.replace(bytes("Nature=8", "ascii") + bytes([13, 10]),
                                  bytes("Nature=8,0", "ascii") + bytes([13, 10]), 1)
    with open(path, "wb") as fh:
        fh.write(donnees)


_mod.write_dhsd = _ecriture_qui_ment
sys.argv = ["modify_dhsd_table.py"] + ARGS
_mod.main()
'''


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="dhsd_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def dictionnaire(nom, lignes=None):
        """Ecrit un .dhsd neuf sous ce nom. Chaque cas a le sien : un nom partage
        ferait passer un cas grace au fichier du voisin."""
        chemin = os.path.join(tmp, nom)
        with open(chemin, "wb") as f:
            f.write("\r\n".join(lignes or DICTIONNAIRE).encode("iso-8859-1"))
        return chemin

    def empreinte(p):
        return hashlib.sha256(io.open(p, "rb").read()).hexdigest()

    def decoder(sortie):
        try:
            return json.loads(sortie[sortie.index("{"):]) if "{" in sortie else None
        except Exception:
            return None

    def lancer(*args):
        r = subprocess.run([sys.executable, MODIFIEUR] + list(args), capture_output=True)
        return (r.returncode, decoder(r.stdout.decode("utf-8", "replace")),
                r.stderr.decode("utf-8", "replace"))

    def detourner(mode, *args):
        pilote = os.path.join(tmp, "detournement_%s.py" % mode)
        io.open(pilote, "w", encoding="utf-8", newline="").write(DETOURNEMENT)
        r = subprocess.run([sys.executable, pilote, SCRIPTS, mode] + list(args),
                           capture_output=True, cwd=tmp)
        return (r.returncode, decoder(r.stdout.decode("utf-8", "replace")),
                r.stderr.decode("utf-8", "replace"))

    def ajout(dhsd):
        return ("--action", "add-field", "--dhsd", dhsd, "--table", "TstPoste",
                "--name", "Couleur", "--nature", "8")

    try:
        # --- 1. add-field nominal : le verdict porte la trace de la relecture -------
        d1 = dictionnaire("m_nominal.dhsd")
        code, js, err = lancer(*ajout(d1))
        check("1. add-field nominal : exit 0 et success", code == 0 and js
              and js.get("success") is True, "code=%s %s" % (code, err[:160]))
        v = (js or {}).get("verification") or {}
        check("1b. le rapport porte un bloc `verification` effectivement fait",
              v.get("effectuee") is True and v.get("ecarts") == [], str(v)[:200])
        check("1c. et il porte les MESURES prises sur le fichier",
              v.get("encodage") == "iso-8859-1" and v.get("fins_de_ligne") == "CRLF"
              and v.get("modification_presente") is True
              and v.get("taille_relue") == 64 and v.get("nature_relue") == "8",
              str(v)[:240])

        # --- 2. --dry-run : ne revendique pas une relecture qui n'a pas eu lieu -----
        d2 = dictionnaire("m_dryrun.dhsd")
        avant2 = empreinte(d2)
        code2, js2, err2 = lancer(*(ajout(d2) + ("--dry-run",)))
        v2 = (js2 or {}).get("verification") or {}
        check("2. --dry-run : la relecture est declaree NON faite, avec sa raison",
              code2 == 0 and v2.get("effectuee") is False and bool(v2.get("raison"))
              and v2.get("modification_presente") is None,
              "code=%s v=%s" % (code2, str(v2)[:200]))
        check("2b. temoin : le .dhsd n'a effectivement pas bouge",
              empreinte(d2) == avant2)

        # --- 3. l'ecriture n'a PAS eu lieu : le rapport doit le voir ----------------
        d3 = dictionnaire("m_sans_ecriture.dhsd")
        code3, js3, err3 = detourner("rien", *ajout(d3))
        check("3. une ecriture qui n'a pas eu lieu rend success: false",
              js3 is not None and js3.get("success") is False, str(js3)[:200])
        check("3b. et le code de sortie suit le verdict (exit 3)", code3 == 3,
              "code=%s" % code3)
        check("3c. l'ecart nomme le champ absent, sur stderr",
              "Couleur" in err3 and "absent" in err3, err3[:220])

        # --- 4. ecriture en UTF-8 --------------------------------------------------
        d4 = dictionnaire("m_utf8.dhsd")
        code4, js4, err4 = detourner("utf8", *ajout(d4))
        v4 = (js4 or {}).get("verification") or {}
        check("4. un .dhsd reecrit en UTF-8 est detecte",
              v4.get("encodage") == "utf-8" and js4.get("success") is False,
              str(v4)[:220])
        check("4b. et le code de sortie suit le verdict (exit 3)", code4 == 3,
              "code=%s" % code4)

        # --- 5. ecriture en LF -----------------------------------------------------
        d5 = dictionnaire("m_lf.dhsd")
        code5, js5, err5 = detourner("lf", *ajout(d5))
        v5 = (js5 or {}).get("verification") or {}
        check("5. des fins de ligne LF sont detectees",
              v5.get("fins_de_ligne") == "LF" and js5.get("success") is False,
              str(v5)[:220])
        check("5b. et le code de sortie suit le verdict (exit 3)", code5 == 3,
              "code=%s" % code5)

        # --- 6. fichier efface apres ecriture --------------------------------------
        d6 = dictionnaire("m_efface.dhsd")
        code6, js6, err6 = detourner("absent", *ajout(d6))
        check("6. un fichier absent apres l'ecriture est detecte",
              js6 is not None and js6.get("success") is False and code6 == 3
              and "absent" in err6.lower(),
              "code=%s err=%s" % (code6, err6[:200]))

        # --- 7. la Taille relue est confrontee a celle qui a ete calculee -----------
        d7 = dictionnaire("m_taille.dhsd")
        code7, js7, err7 = detourner("taille", *ajout(d7))
        v7 = (js7 or {}).get("verification") or {}
        check("7. une Taille= faussee est detectee",
              v7.get("taille_relue") == 999 and js7.get("success") is False
              and code7 == 3, "code=%s v=%s" % (code7, str(v7)[:200]))
        check("7b. et l'ecart dit les deux valeurs",
              "999" in err7 and "64" in err7, err7[:220])

        # --- 8. modify-field : la Nature relue est celle qu'on a demandee -----------
        d8 = dictionnaire("m_modif.dhsd")
        code8, js8, err8 = lancer("--action", "modify-field", "--dhsd", d8,
                                  "--table", "TstPoste", "--name", "Libelle",
                                  "--new-nature", "40")
        v8 = (js8 or {}).get("verification") or {}
        check("8. modify-field nominal : la Nature RELUE vaut la nouvelle",
              code8 == 0 and v8.get("nature_relue") == "40"
              and js8.get("success") is True,
              "code=%s v=%s" % (code8, str(v8)[:200]))

        # --- 9. modify-field sans ecriture : la presence ne suffit pas --------------
        # Le champ est toujours la : seul le controle de la NATURE peut voir l'echec.
        d9 = dictionnaire("m_modif_sans_ecriture.dhsd")
        code9, js9, err9 = detourner("rien", "--action", "modify-field", "--dhsd", d9,
                                     "--table", "TstPoste", "--name", "Libelle",
                                     "--new-nature", "40")
        v9 = (js9 or {}).get("verification") or {}
        check("9. modify-field sans ecriture : la Nature relue trahit l'echec",
              js9 is not None and js9.get("success") is False and code9 == 3
              and v9.get("nature_relue") == "30",
              "code=%s v=%s" % (code9, str(v9)[:200]))

        # --- 10. remove-field : l'effet attendu est une DISPARITION -----------------
        d10 = dictionnaire("m_suppr.dhsd")
        code10, js10, err10 = lancer(*ajout(d10))
        code10b, js10b, err10b = lancer("--action", "remove-field", "--dhsd", d10,
                                        "--table", "TstPoste", "--name", "Couleur")
        v10 = (js10b or {}).get("verification") or {}
        check("10. remove-field nominal : la disparition est relue",
              code10 == 0 and code10b == 0 and js10b.get("success") is True
              and v10.get("modification_presente") is True,
              "codes=%s/%s v=%s" % (code10, code10b, str(v10)[:180]))
        # La ligne de TABLE est `Nom=Couleur,<position>,...` ; la declaration [CHAMP]
        # est `Nom=Couleur,<description>,1` et n'est PAS supprimee par cette action.
        texte10 = io.open(d10, encoding="iso-8859-1").read()
        check("10b. temoin : la ligne de table a bien disparu du fichier",
              re.search(r"^Nom=Couleur,\d", texte10, re.M) is None,
              texte10[texte10.find("[CHAMPS]"):][:200])
        check("10c. temoin : la declaration [CHAMP] survit, elle (l'action ne la touche pas)",
              "Nom=Couleur,Couleur,1" in texte10)

        # --- 11. remove-field sans ecriture : le champ est toujours la --------------
        d11 = dictionnaire("m_suppr_sans_ecriture.dhsd")
        lancer(*ajout(d11))
        code11, js11, err11 = detourner("rien", "--action", "remove-field", "--dhsd",
                                        d11, "--table", "TstPoste", "--name", "Couleur")
        check("11. remove-field sans ecriture : le champ toujours present est vu",
              js11 is not None and js11.get("success") is False and code11 == 3
              and "TOUJOURS" in err11, "code=%s err=%s" % (code11, err11[:200]))

        # --- 11b. la place reservee est confrontee a la Nature relue ----------------
        # L'incoherence que produisait un ajout sur un champ deja declare avec une autre
        # Nature : la table et la declaration ne disent plus la meme taille. Le refus en
        # amont l'empeche desormais ; ce cas garde la relecture elle-meme, isolee de
        # toute autre regle (presence, Taille= et Nature restent justes).
        d11b = dictionnaire("m_decale.dhsd")
        code11b, js11b, err11b = detourner("decale", *ajout(d11b))
        v11b = (js11b or {}).get("verification") or {}
        check("11b. une place reservee qui ne vaut pas la Nature relue est detectee",
              js11b is not None and js11b.get("success") is False and code11b == 3
              and v11b.get("taille_reservee") == 9 and v11b.get("taille_relue") == 64
              and v11b.get("nature_relue") == "8",
              "code=%s v=%s" % (code11b, str(v11b)[:240]))
        check("11c. et l'ecart dit les deux tailles",
              "reserve 9 octets" in err11b and "en demande 8" in err11b, err11b[:260])

        # --- 11d. la Nature est confrontee aussi quand la declaration PREEXISTAIT ------
        # C'etait l'angle mort : la relecture sautait la Nature des que le [CHAMP] etait
        # deja la -- exactement le cas ou add-field rendait le dictionnaire incoherent.
        # `Couleur` est declare (Nature=8) avant l'ajout ; l'ecriture detournee lui pose
        # `8,0` : meme taille, autre Nature. Le controle de taille ne peut pas le voir.
        avec_decl = DICTIONNAIRE[:2] + [
            "[CHAMP]",
            "Version=1,20260101000000,ESSAI               ,20260101000000,ESSAI               ",
            "Nom=Couleur,Couleur du poste,1",
            "Gel=3",
            "Nature=8",
            "Flags=n,1,n,n,n,n,n,n,n",
        ] + DICTIONNAIRE[2:]
        d11d = dictionnaire("m_nature_preexistante.dhsd", avec_decl)
        code11d, js11d, err11d = detourner("nature", *ajout(d11d))
        v11d = (js11d or {}).get("verification") or {}
        check("11d. declaration preexistante : une Nature changee a taille egale est vue",
              js11d is not None and js11d.get("champ_created") is False
              and js11d.get("success") is False and code11d == 3
              and v11d.get("nature_relue") == "8,0" and v11d.get("taille_reservee") == 8,
              "code=%s v=%s" % (code11d, str(v11d)[:240]))

        # --- 12. plus aucun `success` litteral dans une action ecrivante ------------
        # Lu a l'AST, pas au grep : `list-fields` ne produit aucun effet, son
        # `success` litteral est legitime et ne doit pas etre compte.
        litteraux = []
        try:
            arbre = ast.parse(io.open(MODIFIEUR, encoding="utf-8").read())
            for noeud in ast.walk(arbre):
                if isinstance(noeud, ast.FunctionDef) and noeud.name in ACTIONS_ECRIVANTES:
                    for sous in ast.walk(noeud):
                        if not isinstance(sous, ast.Dict):
                            continue
                        for cle, valeur in zip(sous.keys, sous.values):
                            if (isinstance(cle, ast.Constant) and cle.value == "success"
                                    and isinstance(valeur, ast.Constant)
                                    and valeur.value is True):
                                litteraux.append(noeud.name)
        except Exception as exc:
            litteraux.append("lecture impossible : %s" % exc)
        check("12. aucune action ecrivante ne pose `success: True` en dur",
              litteraux == [], "en dur dans : %s" % ", ".join(litteraux))

        # --- 13. ANCRAGE : la page dit d'ou vient le verdict ------------------------
        try:
            page = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        except Exception:
            page = ""
        plat = " ".join(page.replace("**", "").replace("> ", " ").split())
        check("13. SKILL.md dit que `success` se deduit d'une relecture",
              "`success` se deduit d'une relecture du `.dhsd`, il ne s'annonce pas" in plat
              and "verification" in page and "exit 3" in page,
              "SKILL.md : %d caracteres lus" % len(page))

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
