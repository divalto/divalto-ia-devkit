#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ajouter un index a une table existante (#993), et la regle DICT17.

Le cas du partenaire : un index de performance sur une table de son dictionnaire propre, dans
un fichier qui porte deux tables, lettres A a R deja prises sauf O. Rien ne le faisait : il a
fallu rediger le bloc [INDEX] a la main, le placer, calculer DateM et Version=, et ne pas
oublier la ligne [INDEXL] -- que `validate_dhsd.py --table` ne controlait pas.

Les regles que ce fichier garde :
  * l'index ajoute est un index NOMME (lettre a blanc + ligne `Alias=`) : pas de lettre a
    choisir ;
  * la date de modification des index du fichier (`DateMIndex`) est mise a jour ;
  * le type se deduit de la composition de la cle, jamais du nommage : 1 (normal) par
    defaut, 4 (conditionnel) sur demande avec une condition d'egalite ; une condition qui
    n'est pas une egalite impose le 4, dont le code d'operateur n'est pas documente : refus.

Aucun poste Divalto requis : chaque cas fabrique son dictionnaire en ISO-8859-1 + CRLF.

Lancer :
    py managing-diva-dictionaries/tests/test_ajout_index.py
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
ADD = os.path.join(SCRIPTS, "add_index.py")
VAL = os.path.join(SCRIPTS, "validate_dhsd.py")
CRLF = chr(13) + chr(10)
ENC = "iso-8859-1"
LOGIN = "zzdev"
V = "Version=1,20260101120000,ZZROOT              ,20260101120000,ZZROOT              "
LETTRES = [c for c in "ABCDEFGHIJKLMNOPQR" if c != "O"]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def champ(nom, nature):
    return ["[CHAMP]", V, "Nom=%s,%s,1" % (nom, nom), "Gel=3", "Nature=%s" % nature,
            "Flags=o,1,n,n,n,n,n,n,n"]


def index(base, nom, lettre, cle, champs, alias=None):
    bloc = ["[INDEX]", V, "Nom=%s,%s,1" % (nom, nom), "DateM=0011223344556677",
            "CLE=%s,%s,%s" % (base, lettre, cle)]
    if alias:
        bloc.append("Alias=" + alias)
    bloc.append("[CHAMPS]")
    bloc += ["Nom=%s,%d,0," % (c, p) for c, p in champs]
    return bloc + ["[/CHAMPS]", "[/INDEX]"]


def dictionnaire(sans_indexl=None, indexl_en_trop=None, date_index=True):
    """Dictionnaire propre : fichier Zzautre (table ZzT3) et fichier Zzbase (ZzS1, ZzS2,
    17 index de A a R sauf O). Dos vaut 3 octets ICI : une taille codee en dur se verrait."""
    L = [";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzdd.dhsd,zzdd.dhsd,1"]
    L += champ("Dos", "3") + champ("ZzCliCode", "12") + champ("ZzLib", "40")
    L += champ("ZzEtat", "1") + champ("ZzCode", "8")
    L += ["[TABLE]", V, "Nom=ZzS1,Table un,1", "DateM=0011223344556677,0011223344556677",
          "Taille=57,57", "Pack=0,0", "CE=Ce1,1", "[CHAMPS]",
          "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=ZzCliCode,5,2,N,0,0,N,3",
          "Nom=ZzEtat,17,2,N,0,0,N,3", "Nom=ZzLib,18,2,N,0,0,N,3", "[/CHAMPS]"]
    L += ["[TABLE]", V, "Nom=ZzS2,Table deux,1", "DateM=0011223344556677,0011223344556677",
          "Taille=44,44", "Pack=0,0", "CE=Ce1,2", "[CHAMPS]",
          "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=ZzLib,5,2,N,0,0,N,3",
          "[/CHAMPS]"]
    L += ["[TABLE]", V, "Nom=ZzT3,Table sans identifiant,1",
          "DateM=0011223344556677,0011223344556677", "Taille=11,11", "Pack=0,0", "[CHAMPS]",
          "Nom=Dos,1,2,N,0,0,N,3", "Nom=ZzCode,4,2,N,0,0,N,3", "[/CHAMPS]"]
    L += ["[BASE]", V, "Nom=Zzautre,Fichier autre,1", "DateM=0011223344556677",
          "Fichier=I,0,ZZAUTRE.dhfi", "Versionbase=223"]
    L += ["DateMIndex=1111111111111111"] if date_index else []
    L += ["[TABLES]", "Nom=ZzT3,0", "[/TABLES]"]
    L += ["[BASE]", V, "Nom=Zzbase,Fichier deux tables,1", "DateM=0011223344556677",
          "Fichier=I,0,ZZBASE.dhfi", "Versionbase=223"]
    L += ["DateMIndex=2222222222222222"] if date_index else []
    L += ["[TABLES]", "Nom=ZzS1,0", "Nom=ZzS2,0", "[/TABLES]"]
    L += index("Zzautre", "Index_A", "A", ",1,032,o,1,n", [("Dos", 1), ("ZzCode", 4)])
    lignes_l = ["Nom=Zzautre,ZzT3,Index_A,0"]
    for k, lettre in enumerate(LETTRES):
        table, ce = ("ZzS1", "1") if k % 2 == 0 else ("ZzS2", "2")
        nom = "Index_" + lettre
        L += index("Zzbase", nom, lettre, "Ce1,2,%s,n,1,n" % ce, [("Dos", 1)])
        if nom != sans_indexl:
            lignes_l.append("Nom=Zzbase,%s,%s,0" % (table, nom))
    if indexl_en_trop:
        lignes_l.append(indexl_en_trop)
    L += ["[INDEXL]"] + lignes_l + ["[/INDEXL]", "[LienDico]", "remp=DOS;DOS", "[/LienDico]"]
    return L


def ecrire(tmp, lignes, nom="zzdd.dhsd"):
    p = os.path.join(tmp, nom)
    with open(p, "wb") as fh:
        fh.write((CRLF.join(lignes) + CRLF).encode(ENC))
    return p


def octets(p):
    with open(p, "rb") as fh:
        return fh.read()


def lignes_de(p):
    return octets(p).decode(ENC).split(CRLF)


def run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    i = out.find("{")
    return r.returncode, (json.loads(out[i:]) if i >= 0 else None), r.stderr.decode("utf-8", "replace")


def ajouter(dico, *extra, nom="ZzS1_cli", champs="Dos,ZzCliCode", table="ZzS1"):
    return run([ADD, "--dhsd", dico, "--table", table, "--name", nom, "--fields", champs,
                "--user", LOGIN] + list(extra))


def valider(dico, table):
    code, js, err = run([VAL, "--path", dico, "--table", table])
    assert js is not None, "validate_dhsd sans JSON : " + err[:300]
    return code, js


def bloc_de(lignes, nom):
    """Le bloc [INDEX] dont le Nom= vaut `nom` : (debut, lignes du bloc)."""
    for i, l in enumerate(lignes):
        if l == "[INDEX]" and i + 2 < len(lignes) and lignes[i + 2].startswith("Nom=%s," % nom):
            j = lignes.index("[/INDEX]", i)
            return i, lignes[i:j + 1]
    return None, None


def filetime(hexa):
    ticks = struct.unpack("<Q", bytes.fromhex(hexa))[0]
    return datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + \
        datetime.timedelta(microseconds=ticks // 10)


# --------------------------------------------------------------------------


@cas("1. #993 : l'index de performance du partenaire s'ajoute (fichier a deux tables, A a R prises sauf O)")
def cas1(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = lignes_de(dico)
    code, js, err = ajouter(dico)
    assert code == 0, "exit %d : %s" % (code, (js or {}).get("error") or err[:300])
    apres = lignes_de(dico)
    debut, bloc = bloc_de(apres, "ZzS1_cli")
    assert bloc, "bloc [INDEX] absent"
    # Dans le groupe du fichier Zzbase : juste apres son dernier index, avant [INDEXL]
    assert apres[debut - 1] == "[/INDEX]" and "Index_R" in "".join(apres[debut - 12:debut]), \
        apres[debut - 12:debut]
    assert apres[debut + len(bloc)] == "[INDEXL]", apres[debut + len(bloc)]
    # Positions de la cle depuis les Nature= du dictionnaire (Dos = 3 octets ici)
    assert bloc[-4:-2] == ["Nom=Dos,1,0,", "Nom=ZzCliCode,4,0,"], bloc
    # La ligne [INDEXL], au rang de son fichier
    il = apres.index("Nom=Zzbase,ZzS1,ZzS1_cli,0")
    assert apres[il - 1].startswith("Nom=Zzbase,") and apres[il + 1] == "[/INDEXL]", apres[il - 1:il + 2]
    # Rien d'autre ne bouge, hors DateMIndex du fichier
    date = "DateMIndex=" + js["date_m_index"]["apres"]
    assert Counter(apres) - Counter(avant) == Counter(bloc + ["Nom=Zzbase,ZzS1,ZzS1_cli,0", date])
    assert Counter(avant) - Counter(apres) == Counter(["DateMIndex=2222222222222222"])
    vcode, v = valider(dico, "ZzS1")
    assert v["valid"] and vcode == 0, v["errors"]
    return "bloc dans le groupe du fichier, ligne [INDEXL] ecrite, table valide"


@cas("1b. Un fichier qui n'a encore aucun index : bloc et ligne [INDEXL] au rang alphabetique du fichier")
def cas1b(tmp):
    lignes = dictionnaire()
    k = lignes.index("Nom=Zzautre,Fichier autre,1") - 2           # avant le [BASE] de Zzautre
    lignes[k:k] = ["[TABLE]", V, "Nom=ZzT4,Table quatre,1", "Taille=11,11", "Pack=0,0", "[CHAMPS]",
                   "Nom=Dos,1,2,N,0,0,N,3", "Nom=ZzCode,4,2,N,0,0,N,3", "[/CHAMPS]",
                   "[BASE]", V, "Nom=Zzaaa,Premier fichier,1", "DateM=0011223344556677",
                   "Fichier=I,0,ZZAAA.dhfi", "Versionbase=223", "DateMIndex=3333333333333333",
                   "[TABLES]", "Nom=ZzT4,0", "[/TABLES]"]
    dico = ecrire(tmp, lignes)
    code, js, err = ajouter(dico, table="ZzT4", nom="ZzT4_code", champs="ZzCode")
    assert code == 0, (js or {}).get("error") or err[:300]
    apres = lignes_de(dico)
    debut, bloc = bloc_de(apres, "ZzT4_code")
    premier_autre, _b = bloc_de(apres, "Index_A")
    assert bloc and debut < premier_autre and apres[debut + len(bloc)] == "[INDEX]", apres[debut - 2:debut + 2]
    il = apres.index("Nom=Zzaaa,ZzT4,ZzT4_code,0")
    assert apres[il - 1] == "[INDEXL]" and apres[il + 1] == "Nom=Zzautre,ZzT3,Index_A,0", apres[il - 1:il + 2]


@cas("1c. Un champ sans Nature declaree : sa taille vient du champ suivant, ou de la Taille= pour le dernier")
def cas1c(tmp):
    lignes = dictionnaire()
    k = lignes.index("Nom=Zzautre,Fichier autre,1") - 2
    lignes[k:k] = ["[TABLE]", V, "Nom=ZzT9,Table neuf,1", "Taille=20,20", "Pack=0,0", "[CHAMPS]",
                   "Nom=Dos,1,2,N,0,0,N,3", "Nom=ZzA,4,2,N,0,0,N,3", "Nom=ZzB,9,2,N,0,0,N,3",
                   "[/CHAMPS]", "[BASE]", V, "Nom=Zzaaa,Premier fichier,1", "DateM=0011223344556677",
                   "Fichier=I,0,ZZAAA.dhfi", "Versionbase=223", "DateMIndex=3333333333333333",
                   "[TABLES]", "Nom=ZzT9,0", "[/TABLES]"]
    dico = ecrire(tmp, lignes)
    code, js, err = ajouter(dico, "--dry-run", table="ZzT9", nom="ZzT9_ab", champs="ZzA,ZzB,Dos")
    assert code == 0, (js or {}).get("error") or err[:300]
    cle = [(c["nom"], c["position"], c["taille"]) for c in js["index"]["champs"]]
    assert cle == [("ZzA", 1, 5), ("ZzB", 6, 12), ("Dos", 18, 3)], cle


@cas("2. #993 : DICT17 -- un [INDEX] sans ligne [INDEXL] est signale (il serait ignore)")
def cas2(tmp):
    dico = ecrire(tmp, dictionnaire(sans_indexl="Index_C"))
    code, v = valider(dico, "ZzS1")
    d17 = [e["message"] for e in v["errors"] if e["rule"] == "DICT17"]
    assert code == 1 and not v["valid"] and d17, v
    assert "Index_C" in d17[0] and "Nom=Zzbase,<table>,Index_C,0" in d17[0], d17
    return d17[0]


@cas("3. #993 : DICT17 -- une ligne [INDEXL] qui ne designe aucun [INDEX] est signalee")
def cas3(tmp):
    dico = ecrire(tmp, dictionnaire(indexl_en_trop="Nom=Zzbase,ZzS1,Index_Zz,0"))
    code, v = valider(dico, "ZzS1")
    d17 = [e["message"] for e in v["errors"] if e["rule"] == "DICT17"]
    assert code == 1 and d17 and "Index_Zz" in d17[0], v


@cas("4. DICT17 : un dictionnaire sain ne leve rien ; une ligne qui cite l'Alias= au lieu du Nom= est signalee")
def cas4(tmp):
    lignes = dictionnaire()
    dico = ecrire(tmp, lignes)
    for t in ("ZzS1", "ZzS2", "ZzT3"):
        code, v = valider(dico, t)
        assert code == 0 and v["valid"], (t, v["errors"])
    i = lignes.index("[INDEXL]")
    lignes[i:i] = index("Zzbase", "ZzS2_lib", " ", "Ce1,2,2,n,1,n", [("Dos", 1)], alias="ZzLibCle")
    j = lignes.index("[/INDEXL]")
    lignes[j:j] = ["Nom=Zzbase,ZzS2,ZzLibCle,0"]
    code, v = valider(ecrire(tmp, lignes, "alias.dhsd"), "ZzS2")
    d17 = " ".join(e["message"] for e in v["errors"] if e["rule"] == "DICT17")
    assert code == 1 and "Alias= de l'index 'ZzS2_lib'" in d17, v["errors"]
    lignes[j] = "Nom=Zzbase,ZzS2,ZzS2_lib,0"           # le Nom= : rien a signaler
    code, v = valider(ecrire(tmp, lignes, "nom.dhsd"), "ZzS2")
    assert code == 0, v["errors"]


@cas("4b. DICT17 vaut aussi dans un dictionnaire de surcharge (table specifique, fichier specifique)")
def cas4b(tmp):
    lignes = dictionnaire(sans_indexl="Index_C")
    k = lignes.index("Nom=zzdd.dhsd,zzdd.dhsd,1")
    lignes[k] = "Nom=zzstd.dhsd,zzstd.dhsd,1"          # en-tete d'une surcharge du standard zzstd
    code, v = valider(ecrire(tmp, lignes, "zzstdu.dhsd"), "ZzS1")
    d17 = [e for e in v["errors"] if e["rule"] == "DICT17"]
    assert code == 1 and d17, v
    assert not [n for n in v.get("non_verifie", []) if n["rule"] == "DICT17"], v["non_verifie"]


@cas("5. Decision : l'index ajoute est NOMME -- lettre a blanc, ligne Alias=, aucune lettre prise")
def cas5(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = ajouter(dico)
    assert code == 0, err
    _d, bloc = bloc_de(lignes_de(dico), "ZzS1_cli")
    cle = [l for l in bloc if l.startswith("CLE=")][0]
    assert cle.split(",")[1] == " ", cle
    assert bloc[bloc.index(cle) + 1] == "Alias=ZzS1_cli", bloc
    dico2 = ecrire(tmp, dictionnaire(), "cle.dhsd")
    code, js, err = ajouter(dico2, "--key-name", "ZzCleCli")
    _d, bloc = bloc_de(lignes_de(dico2), "ZzS1_cli")
    assert code == 0 and "Alias=ZzCleCli" in bloc, bloc
    return cle


@cas("6. Decision : la date de modification des index du fichier (DateMIndex) est mise a jour")
def cas6(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = ajouter(dico)
    assert code == 0, err
    apres = lignes_de(dico)
    _d, bloc = bloc_de(apres, "ZzS1_cli")
    date_m = [l for l in bloc if l.startswith("DateM=")][0][6:]
    dates = [l for l in apres if l.startswith("DateMIndex=")]
    assert dates == ["DateMIndex=1111111111111111", "DateMIndex=" + date_m], dates
    assert js["date_m_index"] == {"avant": "2222222222222222", "apres": date_m}, js["date_m_index"]
    # Absente, elle est ajoutee au fichier de l'index, avant son [TABLES]
    dico2 = ecrire(tmp, dictionnaire(date_index=False), "sans.dhsd")
    code, js, err = ajouter(dico2)
    apres = lignes_de(dico2)
    k = apres.index("Nom=Zzbase,Fichier deux tables,1")
    assert code == 0 and apres[k + 4] == "DateMIndex=" + js["date_m_index"]["apres"] \
        and apres[k + 5] == "[TABLES]", apres[k:k + 6]


@cas("7. Decision : type 1 (normal) par defaut -- la condition est l'identifiant de la table")
def cas7(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = ajouter(dico)
    assert code == 0, err
    assert js["index"]["ligne_cle"] == "CLE=Zzbase, ,Ce1,2,1,n,1,n", js["index"]["ligne_cle"]
    # Une table sans identifiant : pas de condition (forme du standard ,1,032)
    code, js, err = ajouter(dico, "--base", "Zzautre", table="ZzT3", nom="ZzT3_code",
                            champs="ZzCode")
    assert code == 0, err
    assert js["index"]["ligne_cle"] == "CLE=Zzautre, ,,1,032,n,1,n", js["index"]["ligne_cle"]


@cas("8. Decision : condition d'egalite -- type 1 par defaut, type 4 sur demande")
def cas8(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = ajouter(dico, "--condition", "ZzEtat=1", "--dry-run")
    assert code == 0 and js["index"]["ligne_cle"] == "CLE=Zzbase, ,ZzEtat,2,1,n,1,n", (err, js)
    code, js, err = ajouter(dico, "--condition", "ZzEtat=1", "--type", "4")
    assert code == 0 and js["index"]["ligne_cle"] == "CLE=Zzbase, ,ZzEtat,2,1,n,4,n", (err, js)


@cas("9. Decision : condition qui n'est pas une egalite -> refus (type 4 impose, code non documente)")
def cas9(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    code, js, err = ajouter(dico, "--condition", "ZzEtat<>1", "--type", "4")
    assert code == 1 and "type 4" in js["error"] and "egalite" in js["error"], (code, js)
    assert octets(dico) == avant and not os.path.exists(dico + ".devkit.bak")


@cas("10. Decision : types 2, 3, 5 refuses (plusieurs tables ou descriptions), 4 sans condition refuse")
def cas10(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    for t in ("2", "3", "5"):
        code, js, err = ajouter(dico, "--type", t)
        assert code == 1 and "une seule table" in js["error"], (t, js)
    code, js, err = ajouter(dico, "--type", "4")
    assert code == 1 and "--condition" in js["error"], js
    assert octets(dico) == avant


@cas("11. Filet : sauvegarde <fichier>.devkit.bak, la copie .bak du collaborateur jamais touchee")
def cas11(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    with open(dico + ".bak", "wb") as fh:
        fh.write(b"copie du collaborateur")
    code, js, err = ajouter(dico)
    assert code == 0, err
    assert js["backup"] and js["backup"].endswith("zzdd.dhsd.devkit.bak"), js["backup"]
    assert octets(dico + ".devkit.bak") == avant
    assert octets(dico + ".bak") == b"copie du collaborateur"


@cas("11b. Filet : un refus d'encodage ne laisse ni ecriture ni sauvegarde")
def cas11b(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    code, js, err = ajouter(dico, "--label", "C\u0153ur")
    assert code == 1 and "INTACT" in js["error"], js
    assert octets(dico) == avant and not os.path.exists(dico + ".devkit.bak")


@cas("11c. Filet : sauvegarde impossible ou dictionnaire en lecture seule -> refus en JSON, rien ecrit")
def cas11c(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    os.makedirs(os.path.join(dico + ".devkit.bak", "occupe"))
    code, js, err = ajouter(dico)
    assert code == 2 and js and js["status"] == "error" and octets(dico) == avant, (code, err[-300:])
    shutil.rmtree(dico + ".devkit.bak")
    os.chmod(dico, stat.S_IREAD)
    try:
        code, js, err = ajouter(dico)
        code2, js2, err2 = ajouter(dico, "--no-backup")
    finally:
        os.chmod(dico, stat.S_IWRITE)
    assert code == 2 and js and "lecture seule" in js["error"], (code, err[-300:])
    assert code2 == 2 and js2 and "ecriture impossible" in js2["error"], (code2, err2[-300:])
    assert octets(dico) == avant and not os.path.exists(dico + ".devkit.bak")


@cas("12. Filet : --dry-run n'ecrit rien et rend ce qui serait ecrit")
def cas12(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    code, js, err = ajouter(dico, "--dry-run")
    assert code == 0 and js["dry_run"] and js["index"]["ligne_cle"], (code, js)
    assert octets(dico) == avant and not os.path.exists(dico + ".devkit.bak")
    assert js["indexl"] == "Nom=Zzbase,ZzS1,ZzS1_cli,0", js["indexl"]


@cas("13. DateM au format du standard (FILETIME du jour, 16 chiffres hexa majuscules), Version= a 5 valeurs")
def cas13(tmp):
    dico = ecrire(tmp, dictionnaire())
    code, js, err = ajouter(dico)
    _d, bloc = bloc_de(lignes_de(dico), "ZzS1_cli")
    date_m = [l for l in bloc if l.startswith("DateM=")][0][6:]
    assert re.fullmatch(r"[0-9A-F]{16}", date_m), date_m
    ecart = abs((filetime(date_m) - datetime.datetime.now(datetime.timezone.utc)).total_seconds())
    assert ecart < 600, "FILETIME a %d s de maintenant" % ecart
    version = bloc[1].split(",")
    assert len(version) == 5 and version[0] == "Version=1" and version[2] == LOGIN.ljust(20), version


@cas("14. Refus : nom deja employe dans le fichier, champ absent, table rattachee a aucun fichier")
def cas14(tmp):
    dico = ecrire(tmp, dictionnaire())
    avant = octets(dico)
    code, js, err = ajouter(dico, nom="Index_C")
    assert code == 1 and "deja employe" in js["error"], js
    code, js, err = ajouter(dico, champs="Dos,ZzInconnu")
    assert code == 1 and "ZzInconnu" in js["error"], js
    lignes = dictionnaire()
    lignes.remove("Nom=ZzS2,0")
    dico2 = ecrire(tmp, lignes, "orpheline.dhsd")
    code, js, err = ajouter(dico2, table="ZzS2", champs="Dos")
    assert code == 1 and "aucun fichier" in js["error"], js
    code, js, err = ajouter(dico, champs="Dos,ZzStruct.Code")
    assert code == 1 and "structure" in js["error"], js
    lignes = dictionnaire()
    k = lignes.index("Nom=ZzLib,18,2,N,0,0,N,3")
    lignes[k:k] = ["TableInsere=ZzS2,58,44,0,1"]       # ZzS1 insere ZzS2 : ses champs n'y sont pas nommes
    code, js, err = ajouter(ecrire(tmp, lignes, "insere.dhsd"), champs="Dos,ZzInsere")
    assert code == 1 and "TableInsere" in js["error"] and "ZzInsere" in js["error"], js
    assert octets(dico) == avant


@cas("14b. Table dans deux fichiers : refus sans --base, qui nomme les fichiers comme le dictionnaire")
def cas14b(tmp):
    lignes = dictionnaire()
    k = lignes.index("Nom=ZzT3,0")
    lignes[k:k] = ["Nom=ZzS1,0"]                       # ZzS1 aussi dans le fichier Zzautre
    dico = ecrire(tmp, lignes)
    code, js, err = ajouter(dico)
    assert code == 1 and "Zzautre, Zzbase" in js["error"], js
    code, js, err = ajouter(dico, "--base", "ZZBASE", "--dry-run")
    assert code == 0 and js["base"] == "Zzbase" and js["indexl"] == "Nom=Zzbase,ZzS1,ZzS1_cli,0", js


@cas("15. Surcharge : une table du standard n'est pas indexee par l'outil, qui renvoie a la page")
def cas15(tmp):
    lignes = [";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzstd.dhsd,zzstd.dhsd,1",
              "[TABLEU]", V, "Nom=ZzStd,Table standard,1", "DateM=0011223344556677",
              "[BASEU]", V, "Nom=Zzstdbase,Fichier standard,1", "DateM=0011223344556677",
              "DateMIndex=3333333333333333", "[TABLES]", "[/TABLES]",
              "[INDEXL]", "[/INDEXL]"]
    dico = ecrire(tmp, lignes, "zzstdu.dhsd")
    code, js, err = ajouter(dico, table="ZzStd", champs="Dos")
    assert code == 1 and "dhsd-surcharge-indexes.md" in js["error"], js


# --------------------------------------------------------------------------

def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="dhsd_index_")
        try:
            note = fn(tmp)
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
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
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
