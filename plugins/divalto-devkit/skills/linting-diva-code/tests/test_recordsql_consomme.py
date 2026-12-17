#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R09, R10, R11 -- un RecordSql et ses consommateurs, une surcharge et sa base.

#1002 : un partenaire renomme un RecordSql (`Spe_OptionTarif` -> `Spe_OptionsTarif`) ; deux masques
declarent encore l'ancien nom, et rien ne le signale avant la recompilation, qui le dit mal (aucune
ligne pour un ecran). Mesure du 2026-10-11 sur un vrai projet : un build qui echoue ecrase en plus
l'objet de l'ecran. Le cas 1 rejoue le renommage sur un module, le cas 2 sur un masque (son
[enregistrements] et son [diva], jamais son [diva_base]).
Regle : le linter controle chaque ecran et chaque module (cas 3).
Le cas 4 garde la macro `Define` (un avertissement : on ne sait pas, du fichier, ou elle se developpe).
#1025 : un partenaire a failli ecrire dans une surcharge que la base ne charge pas. La regle demandee
(« OverWrittenBy vise un fichier absent ») est fausse : la documentation dit que ce dictionnaire
« peut ne pas exister ». Le vrai defaut est cote surcharge : la base ne la nomme pas (cas 5).

Aucun poste Divalto requis : les fichiers sont fabriques (prefixe zz), ISO-8859-1 + CRLF.

Lancer :
    py linting-diva-code/tests/test_recordsql_consomme.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
TMP = tempfile.mkdtemp(prefix="zz_r09_")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(nom, texte, rep=None):
    rep = rep or TMP
    os.makedirs(rep, exist_ok=True)
    p = os.path.join(rep, nom)
    with open(p, "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def lint(p, regles, *extra):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", LINT, "--path", p, "--rules", regles, "--format", "json"]
                       + list(extra), capture_output=True, env=env, timeout=120)
    out = r.stdout.decode("utf-8", "replace")
    js = json.loads(out[out.find("{"):])
    return js


def constats(js, regle=None):
    return [(x["rule"], x["line"]) for x in js["errors"] + js["warnings"] + js["infos"]
            if regle is None or x["rule"] == regle]


# Le dictionnaire renomme et sa surcharge : OptionsTarif devenu OptionsTarifNeuf ; la surcharge
# ajoute un RecordSql AjoutSurcharge.
BASE = """<DictionarySql DefaultDictionary=gtfdd.dhsd DataBase=DAV OverWrittenBy="zzrstabu.dhoq">
<RecordSql Name=OptionsTarifNeuf>
<SELECT>
	TAB.*
<FROM>
	TAB
"""
SURCHARGE = """<DictionarySql DefaultDictionary=gtfdd.dhsd DataBase=DAV OverWrite="zzrstab.dhoq">
<RecordSql Name=AjoutSurcharge>
<SELECT>
	TAB.*
<FROM>
	TAB
"""
ecrire("zzrstab.dhsq", BASE)
ecrire("zzrstabu.dhsq", SURCHARGE)


@cas("cas 1 -- #1002 : un module qui consomme l'ancien nom d'un RecordSql renomme est signale a sa ligne")
def cas1():
    p = ecrire("zztconso.dhsp", """Module "zztconso.dhop"
; RecordSql 'zzrstab.dhoq' OptionsTarif   (commentaire : muet)
RecordSql 'zzrstab.dhoq' OptionsTarif
RecordSql "zzrstab.dhoq" optionstarifneuf Inst1
RecordSql 'zzrstab.dhoq' AjoutSurcharge
RecordSql 'zzinconnu.dhoq' VueInconnue
Procedure P
BeginP
EndP
""")
    js = lint(p, "R09")
    assert constats(js) == [("R09", 3)], constats(js)
    msg = js["errors"][0]["message"]
    assert "OptionsTarif" in msg and "zzrstab.dhsq" in msg and "OptionsTarifNeuf" in msg, msg
    nv = [n for n in js["non_verifie"] if n["rule"] == "R09"]
    assert len(nv) == 1 and "zzinconnu.dhsq" in nv[0]["raison"] and nv[0]["line"] == 6, nv


@cas("cas 2 -- #1002 : un masque, dans son [enregistrements] et son [diva], jamais son [diva_base]")
def cas2():
    p = ecrire("zzez_conso_sql.dhsf", """[masque]
[enregistrements]
 "ddsys.dhsd",,rowinfo,zoomselection,120,0
 "zzrstab.dhoq",,optionstarif,optionstarif,1024,1
 "zzrstab.dhoq",,optionstarifneuf,optionstarifneuf,1024,1
[diva]
Public RecordSql "zzrstab.dhoq" OptionsTarif OptionsTarif
[/diva]
[diva_base]
Public RecordSql "zzrstab.dhoq" OptionsTarif OptionsTarif
[/diva]
""")
    js = lint(p, "R09")
    assert constats(js) == [("R09", 4), ("R09", 7)], constats(js)


@cas("cas 3 -- decision : le linter controle chaque ecran et chaque module, avant toute compilation")
def cas3():
    i = ecrire("zzie_conso.dhsi", """[enregistrements]
 "zzrstab.dhoq",,OptionsTarif,OptionsTarif,1024,1
""")
    assert constats(lint(i, "R09")) == [("R09", 2)], "masque d'impression non controle"
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as f:
        page = f.read()
    erreurs = [l for l in page.splitlines() if l.startswith("**Errors**")]
    assert erreurs and "R09" in erreurs[0], "R09 absente de la liste des erreurs du SKILL.md"
    compil = os.path.join(SKILL, "..", "compiling-diva-projects", "SKILL.md")
    with open(compil, encoding="utf-8") as f:
        c = f.read()
    assert "RecordSql renomme" in c and "R09" in c and "1 024 octets" in c, \
        "le skill de compilation ne dit pas ce que la mesure a montre"


@cas("cas 4 -- une macro Define qui nomme un RecordSql absent est un avertissement (R10), pas une erreur")
def cas4():
    p = ecrire("zztcficsql.dhsp", """Define Declaration_OptionsTarif = RecordSql 'zzrstab.dhoq' OptionsTarif
Define Declaration_Neuf = RecordSql 'zzrstab.dhoq' OptionsTarifNeuf
""")
    js = lint(p, "R09,R10")
    assert constats(js) == [("R10", 1)] and not js["errors"], constats(js)


@cas("cas 5 -- #1025 : une surcharge que sa base ne nomme pas est signalee (R11) ; la base n'est pas en defaut")
def cas5():
    rep = os.path.join(TMP, "r11")
    ecrire("zzrsbase.dhsq", """<DictionarySql DefaultDictionary=gtfdd.dhsd OverWrittenBy="zzrsautreu.dhoq">
<RecordSql Name=Vue>
""", rep)
    mauvaise = ecrire("zzrsbaseu.dhsq", """<DictionarySql DefaultDictionary=gtfdd.dhsd OverWrite="zzrsbase.dhoq">
<RecordSql Name=Vue>
""", rep)
    js = lint(mauvaise, "R11")
    assert constats(js) == [("R11", 1)] and "zzrsautreu.dhoq" in js["errors"][0]["message"], js
    bonne = ecrire("zzrsautreu.dhsq", """<DictionarySql OverWrite='zzrsbase.dhoq'>
<RecordSql Name=Vue>
""", rep)
    assert constats(lint(bonne, "R11")) == [], "la surcharge nommee par la base est signalee"
    ecrire("zzrsnu.dhsq", "<DictionarySql DefaultDictionary=gtfdd.dhsd>\n<RecordSql Name=Vue>\n", rep)
    orpheline = ecrire("zzrsnuu.dhsq", "<DictionarySql OverWrite=\"zzrsnu.dhoq\">\n<RecordSql Name=Vue>\n", rep)
    js = lint(orpheline, "R11")
    assert constats(js) == [("R11", 1)] and "aucun OverWrittenBy" in js["errors"][0]["message"], js
    sans_base = ecrire("zzrsabsenteu.dhsq", "<DictionarySql OverWrite=\"zzrsabsente.dhoq\">\n", rep)
    js = lint(sans_base, "R11")
    assert constats(js) == [] and any(n["rule"] == "R11" for n in js["non_verifie"]), js
    # la base qui declare une surcharge absente n'est PAS en defaut (« peut ne pas exister »)
    js = lint(os.path.join(rep, "zzrsbase.dhsq"), "R11")
    assert constats(js) == [] and not js["non_verifie"], js


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                fn()
                print("  OK   %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:300])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
