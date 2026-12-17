#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un caractere impossible a encoder ne doit JAMAIS vider le dictionnaire.

Les scripts qui ecrivent un `.dhsd` ouvraient le fichier en ecriture **avant** d'encoder
leur contenu. `open(path, "w")` tronque a 0 octet des l'ouverture : un seul caractere hors
ISO-8859-1 dans un argument suffisait alors a detruire le dictionnaire, et le message
parlait d'« Erreur interne » ou d'« Erreur ecriture », jamais du fichier vide. Avec
`--no-backup`, la perte etait totale.

Mesure du 2026-09-29, avant correctif, par les enchainements reels du skill :

| Script | Comment le caractere arrive | Effet |
|---|---|---|
| `modify_field_nature.py` | `--new-nature` en chiffres arabes (le convertisseur les acceptait) | 312 -> **0 octet** |
| `generate_surcharge_field.py --append-to` | `--label` portant la ligature de « Coeur » | 609 -> **0 octet** |

CE QUE CES CAS EXIGENT, ET POURQUOI LEURS FIXTURES SONT CE QU'ELLES SONT
------------------------------------------------------------------------
Une premiere version de ces cas passait **sans rien prouver** : les fixtures etaient
refusees plus tot (Nature invalide, surcharge sans `[CHAMPR]`), donc le script n'atteignait
jamais son ecriture. Ils enchainent desormais les scripts comme le skill le fait vraiment --
`--output` puis `--append-to` pour la surcharge -- et **le cas 0 mesure cet enchainement** :
si un temoin nominal cessait d'ecrire, les cas suivants deviendraient creux sans rougir.

1. le `.dhsd` est **intact, octet pour octet** (cas 1, 2) ;
2. le message **nomme le caractere** et dit que le fichier est intact (cas 1b, 2b) ;
3. aucun `.bak` n'est cree pour une ecriture qui n'a pas lieu (cas 1c) ;
4. intact aussi **avec `--no-backup`**, ou il n'y a aucun filet (cas 1d) ;
5. l'ecriture est **atomique** : une panne ne laisse jamais le fichier a moitie ecrit, ni de
   temporaire abandonne (cas 3, 3b) ;
6. **aucun script du skill n'ouvre plus un fichier en ecriture** hors du module (cas 4) --
   c'est ce qui garde la classe, et non les seuls scripts corriges ;
7. temoins : le chemin nominal ecrit toujours, et un accent ISO-8859-1 legitime passe.

Aucun poste Divalto requis : tout est ecrit dans un repertoire temporaire.

Lancer :
    py managing-diva-dictionaries/tests/test_ecriture_sure.py
"""
import ast
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
MODULE = os.path.join(SCRIPTS, "_ecriture_sure.py")

# Caracteres absents de l'ISO-8859-1, par la facon dont ils arrivent :
LIGATURE = "Cœur"                 # un mot francais courant
CHIFFRES_ARABES = "٢٠"       # acceptes par int(), donc par le convertisseur
ESPACE_FINE = "A B"               # invisible a la relecture humaine

STANDARD = [
    "[DICTIONNAIRE]", "Nom=std,Standard de test",
    "[CHAMP]", "Nom=UTSTPOSTE,Conteneur utilisateur,1", "Gel=3", "Nature=100",
    "[CHAMP]", "Nom=Code,Code,1", "Gel=3", "Nature=10",
    "[TABLE]", "Version=1,20260101000000,ESSAI,20260101000000,ESSAI", "DateM=AA01",
    "Nom=TstPoste,Poste de test", "Taille=120,120", "[CHAMPS]",
    "Nom=Code,1,2,N,0,0,N,3", "Nom=UTSTPOSTE,11,2,N,0,0,N,3", "[/CHAMPS]",
    "[BASE]", "Version=1,20260101000000,ESSAI,20260101000000,ESSAI", "DateM=BB02",
    "Nom=TstBase,Base de test,1", "Fichier=I,0,TSTBASE.dhfi",
    "[TABLES]", "Nom=TstPoste,0", "[/TABLES]",
]
DICTIONNAIRE = [
    "[DICTIONNAIRE]", "Nom=tst,Dictionnaire de test",
    "[CHAMP]", "Nom=Code,Code du poste,1", "Gel=3", "Nature=10",
    "[CHAMP]", "Nom=Libelle,Libellé du poste,1", "Gel=3", "Nature=30",
    "[CHAMP]", "Nom=UTstPoste,Zone utilisateur,1", "Gel=3", "Nature=10",
    "[TABLE]", "Nom=TstPoste,Poste de test", "Taille=64,64", "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=Code,10,2,N,0,0,N,3",
    "Nom=Libelle,20,2,N,0,0,N,3", "Nom=Filler,50,2,N,0,6,N,3",
    "Nom=UTstPoste,56,2,N,0,0,N,3", "[/CHAMPS]",
]


def charger_module():
    spec = importlib.util.spec_from_file_location("_ecriture_sure", MODULE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="dhsd_ecr_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def fabriquer(nom, lignes):
        chemin = os.path.join(tmp, nom)
        with open(chemin, "wb") as f:
            f.write("\r\n".join(lignes).encode("iso-8859-1"))
        return chemin

    def empreinte(p):
        return hashlib.sha256(io.open(p, "rb").read()).hexdigest() if os.path.exists(p) else "ABSENT"

    def lancer(script, *args):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                           capture_output=True)
        return (r.returncode, r.stdout.decode("utf-8", "replace"),
                r.stderr.decode("utf-8", "replace"))

    def surcharge_de_depart(nom, libelle="Premier"):
        """Cree une vraie surcharge (mode --output), sur laquelle --append-to peut ecrire."""
        std = fabriquer(nom + "_std.dhsd", STANDARD)
        sur = os.path.join(tmp, nom + "_sur.dhsd")
        code, out, err = lancer("generate_surcharge_field.py", "--dhsd-standard", std,
                                "--table", "TstPoste", "--field-name", "speA",
                                "--nature", "10", "--label", libelle, "--user", "essai",
                                "--output", sur)
        return std, sur, code, out + err

    try:
        # --- 0. les enchainements atteignent bien l'ecriture -------------------------
        # Sans ce cas, une fixture refusee plus tot rendrait les cas 1 et 2 creux.
        std0, sur0, code0, msg0 = surcharge_de_depart("t0")
        check("0. temoin : la surcharge de depart est bien ecrite (--output)",
              code0 == 0 and os.path.exists(sur0) and os.path.getsize(sur0) > 0,
              "exit=%s %s" % (code0, msg0.strip()[-200:]))
        d0 = fabriquer("t0_nominal.dhsd", DICTIONNAIRE)
        avant0 = empreinte(d0)
        code, out, err = lancer("modify_field_nature.py", "--path", d0, "--field",
                                "Libelle", "--new-nature", "40")
        check("0b. temoin : modify_field_nature.py nominal ecrit (exit 0, fichier modifie)",
              code == 0 and empreinte(d0) != avant0,
              "exit=%s %s" % (code, (out + err).strip()[-200:]))

        # --- 1. modify_field_nature : le caractere arrive par --new-nature ------------
        for libelle, texte in (("chiffres arabes", CHIFFRES_ARABES),
                               ("espace fine", ESPACE_FINE)):
            p = fabriquer("mfn_%s.dhsd" % libelle.replace(" ", "_"), DICTIONNAIRE)
            avant, taille_avant = empreinte(p), os.path.getsize(p)
            code, out, err = lancer("modify_field_nature.py", "--path", p, "--field",
                                    "Libelle", "--new-nature", texte)
            check("1. modify_field_nature.py, %s : .dhsd intact" % libelle,
                  empreinte(p) == avant and os.path.getsize(p) == taille_avant,
                  "%d -> %d octets, exit=%s" % (taille_avant, os.path.getsize(p), code))

        p = fabriquer("mfn_msg.dhsd", DICTIONNAIRE)
        code, out, err = lancer("modify_field_nature.py", "--path", p, "--field",
                                "Libelle", "--new-nature", CHIFFRES_ARABES)
        message = out + err
        # Le point de code (U+0662), pas le caractere brut : stderr echappe ce que la
        # console ne peut pas encoder, et le message serait illisible pour le test comme
        # pour le lecteur. C'est pourquoi le script ecrit AUSSI le point de code.
        # Le refus est explicite -- pas une trace de pile -- et le motif cite la valeur
        # fautive. Depuis que le convertisseur refuse les chiffres non ASCII, ce script
        # s'arrete AVANT l'encodage (defense en profondeur) : le message d'encodage lui-meme
        # est garde par le cas 2b (`--label`, texte libre) et par le cas 10b de
        # `modifying-diva-entity` (`--name`).
        check("1b. le refus est explicite, sans trace de pile",
              code != 0 and "Traceback" not in message
              and ("Nature" in message or "INTACT" in message.upper()),
              message.strip()[-240:])
        check("1c. aucun .bak n'est cree pour une ecriture qui n'a pas lieu",
              not os.path.exists(p + ".devkit.bak"), "un .bak a ete cree")

        p = fabriquer("mfn_nobak.dhsd", DICTIONNAIRE)
        avant = empreinte(p)
        code, out, err = lancer("modify_field_nature.py", "--path", p, "--field", "Libelle",
                                "--new-nature", CHIFFRES_ARABES, "--no-backup")
        check("1d. --no-backup : .dhsd intact alors qu'il n'y a aucun filet",
              empreinte(p) == avant and not os.path.exists(p + ".devkit.bak"),
              "%d octets, exit=%s" % (os.path.getsize(p), code))

        # --- 2. generate_surcharge_field --append-to : par --label -------------------
        std, sur, code, msg = surcharge_de_depart("t2")
        avant, taille_avant = empreinte(sur), os.path.getsize(sur)
        code, out, err = lancer("generate_surcharge_field.py", "--dhsd-standard", std,
                                "--table", "TstPoste", "--field-name", "speB",
                                "--nature", "10", "--label", LIGATURE, "--user", "essai",
                                "--append-to", sur)
        message = out + err
        check("2. generate_surcharge_field.py --append-to : la surcharge est intacte",
              empreinte(sur) == avant and os.path.getsize(sur) == taille_avant,
              "%d -> %d octets, exit=%s" % (taille_avant, os.path.getsize(sur), code))
        check("2b. et le message nomme le caractere et dit INTACT",
              "U+0153" in message and "INTACT" in message.upper()
              and "ISO-8859-1" in message.upper(), message.strip()[-240:])
        # Temoin : un accent qui EXISTE en ISO-8859-1 doit passer. Sans lui, refuser tout
        # caractere non ASCII passerait pour un correctif.
        std, sur, code, msg = surcharge_de_depart("t2c")
        avant = empreinte(sur)
        code, out, err = lancer("generate_surcharge_field.py", "--dhsd-standard", std,
                                "--table", "TstPoste", "--field-name", "speC",
                                "--nature", "10", "--label", "Libellé accentué",
                                "--user", "essai", "--append-to", sur)
        relu = io.open(sur, "rb").read().decode("iso-8859-1")
        check("2c. temoin : un libelle accentue ISO-8859-1 est ecrit tel quel",
              code == 0 and empreinte(sur) != avant and "Libellé accentué" in relu,
              "exit=%s %s" % (code, (out + err).strip()[-200:]))

        # --- 3. l'ecriture est atomique ----------------------------------------------
        mod = charger_module()
        p = fabriquer("atomique.dhsd", DICTIONNAIRE)
        avant = empreinte(p)
        try:
            mod.ecrire_texte(p, "Nouveau contenu\r\n" + LIGATURE, "iso-8859-1")
            leve = False
        except mod.EncodageImpossible:
            leve = True
        restes = [n for n in os.listdir(tmp) if n.startswith(".tmp_")]
        check("3. ecrire_texte leve sans toucher au fichier, et ne laisse aucun temporaire",
              leve and empreinte(p) == avant and restes == [],
              "leve=%s intact=%s restes=%s" % (leve, empreinte(p) == avant, restes))
        # Une panne PENDANT l'ecriture ne doit pas laisser une destination a moitie ecrite :
        # on fait echouer le disque, et on exige l'ancien contenu entier.
        vrai_replace = os.replace

        def replace_qui_echoue(a, b):
            raise OSError("disque plein (simule)")

        os.replace = replace_qui_echoue
        try:
            mod.ecrire_octets(p, b"contenu de remplacement")
            panne = False
        except OSError:
            panne = True
        finally:
            os.replace = vrai_replace
        restes = [n for n in os.listdir(tmp) if n.startswith(".tmp_")]
        check("3b. une panne pendant l'ecriture laisse l'ancien fichier ENTIER, sans reste",
              panne and empreinte(p) == avant and restes == [],
              "panne=%s intact=%s restes=%s" % (panne, empreinte(p) == avant, restes))

        # --- 3c. modify_field_nature : refus AVANT ecriture sur ce qu'il ne sait pas -----
        # C'est la cible du renvoi de `modifying-diva-entity` pour un champ partage. Mesure
        # du 2026-09-29 : sur une table portant une fenetre `TableInsere=` APRES le champ,
        # il decalait les champs et laissait la fenetre en place -- table corrompue -- puis
        # signalait l'echec APRES avoir ecrit. Et il ne mettait a jour que le premier nombre
        # de `Taille=` (`Taille=110,100`), alors que 3 410 tables sur 3 411 du standard ont
        # les deux egaux.
        commun = [
            "[DICTIONNAIRE]", "Nom=tst,Test",
            "[CHAMP]", "Nom=Code,Code,1", "Gel=3", "Nature=10",
            "[CHAMP]", "Nom=Libelle,Libelle,1", "Gel=3", "Nature=30",
            "[TABLE]", "Nom=TstInseree,Embarquee", "Taille=30,30", "[CHAMPS]",
            "Nom=Code,1,2,N,0,0,N,1", "Nom=Filler,11,2,N,0,20,N,1", "[/CHAMPS]",
        ]
        structures = {
            "fenetre TableInsere apres le champ": [
                "[TABLE]", "Nom=TstA,Avec fenetre", "Taille=100,100", "[CHAMPS]",
                "Nom=Libelle,1,2,N,0,0,N,1", "TableInsere=TstInseree,31,30,0,1",
                "Nom=Filler,61,2,N,0,40,N,1", "[/CHAMPS]"],
            "bloc [UNION]": [
                "[TABLE]", "Nom=TstA,Avec union", "Taille=100,100", "[CHAMPS]",
                "Nom=Libelle,1,2,N,0,0,N,1", "[UNION]", "TailleUnion=31,20,N,1",
                "Nom=Code,1,2,N,0,0,N,1", "[/UNION]",
                "Nom=Filler,51,2,N,0,50,N,1", "[/CHAMPS]"],
        }
        for libelle, bloc in structures.items():
            p = fabriquer("mfn_struct_%d.dhsd" % len(libelle), commun + bloc)
            avant = empreinte(p)
            code, out, err = lancer("modify_field_nature.py", "--path", p, "--field",
                                    "Libelle", "--new-nature", "40", "--no-backup")
            check("3c. modify_field_nature.py, %s : refus AVANT ecriture, fichier intact"
                  % libelle,
                  code != 0 and empreinte(p) == avant and "INTACT" in (out + err).upper(),
                  "exit=%s %s" % (code, (out + err).strip()[-200:]))
        # Temoin : sans structure, il ecrit -- et met a jour les DEUX nombres de Taille=.
        sans = ["[TABLE]", "Nom=TstB,Sans structure", "Taille=100,100", "[CHAMPS]",
                "Nom=Libelle,1,2,N,0,0,N,1", "Nom=Filler,31,2,N,0,70,N,1", "[/CHAMPS]"]
        p = fabriquer("mfn_temoin.dhsd", commun + sans)
        code, out, err = lancer("modify_field_nature.py", "--path", p, "--field", "Libelle",
                                "--new-nature", "40", "--no-backup")
        relu = io.open(p, "rb").read().decode("iso-8859-1")
        check("3d. temoin : sans structure il ecrit, et les DEUX nombres de Taille= suivent",
              code == 0 and "Taille=110,110" in relu and "Taille=110,100" not in relu,
              "exit=%s tailles=%s" % (code, [l for l in relu.split("\r\n")
                                             if l.startswith("Taille=")]))

        # --- 4. la CLASSE : plus aucun script du skill n'ouvre un fichier en ecriture --
        # Lu a l'AST : c'est le geste (`open(..., "w")`) qui est interdit, pas un nom de
        # script. Un script neuf qui le referait serait pris ici, et non a la prochaine
        # perte de dictionnaire.
        coupables = []
        for nom in sorted(os.listdir(SCRIPTS)):
            if not nom.endswith(".py") or nom == "_ecriture_sure.py":
                continue
            arbre = ast.parse(io.open(os.path.join(SCRIPTS, nom), encoding="utf-8").read())
            for noeud in ast.walk(arbre):
                cible = None
                if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name) \
                        and noeud.func.id == "open":
                    cible = noeud.args[1] if len(noeud.args) > 1 else None
                    cible = cible or next((k.value for k in noeud.keywords
                                           if k.arg == "mode"), None)
                elif isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) \
                        and noeud.func.attr in ("open", "write_text", "write_bytes"):
                    if noeud.func.attr != "open":
                        coupables.append("%s:%d %s" % (nom, noeud.lineno, noeud.func.attr))
                        continue
                    cible = noeud.args[0] if noeud.args else None
                    cible = cible or next((k.value for k in noeud.keywords
                                           if k.arg == "mode"), None)
                if isinstance(cible, ast.Constant) and isinstance(cible.value, str) \
                        and ("w" in cible.value or "a" in cible.value
                             or "+" in cible.value):
                    coupables.append("%s:%d open(..., %r)" % (nom, noeud.lineno, cible.value))
        check("4. aucun script du skill n'ouvre un fichier en ecriture hors du module",
              coupables == [], "; ".join(coupables))
        arbre = ast.parse(io.open(MODULE, encoding="utf-8").read())
        nus = [n.lineno for n in ast.walk(arbre)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == "open"]
        check("4b. temoin : le module lui-meme n'appelle pas open() -- mkstemp + os.replace",
              nus == [], "open() appele ligne(s) %s" % nus)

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
