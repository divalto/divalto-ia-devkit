# -*- coding: utf-8 -*-
"""Inventaire des masques d'impression (.dhsi) d'un dossier : validation des fiches du skill.

  py dhsi_inventory.py --corpus <dossier des sources du pack livre> > inventaire.json

Sortie JSON sur stdout : types de blocs et leurs attributs, types d'objets, cles des
sous-sections, valeurs des enumerations, violations de l'ordre canonique de [presentation].
Lecture seule. Exit 0 succes, 2 usage (dossier absent).
"""
import argparse
import os, re, sys, json
from collections import Counter, defaultdict


def decouper(texte):
    """Lignes sans leur fin (CR/LF retires). Decoupage sur LF seulement, comme dhsi_parser.py :
    `splitlines` couperait aussi sur des octets 0x85 ou 0x0c que l'ISO-8859-1 peut porter."""
    return [l[:-1] if l.endswith("\r") else l for l in texte.split("\n")]


def _corpus():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", required=True,
                    help="dossier des sources du pack livre (fichiers .dhsi)")
    a = ap.parse_args()
    if not os.path.isdir(a.corpus):
        ap.error("dossier introuvable : %s" % a.corpus)
    return a.corpus


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
CORPUS = _corpus()
SEC_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
ATTR_RE = re.compile(r"^\s*([A-Za-z0-9_]+)=(.*)$")

# ordre canonique attendu de [presentation] -- celui de reference/structure-dhsi.md, section 3
# (`noms` AVANT `cadrage` : l'inverse signalait des violations sur des fichiers conformes)
EXPECTED_PRES = ["position", "taille", "angle", "noms", "cadrage", "actionbitmap",
                 "adapterfond", "id", "colonnes_saisie", "wstyle", "multi_ligne",
                 "imp_sel_resol", "assist_noms", "assist_masquable"]

stats = {
    "files": 0, "header_types": Counter(), "header_versions": Counter(),
    "bloc_attr_keys": Counter(), "type_bloc": Counter(),
    "masquable_utilisateur": Counter(), "bloc_fin_65535": 0, "bloc_count": 0,
    "bloc_unknown_examples": {},   # attr -> (file, value)
    "object_types": Counter(),
    "pres_keys": Counter(), "pres_unknown_examples": {},
    "pres_order_violations": [],   # (file, objtype, seq)
    "param_saisie_keys": Counter(), "type_date_values": Counter(),
    "type_date_missing_champ": 0, "champ_total": 0,
    "esp_si_zero_values": Counter(),
    "descr_keys": Counter(), "multilingue_values": Counter(),
    "format_examples": Counter(),
    "cadrage_values": Counter(), "multi_ligne_values": Counter(),
    "angle_values": Counter(),
    "param_cadre_keys": Counter(), "nature_values": Counter(),
    "epaisseur_values": Counter(), "couleurcadre_top": Counter(), "couleurfond_top": Counter(),
    "enreg_last_field": Counter(), "enreg_lines": 0,
    "commentaires_not_last": [],
    "sous_sections_par_objet": defaultdict(Counter),
    "sections_masque": Counter(),
}

KNOWN_BLOC = {"numero","libelle","taille","type_bloc","debut","fin","ident_unique","masquable_utilisateur"}
KNOWN_PRES = set(EXPECTED_PRES)

def indent_of(line):
    return len(line) - len(line.lstrip(" "))

def check_order(seq, expected):
    idx = [expected.index(k) for k in seq if k in expected]
    return all(idx[i] <= idx[i+1] for i in range(len(idx)-1))

for fn in sorted(os.listdir(CORPUS)):
    if not fn.lower().endswith(".dhsi"):
        continue
    path = os.path.join(CORPUS, fn)
    try:
        with open(path, encoding="iso-8859-1", newline="") as f:
            lines = decouper(f.read())
    except OSError:
        continue
    stats["files"] += 1
    if lines and lines[0].startswith(";>xwin4obj"):
        toks = lines[0].split()
        if len(toks) >= 3:
            stats["header_types"][toks[1]] += 1
            stats["header_versions"][toks[2]] += 1

    in_diva = False
    in_comment = False
    in_enreg = False
    cur_obj = None          # type d'objet courant ([champ]/[cadre]/...)
    cur_obj_indent = None
    cur_sub = None          # sous-section courante ([presentation]/...)
    cur_bloc = False
    pres_seq = []
    obj_subs = []           # ordre des sous-sections de l'objet courant

    def flush_obj():
        global pres_seq, obj_subs
        if cur_obj and pres_seq:
            if not check_order(pres_seq, EXPECTED_PRES):
                if len(stats["pres_order_violations"]) < 20:
                    stats["pres_order_violations"].append((fn, cur_obj, ",".join(pres_seq)))
        if cur_obj and obj_subs:
            if "commentaires" in obj_subs and obj_subs[-1] != "commentaires":
                if len(stats["commentaires_not_last"]) < 20:
                    stats["commentaires_not_last"].append((fn, cur_obj, ",".join(obj_subs)))
        pres_seq = []
        obj_subs = []

    for line in lines[1:]:
        m = SEC_RE.match(line)
        if m:
            name = m.group(1).lower()
            ind = indent_of(line)
            in_comment = False
            if name == "diva" or name == "diva_base":
                in_diva = True; flush_obj(); cur_obj = None; cur_bloc = False; in_enreg = False
                continue
            if name == "/diva":
                in_diva = False
                continue
            if in_diva:
                continue
            if name == "enregistrements":
                in_enreg = True; continue
            if name in ("masque", "defaut", "adresses"):
                in_enreg = False; continue
            if name == "bloc":
                flush_obj(); cur_obj = None; cur_sub = None; cur_bloc = True; in_enreg = False
                stats["bloc_count"] += 1
                continue
            in_enreg = False
            if name == "commentaires":
                in_comment = True
                cur_sub = "commentaires"
                if cur_obj:
                    obj_subs.append("commentaires")
                continue
            # sous-section d'objet connue ?
            if name in ("presentation", "description", "param_saisie", "texte",
                        "info_bulle", "touches", "traitements", "aide_page",
                        "reaffichage", "boutons") or name.startswith("param_"):
                cur_sub = name
                if cur_obj:
                    obj_subs.append(name)
                    stats["sous_sections_par_objet"][cur_obj][name] += 1
                continue
            # hors de tout [bloc] : section rattachee a [masque] (assistant_pages,
            # type_adresse1, adresse1...), pas un objet
            if not cur_bloc:
                stats["sections_masque"][name] += 1
                continue
            # sinon : nouvel objet dans le bloc
            flush_obj()
            cur_obj = name
            cur_obj_indent = ind
            cur_sub = None
            stats["object_types"][name] += 1
            if name == "champ":
                stats["champ_total"] += 1
            continue

        if in_diva or in_comment:
            continue
        if in_enreg:
            s = line.strip()
            if s.startswith('"'):
                stats["enreg_lines"] += 1
                last = s.split(",")[-1].strip()
                stats["enreg_last_field"][last] += 1
            continue
        a = ATTR_RE.match(line)
        if not a:
            continue
        key, val = a.group(1).lower(), a.group(2).strip()
        if cur_bloc and cur_obj is None and cur_sub is None:
            stats["bloc_attr_keys"][key] += 1
            if key == "type_bloc": stats["type_bloc"][val] += 1
            elif key == "masquable_utilisateur": stats["masquable_utilisateur"][val] += 1
            elif key == "fin" and val == "65535": stats["bloc_fin_65535"] += 1
            if key not in KNOWN_BLOC and key not in stats["bloc_unknown_examples"]:
                stats["bloc_unknown_examples"][key] = (fn, val)
            continue
        if cur_sub == "presentation":
            stats["pres_keys"][key] += 1
            pres_seq.append(key)
            if key not in KNOWN_PRES and key not in stats["pres_unknown_examples"]:
                stats["pres_unknown_examples"][key] = (fn, cur_obj, val)
            if key == "cadrage": stats["cadrage_values"][val] += 1
            elif key == "multi_ligne": stats["multi_ligne_values"][val] += 1
            elif key == "angle": stats["angle_values"][val] += 1
        elif cur_sub == "param_saisie":
            stats["param_saisie_keys"][key] += 1
            if key == "type_date": stats["type_date_values"][val] += 1
            elif key == "esp_si_zero": stats["esp_si_zero_values"][val] += 1
        elif cur_sub == "description":
            stats["descr_keys"][key] += 1
            if key == "multilingue": stats["multilingue_values"][val] += 1
            elif key == "format": stats["format_examples"][val] += 1
        elif cur_sub == "param_cadre":
            stats["param_cadre_keys"][key] += 1
            if key == "nature": stats["nature_values"][val] += 1
            elif key == "epaisseur": stats["epaisseur_values"][val] += 1
            elif key == "wnom_couleurcadre": stats["couleurcadre_top"][val] += 1
            elif key == "wnom_couleurfond": stats["couleurfond_top"][val] += 1
    flush_obj()

def top(c, n=15):
    return dict(Counter(c).most_common(n))

out = {
    "files": stats["files"],
    "header_types": dict(stats["header_types"]),
    "header_versions": dict(stats["header_versions"]),
    "blocs": {
        "total": stats["bloc_count"],
        "attr_keys": top(stats["bloc_attr_keys"], 30),
        "type_bloc": dict(stats["type_bloc"]),
        "masquable_utilisateur": dict(stats["masquable_utilisateur"]),
        "fin_65535": stats["bloc_fin_65535"],
        "unknown_attr_examples": stats["bloc_unknown_examples"],
    },
    "object_types": top(stats["object_types"], 30),
    "sections_masque": dict(stats["sections_masque"]),
    "presentation": {
        "keys": top(stats["pres_keys"], 30),
        "unknown_examples": {k: v for k, v in list(stats["pres_unknown_examples"].items())[:20]},
        "order_violations": stats["pres_order_violations"],
        "cadrage_values": dict(stats["cadrage_values"]),
        "multi_ligne_values": dict(stats["multi_ligne_values"]),
        "angle_values": top(stats["angle_values"], 10),
    },
    "param_saisie": {
        "keys": top(stats["param_saisie_keys"], 20),
        "type_date_values": dict(stats["type_date_values"]),
        "champ_total": stats["champ_total"],
        "esp_si_zero_values": dict(stats["esp_si_zero_values"]),
    },
    "description": {
        "keys": top(stats["descr_keys"], 20),
        "multilingue_values": dict(stats["multilingue_values"]),
        "format_top": top(stats["format_examples"], 15),
    },
    "param_cadre": {
        "keys": top(stats["param_cadre_keys"], 15),
        "nature_values": dict(stats["nature_values"]),
        "epaisseur_values": top(stats["epaisseur_values"], 10),
        "couleurcadre_top": top(stats["couleurcadre_top"], 8),
        "couleurfond_top": top(stats["couleurfond_top"], 8),
    },
    "enregistrements": {
        "lines": stats["enreg_lines"],
        "last_field": top(stats["enreg_last_field"], 8),
    },
    "commentaires_not_last": stats["commentaires_not_last"],
    "sous_sections_par_objet": {k: dict(v) for k, v in
                                 sorted(stats["sous_sections_par_objet"].items())[:25]},
}
print(json.dumps(out, indent=1, ensure_ascii=False))
