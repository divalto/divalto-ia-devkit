#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RSQ01 : le filtre dossier, sous les formes du standard, et ce qui n'a pas a le porter.

Le controle ne reconnaissait que `.Dos = MZ.Dos`, le lisait aussi en commentaire, et levait sur
une surcharge qui ajoute un `case` -- dont les criteres s'ajoutent pourtant par un ET a ceux du
standard. Noms neutres ; chaque cas porte un temoin qui leve.

Lancer :
    py generating-recordsql/tests/test_rsq01_dossier.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_rsql.py"))
CAS = []
STANDARD = ["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV OverWrittenBy='zzrssansu.dhoq'>",
            "Public Record A5DD.dhsd MZ", "<RecordSql Name=Sans>", "<SELECT>", "\tZZSAN.*", "<FROM>",
            "\tZZSAN", "<WHERE>"]
CASE = ["\tCase PK (char Cod)", "\t\tZZSAN.Cod = Cod"]


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def filtre_absent(lignes):
    """Les constats RSQ01 « filtre absent » (erreur) du validateur sur ce .dhsq."""
    tmp = tempfile.mkdtemp(prefix="rsq01_")
    try:
        p = os.path.join(tmp, "zzrssans.dhsq")
        with open(p, "wb") as fh:
            fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
        with open(os.path.join(tmp, "zzfdd.dhsd"), "wb") as fh:   # ZZSAN a un champ Dos
            fh.write(("\r\n".join(DICO) + "\r\n").encode("iso-8859-1"))
        rap = json.loads(subprocess.run([sys.executable, VAL, "--path", p],
                                        capture_output=True).stdout.decode("utf-8", "replace"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [e for e in rap.get("errors") or [] if e.get("rule") == "RSQ01"]


@cas("#968 -- une surcharge (OverWrite=) qui ajoute un case : rien ; un standard sans filtre, ou qui "
     "ne joint que sur Dos : RSQ01 ; le dossier en parametre : rien")
def cas1():
    a = filtre_absent(["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV OverWrite='zzrsobjet.dhoq'>",
                       "<RecordSql Name=Objet>", "<WHERE>", "\tCase Zz_ParFamille (char Fam)",
                       "\t\tZZOBJ.Fam = Fam"])
    assert not a, "surcharge : %s" % a
    b = filtre_absent(STANDARD + CASE)
    assert len(b) == 1, "temoin standard sans filtre : %s" % b
    c = filtre_absent(STANDARD + ["\tCase Pour_Dos(char Dos)", "\t\tZZSAN.Dos = Dos"])
    assert not c, "dossier passe en parametre : %s" % c
    d = filtre_absent(STANDARD + ["\tZZSAN.Cod = (SELECT max(Z2.Cod) FROM ZZSAN AS Z2 WHERE Z2.Dos = ZZSAN.Dos)"])
    assert len(d) == 1, "une jointure n'est pas un filtre dossier : %s" % d
    return "surcharge muette, parametre accepte, absence et jointure signalees"


@cas("decision -- `; Pas de MZ.Dos` dans le WHERE fait taire le controle ; un filtre en "
     "commentaire, de ligne ou de fin de ligne, ne filtre rien")
def cas2():
    a = filtre_absent(STANDARD + [";!Pas de MZ.Dos car lecture multi-dossier"] + CASE)
    assert not a, "absence declaree : %s" % a
    b = filtre_absent(STANDARD + ["; ZZSAN.Dos = MZ.Dos"] + CASE)
    assert len(b) == 1, "temoin filtre en commentaire : %s" % b
    c = filtre_absent(STANDARD + CASE[:1] + ["\t\tZZSAN.Cod = Cod ; ZZSAN.Dos = MZ.Dos"])
    assert len(c) == 1, "filtre en commentaire de fin de ligne : %s" % c
    return "absence declaree muette, filtre commente signale"


def valider(lignes, *args, dico=None):
    """Rapport complet du validateur sur ce .dhsq ; `dico` : lignes d'un zzfdd.dhsd voisin."""
    tmp = tempfile.mkdtemp(prefix="rsq01_")
    try:
        for nom, contenu in (("zzrsjournal.dhsq", lignes), ("zzfdd.dhsd", dico)):
            if contenu is not None:
                with open(os.path.join(tmp, nom), "wb") as fh:
                    fh.write(("\r\n".join(contenu) + "\r\n").encode("iso-8859-1"))
        r = subprocess.run([sys.executable, VAL, "--path", os.path.join(tmp, "zzrsjournal.dhsq")] + list(args),
                           capture_output=True)
        return json.loads(r.stdout.decode("utf-8", "replace"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# Le [CHAMPS] d'un [INDEX] n'est pas celui de la table : 11 tables du standard X.13 (`Xz`...) ont un
# index qui nomme Dos sans avoir de champ Dos.
DICO = ["[TABLE]", "Nom=ZZJOUR,Journal,1", "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3",
        "Nom=Cod,2,2,N,0,0,N,3", "[/CHAMPS]",
        "[INDEX]", "Nom=Index_A,cle,1", "[CHAMPS]", "Nom=Dos,1,0,", "[/CHAMPS]", "[/INDEX]", "[/TABLE]",
        "[TABLE]", "Nom=ZZSAN,Avec dossier,1", "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3",
        "Nom=Dos,2,2,N,0,0,N,3", "[/CHAMPS]", "[/TABLE]"]
JOURNAL = ["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV OverWrittenBy='zzrsjournalu.dhoq'>",
           "<RecordSql Name=Journal>", "<SELECT>", "\tZZJOUR.*", "<FROM>", "\tZZJOUR", "<WHERE>",
           "\tCase PK (char Cod)", "\t\tZZJOUR.Cod = Cod",
           "<RecordSql Name=Sans>", "<SELECT>", "\tZZSAN.*", "<FROM>", "\tZZSAN", "<WHERE>",
           "\tCase PK (char Cod)", "\t\tZZSAN.Cod = Cod"]


@cas("#761 -- un RecordSql sur une table sans champ Dos (journal, interface) : rien ; la table "
     "voisine qui a un Dos : RSQ01 ; dictionnaire introuvable : non_verifie, pas d'erreur")
def cas3():
    a = valider(JOURNAL, dico=DICO)
    erreurs = [e["line"] for e in a["errors"] if e["rule"] == "RSQ01"]
    assert erreurs == [15], "avec le dictionnaire : %s" % a["errors"]
    assert not [w for w in a["warnings"] if w["rule"] == "RSQ01"], \
        "sans MZ. dans le fichier, Public Record MZ n'est pas exige : %s" % a["warnings"]
    b = valider(JOURNAL)
    assert not [e for e in b["errors"] if e["rule"] == "RSQ01"] and len(b.get("non_verifie") or []) == 2, \
        "sans le dictionnaire : %s %s" % (b["errors"], b.get("non_verifie"))
    return "journal muet, table avec Dos signalee, non_verifie sans dictionnaire"


@cas("decision -- une surcharge (l'exemple de la page) est valide : FROM, OverWrittenBy, "
     "DefaultDictionary et Public Record MZ ne sont pas exiges, et `ecartes` dit pourquoi")
def cas4():
    corps = ["<RecordSql Name=Journal>", "<SELECT>", "\tZZREF.Lib", "<LEFTJOIN>", "\tZZREF AS ZZREF",
             "<WHERE>", "\tCase Zz_ParFamille (char Fam)", "\t\tZZJOUR.Fam = Fam"]
    a = valider(["<DictionarySql overwrite=\"zzrsjournal.dhoq\" ModuleInfo='$Id$'>"] + corps)
    regles = {f["rule"] for f in a["errors"] + a["warnings"] if f["rule"] in ("RSQ01", "RSQ02", "RSQ04", "RSQ05")}
    assert a["valid"] is True and not regles, "surcharge : %s" % (a["errors"] + a["warnings"])
    assert len(a.get("ecartes") or []) == 5, "ecartes : %s" % a.get("ecartes")
    b = valider(["<DictionarySql ModuleInfo='$Id$'>"] + corps)
    regles_b = {f["rule"] for f in b["errors"] + b["warnings"]}
    assert {"RSQ02", "RSQ04", "RSQ05"} <= regles_b and not b.get("ecartes"), \
        "temoin : le meme fichier sans OverWrite= reste controle (%s)" % sorted(regles_b)
    return "surcharge valide, 5 controles ecartes et nommes"


@cas("#746 -- un 0x85 (ellipse saisie sous Windows) dans un commentaire ne decale pas la ligne du "
     "constat RSQ01")
def cas5():
    gabarit = STANDARD[:-1] + [";* zz revoir{E} le filtre"] + STANDARD[-1:] + CASE   # au-dessus du WHERE
    nel = filtre_absent([l.replace("{E}", "\x85") for l in gabarit])
    temoin = filtre_absent([l.replace("{E}", "x") for l in gabarit])
    assert len(temoin) == 1, "temoin : %s" % temoin
    assert [e.get("line") for e in nel] == [e.get("line") for e in temoin], (nel, temoin)
    return "ligne %s des deux cotes" % temoin[0].get("line")


@cas("la balise en casse libre -- `<Where>` et `<where>` (897 sections au standard X.13) sont lues comme "
     "`<WHERE>` : sans filtre, RSQ01 ; avec, rien")
def cas6():
    for balise in ("<Where>", "<where>", "<where>; lignes d'article seulement"):
        a = filtre_absent(STANDARD[:-1] + [balise] + CASE)
        assert len(a) == 1, "%s sans filtre : %s" % (balise, a)
        t = filtre_absent(STANDARD[:-1] + [balise, "\tZZSAN.Dos = MZ.Dos"] + CASE)
        assert not t, "temoin %s avec filtre : %s" % (balise, t)
    return "<Where>, <where> et <where>; commentaire lus, temoins filtres muets"


@cas("le dossier d'un Public Record du RecordSql est un filtre (`T000.Dos = XQ.Dos`, a5rsetlgescom.dhsq) ; "
     "le meme nom non declare, ou declare dans un autre RecordSql, ou table du FROM : RSQ01")
def cas7():
    xq = "Public Record 'A5DD.dhsd'\tXQ\tXQ"
    filtre = ["\tZZSAN.Dos = XQ.Dos"] + CASE
    a = filtre_absent(STANDARD[:3] + [xq] + STANDARD[3:] + filtre)
    assert not a, "Public Record XQ : %s" % a
    b = filtre_absent(STANDARD + filtre)
    assert len(b) == 1, "temoin XQ non declare (une jointure) : %s" % b
    autre = ["<RecordSql Name=Avec>", xq, "<SELECT>", "\tZZSAN.*", "<FROM>", "\tZZSAN", "<WHERE>",
             "\tZZSAN.Dos = MZ.Dos"]
    c = filtre_absent(STANDARD[:2] + autre + STANDARD[2:] + filtre)
    assert len(c) == 1, "temoin XQ declare dans un autre RecordSql : %s" % c
    d = filtre_absent(STANDARD[:3] + ["Public Record 'zzfdd.dhsd' ZZSAN"] + STANDARD[3:]
                      + ["\tZZSAN.Dos = ZZSAN.Dos"] + CASE)
    assert len(d) == 1, "temoin table du FROM (tautologie) : %s" % d
    return "Public Record accepte, non declare / autre RecordSql / table du FROM signales"


def severites(lignes):
    """(erreurs, avertissements) RSQ01 « filtre absent » du validateur sur ce .dhsq."""
    r = valider(lignes, dico=DICO)
    filtre = [f for f in r["errors"] + r["warnings"]
              if f["rule"] == "RSQ01" and f["message"].startswith("Filtre multi-dossier")]
    return ([f for f in filtre if f["severity"] == "error"], [f for f in filtre if f["severity"] == "warning"])


@cas("decision -- lecture de tous les dossiers annoncee sans la marque (Comment= du RecordSql, commentaire "
     "juste au-dessus, en-tete Divalto Search) : RSQ01 en avertissement ; le nom seul (`...All`) ou un "
     "commentaire qui ne le dit pas : erreur")
def cas8():
    annonces = {
        "Comment=": STANDARD[:2] + ["<RecordSql Name=SansAll Comment='Lecture sur tous les dossiers'>"]
        + STANDARD[3:] + CASE,
        "commentaire au-dessus": STANDARD[:2] + [";pour recherche selon ID en multi-dossier", ""] + STANDARD[2:] + CASE,
        "Divalto Search": STANDARD[:1] + [";*", ";*\t\tDictionnaire des definitions des RecordSQL pour Divalto Search",
                                          ";*"] + STANDARD[1:] + CASE,
    }
    for nom, lignes in annonces.items():
        e, w = severites(lignes)
        assert not e and len(w) == 1, "%s : erreurs %s, avertissements %s" % (nom, e, w)
    temoins = {
        "nom seul": STANDARD[:2] + ["<RecordSql Name=SansAll>"] + STANDARD[3:] + CASE,
        "commentaire muet": STANDARD[:2] + [";* zz revoir le filtre"] + STANDARD[2:] + CASE,
    }
    for nom, lignes in temoins.items():
        e, w = severites(lignes)
        assert len(e) == 1 and not w, "temoin %s : erreurs %s, avertissements %s" % (nom, e, w)
    return "3 annonces en avertissement, nom seul et commentaire muet en erreur"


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
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - " + t)
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
