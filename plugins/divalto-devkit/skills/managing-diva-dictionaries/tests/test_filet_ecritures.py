#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un filet sous chaque ecriture de dictionnaire (#910).

Le cas du partenaire : un champ ajoute a une table standard par
`generate_surcharge_field.py --append-to` dans la surcharge de production -- ecrit
correctement, mais sans aucune sauvegarde, et sans moyen de lire AVANT l'offset calcule et la
place restante dans la zone U : il ne restait que 41 octets, et le second champ prevu
(Nature 50) ne rentrait pas.

Regle de sauvegarde (la meme que pour l'ecriture des sources) :
`<fichier>.devkit.bak`, une seule par fichier, remplacee a chaque ecriture -- `backup_replaced`
le dit ; une copie `<fichier>.bak` faite a la main n'est JAMAIS touchee ; une sauvegarde
impossible arrete l'ecriture. Elle vaut pour les trois scripts du skill qui reecrivent un
dictionnaire : deux d'entre eux ecrivaient `<fichier>.bak` -- la copie du collaborateur -- et
laissaient remonter une trace de pile si la copie echouait.

Lancer :
    py managing-diva-dictionaries/tests/test_filet_ecritures.py
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
SURCH = os.path.join(SCRIPTS, "generate_surcharge_field.py")
GEN = os.path.join(SCRIPTS, "generate_dhsd_block.py")
INS = os.path.join(SCRIPTS, "insert_dhsd_blocks.py")
MFN = os.path.join(SCRIPTS, "modify_field_nature.py")
CRLF = chr(13) + chr(10)
ENC = "iso-8859-1"
V = "Version=1,20260101000000,ZZROOT,20260101000000,ZZROOT"

# Une table standard dont la zone utilisateur fait 50 octets
STANDARD = [
    "[DICTIONNAIRE]", "Nom=zzstd,Dictionnaire de test",
    "[CHAMP]", "Nom=UZZTAB,Zone utilisateur,1", "Gel=3", "Nature=50",
    "[CHAMP]", "Nom=ZzCode,Code,1", "Gel=3", "Nature=10",
    "[TABLE]", V, "DateM=AA01", "Nom=ZzTab,Table de test", "Taille=60,60", "[CHAMPS]",
    "Nom=ZzCode,1,2,N,0,0,N,3", "Nom=UZZTAB,11,2,N,0,0,N,3", "[/CHAMPS]",
    "[BASE]", V, "DateM=BB02", "Nom=ZzBase,Fichier de test,1", "Fichier=I,0,ZZBASE.dhfi",
    "[TABLES]", "Nom=ZzTab,0", "[/TABLES]",
]
# Un dictionnaire propre : un champ dont on change la Nature, une base ou inserer
PROPRE = [
    ";>xwinobj      dictionnaire", "[Dictionnaire]", V, "Nom=zzdd.dhsd,zzdd.dhsd,1",
    "[CHAMP]", V, "Nom=Dos,Dossier,1", "Gel=3", "Nature=8", "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMP]", V, "Nom=ZzLib,Libelle,1", "Gel=3", "Nature=20", "Flags=o,1,n,n,n,n,n,n,n",
    "[TABLE]", V, "Nom=ZzPrinc,Principale,1", "Taille=29,29", "Pack=0,0", "CE=Ce1,1",
    "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=ZzLib,10,2,N,0,0,N,3",
    "[/CHAMPS]",
    "[BASE]", V, "Nom=Zzfic,Fichier,1", "DateM=0011223344556677", "Fichier=I,0,ZZFIC.dhfi",
    "Versionbase=223", "DateMIndex=0011223344556677", "[TABLES]", "Nom=ZzPrinc,0", "[/TABLES]",
    "[INDEX]", V, "Nom=Index_A,Index_A,1", "DateM=0011223344556677",
    "CLE=Zzfic,A,Ce1,2,1,n,1,n", "[CHAMPS]", "Nom=Dos,1,0,", "[/CHAMPS]", "[/INDEX]",
    "[INDEXL]", "Nom=Zzfic,ZzPrinc,Index_A,0", "[/INDEXL]",
]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(chemin, lignes):
    with open(chemin, "wb") as fh:
        fh.write((CRLF.join(lignes) + CRLF).encode(ENC))
    return chemin


def octets(p):
    with open(p, "rb") as fh:
        return fh.read()


def instantane(dossier):
    """{nom: sha256} de tout ce que contient le dossier (repertoires compris)."""
    out = {}
    for n in sorted(os.listdir(dossier)):
        p = os.path.join(dossier, n)
        out[n] = hashlib.sha256(octets(p)).hexdigest() if os.path.isfile(p) else "<rep>"
    return out


def run(args):
    r = subprocess.run([sys.executable] + args, capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    i = out.find("{")
    js = None
    if i >= 0:
        try:
            js = json.loads(out[i:])
        except ValueError:
            js = None
    if js is None:
        i = err.find("{")
        if i >= 0:
            try:
                js = json.loads(err[i:])
            except ValueError:
                js = None
    return r.returncode, js, out + err


def surcharge(tmp):
    """Standard + surcharge de depart qui ancre deja 9 octets : 41 libres, comme le partenaire."""
    std = ecrire(os.path.join(tmp, "zzstd.dhsd"), STANDARD)
    sur = os.path.join(tmp, "zzstdu.dhsd")
    code, js, txt = run([SURCH, "--dhsd-standard", std, "--table", "ZzTab", "--field-name",
                         "zzExistant", "--nature", "9", "--label", "Existant", "--user",
                         "zzdev", "--output", sur])
    assert code == 0, "fixture : " + txt[-300:]
    return std, sur


def ajouter(std, sur, champ="zzAjout", nature="1,0", *extra):
    return run([SURCH, "--dhsd-standard", std, "--table", "ZzTab", "--field-name", champ,
                "--nature", nature, "--label", "Ajout", "--user", "zzdev",
                "--append-to", sur] + list(extra))


def bloquer_sauvegarde(chemin):
    """Rend la sauvegarde impossible : un repertoire non vide a son nom."""
    os.makedirs(os.path.join(chemin + ".devkit.bak", "occupe"))


@cas("1. #910 : --append-to sauvegarde la surcharge en <fichier>.devkit.bak avant d'ecrire")
def cas1(tmp):
    std, sur = surcharge(tmp)
    avant = octets(sur)
    code, js, txt = ajouter(std, sur)
    assert code == 0, txt[-300:]
    assert js["backup"] and js["backup"].endswith("zzstdu.dhsd.devkit.bak"), js.get("backup")
    assert octets(sur + ".devkit.bak") == avant, "la sauvegarde ne porte pas l'etat d'avant"
    assert octets(sur) != avant
    if os.name == "nt":                       # cachee, comme les sauvegardes des sources
        import ctypes
        attributs = ctypes.windll.kernel32.GetFileAttributesW(sur + ".devkit.bak")
        assert attributs != -1 and attributs & 0x02, "sauvegarde non cachee : %r" % attributs
    return "sauvegarde %s" % os.path.basename(js["backup"])


@cas("2. #910 : --dry-run n'ecrit rien et rend l'offset et la place restante de l'ecriture")
def cas2(tmp):
    std, sur = surcharge(tmp)
    photo = instantane(tmp)
    code, apercu, txt = ajouter(std, sur, "zzAjout", "1,0", "--dry-run")
    assert code == 0, txt[-300:]
    assert instantane(tmp) == photo, "le dossier a change pendant l'apercu"
    assert apercu["dry_run"] is True and apercu["backup"] is None
    assert (apercu["offset_in_container"], apercu["capacity_remaining"]) == (10, 40), apercu
    code, reel, txt = ajouter(std, sur)
    assert code == 0, txt[-300:]
    assert (reel["offset_in_container"], reel["capacity_remaining"]) == (10, 40), reel
    return "apercu = ecriture : offset 10, reste 40 octets -- le champ de Nature 50 ne rentrera pas"


@cas("2b. --dry-run en creation (--output) : aucun fichier cree, le JSON de l'ecriture")
def cas2b(tmp):
    std = ecrire(os.path.join(tmp, "zzstd.dhsd"), STANDARD)
    sur = os.path.join(tmp, "zznouveau.dhsd")
    code, js, txt = run([SURCH, "--dhsd-standard", std, "--table", "ZzTab", "--field-name",
                         "zzPremier", "--nature", "9", "--label", "Premier", "--user", "zzdev",
                         "--output", sur, "--dry-run"])
    assert code == 0 and not os.path.exists(sur), (code, txt[-300:])
    assert js["dry_run"] is True and (js["offset_in_container"], js["capacity_remaining"]) == (1, 41), js


@cas("3. #910 : l'apercu dit AVANT toute ecriture que le second champ (Nature 50) ne rentre pas")
def cas3(tmp):
    std, sur = surcharge(tmp)
    photo = instantane(tmp)
    code, js, txt = ajouter(std, sur, "zzTropGrand", "50", "--dry-run")
    assert code == 2 and "depassee" in txt, (code, txt[-300:])
    assert instantane(tmp) == photo


@cas("4. Decision : la sauvegarde est remplacee a chaque ecriture, la copie .bak du collaborateur jamais")
def cas4(tmp):
    std, sur = surcharge(tmp)
    with open(sur + ".bak", "wb") as fh:
        fh.write(b"copie du collaborateur")
    code, js1, txt = ajouter(std, sur, "zzUn")
    assert code == 0 and js1["backup_replaced"] is False, txt[-300:]
    entre_deux = octets(sur)
    code, js2, txt = ajouter(std, sur, "zzDeux")
    assert code == 0 and js2["backup_replaced"] is True, txt[-300:]
    assert octets(sur + ".devkit.bak") == entre_deux, "la sauvegarde doit porter l'etat d'avant la DERNIERE ecriture"
    assert octets(sur + ".bak") == b"copie du collaborateur"


@cas("5. --no-backup s'en passe ; une sauvegarde impossible arrete l'ecriture, surcharge intacte")
def cas5(tmp):
    std, sur = surcharge(tmp)
    code, js, txt = ajouter(std, sur, "zzSans", "1,0", "--no-backup")
    assert code == 0 and js["backup"] is None and not os.path.exists(sur + ".devkit.bak"), txt[-300:]
    bloquer_sauvegarde(sur)
    avant = octets(sur)
    code, js, txt = ajouter(std, sur, "zzBloque")
    assert code == 2 and octets(sur) == avant, (code, txt[-300:])
    assert "INTACT" in txt and "Traceback" not in txt, txt[-300:]


def blocs(tmp):
    p = os.path.join(tmp, "blocs.json")
    params = {"table": "ZzNeuve", "ce_value": "B", "base": "Zzneuve", "dict_name": "zzdd",
              "fields": [{"name": "ZzVal", "nature": "10", "description": "Valeur"}],
              "indexes": [{"name": "Index_A", "fields": ["Dos", "ZzVal"]}]}
    r = subprocess.run([sys.executable, GEN, "--stdin", "--output", p, "--user", "zzdev"],
                       input=json.dumps(params).encode("utf-8"), capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-300:]
    return p


@cas("6. Regle commune : insert_dhsd_blocks.py sauvegarde en .devkit.bak et ne touche pas la copie .bak")
def cas6(tmp):
    dico = ecrire(os.path.join(tmp, "zzdd.dhsd"), PROPRE)
    avant = octets(dico)
    with open(dico + ".bak", "wb") as fh:
        fh.write(b"copie du collaborateur")
    code, js, txt = run([INS, "--dhsd", dico, "--blocks", blocs(tmp)])
    assert code == 0, txt[-300:]
    assert js["backup"].endswith(".devkit.bak") and octets(dico + ".devkit.bak") == avant, js["backup"]
    assert octets(dico + ".bak") == b"copie du collaborateur", "la copie du collaborateur a ete ecrasee"


@cas("6b. Defaut ancien : un dictionnaire cache reste cache apres l'ecriture")
def cas6b(tmp):
    if os.name != "nt":
        return "sans objet hors Windows"
    import ctypes
    dico = ecrire(os.path.join(tmp, "zzdd.dhsd"), PROPRE)
    ctypes.windll.kernel32.SetFileAttributesW(dico, 0x02)
    avant = octets(dico)
    code, js, txt = run([INS, "--dhsd", dico, "--blocks", blocs(tmp)])
    attributs = ctypes.windll.kernel32.GetFileAttributesW(dico)
    ctypes.windll.kernel32.SetFileAttributesW(dico, 0x80)
    assert code == 0 and octets(dico) != avant, txt[-300:]
    assert attributs != -1 and attributs & 0x02, "le dictionnaire n'est plus cache : %r" % attributs


@cas("7. Defaut ancien : insert_dhsd_blocks.py, sauvegarde impossible -> refus propre, fichier intact")
def cas7(tmp):
    dico = ecrire(os.path.join(tmp, "zzdd.dhsd"), PROPRE)
    bloquer_sauvegarde(dico)
    avant = octets(dico)
    code, js, txt = run([INS, "--dhsd", dico, "--blocks", blocs(tmp)])
    assert code == 2 and octets(dico) == avant, (code, txt[-300:])
    assert "Traceback" not in txt and "INTACT" in " ".join(js["errors"]), txt[-300:]


@cas("8. Regle commune : modify_field_nature.py sauvegarde en .devkit.bak et ne touche pas la copie .bak")
def cas8(tmp):
    dico = ecrire(os.path.join(tmp, "zzdd.dhsd"), PROPRE)
    avant = octets(dico)
    with open(dico + ".bak", "wb") as fh:
        fh.write(b"copie du collaborateur")
    code, js, txt = run([MFN, "--path", dico, "--field", "ZzLib", "--new-nature", "30"])
    assert code == 0, txt[-300:]
    assert js["backup"].endswith(".devkit.bak") and octets(dico + ".devkit.bak") == avant
    assert octets(dico + ".bak") == b"copie du collaborateur", "la copie du collaborateur a ete ecrasee"


@cas("9. Defaut ancien : modify_field_nature.py, sauvegarde impossible -> refus propre, fichier intact")
def cas9(tmp):
    dico = ecrire(os.path.join(tmp, "zzdd.dhsd"), PROPRE)
    bloquer_sauvegarde(dico)
    avant = octets(dico)
    code, js, txt = run([MFN, "--path", dico, "--field", "ZzLib", "--new-nature", "30"])
    assert code == 2 and octets(dico) == avant, (code, txt[-300:])
    assert "Traceback" not in txt and "INTACT" in txt, txt[-300:]


@cas("9b. Dictionnaire en lecture seule : refus propre, ni ecriture ni sauvegarde")
def cas9b(tmp):
    dico = ecrire(os.path.join(tmp, "zzdd.dhsd"), PROPRE)
    avant = octets(dico)
    os.chmod(dico, stat.S_IREAD)
    try:
        code, js, txt = run([MFN, "--path", dico, "--field", "ZzLib", "--new-nature", "30"])
        code2, js2, txt2 = run([INS, "--dhsd", dico, "--blocks", blocs(tmp)])
        code3, js3, txt3 = run([MFN, "--path", dico, "--field", "ZzLib", "--new-nature", "30",
                                "--no-backup"])
    finally:
        os.chmod(dico, stat.S_IWRITE)
    assert code == 2 and "lecture seule" in txt and "Traceback" not in txt, (code, txt[-300:])
    assert code2 == 2 and "lecture seule" in " ".join(js2["errors"]), (code2, txt2[-300:])
    assert code3 == 2 and "ecriture impossible" in txt3 and "Traceback" not in txt3, (code3, txt3[-300:])
    assert octets(dico) == avant and not os.path.exists(dico + ".devkit.bak")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="dhsd_filet_")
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
