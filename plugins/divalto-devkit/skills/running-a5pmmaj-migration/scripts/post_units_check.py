#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Specificite X.12 et plus : unite de reference obligatoire sur les articles geres en stock.

Regle du standard X.13 (objet metier article, `Controler_ART_Unite`) : pour un article `STCOD = 2`
(gere en stock), les unites vides (`REFUN`, `ACHUN`, `STUN`, `VENUN`, `TVAUN`) sont initialisees avec
`SOC.REFUN`, unite par defaut du dossier ; si `SOC.REFUN` est vide aussi : erreur 2193 "Unite par
defaut n'a pas ete saisie". Un article hors stock (`STCOD = 1`) est exempte. L'unite est controlee
contre la table des unites `T023` du dossier. La procedure dit seulement "voir avec le client quelle
unite mettre par script SQL" : la decision est au client, par dossier.

Le script fait l'etat des lieux (articles concernes par dossier, `SOC.REFUN`, unites existantes
dans `T023`) et ecrit un gabarit SQL parametre (`03_unites_reference.sql`) qui reproduit la regle
de l'objet metier. Il n'execute rien : renseigner la table de decision puis executer sous checkpoint.

    py post_units_check.py --server <SRV\\INST> --base <BASE> --post-dir <migration>\\post [--json]
Codes retour : 0 aucun article a traiter, 1 articles a traiter (gabarit ecrit), 2 erreur.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sqlhelper  # noqa: E402

SQL_ETAT = ("SELECT a.DOS, a.STCOD, COUNT(*) AS nb, SUM(CASE WHEN a.STUN = '' AND a.VENUN = '' AND a.ACHUN = '' THEN 1 ELSE 0 END) AS sans_aucune_unite "
            "FROM ART a WHERE a.REFUN = '' GROUP BY a.DOS, a.STCOD ORDER BY a.DOS, a.STCOD")
SQL_SOC = "SELECT DOS, REFUN FROM SOC ORDER BY DOS"
SQL_T023 = "SELECT DOS, REFUN, COUNT(*) AS nb FROM T023 WHERE REF = '' GROUP BY DOS, REFUN ORDER BY DOS, REFUN"

TEMPLATE = """-- Unites de reference obligatoires depuis X.12 (articles geres en stock, STCOD = 2)
-- Regle du standard X.13 (gttmchkart, Controler_ART_Unite) : unites vides initialisees avec SOC.REFUN ;
-- hors stock (STCOD = 1) exempte. A RENSEIGNER AVEC LE CLIENT : l'unite par defaut de chaque dossier
-- (elle doit exister dans T023 du dossier). Etat des lieux du {date} :
{etat}
SET NOCOUNT ON;

-- 1. Unite par defaut par dossier (table de decision)
DECLARE @unites TABLE (DOS char(8), REFUN char(4));
INSERT INTO @unites (DOS, REFUN) VALUES
{valeurs};

-- 2. Controle : l'unite choisie existe dans T023 du dossier
SELECT u.DOS, u.REFUN, CASE WHEN t.REFUN IS NULL THEN 'ABSENTE de T023' ELSE 'ok' END AS controle
FROM @unites u LEFT JOIN T023 t ON t.DOS = u.DOS AND t.REFUN = u.REFUN AND t.REF = '';

-- 3. Apercu
SELECT a.DOS, COUNT(*) AS articles_a_initialiser FROM ART a JOIN @unites u ON u.DOS = a.DOS
WHERE a.STCOD = 2 AND a.REFUN = '' GROUP BY a.DOS;

-- 4. Mise a jour (apres validation des etapes 2 et 3)
BEGIN TRANSACTION;
UPDATE s SET REFUN = u.REFUN FROM SOC s JOIN @unites u ON u.DOS = s.DOS WHERE s.REFUN = '';
UPDATE a SET REFUN = u.REFUN,
    ACHUN = CASE WHEN a.ACHUN = '' THEN u.REFUN ELSE a.ACHUN END,
    STUN  = CASE WHEN a.STUN  = '' THEN u.REFUN ELSE a.STUN  END,
    VENUN = CASE WHEN a.VENUN = '' THEN u.REFUN ELSE a.VENUN END,
    TVAUN = CASE WHEN a.TVAUN = '' THEN u.REFUN ELSE a.TVAUN END,
    USERMO = 'MIGRATION', USERMODH = SYSDATETIME()
FROM ART a JOIN @unites u ON u.DOS = a.DOS WHERE a.STCOD = 2 AND a.REFUN = '';
SELECT @@ROWCOUNT AS articles_mis_a_jour;
COMMIT TRANSACTION;

-- 5. Controle final
SELECT DOS, COUNT(*) AS restants_sans_refun FROM ART WHERE STCOD = 2 AND REFUN = '' GROUP BY DOS;
"""


def build_template(etat_rows, soc_rows, t023_rows, date):
    concerned = sorted({r["DOS"].strip() for r in etat_rows if str(r["STCOD"]) == "2"})
    etat = "\n".join("--   dossier %s STCOD %s : %s articles sans REFUN (%s sans aucune unite)" % (r["DOS"].strip(), r["STCOD"], r["nb"], r["sans_aucune_unite"]) for r in etat_rows)
    soc = {r["DOS"].strip(): (r["REFUN"] or "").strip() for r in soc_rows}
    units = {}
    for r in t023_rows:
        units.setdefault(r["DOS"].strip(), []).append((r["REFUN"] or "").strip())
    rows = []
    for k, d in enumerate(concerned):
        sep = "," if k < len(concerned) - 1 else " "
        rows.append("    ('%s', '%s')%s  -- SOC.REFUN actuel : '%s' ; unites T023 : %s" % (
            d, soc.get(d) or "<UNITE>", sep, soc.get(d, ""), " ".join(units.get(d, [])[:12]) or "aucune"))
    valeurs = "\n".join(rows) or "    ('<DOSSIER>', '<UNITE>')"
    return TEMPLATE.format(date=date, etat=etat or "--   aucun article sans REFUN", valeurs=valeurs), concerned


def main(argv=None):
    ap = argparse.ArgumentParser(description="Unites de reference X.12+ : etat des lieux et gabarit SQL")
    ap.add_argument("--server", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--post-dir", required=True); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    import time
    try:
        etat = sqlhelper.run_one(a.server, a.base, SQL_ETAT)
        soc = sqlhelper.run_one(a.server, a.base, SQL_SOC)
        t023 = sqlhelper.run_one(a.server, a.base, SQL_T023)
    except RuntimeError as e:
        print("ERREUR :", e, file=sys.stderr); return 2
    tpl, concerned = build_template(etat, soc, t023, time.strftime("%Y-%m-%d"))
    a_traiter = sum(int(r["nb"]) for r in etat if str(r["STCOD"]) == "2")
    exemptes = sum(int(r["nb"]) for r in etat if str(r["STCOD"]) == "1")
    autres = sum(int(r["nb"]) for r in etat if str(r["STCOD"]) not in ("1", "2"))
    res = {"a_traiter_stcod2": a_traiter, "exemptes_stcod1": exemptes, "autres_stcod": autres, "dossiers": concerned,
           "soc_refun_vides": [r["DOS"].strip() for r in soc if not (r["REFUN"] or "").strip()]}
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("articles sans REFUN : %d geres en stock (STCOD 2, a traiter), %d hors stock (exemptes), %d autres STCOD" % (a_traiter, exemptes, autres))
        print("dossiers concernes : %s ; SOC.REFUN vide dans %d dossier(s)" % (", ".join(concerned) or "aucun", len(res["soc_refun_vides"])))
    if a_traiter == 0:
        return 0
    os.makedirs(a.post_dir, exist_ok=True)
    p = os.path.join(a.post_dir, "03_unites_reference.sql")
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(tpl)
    print("gabarit ecrit : %s (renseigner la table de decision, puis executer sous checkpoint)" % p)
    return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
