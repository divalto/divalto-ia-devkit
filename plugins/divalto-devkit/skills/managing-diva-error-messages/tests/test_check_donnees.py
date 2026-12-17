#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`manage_error_messages.py` lit aussi le fichier des donnees (.dhfd) de la paire.

Defaut ancien : le script ne lisait que l'index (.dhfi, cle A). Un message present dans les
donnees et absent de l'index rendait `found: false`, comme un message jamais cree -- et la
page disait alors de l'ajouter, ce qui fait un doublon (la DLL accepte un second enregistrement
du meme numero sans erreur). Rejoue avec la vraie DLL sur une copie d'une paire du standard dont
l'index ne porte pas un message ajoute aux donnees : `found: false`, exit 1, rien d'autre.

Ce que les cas gardent :
  1. present en donnees, absent de l'index : `etat` « hors index », exit 3, libelle lu, conseil
     qui dit de ne pas l'ajouter ;
  2. absent des deux fichiers : `etat` « absent », exit 1 (seul cas ou l'ajout est le remede) ;
  3. dans l'index : exit 0 ; deux enregistrements du meme numero sont rendus tous les deux ;
  4. dans l'index une fois, dans les donnees deux fois (un message hors index rajoute) : doublon ;
  5. le .dhfd introuvable : refus (exit 2), jamais un « absent » par defaut ;
  6. `--list` et `--diff` listent les messages hors index (un message specifique hors index
     sortait de l'arbitrage downgrade sans bruit) ;
  7. la page documente chaque `etat` et le code de sortie 3 ;
  8. les commentaires et bandeaux de section (`;*`, `+-----`, `¦ Titre`, `*`, ligne vide), qui
     portent au standard le numero d'un vrai code, ne font pas un doublon : seuls deux MESSAGES
     en font un (424 codes du standard etaient dits doublon a tort) ;
  9. un chemin `--file` relatif se lit (la DLL refuse un chemin relatif : code 20) ;
 10. la longueur des enregistrements du .dhfd varie (200 dans tout un fichier du standard, 76 et
     102 dans un autre) : un message hors index y est vu ;
 11. le skill copie seul se lance sans `--read-isam-script` : sa copie locale
     `scripts/_read_isam.py` (l'option etait obligatoire et visait un autre skill).

La DLL est remplacee par un faux `read_isam.py` (l'argument `--read-isam-script` du script) qui
rend la vue de l'index, et refuse comme elle un chemin relatif ; le .dhfd est fabrique a la
disposition du standard : en-tete de 1 024 octets, puis par enregistrement deux octets de
longueur (poids forts d'abord, 00 CE = 206 le plus souvent) et les octets de XErr.

Rejouer contre une autre version du script : variable MANAGE_ERROR_MESSAGES_SCRIPT.

Lancer :
    py managing-diva-error-messages/tests/test_check_donnees.py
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
SCRIPT = os.environ.get("MANAGE_ERROR_MESSAGES_SCRIPT") or os.path.join(SKILL, "scripts", "manage_error_messages.py")
PAGE = os.path.join(SKILL, "SKILL.md")
TMP = None

FAUX_READ_ISAM = '''import json, os, sys
fichier = sys.argv[sys.argv.index("--file") + 1]
if not os.path.isabs(fichier):
    print("Erreur : Erreur ouverture fichier: code 20", file=sys.stderr)
    sys.exit(2)
with open(fichier + ".index.json", encoding="utf-8") as f:
    records = json.load(f)
json.dump({"success": bool(records), "file": fichier, "records": records, "count": len(records)}, sys.stdout)
sys.exit(0 if records else 1)
'''


def enreg(numero, texte, longueur=206, niveau="0"):
    corps = (niveau + "%5d" % numero + texte.ljust(200)).encode("windows-1252")[:longueur]
    return b"\x00" + bytes([longueur]) + corps


def paire(nom, index, donnees, avec_dhfd=True):
    """index / donnees : listes de (numero, libelle[, longueur]). Rend le chemin du .dhfi."""
    dhfi = os.path.join(TMP, nom + ".dhfi")
    with open(dhfi, "wb") as f:
        f.write(b"\x00" * 1024)
    with open(dhfi + ".index.json", "w", encoding="utf-8") as f:
        json.dump([{"Errnum": "%5d" % e[0], "Errtxt": e[1], "Nivalerte": "0"} for e in index], f)
    if avec_dhfd:
        with open(os.path.join(TMP, nom + ".dhfd"), "wb") as f:
            f.write(b"\x00" * 1024 + b"".join(enreg(*e) for e in donnees))
    return dhfi


def lancer(dhfi, *mode, cwd=None):
    r = subprocess.run([sys.executable, SCRIPT, "--file", dhfi,
                        "--read-isam-script", os.path.join(TMP, "faux_read_isam.py")] + list(mode),
                       capture_output=True, cwd=cwd)
    out = r.stdout.decode("utf-8", "replace")
    return r.returncode, (json.loads(out) if out.strip() else None), r.stderr.decode("utf-8", "replace")


COMMENTAIRE = (0, ";* commentaire")
CONNU = (8764, "Article $1 inexistant")
HORS = (8765, "Famille $1 inexistante")


def test_hors_index():
    """Present dans les donnees, absent de l'index : ni « absent », ni « a ajouter »."""
    dhfi = paire("zzferr", [COMMENTAIRE, CONNU], [COMMENTAIRE, CONNU, HORS])
    rc, js, err = lancer(dhfi, "--check", "8765")
    assert js is not None, "sortie vide (exit %d) : %s" % (rc, err)
    assert js["found"] is False, js
    assert js.get("etat") == "hors index", "l'etat doit dire present en donnees, absent de l'index : %s" % js
    assert rc == 3, "exit %d : un code de sortie distinct de « absent » (1) est attendu" % rc
    assert js.get("message_donnees") == HORS[1], js
    conseil = js.get("conseil", "")
    assert "Ne pas l'ajouter" in conseil and "doublon" in conseil and "cles" in conseil, conseil
    return "8765 : hors index, exit 3, libelle lu dans le .dhfd"


def test_absent():
    """Absent des deux fichiers : le seul cas ou il faut creer le message."""
    dhfi = paire("zzferr", [COMMENTAIRE, CONNU], [COMMENTAIRE, CONNU, HORS])
    rc, js, err = lancer(dhfi, "--check", "8766")
    assert rc == 1 and js["found"] is False, (rc, js, err)
    assert js.get("etat") == "absent", js
    assert "a creer" in js.get("conseil", ""), js
    rc0, js0, _ = lancer(dhfi, "--check", "0")
    assert rc0 == 1 and js0.get("etat") == "absent", "Errnum=0 est un commentaire, pas un code : %s" % js0
    return "8766 : absent, exit 1 ; le commentaire (0) n'est pas un code"


def test_dans_l_index_et_doublon():
    """Dans l'index : exit 0 ; deux MESSAGES du meme numero sont rendus tous les deux."""
    dhfi = paire("zzferr", [CONNU], [CONNU])
    rc, js, err = lancer(dhfi, "--check", "8764")
    assert rc == 0 and js["found"] is True and js["message"] == CONNU[1], (rc, js, err)
    assert js.get("etat") == "dans l'index" and "doublon" not in js, js
    second = (8764, "Second libelle du meme numero")
    dhfi = paire("zzdbl", [CONNU, second], [CONNU, second])
    rc, js, err = lancer(dhfi, "--check", "8764")
    assert rc == 0 and js["found"] is True, (rc, js, err)
    assert js.get("messages") == [CONNU[1], second[1]], "les deux libelles doivent sortir : %s" % js
    assert "2 messages pour ce code (2 dans l'index, 0 dans les donnees seulement)" in js.get("doublon", ""), js
    return "8764 trouve ; doublon : 2 libelles rendus"


# Formes relevees dans les XXferr du standard : enregistrements de commentaire et de bandeau
# qui portent le numero d'un vrai code (une ligne vide, `;*`, `;* <titre>`, un cadre `+---`,
# `¦ <titre>`, `*`).
DECORS = ["", ";*", ";* Budgets (communs)", "+--------------------------------------+",
          "¦   Dossier  Utilisateur", "*", "| Web"]


def test_commentaires_et_bandeaux():
    """Les commentaires et bandeaux du meme numero ne font pas un doublon."""
    index = [(8764, d) for d in DECORS[:3]] + [CONNU] + [(8764, d) for d in DECORS[3:]]
    dhfi = paire("zzdecor", index, index)
    rc, js, err = lancer(dhfi, "--check", "8764")
    assert rc == 0 and js["found"] is True, (rc, js, err)
    assert "doublon" not in js and "messages" not in js and "donnees_hors_index" not in js, (
        "un message entoure de commentaires et de bandeaux n'est pas un doublon : %s" % js)
    # les bandeaux seuls, sans message, non plus
    seuls = [(8766, d) for d in DECORS]
    dhfi = paire("zzbandeau", seuls, seuls)
    rc, js, err = lancer(dhfi, "--check", "8766")
    assert rc == 0 and "doublon" not in js, js
    # et deux messages au milieu des bandeaux en font un
    second = (8764, "Second libelle du meme numero")
    index2 = index + [second]
    dhfi = paire("zzdecor2", index2, index2)
    rc, js, err = lancer(dhfi, "--check", "8764")
    assert js.get("messages") == [CONNU[1], second[1]] and "doublon" in js, js
    return "%d decors : pas de doublon ; deux messages : doublon" % len(DECORS)


def test_chemin_relatif():
    """Un chemin --file relatif se lit (la DLL refuse un chemin relatif : code 20)."""
    paire("zzrel", [CONNU], [CONNU, HORS])
    rc, js, err = lancer("zzrel.dhfi", "--check", "8765", cwd=TMP)
    assert js is not None, "exit %d : %s" % (rc, err.strip()[:200])
    assert rc == 3 and js.get("etat") == "hors index", (rc, js)
    rc, js, err = lancer("zzrel.dhfi", "--check", "8764", cwd=TMP)
    assert rc == 0 and js["found"] is True, (rc, js, err)
    return "relatif : lu, hors index vu"


def test_longueur_variable():
    """Des enregistrements de 200, 102 et 76 octets : un message hors index y est vu."""
    court = (8767, "Taux $1 inexistant", 76)
    moyen = (8768, "Devise $1 inexistante", 102)
    a200 = (8769, "Tarif $1 inexistant", 200)
    dhfi = paire("zzlong", [CONNU[:2] + (200,)], [CONNU[:2] + (200,), court, moyen, a200])
    for n, lib in ((8767, court[1]), (8768, moyen[1]), (8769, a200[1])):
        rc, js, err = lancer(dhfi, "--check", str(n))
        assert rc == 3 and js.get("message_donnees") == lib, (n, rc, js, err)
    rc, js, err = lancer(dhfi, "--list")
    assert [h["code"] for h in js.get("hors_index", [])] == [8767, 8768, 8769], js
    return "76, 102, 200 octets : les trois hors index vus"


def test_rajoute_par_dessus():
    """Dans l'index une fois, dans les donnees deux fois : le doublon est signale."""
    # L'ancien conseil faisait rajouter un message hors index : l'index porte alors le nouvel
    # enregistrement, les donnees les deux. Rejoue avec la vraie DLL sur une copie : « trouve »,
    # un seul libelle, rien ne disait que l'ancien restait dans les donnees.
    ancien = (8764, "Libelle reste hors index")
    dhfi = paire("zzpar", [CONNU], [ancien, CONNU])
    rc, js, err = lancer(dhfi, "--check", "8764")
    assert rc == 0 and js["found"] is True and js["message"] == CONNU[1], (rc, js, err)
    assert js.get("donnees_hors_index") == [ancien[1]], "l'enregistrement hors index doit sortir : %s" % js
    assert "2 messages pour ce code (1 dans l'index, 1 dans les donnees seulement)" in js.get("doublon", ""), js
    rc, js, err = lancer(dhfi, "--list")
    assert js.get("hors_index") == [{"code": 8764, "message": ancien[1]}], js
    return "8764 : 2 en donnees, 1 dans l'index -> doublon ; --list le liste"


def test_donnees_introuvables():
    """Sans le .dhfd, l'absence ne peut pas etre etablie : refus, pas « absent »."""
    dhfi = paire("zzseul", [CONNU], [], avec_dhfd=False)
    rc, js, err = lancer(dhfi, "--check", "8765")
    assert rc == 2 and js is None, "exit %d, sortie %s : un refus est attendu" % (rc, js)
    assert ".dhfd" in err and "introuvable" in err, err
    return "exit 2, le .dhfd manquant est nomme"


def test_list_et_diff():
    """`--list` et `--diff` disent ce que l'index ne porte pas."""
    a = paire("zzferr", [CONNU], [CONNU, HORS])
    b = paire("zzstd", [CONNU], [CONNU])
    rc, js, err = lancer(a, "--list")
    assert rc == 0 and js["total_codes"] == 1, (rc, js, err)
    assert js.get("hors_index") == [{"code": 8765, "message": HORS[1]}], js
    rc, js, err = lancer(a, "--diff", b)
    assert rc == 0 and js["only_in_a"] == [], (rc, js, err)
    assert js.get("hors_index_a") == [{"code": 8765, "message": HORS[1]}], js
    assert js.get("hors_index_b") == [], js
    return "hors_index (list), hors_index_a / hors_index_b (diff)"


def test_page_documente_les_etats():
    """Chaque `etat` emis par le script, et le code de sortie 3, sont expliques par la page."""
    with open(SCRIPT, encoding="utf-8") as f:
        code = f.read()
    etats = re.findall(r'^ETAT_\w+ = "([^"]+)"', code, re.M)
    assert len(etats) == 3, "trois etats attendus dans le script : %s" % etats
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    manquants = [e for e in etats if "`%s`" % e not in page]
    assert not manquants, "etat(s) emis sans explication dans SKILL.md : %s" % manquants
    assert re.search(r"exit 3", page), "le code de sortie 3 n'est pas documente dans SKILL.md"
    return "%d etats et l'exit 3 documentes" % len(etats)


def test_copie_locale_de_read_isam():
    """Le skill copie seul se lance sans --read-isam-script : il lit par sa copie locale."""
    locale = os.path.join(os.path.dirname(SCRIPT), "_read_isam.py")
    assert os.path.isfile(locale), "copie locale absente : scripts/_read_isam.py"
    copie = os.path.join(TMP, "seul", "skills", "managing-diva-error-messages", "scripts")
    shutil.copytree(os.path.dirname(SCRIPT), copie,
                    ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(copie, "_read_isam.py"), "w", encoding="utf-8") as f:
        f.write(FAUX_READ_ISAM)
    dhfi = paire("zzcopie", [CONNU], [CONNU])
    r = subprocess.run([sys.executable, os.path.join(copie, os.path.basename(SCRIPT)),
                        "--file", dhfi, "--check", "8764"], capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    assert r.returncode == 0 and out.strip(), "exit %d : %s" % (
        r.returncode, r.stderr.decode("utf-8", "replace")[-300:])
    assert json.loads(out)["found"] is True, out
    return "exit 0 sans --read-isam-script, sans reading-isam-files a cote"


def test_piege_extracteur_sans_cas_vecu():
    """Le piege de l'extracteur naif garde son mecanisme, sans le cas vecu non reproduit (#106)."""
    textes = []
    for rel in (os.path.join("reference", "error-message-files.md"), "evals.json"):
        with open(os.path.join(SKILL, rel), encoding="utf-8") as f:
            textes.append(" ".join(f.read().split()))
    page, evals = textes
    assert "rate tous les codes < 5 chiffres" in page and "4699" in page, \
        "le mecanisme de la cle cadree a droite ou notre mesure par la DLL a disparu"
    trace = re.search(r"2182|Cas reel|conclusion erronee|aurait \*\*detruit", page + " " + evals)
    assert not trace, "cas vecu non reproduit revenu : %s" % (trace.group(0) if trace else "")
    return "mecanisme et mesure ISAM gardes, chiffre et recit du partenaire retires"


CAS = [test_hors_index, test_absent, test_dans_l_index_et_doublon, test_rajoute_par_dessus,
       test_donnees_introuvables, test_list_et_diff, test_page_documente_les_etats,
       test_commentaires_et_bandeaux, test_chemin_relatif, test_longueur_variable,
       test_copie_locale_de_read_isam, test_piege_extracteur_sans_cas_vecu]


def preparer():
    global TMP
    TMP = tempfile.mkdtemp(prefix="zz_messages_")
    with open(os.path.join(TMP, "faux_read_isam.py"), "w", encoding="utf-8") as f:
        f.write(FAUX_READ_ISAM)


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    preparer()
    echecs = []
    try:
        for fn in CAS:
            try:
                note = fn()
                print("  OK    %s\n          -> %s" % (fn.__doc__.strip().splitlines()[0], note))
            except AssertionError as e:
                echecs.append(fn.__name__)
                print("  ECHEC %s\n          %s" % (fn.__doc__.strip().splitlines()[0], str(e)[:400]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("BILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
else:
    preparer()
