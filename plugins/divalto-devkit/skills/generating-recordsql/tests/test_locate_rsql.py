#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`locate_rsql.py` -- trouver le bon RecordSql : qui lit une table, qui le consomme, qui le surcharge.

#757 : pour filtrer des articles, un partenaire devait ecrire une case dans la surcharge du RecordSql
article. « Identifier le bon RecordSql est le vrai point dur » : trois RecordSql `Article` lisent la
table au standard X.13, et le workspace ne dit pas lequel l'ecran consomme. Le cas 1 rejoue sa
recherche par la table, le cas 2 la definition fusionnee base + surcharge qu'il demandait (et la
liste des consommateurs a corriger avant un renommage, #1002).
Regles gardees :
- les sources des RecordSql du standard sont livrees : l'outil les lit, et dit quand un `.dhsq` manque
  (cas 3) ;
- les fichiers de Divalto Search (`dav_sd` et ses pareils) servent a l'indexation, hors du code et des
  ecrans : un RecordSql sans consommateur y est utilise, et l'outil le dit (cas 4).
#1025 : savoir, avant d'ecrire dans « la surcharge », si elle existe (cas 5). Le cas 6 garde la
reconnaissance d'une surcharge a son attribut, jamais a un nom en `u` (la macro `Define`, montree a
part, est gardee par le cas 2).
Chacun dans ses propres racines : le `[diva_base]` d'un
masque (copie figee du standard) compte parmi les consommateurs (cas 7) ; un RecordSql que seule la
surcharge definit, cherche par la base que ses consommateurs nomment (cas 8) ; une declaration dans
un commentaire de fin de ligne (cas 9).
#551 : une declaration ecrite sans guillemets autour du fichier manquait a la liste des
consommateurs (cas 10).

Aucun poste Divalto requis : un « standard » et un workspace fabriques (prefixe zz), ISO-8859-1 + CRLF.

Lancer :
    py generating-recordsql/tests/test_locate_rsql.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
LOCATE = os.path.join(SKILL, "scripts", "locate_rsql.py")
TMP = tempfile.mkdtemp(prefix="zz_locate_")
STD = os.path.join(TMP, "standard")
WS = os.path.join(TMP, "workspace")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(rep, nom, texte):
    os.makedirs(rep, exist_ok=True)
    with open(os.path.join(rep, nom), "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


# Le « standard » : deux RecordSql Article lisent ZZART (l'un ecrit en minuscules), un troisieme la
# joint ; ArticleTarif, au nom trompeur, lit une autre table. La recherche : un fichier de Divalto
# Search. Un fichier en u qui n'est pas une surcharge.
ecrire(STD, "zzrsart.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV OverWrittenBy="zzrsartu.dhoq">
<RecordSql Name=Article>
<SELECT>
	ZZART.*
<FROM>
	ZZART
<WHERE>
	ZZART.Dos = MZ.Dos

<RecordSql Name=ArticleTarif>
<SELECT>
	ZZTARIF.*
<FROM>
	ZZTARIF
""")
ecrire(STD, "zzrsart2.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy="zzrsart2u.dhoq">
<RecordSql Name=article>
<FROM>
	zzfdd.dhsd ZZART AS A

<RecordSql Name=ArticleRemplace>
<FROM>
	ZZART
<LEFT JOIN>
	ZZART AS R ON R.Ref = ZZART.RefRemplacement
""")
ecrire(STD, "zzrscde.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy="zzrscdeu.dhoq">
<RecordSql Name=Commande>
<FROM>
	ZZCDE
<LEFT JOIN>
	ZZART ON ZZART.Ref = ZZCDE.Ref
""")
ecrire(STD, "zzav_sd.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy="zzav_sdu.dhoq">
;*
;*		Dictionnaire des d\xe9finitions des RecordSQL pour Divalto Search
;*
<RecordSql Name=ArticleRecherche>
<FROM>
	ZZART
""")
ecrire(STD, "zzrsmenu.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy="zzrsmenuu.dhoq">
<RecordSql Name=Menu>
<FROM>
	ZZART
""")
ecrire(STD, "zzrsmenuu.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd>
<RecordSql Name=Menu>
<FROM>
	ZZMENU
""")
ecrire(STD, "zzez_art_sql.dhsf", """[masque]
[enregistrements]
 "ddsys.dhsd",,rowinfo,zoomselection,120,0
 "zzrsart.dhoq",,article,article,1024,1
[diva]
[/diva]
""")
ecrire(STD, "zztcficsql.dhsp", """Define Declaration_Article = RecordSql 'zzrsart.dhoq' Article
""")
# Le workspace du partenaire : la surcharge d'Article, et un programme qui consomme l'autre Article.
ecrire(WS, "zzrsartu.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrite="zzrsart.dhoq">
<RecordSql Name=Article>
<WHERE>
	Case ValideFournisseur(char Fou)
		ZZART.Fou = Fou
""")
ecrire(WS, "zztmexport.dhsp", """RecordSql 'zzrsart2.dhoq' ARTICLE RS_Art
""")


def lancer(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", LOCATE] + list(args), capture_output=True, env=env,
                       timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def json_de(*args):
    rc, out = lancer(*(list(args) + ["--json"]))
    return rc, json.loads(out[out.find("{"):])


@cas("cas 1 -- #757 : les RecordSql qui lisent la table, leurs consommateurs et leurs surcharges")
def cas1():
    assert os.path.isfile(LOCATE), "aucun outil ne dit quels RecordSql lisent une table : %s absent" % LOCATE
    rc, js = json_de("--table", "zzart", "--source-root", STD, "--source-root", WS)
    assert rc == 0, rc
    vus = {(r["dhoq"], r["recordsql"]): r for r in js["resultats"]}
    assert ("zzrsart.dhoq", "ArticleTarif") not in vus, "un nom trompeur est retenu"
    art = vus[("zzrsart.dhoq", "Article")]
    assert art["role"] == ["from"] and [os.path.basename(c["fichier"]) for c in art["consommateurs"]] \
        == ["zzez_art_sql.dhsf", "zztcficsql.dhsp"], art["consommateurs"]
    assert [os.path.basename(s["fichier"]) for s in art["surcharges"]] == ["zzrsartu.dhsq"], art["surcharges"]
    art2 = vus[("zzrsart2.dhoq", "article")]
    assert [os.path.basename(c["fichier"]) for c in art2["consommateurs"]] == ["zztmexport.dhsp"], \
        "la casse empeche de trouver le consommateur"
    assert vus[("zzrscde.dhoq", "Commande")]["role"] == ["join"]
    assert vus[("zzrsart2.dhoq", "ArticleRemplace")]["role"] == ["from", "join"], "la table lue deux fois"


@cas("cas 2 -- #757 : un RecordSql, sa definition de base, ce qu'ajoute la surcharge, tous ses consommateurs")
def cas2():
    rc, out = lancer("--recordsql", "zzrsart.dhoq:ARTICLE", "--source-root", STD, "--source-root", WS)
    assert rc == 0, out
    assert "== definition de base" in out and "ZZART.Dos = MZ.Dos" in out, out
    i = out.index("== porte par la surcharge")
    assert "ne fait qu'ajouter" not in out, "une surcharge peut aussi modifier ce que la documentation autorise"
    assert "zzrsartu.dhsq" in out[i:i + 300] and "ValideFournisseur" in out[i:], out
    assert "ZZTARIF" not in out, "le RecordSql suivant du fichier deborde dans la definition"
    assert "zzez_art_sql.dhsf:4" in out and "macro (Define Declaration_Article)" in out, out


@cas("cas 3 -- decision : les sources sont livrees ; un .dhsq absent des racines est dit, l'objet jamais lu")
def cas3():
    rc, out = lancer("--recordsql", "zzrsinconnu.dhoq:Vue", "--source-root", STD)
    assert rc == 1 and "Definition introuvable en source" in out and "zzrsinconnu.dhsq" in out, (rc, out)
    rc, out = lancer("--recordsql", "zzrsart.dhoq:VueAbsente", "--source-root", STD)
    assert rc == 1 and "Aucun RecordSql VueAbsente" in out, (rc, out)


@cas("cas 4 -- decision : un RecordSql de Divalto Search sans consommateur est utilise, a garder")
def cas4():
    rc, js = json_de("--table", "ZZART", "--source-root", STD)
    vus = {(r["dhoq"], r["recordsql"]): r for r in js["resultats"]}
    rech = vus[("zzav_sd.dhoq", "ArticleRecherche")]
    assert rech["divalto_search"] is True and rech["consommateurs"] == [], rech
    rc, out = lancer("--table", "ZZART", "--source-root", STD)
    bloc = out[out.index("ArticleRecherche"):].split("\n")[:4]
    assert any("Divalto Search" in l and "a garder" in l for l in bloc), bloc
    menu = out[out.index("Menu [from]"):].split("\n")[:4]
    assert any("aucun consommateur trouve" in l for l in menu), menu


@cas("cas 5 -- #1025 : avant d'ecrire dans la surcharge, savoir si elle existe")
def cas5():
    rc, js = json_de("--table", "ZZART", "--source-root", STD, "--source-root", WS)
    vus = {(r["dhoq"], r["recordsql"]): r for r in js["resultats"]}
    assert vus[("zzrsart.dhoq", "Article")]["surcharge"] == "presente", vus[("zzrsart.dhoq", "Article")]
    assert vus[("zzrscde.dhoq", "Commande")]["surcharge"] == "absente des racines lues"


@cas("cas 6 -- une surcharge se reconnait a OverWrite=, pas a un nom en u")
def cas6():
    rc, js = json_de("--table", "ZZMENU", "--source-root", STD)
    menuu = [r for r in js["resultats"] if r["dhoq"] == "zzrsmenuu.dhoq"]
    assert menuu and menuu[0]["surcharge_de"] is None, "un fichier en u pris pour une surcharge"
    rc, js = json_de("--table", "ZZART", "--source-root", STD)
    menu = [r for r in js["resultats"] if r["dhoq"] == "zzrsmenu.dhoq"][0]
    assert menu["surcharges"] == [], "un fichier en u sans OverWrite compte comme surcharge"


R7, R8, R9 = (os.path.join(TMP, n) for n in ("cas7", "cas8", "cas9"))
ecrire(R7, "zzrsart.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd>
<RecordSql Name=Article>
<FROM>
	ZZART
""")
ecrire(R7, "zzez_art_sql.dhsf", """[masque]
[enregistrements]
 "zzrsart.dhoq",,Article,Article,1024,1
[diva]
RecordSql 'zzrsart.dhoq' Article RS_Ecran
[/diva]
[diva_base]
RecordSql 'zzrsart.dhoq' Article RS_Base
[/diva]
""")
ecrire(R8, "zzrsfou.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy="zzrsfouu.dhoq">
<RecordSql Name=Fournisseur>
<FROM>
	ZZFOU

<RecordSql Name=Contact>
<FROM>
	ZZCONTACT
""")
ecrire(R8, "zzrsfouu.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrite="zzrsfou.dhoq" OverWrittenBy="zzrsfouv.dhoq">
<RecordSql Name=Fournisseur>
<LEFT JOIN>
	ZZFOU AS FP ON FP.Fou = ZZFOU.FouPayeur

<RecordSql Name=FouSpecifique>
<FROM>
	ZZFOUSPE
""")
ecrire(R8, "zzrsfouv.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrite="zzrsfouu.dhoq">
<RecordSql Name=FouSpecifique>
<WHERE>
	ZZFOUSPE.Actif = 1

<RecordSql Name=FouNiveau2>
<FROM>
	ZZFOUN2

<RecordSql Name=Contact>
<LEFT JOIN>
	ZZCONTACT AS C2 ON C2.Contact = ZZCONTACT.ContactPrincipal
""")
ecrire(R8, "zztmfou.dhsp", """RecordSql 'zzrsfou.dhoq' FouSpecifique RS_F
RecordSql 'zzrsfou.dhoq' FouNiveau2 RS_N
RecordSql 'zzrsfou.dhoq' Fournisseur RS_Fou
""")
ecrire(R9, "zzrsart.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd>
<RecordSql Name=Article>
<FROM>
	ZZART
""")
ecrire(R9, "zztmcom.dhsp", """x = 1 ; ancien : RecordSql 'zzrsart.dhoq' Article RS_Ancien
RecordSql 'zzrsart.dhoq' Article RS_Neuf ; garde
Lib = "a;b"  RecordSql 'zzrsart.dhoq' Article RS_Chaine
""")
# Cas 10 (#551) : le fichier s'ecrit aussi sans guillemets -- le standard X.13 le fait 1 130 fois dans ses .dhsp.
R_CAS10 = os.path.join(TMP, "cas10")
ecrire(R_CAS10, "zzrsart.dhsq", """<DictionarySql DefaultDictionary=zzfdd.dhsd>
<RecordSql Name=Article>
<FROM>
	ZZART
""")
ecrire(R_CAS10, "zztmsans.dhsp", """RecordSql zzrsart.dhoq Article RS_Sans
RecordSql "zzrsart.dhoq" Article RS_Guillemets
Define Declaration_ZzArticle = RecordSql zzrsart.dhoq Article
""")


@cas("cas 7 -- le [diva_base] d'un masque, copie figee du standard, ecarte des consommateurs et compte a part")
def cas7():
    rc, js = json_de("--recordsql", "zzrsart.dhoq:Article", "--source-root", R7)
    r = js["resultats"][0]
    assert [c["ligne"] for c in r["consommateurs"]] == [3, 5], r["consommateurs"]
    assert r["copies_figees"] == 1, r
    rc, out = lancer("--recordsql", "zzrsart.dhoq:Article", "--source-root", R7)
    assert "1 declaration(s) dans un [diva_base] ecartee(s)" in out, out


@cas("cas 8 -- un RecordSql que seule la surcharge definit se trouve par la base, avec ses consommateurs")
def cas8():
    rc, js = json_de("--recordsql", "zzrsfou.dhoq:FOUSPECIFIQUE", "--source-root", R8)
    assert rc == 0, js
    assert [r["dhoq"] for r in js["resultats"]] == ["zzrsfouu.dhoq"], js["resultats"]
    r = js["resultats"][0]
    assert [os.path.basename(s["fichier"]) for s in r["surcharges"]] == ["zzrsfouv.dhsq"], r["surcharges"]
    assert [(os.path.basename(c["fichier"]), c["ligne"]) for c in r["consommateurs"]] == [("zztmfou.dhsp", 1)], \
        r["consommateurs"]
    rc, js = json_de("--recordsql", "zzrsfou.dhoq:FouNiveau2", "--source-root", R8)
    assert [(r["dhoq"], [c["ligne"] for c in r["consommateurs"]]) for r in js["resultats"]] == \
        [("zzrsfouv.dhoq", [2])], "surcharge de la surcharge : %s" % js
    rc, out = lancer("--recordsql", "zzrsfou.dhoq:FouSpecifique", "--source-root", R8)
    assert "== definition dans la surcharge de zzrsfou.dhoq" in out, out
    rc, js = json_de("--table", "ZZFOUSPE", "--source-root", R8)
    assert [os.path.basename(c["fichier"]) for c in js["resultats"][0]["consommateurs"]] == ["zztmfou.dhsp"], js
    # Base et surcharge lisent toutes deux la table : une entree, la surcharge rangee sous la base,
    # son role (jointure) ajoute a celui de la base.
    rc, js = json_de("--table", "ZZFOU", "--source-root", R8)
    assert [(r["dhoq"], r["role"], [os.path.basename(s["fichier"]) for s in r["surcharges"]],
             [c["ligne"] for c in r["consommateurs"]]) for r in js["resultats"]] == \
        [("zzrsfou.dhoq", ["from", "join"], ["zzrsfouu.dhsq"], [3])], \
        "consommateurs comptes deux fois : %s" % js["resultats"]
    # Le niveau du milieu (zzrsfouu) ne redefinit pas Contact : la surcharge du bas reste sous la base.
    rc, js = json_de("--table", "ZZCONTACT", "--source-root", R8)
    assert [(r["dhoq"], r["role"], [os.path.basename(s["fichier"]) for s in r["surcharges"]])
            for r in js["resultats"]] == [("zzrsfou.dhoq", ["from", "join"], ["zzrsfouv.dhsq"])], \
        "surcharge du deuxieme niveau perdue : %s" % js["resultats"]


@cas("cas 9 -- une declaration dans un commentaire de fin de ligne n'est pas un consommateur")
def cas9():
    rc, js = json_de("--recordsql", "zzrsart.dhoq:Article", "--source-root", R9)
    r = js["resultats"][0]
    # Ligne 3 : un `;` dans une chaine n'ouvre pas de commentaire.
    assert [(c["ligne"], c["instance"]) for c in r["consommateurs"]] == [(2, "RS_Neuf"), (3, "RS_Chaine")], \
        r["consommateurs"]


@cas("cas 10 -- #551 : une declaration sans guillemets autour du fichier est un consommateur, macro comprise")
def cas10():
    rc, js = json_de("--recordsql", "zzrsart.dhoq:Article", "--source-root", R_CAS10)
    r = js["resultats"][0]
    vus = [(c["ligne"], c["instance"], c["forme"].split(" ")[0]) for c in r["consommateurs"]]
    assert vus == [(1, "RS_Sans", "code"), (2, "RS_Guillemets", "code"), (3, None, "macro")], \
        "liste des consommateurs avant renommage : %s" % vus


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
