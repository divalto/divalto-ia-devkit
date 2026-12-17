#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les erreurs de compilation que le linter voit avant la compilation -- et celles qu'il ne voit pas.

Chaque cas rejoue la situation d'un partenaire (noms neutres) : le fichier qu'il a ecrit, la regle
qui doit le signaler, le temoin juste qui ne doit pas l'etre.
- #551 : `RecordSql <x>.dhoq <instance>` sans guillemets -- le nom d'instance pris pour le nom du
  RecordSql, Erreur fatale 9 (R09 ne lisait que la forme entre guillemets) ;
- #646 : colonne typee sans `Name=` sous `ZoomOptimize=yes` (R14) ;
- #991 : une `Function` ouverte par `Beginp` -- et #1027 : `FReturn` dans une `Procedure` : une
  seule regle, « mot-cle de l'autre nature dans une routine » (S18). Les Erreurs 87 et 79
  rapportees ne sont pas reproduites : le message ne les promet pas ;
- #1006 : un champ « Masque pour SQL » cite dans un `<SELECT>` (R13) ;
- #1026 : `1 sMsg S`, un identifiant au nom d'une instruction, Erreur 94 (S19) ;
- #922 : une constante d'`Include` absente d'une surcharge -- le linter ne la voit pas, et le dit ;
- une surcharge de RecordSql mal nommee : l'Erreur 56 a la compilation, plus « elle compile ».
Un message d'erreur rapporte par un partenaire et non reproduit ne s'ecrit pas : ni dans les pages,
ni dans les descriptions des regles, ni dans les messages emis (cas « retrait »).
Decisions gardees : aucun controle de l'Erreur 93 (structures publiques d'un objet) ; seules les
instructions du langage sont controlees, pas les fonctions natives.
Defauts anciens gardes : S04 ne voyait aucune `Public Function` et nommait les autres d'apres leur
type ; R05 exigeait `<DictionarySql` a la casse exacte ; un exemple de la fiche S17 declarait une
variable au nom d'une instruction.

Les fichiers DIVA sont ecrits en ISO-8859-1 + CRLF, dans un repertoire temporaire.

Lancer :
    py linting-diva-code/tests/test_erreurs_compilation.py
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")
PAGE_RS = os.path.join(SKILL, "reference", "rules-recordsql.md")
TMP = tempfile.mkdtemp(prefix="zz_lint_erreurs_")

# Messages d'erreur rapportes par des partenaires, jamais reproduits par un essai (#34 Erreur 30,
# #819 Erreur 33, #629 Erreur 35, #1006 Erreur 41, #832 Erreur 73, #646 Erreur 101 et Warning 5,
# #579 Erreur 0x3049), et les formules qui presentaient un vecu comme un fait. L'Erreur 56 (essai de
# compilation), l'Erreur 94 et la fatale 9 (mesurees) ne sont pas visees.
NON_REPRODUIT = re.compile(r"\bErreur (30|33|35|41|73|101)\b|0x3049|\bWarning 5\b|\bvecue?s?\b|cas rapporte|"
                           r"rapportee? a l'execution|rapportes par des partenaires|rapporte, #", re.I)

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


def lint(chemin, regles=None, *extra):
    cmd = [sys.executable, "-B", LINT, "--path", chemin, "--format", "json"] + list(extra)
    if regles:
        cmd += ["--rules", regles]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, capture_output=True, env=env)
    out = r.stdout.decode("utf-8", "replace")
    return json.loads(out[out.find("{"):]) if "{" in out else {}


def constats(js, regle=None):
    return sorted((c["rule"], c["line"]) for k in ("errors", "warnings", "infos") for c in js.get(k) or []
                  if regle is None or c["rule"] == regle)


def messages(js, regle):
    return [c["message"] for k in ("errors", "warnings", "infos") for c in js.get(k) or [] if c["rule"] == regle]


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def module_lint():
    spec = importlib.util.spec_from_file_location("lint_erreurs", LINT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- #551 -------------------------------------------------------------------------------------

@cas("#551 -- R09 : RecordSql <x>.dhoq <instance> sans guillemets (instance prise pour le nom) ; trois mots : juste")
def cas_551():
    rep = os.path.join(TMP, "r09")
    ecrire("zzrsnumserie.dhsq", "<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy='zzrsnumserieu.dhoq'>\n"
           "<RecordSql Name=ZzNumSerie>\n<SELECT>\n\tZZNUM.*\n<FROM>\n\tZZNUM\n", rep)
    p = ecrire("zztmnumserie.dhsp",
               "RecordSql zzrsnumserie.dhoq ZzNumSerie_Maj\n"                 # 1 : la forme du partenaire
               "RecordSql 'zzrsnumserie.dhoq' ZzNumSerie_Maj\n"               # 2 : temoin entre guillemets
               "RecordSql zzrsnumserie.dhoq ZzNumSerie ZzNumSerie_Maj\n"      # 3 : trois mots, juste
               "RecordSql zzrsnumserie.dhoq ZzNumSerie\n"                     # 4 : deux mots, nom juste
               "Define Declaration_ZzNum = RecordSql zzrsnumserie.dhoq ZzAbsent\n", rep)  # 5 : macro -> R10
    js = lint(p, "R09,R10")
    assert constats(js) == [("R09", 1), ("R09", 2), ("R10", 5)], constats(js)
    m = sans_accents(messages(js, "R09")[0])
    assert re.search(r"instance", m, re.I) and re.search(r"<NomRecordSql> <instance>", m), \
        "le message doit nommer la seconde cause et la forme a trois mots : %s" % m


# --- #646 -------------------------------------------------------------------------------------

@cas("#646 -- R14 : colonne typee sans Name= sous ZoomOptimize=yes ; hors ZoomOptimize et avec Name : rien")
def cas_646():
    p = ecrire("zzrsart.dhsq",
               "<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy='zzrsartu.dhoq'>\n"     # 1
               "<RecordSql Name=Article ZoomOptimize=Yes>\n"                                      # 2
               "<SELECT>\n"                                                                       # 3
               "\tZZART.*\n"                                                                      # 4
               "\t(CASE WHEN ZZART.Fl = 2 THEN 'a' ELSE '' END) AS ZzModeTrac (>zzfdd.dhsd Lib)\n"  # 5 R14
               "\t(CASE WHEN ZZART.Fl = 3 THEN 'b' ELSE '' END) AS ZzModeB (>zzfdd.dhsd Lib) Name='ZZART'\n"  # 6
               "\tCAST(ZZART.Ref AS VARCHAR(10)) || ' ' || \\\n"                                    # 7 R14 (ligne logique)
               "\tZZART.Lib AS ZzLibRef (>zzfdd.dhsd Lib)\n"                                         # 8
               "\tCAST(ZZART.Ref AS VARCHAR(10)) AS ZzRef (>zzfdd.dhsd Ref) Name='ZZART'\n"          # 9
               "<FROM>\n\tZZART\n"                                                               # 10-11
               "<RecordSql Name=ArticleSimple>\n<SELECT>\n"                                       # 12-13
               "\t(CASE WHEN ZZART.Fl = 2 THEN 'a' ELSE '' END) AS ZzModeTrac (>zzfdd.dhsd Lib)\n"  # 14 hors zoom
               "<FROM>\n\tZZART\n")
    js = lint(p, "R14")
    assert constats(js) == [("R14", 5), ("R14", 7)], constats(js)
    m14 = messages(js, "R14")
    assert m14 and all("Name=" in m and not NON_REPRODUIT.search(m) for m in m14), \
        "le message de R14 dit la regle documentee, sans message d'erreur non reproduit : %s" % m14


# --- #991 et #1027 : S18 ------------------------------------------------------------------------

ROUTINES = (
    "Private Function Char Zz_Libelle(code)\n"   # 1
    "1 code A\n"                                 # 2
    "Beginp\n"                                   # 3  S18 : Beginp dans une Function
    "    FReturn('x')\n"                         # 4
    "Endp\n"                                     # 5  S18 : Endp ferme une Function
    "Procedure Zz_Traiter\n"                     # 6
    "Beginp\n"                                   # 7
    "    If 1 = 1\n"                             # 8
    "        FReturn\n"                          # 9  S18 : FReturn dans une Procedure
    "    EndIf\n"                                # 10
    "    FReturn(1)\n"                           # 11 S18
    "Endp\n"                                     # 12
    "Public Function Int Zz_Calcul\n"            # 13
    "Beginf\n"                                   # 14
    "    PReturn\n"                              # 15 S18 : PReturn dans une Function
    "    FReturn(1)\n"                           # 16
    "Endf\n"                                     # 17
    "Procedure Zz_Correcte\n"                    # 18
    "1 wLib S\n"                                 # 19
    "Beginp\n"                                   # 20
    "    wLib = 'FReturn'   ; FReturn en commentaire\n"  # 21 : chaine et commentaire
    "    PReturn\n"                              # 22
    "Endp\n"                                     # 23
    "Function Int Zz_Juste\n"                    # 24
    "Beginf\n"                                   # 25
    "    FReturn(0)\n"                           # 26
    "Endf\n")                                    # 27


@cas("#991 -- S18 : une Function ouverte par Beginp / fermee par Endp, .dhsp et [diva] d'un masque ; le "
     "message ne promet ni l'Erreur 87 ni la cascade (observees chez un partenaire, non reproduites)")
def cas_991():
    js = lint(ecrire("zztmroutines.dhsp", ROUTINES), "S18")
    vus = constats(js)
    assert ("S18", 3) in vus and ("S18", 5) in vus, vus
    m = next(x for x in js["errors"] if x["line"] == 3)["message"]
    assert "Beginf" in m, m
    assert "Erreur 87" not in m and "cascade" not in m, "message affiche : constat non reproduit revenu -- %s" % m
    regle = module_lint().RULES["S18"]["desc"]
    assert "Erreur 87" not in regle, "description de la regle : constat non reproduit revenu -- %s" % regle
    # Le partenaire etait dans le [diva] d'un masque de surcharge ; le [diva_base] (copie figee) n'est pas lu.
    masque = ecrire("zzez000u.dhsf",
                    "[diva_base]\nPublic Function Char Zz_Base\nBeginp\nEndp\n[/diva]\n"     # 1-5
                    "[diva]\nPrivate Function Char Zz_Acces\nBeginp\n    FReturn('O')\nEndp\n[/diva]\n")  # 6-11
    vus = constats(lint(masque, "S18"))
    assert vus == [("S18", 8), ("S18", 10)], vus


@cas("#1027 -- S18 : FReturn dans une Procedure (sortir par PReturn, pas Return) ; PReturn dans une Function ; "
     "ni le message ni la description ne promettent l'Erreur 79 (observee chez un partenaire, non reproduite)")
def cas_1027():
    js = lint(ecrire("zztmroutines2.dhsp", ROUTINES), "S18")
    vus = constats(js)
    assert {("S18", 9), ("S18", 11), ("S18", 15)} <= set(vus), vus
    assert not [l for _, l in vus if l >= 18], "routines justes signalees : %s" % vus
    m = next(x for x in js["errors"] if x["line"] == 9)["message"]
    assert "PReturn" in m, m
    assert "Erreur 79" not in m, "message affiche : constat non reproduit revenu -- %s" % m
    regle = module_lint().RULES["S18"]["desc"]
    assert "Erreur 79" not in regle, "description de la regle : constat non reproduit revenu -- %s" % regle
    # Le sommaire aussi : il citait encore « Erreurs 87 / 79 » apres le retrait du message et de la fiche.
    with io.open(SOMMAIRE, encoding="utf-8") as f:
        ligne_s18 = next(l for l in f if "S18 (" in l)
    s18 = ligne_s18[ligne_s18.index("S18 ("):].split("), ")[0]
    assert not re.search(r"Erreurs? (87|79)\b|87 / 79", s18), "SKILL.md, S18 : constat non reproduit revenu -- %s" % s18


# --- #1006 : R13 ----------------------------------------------------------------------------------

DICO = """[CHAMP]
Nom=ZzDt,Date debut,1
Nature=D8
Flags=n,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzFinDh,Date heure fin,1
Nature=DH
Flags=n,1,o,n,n,n,n,n,n
[CHAMP]
Nom=ZzFinDt,Date fin,1
Nature=D8
Flags=n,1,n,o,n,n,n,n,n
[CHAMP]
Nom=ZzCode,Code,1
Nature=8
Flags=n,1,n,n,n,n,n,n,n
[TABLE]
Nom=ZZEVT,Evenements,1
[CHAMPS]
Nom=ZzDt,1,2,N,0,0,N,1
Nom=ZzFinDh,9,2,N,0,0,N,1
Nom=ZzFinDt,9,2,N,0,0,N,1
Nom=ZzCode,17,2,N,0,0,N,1
[/CHAMPS]
[PROPLOC]
Flags=i,i,i,o,i,i,i,i,i
Nom=ZzCode
[/PROPLOC]
"""


@cas("#1006 -- R13 : un champ masque pour SQL (4e drapeau, ou [PROPLOC]) cite dans un <SELECT> ; dictionnaire absent : non verifie")
def cas_1006():
    rep = os.path.join(TMP, "r13")
    ecrire("zzdd.dhsd", DICO, rep)
    p = ecrire("zzrsevt.dhsq",
               "<DictionarySql DefaultDictionary=zzdd.dhsd OverWrittenBy='zzrsevtu.dhoq'>\n"  # 1
               "<RecordSql Name=Evt>\n<SELECT>\n"   # 2-3
               "\tZZEVT.ZzDt\n"                     # 4 temoin
               "\tZZEVT.ZzFinDt\n"                  # 5 R13
               "\tZZEVT.ZzFinDh\n"                  # 6 temoin : le groupe porte la colonne
               "\tZZEVT.ZzCode\n"                   # 7 R13 : masque par le [PROPLOC] de la table
               "\tE2.ZzFinDt\n"                     # 8 alias non resolu : muet
               "<FROM>\n\tZZEVT\n<WHERE>\n\tZZEVT.Dos = MZ.Dos\n", rep)
    js = lint(p, "R13")
    assert constats(js) == [("R13", 5), ("R13", 7)], constats(js)
    m13 = messages(js, "R13")
    assert m13 and all("masque pour SQL" in m and not NON_REPRODUIT.search(m) for m in m13), \
        "le message de R13 dit la regle documentee, sans message d'erreur non reproduit : %s" % m13
    seul = ecrire("zzrsseul.dhsq", "<DictionarySql DefaultDictionary=zzinconnu.dhsd>\n<RecordSql Name=X>\n"
                  "<SELECT>\n\tZZEVT.ZzFinDt\n<FROM>\n\tZZEVT\n", os.path.join(TMP, "r13b"))
    js = lint(seul, "R13")
    assert constats(js) == [] and any(n["rule"] == "R13" for n in js.get("non_verifie", [])), js


DICO_DEFAUT = """[CHAMP]
Nom=ZzFinDt,Date fin,1
Nature=D8
Flags=n,1,n,n,n,n,n,n,n
[TABLE]
Nom=ZZAUT,Autre table,1
[CHAMPS]
Nom=ZzFinDt,1,2,N,0,0,N,1
[/CHAMPS]
"""


@cas("#1006 -- R13 : la table d'un autre dictionnaire, prefixee dans le <FROM>, et son alias -- alias lus par RecordSql ; prefixe entre apostrophes ou guillemets, <JOIN01>")
def cas_1006_autre_dictionnaire():
    """Le cas meme de #1006 : un RecordSql d'un autre module cite une table que son dictionnaire par defaut
    ne contient pas ; elle est prefixee par son dictionnaire dans le <FROM> ou la jointure. Deux formes du
    standard X.13 que R13 ne lisait pas : le prefixe entre apostrophes (54 lignes) ou guillemets (1), et la
    section `<JOIN01>` (118) -- chacune dans son RecordSql, pour qu'aucune ne resolve la table d'une autre."""
    rep = os.path.join(TMP, "r13c")
    ecrire("zzdd.dhsd", DICO, rep)
    ecrire("zzdefaut.dhsd", DICO_DEFAUT, rep)
    p = ecrire("zzrsmod.dhsq",
               "<DictionarySql DefaultDictionary=zzdefaut.dhsd OverWrittenBy='zzrsmodu.dhoq'>\n"  # 1
               "<RecordSql Name=Conge>\n<SELECT>\n"   # 2-3
               "\tZZEVT.ZzFinDt\n"                    # 4 R13 : table de zzdd.dhsd, prefixee dans le <FROM>
               "\tE.ZzFinDt\n"                        # 5 R13 : alias de cette table dans la jointure
               "\tZZEVT.ZzFinDh\n"                    # 6 temoin : non masque
               "<FROM>\n\tzzdd.dhsd ZZEVT\n"          # 7-8
               "<LeftJoin>\n\tzzdd.dhsd ZZEVT as E\n\tON E.ZzDt = ZZEVT.ZzDt\n"   # 9-11
               "<RecordSql Name=Autre>\n<SELECT>\n"   # 12-13
               "\tE.ZzFinDt\n"                        # 14 : ici E est ZZAUT du dictionnaire par defaut
               "<FROM>\n\tZZAUT as E\n"               # 15-16
               "<RecordSql Name=Apos>\n<SELECT>\n"    # 17-18
               "\tZZEVT.ZzFinDt\n"                    # 19 R13 : prefixe entre apostrophes
               "<FROM>\n\t'zzdd.dhsd' ZZEVT\n"        # 20-21
               "<RecordSql Name=Guil>\n<SELECT>\n"    # 22-23
               "\tZZEVT.ZzFinDt\n"                    # 24 R13 : prefixe entre guillemets
               "<FROM>\n\t\"zzdd.dhsd\" ZZEVT\n"      # 25-26
               "<RecordSql Name=Num>\n<SELECT>\n"     # 27-28
               "\tJ.ZzFinDt\n"                        # 29 R13 : alias d'une section <JOIN01>
               "<FROM>\n\tZZAUT\n"                    # 30-31
               "<JOIN01 Name='ZOOM'>\n\tzzdd.dhsd ZZEVT as J\n\tUSING ZzDt\n", rep)   # 32-34
    js = lint(p, "R13")
    assert constats(js) == [("R13", 4), ("R13", 5), ("R13", 19), ("R13", 24), ("R13", 29)], constats(js)
    assert all("zzdd.dhsd" in m for m in messages(js, "R13")), messages(js, "R13")


# --- #1026 : S19 ----------------------------------------------------------------------------------

@cas("#1026 -- S19 : 1 sMsg S et 1 Message (noms d'instructions, Erreur 94) ; wLib : rien ; [diva] d'un masque")
def cas_1026():
    p = ecrire("zztmcontrole.dhsp", "Procedure Zz_Controle\n1 sMsg S\n1 wLib S\n1 Message 80\nBeginp\n"
               "    wLib = 'x'\nEndp\n")
    js = lint(p, "S19")
    assert constats(js) == [("S19", 2), ("S19", 4)], constats(js)
    assert "Erreur 94" in messages(js, "S19")[0], messages(js, "S19")
    # La cascade dans une routine vient d'un partenaire (#1026), non reproduite ; la mesure du
    # 2026-10-20 (variable de module) n'en a pas : le message ne la promet plus.
    assert "cascade" not in messages(js, "S19")[0], messages(js, "S19")
    masque = ecrire("zzez001u.dhsf", "[diva_base]\nProcedure Zz_B\n1 sMsg S\nBeginp\nEndp\n[/diva]\n"
                    "[diva]\nProcedure Zz_C\n1 sMsg S\nBeginp\nEndp\n[/diva]\n")
    assert constats(lint(masque, "S19")) == [("S19", 9)]


# --- #922 -----------------------------------------------------------------------------------------

@cas("#922 -- une constante d'Include absente d'une surcharge : lint a 0, et le SKILL.md dit pourquoi")
def cas_922():
    p = ecrire("zzut100.dhsp", "OverWrite 'zztt100.dhop'\nModule 'zztm000.dhop'\nProcedure Zz_Controle\n"
               "1 wFl 1,0\nBeginp\n    If wFl = OUI\n        wFl = NON\n    EndIf\nEndp\n")
    js = lint(p)
    assert not js.get("errors"), "le linter ne resout ni Include ni constantes : %s" % js.get("errors")
    md = sans_accents(io.open(SOMMAIRE, encoding="utf-8").read())
    interp = md[md.find("## Interpretation du rapport"):]
    interp = interp[:interp.find("\n---")]
    assert re.search(r"(ne verifie pas|ne controle pas|ne voit pas|ne resout pas)[^.]*(identifiant|constante)",
                     interp) and "Erreur 99" in interp \
        and re.search(r"Include", interp) and re.search(r"compilation", interp), \
        "la limite doit etre ecrite dans « Interpretation du rapport »"


# --- surcharge de RecordSql mal nommee : R11 dit l'Erreur 56 ------------------------------------------

@cas("Erreur 56 -- R11 : une surcharge que sa base ne nomme pas est refusee a la compilation, plus « elle compile »")
def cas_erreur_56():
    rep = os.path.join(TMP, "r11")
    ecrire("zzrsbase.dhsq", "<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy=\"zzrsbaseu.dhoq\">\n"
           "<RecordSql Name=Vue>\n", rep)
    p = ecrire("zzrsbasx.dhsq", "<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrite=\"zzrsbase.dhoq\">\n"
               "<RecordSql Name=Vue>\n", rep)
    js = lint(p, "R11")
    m = sans_accents(" ".join(messages(js, "R11")))
    assert constats(js) == [("R11", 1)] and "Erreur 56" in m and "zzrsbaseu.dhoq" in m, js
    assert not re.search(r"elle compile", m, re.I), m
    assert re.search(r"canonique|deja pris", m, re.I), "rappeler que le nom accepte peut etre pris : %s" % m
    page = sans_accents(io.open(PAGE_RS, encoding="utf-8").read())
    r11 = page[page.find("## R11"):]
    r11 = " ".join(r11[:r11.find("\n## ", 5)].split())
    assert "Erreur 56" in r11 and not re.search(r"la surcharge \*\*compile\*\*", r11), \
        "la section R11 doit dire l'Erreur 56"


# --- decisions -------------------------------------------------------------------------------------

@cas("decision -- aucun controle de l'Erreur 93 : aucune regle ne vise les structures publiques d'un objet")
def cas_decision_93():
    mod = module_lint()
    assert not [c for c, r in mod.RULES.items() if re.search(r"Erreur 93|Double definition", r["desc"], re.I)], \
        "une regle annonce l'Erreur 93 : la decision est la page seule"
    rep = os.path.join(TMP, "e93")
    ecrire("zztccommun.dhsp", "Public Structure Zz_Commune\n1 Code A\nEndStructure\n", rep)
    ecrire("zztmservice.dhsp", "Include 'zztccommun.dhsp'\nPublic Procedure Zz_Servir\nBeginp\nEndp\n", rep)
    p = ecrire("zztmappelant.dhsp", "Include 'zztccommun.dhsp'\nModule 'zztmservice.dhop'\n"
               "Procedure Zz_Appeler\nBeginp\n    Zz_Servir()\nEndp\n", rep)
    js = lint(p)
    sur_structure = [c for k in ("errors", "warnings", "infos") for c in js.get(k) or []
                     if re.search(r"structure|double definition|Erreur 93", c["message"], re.I)]
    assert not sur_structure, sur_structure


# Donnee de reference, datee : les 144 noms que le compilateur a REFUSES (Erreur 94) dans la mesure par
# compilation du 2026-10-20 -- chaque instruction du graphe declaree `1 <nom> 1` au niveau module, une par
# programme ; `affectation`, acceptee, n'y est pas. Recopiee du resultat de la mesure, pas de la liste du
# code : c'est la liste du code qui doit la suivre. Une nouvelle mesure la remplace.
S19_REFUSES_MESURE = frozenset("""
break case clearobjectscache consolewrite const continue default define depack display do else elsif
endf endif endloop endp endswitch errorfatal errorwarning exitdo exitfor exitloop exitrepeat extern
ferror fileimplicitesset for freturn function get getbegin getend gosub goto hfile hfileversion htmpfile
if include init input label liball libr loop main message messagebeep module moduleload moduleversion
mread mwrite next overwrite overwrittenby pack ping pinglocal pingpermanent playsound pong preturn print
private procedure procedurecall programexit programgoto programsetcomment protected proto public record
recorddiva recordsql recordsqlptrfromvoid recordsqlptrtovoid redodo redofor redoloop redorepeat
redoswitch repeat resetcountersfiles return rmsg round setlanguagecode setmoduleinfo sharponoverflow
sleep smsg sort stringnew structure swap switch switch2 switchstring systemlogwrite truncate until
webservicereturn wend while xmeclearv xmedisp xmedispv xmeexecutetreatmentafter xmeflush xmeflushasync
xmegeticon xmeglobalinputbegin xmeglobalinputend xmehelp xmeinfopage xmeinput xmeinputendtreatment
xmeload xmeloadcurrentdata xmenext xmeresetattribut xmeret xmesetattribut xmesetcolortheme xmeseticon
xmesetoptions xmesetpageoptions xmesetwindowid xmesetwindowsize xmetitle xmetrapctrld xmiinfobloc
xmiinfomask xmiload xmimodifybloc xminewdocument xmiprint xmiprint1 xmiresetattribut xmiret
xmisetattribut
""".split())


@cas("decision -- S19 : seuls les noms que le compilateur refuse -- affectation non signale, smsg / message / init signales")
def cas_decision_s19_mesure():
    """Mesure par compilation (2026-10-20) : les 145 instructions du graphe declarees `1 <nom> 1` au niveau
    module, 144 refusees (Erreur 94), `affectation` acceptee. La liste du code est la liste mesuree, nom
    pour nom (S19_REFUSES_MESURE) : un nom echange garderait le compte."""
    p = ecrire("zztmmesure.dhsp", "Procedure Zz_P\n1 affectation S\n1 smsg S\n1 Message S\n1 Init 1,0\n"
               "1 zzvalide S\nBeginp\nEndp\n")
    assert constats(lint(p, "S19")) == [("S19", 3), ("S19", 4), ("S19", 5)], constats(lint(p, "S19"))
    assert len(S19_REFUSES_MESURE) == 144 and "affectation" not in S19_REFUSES_MESURE, "reference alteree"
    code = set(module_lint()._INSTRUCTIONS_DU_LANGAGE)
    assert code == S19_REFUSES_MESURE, ("liste du code differente de la mesure -- en trop : %s ; manquants : %s"
                                        % (sorted(code - S19_REFUSES_MESURE), sorted(S19_REFUSES_MESURE - code)))


@cas("decision -- S19 ne connait que les instructions du langage (144), aucune fonction native")
def cas_decision_fonctions_natives():
    mod = module_lint()
    liste = mod._INSTRUCTIONS_DU_LANGAGE
    assert len(liste) == 144 and {"smsg", "message"} <= liste, len(liste)
    # Fonctions natives (graphe de connaissance X.13, categorie TableDesFonctions, releve du 2026-10-20).
    fonctions = {"count", "index", "left", "messagebox", "mid", "modify", "right", "time", "today"}
    assert not (fonctions & liste), sorted(fonctions & liste)
    p = ecrire("zztmfonctions.dhsp", "Procedure Zz_P\n1 Index S\n1 Count 3,0\n1 Today 8\nBeginp\nEndp\n")
    assert constats(lint(p, "S19")) == []


# --- defauts anciens ---------------------------------------------------------------------------------

@cas("defaut -- S04 voit les Public / Private Function et les nomme par leur nom, pas leur type")
def cas_defaut_s04():
    p = ecrire("zztmfonc.dhsp",
               "Public Function Int Zz_SansRetour(x)\n1 x 3,0\nBeginf\n    x = 1\nEndf\n"   # 1-5 : S04
               "Private Function Char Zz_Autre\nBeginf\n    FReturn('a')\nEndf\n"             # 6-9
               "Function Int Zz_Simple\nBeginf\nEndf\n")                                    # 10-12 : S04
    js = lint(p, "S04")
    assert constats(js) == [("S04", 1), ("S04", 10)], constats(js)
    ms = messages(js, "S04")
    assert "Zz_SansRetour" in ms[0] and "Zz_Simple" in ms[1], ms


@cas("defaut -- aucun exemple des pages du linter ne declare un identifiant au nom d'une instruction")
def cas_defaut_exemples():
    """La fiche S17 montrait `1 Init 1,0 = Init_Module()` ; le standard ecrit `1 InitModule ...`, et `Init`
    est une instruction du langage que le compilateur refuse comme nom de variable (Erreur 94, mesure par
    compilation le 2026-10-20) -- S19 la signale. Un exemple de la page ne doit pas enseigner ce que le
    compilateur refuse."""
    noms = module_lint()._INSTRUCTIONS_DU_LANGAGE
    pages = [SOMMAIRE] + [os.path.join(SKILL, "reference", f) for f in sorted(os.listdir(os.path.join(SKILL, "reference")))
                          if f.endswith(".md")]
    fautifs = []
    for p in pages:
        texte = io.open(p, encoding="utf-8").read()
        extraits = re.findall(r"`([^`\n]+)`", texte) + re.findall(r"(?ms)^```[^\n]*\n(.*?)^```", texte)
        for e in extraits:
            for l in e.splitlines():
                m = re.match(r"\s*\d+\s+([A-Za-z_]\w*)\s+\S", l)
                # Seule exemption : `1 sMsg S`, le contre-exemple vecu que la fiche S19 cite comme refuse.
                if m and m.group(1).lower() in noms and l.strip() != "1 sMsg S":
                    fautifs.append("%s : %s" % (os.path.basename(p), l.strip()))
    assert not fautifs, fautifs


@cas("limites -- les formes que R14 et S19 ne lisent pas sont ecrites sous « Non vu », avec leur mesure")
def cas_limites_non_vu():
    """Deux faux negatifs de forme, sans occurrence au standard : `ZoomOptimize` sur une ligne de suite de
    la balise `<RecordSql` (R14 ne lit que la ligne de la balise) ; un groupe sans type `<niveau> <nom>`
    suivi de sous-niveaux (S19 attend quelque chose apres le nom). Ils s'ecrivent, ils ne se codent pas."""
    rs = " ".join(sans_accents(io.open(PAGE_RS, encoding="utf-8").read()).split())
    r14 = rs[rs.find("## R14"):]
    non_vu = r14[r14.find("Non vu"):][:500]
    assert re.search(r"ZoomOptimize[^.]*ligne de suite", non_vu, re.I) and re.search(r"2 083", non_vu), \
        "R14 : ZoomOptimize sur une ligne de suite de la balise, et la mesure"
    sx = " ".join(sans_accents(io.open(os.path.join(SKILL, "reference", "rules-syntax.md"),
                                       encoding="utf-8").read()).split())
    s19 = sx[sx.find("## S19"):]
    s19 = s19[:s19.find("## ", 5)]
    assert re.search(r"Non vu[^.]*groupe sans type", s19, re.I) and re.search(r"aucune telle ligne", s19, re.I), \
        "S19 : le groupe sans type, et la mesure"


@cas("defaut -- R05 : la balise <DictionarySql> se lit sans casse ; un fichier sans balise reste signale")
def cas_defaut_r05():
    rep = os.path.join(TMP, "r05")
    p = ecrire("zzrsmaj.dhsq", "<DICTIONARYSQL DefaultDictionary=zzfdd.dhsd OverWrittenBy='zzrsmaju.dhoq'>\n"
               "<RecordSql Name=Vue>\n<SELECT>\n\tZZT.*\n<FROM>\n\tZZT\n", rep)
    assert constats(lint(p, "R05")) == []
    q = ecrire("zzrssans.dhsq", "<RecordSql Name=Vue>\n<SELECT>\n\tZZT.*\n<FROM>\n\tZZT\n", rep)
    assert constats(lint(q, "R05")) == [("R05", 0)]


# --- retrait : un vecu non reproduit ne s'ecrit pas ---------------------------------------------------

@cas("retrait -- aucun message d'erreur non reproduit, ni vecu presente comme un fait : pages, sommaire, "
     "evals, descriptions et commentaires du linter ; R08 et S15 emettent sans numero d'erreur")
def cas_retrait():
    # Toutes les pages et tous les scripts du skill : une page ajoutee plus tard n'echappe pas au controle.
    fichiers = sorted(os.path.join(SKILL, d, n) for d, ext in (("reference", ".md"), ("scripts", ".py"))
                      for n in os.listdir(os.path.join(SKILL, d)) if n.endswith(ext))
    assert os.path.join(SKILL, "reference", "rules-recordsql.md") in fichiers and LINT in fichiers, fichiers
    fichiers += [SOMMAIRE, os.path.join(SKILL, "evals.json")]
    trouves = []
    for f in fichiers:
        for k, ligne in enumerate(io.open(f, encoding="utf-8").read().splitlines(), 1):
            m = NON_REPRODUIT.search(sans_accents(ligne))
            if m:
                trouves.append("%s:%d %r" % (os.path.basename(f), k, m.group(0)))
    assert not trouves, "vecu non reproduit encore ecrit : %s" % trouves[:8]
    mod = module_lint()
    descs = {r: mod.RULES[r]["desc"] for r in ("R08", "R13", "R14", "R15", "S15")}
    assert not [r for r, d in descs.items() if NON_REPRODUIT.search(d)], descs
    rep = os.path.join(TMP, "retrait")
    p = ecrire("zzrslong.dhsq", "<DictionarySql DefaultDictionary=zzfdd.dhsd OverWrittenBy='zzrslongu.dhoq'>\n"
               "<RecordSql Name=Vue>\n<SELECT>\n\tZZT.*\n<FROM>\n\tZZT\n<WHERE>\n"
               "\tCase ParId(Long Id)\n\t\tZZT.Id = Id\n", rep)
    m08 = messages(lint(p, "R08"), "R08")
    assert m08 and all("'int'" in m and not NON_REPRODUIT.search(m) for m in m08), m08
    q = ecrire("zztmadr.dhsp", "Procedure Cumuler(&Total, Ajout)\nBeginp\n\tTotal = Total + Ajout\nEndp\n\n"
               "Procedure Appeler\n1 wA 8,0\nBeginp\n\tCumuler(wA + 1, 2)\n\tCumuler(3, 2)\nEndp\n", rep)
    m15 = messages(lint(q, "S15"), "S15")
    assert len(m15) == 2 and all("variable" in m and not NON_REPRODUIT.search(m) for m in m15), m15


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                fn()
                print("  OK    %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s\n         %s" % (titre, str(e)[:300]))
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
