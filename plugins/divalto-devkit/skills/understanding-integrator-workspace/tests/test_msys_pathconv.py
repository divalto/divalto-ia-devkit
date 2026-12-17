#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Git Bash reecrit les chemins harmony avant qu'ils arrivent au resolveur.

MESURE, depuis l'outil Bash sur un poste Windows :

    py _resolver.py --harmony-path "/specifs/zz/ws/sources/"
    -> argv = ['--harmony-path',
               'C:/Users/<login>/AppData/Local/Programs/Git/specifs/zz/ws/sources/']

La couche MSYS prefixe tout argument commencant par `/` par la racine d'installation de
Git. Comme **tous** les chemins harmony commencent par `/`, aucun n'arrive intact : la
resolution d'alias est entierement inutilisable depuis Bash. Le message d'erreur citait
le chemin absurde sans dire d'ou il venait -- le collaborateur cherchait donc le defaut
dans sa configuration.

Ce que ces cas gardent, et pourquoi :

- **Le temoin est la forme REELLEMENT recue** (cas 1) : la forme de la mesure, avec un
  workspace d'exemple (`zz/ws`) a la place de celui du poste mesure. Un temoin fabrique
  prouverait seulement que le detecteur sait lire une chaine.
- **Un detecteur trop large serait pire que rien** (cas 3, 4). `C:/Developpements/specifs/`
  est un chemin Windows parfaitement legitime qui contient un nom d'alias : le declencher
  la enverrait le collaborateur chercher un probleme inexistant. Le detecteur exige que le
  segment precedant l'alias soit une racine MSYS connue.
- **Un faux negatif ne coute rien** (cas 5) : le message d'origine reste, et il etait
  simplement muet -- jamais faux.

Lancer :
    py understanding-integrator-workspace/tests/test_msys_pathconv.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

from _resolver import chemin_reecrit_par_msys, resolve_harmony_path  # noqa: E402

ALIAS = {"specifs": "D:/spec", "sources": "D:/src", "fichiers": "D:/fic",
         "objets": "D:/obj", "divalto": "C:/divalto"}

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


@cas("1. La forme REELLEMENT recue depuis Git Bash est reconnue")
def cas1():
    recu = "C:/Users/<login>/AppData/Local/Programs/Git/specifs/zz/ws/sources/"
    tape = chemin_reecrit_par_msys(recu, ALIAS)
    assert tape == "/specifs/zz/ws/sources/", "rendu : %r" % tape
    return tape


@cas("2. Le message NOMME le chemin tape, pas seulement le chemin recu")
def cas2():
    recu = "C:/Users/<login>/AppData/Local/Programs/Git/specifs/zz/ws/sources/"
    r = resolve_harmony_path(recu, ALIAS)
    assert "error" in r, "un chemin mutile est accepte : %s" % r
    for attendu in ("/specifs/zz/ws/sources/", "Git Bash", "PowerShell",
                    "MSYS2_ARG_CONV_EXCL", "MSYS_NO_PATHCONV"):
        assert attendu in r["error"], (
            "le message ne dit pas %r -- le collaborateur ne peut pas s'en sortir : %s"
            % (attendu, r["error"]))
    assert r.get("harmony_path_tape") == "/specifs/zz/ws/sources/", \
        "le chemin tape n'est pas rendu en donnee : %s" % r
    return "message complet"


@cas("3. Un chemin Windows legitime portant un nom d'alias n'est PAS signale")
def cas3():
    for recu in ("C:/Developpements/specifs/zz/",
                 "D:/travail/sources/x",
                 "E:/sauvegarde/fichiers/2026/"):
        tape = chemin_reecrit_par_msys(recu, ALIAS)
        assert tape is None, "faux positif sur %r -> %r" % (recu, tape)
    return "3 chemins legitimes, aucun signale"


@cas("4. Le detecteur exige une racine MSYS AVANT l'alias")
def cas4():
    """Sans cette condition, tout chemin Windows contenant un nom d'alias se declencherait.
    Les racines viennent de la mesure (`.../Programs/Git`) et des distributions connues."""
    assert chemin_reecrit_par_msys("C:/msys64/specifs/a/", ALIAS) == "/specifs/a/"
    assert chemin_reecrit_par_msys("C:/Git/usr/specifs/a/", ALIAS) == "/specifs/a/"
    assert chemin_reecrit_par_msys("C:/quelquechose/specifs/a/", ALIAS) is None, \
        "un repertoire quelconque passe pour une racine MSYS"
    return "racines connues seulement"


@cas("5. Un chemin harmony intact traverse sans etre touche")
def cas5():
    assert chemin_reecrit_par_msys("/specifs/zz/ws/", ALIAS) is None
    r = resolve_harmony_path("/specifs/zz/ws/", ALIAS)
    assert "error" not in r, "un chemin valide est refuse : %s" % r
    assert r["resolved"].startswith("D:"), r
    return r["resolved"]


@cas("6. Une entree vide ou absurde ne fait pas tomber le detecteur")
def cas6():
    for recu in (None, "", "   ", "pas-un-chemin", "C:", "//serveur/partage"):
        assert chemin_reecrit_par_msys(recu, ALIAS) is None, "declenche sur %r" % recu
    return "6 entrees degradees"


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
    print("\n  %d/%d" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
