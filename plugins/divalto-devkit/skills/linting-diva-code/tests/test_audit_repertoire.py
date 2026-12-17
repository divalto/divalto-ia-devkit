#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'audit d'un repertoire : `--path <repertoire>`, la synthese, les compagnons de surcharge.

Le linter n'acceptait qu'un fichier : pour auditer un pack client, le partenaire ecrivait une
boucle et un agregateur, refaits a chaque audit (#969, #997). Les compagnons `<masque>_base.dhsf`,
copies du standard, noyaient l'audit sous des constats que personne ne peut corriger (#996).

Les cas 1 a 2b rejouent #969 et #997 ; D1 a D1c gardent la decision « en audit, les compagnons
ne sont pas analyses, ils sont comptes » ; D3 garde « un constat est un point a verifier, la
compilation fait foi ». Les valeurs attendues viennent du MODE FICHIER, lance fichier par fichier
-- le contournement du partenaire --, pas de constantes.

Lancer :
    py linting-diva-code/tests/test_audit_repertoire.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
LINT = os.path.join(SCRIPTS, "lint_diva.py")

ERREUR = "Procedure ZzEssai\nBeginP\n   Texte = \"abc\" + \"def\"\nEndP\n"                # S01
AVERT = "Procedure ZzEssai\nBeginP\n   If Indicateur = VRAI\n      Indicateur = FAUX\n   EndIf\nEndP\n"  # S02
MASQUE = ("[masque]\n nb_lig=22\n nb_col=40\n [page]\n  numero=1\n  [champ]\n   id=101\n"
          "  [champ]\n   id=101\n[diva_base]\n")                                        # E19, E09
PROJET = "xwin-sprojet 2.0\n[general]\n[fichiers]\n"
# Pilote : la regle .dhsp plante sur un seul fichier, l'audit doit continuer.
PLANTE = ("import sys, os\nsys.path.insert(0, sys.argv[1])\nimport lint_diva\n"
          "vrai = lint_diva.DISPATCHERS['.dhsp']\n"
          "def peut_planter(path, *a, **k):\n"
          "    if os.path.basename(path).startswith('zzplante'):\n"
          "        raise RuntimeError('regle en echec')\n"
          "    return vrai(path, *a, **k)\n"
          "lint_diva.DISPATCHERS['.dhsp'] = peut_planter\n"
          "sys.argv = ['lint_diva.py'] + sys.argv[2:]\nlint_diva.main()\n")


# Pilote : la lecture d'un repertoire `zzillisible*` echoue (droits), comme sur un partage refuse.
ILLISIBLE = ("import os, sys\nsys.path.insert(0, sys.argv[1])\nimport lint_diva\n"
             "vrai = os.scandir\n"
             "def faux(p='.'):\n"
             "    if os.path.basename(str(p)).startswith('zzillisible'):\n"
             "        raise PermissionError(13, 'acces refuse', str(p))\n"
             "    return vrai(p)\n"
             "os.scandir = faux\n"
             "sys.argv = ['lint_diva.py'] + sys.argv[2:]\nlint_diva.main()\n")


def creer_jonction(cible, lien):
    """Une jonction (Windows, sans droit d'administration) ou un lien symbolique. True si cree."""
    try:
        import _winapi
        _winapi.CreateJunction(cible, lien)
        return True
    except (ImportError, OSError, AttributeError):
        pass
    try:
        os.symlink(cible, lien, target_is_directory=True)
        return True
    except OSError:
        return False


def ecrire(rep, nom, texte):
    p = os.path.join(rep, nom)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(texte.replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def lancer(args, script=LINT):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", script] + args, capture_output=True, env=env)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    return r.returncode, js, out, r.stderr.decode("utf-8", "replace")


def sans_chemin(r):
    return {k: v for k, v in r.items() if k != "file"}


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    base = tempfile.mkdtemp(prefix="lint_audit_rep_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    try:
        pack = os.path.join(base, "pack")
        # zzainclus.dhsp, trie avant les autres modules, laisse un point non verifie (S14, inclus
        # introuvable) : en audit, il ne doit pas etre attribue au fichier suivant.
        analysables = {
            "zzerreur.dhsp": ERREUR, "zzavert.dhsp": AVERT, "zzautre.dhsp": AVERT,
            "zzainclus.dhsp": 'Include "zzintrouvable.dhsp"\nProcedure ZzP\nBeginP\nEndP\n',
            "zzecranu.dhsf": MASQUE, "zz_base projet.dhps": PROJET, "zz_base_ecran.dhsf": MASQUE,
        }
        for nom, texte in analysables.items():
            ecrire(pack, nom, texte)
        ecrire(pack, "zzecran_base.dhsf", MASQUE)          # compagnon
        ecrire(pack, "ZZAUTRE_BASE.DHSF", MASQUE)          # compagnon, en majuscules
        ecrire(pack, "notes.txt", "x\n")
        ecrire(pack, "zzerreur.dhsp.devkit.bak", ERREUR)
        ecrire(pack, ".zzcache.dhsp", ERREUR)
        ecrire(pack, os.path.join("sous", "zzsous.dhsp"), ERREUR)
        ecrire(pack, os.path.join("_back", "zzecranu1.dhsf"), MASQUE)
        ecrire(pack, os.path.join(".git", "zzgit.dhsp"), ERREUR)

        # Reference : le mode fichier, un appel par fichier.
        ref = {}
        for nom in analysables:
            c, js, _, _ = lancer(["--path", os.path.join(pack, nom)])
            ref[nom] = (c, js)

        # --- 1. #969 : un repertoire, analyse comme fichier par fichier --------------------
        code, js, out, err = lancer(["--path", pack])
        par_nom = {os.path.basename(r["file"]): r for r in (js or {}).get("files", [])}
        ecarts = [n for n in analysables if n not in par_nom
                  or sans_chemin(par_nom[n]) != sans_chemin(ref[n][1])]
        check("1. [#969] --path <repertoire> : chaque fichier rend le rapport du mode fichier",
              js is not None and not ecarts and set(par_nom) == set(analysables),
              "code=%s ecarts=%s %s" % (code, ecarts, err[-200:]))
        attendu = 1 if any(c == 1 for c, _ in ref.values()) else 0
        check("1a. code d'audit = la regle du mode fichier sur l'ensemble (une erreur : 1)",
              code == attendu == 1, "code=%s attendu=%s" % (code, attendu))
        regles = {}
        for c, r in ref.values():
            for f in r["errors"] + r["warnings"] + r["infos"]:
                e = regles.setdefault((f["rule"], f["severity"]), [0, set()])
                e[0] += 1
                e[1].add(r["file"])
        obtenu = {(e["rule"], e["severity"]): (e["count"], e["files"]) for e in (js or {}).get("by_rule", [])}
        check("1b. synthese par regle : constats et fichiers touches, comme la somme des fichiers",
              obtenu == {k: (v[0], len(v[1])) for k, v in regles.items()},
              "obtenu=%s attendu=%s" % (obtenu, {k: (v[0], len(v[1])) for k, v in regles.items()}))
        vus = set(par_nom) | {os.path.basename(i["file"]) for i in js.get("ignored", [])} \
            | {os.path.basename(c) for c in js.get("companions_not_analysed", [])} if js else set()
        tous = {n for n in os.listdir(pack) if os.path.isfile(os.path.join(pack, n))}
        raisons = {os.path.basename(i["file"]): i["raison"] for i in (js or {}).get("ignored", [])}
        check("1c. rien d'ecarte en silence : tout fichier est analyse, ignore avec sa raison, ou compte comme compagnon",
              vus == tous and raisons.get("notes.txt") == "extension non supportee"
              and raisons.get("zzerreur.dhsp.devkit.bak") == "sauvegarde ou copie de travail"
              and raisons.get(".zzcache.dhsp") == "nom commencant par un point",
              "manquants=%s raisons=%s" % (tous - vus, raisons))
        non_parc = {os.path.basename(d["dir"]): d["raison"] for d in (js or {}).get("directories_not_walked", [])}
        check("1d. sans --recursive : les sous-repertoires sont comptes, pas parcourus",
              non_parc.get("sous") == "sans --recursive" and "zzsous.dhsp" not in par_nom, str(non_parc))
        code_r, js_r, _, _ = lancer(["--path", pack, "--recursive"])
        noms_r = {os.path.basename(r["file"]) for r in (js_r or {}).get("files", [])}
        non_parc_r = {os.path.basename(d["dir"]): d["raison"] for d in (js_r or {}).get("directories_not_walked", [])}
        check("1e. --recursive : sous/ est parcouru ; _back (sauvegardes Xwin) et .git jamais",
              "zzsous.dhsp" in noms_r and "zzecranu1.dhsf" not in noms_r and "zzgit.dhsp" not in noms_r
              and "_back" in non_parc_r and ".git" in non_parc_r, "%s %s" % (sorted(noms_r), non_parc_r))
        code_x, js_x, _, _ = lancer(["--path", pack, "--extensions", "dhsp",
                                     "--exclude-pattern", "ZZAVERT.*"])
        noms_x = {os.path.basename(r["file"]) for r in (js_x or {}).get("files", [])}
        raisons_x = {os.path.basename(i["file"]): i["raison"] for i in (js_x or {}).get("ignored", [])}
        check("1f. --extensions et --exclude-pattern (motif sur le nom, casse ignoree) : les ecartes sont comptes",
              noms_x == {"zzerreur.dhsp", "zzautre.dhsp", "zzainclus.dhsp"}
              and raisons_x.get("zzavert.dhsp", "").startswith("exclu par --exclude-pattern")
              and raisons_x.get("zzecranu.dhsf") == "hors --extensions", "%s %s" % (noms_x, raisons_x))
        check("1g. garde : un masque et un sous-projet dont le nom CONTIENT _base sont analyses (suffixe exact, pas une sous-chaine)",
              "zz_base projet.dhps" in par_nom and "zz_base_ecran.dhsf" in par_nom, str(sorted(par_nom)))
        arbre = os.path.join(base, "arbre")
        ecrire(arbre, "zzavert.dhsp", AVERT)
        ecrire(os.path.join(base, "ailleurs"), "zzailleurs.dhsp", ERREUR)
        ecrire(os.path.join(arbre, "zzillisible"), "zzcache.dhsp", ERREUR)
        lien = creer_jonction(os.path.join(base, "ailleurs"), os.path.join(arbre, "zzjonction"))
        pilote_i = ecrire(base, "pilote_illisible.py", ILLISIBLE)
        c, js_l, _, e = lancer([SCRIPTS, "--path", arbre, "--recursive"], script=pilote_i)
        echoues = [(os.path.basename(f["file"]), f["raison"].split(" :")[0]) for f in (js_l or {}).get("failed", [])]
        non_suivis = [os.path.basename(d["dir"]) for d in (js_l or {}).get("directories_not_walked", [])
                      if d["raison"].startswith("lien")]
        lus = sorted(os.path.basename(r["file"]) for r in (js_l or {}).get("files", []))
        check("1h. un repertoire illisible est en echec -- pas saute en silence, code 2 ; une jonction n'est pas suivie, elle est comptee",
              lien and c == 2 and echoues == [("zzillisible", "repertoire illisible")] and non_suivis == ["zzjonction"]
              and lus == ["zzavert.dhsp"], "lien=%s code=%s %s %s %s %s" % (lien, c, echoues, non_suivis, lus, e[-160:]))

        # --- 2. #997 : --format summary ------------------------------------------------------
        code_s, _, out_s, _ = lancer(["--path", pack, "--format", "summary"])
        attendus = ["Audit   :", "hors defaut, non executees : CI01, P09, S17", "Fichiers :",
                    "Constats a verifier (la compilation fait foi)", "Regles, par severite",
                    "Fichiers les plus charges", "sans --search-dir"]
        check("2. [#997] --format summary : perimetre, fichiers, constats par severite, regles, fichiers charges",
              all(a in out_s for a in attendus) and "conforme" not in out_s.lower() and code_s == code,
              str([a for a in attendus if a not in out_s]))
        code_t, _, out_t, _ = lancer(["--path", pack, "--format", "text"])
        check("2b. --format text : les fichiers a constat, puis la synthese",
              out_t.count("Fichier : ") >= 3 and "Constats a verifier" in out_t and code_t == code)

        # --- 3. Code de sortie d'un audit ------------------------------------------------------
        avert = os.path.join(base, "avert")
        ecrire(avert, "zzavert.dhsp", AVERT)
        check("3. que des avertissements : 0 ; avec --fail-on warning : 1",
              lancer(["--path", avert])[0] == 0 and lancer(["--path", avert, "--fail-on", "warning"])[0] == 1)
        vide = os.path.join(base, "vide")
        ecrire(vide, "notes.txt", "x\n")
        c, _, _, e = lancer(["--path", vide])
        check("3b. rien d'analysable : 2", c == 2 and "aucun fichier analysable" in e, "code=%s" % c)
        c, _, _, e = lancer(["--path", avert, "--rules", "CI07"])
        check("3c. --rules sans aucune regle pour les fichiers du repertoire : 2", c == 2 and "ne s'applique" in e,
              "code=%s %s" % (c, e[-160:]))
        pilote = ecrire(base, "pilote.py", PLANTE)
        ecrire(avert, "zzplante.dhsp", AVERT)
        c, js_p, _, e = lancer([SCRIPTS, "--path", avert], script=pilote)
        echoues = [os.path.basename(f["file"]) for f in (js_p or {}).get("failed", [])]
        check("3d. un fichier qui fait planter une regle : liste en echec, l'audit continue, 2 sans erreur ailleurs",
              c == 2 and echoues == ["zzplante.dhsp"] and len((js_p or {}).get("files", [])) == 1
              and "Traceback" not in e, "code=%s %s %s" % (c, echoues, e[-160:]))
        ecrire(avert, "zzerreur.dhsp", ERREUR)
        c, _, _, e = lancer([SCRIPTS, "--path", avert], script=pilote)
        check("3e. une erreur ailleurs : 1, et stderr dit que le verdict ne couvre pas le fichier en echec",
              c == 1 and "en echec" in e, "code=%s %s" % (c, e[-160:]))

        # --- D1. Decision : en audit, les compagnons ne sont pas analyses, ils sont comptes ---
        compagnons = sorted(os.path.basename(c) for c in (js or {}).get("companions_not_analysed", []))
        check("D1. compagnons <masque>_base (casse ignoree) : non analyses, comptes et listes",
              compagnons == ["ZZAUTRE_BASE.DHSF", "zzecran_base.dhsf"]
              and js["summary"]["companions_not_analysed"] == 2
              and "check_compagnons_surcharge.py" in out_s, str(compagnons))
        # Le controle des couples n'examine que les .dhsf : le renvoi ne doit pas lui promettre
        # les compagnons .dhsi (#885).
        check("D1d. le renvoi au controle des couples dit qu'il n'examine pas les .dhsi",
              "compagnons .dhsf se controlent avec" in out_s
              and "les .dhsi y sont listes, sans etre examines" in out_s, out_s[-300:])
        _, js_i, _, _ = lancer(["--path", pack, "--include-base"])
        noms_i = {os.path.basename(r["file"]) for r in (js_i or {}).get("files", [])}
        check("D1b. --include-base : les compagnons sont analyses",
              {"zzecran_base.dhsf", "ZZAUTRE_BASE.DHSF"} <= noms_i, str(sorted(noms_i)))
        c, js_f, _, e = lancer(["--path", os.path.join(pack, "zzecran_base.dhsf")])
        check("D1c. un compagnon nomme dans --path est analyse, et stderr dit que c'est une copie du standard",
              js_f is not None and js_f["summary"]["warnings"] >= 1 and "compagnon de surcharge" in e,
              "code=%s %s" % (c, e[-160:]))

        # --- D3. Decision : un constat est un point a verifier, la compilation fait foi -------
        page = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        _, _, out_f, _ = lancer(["--path", os.path.join(pack, "zzerreur.dhsp"), "--format", "text"])
        check("D3. la page et les sorties disent « a verifier, la compilation fait foi » ; plus de « bugs garantis » ni de « fichier conforme »",
              "la compilation fait foi" in page and "bugs garantis" not in page and "bug garanti" not in page
              and "fichier conforme" not in page and "a verifier" in out_f)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
