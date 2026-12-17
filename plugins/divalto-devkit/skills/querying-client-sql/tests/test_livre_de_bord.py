#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Relire le livre de bord : la page `reference/livre-de-bord.md` et le script `lire_livre_de_bord.py`.

Le livre de bord est la table SQL `M8` de la base. Ni la page qui y menait, ni l'outil qui la lit
n'existaient : a chaque diagnostic, le nom de la table, la casse des colonnes et la requete etaient
redecouverts, et deux pages d'un autre skill conseillaient un filtre de niveau qui cachait les traces
du developpeur (une trace `G3_Log_Ano(9999, ...)` arrive au niveau 2 : essai).

Hors base : le script tourne sur un `sqlcmd` SIMULE (la fonction `_sqlcmd` du module est remplacee),
qui enregistre chaque commande et rend une sortie fabriquee. Les cas verifient la requete emise (un
seul SELECT, l'ordre du standard, les filtres, aucun filtre de niveau), le decodage d'un accent, la
table absente (code 2) et l'absence de toute option d'ecriture ; puis la page, chaque affirmation lue
dans sa section. La suite contre une vraie base est `test_livre_de_bord_base.py`.

Lancer :
    py querying-client-sql/tests/test_livre_de_bord.py
"""
import importlib.util
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = os.path.join(SKILL, "scripts", "lire_livre_de_bord.py")
PAGE = os.path.join(SKILL, "reference", "livre-de-bord.md")
CONVENTIONS = os.path.join(SKILL, "reference", "sql-client-conventions.md")
ECRITURE = os.path.join(SKILL, "reference", "sql-client-ecriture.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
EVALS = os.path.join(SKILL, "evals.json")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    if not os.path.isfile(chemin):
        raise AssertionError("fichier absent : %s" % os.path.relpath(chemin, SKILL))
    with io.open(chemin, encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def plat(texte):
    return " ".join(re.sub(r"[*`]", "", texte).split())


def section(texte, debut):
    """La section `## ...` dont le titre commence par `debut`, jusqu'a la suivante ; '' si absente."""
    m = re.search(r"^## %s.*?(?=^## |\Z)" % re.escape(debut), texte, re.M | re.S)
    return m.group(0) if m else ""


def blocs_sql(texte):
    return re.findall(r"^```sql\n(.*?)^```", texte, re.M | re.S)


def module():
    if not os.path.isfile(SCRIPT):
        raise AssertionError("script absent : scripts/lire_livre_de_bord.py")
    spec = importlib.util.spec_from_file_location("lire_livre_de_bord", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def hexa(texte):
    return texte.encode("utf-16-le").hex().upper()


class Sqlcmd:
    """sqlcmd simule : enregistre chaque commande, rend une sortie selon la requete."""

    def __init__(self, table_presente=True, niveaux=((2, 3),), lignes=None, brut=None):
        self.commandes = []
        self.table_presente = table_presente
        self.niveaux = niveaux
        self.lignes = lignes or []
        self.brut = brut

    def requetes(self):
        return [c[c.index("-Q") + 1] for c in self.commandes]

    def __call__(self, cmd):
        self.commandes.append(list(cmd))
        q = cmd[cmd.index("-Q") + 1]
        if "INFORMATION_SCHEMA.TABLES" in q:
            out = "1\r\n" if self.table_presente else "0\r\n"
        elif "GROUP BY NIVALERTE" in q:
            out = "".join("%d|%d\r\n" % n for n in self.niveaux)
        else:
            out = self.brut if self.brut is not None else "".join("|".join(l) + "\r\n" for l in self.lignes)
        if isinstance(out, str):
            out = out.encode("ascii")
        return subprocess.CompletedProcess(cmd, 0, out, b"")


def ligne(m8_id, logtxt, userx="ROOT", applic="DAV", niv="2", logdh="2026-11-03T10:05:36"):
    return [str(m8_id), logdh, hexa(applic), niv, hexa(userx), hexa("1"), hexa("gtpppce000.dhop"),
            hexa("998"), "9999", hexa(logtxt)]


def lancer(argv, simu):
    """main(argv) du script sur le sqlcmd simule ; rend (code, stdout, stderr)."""
    m = module()
    m._sqlcmd = simu
    out, err = io.StringIO(), io.StringIO()
    anciens = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        code = m.main(argv)
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdout, sys.stderr = anciens
    return code, out.getvalue(), err.getvalue()


BASE = ["--server", "SRV\\INST", "--database", "BASE_TEST", "-E"]

# Definition du « filtre de niveau » : la MEME expression, copiee (un test n'importe pas un autre skill),
# dans assisting-functional-question/tests/test_livre_de_bord_niveaux.py, qui verifie que les deux copies
# sont identiques. Lue sur le texte aux blancs replies (`filtres_de_niveau`) : un filtre coupe sur deux
# lignes est vu. Formes vues : `IN (`, `NOT IN (`, `BETWEEN`, une comparaison a un nombre ou a une variable.
FILTRE_NIVEAU = re.compile(r"(?i)\bnivalerte\b[`'\"\]]?\s*(?:not\s+)?(?:in\s*\(|between\b|(?:=|<>|!=|<=|>=|<|>)\s*(?:'?-?\d|@|:\w|\?))")


def filtres_de_niveau(texte):
    return [m.group(0) for m in FILTRE_NIVEAU.finditer(" ".join(texte.split()))]


# ------------------------------------------------------------------------- le script, hors base


@cas("1. La commande sqlcmd : -S -d -E, -l borne (1 a 15), -b, -h -1, -W, -s |, -Q ; chaque requete est UN SELECT")
def cas1():
    simu = Sqlcmd(lignes=[ligne(5, "ZZTEST fin ret=0")])
    code, out, err = lancer(BASE + ["--json"], simu)
    assert code == 0, "code %r, stderr %r" % (code, err)
    assert len(simu.commandes) == 3, "trois requetes attendues (table, niveaux, lignes) : %d" % len(simu.commandes)
    for c in simu.commandes:
        assert len(c) == 16, "commande inattendue (%d elements) : %r" % (len(c), c[:-1])
        assert c[:7] == ["sqlcmd", "-S", "SRV\\INST", "-d", "BASE_TEST", "-E", "-l"], "debut de commande : %r" % c[:7]
        assert c[7].isdigit() and 1 <= int(c[7]) <= 15, "delai de connexion -l nul ou non borne : %r" % c[7]
        assert c[8:15] == ["-b", "-h", "-1", "-W", "-s", "|", "-Q"], "drapeaux de lecture : %r" % c[8:15]
        q = c[15]
        corps = q.replace("SET NOCOUNT ON;", "", 1).strip()
        assert corps.upper().startswith("SELECT"), "requete qui n'est pas un SELECT : %r" % q[:80]
        assert len(re.findall(r"(?i)\bselect\b", corps)) == 1, "plus d'un SELECT : %r" % q[:120]
        assert not re.search(r"(?i)\b(insert|update|delete|merge|truncate|drop|alter|create|exec|into)\b", corps), (
            "mot-cle d'ecriture dans la requete : %r" % q[:120])
    return "3 commandes exactes, -l %s, chacune un seul SELECT" % simu.commandes[0][7]


@cas("1 bis. executer() passe chaque requete par la garde : une ecriture est refusee (2) et sqlcmd n'est jamais lance")
def cas1bis():
    m = module()
    simu = Sqlcmd()
    m._sqlcmd = simu
    for q in ("SET NOCOUNT ON; DELETE FROM dbo.M8", "SET NOCOUNT ON; SELECT * INTO dbo.ZZ FROM dbo.M8"):
        ancien, sys.stderr = sys.stderr, io.StringIO()
        try:
            m.executer("SRV\\INST", "BASE_TEST", q, 1)
        except SystemExit as e:
            assert e.code == 2, "code %r" % e.code
        else:
            raise AssertionError("executer() laisse partir : %r" % q)
        finally:
            sys.stderr = ancien
    assert simu.commandes == [], "sqlcmd lance malgre la garde : %r" % simu.commandes
    return "2 ecritures refusees par executer(), 0 lancement de sqlcmd"


@cas("2. Ordre du standard LOGDH DESC, M8_ID DESC, limite par defaut, et AUCUN filtre de niveau")
def cas2():
    simu = Sqlcmd()
    code, out, err = lancer(BASE + ["--prefixe", "ZZ", "--applic", "DAV", "--depuis", "2026-11-03 09:00"], simu)
    assert code == 0, "code %r, stderr %r" % (code, err)
    q = simu.requetes()[-1]
    assert re.search(r"ORDER BY LOGDH DESC, M8_ID DESC\s*$", q), "ordre du standard absent : %r" % q[-80:]
    assert "TOP (50)" in q, "limite par defaut (50) absente"
    for r in simu.requetes():
        assert not filtres_de_niveau(r), "filtre de niveau dans une requete : %r" % filtres_de_niveau(r)
        assert not re.search(r"(?i)\bhaving\b", r), "HAVING dans une requete : %r" % r
    m = module()
    attendu = ("SET NOCOUNT ON; SELECT CONVERT(varchar(20), CONVERT(bigint, NIVALERTE)), COUNT(*) "
               "FROM dbo.M8 GROUP BY NIVALERTE ORDER BY NIVALERTE DESC")
    assert m.requete_niveaux("") == attendu, "compte par niveau : %r" % m.requete_niveaux("")
    return "ordre et limite poses ; ni filtre de niveau ni HAVING dans les %d requetes" % len(simu.requetes())


@cas("3. Les filtres : prefixe en hexadecimal (ni joker ni texte saisi en clair), date reecrite, application validee")
def cas3():
    simu = Sqlcmd()
    prefixe = "ZZ%_'é"
    code, out, err = lancer(BASE + ["--prefixe", prefixe, "--depuis", "2026-11-03T09:00", "--applic", "DAV"], simu)
    assert code == 0, "code %r, stderr %r" % (code, err)
    niveaux, lignes = simu.requetes()[1], simu.requetes()[2]
    attendu = "CONVERT(varbinary(4000), CONVERT(nvarchar(2000), LEFT(LOGTXT, %d))) = 0x%s" % (len(prefixe), hexa(prefixe))
    for q in (niveaux, lignes):
        assert attendu in q, "le prefixe n'est pas compare en hexadecimal UTF-16 : %r" % q[:300]
        assert prefixe not in q and "LIKE" not in q, "le prefixe saisi entre en clair, ou en LIKE : %r" % q[:300]
        assert "LOGDH >= CONVERT(datetime2, '2026-11-03T09:00:00', 126)" in q, "date non reecrite : %r" % q[:300]
        assert "APPLIC = 'DAV'" in q, "filtre application absent"
    refus = (("--depuis", "2026-13-45"), ("--depuis", "2026-02-30"), ("--applic", "DAV;DROP"),
             ("--applic", "TROPLONGAPPLIC"), ("--applic", "D'AV"), ("--limite", "0"), ("--limite", "10001"),
             ("--prefixe", ""), ("--prefixe", "x" * 201))
    for option, mauvais in refus:
        code, _, err = lancer(BASE + [option, mauvais], Sqlcmd())
        assert code == 2, "%s %r accepte (code %r)" % (option, mauvais[:20], code)
    for option, bon in (("--limite", "1"), ("--limite", "10000"), ("--prefixe", "x" * 200), ("--applic", "ABCD_123")):
        code, _, err = lancer(BASE + [option, bon], Sqlcmd())
        assert code == 0, "%s %r refuse (code %r) : %s" % (option, bon[:20], code, err[:120])
    return "prefixe 0x..., date ISO, application validee ; %d saisies refusees (2), 4 bornes acceptees" % len(refus)


@cas("3 bis. Un horodatage affiche (7 decimales) se recopie tel quel dans --depuis, et la requete le garde entier")
def cas3bis():
    affiche = "2026-10-19T11:29:21.3266667"
    code, out, err = lancer(BASE + ["--json"], Sqlcmd(lignes=[ligne(34085, "x", logdh=affiche)]))
    assert code == 0 and json.loads(out)["lignes"][0]["LOGDH"] == affiche, "horodatage affiche : %r" % out[:200]
    for saisie in (affiche, affiche.replace("T", " "), "2026-10-19 11:29:21.3"):
        simu = Sqlcmd()
        code, out, err = lancer(BASE + ["--depuis", saisie, "--json"], simu)
        attendu = saisie.replace(" ", "T")
        assert code == 0, "--depuis %r refuse (code %r) : %s" % (saisie, code, err[:120])
        assert "LOGDH >= CONVERT(datetime2, '%s', 126)" % attendu in simu.requetes()[-1], (
            "horodatage altere dans la requete : %r" % simu.requetes()[-1][-160:])
        assert json.loads(out)["filtres"]["depuis"] == attendu
    code, _, _ = lancer(BASE + ["--depuis", "2026-10-19T11:29"], Sqlcmd())
    assert code == 0, "--depuis sans secondes refuse (code %r)" % code
    for mauvais in ("2026-10-19T11:29:21.32666671", "2026-10-19 11:29:60"):
        code, _, _ = lancer(BASE + ["--depuis", mauvais], Sqlcmd())
        assert code == 2, "--depuis %r accepte (code %r)" % (mauvais, code)
    return "aller-retour de %s ; 8 decimales et 60 secondes refusees" % affiche


@cas("4. Decodage : un texte de 200 caracteres finissant par un accent sort entier et juste, en JSON ASCII")
def cas4():
    texte = "x" * 199 + "é"
    simu = Sqlcmd(lignes=[ligne(34021, texte, userx="JÉRÔME"),
                          ligne(34020, "Le processus n'est pas à l'état \"ACTIF\"")])
    code, out, err = lancer(BASE + ["--json"], simu)
    assert code == 0, "code %r, stderr %r" % (code, err)
    assert all(ord(c) < 128 for c in out), "la sortie --json n'est pas ASCII"
    d = json.loads(out)
    l0, l1 = d["lignes"]
    assert l0["LOGTXT"] == texte and len(l0["LOGTXT"]) == 200, "texte de 200 caracteres altere : %r" % l0["LOGTXT"][-5:]
    assert l0["USERX"] == "JÉRÔME", "utilisateur accentue altere : %r" % l0["USERX"]
    assert l1["LOGTXT"] == "Le processus n'est pas à l'état \"ACTIF\"", "accents alteres : %r" % l1["LOGTXT"]
    q = simu.requetes()[-1]
    assert "CONVERT(varchar(8000), CONVERT(varbinary(4000), RTRIM(CONVERT(nvarchar(2000), LOGTXT))), 2)" in q, (
        "LOGTXT n'est pas lu en hexadecimal UTF-16, blancs de fin retires")
    # Chaque garde de lecture dans SA ligne fabriquee, les autres gardes ne pouvant pas rendre 2 a sa place :
    # (a) 10 champs justes, un seul octet non ASCII, dans l'horodatage (qui n'est ni decode ni converti) ;
    juste = "|".join(ligne(34021, "texte")).encode("ascii")
    non_ascii = juste.replace(b"2026-11-03T10:05:36", b"2026-11-03T10:05:36\x82", 1)
    code, _, err = lancer(BASE + ["--json"], Sqlcmd(brut=non_ascii + b"\r\n"))
    assert code == 2 and "non ASCII" in err, "octet non ASCII dans la sortie accepte (code %r) : %r" % (code, err[:120])
    # (b) une ligne ASCII de 9 champs (le texte manque) ;
    neuf = b"|".join(juste.split(b"|")[:9])
    code, _, err = lancer(BASE + ["--json"], Sqlcmd(brut=neuf + b"\r\n"))
    assert code == 2 and "9 champ(s) au lieu de 10" in err, "ligne de 9 champs acceptee (code %r) : %r" % (code, err[:120])
    # (c) 10 champs, un hexadecimal illisible dans un texte.
    illisible = juste.replace(hexa("texte").encode("ascii"), b"ZZ", 1)
    code, _, err = lancer(BASE + ["--json"], Sqlcmd(brut=illisible + b"\r\n"))
    assert code == 2 and "texte illisible" in err, "hexadecimal illisible accepte (code %r) : %r" % (code, err[:120])
    # La page montre l'echappement que le script rend, pas le caractere lui-meme.
    echappe = json.dumps(chr(0xE9), ensure_ascii=True)[1:-1]
    p = plat(section(lire(PAGE), "6. Le script"))
    assert "accents en echappement (%s)" % echappe in p, "la page ne montre pas l'echappement %s : %r" % (
        echappe, p[p.find("--json"):][:120])
    return "200 caracteres et accents justes, JSON ASCII ; octet non ASCII, 9 champs, hexadecimal illisible : 2"


@cas("5. Table M8 absente : code 2, message qui dit de verifier --database, aucune autre requete")
def cas5():
    simu = Sqlcmd(table_presente=False)
    code, out, err = lancer(BASE, simu)
    assert code == 2, "code %r au lieu de 2" % code
    assert "M8" in err and "--database" in err, "le message ne dit pas quoi verifier : %r" % err
    assert len(simu.commandes) == 1, "le script continue apres la table absente : %d requetes" % len(simu.commandes)
    return "code 2, %r" % err.strip()[:90]


@cas("6. Les trois niveaux toujours montres et nommes, du plus critique au moins critique (3 erreur, 2 avertissement, 1 information), puis 4 question et toute autre valeur")
def cas6():
    simu = Sqlcmd(niveaux=((7, 2), (4, 1), (2, 5)))
    code, out, err = lancer(BASE + ["--json"], simu)
    assert code == 0, "code %r" % code
    p = json.loads(out)["par_niveau"]
    assert [x["nivalerte"] for x in p] == [3, 2, 1, 4, 7], "ordre ou contenu des niveaux : %r" % p
    assert [x["niveau"] for x in p] == ["erreur", "avertissement", "information", "question", None], (
        "noms des niveaux : %r" % [x["niveau"] for x in p])
    assert [x["lignes"] for x in p] == [0, 5, 0, 1, 2], "comptes par niveau : %r" % p
    assert json.loads(out)["filtres"]["niveau"] is None
    code, out, err = lancer(BASE, Sqlcmd(niveaux=((2, 3),)))
    # « du plus critique au moins critique » porte sur 3, 2, 1 seuls ; 4 et les autres viennent apres, sans rang.
    assert re.search(r"\(3, 2, 1 du plus critique au moins critique, puis les autres ; tout le filtre\) : "
                     r"NIVALERTE 3 erreur : 0 \| NIVALERTE 2 avertissement : 3 \| NIVALERTE 1 information : 0", out), (
        "sortie texte : %r" % out[:300])
    return "niveaux %s" % [(x["nivalerte"], x["niveau"]) for x in p]


@cas("6 bis. Sortie texte (le mode par defaut) : chaque ligne porte l'identifiant, l'horodatage, l'utilisateur, le programme et le texte")
def cas6bis():
    texte = "Le processus n'est pas à l'état \"ACTIF\""
    simu = Sqlcmd(niveaux=((2, 1),), lignes=[ligne(34021, texte, userx="JÉRÔME", logdh="2026-11-03T10:05:36")])
    code, out, err = lancer(BASE, simu)
    assert code == 0, "code %r, stderr %r" % (code, err)
    l = next((x for x in out.splitlines() if x.startswith("34021 |")), "")
    assert l, "ligne 34021 absente de la sortie texte : %r" % out[-300:]
    champs = [x.strip() for x in l.split(" | ")]
    assert champs[1] == "2026-11-03T10:05:36" and champs[2] == "DAV", "debut de ligne : %r" % champs[:3]
    assert champs[3] == "avertissement" and champs[4] == "niv 2", "niveau nomme et sa valeur : %r" % champs[3:5]
    assert champs[5] == "JÉRÔME" and champs[6] == "gtpppce000.dhop", "utilisateur ou programme : %r" % champs[5:7]
    assert champs[7] == "dos 998" and champs[8] == "err 9999" and champs[9] == texte, "dossier, numero ou texte : %r" % champs[7:]
    return "ligne texte complete, niveau nomme, accents justes"


@cas("6 ter. La limite atteinte se dit (tronque, et en sortie texte) ; sinon elle ne se dit pas")
def cas6ter():
    lignes = [ligne(2, "b"), ligne(1, "a")]
    code, out, _ = lancer(BASE + ["--limite", "2", "--json"], Sqlcmd(niveaux=((2, 5),), lignes=lignes))
    d = json.loads(out)
    assert d["tronque"] is True and d["lignes_du_filtre"] == 5 and d["lignes_rendues"] == 2, "tronque : %r" % d["tronque"]
    code, out, _ = lancer(BASE + ["--limite", "2"], Sqlcmd(niveaux=((2, 5),), lignes=lignes))
    assert "2 ligne(s) rendue(s) sur 5" in out and "limite 2 atteinte" in out, "sortie texte : %r" % out[:400]
    code, out, _ = lancer(BASE + ["--limite", "2", "--json"], Sqlcmd(niveaux=((2, 2),), lignes=lignes))
    assert json.loads(out)["tronque"] is False, "tronque vrai alors que tout est rendu"
    return "5 lignes, 2 rendues : tronque ; 2 sur 2 : non"


@cas("7. Aucune option d'ecriture ni de purge ; -E, --server et --database obligatoires ; la garde refuse une ecriture")
def cas7():
    m = module()
    # La liste vient du parser lui-meme : une option cachee de l'aide (`help=argparse.SUPPRESS`) y figure.
    options = {o for a in m.construire_parser()._actions for o in a.option_strings}
    attendues = {"-h", "--help", "--server", "--database", "-E", "--trusted", "--prefixe", "--depuis", "--applic",
                 "--limite", "--json"}
    assert options == attendues, "options : en trop %s, manquantes %s" % (sorted(options - attendues),
                                                                         sorted(attendues - options))
    for argv, quoi in ((["--server", "S", "--database", "B"], "-E"), (["--database", "B", "-E"], "--server"),
                       (["--server", "S", "-E"], "--database")):
        code, _, _ = lancer(argv, Sqlcmd())
        assert code == 2, "sans %s le script devait refuser (code %r)" % (quoi, code)
    for q in ("SET NOCOUNT ON; DELETE FROM dbo.M8", "SET NOCOUNT ON; SELECT 1 FROM dbo.M8; DROP TABLE dbo.M8",
              "SET NOCOUNT ON; SELECT * INTO dbo.ZZ FROM dbo.M8", "SET NOCOUNT ON; SELECT 1 -- x"):
        ancien, sys.stderr = sys.stderr, io.StringIO()
        try:
            m.refuser_si_ecriture(q)
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError("la garde laisse partir : %r" % q)
        finally:
            sys.stderr = ancien
    return "options %s ; 3 refus d'arguments ; 4 ecritures refusees par la garde" % sorted(options)


# ------------------------------------------------------------------------- la page

@cas("8. La page relie le nom du code (A5FLOG) a la table M8, en deux lectures du dictionnaire")
def cas8():
    s = plat(section(lire(PAGE), "1. Du nom"))
    for attendu in ("HFile A5DD.dhsd A5FLOG", "[BASE]", "Nom=A5flog,Livre de bord,1", "[TABLES]", "Nom=M8,0",
                    "dbo.M8", "a5rslog.dhsq"):
        assert attendu in s, "section 1 : %r absent" % attendu
    assert "deux lectures" in s, "dire que la deduction tient en deux lectures"
    return "A5FLOG -> [BASE] -> [TABLES] -> M8"


@cas("9. Les trois niveaux se lisent, nommes du plus critique au moins critique ; aucun filtre de niveau ; l'essai est cite")
def cas9():
    t = lire(PAGE)
    s = plat(section(t, "3. Les niveaux"))
    assert "les lignes de tous les niveaux se lisent" in s, "la regle n'est pas ecrite"
    # Regle : 3 erreur (le plus critique), 2 avertissement, 1 information ; 4
    # question, que la regle ne classe pas.
    rangs = [s.find(r) for r in ("| 3 | erreur -- le plus critique |", "| 2 | avertissement |",
                                 "| 1 | information -- le moins critique des trois |", "| 4 | question, sans rang")]
    assert -1 not in rangs and rangs == sorted(rangs), "table des niveaux, nommes du plus critique au moins critique : %r" % rangs
    p = plat(t)
    occurrences = [m.start() for m in re.finditer("du plus critique au moins critique", p)]
    assert occurrences, "l'ordre des niveaux n'est pas dit"
    for i in occurrences:
        assert "3, 2" in p[max(0, i - 40):i], "« du plus critique au moins critique » ne porte pas sur 3, 2, 1 seuls : %r" % (
            p[max(0, i - 60):i + 60])
    assert "Echelle : d'apres un extrait de code DIVA" in s and "architecte" not in s, "source de l'echelle, sans attribution"
    assert "Switch2 nivalerte" in s and "Case 3 MB_ICONSTOP" in s and "Case 1 MB_ICONINFORMATION" in s, "l'extrait fourni"
    assert "n'est pas dans les sources livrees" in s and "code du standard" not in s, (
        "l'extrait n'est pas dans les sources livrees : ne pas le presenter comme le code du standard")
    script = lire(SCRIPT)
    assert "d'apres un extrait de code DIVA" in script and "architecte" not in script \
        and "code du standard" not in script, ("le script doit citer l'extrait, pas un code du standard")
    assert module().NOMS_NIVEAUX == {3: "erreur", 2: "avertissement", 1: "information", 4: "question"}, (
        "le script ne nomme pas les niveaux comme la page")
    assert "ORDER BY CASE NIVALERTE WHEN 3 THEN 1 WHEN 2 THEN 2 WHEN 1 THEN 3 ELSE 4 END" in " ".join(t.split()), (
        "le compte de la page ne presente pas les niveaux du plus critique au moins critique")
    assert "NIVALERTE 2" in s and "essai" in s and "G3_Log_Ano(9999" in s, "le niveau d'une trace vient de l'essai"
    m = re.search(r"sur ses (\d+) appels, (\d+) nomment la fonction du domaine .*? et (\d+) l'alias Log_Ano sans prefixe", s)
    assert m and int(m.group(2)) + int(m.group(3)) == int(m.group(1)), (
        "le compte des appels doit separer fonction du domaine et alias, et tomber juste : %r" % (m and m.groups()))
    assert "define Log_Ano = G3_Log_Ano" in s, "dire d'ou vient l'alias (le define de l'include du domaine)"
    assert not filtres_de_niveau(t), "filtre de niveau dans la page : %r" % filtres_de_niveau(t)
    assert not filtres_de_niveau(lire(SCRIPT)), "filtre de niveau dans le script : %r" % filtres_de_niveau(lire(SCRIPT))
    for forme in ("WHERE NIVALERTE IN (1,3)", "NIVALERTE BETWEEN 2 AND 3", "WHERE NIVALERTE\n   IN (1,3)",
                  "NIVALERTE > @niv", "HAVING NIVALERTE <> 1", "`NIVALERTE IN (1,3)`"):
        assert filtres_de_niveau(forme), "la definition ne voit pas %r" % forme
    for juste in ("GROUP BY NIVALERTE ORDER BY NIVALERTE DESC", "| `NIVALERTE` | `2` |", '"NIVALERTE": 2',
                  "arrive avec `NIVALERTE` 2", "SELECT NIVALERTE, COUNT(*)"):
        assert not filtres_de_niveau(juste), "la definition refuse une forme juste : %r" % juste
    return "regle, niveaux nommes 3-2-1 (puis 4), essai cite, aucun filtre de niveau"


@cas("10. L'ordre du standard, RTRIM, le prefixe sensible a la casse, la date -- dans la requete de la page")
def cas10():
    t = lire(PAGE)
    s = section(t, "4. Lire")
    q = " ".join(" ".join(blocs_sql(s)).split())
    assert "ORDER BY LOGDH DESC, M8_ID DESC" in q, "ordre du standard absent de la requete"
    assert "RTRIM(LOGTXT)" in q and "RTRIM(USERX)" in q, "RTRIM absent"
    assert "LOGTXT LIKE '" in q and "LOGDH >= '" in q, "filtres par prefixe et par date absents"
    p = plat(s)
    assert "sensible a la casse" in p and "meme avec sqlcmd -W" in p, "casse et blancs de fin"
    module_ = module()
    assert module_.ORDRE == "LOGDH DESC, M8_ID DESC", "le script ne suit pas l'ordre de la page"
    return "requete et script dans l'ordre du standard"


@cas("11. La colonne de l'utilisateur est USERX : page, conventions et SKILL.md ; aucun SQL livre n'ecrit USER")
def cas11():
    p = plat(section(lire(PAGE), "5. La colonne"))
    assert "USERX" in p and "fonction SQL Server" in p and "sans message" in p, "section 5 de la page"
    c = lire(CONVENTIONS)
    sc = plat(section(c, "1. MAJUSCULES"))
    assert "Exception mesuree" in sc and "USERX" in sc and "30 tables" in sc, "exception absente des conventions"
    assert "INFORMATION_SCHEMA.COLUMNS" in sc and "COLUMN_NAME IN ('USER', 'USERX')" in sc, "verification absente"
    assert "Seul ce cas est mesure" in sc, "ne pas generaliser a d'autres mots reserves"
    k = plat(lire(SKILL_MD))
    assert re.search(r"1\. MAJUSCULES\..*Exception mesuree.*USERX", k), "SKILL.md, convention 1 : exception absente"
    for page in (PAGE, CONVENTIONS, ECRITURE):
        for b in blocs_sql(lire(page)):
            sans_litteraux = re.sub(r"'[^']*'", "''", b)
            assert not re.search(r"(?<![\w.])USER(?![\w(])", sans_litteraux), "USER comme colonne : %r" % b[:200]
    return "USERX dans les trois pages, aucun USER en SQL"


@cas("12. La purge est decrite par le gabarit DELETE, pas outillee ; aucun repli ISAM ; aucun nombre de lignes")
def cas12():
    t = lire(PAGE)
    s = plat(section(t, "8. Purger"))
    assert "n'est pas outillee" in s and "gabarit DELETE" in s and "[sql-client-ecriture.md](sql-client-ecriture.md)" in s
    assert "jamais le niveau" in s
    assert os.path.isfile(ECRITURE)
    for f in (PAGE, SCRIPT):
        assert not re.search(r"(?i)isam|\.dhfi|reading-isam-files", lire(f)), "repli ISAM dans %s" % os.path.basename(f)
    assert not re.search(r"\d[\d ]*\s+lignes?\b", t), "un nombre de lignes dans la page (la base vit)"
    for motif in (r"[A-Za-z]:[\\/]", r"\\\\[A-Za-z0-9]", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"):
        for f in (PAGE, SCRIPT):
            assert not re.search(motif, lire(f)), "trace de poste (%s) dans %s" % (motif, os.path.basename(f))
    return "purge decrite, ni ISAM, ni compte de lignes, ni trace de poste"


@cas("13. Le skill se declenche sur « relis le livre de bord » : description, sommaire, eval")
def cas13():
    texte = lire(SKILL_MD)
    entete = texte.split("---\n")[1]
    d = " ".join(entete.split("description:", 1)[1].replace(">-", "", 1).split())
    assert "livre de bord" in d and "M8" in d and "traces de mon test" in d, "la description ne declenche pas : %r" % d[:200]
    assert len(d) <= 1024, "description trop longue : %d" % len(d)
    assert ": " not in d, "la description porte « : »"
    s = section(texte, "Quand l'utiliser")
    assert "[reference/livre-de-bord.md](reference/livre-de-bord.md)" in s, "le sommaire ne mene pas a la page"
    evals = json.loads(lire(EVALS))
    assert any("livre de bord" in e.get("query", "") for e in evals), "aucun eval sur la relecture du livre de bord"
    return "description %d car., sommaire, eval" % len(d)


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:400]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
