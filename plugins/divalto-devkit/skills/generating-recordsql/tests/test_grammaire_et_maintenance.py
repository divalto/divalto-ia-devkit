#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Grammaire RecordSql et generateur de maintenance : ce que les partenaires ont du ecrire a la main.

Chaque cas rejoue la situation d'une issue, ou garde une decision :
- #568 : `Case Actif()` (parentheses vides) refuse a la compilation -- RSQ10 le dit avant ;
- #590 : une plage de dates qui garde les dates vides, ecrite dans UNE case ;
- #760 : une table d'interface ou de journal, lue sans filtre dossier ;
- #812 : un lien USING aiguille par `SwitchSql T000` sans `Public Record ... T000` -- RSQ09 ;
- #813 : la grammaire des colonnes calculees et jointes, dans la page de structure ;
- #1033 : ajouter une requete d'agregat a un .dhsq existant, sans l'ecraser.
Les cas `A` gardent les defauts anciens corriges en route. Noms neutres (zz).

Lancer :
    py generating-recordsql/tests/test_grammaire_et_maintenance.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
GEN = os.path.join(SKILL, "scripts", "generate_rsql.py")
VAL = os.path.join(SKILL, "scripts", "validate_rsql.py")
CAS = []
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
PARAMS = ["--params", "--domaine", "DAV", "--entite", "ZzJournal", "--table", "ZzJournal",
          "--champ-cle", "ZzNo", "--description", "Journal d'essai"]


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire_page(rel):
    with open(os.path.join(SKILL, rel), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read())


def ecrire(chemin, lignes):
    with open(chemin, "wb") as fh:
        fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))


def gen(rep, *args):
    r = subprocess.run([sys.executable, "-B", GEN] + list(args), capture_output=True, cwd=rep, env=ENV)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def lire(chemin):
    with open(chemin, encoding="iso-8859-1") as fh:
        return fh.read().replace("\r\n", "\n")


def valider(chemin, *args):
    r = subprocess.run([sys.executable, "-B", VAL, "--path", chemin] + list(args), capture_output=True, env=ENV)
    return json.loads(r.stdout.decode("utf-8", "replace"))


def regles(rapport):
    return [(c["rule"], c["line"]) for c in rapport["errors"] + rapport["warnings"]]


class Rep:
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix="zzrsql_")
        return self.d

    def __exit__(self, *a):
        shutil.rmtree(self.d, ignore_errors=True)


ENTETE = ["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV OverWrittenBy='zzrstestu.dhoq'>"]


@cas("#568 -- `Case Actif()` est une erreur RSQ10 sur sa ligne ; `Case Actif` et le commentaire ne le sont pas")
def cas_568():
    with Rep() as d:
        p = os.path.join(d, "zzrstest.dhsq")
        corps = ["<RecordSql Name=ZzTest>", "Public Record A5DD.dhsd MZ", "<SELECT>", "\tZZT.*", "<FROM>",
                 "\tZZT", "<WHERE>", "\tZZT.Dos = MZ.Dos", "\tCase Actif()", "\t\tZZT.HsDt IS NULL"]
        ecrire(p, ENTETE + corps)
        assert ("RSQ10", 10) in regles(valider(p)), regles(valider(p))
        ecrire(p, ENTETE + corps[:8] + ["\tCase Actif( )", "\t\tZZT.HsDt IS NULL"])
        assert ("RSQ10", 10) in regles(valider(p)), "parentheses avec un blanc : %s" % regles(valider(p))
        ecrire(p, ENTETE + corps[:8] + ["\tCase Actif", "\t\tZZT.HsDt IS NULL", "; Case Actif() en commentaire"])
        assert not [r for r in regles(valider(p)) if r[0] == "RSQ10"], regles(valider(p))
    page = lire_page("reference/recordsql-structure.md")
    assert "Case Actif <- declaration : PAS de parentheses" in page and "MonRS.Where.Actif()" in page
    return "RSQ10 sur la bonne ligne ; forme correcte et commentaire muets ; grammaire dans la page"


@cas("#590 -- une borne ou une plage qui garde les dates vides s'ecrit en UNE case, l'OR entre parentheses")
def cas_590():
    with Rep() as d:
        code, _, err = gen(d, *PARAMS, "--case", "Inf_ZzDt_OrNull:ZzDt:inf_equal_or_null:date",
                           "--case", "Plage_ZzDt_OrNull:ZzDt:between_or_null:date", "--output", "zz.dhsq")
        assert code == 0, err
        t = lire(os.path.join(d, "zz.dhsq"))
        assert "\tCase Inf_ZzDt_OrNull(Date borne)\n\t\t(ZzJournal.ZzDt IS NULL OR ZzJournal.ZzDt <= borne)\n" in t, t
        assert ("\tCase Plage_ZzDt_OrNull(Date deb, Date fin)\n"
                "\t\t(ZzJournal.ZzDt IS NULL OR ZzJournal.ZzDt BETWEEN deb AND fin)\n") in t, t
        code, _, err = gen(d, *PARAMS, "--case", "Sup_ZzDt_OrNull:ZzDt:sup_equal_or_null:date",
                           "--case", "Inf_ZzNo:ZzNo:inf_equal:int", "--case", "Sup_ZzNo:ZzNo:sup_equal:int",
                           "--output", "zz2.dhsq")
        assert code == 0, err
        t = lire(os.path.join(d, "zz2.dhsq"))
        for attendu in ("\t\t(ZzJournal.ZzDt IS NULL OR ZzJournal.ZzDt >= borne)\n",
                        "\tCase Inf_ZzNo(Int borne)\n\t\tZzJournal.ZzNo <= borne\n",
                        "\tCase Sup_ZzNo(Int borne)\n\t\tZzJournal.ZzNo >= borne\n"):
            assert attendu in t, (attendu, t)
    return "les cinq types : l'OR dans la case pour les dates vides, <= et >= pour les bornes"


@cas("Decision -- garder une date vide se choisit champ par champ : between reste strict, _or_null refuse hors date")
def cas_d2():
    with Rep() as d:
        code, _, err = gen(d, *PARAMS, "--case", "Plage_ZzDt:ZzDt:between:date", "--output", "zz.dhsq")
        assert code == 0, err
        assert "\tCase Plage_ZzDt(Date deb, Date fin)\n\t\tZzJournal.ZzDt BETWEEN deb AND fin\n" in lire(os.path.join(d, "zz.dhsq"))
        code, _, err = gen(d, *PARAMS, "--case", "X:ZzNo:between_or_null:int", "--output", "zz2.dhsq")
        assert code == 1 and "ne vaut que pour une date" in err, (code, err)
        assert not os.path.exists(os.path.join(d, "zz2.dhsq"))
    assert "decision metier, champ par champ ; l'outil ne change rien par defaut" in lire_page("SKILL.md")
    return "between inchange ; or_null sur un entier refuse, rien ecrit"


@cas("#760 -- style interface : ni MZ, ni Dos = MZ.Dos, ni tri par Dos ; l'absence declaree ; valide")
def cas_760():
    with Rep() as d:
        code, _, err = gen(d, *PARAMS, "--style", "interface", "--raison-sans-dossier", "journal commun",
                           "--case", "PK:ZzNo:equal:int", "--output", "zz.dhsq")
        assert code == 0, err
        p = os.path.join(d, "zz.dhsq")
        t = lire(p)
        assert "Public Record A5DD.dhsd" not in t and "= MZ.Dos" not in t, t
        assert "\t; Pas de MZ.Dos : journal commun\n" in t, t
        assert "<ORDERBY>" not in t and ".Dos" not in t.replace("; Pas de MZ.Dos", ""), t
        rap = valider(p)
        assert rap["valid"] and not rap["errors"], rap
        code, _, err = gen(d, *PARAMS, "--no-mz", "--raison-sans-dossier", "x", "--fk", "Pay:T013",
                           "--output", "zz2.dhsq")
        assert code == 1 and "--fk" in err, (code, err)
    return "sortie sans MZ ni Dos, valide ; --no-mz + --fk refuse"


@cas("Decision -- une table lue sans filtre dossier, meme si elle a Dos, exige sa raison ecrite")
def cas_d3a():
    with Rep() as d:
        code, _, err = gen(d, *PARAMS, "--style", "interface", "--output", "zz.dhsq")
        assert code == 1 and "--raison-sans-dossier" in err, (code, err)
        assert not os.path.exists(os.path.join(d, "zz.dhsq"))
    assert "Le style vaut aussi, rarement, pour une table qui a un champ `Dos`" in lire_page("SKILL.md")
    return "sans raison : refus ; le cas rare d'une table avec Dos est ecrit"


@cas("Decision -- DataBase= est celle du dictionnaire : PPFDD -> DPAIE, A5DD -> COMMUN ; inconnu -> --database")
def cas_d3b():
    with Rep() as d:
        code, _, err = gen(d, "--params", "--domaine", "Paie", "--entite", "ZzFam", "--table", "PpZzFam",
                           "--champ-cle", "ZzCod", "--description", "x", "--output", "pp.dhsq")
        assert code == 0, err
        assert " DataBase=DPAIE " in lire(os.path.join(d, "pp.dhsq")).split("\n")[0]
        code, _, err = gen(d, *PARAMS, "--output", "dav.dhsq")
        assert code == 0 and " DataBase=DAV " in lire(os.path.join(d, "dav.dhsq")).split("\n")[0], (code, err)
        tokens = {"DICT": "A5DD", "overwrittenby_rsql": "zzu.dhoq", "fichier_rsql": "zz.dhsq", "date": "x",
                  "Description": "x", "NomVue": "ZzVue", "TableSQL": "ZzT", "ChampCle": "Cod", "has_libelle": False}
        with open(os.path.join(d, "t.json"), "w", encoding="utf-8") as fh:
            json.dump(tokens, fh)
        code, _, err = gen(d, "--file", "t.json", "--output", "a5.dhsq")
        assert code == 0 and " DataBase=COMMUN " in lire(os.path.join(d, "a5.dhsq")).split("\n")[0], (code, err)
        tokens["DICT"] = "ZZFDD"
        with open(os.path.join(d, "t.json"), "w", encoding="utf-8") as fh:
            json.dump(tokens, fh)
        code, _, err = gen(d, "--file", "t.json", "--output", "zz.dhsq")
        assert code == 1 and "--database" in err and not os.path.exists(os.path.join(d, "zz.dhsq")), (code, err)
        code, _, err = gen(d, "--file", "t.json", "--database", "DZZ", "--output", "zz.dhsq")
        assert code == 0 and " DataBase=DZZ " in lire(os.path.join(d, "zz.dhsq")).split("\n")[0], (code, err)
    return "DPAIE, COMMUN ; dictionnaire inconnu refuse, puis --database"


@cas("Decision -- en style interface, seules les recherches decrites sont generees")
def cas_d3c():
    with Rep() as d:
        code, _, err = gen(d, *PARAMS, "--style", "interface", "--raison-sans-dossier", "x",
                           "--case", "Exists:ZzNo:equal:int", "--output", "zz.dhsq")
        assert code == 0, err
        t = lire(os.path.join(d, "zz.dhsq"))
        cases = re.findall(r"^\s*Case\s+(\w+)", t.split("<WHERE>", 1)[1], re.M)
        assert cases == ["Exists"] and "<ORDERBY>" not in t, (cases, t)
    return "une case decrite, une case generee, aucun tri"


DHSJ = ["<DictionaryJoinSql Database=DAV>", "<Join Table=T036>", "\tCase NatureProduit_ProdNat(ProdNat)",
        "\t\tSwitchSql T000.TabTyp(36)", "\t\tCaseSql 2",
        "\t\t\tON $Join.CeBin = 36 AND $Join.Dos = #DOSCOMMUN AND $Join.ProdNat = $ProdNat",
        "\t\tDefaultSql", "\t\t\tON $Join.CeBin = 36 AND $Join.Dos = $From.Dos AND $Join.ProdNat = $ProdNat",
        "\t\tEndSwitchSql"]


@cas("#812 -- un lien USING aiguille sur T000 sans Public Record T000 : RSQ09 qui donne la declaration")
def cas_812():
    with Rep() as d:
        ecrire(os.path.join(d, "zzfdd.dhsj"), DHSJ)
        p = os.path.join(d, "zzrstest.dhsq")
        corps = ["<RecordSql Name=ZzNature>", "Public Record 'A5DD.dhsd' MZ", "<SELECT>", "\tZZART.*",
                 "<FROM>", "\tZZART", "<LeftJoin>", "\tT036 AS Nature", "\tUSING NatureProduit_ProdNat(ZZART.ProdNat)",
                 "<WHERE>", "\tZZART.Dos = MZ.Dos"]
        ecrire(p, ENTETE + corps)
        rap = valider(p)
        rsq09 = [c for c in rap["errors"] if c["rule"] == "RSQ09"]
        assert len(rsq09) == 1 and "Public Record 'GTFDD.dhsd' T000" in rsq09[0]["message"] \
            and "zzfdd.dhsj:4" in rsq09[0]["message"], rap
        ecrire(p, ENTETE + corps[:2] + ["Public Record 'GTFDD.dhsd' T000"] + corps[2:])
        assert not [c for c in valider(p)["errors"] if c["rule"] == "RSQ09"]
        os.remove(os.path.join(d, "zzfdd.dhsj"))
        ecrire(p, ENTETE + corps)
        rap = valider(p)
        assert not [c for c in rap["errors"] if c["rule"] == "RSQ09"] and \
            [n for n in rap["non_verifie"] if n["rule"] == "RSQ09"], rap
    return "RSQ09 avec la declaration et la ligne du .dhsj ; muet si declare ; non_verifie sans .dhsj"


@cas("#812 -- RSQ09 lit chaque USING d'une section, le .dhsj de surcharge, l'instance, et l'heritage d'une surcharge")
def cas_812b():
    with Rep() as d:
        ecrire(os.path.join(d, "zzfdd.dhsj"), ["<DictionaryJoinSql Database=DAV OverWrittenBy='zzfddu.dhsj'>",
                                              "<Join Table=T036>", "\tCase Simple", "\t\tON $Join.X = $From.X"] + DHSJ[1:]
               + ["<Join Table=T037>", "\tCase Commun_Soc", "\t\tSwitchSql PSOC_COMMUN.TabTyp(1)", "\t\tEndSwitchSql"])
        ecrire(os.path.join(d, "zzfddu.dhsj"), ["<DictionaryJoinSql Database=DAV>", "<Join Table=T036>",
                                               "\tCase Zz_Ajout", "\t\tSwitchSql T000.TabTyp(36)", "\t\tEndSwitchSql"])
        p = os.path.join(d, "zzrstest.dhsq")
        tete = ["<RecordSql Name=ZzNature>", "Public Record 'A5DD.dhsd' MZ"]
        fin = ["<SELECT>", "\tZZART.*", "<FROM>", "\tZZART", "<WHERE>", "\tZZART.Dos = MZ.Dos"]
        multi = ["<LeftJoin>", "\tT036 AS Nature", "\tcase Un", "\t\tUSING Simple", "\tcase Deux",
                 "\t\tUSING NatureProduit_ProdNat(ZZART.ProdNat)"]
        ecrire(p, ENTETE + tete + fin + multi)
        rsq09 = [c for c in valider(p)["errors"] if c["rule"] == "RSQ09"]
        assert rsq09, "second USING d'une section non lu"
        # La ligne rendue est celle du USING fautif, pas celle de la balise <LeftJoin>.
        assert [c["line"] for c in rsq09] == [len(ENTETE + tete + fin + multi)], rsq09
        ecrire(p, ENTETE + tete + fin + ["<LeftJoin>", "\tT036 AS N2", "\tUSING Zz_Ajout"])
        assert [c for c in valider(p)["errors"] if c["rule"] == "RSQ09"], "cas du .dhsj de surcharge non lu"
        ecrire(p, ENTETE + tete + ["Public Record 'PPFDD.dhsd' PSOC PSOC_COMMUN"] + fin
               + ["<LeftJoin>", "\tT037 AS S", "\tUSING Commun_Soc"])
        assert not [c for c in valider(p)["errors"] if c["rule"] == "RSQ09"], "le nom visible est l'instance"
        std = os.path.join(d, "zzrsstd.dhsq")
        ecrire(std, ENTETE + tete + ["Public Record 'GTFDD.dhsd' T000"] + fin)
        sur = os.path.join(d, "zzrsstdu.dhsq")
        ecrire(sur, ["<DictionarySql OverWrite='zzrsstd.dhsq'>", "<RecordSql Name=ZzNature>",
                     "<LeftJoin>", "\tT036 AS N3", "\tUSING NatureProduit_ProdNat(ZZART.ProdNat)"])
        rap = valider(sur)
        assert not [c for c in rap["errors"] if c["rule"] == "RSQ09"], "la surcharge herite du standard : %s" % rap
        os.remove(std)
        rap = valider(sur)
        assert not [c for c in rap["errors"] if c["rule"] == "RSQ09"] and \
            [n for n in rap["non_verifie"] if n["rule"] == "RSQ09"], rap
    return "chaque USING, surcharge du .dhsj, instance, heritage et non_verifie"


@cas("#813 -- la page porte les quatre regles des colonnes calculees et jointes")
def cas_813():
    page = lire_page("reference/recordsql-structure.md")
    for attendu in ("`Name=` est **obligatoire des que le RecordSql porte `ZoomOptimize=Yes`**",
                    "**`NoActivate` n'en fait pas partie**",
                    "Ni typage ni `Name` : le zoom retrouve la jointure par l'alias de la table",
                    "Une table absente du `DefaultDictionary` se prefixe par son dictionnaire",
                    "ou un format de stockage `(10,2)`"):
        assert attendu in page, "absent de la page : " + attendu
    return "expression typee et nommee, NoActivate a part, colonne simple nue, prefixe"


@cas("#1033 -- --agregat produit le bloc seul ; le .dhsq n'est que lu ; nom pris et surcharge refuses")
def cas_1033():
    with Rep() as d:
        cible = os.path.join(d, "zzrstab.dhsq")
        ecrire(cible, ENTETE + ["<RecordSql Name=ZzTab>", "Public Record A5DD.dhsd MZ", "<SELECT>", "\tZZTAB.*",
                                "<FROM>", "\tZZTAB", "<WHERE>", "\tZZTAB.Dos = MZ.Dos"])
        avant = open(cible, "rb").read()
        code, out, err = gen(d, "--agregat", "max", "--dans", cible, "--table", "ZZTAB", "--champ", "NumPiece",
                             "--nom", "ZzTab_MaxNum", "--borne", "int", "--sortie", "bloc.txt")
        assert code == 0, err
        assert open(cible, "rb").read() == avant, "le .dhsq cible a ete modifie"
        bloc = open(os.path.join(d, "bloc.txt"), encoding="utf-8").read()
        for attendu in ("<RecordSql Name=ZzTab_MaxNum ", "\tMAX(ZZTAB.NumPiece) as MAX_NUMPIECE (>zzfdd.dhsd NumPiece)\n",
                        "<FROM Insert=No Update=No Delete=No>\n", "\tCase Inf_NumPiece(Int borne)\n",
                        "<GroupBy>\n\tZZTAB.Dos\n"):
            assert attendu in bloc, (attendu, bloc)
        assert "patch_file.py" in json.loads(out)["insertion"]
        code, _, err = gen(d, "--agregat", "count", "--dans", cible, "--table", "ZZTAB", "--nom", "ZzTab",
                           "--sortie", "bloc2.txt")
        assert code == 1 and "existe deja" in err, (code, err)
        surcharge = os.path.join(d, "zzrstabu.dhsq")
        ecrire(surcharge, ["<DictionarySql OverWrite='zzrstab.dhoq'>", "<RecordSql Name=ZzTab>"])
        code, _, err = gen(d, "--agregat", "count", "--dans", surcharge, "--table", "ZZTAB", "--nom", "ZzNb",
                           "--sortie", "bloc3.txt")
        assert code == 1 and "surcharge" in err and not os.path.exists(os.path.join(d, "bloc3.txt")), (code, err)
        code, _, err = gen(d, "--agregat", "count", "--dans", cible, "--table", "ZZTAB", "--nom", "ZzNb",
                           "--sortie", "bloc4.txt")
        bloc = open(os.path.join(d, "bloc4.txt"), encoding="utf-8").read()
        assert code == 0 and "\tCOUNT(*) as NBRE(9,0)\n" in bloc and "<GroupBy>" not in bloc, bloc
        code, _, err = gen(d, "--agregat", "count", "--dans", cible, "--table", "ZZTAB", "--nom", "ZzNb2",
                           "--sortie", "bloc4.txt")
        assert code == 1 and "--ecraser" in err, "un --sortie existant doit etre refuse : %s" % err
        code, _, err = gen(d, "--agregat", "max", "--dans", cible, "--table", "ZZTAB", "--champ", "NumPiece",
                           "--nom", "ZzMaxSans", "--sans-dossier", "--raison-sans-dossier", "table commune",
                           "--sortie", "bloc5.txt")
        bloc = open(os.path.join(d, "bloc5.txt"), encoding="utf-8").read()
        assert code == 0 and "Public Record" not in bloc and "\t; Pas de MZ.Dos : table commune\n" in bloc \
            and "<GroupBy>\n\tZZTAB.CE1\n" in bloc, (err, bloc)
        malade = os.path.join(d, "zzmalade.dhsq")
        with open(malade, "wb") as fh:
            fh.write(b"<DictionarySql DefaultDictionary=zzfdd.dhsd>\n<RecordSql Name=ZzM>\n")
        code, _, err = gen(d, "--agregat", "count", "--dans", malade, "--table", "ZZTAB", "--nom", "ZzNb3",
                           "--sortie", "bloc6.txt")
        assert code == 1 and "pas un source sain" in err and not os.path.exists(os.path.join(d, "bloc6.txt")), err
    return "bloc MAX conforme au standard, cible intacte ; COUNT sans regroupement ; sans dossier : CE1 ; refus nommes"


@cas("Decision -- pas de requete d'existence dediee : Case Exists si la condition correspond, sinon COUNT")
def cas_d5a():
    with Rep() as d:
        code, _, err = gen(d, "--agregat", "exists", "--dans", "x.dhsq", "--table", "T", "--nom", "N",
                           "--sortie", "b.txt")
        assert code == 2 and "invalid choice" in err, (code, err)
    assert "pas de requete dediee -- une `Case Exists` du RecordSql de l'entite si sa condition correspond, " \
           "sinon un COUNT" in lire_page("SKILL.md")
    return "--agregat exists refuse ; la page dit Case Exists ou COUNT"


@cas("Decisions -- la page d'ajout ne prescrit ni test sur table vide, ni placement entre versions de l'ERP")
def cas_d5bc():
    page = lire_page("SKILL.md")
    section = page.split("## Ajouter une requete d'agregat a un .dhsq existant", 1)[1].split("## Workflow complet", 1)[0]
    for interdit in ("table vide", "version de l'ERP", "versions de l'ERP", "partage"):
        assert interdit not in section, "la section parle de : " + interdit
    return "rien sur la table vide ni sur un source partage entre versions"


@cas("A -- --output n'ecrase plus un fichier existant ; --ecraser le permet")
def cas_a1():
    with Rep() as d:
        p = os.path.join(d, "zz.dhsq")
        ecrire(p, ["ZZ CONTENU A GARDER"])
        avant = open(p, "rb").read()
        code, _, err = gen(d, *PARAMS, "--output", "zz.dhsq")
        assert code == 1 and "--ecraser" in err and open(p, "rb").read() == avant, (code, err)
        code, _, err = gen(d, *PARAMS, "--output", "zz.dhsq", "--ecraser")
        assert code == 0 and open(p, "rb").read() != avant, (code, err)
    return "refus sans --ecraser, fichier intact ; remplace avec"


@cas("A -- un type de case inconnu en --file est refuse (il disparaissait du fichier, code 0)")
def cas_a2():
    with Rep() as d:
        tokens = {"DICT": "GTFDD", "overwrittenby_rsql": "zzu.dhoq", "fichier_rsql": "zz.dhsq", "date": "x",
                  "Description": "x", "NomVue": "ZzVue", "TableSQL": "ZzT", "ChampCle": "Cod", "has_libelle": False,
                  "additional_cases": [{"name": "Intervalle_Dt", "field": "Dt", "type": "intervalle", "param": "date"}]}
        with open(os.path.join(d, "t.json"), "w", encoding="utf-8") as fh:
            json.dump(tokens, fh)
        code, _, err = gen(d, "--file", "t.json", "--output", "zz.dhsq")
        assert code == 1 and "intervalle" in err and not os.path.exists(os.path.join(d, "zz.dhsq")), (code, err)
    return "type inconnu refuse, rien ecrit"


@cas("A -- le validateur lit les formes du standard : casse libre, RecordSql par RecordSql, ON a la ligne")
def cas_a3():
    with Rep() as d:
        p = os.path.join(d, "zzrstest.dhsq")
        ecrire(p, ["<DictionarySql defaultDictionary=zzfdd.dhsd DataBase=DAV OverWrittenBy='zzu.dhoq'>",
                   "<RecordSql Name= ZzA>", "Public Record A5DD.dhsd MZ", "<Select>", "\tZZA.*",
                   "<From ReadOnly>", "\tZZA", "<LeftJoin>", "\tZZB AS B", "\tON B.Dos = ZZA.Dos",
                   "<Where>", "\tZZA.Dos = MZ.Dos",
                   "\tCase Sous(char x)", "\t\tEXISTS (SELECT 1 FROM ZZC C", "\t\tLEFT JOIN ZZD AS D",
                   "\t\t\tON D.Id = C.Id WHERE C.X = x)"])
        assert regles(valider(p)) == [], regles(valider(p))
        with open(p, "ab") as fh:
            fh.write(b"<RecordSql Name=ZzB>\r\nPublic Record A5DD.dhsd MZ\r\n<From>\r\n\tZZB\r\n<Where>\r\n\tZZB.Dos = MZ.Dos\r\n")
        assert ("RSQ04", 17) in regles(valider(p)), regles(valider(p))
        ecrire(p, ENTETE + ["<RecordSql Name=ZzC>", "Public Record A5DD.dhsd MZ", "<SELECT>", "\tZZA.*", "<FROM>",
                            "\tZZA", "\tzzb", "\tLEFT JOIN ZZC", "\tLEFT JOIN ZZD D ON D.Id = ZZA.Id",
                            "\tLEFT JOIN ZZE E", "\t\tON E.Id = ZZA.Id", "<WHERE>", "\tZZA.Dos = MZ.Dos",
                            "\tZZB.Id = ZZA.Id"])
        r = regles(valider(p))
        assert r == [("RSQ08", 9)], "RSQ08 sur le seul LEFT JOIN sans ON, et rien d'autre : %s" % r
        ecrire(p, ENTETE + ["<RecordSql Name=ZzD>", "Public Record A5DD.dhsd MZ", "<SELECT>", "\tZZA.*", "<FROM>",
                            "\tZZA", "\tZZF", "<WHERE>", "\tZZA.Dos = MZ.Dos"])
        r = regles(valider(p))
        assert r == [("RSQ07", len(ENTETE) + 1)], "RSQ07 sur la table du FROM jamais jointe : %s" % r
    return ("aucun faux constat sur les formes du standard ; un bloc sans SELECT, un LEFT JOIN sans ON, "
            "une table jamais jointe : vus")


@cas("#34 #568 #812 #813 -- les messages de compilation obtenus par des partenaires, non reproduits, ne "
     "s'ecrivent ni dans les pages, ni dans le message de RSQ10, ni dans les evals ; les regles restent")
def cas_messages_rapportes():
    textes = {rel: lire_page(rel) for rel in ("SKILL.md", "evals.json", "reference/recordsql-structure.md",
                                               "reference/recordsql-anti-patterns.md")}
    with open(VAL, encoding="utf-8") as fh:
        textes["scripts/validate_rsql.py"] = fh.read()
    retires = ("Erreur 30", "Type du parametre incorrect", "Erreur 28", "T000 non trouvee",
               "doit avoir l'attribut Name", "n'est jamais utilise dans les jointures", "rapportes par l'issue")
    revenus = ["%s : %s" % (rel, r) for rel, t in textes.items() for r in retires if r in t]
    assert not revenus, "message rapporte non reproduit revenu : %s" % revenus
    structure = textes["reference/recordsql-structure.md"]
    for regle in ("il est hors de la grammaire documentee (#34)", "`Case Actif()` est refuse (issue #568)",
                  "la présence de cet attribut entraîne la nécessité de donner un \"Name\" aux expressions"):
        assert regle in structure, "regle absente de la page de structure : %s" % regle
    assert "intact (issue #812)" in textes["reference/recordsql-anti-patterns.md"], "RSQ09 sans sa provenance"
    return "pages, message de RSQ10 et evals sans les messages rapportes ; regles et provenances gardees"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
