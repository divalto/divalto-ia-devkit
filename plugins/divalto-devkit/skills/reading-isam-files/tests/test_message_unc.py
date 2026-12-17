#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""`read_isam.py` refuse un chemin UNC avant la DLL, et son message ne propose que ce qui est mesure.

Mesure sur une copie de `g3f.dhfi` designee par `\\localhost\c$\...` : `xisam_topenlong` leve
`OSError: [WinError -532462766] 0xE0434352`, puis `xisam_end` leve la meme ; par le chemin local,
la meme lecture passe.

Ce que ces cas gardent :

- **Le detecteur** (cas 1) : les deux formes d'UNC sont reconnues, un chemin local ne l'est pas.
- **La marche a suivre** (cas 2) : copier en local, operer, comparer les octets, recopier.
- **Rien de non essaye** (cas 3) : le message ne propose pas d'autre voie que celle-la. Il
  proposait un lecteur reseau mappe, une piste qui n'a jamais ete essayee.

Aucune DLL requise : ces cas portent sur une fonction pure et une constante.

Lancer :
    py reading-isam-files/tests/test_message_unc.py
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, "..", "scripts", "read_isam.py"))
_spec = importlib.util.spec_from_file_location("_read_isam_unc", SCRIPT)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

BS = chr(92)
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


@cas("1. Les deux formes d'UNC sont reconnues, les chemins locaux ne le sont pas")
def cas1():
    unc = [BS + BS + "zzserveur" + BS + "d$" + BS + "x.dhfi", "//zzserveur/partage/x.dhfi"]
    locaux = ["C:/local/x.dhfi", "D:" + BS + "dossier" + BS + "x.dhfi", "x.dhfi", "", None]
    for c in unc:
        assert R.chemin_unc(c), "UNC non reconnu : %r" % c
    for c in locaux:
        assert not R.chemin_unc(c), "faux positif sur %r" % c
    return "%d UNC, %d locaux" % (len(unc), len(locaux))


@cas("2. Le message donne la marche a suivre")
def cas2():
    msg = R.MESSAGE_UNC % (BS + BS + "zzserveur" + BS + "x.dhfi")
    for attendu in ("copier", "local", "comparaison d'octets", "recopier", "0xE0434352"):
        assert attendu in msg, "le message ne dit pas %r : %s" % (attendu, msg)
    return "marche a suivre complete"


@cas("3. Le message ne propose aucune voie non essayee")
def cas3():
    msg = (R.MESSAGE_UNC % "x").lower()
    for interdit in ("lecteur reseau", "mappe", "non verifie", "alternative"):
        assert interdit not in msg, "le message propose une voie non essayee (%r) : %s" % (interdit, msg)
    return "seule la marche mesuree"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-58s %s" % (titre[:58], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-58s %s" % (titre[:58], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-58s %s: %s" % (titre[:58], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
