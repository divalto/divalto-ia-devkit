#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""Un chemin UNC doit etre refuse AVANT la DLL, et la fermeture ne doit rien masquer.

MESURE sur une copie de `g3f.dhfi` designee par `\\localhost\c$\...` : `xisam_topenlong`
leve `OSError: [WinError -532462766] 0xE0434352`, puis une SECONDE fois `xisam_end`. Une
fermeture non protegee montre l'echec de la fermeture et l'erreur d'origine disparait. La
meme ouverture par le chemin local passe.

Ce que ces cas gardent, et pourquoi :

- **Le refus arrive avant la DLL** (cas 2). Laisser remonter une exception .NET brute,
  que rien ne relie au chemin, c'est ce qui a coute le diagnostic.
- **Le message dit QUOI FAIRE** (cas 3). « Non supporte » sans marche a suivre laisse le
  collaborateur exactement ou il etait.
- **Rien de non essaye** (cas 4). Le message ne propose que la marche mesuree ; il
  proposait un lecteur reseau mappe, une piste jamais essayee.
- **Le detecteur ne deborde pas** (cas 1) : un chemin local Windows n'est pas un UNC.

Aucune DLL requise : ces cas portent sur une fonction pure.

Lancer :
    py writing-isam-files/tests/test_unc.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

from write_isam import MESSAGE_UNC, chemin_unc  # noqa: E402

BS = chr(92)
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


@cas("1. Les deux formes d'UNC sont reconnues, les chemins locaux ne le sont pas")
def cas1():
    unc = [BS + BS + "zzserveur" + BS + "d$" + BS + "dos" + BS + "x.dhfi",
           "//serveur/partage/x.dhfi",
           "  " + BS + BS + "srv" + BS + "p" + BS + "x.dhfi"]
    locaux = ["C:/local/x.dhfi", "D:" + BS + "dossier" + BS + "x.dhfi",
              "x.dhfi", "", None]
    for c in unc:
        assert chemin_unc(c), "UNC non reconnu : %r" % c
    for c in locaux:
        assert not chemin_unc(c), "faux positif sur %r" % c
    return "%d UNC, %d locaux" % (len(unc), len(locaux))


@cas("2. L'operation est refusee AVANT tout appel a la DLL")
def cas2():
    """Le garde-fou traverse par les trois operations rend un resultat d'erreur ; aucun
    appel `xisam_*` n'a lieu. C'est verifiable sans DLL, et c'est tout l'interet : sur le
    poste du partenaire, l'appel levait une exception Windows brute."""
    import write_isam
    refus = write_isam._guardrail_or_none(
        {"TailleEnreg": 100, "Structure": []},
        BS + BS + "srv" + BS + "part" + BS + "x.dhfi",
        None, False)
    assert refus is not None, "un chemin UNC traverse le garde-fou"
    assert refus["written"] is False and refus["error_code"] == -1, refus
    assert "UNC" in refus["message"], refus["message"]
    return "refus, code -1"


@cas("3. Le message donne la marche a suivre, pas seulement le refus")
def cas3():
    msg = MESSAGE_UNC % (BS + BS + "srv" + BS + "p" + BS + "x.dhfi")
    for attendu in ("copier", "local", "comparaison d'octets", "recopier"):
        assert attendu in msg, "le message ne dit pas %r : %s" % (attendu, msg)
    assert "0xE0434352" in msg, \
        "le message ne cite pas le code Windows -- impossible de relier une trace au refus"
    return "marche a suivre complete"


@cas("4. Le message ne propose aucune voie non essayee")
def cas4():
    """Le lecteur reseau mappe n'a jamais ete essaye. Le proposer, meme avec une reserve,
    livrerait au partenaire une option que rien ne soutient."""
    msg = (MESSAGE_UNC % "x").lower()
    for interdit in ("lecteur reseau", "mappe", "non verifie", "alternative"):
        assert interdit not in msg, \
            "le message propose une voie non essayee (%r) : %s" % (interdit, msg)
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
