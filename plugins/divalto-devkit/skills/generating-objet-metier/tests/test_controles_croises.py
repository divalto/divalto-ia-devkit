#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'objet metier confronte au dictionnaire et au fichier de messages ; le bloc pre/post compte.

Trois defauts d'un meme angle mort : le validateur ne lisait que le .dhsp. Un code
enregistrement herite du modele (`C_TABNO = 6`) passait (#987) ; un numero d'erreur present en
donnees mais absent de l'index du fichier de messages passait (#1000) ; un PreDelete absent etait
une erreur sans dire « 5/6 » (#1016). Et le gabarit du skill portait lui-meme deux valeurs de
l'entite qui lui avait servi d'original. Noms neutres ; fichiers DIVA ISO-8859-1 + CRLF.

Lancer :
    py generating-objet-metier/tests/test_controles_croises.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
VAL = os.path.join(SCRIPTS, "validate_mchk.py")
GEN = os.path.join(SCRIPTS, "generate_mchk.py")
CAS = []
TMP = None


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(nom, lignes):
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return p


def valider(*args):
    r = subprocess.run([sys.executable, VAL] + list(args), capture_output=True)
    return json.loads(r.stdout.decode("utf-8", "replace"))


def regles(js, regle):
    return [c for c in js["checks"] if c["rule"] == regle]


def generer(*args):
    """(code retour, JSON, stderr, texte du fichier genere ou None)."""
    sortie = os.path.join(TMP, "zzgen%d.dhsp" % len(os.listdir(TMP)))
    r = subprocess.run([sys.executable, GEN, "--params", "--domaine", "Retail", "--entite", "FamRglt",
                        "--table", "RtlFamRglt", "--champ-cle", "RgltFam", "--description", "Famille",
                        "--output", sortie] + list(args), capture_output=True, cwd=SCRIPTS)
    out = r.stdout.decode("utf-8", "replace")
    texte = open(sortie, "rb").read().decode("iso-8859-1") if os.path.exists(sortie) else None
    return r.returncode, (json.loads(out) if out.strip() else None), r.stderr.decode("utf-8", "replace"), texte


def dico(nom, table, ce):
    return ecrire(nom, ["[TABLE]", "Nom=%s,Table,1" % table, "CE=%s" % ce, "[CHAMPS]",
                        "Nom=Ce1,1,2,N,0,0,N,3", "[/CHAMPS]", "[/TABLE]"])


# --- #987 -------------------------------------------------------------------------------
MCHK_CE = ["Const C_TABNO_ZZFICHE = 6 ;Table des reglements",
           "Public Procedure Initialize_ZZFICHE_CE(&ZZFICHE)",
           "Record zzfdd.dhsd ZZFICHE ZZFICHE", "beginp",
           "\tZZFICHE.Ce1 = C_TABNO_ZZFICHE", "\tZZFICHE.TabNo = C_TABNO_ZZFICHE", "endp",
           "Public Procedure Zz_Voisine(&ZZAUTRE)", "Record zzfdd.dhsd ZZAUTRE ZZAUTRE", "beginp",
           "\tZZAUTRE.Ce1 = '3'", "endp"]


@cas("#987 -- la constante du modele (6) posee dans le code enregistrement, que le dictionnaire "
     "declare 9 : MCHK10, en avertissement ; la meme constante dans TabNo, et le record d'une autre "
     "table, ne sont pas juges ; CeBin se compare en nombre")
def cas1():
    p = ecrire("zztmchkzzfiche.dhsp", MCHK_CE)
    faux = valider("--path", p, "--dhsd", dico("zzfdd.dhsd", "ZZFICHE", "Ce1,9"), "--table", "ZZFICHE")
    m10 = regles(faux, "MCHK10")
    assert len(m10) == 1 and m10[0]["severity"] == "warning" and m10[0]["line"] == 5 \
        and m10[0]["valeur_ecrite"] == "6" and m10[0]["valeur_dictionnaire"] == "9", m10
    juste = valider("--path", p, "--dhsd", dico("zzfdd2.dhsd", "ZZFICHE", "Ce1,6"), "--table", "ZZFICHE")
    assert not regles(juste, "MCHK10"), "temoin : code juste (%s)" % regles(juste, "MCHK10")
    sans = valider("--path", p)
    assert any(n.startswith("MCHK10") for n in sans["non_verifie"]), sans["non_verifie"]
    pb = ecrire("zztmchkzzbin.dhsp", ["Public Procedure Initialize_ZZBIN_CE(&ZZBIN)",
                                      "Record zzfdd.dhsd ZZBIN ZZBIN", "beginp", "\tZZBIN.CeBin = 7", "endp"])
    rb = valider("--path", pb, "--dhsd", dico("zzbin.dhsd", "ZZBIN", "CeBin,007"), "--table", "ZZBIN")
    assert not regles(rb, "MCHK10"), "CeBin 7 et 007 sont le meme code (%s)" % regles(rb, "MCHK10")
    return "6 contre 9 signale a sa ligne ; TabNo et record voisin ignores ; CeBin 7 = 007 ; sans dictionnaire : non verifie"


@cas("decision -- le gabarit lit le code enregistrement dans le CE= du dictionnaire, refuse de "
     "generer sans lui ni --ce, refuse un --ce qui le contredit ; CeBin est un nombre")
def cas2():
    d = dico("zzrtl.dhsd", "RtlFamRglt", "Ce1,A")
    rc, js, err, texte = generer("--dhsd", d, "--msg-non-trouve", "4711")
    assert rc == 0, err
    assert texte.count(".Ce1 = 'A'") + texte.count(".Ce1\t\t\t\t\t= 'A'") == 2 and "'5'" not in texte, \
        "code du dictionnaire attendu deux fois"
    assert js["code_enregistrement"] == {"champ": "Ce1", "valeur": "A", "source": "dictionnaire"}, js
    p = os.path.join(TMP, "zzgen_relu.dhsp")
    shutil.copy(js["path"], p)
    assert not regles(valider("--path", p, "--dhsd", d, "--table", "RtlFamRglt"), "MCHK10"), \
        "le fichier genere doit passer MCHK10 avec son dictionnaire"
    rc, _, err, _ = generer("--msg-non-trouve", "4711")
    assert rc == 1 and "code enregistrement requis" in err, (rc, err)
    rc, _, err, _ = generer("--dhsd", d, "--ce", "Ce1,5", "--msg-non-trouve", "4711")
    assert rc == 1 and "contredit" in err, (rc, err)
    rc, js, err, texte = generer("--ce", "CeBin,007", "--msg-non-trouve", "4711")
    assert rc == 0 and ".CeBin = 7" in texte and js["code_enregistrement"]["source"] == "option", err
    return "lu au dictionnaire ; absent ou contredit : refuse ; CeBin = 7"


@cas("decision -- le numero du message « non trouve » est demande a la generation : plus de 30002")
def cas3():
    d = dico("zzrtl3.dhsd", "RtlFamRglt", "Ce1,A")
    rc, _, err, _ = generer("--dhsd", d)
    assert rc == 1 and "--msg-non-trouve" in err, (rc, err)
    rc, js, err, texte = generer("--dhsd", d, "--msg-non-trouve", "4711")
    assert rc == 0 and "GererErreurCheck(4711," in texte and "30002" not in texte and js["msg_non_trouve"] == 4711, err
    return "absent : refuse ; donne : appele"


# --- #1000 ------------------------------------------------------------------------------
def paire(nom, donnees, index):
    """Fichier de messages fabrique : enregistrements `\\x00 <long> <niveau> <numero sur 5>` dans
    le .dhfd, cles `A<numero sur 5>` dans le .dhfi -- la disposition lue sur le standard."""
    dd = b"".join(b"\x00\xce " + (b"%5d" % n) + b"Message exemple $1".ljust(60) for n in donnees)
    ii = b"\x00" * 16 + b"".join(b"A" + (b"%5d" % n) + b"\x00" * 10 for n in index)
    for ext, contenu in ((".dhfd", dd), (".dhfi", ii)):
        with open(os.path.join(TMP, nom + ext), "wb") as f:
            f.write(contenu)
    return os.path.join(TMP, nom + ".dhfi")


APPELS = ["Public Procedure Zz_Controle(&cle)", "beginp",
          "\tZZ_GererErreurCheck(8764,cle,context=context)",
          "\tZZ_GererErreurCheck(8765,cle,context=context)",
          "\tZZ_GererErreurCheck(8766,cle,context=context)",
          ";\tZZ_GererErreurCheck(8767,cle,context=context)", "endp"]


@cas("#1000 -- un message ajoute aux donnees sans regenerer l'index : MCHK11 a l'appel (index a "
     "regenerer), MCHK11 pour un numero jamais cree, MCHK12 sur le fichier ; l'appel commente ne "
     "compte pas ; le fichier se deduit du prefixe")
def cas4():
    paire("zzferr", [8764, 8765], [8764])
    p = ecrire("zztmchkzzappel.dhsp", APPELS)
    js = valider("--path", p)
    m11 = {c["numero"]: c for c in regles(js, "MCHK11")}
    assert sorted(m11) == [8765, 8766] and all(c["severity"] == "warning" for c in m11.values()), m11
    assert "index a regenerer" in m11[8765]["message"] and "jamais cree" in m11[8766]["message"], m11
    m12 = regles(js, "MCHK12")
    assert len(m12) == 1 and m12[0]["numeros"] == [8765] and m12[0]["severity"] == "warning" \
        and "xtools" in m12[0]["message"], m12
    paire("zzferr", [8764, 8765, 8766], [8764, 8765, 8766])
    ok = valider("--path", p)
    assert not regles(ok, "MCHK11") and not regles(ok, "MCHK12"), "temoin : paire coherente"
    return "8765 et 8766 a l'appel, 8765 sur le fichier ; 8767 commente ignore"


@cas("decision -- fichier non deduit du prefixe : non verifie, qui demande --messages ; donne par "
     "--messages, il est lu ; et sa paire est controlee meme sans appel (MCHK12)")
def cas5():
    rep = os.path.join(TMP, "autre")
    os.makedirs(rep)
    p = os.path.join(rep, "zztmchkyyappel.dhsp")
    shutil.copy(ecrire("zztmp.dhsp", [l.replace("ZZ_", "YY_") for l in APPELS]), p)
    sans = valider("--path", p)
    assert not regles(sans, "MCHK11") and any("--messages" in n for n in sans["non_verifie"]), sans
    msg = paire("zzmsg", [8764, 8765], [8764])
    avec = valider("--path", p, "--messages", msg)
    assert sorted(c["numero"] for c in regles(avec, "MCHK11")) == [8765, 8766], regles(avec, "MCHK11")
    vide = os.path.join(rep, "zztmchkvide.dhsp")
    shutil.copy(ecrire("zzvide.dhsp", ["Public Procedure Zz_Rien()", "beginp", "endp"]), vide)
    seul = valider("--path", vide, "--messages", msg)
    assert [c["numeros"] for c in regles(seul, "MCHK12")] == [[8765]], regles(seul, "MCHK12")
    return "non verifie sans --messages ; lu avec ; MCHK12 sans appel"


# --- #1016 ------------------------------------------------------------------------------
def sans_procedure(texte, nom, commenter=False):
    """Retire (ou commente) la procedure `nom` du Module Check genere."""
    lignes, sortie, dedans = texte.split("\r\n"), [], False
    for l in lignes:
        if not dedans and nom.lower() in l.lower() and l.lstrip().lower().startswith(("public procedure", "procedure", "public function", "function")):
            dedans = True
        if dedans:
            if commenter:
                sortie.append(";" + l)
            if l.strip().lower() in ("endp", "endf"):
                dedans = False
            continue
        sortie.append(l)
    return "\r\n".join(sortie)


@cas("#1016 -- PreDelete seule absente : MCHK13 « 5/6 presentes, PreDelete absente », en "
     "avertissement, et plus d'erreur MCHK06 ; laissee en commentaire, elle reste absente")
def cas6():
    d = dico("zzrtl6.dhsd", "RtlFamRglt", "Ce1,A")
    rc, js, err, texte = generer("--dhsd", d, "--msg-non-trouve", "4711")
    assert rc == 0, err
    temoin = valider("--path", js["path"])
    assert not regles(temoin, "MCHK06") and not regles(temoin, "MCHK13"), "temoin : 6/6 (%s)" % temoin["checks"]
    for commenter in (False, True):
        p = os.path.join(TMP, "zzsanspd%d.dhsp" % commenter)
        with open(p, "wb") as f:
            f.write(sans_procedure(texte, "_PreDelete", commenter).encode("iso-8859-1"))
        r = valider("--path", p)
        m13 = regles(r, "MCHK13")
        assert len(m13) == 1 and m13[0]["severity"] == "warning" and "5/6 presentes, PreDelete absente" \
            in m13[0]["message"] and not regles(r, "MCHK06"), (commenter, r["checks"])
    return "MCHK13 seul, retiree comme commentee"


@cas("#1016 -- une autre procedure du bloc absente (PostDelete) : MCHK06 reste une erreur, et dit "
     "« 5/6 presentes »")
def cas7():
    d = dico("zzrtl7.dhsd", "RtlFamRglt", "Ce1,A")
    rc, js, err, texte = generer("--dhsd", d, "--msg-non-trouve", "4711")
    p = os.path.join(TMP, "zzsanspost.dhsp")
    with open(p, "wb") as f:
        f.write(sans_procedure(texte, "_PostDelete").encode("iso-8859-1"))
    r = valider("--path", p)
    m6 = regles(r, "MCHK06")
    assert len(m6) == 1 and m6[0]["severity"] == "error" and "5/6 presentes" in m6[0]["message"] \
        and "PostDelete" in m6[0]["message"] and not regles(r, "MCHK13"), r["checks"]
    return "MCHK06, 5/6, PostDelete"


@cas("#1016 -- l'entite se lit sans la casse ; une procedure declaree sous le nom d'une autre "
     "entite ne vaut pas pour celle du fichier (MCHK06, 5/6, PreUpdate absente)")
def cas8():
    import re
    d = dico("zzrtl8.dhsd", "RtlFamRglt", "Ce1,A")
    rc, js, err, texte = generer("--dhsd", d, "--msg-non-trouve", "4711")
    assert rc == 0, err
    entete = re.compile(r"(?im)^(\s*(?:public\s+)?(?:procedure|function\s+\w+)\s+Initialize_)(\w+?)(_PostInsert\b)")
    entite = entete.search(texte).group(2)
    melee = entete.sub(lambda m: m.group(1) + m.group(2).swapcase() + m.group(3), texte, count=1)
    p = os.path.join(TMP, "zzcasse.dhsp")
    with open(p, "wb") as f:
        f.write(melee.encode("iso-8859-1"))
    r = valider("--path", p)
    assert not regles(r, "MCHK06") and not regles(r, "MCHK13"), "casse melee : 6/6 (%s)" % r["checks"]
    autre = sans_procedure(texte, "_PreUpdate") + "\r\nPublic Procedure Initialize_ZzAutre_PreUpdate(&x)\r\nbeginp\r\nendp\r\n"
    p = os.path.join(TMP, "zzautre.dhsp")
    with open(p, "wb") as f:
        f.write(autre.encode("iso-8859-1"))
    m6 = regles(valider("--path", p), "MCHK06")
    assert len(m6) == 1 and ("5/6 presentes pour %s" % entite) in m6[0]["message"] \
        and "PreUpdate" in m6[0]["message"], m6
    return "casse melee : 6/6 ; PreUpdate d'une autre entite : 5/6"


@cas("MCHK10 lit les trois autres formes de Record (sans instance, "
     "guillemets doubles, Extern) ; une instance designe la table de SA declaration, pas celle d'une "
     "autre routine")
def cas9():
    d = dico("zzfdd9.dhsd", "ZZFICHE", "Ce1,9")
    formes = {"sans instance": ["Record zzfdd.dhsd ZZFICHE", "\tZZFICHE.Ce1 = '6'"],
              "guillemets doubles": ['Record "zzfdd.dhsd" ZZFICHE zzf2', "\tzzf2.Ce1 = '6'"],
              "Extern": ["Extern Record zzfdd.dhsd ZZFICHE zzf3", "\tzzf3.Ce1 = '6'"]}
    for nom, (decl, affect) in formes.items():
        p = ecrire("zzforme.dhsp", ["Public Procedure Zz_P(&x)", decl, "beginp", affect, "endp"])
        m10 = regles(valider("--path", p, "--dhsd", d, "--table", "ZZFICHE"), "MCHK10")
        assert len(m10) == 1 and m10[0]["line"] == 4, "%s : %s" % (nom, m10)
    # `rec` du module est un ZZFICHE ; la premiere routine declare son propre `rec`, un ZZAUTRE ;
    # la seconde n'en declare pas et emploie celui du module.
    p = ecrire("zzportee.dhsp", ["Record zzfdd.dhsd ZZFICHE rec",
                                 "Public Procedure Zz_Voisine()", "Record zzfdd.dhsd ZZAUTRE rec", "beginp",
                                 "\trec.Ce1 = '6'", "endp",
                                 "Public Procedure Zz_Fiche()", "beginp",
                                 "\trec.Ce1 = '6'", "endp"])
    m10 = regles(valider("--path", p, "--dhsd", d, "--table", "ZZFICHE"), "MCHK10")
    assert [c["line"] for c in m10] == [9], "seul le rec du module (ZZFICHE) est juge : %s" % m10
    return "trois formes lues ; une instance homonyme d'une autre table n'est pas jugee"


@cas("--messages refuse le fichier de donnees (.dhfd) ; un fichier atteint par "
     "deux chemins n'est lu qu'une fois ; un appel a numero non litteral va dans non_verifie")
def cas10():
    paire("zzferr", [8764, 8765], [8764])
    p = ecrire("zztmchkzzappel.dhsp", APPELS + ["\tZZ_GererErreurCheck(num,cle,context=context)"])
    r = subprocess.run([sys.executable, VAL, "--path", p, "--messages", os.path.join(TMP, "zzferr.dhfd")],
                       capture_output=True)
    # Erreur d'utilisation : pas de verdict, code 2 (1 voudrait dire « fichier invalide »).
    assert r.returncode == 2 and b".dhfi" in r.stderr, (r.returncode, r.stderr[-200:])
    relatif = os.path.relpath(os.path.join(TMP, "zzferr.dhfi"))
    js = valider("--path", p, "--messages", relatif)
    assert len(regles(js, "MCHK12")) == 1, "un seul MCHK12 : %s" % regles(js, "MCHK12")
    assert any("pas un litteral" in n for n in js["non_verifie"]), js["non_verifie"]
    return "dhfd refuse ; MCHK12 une fois ; numero non litteral : non verifie"


@cas("--ce suit la regle des codes (un caractere majuscule, CeBin un nombre) ; "
     "CeBin,7 et CE=CeBin,007 ne se contredisent pas")
def cas11():
    for ce in ("Ce1,55", "Ce1,a", "CeBin,X"):
        rc, _, err, _ = generer("--ce", ce, "--msg-non-trouve", "4711")
        assert rc == 1 and "code enregistrement" in err, (ce, rc, err)
    d = dico("zzrtl11.dhsd", "RtlFamRglt", "CeBin,007")
    rc, js, err, texte = generer("--dhsd", d, "--ce", "CeBin,7", "--msg-non-trouve", "4711")
    assert rc == 0 and ".CeBin = 7" in texte, (rc, err)
    return "Ce1,55 / Ce1,a / CeBin,X refuses ; CeBin 7 = 007"


def main():
    global TMP
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        TMP = tempfile.mkdtemp(prefix="mchk_")
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:600])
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
