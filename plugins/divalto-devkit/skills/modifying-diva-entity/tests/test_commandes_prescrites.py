#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les commandes que ce skill PRESCRIT s'executent -- on les lance, on ne les relit pas.

Les trois commandes d'ecriture du workflow (`SKILL.md`, etape 3), la table des actions,
l'usage du script et trois scenarios d'evaluation passaient `--backup` : une option qui
n'existe pas. argparse la refusait (exit 2, « unrecognized arguments »), et la table des
codes de sortie envoyait alors le partenaire chercher un fichier manquant (« 2 = ressource
introuvable »). La sauvegarde `.bak` est l'etat PAR DEFAUT ; seule `--no-backup` existe.

Ce que ces cas gardent :

- **Toute option prescrite existe** (cas 1) -- dans les blocs de commande de `SKILL.md`, sa
  table des actions, l'usage du script et les evaluations. Les options acceptees se lisent
  dans l'aide REELLE du script (`--help`), pas dans une liste recopiee ici.
- **Chaque commande du workflow s'execute** (cas 2) : les blocs de `SKILL.md` sont lances,
  placeholders remplaces, sur un dictionnaire de test (en `--dry-run` pour les commandes
  d'ecriture). C'est l'USAGE qui est verifie, pas la mention.
- **Le code 2 dit aussi l'erreur d'usage** (cas 3) : mesure d'abord (une option inconnue
  sort bien en 2), puis confrontee a la ligne des codes de sortie de `SKILL.md`.

Lancer :
    py modifying-diva-entity/tests/test_commandes_prescrites.py
"""
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
MODIFIEUR = os.path.join(SKILL, "scripts", "modify_dhsd_table.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
EVALS = os.path.join(SKILL, "evals.json")

DICTIONNAIRE = [
    "[DICTIONNAIRE]",
    "Nom=tst,Dictionnaire de test",
    "[CHAMP]",
    "Nom=Code,Code du poste,1",
    "Gel=3",
    "Nature=10",
    "[CHAMP]",
    "Nom=Libelle,Libellé du poste,1",
    "Gel=3",
    "Nature=30",
    "[TABLE]",
    "Nom=TstPoste,Poste de test",
    "Taille=64,64",
    "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3",
    "Nom=Dos,2,2,N,0,0,N,3",
    "Nom=Code,5,2,N,0,0,N,3",
    "Nom=Libelle,15,2,N,0,0,N,3",
    "Nom=Filler,45,2,N,0,20,N,3",
    "[/CHAMPS]",
]

# Valeurs des placeholders, PAR ACTION : un ajout vise un champ neuf, une modification
# et une suppression un champ existant.
VALEURS = {
    "add-field": {"CHAMP": "Couleur", "NATURE": "8", "APRES": "Code"},
    "modify-field": {"CHAMP": "Libelle", "NATURE": "40"},
    "remove-field": {"CHAMP": "Code"},
    "list-fields": {},
}


def blocs_de_commande(texte):
    """Les blocs de code qui lancent modify_dhsd_table.py, lignes de continuation jointes."""
    blocs = []
    for bloc in re.findall(r"```[a-z]*\n(.*?)```", texte.replace("\r\n", "\n"), re.S):
        if "modify_dhsd_table.py" in bloc:
            blocs.append(re.sub(r"\\\n\s*", " ", bloc).strip())
    return blocs


def options_de(texte):
    return set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", texte))


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    aide = subprocess.run([sys.executable, MODIFIEUR, "--help"], capture_output=True)
    acceptees = options_de(aide.stdout.decode("utf-8", "replace"))
    check("0. l'aide du script se lit (options acceptees)",
          aide.returncode == 0 and "--no-backup" in acceptees and "--dry-run" in acceptees,
          "exit=%s options=%s" % (aide.returncode, sorted(acceptees)))

    page = io.open(SKILL_MD, encoding="utf-8").read()
    blocs = blocs_de_commande(page)

    # --- 1. toute option prescrite existe, ou qu'elle soit prescrite -------------
    sources = {"SKILL.md (blocs de commande)": " ".join(blocs)}
    m = re.search(r"(?ms)^### Actions de modify_dhsd_table\.py\s*$(.*?)(?=^#|\Z)", page)
    sources["SKILL.md (table des actions)"] = m.group(1) if m else ""
    doc = io.open(MODIFIEUR, encoding="utf-8").read()
    debut = doc.find('"""')
    doc = doc[debut:doc.find('"""', debut + 3)]
    sources["usage du script (docstring)"] = "\n".join(
        l for l in doc.splitlines() if "modify_dhsd_table.py --action" in l)
    evals = json.load(io.open(EVALS, encoding="utf-8"))
    sources["evals.json"] = " ".join(
        a for s in evals.get("scenarios", []) for a in s.get("expected_behavior", [])
        if "modify_dhsd_table" in a or re.search(r"\b(add|modify|remove)-field\b", a))
    # La PROSE de SKILL.md et les pages de reference comptent aussi : une option inexistante
    # y est prescrite aussi surement que dans un bloc de commande. Seule exception, mesuree :
    # la phrase qui NIE l'existence de l'option (« il n'y a pas d'option --backup ») -- un
    # garde naif l'interdirait, et on retirerait l'avertissement qui protege le lecteur.
    # Les pages citent aussi des scripts d'AUTRES skills (`--path` de validate_dhsd.py,
    # `--params` de dhsf_modify.py...). Une option se rattache au DERNIER script nomme
    # avant elle : c'est ainsi qu'un lecteur la lit, et c'est mesurable. Un ancrage plus
    # large (« le voisinage parle de ce script ») donnait 5 faux positifs.
    NIE = ("pas d'option", "n'existe pas", "aucune option")
    SCRIPT_PY = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]*\.py)\b")

    def rattache_a_ce_script(texte, position):
        noms = SCRIPT_PY.findall(texte[:position])
        return (not noms) or noms[-1] == "modify_dhsd_table.py"
    pages = {"SKILL.md (prose)": page}
    dref = os.path.join(SKILL, "reference")
    for nom in sorted(os.listdir(dref)) if os.path.isdir(dref) else []:
        if nom.endswith(".md"):
            pages["reference/" + nom] = io.open(os.path.join(dref, nom),
                                                encoding="utf-8").read()
    for libelle, texte in pages.items():
        fautives = []
        for m in re.finditer(r"(?<![\w-])--[a-z][a-z-]*", texte):
            if m.group(0) in acceptees:
                continue
            # L'exemption ne vaut que pour la PHRASE en cours : sinon « il n'y a pas
            # d'option --backup. Relancer avec --backup » se protegeait lui-meme, la
            # negation couvrant la prescription qui la suit (mutation mesuree).
            phrase = re.split(r"[.!?]\s", texte[max(0, m.start() - 200):m.start()])[-1].lower()
            if any(n in phrase for n in NIE):
                continue
            # Deux facons d'etre fautive, parce que le rattachement au dernier script
            # nomme ne suffit pas dans la prose (une phrase generale peut suivre l'encadre
            # d'un autre script) :
            #   - l'option se rattache a CE script (dernier `.py` nomme avant elle) ;
            #   - ou c'est le JUMEAU d'une option existante -- `--backup` pour `--no-backup`.
            #     C'est exactement la forme du defaut mesure, et elle ne depend d'aucun
            #     contexte : aucun script n'a les deux.
            jumelle = ("--" + m.group(0)[2:].removeprefix("no-")) in acceptees \
                or ("--no-" + m.group(0)[2:]) in acceptees
            if not jumelle and not rattache_a_ce_script(texte, m.start()):
                continue
            fautives.append("%s (ligne %d)" % (m.group(0), texte.count("\n", 0, m.start()) + 1))
        sources[libelle] = ""          # marque la page comme lue (cf. boucle suivante)
        check("1. %s : aucune option inexistante prescrite" % libelle, not fautives,
              "; ".join(fautives))

    for libelle, texte in sources.items():
        if texte == "":
            continue                    # deja juge ci-dessus (prose et pages de reference)
        inconnues = sorted(options_de(texte) - acceptees)
        check("1. %s : aucune option inexistante" % libelle,
              texte.strip() != "" and not inconnues,
              "vide" if not texte.strip() else "options refusees par argparse : %s" % inconnues)

    # --- 2. chaque commande du workflow s'EXECUTE -----------------------------------
    tmp = tempfile.mkdtemp(prefix="dhsd_cmd_")
    try:
        lancees = 0
        for bloc in blocs:
            action = re.search(r"--action\s+(\S+)", bloc).group(1)
            chemin = os.path.join(tmp, "cmd_%02d.dhsd" % lancees)
            with open(chemin, "wb") as f:
                f.write("\r\n".join(DICTIONNAIRE).encode("iso-8859-1"))
            valeurs = dict(VALEURS.get(action, {}), DHSD_PATH=chemin, TABLE="TstPoste")
            texte = re.sub(r"\{([A-Z_]+)\}", lambda x: valeurs.get(x.group(1), x.group(0)), bloc)
            jetons = shlex.split(texte, posix=True)
            i = next(k for k, j in enumerate(jetons) if j.endswith("modify_dhsd_table.py"))
            args = [sys.executable, MODIFIEUR] + jetons[i + 1:]
            if action != "list-fields":
                args.append("--dry-run")
            r = subprocess.run(args, capture_output=True)
            lancees += 1
            check("2. le bloc `%s` de SKILL.md s'execute (exit 0)" % action,
                  r.returncode == 0,
                  "exit=%s %s" % (r.returncode, r.stderr.decode("utf-8", "replace").strip()[-160:]))
        check("2b. les quatre actions du workflow ont ete lancees (list, add, modify, remove)",
              {re.search(r"--action\s+(\S+)", b).group(1) for b in blocs}
              >= {"list-fields", "add-field", "modify-field", "remove-field"},
              "blocs trouves : %d" % len(blocs))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # --- 3. le code 2 dit aussi l'erreur d'usage : mesure, puis doc -----------------
    r = subprocess.run([sys.executable, MODIFIEUR, "--action", "list-fields", "--dhsd",
                        MODIFIEUR, "--table", "T", "--option-qui-n-existe-pas"],
                       capture_output=True)
    ligne = next((l for l in page.splitlines() if l.startswith("**Exit codes**")), "")
    m2 = re.search(r"\b2 = (.*?)(?:, 3 = |$)", ligne)
    check("3. une option inconnue sort en 2 (mesure), et SKILL.md le dit au code 2",
          r.returncode == 2 and m2 is not None and "usage" in m2.group(1),
          "exit=%s ligne=%s" % (r.returncode, ligne[:220]))

    # 4. La commande de compilation de l'etape 6 vise, pour une surcharge, le sous-projet STANDARD :
    # xwin7 refuse le nom `u` (« Sous projet ... inexistant », mesure du 2026-09-29).
    plat = re.sub(r"\s+", " ", io.open(SKILL_MD, encoding="utf-8").read())
    check("4. etape 6 : pour un fichier de surcharge, --sousproject vise le sous-projet STANDARD, pas la .dhps `u`",
          "pour un fichier de **surcharge**, `--sousproject` vise le sous-projet **standard**, pas la `.dhps` `u` que xwin7 refuse"
          in plat, "")

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
