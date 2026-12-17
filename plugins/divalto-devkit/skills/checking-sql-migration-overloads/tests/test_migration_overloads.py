#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du skill `checking-sql-migration-overloads`.

Le skill LIT des sources standard (scripts SQL, `installationSql.txt`) et en ECRIT des copies
corrigees. Un script mal corrige fait echouer une migration de base de donnees chez un client :
les cas travaillent donc sur de faux fichiers construits en repertoire temporaire, sans
jamais toucher un dossier d'objets reel.

Ce que ces cas gardent, et pourquoi :

- **Les natures et leurs defauts** (cas 1) : `''` pour l'alphanumerique, `0` pour le numerique,
  le tableau `base*K` en K colonnes -- c'est la valeur ecrite dans le SQL du client.
- **Le dico de surcharge** (cas 2, 3) : seuls les overlays `[TABLEU]`, seule la zone `u`, la
  colonne SQL = NOM du champ en MAJUSCULES, jamais son `NomOdbc`. Un dico complet pris pour un overlay
  melangerait champs standard et specifiques.
- **Le plan de migration** (cas 5 a 8) : chemin BFS, auto-boucles ignorees, ordre
  d'execution, base decisionnelle exclue. La graphie des versions MELANGE majuscules et
  minuscules (`X.9` puis `x.10`) : le chemin et l'ordre doivent l'ignorer (cas 6, 7).
- **La correction ne detruit jamais le standard** (cas 11, 12) : copies ecrites a part,
  source intacte, encodage CP1252 et fins de ligne CRLF conserves -- et refus net si la
  destination EST la source.
- **Une correction qu'on ne sait pas faire se dit** (cas 13, 14, 15) : INSERT a plusieurs
  tuples, instruction sans `;` final, `insert ... select`, sans liste de colonnes -> revue
  manuelle, jamais un script reecrit de travers ni un cas passe sous silence.
- **La boucle se ferme** (cas 16) : un script corrige, re-controle, ne plante plus.
- **La hierarchie des zones u** (cas 25 a 29) : une sous-zone (`Ut020_dav`) appartient a la
  table de sa zone RACINE (`T020`), lue dans le dico complet du MEME module ; un champ masque
  SQL (4e parametre de `Flags=`) n'est pas une colonne ; la colonne porte le NOM du champ, et
  un tableau donne une colonne par indice, nommee d'apres le champ qui porte la valeur.

Lancer :
    py checking-sql-migration-overloads/tests/test_migration_overloads.py
"""
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
sys.path.insert(0, SCRIPTS)

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


# --------------------------------------------------------------------------- fixtures

OVERLAY = """[CHAMP]
Nom=vil2,Ville abrege,1
Nature=50
[CHAMP]
Nom=Avoir,Avoir,1
Nature=10,2
[CHAMP]
Nom=TstTab,Tableau,1
Nature=1,0*4
[CHAMP]
Nom=DatCrea,Date creation,1
Nature=D8
[CHAMP]
Nom=Libelle,Libelle,1
Nature=30
NomOdbc=LibSql
[CHAMP]
Nom=DhMaj,Maj,1
Nature=DH
[CHAMPR]
nom=UA5Adr
[CHAMPL]
Nom=vil2,1,0,0,N,1
Nom=Avoir,1,0,0,N,1
[/CHAMPL]
nom=Umuser
[CHAMPL]
Nom=Conf,1,0,0,N,1
Nom=TstTab,1,0,0,N,1
Nom=Libelle,1,0,0,N,1
Nom=DatCrea,1,0,0,N,1
Nom=DhMaj,1,0,0,N,1
[/CHAMPL]
nom=XPasUneZoneU
[CHAMPL]
Nom=vil2,1,0,0,N,1
[/CHAMPL]
[/CHAMPR]
[TABLEU]
Nom=A5Adr,Enregistrement adresse,1
[TABLEU]
Nom=mUser,Utilisateur,1
""".replace("\n", "\r\n")

DICO_COMPLET = """[CHAMP]
Nom=Standard,Champ standard,1
Nature=20
[TABLE]
Nom=GtStd,Table standard,1
""".replace("\n", "\r\n")

# Graphie MELANGEE : le chemin dit `x.10`, la section de scripts dit `X.10`.
INSTALLATION_SQL = "\r\n".join([
    "<COMMENTAIRE>Chemins de migration",
    "<DE>7.5b<VERS>X.2",
    "<DE>X.2b<VERS>X.3",
    "<DE>X.3<VERS>X.3",
    "<DE>X.3<VERS>x.10",
    "<DE>x.10<VERS>x.13",
    "<COMMENTAIRE>Version X.3",
    "<ORDRE>2<VERSION>X.3<SCRIPT>b.sql<COMMENTAIRE>MODULE B",
    "<ORDRE>1<VERSION>X.3<SCRIPT>a.sql<COMMENTAIRE>MODULE A",
    "<COMMENTAIRE>Version x.10 (transition)",
    "<ORDRE>1<VERSION>X.10<SCRIPT>c.sql<COMMENTAIRE>REGLEMENT",
    "<COMMENTAIRE>Version x.13",
    "<ORDRE>1<VERSION>x.13<SCRIPT>d.sql<COMMENTAIRE>STOCK",
    "<COMMENTAIRE>BASE DECISIONNEL",
    "<COMMENTAIRE>Version x.13",
    "<ORDRE>1<VERSION>x.13<SCRIPT>dec.sql<COMMENTAIRE>BI",
    "",
])

IMPLICITE = ("[cheminStd]\r\n/sources/v2019_erpX2b_sp212c/\r\n"
             "/objets/v2019_erpX2b_sp212c/\r\n/fichiers/v2019_erpX2b_sp212c/\r\n")

# Accent : octet 0xE9 en CP1252.
RISKY = "\r\n".join([
    "<execute>",
    "-- fixture migration",
    "insert into A5Adr (CEBIN, DOS, LIBELLE) values (1, '\xe9', 'x');",
    "insert into dbo.[mUser] (Nom) values ('a');",
    "insert into T999 (X) values (1);",
    "</execute>",
    "",
])
MANUAL = "\r\n".join([
    "insert into A5Adr values (1, 2, 3);",
    "insert into A5Adr (CEBIN) select CEBIN from AUTRE;",
    "",
])
MULTI = "insert into A5Adr (CEBIN) values (1),(2);\r\n"
NOSEMI = "insert into A5Adr (CEBIN) values (1)\r\nGO\r\n"


class Tmp(object):
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix="sqlmig_")
        return self.d

    def __exit__(self, *a):
        shutil.rmtree(self.d, ignore_errors=True)


def ecrire(chemin, texte, enc="cp1252"):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with io.open(chemin, "wb") as f:
        f.write(texte.encode(enc))
    return chemin


def lire(chemin):
    with io.open(chemin, "rb") as f:
        return f.read()


def monde(r):
    """Cree dico/ (overlay + dico complet), std/ (scripts), erpdivalto/installationSql.txt."""
    dico = os.path.join(r, "projet", "fichiers")
    ecrire(os.path.join(dico, "a5ddu.dhsd"), OVERLAY)
    ecrire(os.path.join(dico, "gtfdd.dhsd"), DICO_COMPLET)
    std = os.path.join(r, "std")
    ecrire(os.path.join(std, "risky.sql"), RISKY)
    ecrire(os.path.join(std, "manual.sql"), MANUAL)
    ecrire(os.path.join(std, "multi.sql"), MULTI)
    ecrire(os.path.join(std, "nosemi.sql"), NOSEMI)
    inst = ecrire(os.path.join(r, "projet", "migration", "erpdivalto", "installationSql.txt"),
                   INSTALLATION_SQL)
    impl = ecrire(os.path.join(r, "projet", "implicitesclient.txt"), IMPLICITE)
    return {"dico": dico, "std": std, "inst": inst, "impl": impl,
            "projet": os.path.join(r, "projet")}


def run(script, *args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)


def js(p):
    return json.loads(p.stdout)


def rapport(r, m, scripts):
    """Fabrique plan + rapport JSON pour une liste de scripts de std/."""
    plan = os.path.join(r, "plan.json")
    with io.open(plan, "w", encoding="utf-8") as f:
        json.dump({"scripts": [{"version": "x.13", "ordre": i + 1, "script": s, "comment": ""}
                               for i, s in enumerate(scripts)]}, f)
    out = os.path.join(r, "rapport.json")
    p = run("check_overloads.py", "--plan", plan, "--objets-std", m["std"],
            "--dico-dir", m["dico"], "--json-out", out)
    return p, out


# --------------------------------------------------------------------------- cas

@cas("1. natures -> defaut SQL : '' alpha, 0 numerique/date/heure, DH incertain, tableau en K")
def t_natures():
    n = importlib.import_module("nature_to_size")
    d = n.default_value_for_nature
    assert (d("20")["default"], d("20")["confident"]) == ("''", True)
    assert d("10,2")["default"] == "0" and d("13,D0")["default"] == "0"
    assert d("D8")["default"] == "0" and d("H6")["default"] == "0"
    assert (d("DH")["default"], d("DH")["confident"]) == ("''", False)
    tab = d("1,0*4")
    assert tab["occurrences"] == 4 and tab["default"] == "0"
    assert d("n'importe quoi")["default"] is None and d(None)["default"] is None
    assert n.nature_to_size("0") is None


@cas("2. dico de surcharge : zone u seule, MAJUSCULES, nom du champ (pas NomOdbc), tableau expanse, nature inconnue")
def t_dico():
    c = importlib.import_module("check_overloads")
    tables = c.parse_surcharge_dico(OVERLAY.replace("\r\n", "\n"))
    assert sorted(tables) == ["A5ADR", "MUSER"], sorted(tables)
    assert tables["A5ADR"]["table"] == "A5Adr" and tables["MUSER"]["table"] == "mUser"
    a5 = {x["sql_col"]: x for x in tables["A5ADR"]["columns"]}
    assert sorted(a5) == ["AVOIR", "VIL2"], "le conteneur XPasUneZoneU doit etre ignore"
    assert a5["VIL2"]["default"] == "''" and a5["AVOIR"]["default"] == "0"
    mu = {x["sql_col"]: x for x in tables["MUSER"]["columns"]}
    assert "LIBELLE" in mu and "LIBSQL" not in mu, "la colonne SQL porte le nom du champ, pas son NomOdbc"
    assert [k for k in mu if k.startswith("TSTTAB")] == ["TSTTAB_%04d" % i for i in (1, 2, 3, 4)]
    assert mu["DATCREA"]["default"] == "0"
    assert (mu["DHMAJ"]["default"], mu["DHMAJ"]["default_confident"]) == ("''", False)
    assert (mu["CONF"]["default"], mu["CONF"]["default_confident"]) == (None, False), \
        "un champ sans bloc [CHAMP] a un type indecodable"


@cas("3. un dico complet (sans [TABLEU]) est ignore et signale")
def t_dico_complet():
    with Tmp() as r:
        m = monde(r)
        c = importlib.import_module("check_overloads")
        carte, ignores = c.merge_dicos([os.path.join(m["dico"], "a5ddu.dhsd"),
                                        os.path.join(m["dico"], "gtfdd.dhsd")])
        assert ignores == ["gtfdd.dhsd"] and "GTSTD" not in carte


@cas("4. INSERT : schema et crochets retires, casse ignoree, trois verdicts")
def t_inserts():
    c = importlib.import_module("check_overloads")
    carte = c.parse_surcharge_dico(OVERLAY.replace("\r\n", "\n"))
    sql = ("insert into dbo.[mUser] (nom) values (1);\n"
           "insert into A5ADR values (1);\n"
           "insert into a5adr (CEBIN, vil2, AVOIR) values (1, '', 0);\n"
           "insert into AUTRE (x) values (1);\n")
    ins = c.find_inserts(sql)
    verdicts = [(i["table"], c.check_insert(i, carte)["verdict"]) for i in ins]
    assert verdicts == [("MUSER", "plante"), ("A5ADR", "plante_sans_colonnes"),
                        ("A5ADR", "ok"), ("AUTRE", "ok")], verdicts
    assert [i["line"] for i in ins] == [1, 2, 3, 4]


@cas("5. plan : chemin BFS, scripts ordonnes par version puis ordre, base decisionnelle exclue/incluse")
def t_plan():
    with Tmp() as r:
        m = monde(r)
        p = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13",
                "--implicite", m["impl"])
        assert p.returncode == 0, p.stderr
        plan = js(p)
        assert plan["origin"] == "X.2b" and plan["origin_pack_token"] == "erpX2b"
        assert plan["origin_source"] == "implicite"
        assert plan["path"] == ["X.2b", "X.3", "x.10", "x.13"], plan["path"]
        assert plan["versions_to_pass"] == ["X.3", "x.10", "x.13"]
        noms = [s["script"] for s in plan["scripts"]]
        assert sorted(noms) == ["a.sql", "b.sql", "c.sql", "d.sql"], noms
        assert noms.index("a.sql") == 0 and noms.index("b.sql") == 1  # `ordre` dans la version
        assert [s["script"] for s in plan["decisionnel_scripts"]] == ["dec.sql"]
        assert any("A CONFIRMER" in w for w in plan["warnings"]), plan["warnings"]
        assert any("BASE DECISIONNEL" in w for w in plan["warnings"])
        p2 = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13",
                 "--from", "X.2b", "--include-decisionnel")
        assert js(p2)["origin_source"] == "argument" and js(p2)["origin_pack_token"] is None
        assert js(p2)["warnings"] == [] or not any("A CONFIRMER" in w for w in js(p2)["warnings"])
        assert [s["script"] for s in js(p2)["decisionnel_scripts"]] == ["dec.sql"]
        out = os.path.join(r, "sous", "dossier", "plan.json")
        run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13",
            "--from", "X.2b", "--out", out)
        assert json.loads(lire(out).decode("utf-8"))["found_path"] is True


@cas("6. plan : --from / --to ne dependent pas de la casse (X.13 == x.13)")
def t_plan_casse():
    with Tmp() as r:
        m = monde(r)
        p = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "X.13",
                "--from", "x.2b")
        assert p.returncode == 0, (p.returncode, p.stdout)
        plan = js(p)
        assert plan["found_path"] is True
        assert plan["path"] == ["X.2b", "X.3", "x.10", "x.13"], plan["path"]


@cas("7. plan : l'ordre des scripts suit le chemin meme si <VERSION> est ecrit en autre casse")
def t_plan_ordre_casse():
    with Tmp() as r:
        m = monde(r)
        p = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13",
                "--from", "X.2b")
        scripts = [s["script"] for s in js(p)["scripts"]]
        # c.sql porte `<VERSION>X.10` alors que le chemin dit `x.10`
        assert scripts == ["a.sql", "b.sql", "c.sql", "d.sql"], scripts


@cas("8. plan : exit 2 sans chemin, exit 1 sans origine, exit 1 sans token erpX")
def t_plan_erreurs():
    with Tmp() as r:
        m = monde(r)
        p = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13",
                "--from", "X.99")
        assert p.returncode == 2, (p.returncode, p.stderr)
        assert js(p)["found_path"] is False
        assert any("Aucun chemin" in w for w in js(p)["warnings"])
        p = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13")
        assert p.returncode == 1 and "--from" in p.stderr, p.stderr
        vide = ecrire(os.path.join(r, "projet", "implicitesvide.txt"), "[cheminStd]\r\n/x/\r\n")
        p = run("build_migration_plan.py", "--installation-sql", m["inst"], "--to", "x.13",
                "--implicite", vide)
        assert p.returncode == 1 and "erpX" in p.stderr, p.stderr
        p = run("build_migration_plan.py", "--installation-sql", os.path.join(r, "absent.txt"),
                "--to", "x.13", "--from", "X.2b")
        assert p.returncode == 1 and "Traceback" not in p.stderr, p.stderr


@cas("9. detection : exit 3 si risque, rapports ecrits, script absent signale, exit 0 sinon")
def t_detection():
    with Tmp() as r:
        m = monde(r)
        plan = os.path.join(r, "plan.json")
        with io.open(plan, "w", encoding="utf-8") as f:
            json.dump({"scripts": [
                {"version": "x.13", "ordre": 1, "script": "risky.sql", "comment": ""},
                {"version": "x.13", "ordre": 2, "script": "fantome.sql", "comment": ""}]}, f)
        md = os.path.join(r, "out", "rapport.txt")
        jo = os.path.join(r, "out", "rapport.json")
        p = run("check_overloads.py", "--plan", plan, "--objets-std", m["std"],
                "--dico-dir", m["dico"], "--out", md, "--json-out", jo)
        assert p.returncode == 3, (p.returncode, p.stderr)
        rap = js(p)
        s = rap["summary"]
        assert (s["scripts_found"], s["scripts_missing"]) == (1, 1), s
        assert s["inserts_risk"] == 2 and s["tables_overloaded"] == 2, s
        assert s["low_confidence_defaults"] is True
        assert any("fantome.sql" in w for w in rap["warnings"]), rap["warnings"]
        assert any("gtfdd.dhsd" in w for w in rap["warnings"]), "dico complet non signale"
        assert json.loads(lire(jo).decode("utf-8")) == rap
        texte = lire(md).decode("utf-8")
        assert "risky.sql" in texte and "VIL2 = ''" in texte and "AVOIR = 0" in texte
        assert "⚠" in texte, "le defaut incertain doit porter le marqueur"
        # un script sans risque -> exit 0
        ok = ecrire(os.path.join(r, "ok.sql"), "insert into AUTRE (x) values (1);\r\n")
        p = run("check_overloads.py", "--script", ok, "--dico-dir", m["dico"])
        assert p.returncode == 0, p.stderr
        p = run("check_overloads.py", "--script", ok)
        assert p.returncode == 1 and "--dico" in p.stderr
        p = run("check_overloads.py", "--dico-dir", m["dico"])
        assert p.returncode == 1


@cas("10. correction en dry-run : rien d'ecrit, stdout = JSON pur, diff sur stderr")
def t_dryrun():
    with Tmp() as r:
        m = monde(r)
        p, rapp = rapport(r, m, ["risky.sql"])
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out)
        assert f.returncode == 0, f.stderr
        assert not os.path.exists(out), "le dry-run a ecrit"
        recap = js(f)  # leve si stdout n'est pas du JSON pur
        assert recap["applied"] is False and recap["files"][0]["inserts_corriges"] == 2
        assert recap["files"][0]["written"] is False
        assert "+++ b/risky.sql" in f.stderr and "VIL2" in f.stderr, f.stderr


@cas("11. correction --apply : copies a part, source intacte, CP1252 + CRLF + balises conserves")
def t_apply():
    with Tmp() as r:
        m = monde(r)
        avant = lire(os.path.join(m["std"], "risky.sql"))
        p, rapp = rapport(r, m, ["risky.sql"])
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out,
                "--apply")
        assert f.returncode == 0, f.stderr
        assert lire(os.path.join(m["std"], "risky.sql")) == avant, "le standard a ete modifie"
        brut = lire(os.path.join(out, "risky.sql"))
        assert b"\xe9" in brut and b"\xc3\xa9" not in brut, "encodage CP1252 perdu"
        assert brut.count(b"\r\n") == avant.count(b"\r\n"), "fins de ligne CRLF alterees"
        assert b"\n" not in brut.replace(b"\r\n", b""), "LF nu introduit"
        texte = brut.decode("cp1252")
        assert texte.startswith("<execute>") and "</execute>" in texte
        assert ("insert into A5Adr (CEBIN, DOS, LIBELLE, VIL2, AVOIR) "
                "values (1, '\xe9', 'x', '', 0);") in texte, texte
        assert "insert into dbo.[mUser] (Nom, CONF, TSTTAB_0001, TSTTAB_0002, TSTTAB_0003, " \
               "TSTTAB_0004, LIBELLE, DATCREA, DHMAJ) values ('a', '', 0, 0, 0, 0, '', 0, '');" in texte, texte
        assert "insert into T999 (X) values (1);" in texte, "une table non surchargee a ete touchee"
        recap = js(f)
        assert recap["files"][0]["written"] is True
        assert any("MUSER.CONF" in x for x in recap["files"][0]["defauts_incertains"])
        assert any("MUSER.DHMAJ" in x for x in recap["files"][0]["defauts_incertains"])


@cas("12. correction : refus net si la destination EST la source (le standard ne s'ecrase jamais)")
def t_dest_egale_source():
    with Tmp() as r:
        m = monde(r)
        avant = lire(os.path.join(m["std"], "risky.sql"))
        p, rapp = rapport(r, m, ["risky.sql"])
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", m["std"],
                "--apply")
        assert f.returncode != 0, "la correction a accepte d'ecrire dans le dossier du standard"
        assert "Traceback" not in f.stderr and f.stderr.strip(), f.stderr
        assert lire(os.path.join(m["std"], "risky.sql")) == avant, "le standard a ete ecrase"


@cas("13. INSERT a plusieurs tuples : revue manuelle, script non reecrit de travers")
def t_multi_tuples():
    with Tmp() as r:
        m = monde(r)
        p, rapp = rapport(r, m, ["multi.sql"])
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out,
                "--apply")
        assert f.returncode == 0, f.stderr
        fic = js(f)["files"][0]
        assert fic["inserts_corriges"] == 0 and fic["written"] is False, fic
        assert not os.path.exists(os.path.join(out, "multi.sql")), \
            "un INSERT a plusieurs tuples a ete reecrit (une seule des lignes aurait les valeurs)"
        assert fic["revue_manuelle"] and fic["revue_manuelle"][0]["table"] == "A5ADR", fic


@cas("14. INSERT sans `;` final : signale en revue manuelle, pas passe sous silence")
def t_sans_point_virgule():
    with Tmp() as r:
        m = monde(r)
        p, rapp = rapport(r, m, ["nosemi.sql"])
        assert p.returncode == 3, "la detection doit voir le risque"
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"],
                "--out-dir", os.path.join(r, "corriges"), "--apply")
        fic = js(f)["files"][0]
        assert fic["inserts_corriges"] == 0
        assert fic["revue_manuelle"], "un risque detecte et non corrige doit etre liste : " + str(fic)
        assert fic["revue_manuelle"][0]["line"] == 1


@cas("15. sans liste de colonnes : revue manuelle, jamais reecrit (l'insert ... select, lui, est corrige)")
def t_manuel():
    with Tmp() as r:
        m = monde(r)
        p, rapp = rapport(r, m, ["manual.sql"])
        assert p.returncode == 3
        verdicts = [i["verdict"] for i in json.loads(lire(rapp).decode("utf-8"))["scripts"][0]["inserts"]]
        assert verdicts == ["plante_sans_colonnes", "plante"], verdicts
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out,
                "--apply")
        fic = js(f)["files"][0]
        assert fic["inserts_corriges"] == 1 and fic["written"] is True, fic
        assert len(fic["revue_manuelle"]) == 1, fic["revue_manuelle"]
        man = fic["revue_manuelle"][0]
        assert "sans liste" in man["reason"] and man["line"] == 1, man
        assert "VIL2" in man["colonnes"] and "AVOIR" in man["colonnes"], man
        res = lire(os.path.join(out, "manual.sql")).decode("cp1252")
        assert res == ("insert into A5Adr values (1, 2, 3);\r\n"
                       "insert into A5Adr (CEBIN, VIL2, AVOIR) select CEBIN, '', 0 from AUTRE;\r\n"), res


@cas("16. boucle fermee : un script corrige, re-controle, ne plante plus")
def t_boucle():
    with Tmp() as r:
        m = monde(r)
        p, rapp = rapport(r, m, ["risky.sql"])
        assert p.returncode == 3
        out = os.path.join(r, "corriges")
        run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out, "--apply")
        p2 = run("check_overloads.py", "--script", os.path.join(out, "risky.sql"),
                 "--dico-dir", m["dico"])
        assert p2.returncode == 0, p2.stdout
        assert js(p2)["summary"]["inserts_risk"] == 0


@cas("17. preflight : detecte implicite / dico / installationSql, bloque sans dico")
def t_preflight():
    with Tmp() as r:
        m = monde(r)
        p = run("_preflight.py", "--project", m["projet"])
        assert p.returncode == 0, p.stdout
        d = js(p)
        assert d["blocking"] is False
        det = d["detected"]
        assert det["origin_version"] == "X.2b" and det["origin_pack_token"] == "erpX2b"
        assert det["dico_dir"].endswith("fichiers") and det["installation_sql"].endswith("installationSql.txt")
    with Tmp() as r:
        os.makedirs(os.path.join(r, "projet"))
        p = run("_preflight.py", "--project", r)
        assert p.returncode == 1 and js(p)["blocking"] is True
        names = {c["name"]: c["ok"] for c in js(p)["checks"]}
        assert names["dico_surcharge"] is False and names["implicite"] is False


@cas("18. detection : commentaires et chaines ignores, numeros de ligne conserves")
def t_commentaires():
    c = importlib.import_module("check_overloads")
    carte = c.parse_surcharge_dico(OVERLAY.replace("\r\n", "\n"))
    sql = ("-- insert into A5Adr (CEBIN) values (1);\n"
           "/* insert into A5Adr (CEBIN) values (2);\n"
           "   insert into A5Adr (CEBIN) values (3); */\n"
           "insert into A5Adr (CEBIN) values (4); -- insert into A5Adr (X) values (5);\n"
           "update T set c = 'insert into A5Adr (CEBIN) values (6);' where 1 = 1;\n"
           "insert into A5Adr (CEBIN, DOS) values ('--', 'x'); /* fin */ insert into A5Adr (CEBIN) values (7);\n")
    ins = c.find_inserts(sql)
    assert [i["line"] for i in ins] == [4, 6, 6], [(i["table"], i["line"]) for i in ins]
    assert [sorted(i["cols"]) for i in ins] == [["CEBIN"], ["CEBIN", "DOS"], ["CEBIN"]]
    verdicts = [c.check_insert(i, carte)["verdict"] for i in ins]
    assert verdicts == ["plante", "plante", "plante"], verdicts


@cas("19. correction : un INSERT en commentaire n'est pas touche, une chaine contenant `);` ne coupe pas le tuple")
def t_commentaires_correction():
    with Tmp() as r:
        m = monde(r)
        texte = ("-- insert into A5Adr (CEBIN) values (1);\r\n"
                 "/* insert into A5Adr (CEBIN) values (2); */\r\n"
                 "-- insert into A5Adr (CEBIN) select 1;\r\n"
                 "/* insert into A5Adr values (1, 2); */\r\n"
                 "insert into A5Adr (CEBIN, DOS) values (3, 'a);b');\r\n")
        ecrire(os.path.join(m["std"], "comm.sql"), texte)
        p, rapp = rapport(r, m, ["comm.sql"])
        assert js(p)["summary"]["inserts_risk"] == 1, js(p)["summary"]
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out, "--apply")
        assert f.returncode == 0, f.stderr
        fic = js(f)["files"][0]
        assert fic["inserts_corriges"] == 1 and fic["revue_manuelle"] == [], fic
        res = lire(os.path.join(out, "comm.sql")).decode("cp1252")
        assert res == ("-- insert into A5Adr (CEBIN) values (1);\r\n"
                       "/* insert into A5Adr (CEBIN) values (2); */\r\n"
                       "-- insert into A5Adr (CEBIN) select 1;\r\n"
                       "/* insert into A5Adr values (1, 2); */\r\n"
                       "insert into A5Adr (CEBIN, DOS, VIL2, AVOIR) values (3, 'a);b', '', 0);\r\n"), res


@cas("20. correction : les INSERT d'une table NON surchargee ressortent identiques a l'octet (litteraux, commentaires)")
def t_non_surcharge_intact():
    # Defaut vu en test reel : apres le premier INSERT corrige, les litteraux et les commentaires
    # des INSERT suivants (tables non surchargees) etaient blanchis par le masque. Le SQL restait
    # valide, la boucle de re-controle restait verte -- et les DONNEES inserees etaient fausses.
    with Tmp() as r:
        m = monde(r)
        suite = ("insert into T999 (CODE, LIB, NB) values ('DEMO', 'Ordre n\xb0 $1 ; (suite)', 2); /* garde */\r\n"
                 "insert into T999 (CODE, LIB) values ('*09240', 'a'); -- fin\r\n"
                 "insert into T999 (CODE) values (1 /* un */);\r\n"
                 "insert into A5Adr (CEBIN, VIL2, AVOIR) values ('DEMO', 'a', 0); /* complet */\r\n"
                 "insert into A5Adr (CEBIN) values ('a'),('b'); -- plusieurs tuples\r\n")
        ecrire(os.path.join(m["std"], "suite.sql"),
               "insert into A5Adr (CEBIN) values (1);\r\n" + suite)
        p, rapp = rapport(r, m, ["suite.sql"])
        assert js(p)["summary"]["inserts_risk"] == 2, js(p)["summary"]  # + le multi-tuples
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out, "--apply")
        assert f.returncode == 0, f.stderr
        res = lire(os.path.join(out, "suite.sql")).decode("cp1252")
        assert res == ("insert into A5Adr (CEBIN, VIL2, AVOIR) values (1, '', 0);\r\n" + suite), res


@cas("21. INSERT sans INTO et identifiants entre guillemets reconnus (angle mort mesure sur le standard)")
def t_sans_into():
    # Mesure en test reel sur les 1310 scripts du pack std : 99 `INSERT T (cols)` SANS `INTO`
    # (T-SQL valide) et 4 `INSERT INTO "T" ("COL", ...)` n'etaient pas reconnus. Aucun ne visait une
    # table surchargee ce jour-la ; un partenaire qui surchargerait MWIDGET passait entre les mailles.
    c = importlib.import_module("check_overloads")
    carte = c.parse_surcharge_dico(OVERLAY.replace("\r\n", "\n"))
    sql = ("IF 1 = 0 INSERT A5Adr (CEBIN) values (1);\n"
           "INSERT INTO \"A5ADR\" (\"CEBIN\", \"VIL2\", \"AVOIR\") values (1, '', 0);\n"
           "INSERT A5Adr values (1, 2, 3);\n"
           "CREATE TRIGGER t ON A5Adr FOR INSERT AS\n"
           "BEGIN\n"
           "  SELECT INSERTED.CEBIN FROM INSERTED\n"
           "END\n")
    ins = c.find_inserts(sql)
    assert [(i["table"], i["line"]) for i in ins] == [("A5ADR", 1), ("A5ADR", 2), ("A5ADR", 3)], \
        [(i["table"], i["line"]) for i in ins]
    verdicts = [c.check_insert(i, carte)["verdict"] for i in ins]
    assert verdicts == ["plante", "ok", "plante_sans_colonnes"], verdicts
    with Tmp() as r:
        m = monde(r)
        ecrire(os.path.join(m["std"], "sansinto.sql"),
               "IF 1 = 0 INSERT A5Adr (CEBIN) values ('a');\r\n"
               "INSERT INTO \"A5ADR\" (\"CEBIN\") values ('b');\r\n"
               "INSERT INTO \"A5ADR\" (\"CEBIN\", \"VIL2\") values ('c', 'x');\r\n")
        p, rapp = rapport(r, m, ["sansinto.sql"])
        assert js(p)["summary"]["inserts_risk"] == 3, js(p)["summary"]
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out, "--apply")
        assert f.returncode == 0, f.stderr
        res = lire(os.path.join(out, "sansinto.sql")).decode("cp1252")
        assert res == ("IF 1 = 0 INSERT A5Adr (CEBIN, VIL2, AVOIR) values ('a', '', 0);\r\n"
                       "INSERT INTO \"A5ADR\" (\"CEBIN\", VIL2, AVOIR) values ('b', '', 0);\r\n"
                       "INSERT INTO \"A5ADR\" (\"CEBIN\", \"VIL2\", AVOIR) values ('c', 'x', 0);\r\n"), res


@cas("22. Natures N,Dm decodees (12,D2) et Filler ignore : ni `''` incertain, ni colonne SQL inventee")
def t_decimal_et_filler():
    # Deux defauts latents releves par un testeur independant sur le projet reel (33 colonnes en
    # `N,Dm`, m > 0 ; `Filler` present dans la zone u de 3 tables) : `12,D2` etait rejetee (defaut
    # `''` incertain) et `Filler` -- bourrage de l'enregistrement, aucun script std ne le cite --
    # etait ajoute comme colonne, ce qui rend le SQL corrige invalide.
    n = importlib.import_module("nature_to_size")
    for nat in ("12,D2", "13,D3", "15,D2", "13,D0"):
        d = n.default_value_for_nature(nat)
        assert (d["default"], d["confident"], d["type"]) == ("0", True, "numerique_signe"), (nat, d)
    tab = n.default_value_for_nature("15,D2*3")
    assert (tab["default"], tab["occurrences"]) == ("0", 3), tab
    assert n.nature_to_size("12,Dx") is None and n.nature_to_size("12,D") is None
    c = importlib.import_module("check_overloads")
    overlay = ("[CHAMP]\nNom=QteMax,Qte,1\nNature=12,D2\n"
               "[CHAMP]\nNom=Taux,Taux,1\nNature=15,D2*3\n"
               "[CHAMPR]\nnom=URfo\n[CHAMPL]\nNom=QteMax,1,0,0,N,1\nNom=Taux,13,0,0,N,1\n"
               "Nom=Filler,53,0,28,N,1\nNom=filler,81,0,1,N,1\n[/CHAMPL]\n[/CHAMPR]\n"
               "[TABLEU]\nNom=Rfo,Reference fournisseur,1\n")
    cols = c.parse_surcharge_dico(overlay)["RFO"]["columns"]
    assert [x["sql_col"] for x in cols] == ["QTEMAX", "TAUX_0001", "TAUX_0002", "TAUX_0003"], \
        [x["sql_col"] for x in cols]
    assert all(x["default"] == "0" and x["default_confident"] for x in cols), cols


@cas("23. insert ... (cols) select : colonnes ajoutees a la liste ET au SELECT, apres le dernier jeton")
def t_insert_select():
    # Forme du standard (gt_13954.sql) : INSERT INTO [T] (cols sur plusieurs lignes) Select ... FROM SOC
    # WHERE NOT EXISTS (...). Une valeur par colonne, dans l'ordre : on ajoute les colonnes manquantes
    # a la liste et leur defaut a la fin du SELECT.
    with Tmp() as r:
        m = monde(r)
        avant = (
            "/* NB : test d'\xe9xistence */\r\n"
            "INSERT INTO  [A5Adr]\r\n"
            "\t\t\t([CEBIN]\r\n"
            "\t\t\t,[DOS])\r\n"
            "\tSelect 020\t\t\t/*CEBIN*/\r\n"
            "\t\t\t,DOS\t\t\t/*DOS*/\r\n"
            "\t\tFROM SOC WHERE NOT EXISTS (SELECT * FROM A5ADR AS T WHERE T.DOS = SOC.DOS AND T.OP='FEW');\r\n"
            "\r\n"
            "insert into A5Adr (CEBIN, DOS)\r\n"
            "select CASE WHEN a*2 > 1 THEN 'x' ELSE 'from' END, (SELECT MAX(Z) FROM T2) -- fin FROM\r\n"
            "from SOC;\r\n"
            "\r\n"
            "insert into A5Adr (CEBIN) select 1;\r\n"
            "insert into A5Adr (CEBIN) select 1\r\n"
            "insert into T999 (X) values (1);\r\n"
            "insert into A5Adr (CEBIN) select a*2 from AUTRE a;\r\n"
            "insert into A5Adr (CEBIN\r\n   ) select 7;\r\n")
        apres = (
            "/* NB : test d'\xe9xistence */\r\n"
            "INSERT INTO  [A5Adr]\r\n"
            "\t\t\t([CEBIN]\r\n"
            "\t\t\t,[DOS], VIL2, AVOIR)\r\n"
            "\tSelect 020\t\t\t/*CEBIN*/\r\n"
            "\t\t\t,DOS\t\t\t/*DOS*/, '', 0\r\n"
            "\t\tFROM SOC WHERE NOT EXISTS (SELECT * FROM A5ADR AS T WHERE T.DOS = SOC.DOS AND T.OP='FEW');\r\n"
            "\r\n"
            "insert into A5Adr (CEBIN, DOS, VIL2, AVOIR)\r\n"
            "select CASE WHEN a*2 > 1 THEN 'x' ELSE 'from' END, (SELECT MAX(Z) FROM T2), '', 0 -- fin FROM\r\n"
            "from SOC;\r\n"
            "\r\n"
            "insert into A5Adr (CEBIN, VIL2, AVOIR) select 1, '', 0;\r\n"
            "insert into A5Adr (CEBIN, VIL2, AVOIR) select 1, '', 0\r\n"
            "insert into T999 (X) values (1);\r\n"
            "insert into A5Adr (CEBIN, VIL2, AVOIR) select a*2, '', 0 from AUTRE a;\r\n"
            "insert into A5Adr (CEBIN, VIL2, AVOIR\r\n   ) select 7, '', 0;\r\n")
        ecrire(os.path.join(m["std"], "sel.sql"), avant)
        p, rapp = rapport(r, m, ["sel.sql"])
        assert js(p)["summary"]["inserts_risk"] == 6, js(p)["summary"]
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out, "--apply")
        assert f.returncode == 0, f.stderr
        fic = js(f)["files"][0]
        assert fic["inserts_corriges"] == 6 and fic["revue_manuelle"] == [], fic
        res = lire(os.path.join(out, "sel.sql")).decode("cp1252")
        assert res == apres, res
        p2 = run("check_overloads.py", "--script", os.path.join(out, "sel.sql"), "--dico-dir", m["dico"])
        assert p2.returncode == 0, p2.stdout


@cas("24. insert ... select non corrigeable (union, *, nombre d'expressions) : revue manuelle, jamais reecrit")
def t_insert_select_manuel():
    with Tmp() as r:
        m = monde(r)
        texte = ("insert into A5Adr (CEBIN) select 1 union select 2;\r\n"
                 "insert into A5Adr (CEBIN) select * from AUTRE;\r\n"
                 "insert into A5Adr (CEBIN, DOS) select 1 from AUTRE;\r\n"
                 "insert into A5Adr (CEBIN) select a.* from AUTRE a;\r\n")
        ecrire(os.path.join(m["std"], "selman.sql"), texte)
        p, rapp = rapport(r, m, ["selman.sql"])
        assert js(p)["summary"]["inserts_risk"] == 4
        out = os.path.join(r, "corriges")
        f = run("fix_scripts.py", "--report", rapp, "--dico-dir", m["dico"], "--out-dir", out, "--apply")
        assert f.returncode == 0, f.stderr
        fic = js(f)["files"][0]
        assert fic["inserts_corriges"] == 0 and fic["written"] is False, fic
        assert not os.path.exists(os.path.join(out, "selman.sql"))
        man = sorted(fic["revue_manuelle"], key=lambda x: x["line"])
        assert [x["line"] for x in man] == [1, 2, 3, 4], man
        raisons = [x["reason"].lower() for x in man]
        assert "union" in raisons[0] and "*" in raisons[1], raisons
        assert "nombre" in raisons[2] and "*" in raisons[3], raisons
        assert all("VIL2=''" in x["colonnes"] and "AVOIR=0" in x["colonnes"] for x in man), man


def carte_de(fichiers):
    """merge_dicos sur des dicos ecrits en temporaire : {nom_fichier: texte}."""
    c = importlib.import_module("check_overloads")
    with Tmp() as r:
        chemins = [ecrire(os.path.join(r, n), t.replace("\n", "\r\n")) for n, t in fichiers.items()]
        return c.merge_dicos(chemins)


SOUS_ZONE_COMPLET = ("[CHAMPR]\nnom=UT020\n[CHAMPL]\nNom=Ut020_sav,1,0,0,N,1\n"
                     "Nom=Ut020_dav,11,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
SOUS_ZONE_OVERLAY = ("[CHAMP]\nNom=uconf2,x,1\nNature=20\nFlags=n,1,n,n,n,n,n,n\n"
                     "[CHAMP]\nNom=uconsoCBN,x,1\nNature=1,0\nFlags=n,1,n,n,n,n,n,n\n"
                     "[TABLEU]\nNom=T020,Code operation,1\n"
                     "[CHAMPR]\nnom=Ut020_dav\n[CHAMPL]\nNom=uconf2,1,0,0,N,1\n"
                     "Nom=uconsoCBN,2,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")


@cas("25. sous-zone u (UT020 -> Ut020_dav) : table racine T020, lue dans le dico complet du MEME module seulement")
def t_sous_zone():
    c = importlib.import_module("check_overloads")
    seul = c.parse_surcharge_dico(SOUS_ZONE_OVERLAY)
    assert sorted(seul) == ["T020_DAV"], "overlay seul : comportement inchange"
    carte, ignores = carte_de({"gtfdd.dhsd": SOUS_ZONE_COMPLET, "gtfddu.dhsd": SOUS_ZONE_OVERLAY})
    assert ignores == ["gtfdd.dhsd"] and sorted(carte) == ["T020"], (ignores, sorted(carte))
    cols = {x["sql_col"]: x["default"] for x in carte["T020"]["columns"]}
    assert cols == {"UCONF2": "''", "UCONSOCBN": "0"}, cols
    ins = c.find_inserts("insert into T020 (CEBIN, DOS) values (1, 2);\n")
    assert c.check_insert(ins[0], carte)["verdict"] == "plante"
    # La meme hierarchie declaree dans un AUTRE module ne s'applique pas.
    carte, _ = carte_de({"ccfdd.dhsd": SOUS_ZONE_COMPLET, "gtfddu.dhsd": SOUS_ZONE_OVERLAY})
    assert sorted(carte) == ["T020_DAV"], sorted(carte)
    with Tmp() as r:
        chemins = [ecrire(os.path.join(r, n), "[TABLEU]\r\nNom=T020,x,1\r\n")
                   for n in ("gtfddu.dhsd", "ccfdd.dhsd")]
        assert c.missing_companions(chemins) == [("gtfddu.dhsd", "gtfdd.dhsd")], "le dico complet absent est signale"


@cas("26. sous-zone placee dans un [UNION] (UG1T1 -> U_Zones_Dist) : table G1T1, pas _ZONES_DIST")
def t_sous_zone_union():
    complet = ("[CHAMPR]\nnom=UG1T1\n[CHAMPL]\n[UNION]\nTailleUnion=1,400,N,1\n"
               "Nom=U_Zones_DT,1,0,0,N,1\nNom=U_Zones_Dist,1,0,0,N,1\n[/UNION]\n[/CHAMPL]\n[/CHAMPR]\n")
    overlay = ("[CHAMP]\nNom=UCtrl,x,1\nNature=4\n[TABLEU]\nNom=G1t1,Tableau ligne,1\n"
               "[CHAMPR]\nnom=U_Zones_Dist\n[CHAMPL]\nNom=UCtrl,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
    carte, _ = carte_de({"gtfdd.dhsd": complet, "gtfddu.dhsd": overlay})
    assert sorted(carte) == ["G1T1"], sorted(carte)
    assert [x["sql_col"] for x in carte["G1T1"]["columns"]] == ["UCTRL"]


@cas("27. Flags : 4e = o -> pas une colonne ; 3e seul n'exclut pas ; feuilles d'un groupe masque gardees ; repli sur le dico complet du meme module")
def t_flags_masque():
    complet = ("[CHAMP]\nNom=Conf,x,1\nNature=4\nFlags=n,1,o,n,n,n,n,n\n"
               "[CHAMPR]\nnom=URapp\n[CHAMPL]\nNom=MiAdrCpl,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
    autre_module = "[CHAMP]\nNom=uufaux,x,1\nNature=1,0\nFlags=n,1,n,o,n,n,n,n\n"
    overlay = ("[CHAMP]\nNom=MiAdrCpl,Groupe,1\nNature=140\nFlags=n,1,o,o,n,n,n,n\n"
               "[CHAMP]\nNom=MiAdrCpl1,x,1\nNature=40\nNomOdbc=AdrCpl1\nFlags=n,1,n,n,n,n,n,n\n"
               "[CHAMP]\nNom=umasq,x,1\nNature=10\nFlags=n,1,o,o,n,n,n,n\n"
               "[CHAMP]\nNom=uodbc,x,1\nNature=10\nFlags=n,1,o,n,n,n,n,n\n"
               "[TABLEU]\nNom=Rapp,x,1\n"
               "[CHAMPR]\nnom=URapp\n[CHAMPL]\nNom=MiAdrCpl,1,0,0,N,1\nNom=umasq,2,0,0,N,1\n"
               "Nom=uodbc,3,0,0,N,1\n"
               "Nom=Conf,4,0,0,N,1\nNom=uufaux,5,0,0,N,1\n[/CHAMPL]\n"
               "nom=MiAdrCpl\n[CHAMPL]\nNom=MiAdrCpl1,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
    carte, _ = carte_de({"gtfdd.dhsd": complet, "chfdd.dhsd": autre_module,
                            "gtfddu.dhsd": overlay})
    e = carte["RAPP"]
    cols = {x["sql_col"]: x for x in e["columns"]}
    assert sorted(cols) == ["CONF", "MIADRCPL1", "UODBC", "UUFAUX"], sorted(cols)
    assert sorted(e.get("masked", [])) == ["MiAdrCpl", "umasq"], e.get("masked")
    assert cols["CONF"]["nature"] == "4", "Conf absent de l'overlay : repris du dico complet du module"
    assert cols["UUFAUX"]["nature"] is None, "jamais la definition d'un autre module"


@cas("28. nom de colonne = nom du champ en MAJUSCULES, jamais le NomOdbc (deux champs au meme NomOdbc gardent leurs deux colonnes)")
def t_nom_colonne():
    c = importlib.import_module("check_overloads")
    overlay = ("[CHAMP]\nNom=UEvtNoA,x,1\nNature=8\nNomOdbc=Code_Evenement_CRM\n"
               "[CHAMP]\nNom=uQteBesNet,x,1\nNature=12,2\n"
               "[CHAMP]\nNom=uQteBesBrut,x,1\nNature=12,2\nNomOdbc=uQteBesNet\n"
               "[TABLEU]\nNom=T020,x,1\n"
               "[CHAMPR]\nnom=UT020\n[CHAMPL]\nNom=UEvtNoA,1,0,0,N,1\nNom=uQteBesNet,9,0,0,N,1\n"
               "Nom=uQteBesBrut,21,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
    carte = c.parse_surcharge_dico(overlay)
    assert [x["sql_col"] for x in carte["T020"]["columns"]] == \
        ["UEVTNOA", "UQTEBESNET", "UQTEBESBRUT"], carte["T020"]["columns"]


@cas("29. tableau : zone tableau masquee a sous-champ (FamTb 8*3 > Fam) -> FAM_0001..0003 ; tableau de tableau non decode")
def t_tableau_masque():
    overlay = ("[CHAMP]\nNom=FamTb,x,1\nNature=8*3\nFlags=o,1,o,o,n,n,n,n\n"
               "[CHAMP]\nNom=Fam,x,1\nNature=8\nNomOdbc=FamilleStat\n"
               "[CHAMP]\nNom=RemTb,x,1\nNature=4*2\nFlags=o,1,o,o,n,n,n,n\n"
               "[CHAMP]\nNom=Rem,x,1\nNature=1,0*3\n"
               "[CHAMP]\nNom=uTaux,x,1\nNature=1,0*2\n"
               "[TABLEU]\nNom=Art,x,1\n"
               "[CHAMPR]\nnom=UArt\n[CHAMPL]\nNom=FamTb,1,0,0,N,1\nNom=RemTb,25,0,0,N,1\n"
               "Nom=uTaux,33,0,0,N,1\n[/CHAMPL]\n"
               "nom=FamTb\n[CHAMPL]\nNom=Fam,1,0,0,N,1\n[/CHAMPL]\n"
               "nom=RemTb\n[CHAMPL]\nNom=Rem,1,0,0,N,1\n[/CHAMPL]\n[/CHAMPR]\n")
    carte, _ = carte_de({"gtfddu.dhsd": overlay})
    e = carte["ART"]
    cols = {x["sql_col"]: x for x in e["columns"]}
    assert sorted(cols) == ["FAM_0001", "FAM_0002", "FAM_0003", "REM",
                            "UTAUX_0001", "UTAUX_0002"], sorted(cols)
    assert cols["FAM_0002"]["default"] == "''" and cols["UTAUX_0001"]["default"] == "0"
    assert (cols["REM"]["default"], cols["REM"]["default_confident"]) == (None, False), \
        "tableau de tableau : nombre et nom des colonnes inconnus, a verifier"
    assert sorted(e.get("masked", [])) == ["FamTb", "RemTb"], e.get("masked")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            fn()
            print("OK   %s" % titre)
        except Exception:
            echecs += 1
            print("FAIL %s" % titre)
            traceback.print_exc()
    print("\n%d cas, %d en echec" % (len(CAS), echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
