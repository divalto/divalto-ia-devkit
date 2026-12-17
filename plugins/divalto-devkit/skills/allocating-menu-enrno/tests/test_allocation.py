#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`find_free_enrno.py` : copie locale de read_isam, union g3f + g3fu, plages, et une sortie
qui ne dit que ce qui est mesure.

Mesure sur les 13 menus livres du pack X.13 (`g3f`, `c3f`, `p3f`, `r3f`, `a5mf`, `gaf`, `gmf`,
`grf`, `quf`, `spf`, `tpvf`, `dof`, `cof`), 3 312 choix M2 : aucun EnrNo n'atteint 100000, le
plus grand est 1562 (`g3f.dhfi`, 1 365 choix), aucun doublon.

Ce que ces cas gardent :

- **Le skill copie seul fonctionne** (cas 1). Sans `--read-isam-script`, le script lance sa
  copie locale `scripts/_read_isam.py`. Il lancait `../../reading-isam-files/scripts/read_isam.py` :
  un skill copie sans son voisin s'arretait (exit 2, « read_isam.py introuvable »).
- **La sortie ne dit que ce qui est mesure** (cas 2). La `note` annoncait une « hypothese
  [A VERIFIER -- retour terrain non reproduit] » de plage reservee.
- **L'union g3f + g3fu** (cas 3) et **les deux plages** (cas 4, 5).
- **Les pages** (cas 6) : ni hypothese de reservation, ni l'exemple « Race de chien = 1564 »,
  absent du menu livre (son plus grand EnrNo est 1562).

Aucune DLL requise : `read_isam.py` est remplace par un faux qui rend les enregistrements
declares a cote de chaque fichier (`<fichier>.records.json`).

Lancer :
    py allocating-menu-enrno/tests/test_allocation.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "find_free_enrno.py")

FAUX_READ_ISAM = '''import json, sys
args = sys.argv[1:]
fichier = args[args.index("--file") + 1]
with open(fichier + ".records.json", encoding="utf-8") as f:
    records = json.load(f)
json.dump({"success": bool(records), "records": records, "count": len(records)}, sys.stdout)
sys.exit(0 if records else 1)
'''

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def menu(dossier, nom, enrnos):
    chemin = os.path.join(dossier, nom)
    with open(chemin, "wb") as f:
        f.write(b"")
    with open(chemin + ".records.json", "w", encoding="utf-8") as f:
        json.dump([{"Ce": "2", "EnrNo": str(n), "Lib": "choix %d" % n} for n in enrnos], f)
    return chemin


def faux(dossier):
    chemin = os.path.join(dossier, "faux_read_isam.py")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(FAUX_READ_ISAM)
    return chemin


def lancer(script, *args):
    r = subprocess.run([sys.executable, script] + list(args),
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    sortie = json.loads(r.stdout) if r.stdout.strip() else None
    return r.returncode, sortie, r.stderr


@cas("1. Le skill copie SEUL trouve son read_isam (copie locale), sans option")
def cas1():
    tmp = tempfile.mkdtemp()
    try:
        copie = os.path.join(tmp, "skills", "allocating-menu-enrno")
        shutil.copytree(os.path.join(SKILL, "scripts"), os.path.join(copie, "scripts"))
        locale = os.path.join(copie, "scripts", "_read_isam.py")
        assert os.path.isfile(os.path.join(SKILL, "scripts", "_read_isam.py")), \
            "la copie locale scripts/_read_isam.py manque au skill"
        with open(locale, "w", encoding="utf-8") as f:   # faux, a la place de la copie locale
            f.write(FAUX_READ_ISAM)
        g3f = menu(tmp, "g3f.dhfi", [1, 2, 1562])
        code, sortie, err = lancer(os.path.join(copie, "scripts", "find_free_enrno.py"),
                                   "--file", g3f, "--range", "custom")
        assert code == 0, "exit %s, stderr : %s" % (code, err.strip()[:200])
        assert sortie["free"] == [100000], sortie["free"]
        return "exit 0, free [100000], sans reading-isam-files voisin"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@cas("2. La note affichee ne porte aucune hypothese ni reserve non reproduite")
def cas2():
    tmp = tempfile.mkdtemp()
    try:
        g3f = menu(tmp, "g3f.dhfi", [1, 2])
        code, sortie, _ = lancer(SCRIPT, "--file", g3f, "--range", "custom",
                                 "--read-isam-script", faux(tmp))
        note = sortie["note"].lower()
        for interdit in ("a verifier", "non reproduit", "retour terrain", "hypothese", "reserv"):
            assert interdit not in note, "la note dit %r : %s" % (interdit, sortie["note"])
        assert "1562" in note and "x.13" in note, "la note doit citer la mesure : %s" % sortie["note"]
        return "mesure citee, rien de non confirme"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@cas("3. Le used-set est l'union g3f + g3fu ; un doublon n'est pas une collision")
def cas3():
    tmp = tempfile.mkdtemp()
    try:
        g3f = menu(tmp, "g3f.dhfi", [5, 100000])
        g3fu = menu(tmp, "g3fu.dhfi", [100000, 100001])
        code, sortie, _ = lancer(SCRIPT, "--file", g3f, "--g3fu", g3fu, "--range", "custom",
                                 "--count", "2", "--read-isam-script", faux(tmp))
        assert code == 0 and sortie["free"] == [100002, 100003], sortie["free"]
        assert sortie["union_used_in_range"] == 2, sortie["union_used_in_range"]
        assert not sortie["avertissements"], sortie["avertissements"]
        return "free [100002, 100003], union de 2 valeurs"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@cas("4. Plage custom vide : le premier libre est 100000")
def cas4():
    tmp = tempfile.mkdtemp()
    try:
        g3f = menu(tmp, "g3f.dhfi", list(range(1, 1563)))
        code, sortie, _ = lancer(SCRIPT, "--file", g3f, "--range", "custom", "--count", "3",
                                 "--read-isam-script", faux(tmp))
        assert sortie["free"] == [100000, 100001, 100002], sortie["free"]
        assert sortie["sources"]["g3f"]["used_in_range"] == 0
        assert any("g3fu" in a for a in sortie["avertissements"]), "l'absence de g3fu doit etre signalee"
        return "free [100000, 100001, 100002]"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@cas("5. Plage standard : le premier libre est le premier TROU depuis 1, pas max+1")
def cas5():
    tmp = tempfile.mkdtemp()
    try:
        g3f = menu(tmp, "g3f.dhfi", [1, 2, 4, 1562])
        code, sortie, _ = lancer(SCRIPT, "--file", g3f, "--range", "standard",
                                 "--read-isam-script", faux(tmp))
        assert sortie["free"] == [3], sortie["free"]
        assert sortie["max_used_in_range"] == 1562
        return "free [3] (trou), max 1562"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@cas("6. Les pages ne portent ni hypothese de reservation ni exemple absent du menu livre")
def cas6():
    for rel in ("SKILL.md", os.path.join("reference", "plages-enrno.md"), "evals.json"):
        with open(os.path.join(SKILL, rel), encoding="utf-8") as f:
            t = f.read().lower()
        for interdit in ("a verifier", "a-verifier", "hypothese", "reservee", "race de chien",
                         "1367", "max_used_in_range + 1"):
            assert interdit not in t, "%s dit encore %r" % (rel, interdit)
    return "SKILL.md, plages-enrno.md, evals.json"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-62s %s" % (titre[:62], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-62s %s" % (titre[:62], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-62s %s: %s" % (titre[:62], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
