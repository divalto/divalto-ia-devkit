#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le prefixe d'un hook de RecordSql est le nom du RecordSql, pas un prefixe de module.

Defaut ancien : `reference/recordsql-api-reference.md` definissait `XXXX` des hooks
(`XXXX_ReaderSelect_Av`...) comme le « prefixe du module appelant (ex: `MCHK`) ». Le standard X.13
dit autre chose : 18 des 20 declarations de hooks Reader portent le nom d'un RecordSql declare au pack
(`Facture_ReaderSelect_Av(&Facture)` dans `rctt050_sql.dhsp`, `Facture` etant le nom que donne au
RecordSql `Define Declaration_Facture = RecordSql 'rcrsfac.dhoq' Facture`), aucune un prefixe de
module ; les deux autres (`GPA_CalculPV_ReaderNext_Ap`) nomment un traitement. Qui suivait la page
nommait son hook d'apres le module. Quand l'instance porte un autre nom que le RecordSql
(`Declaration_Facture RS_Facture`), le hook reste `Facture_ReaderSelect_Av` : le prefixe des hooks est
le nom du RecordSql, jamais celui de l'instance.

Ce que la suite garde :
  1. la definition de `XXXX` nomme le RecordSql, et plus le prefixe du module appelant ; elle ne dit
     pas que la macro declare « l'instance » ;
  2. son exemple est coherent : le prefixe du hook est le nom que la macro donne au RecordSql ;
  3. la mesure qui la fonde est ecrite, avec la borne (hooks Reader ; `Select` par le commentaire
     du standard).

Lancer :
    py generating-recordsql/tests/test_prefixe_hooks.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(HERE), "reference", "recordsql-api-reference.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def definition():
    """Le texte entre « ## Callbacks modules » et la premiere table, sur une ligne, sans emphase."""
    t = io.open(PAGE, encoding="utf-8").read().replace("\r\n", "\n")
    assert "## Callbacks modules" in t, "section « Callbacks modules » introuvable"
    d = t.split("## Callbacks modules", 1)[1].split("\n### ", 1)[0]
    return " ".join(re.sub(r"[*]", "", d).split())


@cas("1. Defaut ancien -- XXXX est le nom du RecordSql, pas le prefixe du module appelant ; la macro ne "
     "declare pas « l'instance » ; une instance d'un autre nom garde le nom du RecordSql (regle ecrite sans attribution)")
def cas_instance():
    d = definition()
    assert "prefixe du module appelant" not in d, "la page dit encore : prefixe du module appelant"
    assert "MCHK" not in d, "la page donne encore MCHK pour exemple"
    assert re.search(r"`XXXX` = le nom du RecordSql sur lequel porte l'operation, pas un prefixe de module", d), d[:300]
    assert "que declare la macro" not in d and "etant l'instance" not in d, "la macro donnee pour declarer l'instance"
    assert "`<Nom>` est le nom du RecordSql ; l'instance, facultative, se nomme a l'usage de la macro" in d, d[:600]
    assert "ne dit pas lequel compte" not in d, "la page laisse ouverte la question de l'instance, tranchee"
    assert "le standard declare aussi des instances d'un autre nom, comme `RS_Facture`" in d, d[-600:]
    assert "le prefixe reste le nom du RecordSql, pas celui de l'instance" in d \
        and "avec `Declaration_Facture RS_Facture`, le hook reste `Facture_ReaderSelect_Av`" in d \
        and "et de meme pour les autres hooks du lecteur de la meme table" in d, d[-700:]
    assert "architecte" not in d, "la regle est ecrite comme une regle, sans attribution : %s" % d[-700:]
    # les appelants des hooks Reader ne sont pas comptes : rien n'est generalise sur eux
    assert "appelant se lit" not in d and "l'appelant n'est pas livre" not in d, "generalisation non mesuree"
    return "nom du RecordSql, meme quand l'instance porte un autre nom"


@cas("2. L'exemple est coherent : le prefixe du hook est le nom que la macro donne au RecordSql")
def cas_exemple():
    d = definition()
    hook = re.search(r"`(\w+)_ReaderSelect_Av\(&(\w+)\)`", d)
    decl = re.search(r"`Define Declaration_\w+ = RecordSql '[\w.]+' (\w+)`", d)
    assert hook and decl, "exemple absent : %s" % d[:300]
    assert hook.group(1) == decl.group(1), "prefixe %s, nom du RecordSql %s" % (hook.group(1), decl.group(1))
    return "%s_ReaderSelect_Av / RecordSql %s" % (hook.group(1), decl.group(1))


@cas("3. La mesure qui fonde la regle est ecrite, avec sa borne")
def cas_mesure():
    d = definition()
    for attendu in ("18 des 20 declarations de hooks Reader", "portent le nom d'un RecordSql declare au pack",
                    "aucune un prefixe de module",
                    "GPA_CalculPV_ReaderNext_Ap", "Le nom du parametre est libre", "Effet_Select_Av"):
        assert attendu in d, "absent : %s" % attendu
    return "18 / 20, Select par le commentaire du standard"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
