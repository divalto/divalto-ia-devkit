#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Complete l'alignement d'un dictionnaire SPECIFIQUE sur le standard de la version finale, pour
qu'A5PMMAJ le migre lui-meme : apres `modify_field_nature.py` (Nature), il reste deux choses que
le changement de Nature ne fait pas, et sans lesquelles A5PMMAJ / XPSQL ne voient rien a faire :

1. la couche `[CHAMPL]` du champ compose (sa decomposition en champs locaux = colonnes SQL) :
   en X.13, `nom=GrRef` = `FullRef,1` + `Sref,34`, `FullRef` (Nature 33) = `Ref,1` + `ArtInd,26` ;
   les `[CHAMP]` / `[CHAMPL]` references par le standard et absents du specifique sont ajoutes ;
2. `Versionbase=` des blocs `[BASE]` dont une table utilise le champ : la version du fichier doit
   changer (valeur du pack final, ex. 223) pour que la synchro le traite.

3. avec `--convert`, un champ du specifique devenu SOUS-CHAMP d'un compose du standard final
   (`blno` -> `FullBlNo` = `PrefBlno` + `BlNo`, verdict "A CONVERTIR" de `compare_spe_fields.py`) :
   remplace dans les tables du specifique par le compose (positions des champs suivants
   decalees, dans la `Taille=` de la table), `[CHAMP]` du compose et des autres sous-champs et
   `[CHAMPL]` copies du standard final, Nature du sous-champ alignee (il sert desormais a la
   decomposition). Refuse un champ present dans un `[INDEX]` du specifique (recalcul des cles non
   gere) et une table trop petite pour le compose : note explicite, aucune operation.

Le script calcule un PLAN (operations avec numeros de ligne, contenu attendu, contenu nouveau)
et, avec --apply, l'execute de bas en haut par `patch_file.py` -- copie embarquee dans ce dossier
de celui du skill `writing-diva-files` (voie sanctionnee pour ecrire un fichier DIVA). Toujours travailler sur
une COPIE (`<migration>\\surcharges\\<V>\\<dico>.dhsd`), jamais sur le dossier FHSQL de la base.
Controler ensuite avec `xwin_fusiondico.py` et, pour la coherence des positions, `validate_dhsd.py`.

Usage :
    py align_spe_dictionary.py --spe "<migration>\\surcharges\\X6\\mifdd.dhsd" --std-to-dir "<install_dir>\\VersionX13" \\
        --fields GrRef --pack 223 --user ROOT [--work-dir <dossier>] [--apply] [--json]
    py align_spe_dictionary.py --spe ... --std-to-dir ... --convert blno,cdno,fano --pack 223 [--apply]
Codes retour : 0 rien a faire ou plan applique, 1 plan a appliquer (sans --apply), 2 erreur.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time

STD_DICOS_ORDER = ["gtfdd", "a5dd", "ccfdd", "rcfdd", "ggfdd", "grfdd", "gafdd", "ppfdd", "spfdd", "qufdd", "dofdd",
                   "cofdd", "gmfdd", "wmsfdd", "pvfdd", "rtlfdd", "mofdd", "rcfebcdd", "rcftredd", "bifdd"]


def read_lines(path):
    with open(path, "r", encoding="cp1252", errors="replace", newline="") as fh:
        return [l.rstrip("\r\n") for l in fh]


def parse(lines):
    """Blocs du dictionnaire avec numeros de ligne (1-based).
    champ[nom_min] = {start (ligne [CHAMP]), end (derniere ligne du bloc), nom, lines}
    champl[nom_min] = {start (ligne nom=), end (ligne [/CHAMPL]), subs:[(nom, pos, gel)]}
    tables[nom_min] = {fields:[nom...]} ; bases[nom_min] = {versionbase_line, versionbase, tables:[...]}
    """
    champ, champl, tables, bases = {}, {}, {}, {}
    i, n = 0, len(lines)
    first_table = None
    while i < n:
        l = lines[i]
        if l == "[CHAMP]":
            j = i + 1
            while j < n and not lines[j].startswith("[") and not lines[j].startswith("nom="):
                j += 1
            block = lines[i:j]
            nom = next((b[4:].split(",")[0] for b in block if b.startswith("Nom=")), None)
            if nom:
                champ[nom.lower()] = {"start": i + 1, "end": j, "nom": nom, "lines": block}
            i = j; continue
        if l.startswith("nom=") and i + 1 < n and lines[i + 1] == "[CHAMPL]":
            nom = l[4:]
            j = i + 2; subs = []
            while j < n and lines[j] != "[/CHAMPL]":
                if lines[j].startswith("Nom="):
                    parts = lines[j][4:].split(",")
                    subs.append((parts[0], int(parts[1]), parts[-1]))
                j += 1
            champl[nom.lower()] = {"start": i + 1, "end": j + 1, "nom": nom, "subs": subs}
            i = j + 1; continue
        if l == "[TABLE]":
            if first_table is None:
                first_table = i + 1
            j = i + 1; nom = None; fields = []
            while j < n and lines[j] != "[/CHAMPS]":
                if nom is None and lines[j].startswith("Nom=") and lines[j].endswith(",1"):
                    nom = lines[j][4:].split(",")[0]
                elif lines[j].startswith("Nom=") and nom is not None and "[CHAMPS]" in lines[i:j]:
                    fields.append(lines[j][4:].split(",")[0])
                j += 1
            if nom:
                tables[nom.lower()] = {"nom": nom, "fields": fields}
            i = j + 1; continue
        if l == "[BASE]":
            j = i + 1; nom = None; vb_line = None; vb = None; tl = []
            while j < n and lines[j] != "[/TABLES]":
                if nom is None and lines[j].startswith("Nom="):
                    nom = lines[j][4:].split(",")[0]
                elif lines[j].startswith("Versionbase="):
                    vb_line, vb = j + 1, lines[j][12:]
                elif lines[j].startswith("Nom=") and "[TABLES]" in lines[i:j]:
                    tl.append(lines[j][4:].split(",")[0].lower())
                j += 1
            if nom:
                bases[nom.lower()] = {"nom": nom, "versionbase_line": vb_line, "versionbase": vb, "tables": tl}
            i = j + 1; continue
        i += 1
    return {"champ": champ, "champl": champl, "tables": tables, "bases": bases, "first_table": first_table}


def table_blocks(lines):
    """Tables avec numeros de ligne : nom_min -> {nom, taille, champs_start, champs_end, fields:[(nom, pos, reste)]}."""
    out = {}
    i, n = 0, len(lines)
    while i < n:
        if lines[i] != "[TABLE]":
            i += 1; continue
        j = i + 1; nom = None; taille = None; cs = ce = None; fields = []
        while j < n and lines[j] != "[/CHAMPS]":
            l = lines[j]
            if cs is None and nom is None and l.startswith("Nom=") and l.endswith(",1"):
                nom = l[4:].split(",")[0]
            elif cs is None and l.startswith("Taille="):
                try:
                    taille = int(l[7:].split(",")[0])
                except ValueError:
                    taille = None
            elif l == "[CHAMPS]":
                cs = j + 1
            elif cs is not None and l.startswith("Nom="):
                parts = l[4:].split(",")
                fields.append((parts[0], int(parts[1]), "," + ",".join(parts[2:])))
            j += 1
        ce = j + 1
        if nom and cs:
            out[nom.lower()] = {"nom": nom, "taille": taille, "champs_start": cs, "champs_end": ce, "fields": fields}
        i = j + 1
    return out


def index_fields(lines):
    """Champs des [INDEX] du dictionnaire : nom_min -> [index]."""
    out, cur, dans, index = {}, None, False, False
    for l in lines:
        if l == "[INDEX]":
            cur, dans, index = None, False, True
        elif l == "[/INDEX]":
            cur, dans, index = None, False, False
        elif not index:
            continue                          # les [CHAMPS] d'une [TABLE] ne sont pas des cles
        elif l == "[CHAMPS]" and cur is not None:
            dans = True
        elif l == "[/CHAMPS]":
            dans = False
        elif l.startswith("Nom=") and cur is None and not dans:
            cur = l[4:].split(",")[0]
        elif dans and l.startswith("Nom="):
            out.setdefault(l[4:].split(",")[0].lower(), []).append(cur)
    return out


def nature_size(nature):
    """Largeur d'un champ d'apres sa Nature quand elle est certaine : alphanumerique `n`, numerique `n,0`."""
    if not nature:
        return None
    a = nature.split(",")
    if a[0].isdigit() and (len(a) == 1 or a[1:] == ["0"]):
        return int(a[0])
    return None


def std_dicos(std_dir):
    found = {}
    for p in glob.glob(os.path.join(std_dir, "*.dhsd")):
        name = os.path.splitext(os.path.basename(p))[0].lower()
        if name in STD_DICOS_ORDER:
            found[name] = p
    return [found[d] for d in STD_DICOS_ORDER if d in found]


def find_in_std(dicos_parsed, kind, name):
    for p, d in dicos_parsed:
        if name.lower() in d[kind]:
            return p, d[kind][name.lower()]
    return None, None


def champ_block_for_spe(std_block_lines, user, stamp):
    """Bloc [CHAMP] du standard transpose pour un specifique : Version du jour, Gel=1, sans DateM."""
    out = ["[CHAMP]", "Version=1,%s,%-20s,%s,%-20s" % (stamp, user, stamp, user)]
    for b in std_block_lines[1:]:
        if b.startswith("Version=") or b.startswith("DateM="):
            continue
        if b.startswith("Gel="):
            b = "Gel=1"
        out.append(b)
    return out


def champl_block_for_spe(nom, subs):
    return ["nom=" + nom, "[CHAMPL]"] + ["Nom=%s,%d,0,0,N,1" % (s, pos) for s, pos, _ in subs] + ["[/CHAMPL]"]


def insertion_point_champ(parsed, new_name):
    """Avant le bloc [CHAMP] du premier champ (ordre du fichier) dont le nom est superieur."""
    blocks = sorted(parsed["champ"].values(), key=lambda c: c["start"])
    for c in blocks:
        if c["nom"].lower() > new_name.lower():
            return c["start"]
    return (blocks[-1]["end"] + 1) if blocks else (parsed["first_table"] or 1)


def insertion_point_champl(parsed, new_name):
    blocks = sorted(parsed["champl"].values(), key=lambda c: c["start"])
    for c in blocks:
        if c["nom"].lower() > new_name.lower():
            return c["start"]
    return (blocks[-1]["end"] + 1) if blocks else None


def build_plan(spe_path, std_dir, fields, pack, user, stamp=None, convert=None):
    stamp = stamp or time.strftime("%Y%m%d%H%M%S")
    lines = read_lines(spe_path)
    spe = parse(lines)
    stds = [(p, parse(read_lines(p))) for p in std_dicos(std_dir)]
    if not stds:
        raise RuntimeError("aucun dictionnaire standard dans %s" % std_dir)
    ops, notes = [], []
    to_add_champ, to_add_champl = {}, {}

    def ensure_sub(name):
        """Un champ reference par une decomposition standard : present dans le specifique ?"""
        if name.lower() in spe["champ"] or name.lower() in to_add_champ:
            return
        p, blk = find_in_std(stds, "champ", name)
        if not blk:
            notes.append("champ %s introuvable dans le standard %s" % (name, std_dir)); return
        to_add_champ[name.lower()] = champ_block_for_spe(blk["lines"], user, stamp)
        _, cl = find_in_std(stds, "champl", name)
        if cl and name.lower() not in spe["champl"]:
            to_add_champl[name.lower()] = (cl["nom"], cl["subs"])
            for s, _, _ in cl["subs"]:
                ensure_sub(s)

    for f in fields:
        fl = f.lower()
        spe_c = spe["champ"].get(fl)
        _, std_c = find_in_std(stds, "champ", f)
        if not spe_c:
            notes.append("champ %s absent du specifique : rien a aligner" % f); continue
        if not std_c:
            notes.append("champ %s absent du standard cible" % f); continue
        nat_spe = next((b[7:] for b in spe_c["lines"] if b.startswith("Nature=")), None)
        nat_std = next((b[7:] for b in std_c["lines"] if b.startswith("Nature=")), None)
        if nat_spe != nat_std:
            notes.append("ATTENTION %s : Nature specifique %s <> standard %s : passer d'abord modify_field_nature.py" % (f, nat_spe, nat_std))
        _, std_cl = find_in_std(stds, "champl", f)
        spe_cl = spe["champl"].get(fl)
        if std_cl:
            std_subs = [(s, pos) for s, pos, _ in std_cl["subs"]]
            spe_subs = [(s, pos) for s, pos, _ in spe_cl["subs"]] if spe_cl else []
            if std_subs != spe_subs:
                new = champl_block_for_spe(std_cl["nom"], std_cl["subs"])
                if spe_cl:
                    ops.append({"op": "replace", "line_range": (spe_cl["start"], spe_cl["end"]), "expect": lines[spe_cl["start"] - 1:spe_cl["end"]],
                                "content": new, "what": "[CHAMPL] nom=%s : %s -> %s" % (f, spe_subs, std_subs)})
                else:
                    to_add_champl[fl] = (std_cl["nom"], std_cl["subs"])
                for s, _, _ in std_cl["subs"]:
                    ensure_sub(s)
        # Versionbase des bases dont une table utilise le champ
        for tname, t in spe["tables"].items():
            if any(x.lower() == fl for x in t["fields"]):
                for bname, b in spe["bases"].items():
                    if tname in b["tables"] and b["versionbase_line"] and b["versionbase"].strip() != str(pack):
                        if not any(o.get("base") == bname for o in ops):
                            ops.append({"op": "replace", "line_range": (b["versionbase_line"], b["versionbase_line"]), "base": bname,
                                        "expect": [lines[b["versionbase_line"] - 1]], "content": ["Versionbase=%s" % pack],
                                        "what": "[BASE] %s (table %s) : Versionbase %s -> %s" % (b["nom"], t["nom"], b["versionbase"].strip(), pack)})
    # --- conversion : champ du specifique devenu sous-champ d'un compose du standard final ---
    tblocks, idx = table_blocks(lines), index_fields(lines)
    candidats = {}                                 # champ_min -> (compose, largeur du compose, tables)
    for f in convert or []:
        fl = f.lower()
        spe_c = spe["champ"].get(fl)
        if not spe_c:
            notes.append("champ %s absent du specifique : rien a convertir" % f); continue
        comps = {}
        for _p, d in stds:
            for cl in d["champl"].values():
                if 2 <= len(cl["subs"]) <= 3 and any(s.lower() == fl for s, _, _ in cl["subs"]):
                    comps.setdefault(cl["nom"].lower(), cl)
        if not comps:
            notes.append("%s : aucun compose du standard final ne le contient comme sous-champ" % f); continue
        if len(comps) > 1:
            notes.append("%s : sous-champ de plusieurs composes (%s), conversion non choisie"
                         % (f, ", ".join(sorted(c["nom"] for c in comps.values())))); continue
        cl = next(iter(comps.values()))
        _, std_cc = find_in_std(stds, "champ", cl["nom"])
        size_c = nature_size(next((b[7:] for b in std_cc["lines"] if b.startswith("Nature=")), None)) if std_cc else None
        if not size_c:
            notes.append("%s : Nature du compose %s indeterminee, conversion non faite" % (f, cl["nom"])); continue
        if fl in idx:
            notes.append("%s : present dans un [INDEX] du specifique (%s) -- recalcul des cles non gere, conversion a faire a la main"
                         % (f, ", ".join(idx[fl]))); continue
        using = [k for k, tb in tblocks.items() if any(x[0].lower() == fl for x in tb["fields"])]
        if not using:
            notes.append("%s : utilise dans aucune table du specifique, rien a convertir" % f); continue
        candidats[fl] = (cl, size_c, using)

    # reecriture des tables : un remplacement par table, decalage cumule des positions
    refuses = set()
    reecrites = {}
    for k in sorted({t for _c, _s, us in candidats.values() for t in us}):
        tb = tblocks[k]
        flds = tb["fields"]
        out_lines, shift, faits, fin = [], 0, [], None
        for i, (nom, pos, reste) in enumerate(flds):
            largeur = (flds[i + 1][1] - pos) if i + 1 < len(flds) else nature_size(
                next((b[7:] for b in spe["champ"].get(nom.lower(), {"lines": []})["lines"] if b.startswith("Nature=")), None))
            c = candidats.get(nom.lower())
            if c:
                if largeur is None:
                    largeur = nature_size(next((b[7:] for b in spe["champ"][nom.lower()]["lines"] if b.startswith("Nature=")), None))
                out_lines.append("Nom=%s,%d%s" % (c[0]["nom"], pos + shift, reste))
                faits.append("%s -> %s" % (nom, c[0]["nom"]))
                fin = pos + shift + c[1] - 1
                shift += c[1] - (largeur or 0)
            else:
                out_lines.append("Nom=%s,%d%s" % (nom, pos + shift, reste))
                fin = (pos + shift + largeur - 1) if largeur else None
        if tb["taille"] is not None and fin is not None and fin > tb["taille"]:
            notes.append("table %s : Taille=%d insuffisante pour %s (fin a %d) -- agrandir Taille= d'abord, conversion non faite"
                         % (tb["nom"], tb["taille"], ", ".join(faits), fin))
            refuses |= {nom.lower() for nom, _p, _r in flds if nom.lower() in candidats}
            continue
        if fin is None:
            notes.append("table %s : largeur du dernier champ indeterminee, Taille= non verifiee" % tb["nom"])
        reecrites[k] = (out_lines, faits)
    for k, (out_lines, faits) in reecrites.items():
        tb = tblocks[k]
        if any(nom.lower() in refuses for nom, _p, _r in tb["fields"]):
            continue
        ops.append({"op": "replace", "line_range": (tb["champs_start"] + 1, tb["champs_end"] - 1),
                    "expect": lines[tb["champs_start"]:tb["champs_end"] - 1], "content": out_lines,
                    "what": "[TABLE] %s : %s" % (tb["nom"], ", ".join(faits))})
    for fl, (cl, size_c, using) in candidats.items():
        if fl in refuses:
            continue
        spe_c = spe["champ"][fl]
        _, std_s = find_in_std(stds, "champ", spe_c["nom"])
        nat_std = next((b[7:] for b in std_s["lines"] if b.startswith("Nature=")), None) if std_s else None
        k_nat = next((i for i, b in enumerate(spe_c["lines"]) if b.startswith("Nature=")), None)
        if nat_std and k_nat is not None and spe_c["lines"][k_nat][7:] != nat_std:
            ops.append({"op": "replace", "line_range": (spe_c["start"] + k_nat, spe_c["start"] + k_nat),
                        "expect": [spe_c["lines"][k_nat]], "content": ["Nature=%s" % nat_std],
                        "what": "[CHAMP] %s : Nature %s -> %s (sous-champ de %s)" % (spe_c["nom"], spe_c["lines"][k_nat][7:], nat_std, cl["nom"])})
        ensure_sub(cl["nom"])
        for tname in using:
            for bname, b in spe["bases"].items():
                if tname in b["tables"] and b["versionbase_line"] and b["versionbase"].strip() != str(pack):
                    if not any(o.get("base") == bname for o in ops):
                        ops.append({"op": "replace", "line_range": (b["versionbase_line"], b["versionbase_line"]), "base": bname,
                                    "expect": [lines[b["versionbase_line"] - 1]], "content": ["Versionbase=%s" % pack],
                                    "what": "[BASE] %s (table %s) : Versionbase %s -> %s" % (b["nom"], tblocks[tname]["nom"], b["versionbase"].strip(), pack)})

    sans_section = []
    for name, (nom, subs) in to_add_champl.items():
        at = insertion_point_champl(spe, nom)
        if at is None:                         # aucun [CHAMPL] dans le specifique : section a creer
            sans_section.append((nom, subs)); continue
        ops.append({"op": "insert", "line": at, "content": champl_block_for_spe(nom, subs), "what": "[CHAMPL] nom=%s ajoute" % nom})
    if sans_section:
        sans_section.sort(key=lambda x: x[0].lower())
        # les [CHAMPL] vivent dans une section [CHAMPR], entre le dernier [CHAMP] et la premiere [TABLE]
        ops.append({"op": "insert", "line": spe["first_table"] or len(lines) + 1,
                    "content": ["[CHAMPR]"] + sum((champl_block_for_spe(n, s) for n, s in sans_section), []) + ["[/CHAMPR]"],
                    "what": "[CHAMPR] cree : %s" % ", ".join("[CHAMPL] nom=%s ajoute" % n for n, _ in sans_section)})
    for name, block in to_add_champ.items():
        nom = next(b[4:].split(",")[0] for b in block if b.startswith("Nom="))
        ops.append({"op": "insert", "line": insertion_point_champ(spe, nom), "content": block, "what": "[CHAMP] %s ajoute (copie du standard, Gel=1)" % nom})
    ops.sort(key=lambda o: -(o.get("line") or o["line_range"][0]))   # de bas en haut
    return {"spe": spe_path, "std_dir": std_dir, "fields": fields, "convert": list(convert or []), "pack": pack,
            "ops": ops, "notes": notes}


def find_patch_file():
    """patch_file.py embarque a cote de ce script (regle d'autonomie : jamais celui d'un autre skill)."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patch_file.py")
    return p if os.path.isfile(p) else None


def apply_plan(plan, work_dir, patch_file):
    os.makedirs(work_dir, exist_ok=True)
    results = []
    for k, o in enumerate(plan["ops"]):
        cf = os.path.join(work_dir, "op%02d_content.txt" % k)
        with open(cf, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(o["content"]))
        cmd = [sys.executable, "-I", patch_file, "--path", plan["spe"], "--op", o["op"], "--content-file", cf, "--force-structured"]
        if o["op"] == "replace":
            ef = os.path.join(work_dir, "op%02d_expect.txt" % k)
            with open(ef, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("\n".join(o["expect"]))
            a, b = o["line_range"]
            cmd += ["--line-range", "%d:%d" % (a, b), "--expect-content-file", ef]
        else:
            cmd += ["--line", str(o["line"]), "--position", "before"]
        p = subprocess.run(cmd, capture_output=True, text=True)
        ok = p.returncode == 0
        results.append({"what": o["what"], "ok": ok, "detail": (p.stdout if ok else (p.stderr or p.stdout)).strip()[:300]})
        if not ok:
            break
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description="Alignement complet d'un dictionnaire specifique ([CHAMPL], champs manquants, Versionbase)")
    ap.add_argument("--spe", required=True, help="COPIE du dictionnaire specifique (variante), jamais le dossier FHSQL")
    ap.add_argument("--std-to-dir", required=True, help="dossier des dictionnaires standard de la version finale")
    ap.add_argument("--fields", default="", help="champs alignes, ex. GrRef,AdrTb")
    ap.add_argument("--convert", default="", help="champs devenus sous-champs d'un compose a remplacer dans les tables, ex. blno,cdno,fano")
    ap.add_argument("--pack", required=True, help="valeur de Versionbase (pack final, ex. 223)")
    ap.add_argument("--user", default="ROOT", help="login DIVA des lignes Version= (20 car. max)")
    ap.add_argument("--work-dir", default=None, help="dossier des fichiers de contenu (defaut : <dossier du spe>\\align_work)")
    ap.add_argument("--patch-file", default=None, help="autre patch_file.py (defaut : la copie embarquee dans scripts/)")
    ap.add_argument("--apply", action="store_true"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    fields = [f.strip() for f in a.fields.split(",") if f.strip()]
    convert = [f.strip() for f in a.convert.split(",") if f.strip()]
    if not fields and not convert:
        ap.error("--fields ou --convert attendu")
    try:
        plan = build_plan(os.path.abspath(a.spe), a.std_to_dir, fields, a.pack, a.user, convert=convert)
    except (RuntimeError, OSError) as e:
        print("ERREUR :", e, file=sys.stderr); return 2
    if a.json and not a.apply:
        print(json.dumps(plan, ensure_ascii=False, indent=2)); return 1 if plan["ops"] else 0
    print("plan pour %s (%d operation(s), de bas en haut) :" % (plan["spe"], len(plan["ops"])))
    for o in plan["ops"]:
        where = "lignes %d-%d" % o["line_range"] if o["op"] == "replace" else "avant la ligne %d" % o["line"]
        print("  - %-8s %-20s %s" % (o["op"], where, o["what"]))
        for c in o["content"]:
            print("        " + c)
    for nte in plan["notes"]:
        print("  NOTE : " + nte)
    if not plan["ops"]:
        return 0
    if not a.apply:
        print("(--apply pour executer via patch_file.py, puis xwin_fusiondico.py et validate_dhsd.py)"); return 1
    pf = a.patch_file or find_patch_file()
    if not pf:
        print("ERREUR : patch_file.py introuvable a cote du script (copie embarquee manquante)", file=sys.stderr); return 2
    work = a.work_dir or os.path.join(os.path.dirname(plan["spe"]), "align_work")
    res = apply_plan(plan, work, pf)
    for r in res:
        print("%s %s" % ("OK " if r["ok"] else "KO ", r["what"]))
        if not r["ok"]:
            print("    " + r["detail"])
    return 0 if all(r["ok"] for r in res) and len(res) == len(plan["ops"]) else 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
