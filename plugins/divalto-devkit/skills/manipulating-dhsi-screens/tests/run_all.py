#!/usr/bin/env python3
"""Lance les suites de tests du skill manipulating-dhsi-screens.

Masques fabriques (fabrique.py, ISO-8859-1 + CRLF) et editions .dhvw fabriquees
(test_editions.py) seulement : aucun poste Divalto requis.

Lancer :
    py manipulating-dhsi-screens/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec, oubliee, ou qui
laisse quelque chose dans le temporaire.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_parseur.py",
    "test_comparateur.py",
    "test_modification.py",
    "test_qui_charge.py",
    "test_editions.py",
    "test_codes_regles.py",
    "test_pages.py",
    "test_fiches_verifiees.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    oubliees = sorted(f for f in os.listdir(HERE)
                      if f.startswith("test_") and f.endswith(".py") and f not in SUITES)
    if oubliees:
        print("ECHEC : suite(s) absente(s) de SUITES, jamais lancee(s) : %s" % ", ".join(oubliees))
        return 1
    temp = tempfile.mkdtemp(prefix="mdi_run_all_")
    env = dict(os.environ, TEMP=temp, TMP=temp, TMPDIR=temp, PYTHONDONTWRITEBYTECODE="1")
    echecs = []
    try:
        for suite in SUITES:
            print("=" * 70)
            print("### " + suite)
            print("=" * 70)
            r = subprocess.run([sys.executable, "-B", os.path.join(HERE, suite)],
                               capture_output=True, env=env)
            sys.stdout.write(r.stdout.decode("utf-8", "replace"))
            err = r.stderr.decode("utf-8", "replace").strip()
            if err:
                sys.stdout.write(err + "\n")
            if r.returncode != 0:
                echecs.append(suite)
            restes = sorted(os.listdir(temp))
            if restes:
                print("ECHEC : %s laisse %d element(s) dans le temporaire : %s"
                      % (suite, len(restes), restes[:6]))
                echecs.append("%s (temporaire)" % suite)
                for nom in restes:
                    p = os.path.join(temp, nom)
                    shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
            print()
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    print("=" * 70)
    if echecs:
        print("BILAN : %d suite(s) en ECHEC -> %s" % (len(echecs), ", ".join(echecs)))
    else:
        print("BILAN : %d/%d suites OK" % (len(SUITES), len(SUITES)))
    print("=" * 70)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
