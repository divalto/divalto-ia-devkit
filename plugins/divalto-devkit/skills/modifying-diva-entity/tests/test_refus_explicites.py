#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`modify_dhsd_table.py` -- ce qu'il refuse, et ce qu'il dit quand il ne sait pas.

Chaque cas vient d'un defaut constate, et chacun exige un REFUS EXPLICITE la ou le script
produisait un dictionnaire faux, ou rendait une valeur vide, en annoncant un succes :

- **Un champ deja declare avec une autre Nature** (cas 1). Une declaration `[CHAMP]` est
  globale au dictionnaire. `add-field --name BlLg --nature 4,0` sur un `BlLg` declare en
  `8` reservait 4 octets dans la table, gardait `Nature=8` dans la declaration, et rendait
  `success: true` : la table et la declaration ne disaient plus la meme taille
  (`validate_dhsd` : un DICT01 neuf). Le refus doit laisser le fichier INTACT.
- **Une Nature qui donne une taille nulle ou negative** (cas 2). `0,D0`, `-3,2` et `12,-2`
  etaient acceptes (tailles 0, -3 et 12) : le champ ajoute chevauchait ses voisins, et la
  relecture certifiait le tout.
  C'est aussi le seul endroit ou ce skill fait tourner le convertisseur sur une Nature
  `D<m>` : sa copie vendoree n'avait, avant ce cas, aucun temoin dans ce skill.
- **Une taille inconnue rendue `null` en silence** (cas 3, #554). `list-fields` rendait
  `"size": null` (table sans `Taille=`) ou une taille NEGATIVE (positions inversees) avec
  `success: true` et exit 0. Le calcul d'incoherence existait (`annotate_sizes`) : son
  resultat etait jete. Une taille inconnue invalide tout calcul de position en aval.
- **Un etat prealable confondu avec un effet manque** (cas 5). Un `.dhsd` deja en UTF-8
  etait modifie, puis la relecture rendait « le fichier ecrit ne porte pas l'effet
  annonce », exit 3 -- alors que la modification y etait. Le fichier doit etre refuse
  AVANT d'ecrire, intact, avec le renvoi vers la conversion.
- **Une Nature entouree d'espaces** (cas 6) etait ecrite telle quelle, puis declaree en
  ecart par la relecture : exit 3 sur un effet realise.
- **Un champ employe par une autre table** (cas 7), le miroir du cas 1 : `modify-field`
  change la declaration globale et ne recalcule que `--table` ; l'autre table prenait un
  DICT01 neuf, avec `success: true`. Refus, et renvoi vers `modify_field_nature.py`
  (managing-diva-dictionaries), verifie sur deux tables : il les garde coherentes.
- **La structure de `[CHAMPS]`** (cas 8 et 9) : fenetres `TableInsere=`, blocs `[UNION]`
  (membres en position relative), tables sans `[CHAMPS]`. Rendre bloquant le constat de
  disposition (cas 3) a fait echouer `list-fields` sur 598 tables LEGITIMES du standard
  (mesure de l'orchestrateur sur les 27 dictionnaires) : le script ne lisait que les lignes
  `Nom=`. Le cas 8 garde la lecture de ces blocs, avec un temoin de vraie incoherence (8g) ;
  le cas 9, le refus d'ECRIRE dans ces tables -- mesure sur le code d'avant et sur HEAD,
  `add-field` supprimait la ligne `TableInsere=` ou les lignes `[UNION]`, et ecrivait dans
  la table voisine d'une table sans `[CHAMPS]`, avec `success: true`.

Aucun poste Divalto requis : les dictionnaires sont ecrits dans un repertoire temporaire,
en ISO-8859-1 + CRLF comme un vrai `.dhsd`.

Lancer :
    py modifying-diva-entity/tests/test_refus_explicites.py
"""
import ast
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
MODIFIEUR = os.path.join(SCRIPTS, "modify_dhsd_table.py")

# BlLg est DECLARE (Nature=8) mais n'est employe par aucune table : c'est le cas des
# declarations globales partagees. Qte est en `12,D2`, la forme de #554.
DICTIONNAIRE = [
    "[DICTIONNAIRE]",
    "Nom=tst,Dictionnaire de test",
    "[CHAMP]",
    "Version=1,20260101000000,ESSAI               ,20260101000000,ESSAI               ",
    "Nom=BlLg,Ligne de BL,1",
    "Gel=3",
    "Nature=8",
    "Flags=n,1,n,n,n,n,n,n,n",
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
    "[CHAMP]",
    "Version=1,20260101000000,ESSAI               ,20260101000000,ESSAI               ",
    "Nom=Qte,Quantité,1",
    "Gel=3",
    "Nature=12,D2",
    "Flags=n,1,n,n,n,n,n,n,n",
    "[CHAMP]",
    "Version=1,20260101000000,ESSAI               ,20260101000000,ESSAI               ",
    "Nom=Periode,Période (Nature inconnue du convertisseur),1",
    "Gel=3",
    "Nature=DM",
    "Flags=n,1,n,n,n,n,n,n,n",
    "[TABLE]",
    "Nom=TstPoste,Poste de test",
    "Taille=84,84",
    "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3",
    "Nom=Dos,2,2,N,0,0,N,3",
    "Nom=Code,5,2,N,0,0,N,3",
    "Nom=Libelle,15,2,N,0,0,N,3",
    "Nom=Qte,45,2,N,0,0,N,3",
    "Nom=Periode,57,2,N,0,0,N,3",
    "Nom=Filler,65,2,N,0,20,N,3",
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


# Structures de [CHAMPS] mesurees dans le standard (cas 8 et 9) -- fixtures minimales, noms
# inventes, positions coherentes. `TstInseree` est la table qu'une fenetre embarque.
STRUCT_DECL = [
    "[DICTIONNAIRE]", "Nom=tst,Dictionnaire de test",
    "[CHAMP]", "Nom=Code,Code,1", "Gel=3", "Nature=10",
    "[CHAMP]", "Nom=Libelle,Libelle,1", "Gel=3", "Nature=30",
    "[CHAMP]", "Nom=VueA,Vue A de l'union,1", "Gel=3", "Nature=20",
    "[CHAMP]", "Nom=VueB,Vue B de l'union,1", "Gel=3", "Nature=8",
    "[TABLE]", "Nom=TstInseree,Table embarquee", "Taille=30,30", "[CHAMPS]",
    "Nom=Libelle,1,2,N,0,0,N,1", "[/CHAMPS]",
]
# fenetre en tete : octets 1 a 30, puis les champs propres (motif de 598 tables)
FENETRE_TETE = ["[TABLE]", "Nom=TstHote,Hote", "Taille=60,60", "[CHAMPS]",
                "TableInsere=TstInseree,1,30,0,1",
                "Nom=Code,31,2,N,0,0,N,1", "Nom=Filler,41,2,N,0,20,N,1", "[/CHAMPS]"]
# fenetre au milieu : Code 1-10, fenetre 11-40, Libelle 41-70 (motif de 36 tables)
FENETRE_MILIEU = ["[TABLE]", "Nom=TstHote,Hote", "Taille=90,90", "[CHAMPS]",
                  "Nom=Code,1,2,N,0,0,N,1", "TableInsere=TstInseree,11,30,0,1",
                  "Nom=Libelle,41,2,N,0,0,N,1", "Nom=Filler,71,2,N,0,20,N,1", "[/CHAMPS]"]
# union precedee d'un champ : Code 1-10, union 11-30 dont les membres sont en position
# RELATIVE 1 (ils se superposent), puis Filler
UNION_MILIEU = ["[TABLE]", "Nom=TstHote,Hote", "Taille=60,60", "[CHAMPS]",
                "Nom=Code,1,2,N,0,0,N,1", "[UNION]", "TailleUnion=11,20,N,1",
                "Nom=VueA,1,2,N,0,0,N,1", "Nom=VueB,1,2,N,0,0,N,1", "[/UNION]",
                "Nom=Filler,31,2,N,0,30,N,1", "[/CHAMPS]"]
# union en tete : union 1-20, puis Code 21-30
UNION_TETE = ["[TABLE]", "Nom=TstHote,Hote", "Taille=50,50", "[CHAMPS]",
              "[UNION]", "TailleUnion=1,20,N,1",
              "Nom=VueA,1,2,N,0,0,N,1", "Nom=VueB,1,2,N,0,0,N,1", "[/UNION]",
              "Nom=Code,21,2,N,0,0,N,1", "Nom=Filler,31,2,N,0,20,N,1", "[/CHAMPS]"]
# table SANS [CHAMPS], immediatement suivie d'une table qui en a un
SANS_CHAMPS = ["[TABLE]", "Nom=TstHote,Hote sans champs", "Taille=200,200",
               "[TABLE]", "Nom=TstVoisine,Voisine", "Taille=60,60", "[CHAMPS]",
               "Nom=Code,1,2,N,0,0,N,1", "Nom=Filler,11,2,N,0,50,N,1", "[/CHAMPS]"]
# temoin d'une VRAIE incoherence : la fenetre finit en 30, le champ suivant commence en 35
FENETRE_NON_CONTIGUE = ["[TABLE]", "Nom=TstHote,Hote", "Taille=64,64", "[CHAMPS]",
                        "TableInsere=TstInseree,1,30,0,1",
                        "Nom=Code,35,2,N,0,0,N,1", "Nom=Filler,45,2,N,0,20,N,1", "[/CHAMPS]"]


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="dhsd_refus_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def dictionnaire(nom, lignes=None, octets=None):
        """Un .dhsd neuf par cas : un nom partage ferait passer un cas grace au voisin."""
        chemin = os.path.join(tmp, nom)
        with open(chemin, "wb") as f:
            f.write(octets if octets is not None else
                    "\r\n".join(lignes or DICTIONNAIRE).encode("iso-8859-1"))
        return chemin

    def empreinte(p):
        return hashlib.sha256(io.open(p, "rb").read()).hexdigest()

    def lancer(*args):
        r = subprocess.run([sys.executable, MODIFIEUR] + list(args), capture_output=True)
        sortie = r.stdout.decode("utf-8", "replace")
        try:
            js = json.loads(sortie[sortie.index("{"):]) if "{" in sortie else None
        except Exception:
            js = None
        return r.returncode, js, r.stderr.decode("utf-8", "replace")

    def ajout(dhsd, nom, nature, *extra):
        return ("--action", "add-field", "--dhsd", dhsd, "--table", "TstPoste",
                "--name", nom, "--nature", nature, "--after", "Code") + extra

    def lignes_table(p):
        t = io.open(p, "rb").read().decode("iso-8859-1")
        t = t[t.index("[TABLE]"):]
        return [l for l in t.split("\r\n") if l.startswith("Nom=") and l.count(",") >= 7]

    try:
        # --- 1. champ deja declare avec une AUTRE Nature : refus, fichier intact -------
        d1 = dictionnaire("m_deja_declare.dhsd")
        avant = empreinte(d1)
        code, js, err = lancer(*ajout(d1, "BlLg", "4,0"))
        check("1. add-field sur un champ deja declare avec une autre Nature est refuse (exit 1)",
              code == 1 and not (js or {}).get("success"),
              "code=%s success=%s" % (code, (js or {}).get("success")))
        check("1b. le refus nomme les deux Natures (la declaree, la demandee)",
              "Nature=8" in err and "4,0" in err, err[:240])
        check("1c. et le fichier est INTACT (ni table ni declaration touchees, pas de .bak)",
              empreinte(d1) == avant and not os.path.exists(d1 + ".devkit.bak"),
              "empreinte changee" if empreinte(d1) != avant else ".bak cree")
        # Temoins : la MEME Nature passe -- y compris ecrite autrement (casse).
        d1d = dictionnaire("m_meme_nature.dhsd")
        code, js, err = lancer(*ajout(d1d, "BlLg", "8"))
        v = (js or {}).get("verification") or {}
        check("1d. temoin : la Nature declaree passe, sans recreer la declaration",
              code == 0 and js.get("success") is True and js.get("champ_created") is False,
              "code=%s %s" % (code, err[:200]))
        check("1e. temoin : la relecture confronte la Nature et la place reservee",
              v.get("nature_relue") == "8" and v.get("taille_reservee") == 8, str(v)[:240])
        d1f = dictionnaire("m_meme_nature_casse.dhsd",
                           [l.replace("Nature=8", "Nature=12,D2") for l in DICTIONNAIRE])
        code, js, err = lancer(*ajout(d1f, "BlLg", "12,d2"))
        check("1f. temoin : `12,d2` demande sur une declaration `12,D2` est la meme Nature",
              code == 0 and js.get("success") is True, "code=%s %s" % (code, err[:200]))

        # Une Nature de MEME TAILLE mais differente (`8,0` sur un `8` declare) doit aussi
        # etre refusee : un refus qui comparerait les tailles laisserait passer celle-ci,
        # et la table porterait alors une Nature que sa declaration contredit.
        d1g = dictionnaire("m_meme_taille_autre_nature.dhsd")
        avant = empreinte(d1g)
        code, js, err = lancer(*ajout(d1g, "BlLg", "8,0"))
        check("1g. meme TAILLE mais autre Nature (`8,0` sur `8`) : refuse, fichier intact",
              code == 1 and empreinte(d1g) == avant and "Nature=8" in err,
              "code=%s err=%s" % (code, err[:200]))

        # --- 2. une Nature qui donne une taille nulle ou negative : refus ---------------
        for nature in ("-3,D2", "0,D2", "12,D10", "12,D²"):
            d2 = dictionnaire("m_nature_%d.dhsd" % abs(hash(nature)))
            avant = empreinte(d2)
            code, js, err = lancer(*ajout(d2, "Couleur", nature))
            check("2. add-field --nature %s est refuse proprement (exit 1), fichier intact"
                  % nature,
                  code == 1 and "Nature invalide" in err and empreinte(d2) == avant,
                  "code=%s err=%s table=%s" % (code, err.strip()[-120:], lignes_table(d2)[3:5]))
        # Temoins en sens inverse : la forme de #554 passe, en ajout comme en modification.
        d2b = dictionnaire("m_12D2_ajout.dhsd")
        code, js, err = lancer(*ajout(d2b, "Remise", "12,D2"))
        check("2b. temoin : add-field --nature 12,D2 passe et reserve 12 octets",
              code == 0 and js.get("size") == 12
              and (js.get("verification") or {}).get("taille_reservee") == 12,
              "code=%s %s" % (code, err[:200]))
        d2c = dictionnaire("m_12D2_modif.dhsd")
        code, js, err = lancer("--action", "modify-field", "--dhsd", d2c, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "12,D2")
        check("2c. temoin : modify-field --new-nature 12,D2 passe (30 -> 12 octets)",
              code == 0 and js.get("new_size") == 12 and js.get("old_size") == 30,
              "code=%s old=%s new=%s %s" % (code, (js or {}).get("old_size"),
                                            (js or {}).get("new_size"), err[:160]))

        # --- 3. list-fields : une taille inconnue ECHOUE explicitement (#554) -----------
        sans_taille = [l for l in DICTIONNAIRE
                       if not l.startswith("Taille=") and not l.startswith("Nom=Filler")]
        d3 = dictionnaire("m_sans_taille.dhsd", sans_taille)
        code, js, err = lancer("--action", "list-fields", "--dhsd", d3, "--table", "TstPoste")
        inc = (js or {}).get("incoherences") or []
        check("3. list-fields sur une table sans Taille= echoue (exit 1, success: false)",
              code == 1 and js is not None and js.get("success") is False,
              "code=%s success=%s" % (code, (js or {}).get("success")))
        check("3b. et le constat nomme le champ dont la taille est inconnue",
              any("Periode" in i for i in inc) and "Periode" in err, "incoherences=%s" % inc)
        inv = [l.replace("Nom=Code,5,", "Nom=Code,20,") for l in DICTIONNAIRE]
        d3c = dictionnaire("m_positions_inversees.dhsd", inv)
        code, js, err = lancer("--action", "list-fields", "--dhsd", d3c, "--table", "TstPoste")
        inc = (js or {}).get("incoherences") or []
        check("3c. positions inversees : list-fields echoue, le constat d'incoherence arrive",
              code == 1 and js is not None and js.get("success") is False
              and any("Code" in i and "negative" in i for i in inc),
              "code=%s incoherences=%s" % (code, inc))
        # Le U-field d'une table SANS `Taille=` : sa place ne se deduit pas. La rendre 0 en
        # silence ferait croire a un champ vide plutot qu'a une mesure impossible.
        sans_taille_u = [l for l in DICTIONNAIRE if not l.startswith("Taille=")]
        sans_taille_u = [l for l in sans_taille_u if not l.startswith("Nom=Filler")]
        sans_taille_u.insert(sans_taille_u.index("[/CHAMPS]"), "Nom=UTstPoste,65,2,N,0,0,N,3")
        sans_taille_u.insert(sans_taille_u.index("[TABLE]"),
                             "[CHAMP]\r\nNom=UTstPoste,Zone utilisateur,1\r\nGel=3\r\nNature=10")
        d3e = dictionnaire("m_ufield_sans_taille.dhsd", sans_taille_u)
        code, js, err = lancer("--action", "list-fields", "--dhsd", d3e, "--table", "TstPoste")
        tailles = {f["name"]: f["size"] for f in (js or {}).get("fields", [])}
        check("3e. U-field d'une table sans Taille= : taille inconnue, pas 0 -- et echec",
              code == 1 and tailles.get("UTstPoste") is None
              and any("UTstPoste" in i for i in (js or {}).get("incoherences", [])),
              "code=%s tailles=%s inc=%s" % (code, tailles, (js or {}).get("incoherences")))
        # Le 1er element hors position 1 : c'est LA regle qui avait fait echouer 598 tables
        # legitimes du standard. Elle doit rester, et rester gardee.
        decale = [l.replace("Nom=Ce1,1,", "Nom=Ce1,5,") for l in DICTIONNAIRE]
        d3f = dictionnaire("m_premier_hors_position_1.dhsd", decale)
        code, js, err = lancer("--action", "list-fields", "--dhsd", d3f, "--table", "TstPoste")
        check("3f. 1er element hors position 1 : list-fields echoue et le dit",
              code == 1 and any("position 5" in i and "attendu 1" in i
                                for i in (js or {}).get("incoherences", [])),
              "code=%s inc=%s" % (code, (js or {}).get("incoherences")))
        d3d = dictionnaire("m_coherente.dhsd")
        code, js, err = lancer("--action", "list-fields", "--dhsd", d3d, "--table", "TstPoste")
        tailles = [f.get("size") for f in (js or {}).get("fields", [])]
        check("3d. temoin : table coherente -> exit 0, aucune incoherence, toutes les tailles",
              code == 0 and js.get("success") is True and js.get("incoherences") == []
              and tailles and all(isinstance(t, int) for t in tailles),
              "code=%s tailles=%s" % (code, tailles))

        # --- 4. modify-field : old_size ne vaut jamais null quand la table le mesure ----
        # `Periode` a une Nature que le convertisseur ne connait pas (`DM`), mais la
        # disposition de la table dit sa taille (8). old_size se lisait sur la Nature.
        d4 = dictionnaire("m_old_size.dhsd")
        code, js, err = lancer("--action", "modify-field", "--dhsd", d4, "--table",
                               "TstPoste", "--name", "Periode", "--new-nature", "8")
        check("4. modify-field rend old_size mesure sur la table, pas null",
              code == 0 and js.get("old_size") == 8,
              "code=%s old_size=%s %s" % (code, (js or {}).get("old_size"), err[:160]))

        # Un U-field qui commence AU-DELA de la fin de l'enregistrement : la table est
        # fausse, et cela passait en silence -- alors que la meme mesure sur un champ
        # ordinaire est une incoherence (cas 3c).
        u_hors = [l.replace("Nom=Filler,65,2,N,0,20,N,3",
                            "Nom=Filler,65,2,N,0,20,N,3\r\nNom=UTstPoste,95,2,N,0,0,N,3")
                  for l in DICTIONNAIRE]
        u_hors.insert(u_hors.index("[TABLE]"),
                      "[CHAMP]\r\nNom=UTstPoste,Zone utilisateur,1\r\nGel=3\r\nNature=10")
        d4b = dictionnaire("m_ufield_negatif.dhsd", u_hors)
        code, js, err = lancer("--action", "list-fields", "--dhsd", d4b, "--table", "TstPoste")
        check("4b. U-field commencant au-dela de Taille= : incoherence, pas un silence",
              code == 1 and any("UTstPoste" in i and "au-dela" in i
                                for i in (js or {}).get("incoherences", [])),
              "code=%s inc=%s" % (code, (js or {}).get("incoherences")))
        # `old_size` du DERNIER champ : l'ecart jusqu'a `Taille=` inclut la place libre de
        # fin d'enregistrement, il ne mesure donc pas le champ (c'est ce que dit
        # nature-types.md). Il doit valoir la Nature, pas l'ecart.
        dernier = [l for l in DICTIONNAIRE if not l.startswith("Nom=Filler")]
        dernier = [l.replace("Taille=64,64", "Taille=100,100") for l in dernier]
        d4c = dictionnaire("m_old_size_dernier.dhsd", dernier)
        code, js, err = lancer("--action", "modify-field", "--dhsd", d4c, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "40")
        check("4c. old_size du dernier champ vaut sa Nature (30), pas la place libre de fin",
              code == 0 and (js or {}).get("old_size") == 30,
              "code=%s old_size=%s" % (code, (js or {}).get("old_size")))

        # --- 5. etat prealable : un .dhsd deja en UTF-8 est refuse AVANT d'ecrire -------
        d5 = dictionnaire("m_deja_utf8.dhsd",
                          octets="\r\n".join(DICTIONNAIRE).encode("utf-8"))
        avant = empreinte(d5)
        code, js, err = lancer(*ajout(d5, "Couleur", "8"))
        check("5. un .dhsd deja en UTF-8 est refuse (exit 1), fichier intact",
              code == 1 and empreinte(d5) == avant and not os.path.exists(d5 + ".devkit.bak"),
              "code=%s err=%s" % (code, err[:200]))
        check("5b. le refus dit l'etat mesure et renvoie a la conversion",
              "UTF-8" in err and "writing-diva-files" in err, err[:240])
        # Un fichier MIXTE : une sequence UTF-8 a cote d'un octet Latin-1 isole. Il ne se
        # decode pas en entier en UTF-8 : c'est la forme que le premier detecteur laissait
        # passer. `é` en UTF-8 (C3 A9) dans une description, `é` en Latin-1 (E9) ailleurs.
        mixte = "\r\n".join(DICTIONNAIRE).encode("iso-8859-1").replace(
            "Quantité".encode("iso-8859-1"), "Quantité".encode("utf-8"))
        d5c = dictionnaire("m_mixte.dhsd", octets=mixte)
        avant = empreinte(d5c)
        code, js, err = lancer(*ajout(d5c, "Couleur", "8"))
        check("5c. un .dhsd MIXTE (sequence UTF-8 + octet Latin-1) est refuse, intact",
              code == 1 and empreinte(d5c) == avant and "UTF-8" in err,
              "code=%s err=%s" % (code, err[:200]))
        check("5c bis. le remede est la reparation de writing-diva-files (convert_file.py)",
              "convert_file.py" in err and "--apercu" in err and "U+FFFD" in err, err[:300])
        cr_seul = "\r\n".join(DICTIONNAIRE).encode("iso-8859-1").replace(
            b"Gel=3\r\nNature=30", b"Gel=3\rNature=30")
        d5d = dictionnaire("m_cr_seul.dhsd", octets=cr_seul)
        avant = empreinte(d5d)
        code, js, err = lancer(*ajout(d5d, "Couleur", "8"))
        check("5d. un .dhsd portant un CR isole (que l'ecriture ne corrige pas) est refuse",
              code == 1 and empreinte(d5d) == avant and "CR" in err,
              "code=%s err=%s" % (code, err[:200]))
        check("5d bis. le remede ne dit plus que les outils d'encodage ne le voient pas",
              "convert_file.py" in err and "ne le voient pas" not in err, err[:300])
        d5e = dictionnaire("m_latin1_accents.dhsd")
        code, js, err = lancer(*ajout(d5e, "Couleur", "8"))
        check("5e. temoin : un vrai ISO-8859-1 accentue passe",
              code == 0 and js.get("success") is True, "code=%s %s" % (code, err[:200]))
        # Le pre-controle vaut pour les TROIS actions ecrivantes, et AUSSI en --dry-run :
        # une simulation qui annoncerait un succes sur un fichier que le vrai passage
        # refuserait serait un faux vert. Chaque action a son propre .dhsd : un nom partage
        # ferait passer un cas grace au fichier du voisin.
        for action, extra, champ in (("modify-field", ("--new-nature", "40"), "Libelle"),
                                     ("remove-field", (), "Libelle"),
                                     ("add-field", ("--nature", "8", "--after", "Code"),
                                      "Couleur")):
            for suffixe, options in (("", ()), (" --dry-run", ("--dry-run",))):
                d5f = dictionnaire("m_utf8_%s%s.dhsd" % (action, suffixe.strip(" -")),
                                   octets="\r\n".join(DICTIONNAIRE).encode("utf-8"))
                avant = empreinte(d5f)
                code, js, err = lancer("--action", action, "--dhsd", d5f, "--table",
                                       "TstPoste", "--name", champ, *(extra + options))
                check("5f. %s%s sur un .dhsd deja UTF-8 : refus (exit 1), fichier intact"
                      % (action, suffixe),
                      code == 1 and empreinte(d5f) == avant and "UTF-8" in err,
                      "code=%s err=%s" % (code, err[:160]))

        # --- 6. une Nature entouree d'espaces est lue sans ses espaces ------------------
        d6 = dictionnaire("m_espaces.dhsd")
        code, js, err = lancer(*ajout(d6, "Couleur", " 4,0 "))
        texte = io.open(d6, "rb").read().decode("iso-8859-1")
        check("6. --nature ' 4,0 ' : exit 0, et la declaration ecrite est `Nature=4,0`",
              code == 0 and "Nature=4,0\r\n" in texte and "Nature= 4,0" not in texte,
              "code=%s err=%s" % (code, err[:200]))
        d6b = dictionnaire("m_espaces_modif.dhsd")
        code, js, err = lancer("--action", "modify-field", "--dhsd", d6b, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", " 12 ")
        check("6b. --new-nature ' 12 ' : exit 0, success",
              code == 0 and (js or {}).get("success") is True,
              "code=%s err=%s" % (code, err[:200]))

        # --- 7. modify-field sur un champ employe par une AUTRE table : refus ----------
        # Le miroir du cas 1. La Nature se change dans la declaration, qui est globale ;
        # le script ne recalculait que --table. Mesure : la seconde table prenait un DICT01
        # neuf, et le rapport rendait success: true.
        deux_tables = DICTIONNAIRE + [
            "[TABLE]",
            "Nom=TstAutre,Autre table employant Libelle",
            "Taille=54,54",
            "[CHAMPS]",
            "Nom=Ce1,1,2,N,0,0,N,3",
            "Nom=Dos,2,2,N,0,0,N,3",
            "Nom=Code,5,2,N,0,0,N,3",
            "Nom=Libelle,15,2,N,0,0,N,3",
            "Nom=Filler,45,2,N,0,10,N,3",
            "[/CHAMPS]",
        ]
        d7 = dictionnaire("m_deux_tables.dhsd", deux_tables)
        avant = empreinte(d7)
        code, js, err = lancer("--action", "modify-field", "--dhsd", d7, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "40")
        check("7. modify-field qui ne TIENT PAS dans une autre table est refuse, intact",
              code == 1 and empreinte(d7) == avant and not os.path.exists(d7 + ".devkit.bak"),
              "code=%s err=%s" % (code, err[:200]))
        check("7b. le refus nomme l'autre table, la place reservee, et renvoie a "
              "modify_field_nature.py",
              "TstAutre" in err and "30 octets reserves" in err
              and "modify_field_nature.py" in err, err[:280])
        # La table qui emploie le champ est AVANT la table ciblee : une recherche qui ne
        # regarderait que la suite du fichier ne la verrait pas (mutation qui survivait).
        avant_table = (DICTIONNAIRE[:20] + [
            "[TABLE]", "Nom=TstPremiere,Table placee AVANT la cible",
            "Taille=54,54", "[CHAMPS]",
            "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=Code,5,2,N,0,0,N,3",
            "Nom=Libelle,15,2,N,0,0,N,3", "Nom=Filler,45,2,N,0,10,N,3", "[/CHAMPS]",
        ] + DICTIONNAIRE[20:])
        d7c = dictionnaire("m_table_avant.dhsd", avant_table)
        avant = empreinte(d7c)
        code, js, err = lancer("--action", "modify-field", "--dhsd", d7c, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "40")
        check("7c. une table employant le champ AVANT la cible est vue aussi",
              code == 1 and "TstPremiere" in err and empreinte(d7c) == avant,
              "code=%s err=%s" % (code, err[:220]))
        # TEMOIN : a taille EGALE, rien ne bouge nulle part -- le changement est legitime et
        # doit passer. Le refuser etait une regression (HEAD le faisait correctement) : le
        # motif « les autres deviendraient incoherentes » y etait faux.
        # La 2e forme porte des espaces : le script les retire, et la Nature ECRITE doit
        # rester comparable a la place reservee (sinon le refus se declencherait a tort).
        for ancienne, nouvelle in (("30", "30,0"), ("30", " 30,2 ")):
            d7d = dictionnaire("m_taille_egale_%s.dhsd" % nouvelle.strip().replace(",", "_"),
                               deux_tables)
            avant = empreinte(d7d)
            code, js, err = lancer("--action", "modify-field", "--dhsd", d7d, "--table",
                                   "TstPoste", "--name", "Libelle", "--new-nature", nouvelle)
            texte = io.open(d7d, "rb").read().decode("iso-8859-1")
            check("7d. temoin : Nature %r -> %r (taille egale) passe sur un champ partage"
                  % (ancienne, nouvelle),
                  code == 0 and js and js.get("success") is True
                  and empreinte(d7d) != avant
                  and "Nature=%s" % nouvelle.strip() in texte,
                  "code=%s err=%s" % (code, err[:200]))

        # RETRECIR aussi rend l'autre table incoherente : ses positions ne bougent pas.
        d7e = dictionnaire("m_retrecir_partage.dhsd", deux_tables)
        avant = empreinte(d7e)
        code, js, err = lancer("--action", "modify-field", "--dhsd", d7e, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "20")
        check("7e. retrecir un champ partage est refuse aussi, fichier intact",
              code == 1 and empreinte(d7e) == avant and "30 octets reserves" in err,
              "code=%s err=%s" % (code, err[:220]))
        # En DERNIER champ de l'autre table, rien ne le suit : sa place va jusqu'a `Taille=`
        # (ici 54 - 15 + 1 = 40 octets). A taille egale, le changement passe ; au-dela de la
        # fin de l'enregistrement, il est refuse.
        fin_de_table = DICTIONNAIRE + [
            "[TABLE]", "Nom=TstFin,Table ou Libelle est le DERNIER champ", "Taille=54,54",
            "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3",
            "Nom=Code,5,2,N,0,0,N,3", "Nom=Libelle,15,2,N,0,0,N,3", "[/CHAMPS]"]
        d7f = dictionnaire("m_dernier_champ.dhsd", fin_de_table)
        code, js, err = lancer("--action", "modify-field", "--dhsd", d7f, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "30,0")
        check("7f. dernier champ d'une autre table : a taille egale, le changement passe",
              code == 0 and js and js.get("success") is True, "code=%s err=%s" % (code, err[:220]))
        d7g = dictionnaire("m_dernier_champ_trop.dhsd", fin_de_table)
        avant = empreinte(d7g)
        code, js, err = lancer("--action", "modify-field", "--dhsd", d7g, "--table",
                               "TstPoste", "--name", "Libelle", "--new-nature", "41")
        check("7g. dernier champ d'une autre table : au-dela de la fin de l'enregistrement, refus",
              code == 1 and empreinte(d7g) == avant and "TstFin" in err
              and "40 octets jusqu'a la fin de l'enregistrement" in err,
              "code=%s err=%s" % (code, err[:220]))

        # --after qui ne designe aucun champ : ressource introuvable, code 2 (SKILL.md).
        d7h = dictionnaire("m_after_absent.dhsd", DICTIONNAIRE)
        avant = empreinte(d7h)
        code, js, err = lancer("--action", "add-field", "--dhsd", d7h, "--table", "TstPoste",
                               "--name", "BlLg", "--nature", "8", "--after", "Inexistant")
        check("7h. --after introuvable : exit 2, fichier intact",
              code == 2 and empreinte(d7h) == avant, "code=%s err=%s" % (code, err[:200]))

        # Le contournement du retour : prendre les octets sur le Filler plutot que decaler les
        # positions. Ajoute juste avant le Filler, le champ en prend le debut : aucune autre
        # position ne bouge, le Filler retrecit, Taille= ne change pas.
        # les memes declarations [CHAMP], une table ou le Filler suit directement Libelle
        avant_filler = DICTIONNAIRE[:DICTIONNAIRE.index("[TABLE]")] + [
            "[TABLE]", "Nom=TstPoste,Poste de test", "Taille=64,64", "[CHAMPS]",
            "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=Code,5,2,N,0,0,N,3",
            "Nom=Libelle,15,2,N,0,0,N,3", "Nom=Filler,45,2,N,0,20,N,3", "[/CHAMPS]"]
        d7i = dictionnaire("m_avant_filler.dhsd", avant_filler)
        code, js, err = lancer("--action", "add-field", "--dhsd", d7i, "--table", "TstPoste",
                               "--name", "BlLg", "--nature", "8", "--after", "Libelle")
        texte = io.open(d7i, "rb").read().decode("iso-8859-1")
        attendu = ["Nom=Code,5,", "Nom=Libelle,15,", "Nom=BlLg,45,", "Nom=Filler,53,2,N,0,12,"]
        page = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        check("7i. un ajout juste avant le Filler ne decale aucun champ, et la page le dit",
              code == 0 and all(a in texte for a in attendu) and "Taille=64,64" in texte
              and "ajouter juste avant le `Filler`" in " ".join(page.split()),
              "code=%s err=%s" % (code, err[:200]))

        # --- 8. list-fields lit la STRUCTURE de [CHAMPS], pas seulement les Nom= ---------
        # Mesure sur les 27 dictionnaires du standard X.13 : 635 fenetres `TableInsere=`
        # (dont 598 tables qui commencent par une fenetre en position 1), 10 blocs [UNION]
        # (membres en position RELATIVE a l'union), 3 tables sans zone [CHAMPS]. Le script
        # ne lisait que les lignes Nom= : list-fields echouait sur 598 tables legitimes
        # (« 1er champ en position 1501 »), rendait des tailles fausses sans rien dire, et
        # prenait le [CHAMPS] de la table VOISINE pour une table qui n'en a pas.
        def structure(nom, table):
            return dictionnaire(nom, STRUCT_DECL + table)

        s1 = structure("s_fenetre_tete.dhsd", FENETRE_TETE)
        code, js, err = lancer("--action", "list-fields", "--dhsd", s1, "--table", "TstHote")
        check("8. fenetre TableInsere en tete : list-fields passe, et la fenetre est dite",
              code == 0 and js.get("success") is True and js.get("incoherences") == []
              and js.get("tables_inserees") == [{"table": "TstInseree", "position": 1,
                                                 "longueur": 30}],
              "code=%s js=%s err=%s" % (code, str(js)[:200], err[:160]))
        s2 = structure("s_fenetre_milieu.dhsd", FENETRE_MILIEU)
        code, js, err = lancer("--action", "list-fields", "--dhsd", s2, "--table", "TstHote")
        tailles = {f["name"]: f["size"] for f in (js or {}).get("fields", [])}
        check("8b. fenetre au milieu : le champ qui la precede s'arrete a elle (10, pas 40)",
              code == 0 and tailles.get("Code") == 10 and tailles.get("Libelle") == 30,
              "code=%s tailles=%s" % (code, tailles))
        s3 = structure("s_union_milieu.dhsd", UNION_MILIEU)
        code, js, err = lancer("--action", "list-fields", "--dhsd", s3, "--table", "TstHote")
        tailles = {f["name"]: f["size"] for f in (js or {}).get("fields", [])}
        u = ((js or {}).get("unions") or [{}])[0]
        membres = {m["name"]: (m["position"], m["size"]) for m in u.get("membres", [])}
        check("8c. [UNION] precedee d'un champ : list-fields passe, les tailles sont justes",
              code == 0 and js.get("success") is True and tailles == {"Code": 10, "Filler": 30},
              "code=%s tailles=%s err=%s" % (code, tailles, err[:160]))
        check("8d. l'union est dite, membres en position ABSOLUE et hors de `fields`",
              u.get("position") == 11 and u.get("longueur") == 20
              and membres == {"VueA": (11, 20), "VueB": (11, 8)}, "union=%s" % u)
        s4 = structure("s_union_tete.dhsd", UNION_TETE)
        code, js, err = lancer("--action", "list-fields", "--dhsd", s4, "--table", "TstHote")
        tailles = {f["name"]: (f["position"], f["size"]) for f in (js or {}).get("fields", [])}
        check("8e. [UNION] en tete : list-fields passe, Code en 21 sur 10 octets",
              code == 0 and tailles == {"Code": (21, 10), "Filler": (31, 20)},
              "code=%s tailles=%s" % (code, tailles))
        s5 = structure("s_sans_champs.dhsd", SANS_CHAMPS)
        code, js, err = lancer("--action", "list-fields", "--dhsd", s5, "--table", "TstHote")
        code2, js2, _ = lancer("--action", "list-fields", "--dhsd", s5, "--table", "TstVoisine")
        check("8f. table sans [CHAMPS] : aucun champ, et pas ceux de la table voisine",
              code == 0 and js.get("fields") == [] and js.get("sans_champs") is True
              and code2 == 0 and [f["name"] for f in js2.get("fields", [])] == ["Code", "Filler"],
              "code=%s js=%s" % (code, str(js)[:200]))
        s6 = structure("s_fenetre_non_contigue.dhsd", FENETRE_NON_CONTIGUE)
        code, js, err = lancer("--action", "list-fields", "--dhsd", s6, "--table", "TstHote")
        check("8g. temoin : une fenetre qui n'est PAS suivie a position + longueur est une "
              "vraie incoherence, et list-fields echoue",
              code == 1 and any("TableInsere" in i and "35" in i
                                for i in (js or {}).get("incoherences", [])),
              "code=%s incoherences=%s" % (code, (js or {}).get("incoherences")))
        # Les quatre incoherences de BLOC, chacune isolee : un controle qui ne regarderait
        # que la transition bloc -> champ, ou qui accepterait une union sans sa taille,
        # laisserait passer une disposition fausse en rendant exit 0.
        BLOCS_FAUX = {
            "deux fenetres non jointives (bloc -> bloc)": (
                ["[TABLE]", "Nom=TstHote,Hote", "Taille=90,90", "[CHAMPS]",
                 "TableInsere=TstInseree,1,30,0,1", "TableInsere=TstInseree,35,30,0,1",
                 "Nom=Code,65,2,N,0,0,N,1", "Nom=Filler,75,2,N,0,16,N,1", "[/CHAMPS]"],
                "35"),
            "fenetre finale au-dela de Taille=": (
                ["[TABLE]", "Nom=TstHote,Hote", "Taille=30,30", "[CHAMPS]",
                 "Nom=Code,1,2,N,0,0,N,1", "TableInsere=TstInseree,11,30,0,1", "[/CHAMPS]"],
                "Taille"),
            "union sans TailleUnion": (
                ["[TABLE]", "Nom=TstHote,Hote", "Taille=50,50", "[CHAMPS]",
                 "[UNION]", "Nom=VueA,1,2,N,0,0,N,1", "Nom=VueB,1,2,N,0,0,N,1", "[/UNION]",
                 "Nom=Code,21,2,N,0,0,N,1", "Nom=Filler,31,2,N,0,20,N,1", "[/CHAMPS]"],
                "TailleUnion"),
            "union imbriquee dans une autre": (
                ["[TABLE]", "Nom=TstHote,Hote", "Taille=50,50", "[CHAMPS]",
                 "Nom=Code,1,2,N,0,0,N,1", "[UNION]", "TailleUnion=11,20,N,1",
                 "[UNION]", "TailleUnion=11,10,N,1", "Nom=VueA,1,2,N,0,0,N,1", "[/UNION]",
                 "[/UNION]", "Nom=Filler,31,2,N,0,20,N,1", "[/CHAMPS]"],
                "imbriquee"),
            "union jamais fermee": (
                ["[TABLE]", "Nom=TstHote,Hote", "Taille=50,50", "[CHAMPS]",
                 "Nom=Code,1,2,N,0,0,N,1", "[UNION]", "TailleUnion=11,20,N,1",
                 "Nom=VueA,1,2,N,0,0,N,1", "Nom=Filler,31,2,N,0,20,N,1", "[/CHAMPS]"],
                "ferme"),
        }
        for libelle, (bloc, mot) in BLOCS_FAUX.items():
            sb = structure("s_bloc_%d.dhsd" % len(libelle), bloc)
            code, js, err = lancer("--action", "list-fields", "--dhsd", sb,
                                   "--table", "TstHote")
            inc = (js or {}).get("incoherences", [])
            check("8h. %s : list-fields echoue et nomme le probleme" % libelle,
                  code == 1 and any(mot in i for i in inc),
                  "code=%s incoherences=%s" % (code, inc))

        # --- 9. les actions qui ECRIVENT refusent ces structures, fichier intact ------------
        # Mesure sur le code d'avant : add-field reecrivait [CHAMPS] a partir des seules
        # lignes Nom= -- il SUPPRIMAIT la ligne TableInsere= ou les lignes [UNION], et, sur
        # une table sans [CHAMPS], ecrivait dans la table voisine. Toujours avec success: true.
        for nom_cas, fixture, action, extra, mot in (
                ("fenetre_milieu", FENETRE_MILIEU, "add-field", ("--nature", "4"), "TableInsere"),
                ("fenetre_tete", FENETRE_TETE, "add-field", ("--nature", "4"), "TableInsere"),
                ("union_tete", UNION_TETE, "add-field", ("--nature", "4"), "[UNION]"),
                ("union_milieu", UNION_MILIEU, "remove-field", (), "[UNION]"),
                ("fenetre_milieu_modif", FENETRE_MILIEU, "modify-field", ("--new-nature", "20"),
                 "TableInsere"),
                ("sans_champs", SANS_CHAMPS, "add-field", ("--nature", "4"), "[CHAMPS]")):
            p9 = structure("s9_%s.dhsd" % nom_cas, fixture)
            avant = empreinte(p9)
            # Code n'est employe que par TstHote. Le refus de structure passe de toute facon
            # AVANT celui du partage (verifie dans `action_modify_field`), mais viser un
            # champ non partage garde le cas lisible : une seule raison possible de refus.
            champ = {"add-field": "Ajout", "remove-field": "Code",
                     "modify-field": "Code"}[action]
            code, js, err = lancer("--action", action, "--dhsd", p9, "--table", "TstHote",
                                   "--name", champ, *extra)
            check("9. %s sur %s : refus explicite (exit 1), fichier intact" % (action, nom_cas),
                  code == 1 and empreinte(p9) == avant and not os.path.exists(p9 + ".devkit.bak")
                  and mot in err,
                  "code=%s intact=%s err=%s" % (code, empreinte(p9) == avant, err[:200]))

        # --- 9b. ecrire dans une table EMBARQUEE par une autre : refus ------------------
        # Le sens inverse du cas 9 : la table visee n'a rien de special, c'est une AUTRE qui
        # la fige dans une fenetre de N octets. Mesure : `add-field` sur une table embarquee
        # sans Filler portait sa `Taille=` de 30 a 34, la fenetre de l'hote restant a 30 --
        # hote faux en silence, avec `success: true`. 331 tables embarquees dans le standard.
        embarquee = STRUCT_DECL + FENETRE_TETE
        for action, extra, champ in (("add-field", ("--nature", "4"), "Ajout"),
                                     ("modify-field", ("--new-nature", "40"), "Libelle"),
                                     ("remove-field", (), "Libelle")):
            d9b = dictionnaire("m_embarquee_%s.dhsd" % action, embarquee)
            avant = empreinte(d9b)
            code, js, err = lancer("--action", action, "--dhsd", d9b, "--table",
                                   "TstInseree", "--name", champ, *extra)
            check("9b. %s dans une table embarquee : refus, fichier intact" % action,
                  code == 1 and empreinte(d9b) == avant
                  and not os.path.exists(d9b + ".devkit.bak"),
                  "code=%s err=%s" % (code, err[:200]))
        d9c = dictionnaire("m_embarquee_msg.dhsd", embarquee)
        code, js, err = lancer("--action", "add-field", "--dhsd", d9c, "--table",
                               "TstInseree", "--name", "Ajout", "--nature", "4")
        check("9c. le refus nomme l'HOTE et la longueur de sa fenetre",
              "TstHote" in err and "30 octets" in err and "TableInsere" in err, err[:240])
        # Temoin : la meme table, quand personne ne l'embarque, reste modifiable.
        d9d = dictionnaire("m_non_embarquee.dhsd", STRUCT_DECL)
        avant = empreinte(d9d)
        code, js, err = lancer("--action", "add-field", "--dhsd", d9d, "--table",
                               "TstInseree", "--name", "Ajout", "--nature", "4")
        check("9d. temoin : la meme table, non embarquee, reste modifiable",
              code == 0 and empreinte(d9d) != avant, "code=%s err=%s" % (code, err[:200]))

        # --- 10. un caractere impossible a encoder ne vide PAS le dictionnaire ----------
        # `write_dhsd` ouvrait le fichier en "wb" AVANT d'encoder : `open(w)` tronque a 0
        # octet des l'ouverture, donc un caractere hors ISO-8859-1 dans --name ou --nature
        # detruisait le .dhsd, avec pour seul message « Erreur interne ». Mesure du
        # 2026-09-29, avant correctif : 687 octets -> 0. Avec --no-backup, perte totale.
        for libelle, option, valeur in (
                ("--name a ligature", "--name", "Cœur"),
                ("--nature en chiffres arabes", "--nature", "٢٠"),
                ("--nature a espace fine", "--nature", "2 0")):
            d10 = dictionnaire("m_encodage_%s.dhsd" % option.strip("-"))
            avant, taille_avant = empreinte(d10), os.path.getsize(d10)
            args10 = {"--name": "Couleur", "--nature": "8"}
            args10[option] = valeur
            code, js, err = lancer("--action", "add-field", "--dhsd", d10, "--table",
                                   "TstPoste", "--name", args10["--name"], "--nature",
                                   args10["--nature"], "--after", "Code")
            check("10. add-field, %s : le .dhsd est INTACT" % libelle,
                  empreinte(d10) == avant and os.path.getsize(d10) == taille_avant,
                  "%d -> %d octets, exit=%s" % (taille_avant, os.path.getsize(d10), code))
        # Le message, et l'absence de .bak : un .bak cree ferait croire a une ecriture.
        d10b = dictionnaire("m_encodage_msg.dhsd")
        code, js, err = lancer("--action", "add-field", "--dhsd", d10b, "--table",
                               "TstPoste", "--name", "Cœur", "--nature", "8",
                               "--after", "Code")
        check("10b. le message dit INTACT, nomme le point de code et l'encodage attendu",
              code == 1 and "U+0153" in err and "INTACT" in err.upper()
              and "ISO-8859-1" in err.upper() and "Traceback" not in err, err[:260])
        check("10c. et aucun .bak n'est cree pour une ecriture qui n'a pas lieu",
              not os.path.exists(d10b + ".devkit.bak"), "un .bak a ete cree")
        # --no-backup : le cas ou il n'y a aucun filet.
        d10d = dictionnaire("m_encodage_nobak.dhsd")
        avant = empreinte(d10d)
        code, js, err = lancer("--action", "add-field", "--dhsd", d10d, "--table",
                               "TstPoste", "--name", "Cœur", "--nature", "8",
                               "--after", "Code", "--no-backup")
        check("10d. --no-backup : intact alors qu'il n'y a aucun filet",
              empreinte(d10d) == avant, "%d octets" % os.path.getsize(d10d))
        # Temoin : un accent QUI EXISTE en ISO-8859-1 doit passer.
        d10e = dictionnaire("m_encodage_accent.dhsd")
        avant = empreinte(d10e)
        code, js, err = lancer("--action", "add-field", "--dhsd", d10e, "--table",
                               "TstPoste", "--name", "Cout", "--nature", "8",
                               "--after", "Code")
        check("10e. temoin : un ajout nominal ecrit toujours (exit 0, fichier modifie)",
              code == 0 and empreinte(d10e) != avant, "exit=%s %s" % (code, err[:160]))
        # La CLASSE, lue a l'AST : plus aucun script du skill n'ouvre un fichier en
        # ecriture hors du module vendore. Un script neuf qui le referait tombe ici.
        coupables = []
        for nom in sorted(os.listdir(SCRIPTS)):
            if not nom.endswith(".py") or nom == "_ecriture_sure.py":
                continue
            arbre = ast.parse(io.open(os.path.join(SCRIPTS, nom), encoding="utf-8").read())
            for noeud in ast.walk(arbre):
                if not (isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Name)
                        and noeud.func.id == "open"):
                    continue
                mode = noeud.args[1] if len(noeud.args) > 1 else None
                mode = mode or next((k.value for k in noeud.keywords if k.arg == "mode"), None)
                if isinstance(mode, ast.Constant) and isinstance(mode.value, str) \
                        and any(c in mode.value for c in "wa+"):
                    coupables.append("%s:%d open(..., %r)" % (nom, noeud.lineno, mode.value))
        check("10f. aucun script du skill n'ouvre un fichier en ecriture hors du module",
              coupables == [], "; ".join(coupables))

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
