#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le generateur de blocs ecrit DateM et la lettre cle comme le standard.

Deux defauts anciens (#993) :
  * `DateM` / `DateMIndex` etaient tires au hasard, en minuscules. Le standard X.13 ecrit
    l'heure de la modification en FILETIME Windows, 16 chiffres hexadecimaux majuscules
    (2 988 DateM d'index sur 2 988) ;
  * la lettre cle acceptait un chiffre et forcait la majuscule. La documentation de l'editeur
    de dictionnaire dit « de A-Z et de a-z », la lettre A differant de a ; le standard en
    porte 253 en minuscule et aucun chiffre.

Et un contournement du garde-fou DICT12 : le message d'une valeur `200` conseillait
`discriminator=CeBin` ; ce discriminant, que le generateur n'ecrit pas, sautait le controle et
le bloc sortait en `CE=Ce1,200`, exit 0 -- une table qui ne compile pas. `null` faisait de meme.

Lancer :
    py managing-diva-dictionaries/tests/test_generateur_datem_lettre.py
"""
import datetime
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.abspath(os.path.join(HERE, "..", "scripts", "generate_dhsd_block.py"))

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def generer(tmp, index):
    p = os.path.join(tmp, "blocs.json")
    params = {"table": "ZzTab", "ce_value": "A", "base": "Zzfic", "dict_name": "zzdd",
              "fields": [{"name": "ZzVal", "nature": "10", "description": "Valeur"}],
              "indexes": index}
    r = subprocess.run([sys.executable, GEN, "--stdin", "--output", p, "--user", "zzdev"],
                       input=json.dumps(params).encode("utf-8"), capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-300:]
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)["blocks"]


def lettre(bloc):
    return re.search(r"^CLE=[^,]*,([^,]*),", bloc, re.M).group(1)


@cas("1. DateM et DateMIndex : l'heure de generation en FILETIME, 16 chiffres hexa majuscules")
def cas1(tmp):
    b = generer(tmp, [{"name": "Index_A", "fields": ["Dos", "ZzVal"]}])
    textes = [b["table"], b["base"]] + [i["block"] for i in b["indexes"]]
    valeurs = []
    for t in textes:
        for m in re.finditer(r"^DateM(?:Index)?=(.*)$", t, re.M):
            valeurs += m.group(1).split(",")
    assert len(valeurs) == 5, valeurs        # table (2), base (DateM, DateMIndex), index
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    for v in valeurs:
        assert re.fullmatch(r"[0-9A-F]{16}", v), "DateM hors forme du standard : %r" % v
        ticks = struct.unpack("<Q", bytes.fromhex(v))[0]
        date = datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + \
            datetime.timedelta(microseconds=ticks // 10)
        assert abs((date - maintenant).total_seconds()) < 600, (v, date)
    return valeurs[0]


@cas("2. Lettre cle : jamais un chiffre, et la minuscule est gardee (A differe de a)")
def cas2(tmp):
    b = generer(tmp, [{"name": "Index_1", "fields": ["Dos"]},
                      {"name": "Index_b", "fields": ["Dos", "ZzVal"]}])
    lettres = [lettre(i["block"]) for i in b["indexes"]]
    assert all(re.fullmatch(r"[A-Za-z]", x) for x in lettres), lettres
    assert lettres[1] == "b", lettres
    return "Index_1 -> %s, Index_b -> %s" % tuple(lettres)


def generer_ce(tmp, ce_value, **extra):
    """(code retour, stderr, fichier --output cree ?) pour une table d'identifiant `ce_value`."""
    p = os.path.join(tmp, "blocs_ce.json")
    params = {"table": "ZzTab", "ce_value": ce_value, "base": "Zzfic", "dict_name": "zzdd",
              "fields": [{"name": "ZzCode", "nature": "8", "description": "Code"}],
              "indexes": [{"name": "Index_A", "fields": ["Dos", "ZzCode"]}]}
    params.update(extra)
    r = subprocess.run([sys.executable, GEN, "--stdin", "--output", p, "--user", "zzdev"],
                       input=json.dumps(params).encode("utf-8"), capture_output=True)
    return r.returncode, r.stderr.decode("utf-8", "replace"), os.path.exists(p)


@cas("3. DICT12 : un discriminant que le generateur n'ecrit pas (CeBin) est REFUSE, rien ecrit")
def cas3(tmp):
    # '200' (la valeur du cas reel) et 'A' (valide pour Ce1) : le discriminant demande n'est
    # jamais ecrit, donc l'accepter, c'est sortir CE=Ce1,<valeur> en silence.
    for valeur in ("200", "A"):
        code, err, ecrit = generer_ce(tmp, valeur, discriminator="CeBin")
        assert code == 1, "exit %d : le bloc est sorti malgre CeBin (CE=Ce1,%s)" % (code, valeur)
        assert not ecrit, "--output ecrit malgre le refus (%s)" % valeur
        assert "CeBin" in err and "Ce1" in err, err[-300:]
    return err.strip().splitlines()[-1][:160]


@cas("4. DICT12 : discriminator null vaut Ce1 -- '200' reste refuse")
def cas4(tmp):
    code, err, ecrit = generer_ce(tmp, "200", discriminator=None)
    assert code == 1 and not ecrit, "exit %d, ecrit=%s : null sautait le controle" % (code, ecrit)
    assert "'200'" in err, err[-300:]


@cas("5. TEMOIN : Ce1 + 'A' (explicite ou absent) passe et ecrit CE=Ce1,A dans la table et l'index")
def cas5(tmp):
    for extra in ({}, {"discriminator": "Ce1"}):
        code, err, ecrit = generer_ce(tmp, "A", **extra)
        assert code == 0 and ecrit, (extra, code, err[-300:])
        with open(os.path.join(tmp, "blocs_ce.json"), encoding="utf-8") as fh:
            b = json.load(fh)["blocks"]
        assert "CE=Ce1,A" in b["table"], b["table"]
        assert ",Ce1,2,A," in b["indexes"][0]["block"], b["indexes"][0]["block"]
        os.remove(os.path.join(tmp, "blocs_ce.json"))


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="dhsd_gen_")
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
