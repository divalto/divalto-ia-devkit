#!/usr/bin/env python3
"""dhsi_modify.py : une valeur changee et rien d'autre, les refus, l'annulation sur constat.

- set-attribut change une seule valeur : le fichier ecrit est l'original, octet pour octet, a
  cette valeur pres (horodatage de la ligne 1 compris) ;
- rattacher-colonne refuse une colonne absente, et une modification qui sort un objet de sa
  colonne est annulee (masque intact, aucun temporaire laisse) ;
- validate : id en double, ident_unique de bloc en double et largeurs de colonnes en erreur,
  rattachement non resolu en information ;
- set-cle-bloc ne nomme que le traitement d'un bloc, et ne le pose que la ou les paires de cles
  observees au standard fixent sa place ; il refuse un ident_unique en double et une valeur
  entre apostrophes, passee ou heritee de la valeur d'origine ;
- ajouter-enregistrement ecrit une ligne dans la forme de celles du masque (nombre de champs
  compris), avec la Taille= de la table lue au dictionnaire (premiere valeur) ; chacun de ses
  refus (instance deja declaree, dictionnaire d'un autre nom, .dhoq avec dictionnaire, fichier
  avec chemin) laisse le masque intact.

Lancer :
    py manipulating-dhsi-screens/tests/test_modification.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

cas = F.Cas()


class Dossier:
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix="dhsi_")
        return self

    def __exit__(self, *a):
        shutil.rmtree(self.d)

    def masque(self, texte, nom="zzii001.dhsi"):
        return F.ecrire(os.path.join(self.d, nom), texte)


def lire(p):
    with open(p, "rb") as f:
        return f.read()


def modifier(p, *args):
    rc, out = F.lancer("dhsi_modify.py", "--path", p, *args)
    try:
        return rc, json.loads(out)
    except ValueError:
        raise AssertionError("sortie illisible (rc=%s) : %s" % (rc, out[:400]))


@cas("1. set-attribut : seule la valeur change, octet pour octet")
def cas1():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "largeur",
                         "--valeur", "170")
        assert rc == 0 and r["success"] and r["fichier_modifie"], r
        apres = lire(p)
        attendu = avant.replace(b"largeur=160\r\n", b"largeur=170\r\n")
        assert avant.count(b"largeur=160\r\n") == 1 and apres == attendu, \
            "le fichier ecrit differe de l'original ailleurs que sur la valeur"
        assert r["relecture"]["conforme"] and lire(p + ".devkit.bak") == avant
        assert r["modification"]["section"] == "param_rich_edit"
        assert sorted(os.listdir(d.d)) == ["zzii001.dhsi", "zzii001.dhsi.devkit.bak"]
    return "1 octet change (160 -> 170), sauvegarde = original"


@cas("2. rattacher-colonne vers une colonne absente : refus, masque intact")
def cas2():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "rattacher-colonne", "--id", "331", "--colonne", "999")
        assert rc == 1 and not r["success"] and "absente" in r["error"], r
        assert lire(p) == avant and os.listdir(d.d) == ["zzii001.dhsi"]
    return r["error"]


@cas("3. Une modification qui sort un objet de sa colonne est annulee (DHSI03)")
def cas3():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "rattacher-colonne", "--id", "331", "--colonne", "325")
        assert rc == 1 and not r["fichier_modifie"], r
        assert [c["rule"] for c in r["controles"]["constats_en_delta"]] == ["DHSI03"], r
        assert lire(p) == avant and os.listdir(d.d) == ["zzii001.dhsi"], \
            "masque modifie ou temporaire laisse : %s" % os.listdir(d.d)
    return "ecriture annulee, aucun temporaire"


@cas("4. Reattacher un texte riche a la colonne ou il est pose : accepte, une ligne changee")
def cas4():
    with Dossier() as d:
        p = d.masque(F.fabriquer(objets=F.objets_defaut(col_rich=325)))
        avant = lire(p)
        rc, r = modifier(p, "--action", "rattacher-colonne", "--id", "331", "--colonne", "326")
        assert rc == 0 and r["success"] and not r["controles"]["constats_en_delta"], r
        la, lb = avant.split(b"\r\n"), lire(p).split(b"\r\n")
        diff = [(x, y) for x, y in zip(la, lb) if x != y]
        assert len(la) == len(lb) and len(diff) == 1 and diff[0][1].strip() == \
            b"id_colonne_xmi=326", diff
        rc2, v = modifier(p, "--action", "validate")
        assert rc2 == 0 and v["valid"], v
    return "abscisse 80, colonne 326 = [74, 394[ ; 1 ligne differente"


@cas("5. set-attribut refuse : id, cle de rattachement, cle absente, cle ambigue")
def cas5():
    o = F.objets_defaut()
    o[1]["params"] = {"param_rich_edit": [("largeur", "160")], "param_zz": [("largeur", "5")]}
    with Dossier() as d:
        p = d.masque(F.fabriquer(objets=o))
        avant = lire(p)
        for cle, mot in (("id", "refusee"), ("id_colonne_xmi", "rattacher-colonne"),
                         ("absente", "ne porte pas"), ("largeur", "--section")):
            rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", cle,
                             "--valeur", "1")
            assert rc == 1 and mot in r["error"], (cle, r)
        assert lire(p) == avant
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "largeur",
                         "--section", "param_rich_edit", "--valeur", "150")
        assert rc == 0 and r["modification"]["avant"] == "160", r
    return "4 refus ; avec --section : accepte"


@cas("6. Un compagnon _base.dhsi n'est jamais modifie")
def cas6():
    with Dossier() as d:
        p = d.masque(F.fabriquer(), nom="zzii001_base.dhsi")
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "largeur",
                         "--valeur", "170")
        assert rc == 1 and "_base" in r["error"] and lire(p) == avant, r
    return "refus, masque intact"


@cas("7. validate : DHSI07 et DHSI08 en erreur, DHSI05 en information")
def cas7():
    double = F.objets_defaut()
    double[2]["id"] = 330
    orphelin = F.objets_defaut() + [F.objet("champ", 333, 5, y=20, donnee="zz,lib,zz", col=999)]
    with Dossier() as d:
        for texte, rc_attendu, regles in (
                (F.fabriquer(objets=double), 1, ["DHSI07"]),
                (F.fabriquer(colonnes=((325, 72), (326, 300))), 1, ["DHSI08"]),
                (F.fabriquer(objets=orphelin), 0, ["DHSI05"]),
                (F.fabriquer(), 0, [])):
            p = d.masque(texte)
            rc, v = modifier(p, "--action", "validate")
            assert rc == rc_attendu and [x["rule"] for x in v["violations"]] == regles, \
                (regles, rc, v)
    return "erreurs : code 1 ; information seule : code 0"


@cas("8. Une largeur de colonne qui casse la somme : DHSI08 nouvelle -> annule")
def cas8():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-attribut", "--id", "326", "--cle",
                         "largeur_colonne", "--valeur", "300")
        assert rc == 1 and not r["fichier_modifie"] and \
            [x["rule"] for x in r["controles"]["nouvelles_erreurs"]] == ["DHSI08"], r
        assert lire(p) == avant and os.listdir(d.d) == ["zzii001.dhsi"]
    return "ecriture annulee"


@cas("9. --dry-run n'ecrit rien ; une valeur deja en place n'ecrit rien")
def cas9():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "largeur",
                         "--valeur", "170", "--dry-run")
        assert rc == 0 and r["dry_run"] and not r["fichier_modifie"] and lire(p) == avant, r
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "largeur",
                         "--valeur", "160")
        assert rc == 0 and not r["fichier_modifie"] and lire(p) == avant, r
        assert os.listdir(d.d) == ["zzii001.dhsi"]
    return "masque intact, aucune sauvegarde"


def insertion_seule(avant, apres):
    """L'index (0-based) de l'unique ligne inseree, si `apres` est `avant` plus une ligne."""
    la, lb = avant.split(b"\r\n"), apres.split(b"\r\n")
    assert len(lb) == len(la) + 1, "pas une ligne de plus : %d -> %d" % (len(la), len(lb))
    k = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), len(la))
    assert lb[:k] + lb[k + 1:] == la, "le reste du fichier a change"
    return k, lb[k]


@cas("10. set-cle-bloc : un traitement pose a son rang, entre guillemets ; puis change")
def cas10():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", "2", "--cle", "diva_apres",
                         "--valeur", "Bloc_Lignes_Ap")
        assert rc == 0 and r["success"] and r["fichier_modifie"], r
        k, ligne = insertion_seule(avant, lire(p))
        la = avant.split(b"\r\n")
        assert ligne == b' diva_apres="Bloc_Lignes_Ap"' and la[k - 1] == b" fin=0" \
            and la[k] == b" ident_unique=2", (ligne, la[k - 1], la[k])
        m = r["modification"]
        assert m["operation"] == "ligne inseree" and m["procedure_presente"] is False \
            and "attention" in m and m["delimiteurs"].startswith("ajoutes"), m
        avant2 = lire(p)
        rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", "1", "--cle", "diva_avant",
                         "--valeur", "Bloc_Fond_Av2")
        assert rc == 0 and r["modification"]["apres"] == '"Bloc_Fond_Av2"', r
        assert lire(p) == avant2.replace(b'diva_avant="Bloc_Fond_Av"\r\n',
                                         b'diva_avant="Bloc_Fond_Av2"\r\n'), "plus qu'une valeur"
        rc, v = modifier(p, "--action", "validate")
        assert rc == 0 and v["valid"], v
    return "ligne inseree apres fin=, avant ident_unique= ; valeur changee, guillemets gardes"


@cas("11. set-cle-bloc ne nomme que le traitement d'un bloc : toute autre cle refusee (Xwin), "
     "bloc absent, traitement qui n'est pas un nom")
def cas11():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        for bloc, cle, valeur, mot in (("2", "zz_inconnue", "1", "ne nomme que le traitement"),
                                       ("2", "numero", "5", "ne nomme que le traitement"),
                                       ("2", "ident_unique", "5", "ne nomme que le traitement"),
                                       ("2", "chainage", "99", "ne nomme que le traitement"),
                                       ("2", "repeter_rich", "oui", "ne nomme que le traitement"),
                                       ("2", "libelle", "Zz", "ne nomme que le traitement"),
                                       ("9", "diva_avant", "Zz_Av", "aucun bloc"),
                                       ("2", "diva_avant", "a b", "nom de procedure")):
            rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", bloc, "--cle", cle,
                             "--valeur", valeur, "--dry-run")
            assert rc == 1 and mot in r["error"], (cle, r)
            if "traitement" in mot:
                assert "editeur Xwin" in r["error"], r
        assert lire(p) == avant and os.listdir(d.d) == ["zzii001.dhsi"]
    return "8 refus, masque intact"


# ZzAutre porte deux valeurs differentes : le script garde la premiere, choix du skill ecran
# (taille_table de manipulating-dhsf-screens), voir le cas 18.
DICO = ("[TABLE]\r\nVersion=1,20260101120000,ZZ\r\nNom=ZzAutre,Autre,1\r\nTaille=700,900\r\n"
        "[TABLE]\r\nVersion=1,20260101120000,ZZ\r\nNom=ZzLib,Libelles,1\r\nTaille=6000,6000\r\n")
LIGNE_ZZ = ' "zzdd.dhsd",,zz,zz,1000,0'


def actions_du_script():
    import ast
    src = open(os.path.join(F.SCRIPTS, "dhsi_modify.py"), encoding="utf-8").read()
    return next([e.value for e in n.value.elts] for n in ast.walk(ast.parse(src))
                if isinstance(n, ast.Assign)
                and any(getattr(t, "id", "") == "ACTIONS_ECRITURE" for t in n.targets))


@cas("12. ajouter-enregistrement : une ligne dans la forme du masque, Taille= lue au dictionnaire ; "
     "les actions d'ecriture sont les quatre, toute autre est refusee par la ligne de commande")
def cas12():
    actions = actions_du_script()
    assert actions == ["set-attribut", "rattacher-colonne", "set-cle-bloc",
                       "ajouter-enregistrement"], actions
    with Dossier() as d:
        dico = F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, out = F.lancer("dhsi_modify.py", "--path", p, "--action", "zz-autre-action")
        assert rc == 2 and "invalid choice" in out, (rc, out[-300:])
        assert lire(p) == avant
        rc, r = modifier(p, "--action", "ajouter-enregistrement", "--fichier", "ZZFDD.dhsd",
                         "--enregistrement", "ZzLib", "--dictionnaire", dico, "--no-backup")
        assert rc == 0 and r["success"], r
        k, ligne = insertion_seule(avant, lire(p))
        assert ligne == b' "zzfdd.dhsd",,zzlib,zzlib,6000,0' and \
            avant.split(b"\r\n")[k - 1] == LIGNE_ZZ.encode(), ligne
        assert r["modification"]["nombre_de_champs"] == 6, r
        avant2 = lire(p)
        rc, r = modifier(p, "--action", "ajouter-enregistrement", "--fichier", "zzvue.dhoq",
                         "--enregistrement", "zzvue", "--instance", "zzv", "--no-backup")
        assert rc == 0, r
        assert insertion_seule(avant2, lire(p))[1] == b' "zzvue.dhoq",,zzvue,zzv,1024,1'
        avant3 = lire(p)
        for args, mot in ((("--fichier", "zzfdd.dhsd", "--enregistrement", "zzlib",
                            "--instance", "zzl2"), "--dictionnaire"),
                          (("--fichier", "zzfdd.dhsd", "--enregistrement", "zzlib",
                            "--instance", "zz", "--dictionnaire", dico), "deja declaree"),
                          (("--fichier", "zzfdd.dhsd", "--enregistrement", "zzabsente",
                            "--instance", "zza", "--dictionnaire", dico), "absente"),
                          (("--fichier", "zz.txt", "--enregistrement", "zzlib"), ".dhsd")):
            rc, r = modifier(p, "--action", "ajouter-enregistrement", *args)
            assert rc == 1 and mot in r["error"], (args, r)
        rc, r = modifier(p, "--action", "ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                         "--enregistrement", "zzlib", "--instance", "zzl3")
        assert rc == 1 and "jamais recopiee d'un autre masque" in r["error"], r
        assert lire(p) == avant3
        assert sorted(os.listdir(d.d)) == ["zzfdd.dhsd", "zzii001.dhsi"], os.listdir(d.d)
    return "4 actions ; zzlib 6000,0 ; zzvue 1024,1 ; 5 refus"


@cas("13. set-attribut garde les guillemets ; validate signale une valeur nue (DHSI11)")
def cas13():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "wstyle",
                         "--valeur", "PETIT")
        assert rc == 0 and r["modification"]["apres"] == '"PETIT"', r
        attendu = avant.replace(b'id=331\r\n   wstyle="STD"', b'id=331\r\n   wstyle="PETIT"')
        assert attendu != avant and lire(p) == attendu, "autre chose que la valeur a change"
        # `nom` n'est pas toujours delimite au standard (mixte) : ce sont les guillemets de la
        # valeur d'origine qui sont gardes.
        avant_nom = lire(p)
        rc, r = modifier(p, "--action", "set-attribut", "--id", "324", "--cle", "nom",
                         "--valeur", "Tab2")
        assert rc == 0 and r["modification"]["apres"] == '"Tab2"' and \
            r["modification"]["delimiteurs"] == "gardes", r
        assert lire(p) == avant_nom.replace(b'nom="Tableau"', b'nom="Tab2"'), "nom sans guillemets"
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "wstyle",
                         "--valeur", 'A"B')
        assert rc == 1 and "delimiteur" in r["error"], r
        rc, r = modifier(p, "--action", "set-attribut", "--id", "331", "--cle", "wstyle",
                         "--valeur", "'A\"B'")
        assert rc == 0 and r["modification"]["apres"] == "'A\"B'", r
        nu = d.masque(F.fabriquer().replace('id=331\r\n   wstyle="STD"',
                                            'id=331\r\n   wstyle=STD'), nom="zzii002.dhsi")
        rc, v = modifier(nu, "--action", "validate")
        assert rc == 1 and [(x["rule"], x["cle"]) for x in v["violations"]] == \
            [("DHSI11", "wstyle")], v
    return "wstyle=\"PETIT\" ; valeur portant \" refusee nue, acceptee entre ' ; DHSI11"


@cas("14. Un masque hors ISO-8859-1 + CRLF : ni lu ni ecrit (code 2, writing-diva-files)")
def cas14():
    texte = F.fabriquer().replace('"Libelle"', '"P' + chr(0xE9) + 'riode"')
    with Dossier() as d:
        for nom, octets in (("zzutf8.dhsi", texte.encode("utf-8")),
                            ("zzlf.dhsi", texte.encode("latin-1").replace(b"\r\n", b"\n"))):
            p = os.path.join(d.d, nom)
            with open(p, "wb") as f:
                f.write(octets)
            for action in (("--action", "validate"),
                           ("--action", "set-attribut", "--id", "331", "--cle", "taille",
                            "--valeur", "9,999")):
                rc, r = modifier(p, *action)
                assert rc == 2 and not r.get("fichier_modifie") and \
                    "writing-diva-files" in r["error"], (nom, action, r)
            assert lire(p) == octets, nom
        assert sorted(os.listdir(d.d)) == ["zzlf.dhsi", "zzutf8.dhsi"], os.listdir(d.d)
    return "UTF-8 et LF : refus, octets intacts, ni sauvegarde ni temporaire"


def bloc2_avec(ligne):
    """Le masque fabrique, une cle de plus dans le bloc 2 (entre fin= et ident_unique=)."""
    texte = F.fabriquer()
    assert texte.count(" fin=0\r\n ident_unique=2\r\n") == 1
    return texte.replace(" fin=0\r\n ident_unique=2\r\n",
                         " fin=0\r\n %s\r\n ident_unique=2\r\n" % ligne)


@cas("15. set-cle-bloc pose un traitement seulement si chaque cle du bloc a ete vue avec lui au "
     "standard : diva_avant n'y cotoie jamais diva_avantgestion -> refus, Xwin")
def cas15():
    with Dossier() as d:
        p = d.masque(bloc2_avec('diva_avantgestion="Bloc_2_Av"'))
        avant = lire(p)
        rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", "2", "--cle", "diva_avant",
                         "--valeur", "Bloc_2_Av2")
        assert rc == 1 and "porte diva_avantgestion, jamais" in r["error"] \
            and "editeur Xwin" in r["error"], r
        assert lire(p) == avant and os.listdir(d.d) == ["zzii001.dhsi"]
        rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", "1", "--cle",
                         "diva_avantgestion", "--valeur", "Bloc_Fond_AvGestion", "--dry-run")
        assert rc == 1 and "porte diva_avant, jamais" in r["error"] \
            and "editeur Xwin" in r["error"], r
        rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", "2", "--cle",
                         "diva_avantgestion", "--valeur", "Bloc_2_AvG", "--no-backup")
        assert rc == 0 and r["modification"]["operation"] == "valeur changee", r
        assert lire(p) == avant.replace(b'diva_avantgestion="Bloc_2_Av"',
                                        b'diva_avantgestion="Bloc_2_AvG"'), "plus qu'une valeur"
        q = d.masque(bloc2_avec("zz_cle=1"), nom="zzii002.dhsi")
        rc, r = modifier(q, "--action", "set-cle-bloc", "--bloc", "2", "--cle", "diva_apres",
                         "--valeur", "Bloc_2_Ap", "--dry-run")
        assert rc == 1 and "porte zz_cle, jamais" in r["error"], r
        desordre = F.fabriquer().replace(" fin=0\r\n ident_unique=2\r\n",
                                         " ident_unique=2\r\n fin=0\r\n")
        q2 = d.masque(desordre, nom="zzii003.dhsi")
        rc, r = modifier(q2, "--action", "set-cle-bloc", "--bloc", "2", "--cle", "diva_apres",
                         "--valeur", "Bloc_2_Ap", "--dry-run")
        assert rc == 1 and "pas dans l'ordre du standard" in r["error"], r
    return "insertions refusees (diva_avantgestion, diva_avant, zz_cle, ordre) ; valeur changee " \
        "acceptee"


@cas("16. validate : un ident_unique porte par deux blocs -> DHSI12, erreur")
def cas16():
    texte = F.fabriquer()
    assert texte.count(" ident_unique=2\r\n") == 1
    with Dossier() as d:
        p = d.masque(texte.replace(" ident_unique=2\r\n", " ident_unique=1\r\n"))
        rc, v = modifier(p, "--action", "validate")
        assert rc == 1 and [(x["rule"], x["ident_unique"]) for x in v["violations"]] == \
            [("DHSI12", 1)] and v["violations"][0]["severity"] == "error", v
        rc, v = modifier(d.masque(texte, nom="zzii002.dhsi"), "--action", "validate")
        assert rc == 0 and v["valid"] and not v["violations"], v
        # Deux blocs sans ident_unique (4 blocs du standard X.13 n'en ont pas) : pas un doublon.
        sans = texte.replace(" ident_unique=1\r\n", "").replace(" ident_unique=2\r\n", "")
        assert sans.count("ident_unique=") == 0 and "ident_unique_bloc=2" in sans, \
            "seul ident_unique_bloc= doit rester"
        rc, v = modifier(d.masque(sans, nom="zzii003.dhsi"), "--action", "validate")
        assert rc == 0 and not [x for x in v["violations"] if x["rule"] == "DHSI12"], v
    return "DHSI12 sur ident_unique 1 (2 blocs) ; sans doublon, ou sans ident_unique : valide"


@cas("17. ajouter-enregistrement ecrit le nombre de champs des lignes du masque : toutes a 5 -> 5 ; "
     "section vide -> 6 ; melange, ou .dhoq dans un masque a 5 champs -> refus (Xwin)")
def cas17():
    texte = F.fabriquer()
    assert texte.count(LIGNE_ZZ + "\r\n") == 1
    a5 = texte.replace(LIGNE_ZZ + "\r\n", ' "zzdd.dhsd",,zz,zz,1000\r\n')
    vide = texte.replace(LIGNE_ZZ + "\r\n", "")
    melange = texte.replace(LIGNE_ZZ + "\r\n", LIGNE_ZZ + '\r\n "zzdd.dhsd",,zz2,zz2,1000\r\n')
    with Dossier() as d:
        dico = F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        p = d.masque(a5)
        avant = lire(p)
        rc, r = modifier(p, "--action", "ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                         "--enregistrement", "zzlib", "--dictionnaire", dico, "--no-backup")
        assert rc == 0, r
        assert insertion_seule(avant, lire(p))[1] == b' "zzfdd.dhsd",,zzlib,zzlib,6000', \
            insertion_seule(avant, lire(p))
        assert r["modification"]["nombre_de_champs"] == 5, r
        avant2 = lire(p)
        rc, r = modifier(p, "--action", "ajouter-enregistrement", "--fichier", "zzvue.dhoq",
                         "--enregistrement", "zzvue", "--dry-run")
        assert rc == 1 and "aucune ligne .dhoq" in r["error"] and "editeur Xwin" in r["error"], r
        assert lire(p) == avant2
        q = d.masque(vide, nom="zzii002.dhsi")
        avant = lire(q)
        rc, r = modifier(q, "--action", "ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                         "--enregistrement", "zzlib", "--dictionnaire", dico, "--no-backup")
        assert rc == 0 and r["modification"]["nombre_de_champs"] == 6, r
        k, ligne = insertion_seule(avant, lire(q))
        assert ligne == b' "zzfdd.dhsd",,zzlib,zzlib,6000,0' and \
            avant.split(b"\r\n")[k - 1] == b"[enregistrements]", ligne
        m = d.masque(melange, nom="zzii003.dhsi")
        avant = lire(m)
        rc, r = modifier(m, "--action", "ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                         "--enregistrement", "zzlib", "--dictionnaire", dico)
        assert rc == 1 and "ne melange" in r["error"] and "editeur Xwin" in r["error"], r
        assert lire(m) == avant
        assert sorted(os.listdir(d.d)) == ["zzfdd.dhsd", "zzii001.dhsi", "zzii002.dhsi",
                                           "zzii003.dhsi"], os.listdir(d.d)
    return "5 champs -> 5 ; vide -> 6 ; melange et .dhoq a 5 : refus"


@cas("18. Taille=700,900 : la taille ecrite est la premiere valeur (choix du skill ecran)")
def cas18():
    with Dossier() as d:
        dico = F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        p = d.masque(F.fabriquer())
        avant = lire(p)
        rc, r = modifier(p, "--action", "ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                         "--enregistrement", "zzautre", "--dictionnaire", dico, "--no-backup")
        assert rc == 0 and r["modification"]["taille_lue"] == 700, r
        assert insertion_seule(avant, lire(p))[1] == b' "zzfdd.dhsd",,zzautre,zzautre,700,0'
    return "zzautre 700 (Taille=700,900)"


@cas("19. forme_valeur n'a plus de branche pour une cle de bloc nue : set-cle-bloc ne pose que "
     "les trois traitements, tous dans TOUJOURS_DELIMITEES")
def cas19():
    import ast

    def arbre(nom):
        return ast.parse(open(os.path.join(F.SCRIPTS, nom), encoding="utf-8").read())

    def valeur(a, nom):
        for n in ast.walk(a):
            if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == nom for t in n.targets):
                return n.value
        raise AssertionError("%s introuvable" % nom)

    m = arbre("dhsi_modify.py")
    traitements = {e.value for e in valeur(m, "TRAITEMENTS").elts}
    toujours = {e.value for e in valeur(arbre("dhsi_parser.py"), "TOUJOURS_DELIMITEES").args[0].elts}
    assert traitements == {"diva_avant", "diva_apres", "diva_avantgestion"} and \
        traitements <= toujours, (traitements, traitements - toujours)
    f = next(n for n in ast.walk(m) if isinstance(n, ast.FunctionDef) and n.name == "forme_valeur")
    assert [a.arg for a in f.args.args] == ["cle", "avant", "valeur"], [a.arg for a in f.args.args]
    appels = [n for n in ast.walk(m) if isinstance(n, ast.Call)
              and getattr(n.func, "id", "") == "forme_valeur"]
    assert len(appels) == 2 and not any(n.keywords for n in appels), len(appels)
    return "3 traitements dans TOUJOURS_DELIMITEES ; forme_valeur(cle, avant, valeur), 2 appels"


def refus_intact(p, d, args, mot, fichiers):
    """ajouter-enregistrement / set-cle-bloc refuse avec `mot` dans l'erreur ; masque intact, ni
    sauvegarde ni temporaire."""
    avant = lire(p)
    rc, r = modifier(p, "--action", *args)
    assert rc == 1 and not r["fichier_modifie"] and mot in r["error"], (args, rc, r)
    assert lire(p) == avant and sorted(os.listdir(d.d)) == fichiers, os.listdir(d.d)
    return r["error"]


@cas("20. ajouter-enregistrement : une instance deja declaree sous un AUTRE enregistrement est "
     "refusee (le doublon se cherche sur l'instance, 4e champ)")
def cas20():
    texte = F.fabriquer()
    assert texte.count(LIGNE_ZZ + "\r\n") == 1
    autre = texte.replace(LIGNE_ZZ + "\r\n", LIGNE_ZZ + '\r\n "zzdd.dhsd",,zzt,zzinst,1000,0\r\n')
    with Dossier() as d:
        dico = F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        p = d.masque(autre)
        return refus_intact(p, d, ("ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                                   "--enregistrement", "zzlib", "--instance", "zzinst",
                                   "--dictionnaire", dico),
                            "deja declaree", ["zzfdd.dhsd", "zzii001.dhsi"])


@cas("21. ajouter-enregistrement : un --dictionnaire qui ne porte pas le nom du fichier declare "
     "est refuse, meme s'il contient la table")
def cas21():
    with Dossier() as d:
        F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        autre = F.ecrire(os.path.join(d.d, "zzautre.dhsd"), DICO)
        p = d.masque(F.fabriquer())
        return refus_intact(p, d, ("ajouter-enregistrement", "--fichier", "zzfdd.dhsd",
                                   "--enregistrement", "zzlib", "--dictionnaire", autre),
                            "ne porte pas le nom", ["zzautre.dhsd", "zzfdd.dhsd", "zzii001.dhsi"])


@cas("22. ajouter-enregistrement : --dictionnaire avec un RecordSql .dhoq est refuse (aucun effet)")
def cas22():
    with Dossier() as d:
        dico = F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        p = d.masque(F.fabriquer())
        return refus_intact(p, d, ("ajouter-enregistrement", "--fichier", "zzvue.dhoq",
                                   "--enregistrement", "zzvue", "--dictionnaire", dico),
                            "aucun effet", ["zzfdd.dhsd", "zzii001.dhsi"])


@cas("23. ajouter-enregistrement : un --fichier avec chemin est refuse (.dhsd et .dhoq), sous "
     "la forme / comme sous la forme \\")
def cas23():
    with Dossier() as d:
        dico = F.ecrire(os.path.join(d.d, "zzfdd.dhsd"), DICO)
        p = d.masque(F.fabriquer())
        for sep in ("/", "\\"):
            for args in (("--fichier", "x%szzfdd.dhsd" % sep, "--enregistrement", "zzlib",
                          "--dictionnaire", dico),
                         ("--fichier", "x%szzvue.dhoq" % sep, "--enregistrement", "zzvue")):
                refus_intact(p, d, ("ajouter-enregistrement",) + args, "sans chemin",
                             ["zzfdd.dhsd", "zzii001.dhsi"])
    return "x/ et x\\ (zzfdd.dhsd, zzvue.dhoq) : refus"


@cas("24. set-cle-bloc sur un ident_unique porte par deux blocs : refus, masque intact")
def cas24():
    texte = F.fabriquer()
    assert texte.count(" ident_unique=2\r\n") == 1
    with Dossier() as d:
        p = d.masque(texte.replace(" ident_unique=2\r\n", " ident_unique=1\r\n"))
        return refus_intact(p, d, ("set-cle-bloc", "--bloc", "1", "--cle", "diva_apres",
                                   "--valeur", "Zz_Ap"),
                            "plusieurs blocs portent ident_unique=1", ["zzii001.dhsi"])


@cas("25. set-cle-bloc ecrit un traitement entre guillemets : une valeur entre apostrophes est "
     "refusee, a la pose comme au changement, et une valeur nue qui heriterait des apostrophes "
     "de la valeur d'origine aussi ; entre guillemets, acceptee")
def cas25():
    with Dossier() as d:
        p = d.masque(F.fabriquer())
        for bloc, cle in (("2", "diva_apres"), ("1", "diva_avant")):
            refus_intact(p, d, ("set-cle-bloc", "--bloc", bloc, "--cle", cle, "--valeur",
                                "'Zz_Av'"), "entre guillemets", ["zzii001.dhsi"])
        rc, r = modifier(p, "--action", "set-cle-bloc", "--bloc", "2", "--cle", "diva_apres",
                         "--valeur", '"Zz_Ap"', "--dry-run")
        assert rc == 0 and r["modification"]["apres"] == '"Zz_Ap"', r
    texte = F.fabriquer()
    assert texte.count(" fin=0\r\n ident_unique=2\r\n") == 1
    with Dossier() as d:
        q = d.masque(texte.replace(" fin=0\r\n ident_unique=2\r\n",
                                   " fin=0\r\n diva_apres='Zz_Old'\r\n ident_unique=2\r\n"))
        err = refus_intact(q, d, ("set-cle-bloc", "--bloc", "2", "--cle", "diva_apres",
                                  "--valeur", "Zz_Ap"), "entre guillemets", ["zzii001.dhsi"])
        assert "'Zz_Ap' refusee" in err, err
    return "'Zz_Av' refusee (pose et changement) ; Zz_Ap sur 'Zz_Old' refusee ; \"Zz_Ap\" acceptee"


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
