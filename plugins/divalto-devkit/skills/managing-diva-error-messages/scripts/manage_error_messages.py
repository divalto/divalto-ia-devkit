#!/usr/bin/env python3
"""Lit / compare les messages d'erreur applicatifs DIVA (fichiers XXferr).

Un XXferr.dhfi est un fichier ISAM sequentiel indexe (table XErr : Nivalerte,
Errnum, Errtxt). Ce script NE lit PAS les octets a la main : il lance en sous-process
sa copie locale `scripts/_read_isam.py` (copie identique du `read_isam.py` de
`reading-isam-files`, cle A), ce qui evite tout sous-comptage (on lit les vrais
enregistrements, pas une regex sur octets).

Modes :
    --list                : liste les codes + libelles
    --check <code>        : verifie qu'un code existe + renvoie son libelle
    --diff <autre.dhfi>   : compare les ensembles de codes entre 2 fichiers
                            (ajoutes / retires) -- detection de derive / arbitrage

L'index (.dhfi) ne dit pas tout : un message peut etre present dans les donnees (.dhfd)
et absent de l'index -- la lecture par cle ne le trouve pas, mais il existe deja. Le
script lit donc aussi le .dhfd de la paire (a cote du .dhfi) : `--check` dit dans quel
cas on est (`etat`), `--list` et `--diff` listent ces messages (`hors_index`).

Usage :
    py manage_error_messages.py --file "<...>/gtferr.dhfi" --list

La structure d'enregistrement par defaut (`structures/structure_xxferr.json`) couvre
les XXferr standard ET specifiques (meme table XErr). Emplacement du fichier : par
convention `objets/`, mais peut etre ailleurs -> localiser via
`understanding-integrator-workspace`.

Sortie JSON. Exit codes : 0 = ok (resultat), 1 = vide / code absent des deux fichiers,
2 = erreur (dont : .dhfd de la paire introuvable), 3 = `--check` : code present dans les
donnees, absent de l'index (ne pas l'ajouter : regenerer les cles).
"""

import argparse
import json
import os
import re
import subprocess
import sys

DEFAULT_STRUCTURE = os.path.join(os.path.dirname(__file__), "structures", "structure_xxferr.json")
# Copie locale identique du read_isam.py de reading-isam-files : le skill ne lance aucun
# script d'un autre skill.
DEFAULT_READ_ISAM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_read_isam.py")

# Les trois reponses de --check (champ `etat`).
ETAT_INDEX = "dans l'index"
ETAT_HORS_INDEX = "hors index"
ETAT_ABSENT = "absent"
EXIT_HORS_INDEX = 3

# Le fichier des donnees (.dhfd) : chaque enregistrement y est precede de deux octets de
# longueur, poids forts d'abord (doc Divalto, « Structure des fichiers de type N »). La
# longueur varie : 206 (la taille de XErr) dans 11 des 13 fichiers du standard X.13, 200 dans
# tout ppferr, et gmferr en a deux plus courts (76, 102). Lu en binaire, sans la DLL : sur ces
# 13 paires, cette lecture rend les memes numeros, le meme nombre d'enregistrements par numero
# et les memes libelles que la lecture par la cle A (13 452 numeros). Un message supprime par
# la DLL disparait du .dhfd (essai). Errnum=0 = commentaire.
_DONNEE = re.compile(rb"\x00([\x06-\xce])(.)([ 0-9]{5})", re.S)

# Commentaires et bandeaux de section : dans les XXferr du standard, ce sont des enregistrements
# qui portent le numero d'un vrai code (`;*`, `;* Budgets`, `+-----`, `¦ Titre`, `*`, ligne
# vide). Un libelle vide, ou qui commence par l'un de ces caracteres, ne compte pas comme
# message pour un doublon. Mesure sur les 13 paires : 424 codes portent plusieurs
# enregistrements, aucun ne porte deux messages.
DECOR = ";+|¦*-."


def read_records(dhfi_path, read_isam_script, structure_path):
    """Invoque read_isam.py (cle A) et retourne la liste des enregistrements XErr.

    Retourne (records, error_msg). records = [{Errnum, Errtxt, Nivalerte}, ...].
    """
    if not os.path.isfile(dhfi_path):
        return None, f"fichier introuvable : {dhfi_path}"
    if not os.path.isfile(read_isam_script):
        return None, f"read_isam.py introuvable : {read_isam_script} (fournir --read-isam-script)"
    if not os.path.isfile(structure_path):
        return None, f"structure introuvable : {structure_path}"
    try:
        r = subprocess.run(
            # chemin absolu : la DLL n'ouvre pas un chemin relatif (code 20)
            ["py", read_isam_script, "--file", os.path.abspath(dhfi_path),
             "--structure", structure_path, "--key", "A", "--max", "100000",
             "--fields", "Errnum,Errtxt,Nivalerte"],
            capture_output=True, text=True, encoding="utf-8", timeout=180,
        )
        if r.returncode not in (0, 1):
            return None, f"read_isam.py exit={r.returncode} : {r.stderr[:400]}"
        data = json.loads(r.stdout)
        return data.get("records", []), None
    except Exception as e:
        return None, f"lecture echouee : {e}"


def read_donnees(dhfi_path):
    """Lit le .dhfd de la paire (a cote du .dhfi, casse ignoree).

    Retourne ({code_int: [libelle, ...]}, error_msg) : un libelle par enregistrement.
    """
    rep, nom = os.path.split(os.path.abspath(dhfi_path))
    cible = os.path.splitext(nom)[0].lower() + ".dhfd"
    dhfd = next((os.path.join(rep, n) for n in os.listdir(rep) if n.lower() == cible), None)
    if not dhfd:
        return None, (f"fichier des donnees introuvable : {cible} a cote de {dhfi_path} -- "
                      "sans lui, un code absent de l'index ne peut pas etre dit absent")
    try:
        dd = open(dhfd, "rb").read()
    except OSError as e:
        return None, f"lecture du fichier des donnees echouee : {e}"
    out = {}
    for m in _DONNEE.finditer(dd):
        num = m.group(3).strip()
        if not num.isdigit() or int(num) == 0:
            continue
        fin = m.start() + 2 + m.group(1)[0]
        texte = dd[m.start() + 8:fin].decode("windows-1252", "replace").strip()
        out.setdefault(int(num), []).append(texte)
    return out, None


def is_code(errnum):
    """Un vrai code erreur : Errnum numerique non nul (Errnum=0 = ligne de commentaire ;*)."""
    s = (errnum or "").strip()
    return s.isdigit() and int(s) != 0


def codes_multi(records):
    """{code_int: [libelle, ...]} pour les enregistrements qui sont de vrais codes."""
    out = {}
    for rec in records:
        if is_code(rec.get("Errnum")):
            out.setdefault(int(rec["Errnum"].strip()), []).append(rec.get("Errtxt", "").strip())
    return out


def codes_map(records):
    """{code_int: libelle} pour les enregistrements qui sont de vrais codes."""
    return {c: libs[0] for c, libs in codes_multi(records).items()}


def est_message(lib):
    """Un message, pas un commentaire ni un bandeau de section (cf. DECOR)."""
    return bool(lib) and lib[0] not in DECOR


def en_trop(libs_index, libs_donnees):
    """Libelles des enregistrements des donnees que l'index ne porte pas (difference de comptes :
    un code peut etre dans l'index ET avoir un autre enregistrement hors index)."""
    reste = list(libs_index)
    trop = []
    for lib in libs_donnees:
        if lib in reste:
            reste.remove(lib)
        else:
            trop.append(lib)
    return trop


def hors_index(records, donnees):
    """Enregistrements presents dans les donnees et absents de l'index : [{code, message}]."""
    index = codes_multi(records)
    out = []
    for c in sorted(donnees):
        for lib in en_trop(index.get(c, []), donnees[c]):
            out.append({"code": c, "message": lib})
    return out


def cmd_list(records, donnees):
    cm = codes_map(records)
    items = [{"code": c, "message": cm[c]} for c in sorted(cm)]
    return {"total_codes": len(items), "codes": items, "hors_index": hors_index(records, donnees)}


def cmd_check(records, donnees, code):
    try:
        target = int(str(code).strip())
    except ValueError:
        return {"code": code, "found": False, "error": "code non numerique"}
    libs = codes_multi(records).get(target, [])
    en_donnees = donnees.get(target, [])
    if libs:
        out = {"code": target, "found": True, "etat": ETAT_INDEX, "message": libs[0]}
        # Doublon : deux MESSAGES ; les commentaires et bandeaux du meme numero ne comptent pas.
        msgs = [lib for lib in libs if est_message(lib)]
        if len(msgs) > 1:
            out["messages"] = msgs
        trop = en_trop(msgs, [lib for lib in en_donnees if est_message(lib)])
        if trop:
            out["donnees_hors_index"] = trop
        if len(msgs) > 1 or trop:
            out["doublon"] = (f"{len(msgs) + len(trop)} messages pour ce code ({len(msgs)} dans "
                              f"l'index, {len(trop)} dans les donnees seulement) : n'en garder "
                              "qu'un -- les commentaires et bandeaux ne comptent pas")
        return out
    if en_donnees:
        return {
            "code": target, "found": False, "etat": ETAT_HORS_INDEX,
            "message_donnees": en_donnees[0],
            "conseil": "Present dans les donnees (.dhfd), absent de l'index (.dhfi) : la lecture "
                       "par cle ne le trouve pas, mais le message existe deja. Ne pas l'ajouter "
                       "(ce serait un doublon) : regenerer les cles du fichier (Xreof ; Xtools, "
                       "menu Isam > Reorganiser, l'appelle), apres sauvegarde des deux fichiers, "
                       "puis livrer les deux.",
        }
    return {"code": target, "found": False, "etat": ETAT_ABSENT,
            "conseil": "Absent de l'index et des donnees : le message est a creer."}


def cmd_diff(records_a, records_b, donnees_a, donnees_b, file_a, file_b):
    a = codes_map(records_a)
    b = codes_map(records_b)
    sa, sb = set(a), set(b)
    only_a = sorted(sa - sb)
    only_b = sorted(sb - sa)
    return {
        "file_a": file_a, "file_b": file_b,
        "count_a": len(sa), "count_b": len(sb),
        "common": len(sa & sb),
        "only_in_a": [{"code": c, "message": a[c]} for c in only_a],
        "only_in_b": [{"code": c, "message": b[c]} for c in only_b],
        "hors_index_a": hors_index(records_a, donnees_a),
        "hors_index_b": hors_index(records_b, donnees_b),
        "note": "only_in_a = presents dans A absents de B. Pour un arbitrage downgrade : "
                "A=downgrade, B=standard -> only_in_a = candidats CUSTOM a PRESERVER "
                "(jamais d'adoption aveugle du standard). Un code custom dans un fichier "
                "STANDARD = violation de norme (le custom doit vivre dans le XXferr du partenaire). "
                "only_in_a / only_in_b ne comptent que l'index : hors_index_a / hors_index_b = "
                "presents dans les donnees, absents de l'index -- ils existent, a preserver aussi.",
    }


def main():
    ap = argparse.ArgumentParser(description="Lit / compare les messages d'erreur applicatifs (XXferr).")
    ap.add_argument("--file", required=True, help="Chemin du XXferr.dhfi")
    ap.add_argument("--read-isam-script", default=DEFAULT_READ_ISAM,
                    help="Chemin d'un read_isam.py (defaut : la copie locale scripts/_read_isam.py)")
    ap.add_argument("--structure", default=DEFAULT_STRUCTURE,
                    help="Structure XErr (defaut : structures/structure_xxferr.json embarquee)")
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--list", action="store_true", help="Liste codes + libelles")
    grp.add_argument("--check", metavar="CODE", help="Verifie l'existence d'un code")
    grp.add_argument("--diff", metavar="AUTRE_DHFI", help="Compare les codes avec un autre XXferr")
    args = ap.parse_args()

    records, err = read_records(args.file, args.read_isam_script, args.structure)
    if not err:
        donnees, err = read_donnees(args.file)
    if err:
        print(f"Erreur : {err}", file=sys.stderr)
        sys.exit(2)

    code_sortie = None
    if args.list:
        payload = cmd_list(records, donnees)
        success = payload["total_codes"] > 0
    elif args.check:
        payload = cmd_check(records, donnees, args.check)
        success = payload.get("found", False)
        if payload.get("etat") == ETAT_HORS_INDEX:
            code_sortie = EXIT_HORS_INDEX
    else:  # diff
        records_b, err_b = read_records(args.diff, args.read_isam_script, args.structure)
        if not err_b:
            donnees_b, err_b = read_donnees(args.diff)
        if err_b:
            print(f"Erreur (fichier B) : {err_b}", file=sys.stderr)
            sys.exit(2)
        payload = cmd_diff(records, records_b, donnees, donnees_b, args.file, args.diff)
        success = True

    result = {"file": args.file, **payload}
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    sys.exit(code_sortie if code_sortie is not None else (0 if success else 1))


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
