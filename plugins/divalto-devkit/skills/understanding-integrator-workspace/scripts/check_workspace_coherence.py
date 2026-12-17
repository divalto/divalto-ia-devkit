#!/usr/bin/env python3
"""
Audit de coherence d'un workspace integrateur Divalto.

Combine R-1, R-2, R-3/R-4/R-5, R-13 et R-15 du skill understanding-integrator-workspace
pour produire un rapport d'audit complet :
- Resolution physique de chaque ligne du fichier implicite (existence, lisibilite)
- Lecture des [profil] de tous les `.dhpt` de surcharge du workspace
- Tables des chemins et des serveurs : les deux `.cfg`, ou fconfig seul s'ils sont absents
- Lignes d'implicite a variable `%NOM%` : une erreur par variable, jamais substituee
- Cross-check coherence implicite <-> profil (paths references vs paths declares), pour les
  seuls profils qui declarent l'implicite audite ; les autres font un constat unique
- Cross-check coherence inter-`.dhpt` (cheminbases, versioncible, repobjet*, repbrowse*)
- cheminbases confronte a l'implicite ; correctif plus recent PRESUME pour cheminbases et repobjet
- Contrat de session : `contrat.connexions` (une connexion par porte, avec son usage)
- Findings classes par severite (error / warning / info)

Usage:
    py check_workspace_coherence.py --workspace <chemin_workspace> --implicit <chemin_implicite> --confirmed-by-user

Le flag `--confirmed-by-user` est OBLIGATOIRE pour que le script execute son audit.
Il materialise la confirmation R-1/P-B : le collaborateur doit avoir explicitement
valide le fichier implicite avant que l'audit puisse tourner. Sans le flag : warning
sur stderr et exit code 3.

Output JSON: rapport structure (voir exemple dans la doc du skill).

Exit codes :
    0 = audit OK (0 error)
    1 = audit avec findings (warnings ou errors) -- a presenter au collaborateur
    2 = erreur d'execution (workspace ou implicite introuvable)
    3 = --confirmed-by-user absent (R-1/P-B viole)
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _resolver import (  # noqa: E402
    BLANCS,
    compute_effective_databases,
    discover_diva_root,
    est_chemin_reseau,
    parse_bconnect_from_fhsql,
    parse_connexions_xml,
    parse_implicit_xml_companion,
    read_odbc_dsn,
    resolve_harmony_path,
    resolve_sql_url,
    tables_harmony,
    VARIABLE_IMPLICITE as _VARIABLE,
)


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def parse_dhpt_profiles(dhpt_path: Path) -> dict:
    """Parse un `.dhpt` et extrait son header + tous ses [profil].

    Retourne :
        {
          "path": str,
          "header": "xwin-projet" | "xwin-s-projet" | str,
          "name": str | None,
          "cheminbases": str | None,
          "filtres": str | None,
          "profiles": [
              {"nom": str, "repobjet": str|None, "repbrowse": str|None,
               "repobjetsurcharge": str|None, "repbrowsesurcharge": str|None,
               "implicites": str|None, "versioncible": str|None}
          ]
        }
    """
    try:
        text = dhpt_path.read_text(encoding="iso-8859-1", errors="replace")
    except OSError as e:
        return {"path": str(dhpt_path), "error": f"lecture impossible : {e}"}

    lines = _lignes(text)

    # Header = premiere ligne non vide
    header = ""
    for line in lines:
        s = line.strip()
        if s:
            header = s
            break

    # Champs au niveau [general]
    name = None
    cheminbases = None
    filtres = None
    for line in lines:
        s = line.strip()
        if s.startswith("nom=") and name is None:
            m = re.match(r'^nom=(?:"([^"]*)"|([^\s]+))', s)
            if m:
                name = m.group(1) or m.group(2)
        if s.startswith("cheminbases=") and cheminbases is None:
            m = re.match(r'^cheminbases=(?:"([^"]*)"|([^\s]+))', s)
            if m:
                cheminbases = m.group(1) or m.group(2)
        if s.startswith("filtres=") and filtres is None:
            m = re.match(r'^filtres=(?:"([^"]*)"|([^\s]+))', s)
            if m:
                filtres = m.group(1) or m.group(2)

    # Extraction des [profil] (un .dhpt peut en contenir plusieurs)
    profiles = []
    in_profil = False
    current = None
    for line in lines:
        s = line.strip()
        if s == "[profil]":
            if current is not None:
                profiles.append(current)
            current = {
                "nom": None,
                "repobjet": None,
                "repbrowse": None,
                "repobjetsurcharge": None,
                "repbrowsesurcharge": None,
                "implicites": None,
                "versioncible": None,
            }
            in_profil = True
            continue
        if s.startswith("["):
            # Nouvelle section quelconque -> sort du profil
            if current is not None:
                profiles.append(current)
                current = None
            in_profil = False
            continue
        if not in_profil or current is None:
            continue
        # Champs du profil
        for field in ("nom", "repobjet", "repbrowse", "repobjetsurcharge",
                      "repbrowsesurcharge", "implicites", "versioncible"):
            if s.startswith(field + "="):
                m = re.match(rf'^{field}=(?:"([^"]*)"|([^\s]+))', s)
                if m:
                    current[field] = m.group(1) or m.group(2)
                break

    if current is not None:
        profiles.append(current)

    return {
        "path": str(dhpt_path),
        "header": header,
        "name": name,
        "cheminbases": cheminbases,
        "filtres": filtres,
        "profiles": profiles,
    }


def _nom_implicite(valeur):
    """Nom de fichier, en minuscules, d'une valeur `implicites=` (mesure : 27 valeurs reelles, toutes
    des noms nus) ; None si la cle est absente ou vide. Deux homonymes dans deux repertoires
    passent pour le meme : limite connue."""
    if not valeur or not valeur.strip():
        return None
    return re.split(r"[\\/]", valeur.strip())[-1].lower()


def add_finding(findings: list, severity: str, rule: str, message: str, **extra):
    findings.append({"severity": severity, "rule": rule, "message": message, **extra})


def _lire_porte_ado(findings, implicit_path, diva_root, rapport, signaler_absence=True):
    """R-11 : compagnon implicite.xml + connexions.xml -> la connexion ADO.NET (ou None).

    Une seule lecture pour les deux branches de l'audit : la copie de repli (porte Harmony
    absente) perdait les constats R-11."""
    xml_companion = parse_implicit_xml_companion(implicit_path)
    rapport["implicit_xml"] = xml_companion
    if "error" in xml_companion or not xml_companion.get("mappings"):
        if signaler_absence:
            add_finding(findings, "warning", "R-11",
                        f"Compagnon implicite.xml absent ou vide : "
                        f"{xml_companion.get('error', 'unknown')}. Porte ADO.NET non resolue.",
                        implicit=str(implicit_path))
        return None
    # Prendre la 1ere connexion mappee (typiquement "Default")
    first_alias = next(iter(xml_companion["mappings"].keys()))
    connexion_logique = xml_companion["mappings"][first_alias]
    rapport["alias_used"] = first_alias
    rapport["connexion_logique"] = connexion_logique
    if not diva_root:
        return None
    ado = parse_connexions_xml(Path(diva_root) / "sys" / "connexions.xml",
                               target_connexion=connexion_logique)
    rapport["ado_net"] = ado
    if "error" in ado:
        add_finding(findings, "warning", "R-11",
                    f"connexions.xml non parsable : {ado['error']}",
                    connexion=connexion_logique)
    elif not ado.get("connexion"):
        add_finding(findings, "warning", "R-11",
                    f"Connexion logique '{connexion_logique}' non trouvee dans "
                    f"connexions.xml. Mapping invalide ?",
                    connexion=connexion_logique)
    return ado


def _segments(val):
    """Segments d'un chemin, sans `.` ni `..` : `/../../../sources/v2026_x` -> [sources, v2026_x]."""
    return [s for s in re.split(r"[\\/]+", val or "") if s and s not in (".", "..")]


def _numero_final(nom):
    m = re.search(r"(\d+)\D*$", nom)
    return int(m.group(1)) if m else None


def plus_recents_presumes(nom, candidats):
    """Les noms qui POURRAIENT designer un correctif plus recent que `nom`.

    Aucune regle de nommage : le partenaire nomme ses repertoires comme il veut.
    Deux indices seulement, et ce n'est qu'une presomption :
      * le nom PROLONGE `nom` (`..._sp222c` -> `..._sp222c_hf1`) ;
      * meme debut jusqu'au dernier `_`, numero final plus eleve (`..._hf1` -> `..._hf2`).
    """
    n = nom.lower()
    vus, res = set(), []
    for c in candidats:
        cl = c.lower()
        if cl == n or cl in vus:
            continue
        a, b = _numero_final(n), _numero_final(cl)
        meme_debut = "_" in n and "_" in cl and n.rsplit("_", 1)[0] == cl.rsplit("_", 1)[0]
        if cl.startswith(n) or (meme_debut and a is not None and b is not None and b > a):
            vus.add(cl)
            res.append(c)
    return res


def _voisins(dossier):
    """{nom: date} des dossiers qui partagent le parent de `dossier` (date de modification)."""
    if dossier is None or not dossier.parent.is_dir():
        return {}
    voisins = {}
    try:
        for p in dossier.parent.iterdir():
            if p.is_dir():
                voisins[p.name] = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
    except OSError:
        return {}
    return voisins


def _resoudre_cheminbases(dhpt_path, cb, cfg_aliases, fconfig_dhfd, diva_root):
    """`cheminbases` est relatif au `.dhpt` (`/../../../sources/...`) ; sinon c'est un chemin Harmony."""
    if ".." in re.split(r"[\\/]+", cb or ""):
        return Path(os.path.normpath(str(dhpt_path.parent / cb.lstrip("/\\"))))
    res = resolve_harmony_path(cb, cfg_aliases, fconfig_dhfd, diva_root)
    return Path(res["resolved"]) if "resolved" in res else None


def _presumer_correctif(findings, champ, valeur, pack, declares, dossier, nom_dhpt, deja):
    """Un repertoire standard du projet doit pointer le correctif (hot fix, service pack) le plus
    recent, sinon le projet est mal configure. Le nom ne le prouve
    pas : on PRESENTE les repertoires qui prolongent le nom du pack, vus dans l'implicite ou a
    cote sur le disque, avec leur date -- le collaborateur confirme. Un avertissement, jamais
    une erreur sur le seul nom."""
    cle = (champ, (valeur or "").lower())
    if cle in deja:
        if nom_dhpt not in deja[cle]["dhpts"]:
            deja[cle]["dhpts"].append(nom_dhpt)
        return
    candidats = {}
    for c in declares:
        candidats.setdefault(c, "implicite")
    voisins = _voisins(dossier)
    for c in voisins:
        candidats.setdefault(c, "disque")
    plus = plus_recents_presumes(pack, list(candidats))
    if not plus:
        return
    liste = [{"nom": c, "vu_dans": candidats[c], "date": voisins.get(c)} for c in plus]
    decrits = ", ".join(f"{x['nom']} ({x['vu_dans']}" + (f", {x['date']})" if x["date"] else ")")
                        for x in liste)
    constat = {
        "severity": "warning",
        "rule": "correctif-plus-recent-presume",
        "message": (
            f"{champ}='{valeur}' pointe '{pack}' ; ces repertoires prolongent ce nom et "
            f"pourraient etre un correctif plus recent : {decrits}. Le nom ne prouve rien (le "
            f"partenaire nomme ses repertoires comme il veut) : a confirmer avec le "
            f"collaborateur. S'il confirme, le projet est mal configure."
        ),
        "champ": champ,
        "valeur": valeur,
        "candidats": liste,
        "dhpts": [nom_dhpt],
    }
    findings.append(constat)
    deja[cle] = constat


def main():
    parser = argparse.ArgumentParser(
        description="Audit de coherence d'un workspace integrateur Divalto.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--workspace", required=True, help="Chemin racine du workspace")
    parser.add_argument(
        "--implicit",
        required=True,
        help="Chemin du fichier implicite, deja confirme par le collaborateur",
    )
    parser.add_argument(
        "--confirmed-by-user",
        action="store_true",
        help=(
            "OBLIGATOIRE : confirme que le collaborateur a explicitement valide le "
            "fichier implicite passe en --implicit. Sans ce flag, le script "
            "refuse de demarrer (exit 3)."
        ),
    )
    args = parser.parse_args()

    # Garde-fou R-1/P-B : refuser l'audit sans confirmation explicite du fichier implicite
    if not args.confirmed_by_user:
        print(
            f"WARNING: Selection du fichier implicite '{args.implicit}' non confirmee "
            f"par le collaborateur. Le skill understanding-integrator-workspace "
            f"exige que le fichier implicite soit confirme par le collaborateur avant "
            f"tout audit. Relancer avec --confirmed-by-user apres validation explicite.",
            file=sys.stderr,
        )
        sys.exit(3)

    workspace = Path(args.workspace)
    if not workspace.is_dir():
        print(f"ERROR: workspace introuvable : {workspace}", file=sys.stderr)
        sys.exit(2)

    implicit_path = Path(args.implicit)
    if not implicit_path.is_file():
        print(f"ERROR: fichier implicite introuvable : {implicit_path}", file=sys.stderr)
        sys.exit(2)

    findings = []

    # R-5 : DIVA_ROOT + fconfig
    diva_info = discover_diva_root()
    if "error" in diva_info:
        add_finding(findings, "error", "R-5",
                    f"Impossible de decouvrir DIVA_ROOT via le registre : {diva_info['error']}")
        # On poursuit quand meme avec resolution degradee
        diva_root = None
        fconfig_dhfd = None
    else:
        diva_root = diva_info["diva_root"]
        fconfig_dhfd = Path(diva_info["fconfig_dhfd"]) if diva_info.get("fconfig_dhfd") else None

    # R-3 / R-7, ou R-4 / R-8 : les deux `.cfg`, OU fconfig seul -- jamais un repli alias par
    # alias (doc Harmony, `tables_harmony`). `fconfig_lu` n'est renseigne qu'en mode fconfig.
    cfg_aliases, server_cfg, fconfig_lu, mode_tables = {}, {}, None, None
    table_chemins = table_serveurs = "aucune"  # R-5 en echec : rien n'est lu
    if diva_root:
        tables = tables_harmony(diva_root, fconfig_dhfd)
        cfg_aliases, server_cfg = tables["cfg_aliases"], tables["server_cfg"]
        fconfig_lu, mode_tables = tables["fconfig_dhfd"], tables["mode"]
        table_chemins, table_serveurs = tables["table_chemins"], tables["table_serveurs"]
        for sev, regle, msg in tables["constats"]:
            add_finding(findings, sev, regle, msg)

    # R-2 : parse implicit
    try:
        text = implicit_path.read_text(encoding="iso-8859-1")
    except UnicodeDecodeError:
        text = implicit_path.read_text(encoding="utf-8")

    implicit_lines = []
    lignes_par_variable = {}  # variable -> [numeros de ligne] : un constat par variable
    for i, raw in enumerate(_lignes(text), start=1):
        stripped = raw.strip(BLANCS)  # strip() nu retirait aussi un 0x85 ou un 0xA0 final
        if not stripped or stripped.startswith(";"):
            continue
        entry = {"line": i, "raw": stripped, "type": None, "resolved": None, "exists": None}

        variables = _VARIABLE.findall(stripped)
        if variables:
            # Ni resolue ni substituee, meme si la variable existe dans l'environnement de
            # l'audit : Harmony ne la remplace pas.
            entry["type"] = "variable"
            entry["variables"] = variables
            for v in variables:
                lignes_par_variable.setdefault(v, []).append(i)
        elif est_chemin_reseau(stripped):
            # `//<serveur>/<a>/<b>` : un dossier sur un serveur (Xlan), resolu par le serveur
            # Harmony et non par ce poste. Le lire comme une base SQL produisait une base
            # `Divalto/ERP/Objets` et un avertissement R-7/R-8 a tort.
            entry["type"] = "network_path"
            entry["host"] = stripped[2:].split("/", 1)[0]
            add_finding(findings, "info", "R-6",
                        f"Ligne {i} : chemin reseau du serveur '{entry['host']}' -- resolu par le "
                        f"serveur Harmony, non verifie depuis ce poste.",
                        raw=stripped)
        elif stripped.startswith("//"):
            entry["type"] = "sql_url"
            res = resolve_sql_url(stripped, server_cfg, fconfig_lu, diva_root, table=table_serveurs)
            if "resolved" in res:
                entry["resolved"] = res["resolved"]
                entry["source"] = res["source"]
                entry["host"] = res.get("host")
                entry["db"] = res.get("db")
                entry["sqlpath_raw"] = res.get("sqlpath_raw")
            else:
                entry["host"] = res.get("host")
                entry["db"] = res.get("db")
                add_finding(findings, "warning", "R-7/R-8",
                            f"Ligne {i} : URL SQL non resolue -- {res.get('error')}",
                            sql_url=stripped)
        elif re.match(r"^[A-Za-z]:[\\/]", stripped):
            entry["type"] = "windows_path"
            entry["resolved"] = stripped
        elif stripped.startswith("/"):
            entry["type"] = "harmony_path"
            res = resolve_harmony_path(stripped, cfg_aliases, fconfig_lu, diva_root, table=table_chemins)
            if "resolved" in res:
                entry["resolved"] = res["resolved"]
                entry["source"] = res["source"]
            else:
                add_finding(findings, "warning", "R-3/R-4",
                            f"Ligne {i} : alias non resolu -- {res.get('error')}",
                            harmony=stripped)
        else:
            entry["type"] = "unknown"
            add_finding(findings, "error", "R-6",
                        f"Ligne {i} : type non reconnu -- ne matche aucune grammaire valide",
                        raw=stripped)

        # Verification d'existence physique
        if entry["resolved"]:
            p = Path(entry["resolved"])
            entry["exists"] = p.exists()
            if p.exists() and p.is_dir():
                try:
                    entry["entry_count"] = sum(1 for _ in p.iterdir())
                except OSError:
                    entry["entry_count"] = None
                # Pour les URL SQL, verifier la presence de fhsql.dhfi + .dhfd (R-9 prerequis)
                if entry["type"] == "sql_url":
                    fhsql_dhfi = p / "fhsql.dhfi"
                    fhsql_dhfd = p / "fhsql.dhfd"
                    entry["fhsql_dhfi_present"] = fhsql_dhfi.is_file()
                    entry["fhsql_dhfd_present"] = fhsql_dhfd.is_file()
                    if not fhsql_dhfi.is_file() or not fhsql_dhfd.is_file():
                        add_finding(findings, "warning", "R-9",
                                    f"Ligne {i} : chemin SQL '{entry['resolved']}' resolu mais "
                                    f"fhsql.dhfi/.dhfd manquant -- R-9 (extraction DSN ODBC) "
                                    f"impossible.",
                                    sql_url=stripped, resolved=entry["resolved"])
            if not p.exists():
                rule = "R-7/R-8" if entry["type"] == "sql_url" else "R-2"
                key = "sql_url" if entry["type"] == "sql_url" else "harmony"
                add_finding(findings, "warning", rule,
                            f"Ligne {i} : chemin resolu n'existe pas sur disque",
                            **{key: stripped, "resolved": entry["resolved"]})

        implicit_lines.append(entry)

    for var, nums in lignes_par_variable.items():
        add_finding(findings, "error", "implicite-variable",
                    f"Variable %{var}% sur {len(nums)} ligne(s) de l'implicite "
                    f"({', '.join('l.%d' % n for n in nums)}) : aucun mecanisme standard ne "
                    f"remplace une variable dans un implicite. C'est un implicite gabarit, pas "
                    f"un implicite utilisable ; ces lignes ne sont pas resolues.",
                    variable=var, lignes=nums)

    # R-15 : trouver les .dhpt et lire leurs profils
    dhpt_files = sorted(workspace.rglob("*.dhpt"))
    dhpts_parsed = []
    for dhpt in dhpt_files:
        info = parse_dhpt_profiles(dhpt)
        dhpts_parsed.append(info)

    # Cross-checks inter-`.dhpt`
    surcharge_dhpts = [d for d in dhpts_parsed if d.get("header", "").startswith("xwin-s-projet")]

    # Coherence en-tete vs nom (suffixe u)
    for d in dhpts_parsed:
        if "error" in d:
            continue
        path_name = Path(d["path"]).stem  # nom sans extension
        ends_with_u = path_name.endswith("u")
        header = d.get("header", "")
        is_surcharge_header = header.startswith("xwin-s-projet")
        # L'EN-TETE est autoritaire, le suffixe `u` n'est qu'une convention de
        # nommage -- donc un INDICE FAIBLE. Un nom finissant par la lettre `u` pour
        # des raisons lexicales suffit a declencher ce constat : mesure sur un
        # workspace reel, `addon zz ieu.dhpt` (ie-u) porte l'en-tete
        # `xwin-projet` PARFAITEMENT correct. C'etait auparavant une `error` qui
        # conseillait de passer l'en-tete en `xwin-s-projet 2.0` -- suivre ce conseil
        # transformait un projet standard en surcharge declaree.
        if ends_with_u and not is_surcharge_header:
            add_finding(findings, "warning", "convention-naming",
                        f".dhpt '{path_name}.dhpt' : le nom finit par 'u' (convention de "
                        f"surcharge) alors que l'en-tete '{header}' annonce un projet "
                        f"standard. L'en-tete fait foi : si le projet est bien standard, "
                        f"il n'y a rien a corriger (un nom peut finir par 'u' sans etre "
                        f"une surcharge). Ne modifier l'en-tete que s'il est faux.",
                        dhpt=d["path"])

    # Un profil ne se confronte qu'a l'implicite QU'IL declare (`implicites=`, compare sur le nom
    # de fichier, casse ignoree) -- la doc Harmony attache les chemins implicites au profil ; un
    # profil sans `implicites=` reste confronte. Confronter tous les profils a un implicite
    # substitue levait un avertissement par couple (profil, champ), qui noyaient les vraies
    # erreurs (#972). Vaut pour tout ce qui se confronte a l'implicite :
    # chemins du profil, `repobjet`, et `cheminbases` d'un .dhpt dont AUCUN profil ne declare
    # l'implicite audite. Les non evalues font UN constat (#1019), plus bas.
    nom_audite = implicit_path.name.lower()
    declares = {}  # nom declare (minuscule) -> nom tel qu'ecrit, sur tous les .dhpt
    for d in dhpts_parsed:
        for p in d.get("profiles", []):
            n = _nom_implicite(p.get("implicites"))
            if n:
                declares.setdefault(n, p["implicites"].strip())

    def evalue(p):
        n = _nom_implicite(p.get("implicites"))
        return n is None or n == nom_audite

    dhpts_non_evalues = [Path(d["path"]).name for d in surcharge_dhpts
                         if d.get("profiles") and not any(evalue(p) for p in d["profiles"])]

    # cheminbases (sources standard de la surcharge) : (a) confronte a l'implicite, (b) coherent
    # entre .dhpt d'une meme famille. Famille = premier segment hors `..` (`sources`, `addons`...),
    # pack = segment suivant. Un AddOn a sa famille et sa cadence : il n'est pas compare au
    # standard. La casse ne compte pas : les chemins Harmony y sont insensibles (#886).
    deja_signales = {}  # (champ, valeur) -> constat deja emis : un par valeur, pas un par .dhpt
    impl_par_famille = {}  # famille (minuscule) -> [pack, ...] dans l'ordre de l'implicite
    for e in implicit_lines:
        if e["type"] == "harmony_path":
            sg = _segments(e["raw"])
            if len(sg) >= 2:
                impl_par_famille.setdefault(sg[0].lower(), []).append(sg[1])

    packs_par_famille = {}  # famille -> {pack minuscule -> [dhpt]}
    for d in surcharge_dhpts:
        cb = d.get("cheminbases")
        sg = _segments(cb)
        if len(sg) < 2:
            continue
        fam, pack = sg[0].lower(), sg[1]
        nom_dhpt = Path(d["path"]).name
        packs_par_famille.setdefault(fam, {}).setdefault(pack.lower(), []).append(nom_dhpt)
        if nom_dhpt in dhpts_non_evalues:
            continue  # coherence inter-.dhpt gardee ci-dessus ; pas de confrontation a l'implicite
        packs_impl = impl_par_famille.get(fam, [])
        cle_cb = ("cheminbases-implicite", (cb or "").lower())
        if cle_cb in deja_signales:
            # Un constat par valeur, comme la presomption : sept .dhpt sur le meme pack
            # donnaient sept erreurs identiques.
            if nom_dhpt not in deja_signales[cle_cb]["dhpts"]:
                deja_signales[cle_cb]["dhpts"].append(nom_dhpt)
        elif not packs_impl:
            add_finding(findings, "warning", "cheminbases-implicite",
                        f"cheminbases='{cb}' -- aucune ligne /{sg[0]}/ dans l'implicite, "
                        f"confrontation impossible (.dhpt concernes : `dhpts`).",
                        cheminbases=cb, dhpts=[nom_dhpt])
            deja_signales[cle_cb] = findings[-1]
        elif pack.lower() not in {p.lower() for p in packs_impl}:
            add_finding(findings, "error", "cheminbases-implicite",
                        f"cheminbases='{cb}' pointe le pack '{pack}' alors que l'implicite "
                        f"declare {packs_impl} pour /{sg[0]}/. Le projet doit etre coherent avec "
                        f"l'implicite : la surcharge se construit sur une autre base que celle "
                        f"du search path, sans erreur de compilation (.dhpt concernes : `dhpts`).",
                        cheminbases=cb, dhpts=[nom_dhpt])
            deja_signales[cle_cb] = findings[-1]
        _presumer_correctif(findings, "cheminbases", cb, pack, packs_impl,
                            _resoudre_cheminbases(Path(d["path"]), cb, cfg_aliases,
                                                  fconfig_lu, diva_root),
                            nom_dhpt, deja_signales)

    for fam, packs in packs_par_famille.items():
        if len(packs) > 1:
            add_finding(findings, "warning", "coherence-cheminbases",
                        f"{len(packs)} packs distincts dans cheminbases pour /{fam}/ entre les "
                        f".dhpt de surcharge : {packs}",
                        values=sorted(packs))

    # Repertoire des objets standard du profil : meme regle que cheminbases -- il doit pointer
    # le correctif le plus recent. xwin le repete en tete de l'implicite a l'ouverture du projet.
    for d in surcharge_dhpts:
        for p in d.get("profiles", []):
            val = p.get("repobjet")
            sg = _segments(val)
            if len(sg) < 2 or not evalue(p):
                continue
            res = resolve_harmony_path(val, cfg_aliases, fconfig_lu, diva_root)
            _presumer_correctif(findings, "repobjet", val, sg[1],
                                impl_par_famille.get(sg[0].lower(), []),
                                Path(res["resolved"]) if "resolved" in res else None,
                                Path(d["path"]).name, deja_signales)

    # versioncible coherent entre profils homonymes
    versioncibles_by_profile = {}  # profile_name -> set(versioncible)
    for d in surcharge_dhpts:
        for p in d.get("profiles", []):
            if p.get("nom") and p.get("versioncible"):
                versioncibles_by_profile.setdefault(p["nom"], set()).add(p["versioncible"])
    for prof_name, versions in versioncibles_by_profile.items():
        if len(versions) > 1:
            add_finding(findings, "error", "coherence-versioncible",
                        f"Profil '{prof_name}' a des versioncible divergents entre .dhpt : "
                        f"{sorted(versions)}. Probable typo de configuration.")

    # Coherence implicite <-> profils : chaque path du profil doit etre dans l'implicite, pour
    # les seuls profils qui declarent l'implicite audite (voir `evalue` plus haut).
    non_evalues = []
    implicit_harmony_lines = {e["raw"].rstrip("/") for e in implicit_lines
                              if e["type"] == "harmony_path"}
    for d in surcharge_dhpts:
        for p in d.get("profiles", []):
            if not evalue(p):
                non_evalues.append({"dhpt": Path(d["path"]).name, "profil": p.get("nom"),
                                    "implicites": p.get("implicites")})
                continue
            for field in ("repobjet", "repobjetsurcharge", "repbrowse", "repbrowsesurcharge"):
                val = p.get(field)
                if not val:
                    continue
                # Normalise : strip slash final + comparer en lowercase
                val_norm = val.rstrip("/").lower()
                # Vrai match : la valeur du profil DOIT etre une ligne de l'implicite OU un sous-segment
                match_found = any(
                    val_norm == h.lower() or val_norm.startswith(h.lower() + "/")
                    for h in implicit_harmony_lines
                )
                if not match_found:
                    add_finding(findings, "warning", "coherence-profil-implicite",
                                f".dhpt '{Path(d['path']).name}' profil '{p.get('nom')}' "
                                f"{field}='{val}' n'a aucune correspondance dans l'implicite. "
                                f"Configuration suspecte.",
                                dhpt=d["path"])

    parties = []
    if declares and nom_audite not in declares:
        parties.append(f"Aucun profil des .dhpt ne declare l'implicite audite "
                       f"('{implicit_path.name}') ; ils declarent : {sorted(declares.values())}.")
    if non_evalues:
        autres = sorted({x["implicites"] for x in non_evalues})
        parties.append(f"{len(non_evalues)} profil(s) de surcharge "
                       f"({len({x['dhpt'] for x in non_evalues})} .dhpt) declarent un autre "
                       f"implicite ({autres}) : leur coherence avec l'implicite n'est pas evaluee "
                       f"-- chemins du profil, `repobjet`, et `cheminbases` des .dhpt dont aucun "
                       f"profil ne declare l'implicite audite (detail : `profils`, "
                       f"`dhpts_non_evalues`). Pour l'evaluer, relancer l'audit avec l'implicite "
                       f"qu'ils declarent.")
    if parties:
        add_finding(findings, "warning", "coherence-profil-implicite-non-evaluee", " ".join(parties),
                    implicite_audite=implicit_path.name,
                    implicites_declares=sorted(declares.values()), profils=non_evalues,
                    dhpts_non_evalues=dhpts_non_evalues)

    # Cross-check inter-portes Harmony vs ADO.NET (R-9, R-10, R-11)
    # Sur la 1ere ligne sql_url resolue et accessible, on tente la chaine R-9..R-11
    cross_portes_report = {
        "skipped": True,
        "reason": "Aucune ligne sql_url resolue + accessible + fhsql present",
    }
    for entry in implicit_lines:
        if entry["type"] != "sql_url":
            continue
        if not entry.get("resolved") or not entry.get("exists"):
            continue
        if not entry.get("fhsql_dhfd_present"):
            continue

        sql_path = Path(entry["resolved"])
        cross_portes_report = {"sql_path": str(sql_path), "skipped": False}

        # R-9 : parse BCONNECT dans fhsql.dhfd
        bconnect = parse_bconnect_from_fhsql(sql_path / "fhsql.dhfd")
        cross_portes_report["bconnect"] = bconnect
        if "error" in bconnect:
            add_finding(findings, "warning", "R-9",
                        f"BCONNECT non extrait depuis fhsql.dhfd : {bconnect['error']}",
                        sql_path=str(sql_path))

        # R-10 : registre ODBC du DSN trouve
        odbc = None
        if bconnect.get("dsn"):
            odbc = read_odbc_dsn(bconnect["dsn"])
            cross_portes_report["odbc"] = odbc
            if "error" in odbc:
                add_finding(findings, "warning", "R-10",
                            f"DSN '{bconnect['dsn']}' non lu dans le registre : {odbc['error']}",
                            dsn=bconnect["dsn"])

        # R-11 : compagnon implicite.xml + connexions.xml
        ado_net_connexion = _lire_porte_ado(findings, implicit_path, diva_root, cross_portes_report)

        # Synthese cross-portes : applique override BCONNECT + produit findings
        synthesis = compute_effective_databases(
            bconnect if "error" not in bconnect else None,
            odbc if odbc and "error" not in odbc else None,
            ado_net_connexion if ado_net_connexion and "error" not in ado_net_connexion else None,
        )
        cross_portes_report["synthesis"] = synthesis
        # Ajouter les findings de la synthese
        for f in synthesis.get("findings", []):
            findings.append(f)

        # On ne traite que la 1ere ligne sql_url eligible
        break

    # R-11 est independante de R-7..R-10 (sql-resolution.md) : porte Harmony absente ou
    # cassee, la porte ADO.NET -- celle des RecordSql, qui porte l'instance -- est lue quand
    # meme (#1007). Avant, sans fhsql.dhfd, elle n'etait jamais lue.
    if cross_portes_report.get("skipped"):
        # Memes constats R-11 que la branche principale, sauf « compagnon absent » : sans porte
        # Harmony, il n'etait pas signale avant, et ne l'est toujours pas.
        ado_net_connexion = _lire_porte_ado(findings, implicit_path, diva_root, cross_portes_report,
                                            signaler_absence=False)
        if ado_net_connexion and "error" not in ado_net_connexion:
            cross_portes_report["reason"] = (
                "Porte Harmony non lue (aucune ligne sql_url resolue + accessible + fhsql present) ; "
                "la porte ADO.NET est lue seule.")
            synthesis = compute_effective_databases(None, None, ado_net_connexion)
            cross_portes_report["synthesis"] = synthesis
            findings.extend(synthesis.get("findings", []))

    # Contrat de session (reference/contrat-session.md) : ce que les autres skills lisent pour
    # se connecter -- une connexion par porte, chacune avec son usage.
    contrat = {"connexions": (cross_portes_report.get("synthesis") or {}).get("connexions")}

    # Sortie
    summary = {
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "infos": sum(1 for f in findings if f["severity"] == "info"),
    }

    output = {
        "workspace": str(workspace),
        "implicit_file": str(implicit_path),
        "diva_root": diva_root,
        "fconfig_dhfd": str(fconfig_dhfd) if fconfig_dhfd else None,
        "tables_harmony": mode_tables,
        "implicit_lines": implicit_lines,
        "dhpts": dhpts_parsed,
        "cross_portes": cross_portes_report,
        "contrat": contrat,
        "summary": summary,
        "findings": findings,
    }

    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")

    sys.exit(0 if (summary["errors"] + summary["warnings"]) == 0 else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
