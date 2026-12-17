#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Une source du used-set illisible arrete le script ; un chemin relatif marche.

Le script remplacait par un ensemble VIDE une lecture ISAM en echec : `read_isam.py` sortait en
erreur, un avertissement partait sur stderr, et le JSON proposait comme libres des numeros deja
enregistres -- exit 0. Le cas le plus courant etait un chemin RELATIF : la DLL ISAM le refuse
(code 20, fichier introuvable) alors que le fichier existe. Mesure sur une copie de `a5f.dhfi`
passee en `--a5fu` : 2 398 zooms lus en chemin absolu, 0 en relatif, et 234 numeros pris rendus
libres.

Aucune DLL ni fichier ERP requis : un FAUX lecteur, ecrit dans un dossier temporaire, prend la
place de `read_isam.py` (`--read-isam-script` est un parametre). Il reproduit la sortie mesuree
du vrai : exit 2 et « code 20 » sur un chemin relatif.

Cas :
  1. le lecteur sort en erreur (code 20), par chacune des trois options `.dhfi` : exit 2, rien
     sur stdout, le message nomme le fichier et la cause ;
  2. `--a5fu` en chemin RELATIF, lecteur qui ne lit qu'un chemin absolu : le zoom enregistre
     est vu, le numero suivant est propose ;
  3. le lecteur plante (trace Python, exit 1, stdout vide) ; il sort en 0 sans JSON : exit 2 ;
  4. temoin : un `.dhfi` lu sans aucun enregistrement (exit 1, `records` vide) n'est pas une
     erreur -- zero zoom, exit 0 ;
  5. un `.dhfi`, `a5tczoom` absents, un `--specifs-root` qui n'est pas un dossier : exit 2 ;
  6. temoin : chemin absolu, lecture nominale ;
  7. le skill copie seul (sans `reading-isam-files` a cote) lit `--a5fu` par sa copie locale
     `scripts/_read_isam.py` et sa structure `scripts/structure_a5f_m4.json`, sans option.

Lancer :
    py allocating-zoom-numbers/tests/test_lecture_sources.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "find_free_zoom.py")

FAUX_LECTEUR = r'''
import json, os, sys
mode = os.environ.get("FAUX_LECTEUR_MODE", "")
fichier = sys.argv[sys.argv.index("--file") + 1]
if mode == "code20" or (mode == "absolu" and not os.path.isabs(fichier)):
    print("Erreur : Erreur ouverture fichier: code 20", file=sys.stderr)
    sys.exit(2)
if mode == "plante":
    raise RuntimeError("lecteur en panne")
if mode == "pas_json":
    print("pas du JSON")
    sys.exit(0)
if mode == "vide":
    print(json.dumps({"success": False, "file": fichier, "records": [], "count": 0}))
    sys.exit(1)
print(json.dumps({"success": True, "file": fichier, "records": [{"ZoomNum": "60000"}], "count": 1}))
sys.exit(0)
'''

TMP = tempfile.mkdtemp(prefix="lecture_sources_")
LECTEUR = os.path.join(TMP, "faux_read_isam.py")
io.open(LECTEUR, "w", encoding="utf-8", newline="").write(FAUX_LECTEUR)
STRUCTURE = os.path.join(TMP, "structure.json")
io.open(STRUCTURE, "w", encoding="utf-8", newline="").write("{}")
A5TCZOOM = os.path.join(TMP, "a5tczoom.dhsp")
with open(A5TCZOOM, "wb") as f:
    f.write("; constantes de zoom\r\nC_ZOOM_Essai_9001 = 9001\r\n".encode("iso-8859-1"))
DHFI = os.path.join(TMP, "a5fu.dhfi")
with open(DHFI, "wb") as f:
    f.write(b"")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lancer(*args, mode="", a5tczoom=A5TCZOOM, cwd=None):
    env = dict(os.environ, FAUX_LECTEUR_MODE=mode)
    r = subprocess.run([sys.executable, SCRIPT, "--a5tczoom", a5tczoom, "--range", "60000-60002",
                        "--read-isam-script", LECTEUR, "--structure", STRUCTURE] + list(args),
                       capture_output=True, env=env, cwd=cwd)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    try:
        js = json.loads(out) if out.strip() else None
    except ValueError:
        js = None
    return r.returncode, js, out, err


@cas("1. lecteur en erreur (code 20), par --a5fu, --a5f-local et --a5f-versionx9 : exit 2, rien sur stdout, le "
     "message nomme le fichier et la cause -- jamais un numero propose sur un used-set ampute")
def cas1():
    for option in ("--a5fu", "--a5f-local", "--a5f-versionx9"):
        code, js, out, err = lancer(option, DHFI, mode="code20")
        assert code == 2, "%s : exit %s, sortie %s" % (option, code, out[:200])
        assert '"free"' not in out, "%s : un numero est propose malgre la lecture en echec : %s" % (option, out[:200])
        assert DHFI in err and "code 20" in err and option in err, "%s : message %s" % (option, err[-300:])


@cas("2. --a5fu en chemin RELATIF (lecteur qui, comme la DLL, refuse un chemin relatif) : le zoom 60000 enregistre "
     "est vu, 60001 est propose")
def cas2():
    code, js, out, err = lancer("--a5fu", os.path.basename(DHFI), mode="absolu", cwd=TMP)
    assert code == 0 and js, "exit %s, sortie %s, stderr %s" % (code, out[:200], err[-200:])
    assert js["sources"]["a5fu_count"] == 1 and js["free"] == [60001], (js["sources"], js["free"])


@cas("3. lecteur qui plante (trace, exit 1, stdout vide), ou qui sort en 0 sans JSON : exit 2, rien de propose")
def cas3():
    for mode in ("plante", "pas_json"):
        code, js, out, err = lancer("--a5fu", DHFI, mode=mode)
        assert code == 2 and '"free"' not in out, "%s : exit %s, sortie %s" % (mode, code, out[:200])
        assert DHFI in err, "%s : le message ne nomme pas le fichier : %s" % (mode, err[-300:])


@cas("4. temoin : un .dhfi lu sans aucun enregistrement (exit 1, records vide) n'est pas une erreur -- zero zoom, "
     "exit 0")
def cas4():
    code, js, out, err = lancer("--a5fu", DHFI, mode="vide")
    assert code == 0 and js and js["sources"]["a5fu_count"] == 0 and js["free"] == [60000], \
        "exit %s, sortie %s, stderr %s" % (code, out[:200], err[-200:])


@cas("5. un .dhfi absent, un a5tczoom absent, un --specifs-root qui n'est pas un dossier : exit 2, rien de propose")
def cas5():
    absent = os.path.join(TMP, "absent.dhfi")
    code, js, out, err = lancer("--a5fu", absent, mode="absolu")
    assert code == 2 and '"free"' not in out and absent in err, ("dhfi absent", code, out[:200], err[-200:])
    absent = os.path.join(TMP, "absent.dhsp")
    code, js, out, err = lancer(a5tczoom=absent)
    assert code == 2 and '"free"' not in out and absent in err, ("a5tczoom absent", code, out[:200], err[-200:])
    absent = os.path.join(TMP, "pas_un_dossier")
    code, js, out, err = lancer("--specifs-root", absent)
    assert code == 2 and '"free"' not in out and absent in err, ("specifs-root absent", code, out[:200], err[-200:])


@cas("6. temoin : chemin absolu, lecture nominale -- 60000 vu, 60001 propose, exit 0")
def cas6():
    code, js, out, err = lancer("--a5fu", DHFI, mode="absolu")
    assert code == 0 and js and js["sources"]["a5fu_count"] == 1 and js["free"] == [60001], \
        "exit %s, sortie %s, stderr %s" % (code, out[:200], err[-200:])


@cas("7. le skill copie SEUL lit --a5fu par sa copie locale de read_isam et de la structure M4, sans option : "
     "60000 vu, 60001 propose (il exigeait --read-isam-script et --structure d'un autre skill)")
def cas7():
    for nom in ("_read_isam.py", "structure_a5f_m4.json"):
        assert os.path.isfile(os.path.join(SKILL, "scripts", nom)), "copie locale absente : scripts/" + nom
    copie = os.path.join(TMP, "seul", "skills", "allocating-zoom-numbers", "scripts")
    shutil.copytree(os.path.join(SKILL, "scripts"), copie)
    faux = FAUX_LECTEUR.replace(
        'mode = os.environ.get("FAUX_LECTEUR_MODE", "")',
        'mode = os.environ.get("FAUX_LECTEUR_MODE", "")\n'
        'structure = sys.argv[sys.argv.index("--structure") + 1]\n'
        'if not os.path.isfile(structure) or os.path.dirname(os.path.abspath(structure)) != '
        'os.path.dirname(os.path.abspath(__file__)):\n'
        '    print("structure hors du skill : " + structure, file=sys.stderr)\n'
        '    sys.exit(2)')
    io.open(os.path.join(copie, "_read_isam.py"), "w", encoding="utf-8", newline="").write(faux)
    r = subprocess.run([sys.executable, os.path.join(copie, "find_free_zoom.py"), "--a5tczoom", A5TCZOOM,
                        "--range", "60000-60002", "--a5fu", DHFI],
                       capture_output=True, env=dict(os.environ, FAUX_LECTEUR_MODE="absolu"))
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    assert r.returncode == 0, "exit %s, stderr %s" % (r.returncode, err[-300:])
    js = json.loads(out)
    assert js["sources"]["a5fu_count"] == 1 and js["free"] == [60001], (js["sources"], js["free"])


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
                print("  OK    %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("        %s" % str(e)[:300])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en echec" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : tous les cas passent (%d)" % len(CAS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
