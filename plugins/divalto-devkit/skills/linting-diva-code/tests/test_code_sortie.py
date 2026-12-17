#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le contrat de sortie du linter, et le lint d'une sauvegarde sous son nom d'origine.

Le linter sortait en 1 des qu'il avait un constat, simple information comprise, alors que sa
page dit les avertissements « pas bloquants » : lance par Claude, par un script ou une CI,
l'appel s'affichait en echec sur un fichier sans erreur (#687, #891). Et il refusait de linter
une sauvegarde (`ecran.dhsp.bak`, `ecran.dhsp.bak_1234`) -- le geste qui sert a comparer un
fichier avant et apres un patch (#632, #688).

Les cas 1 a 4 rejouent chacun une issue ; D1 garde la decision « par defaut, seules les erreurs
font echouer » ; E1 a E7 gardent d'autres defauts (--rules sans code connu ou sans
regle pour le type, total du format texte sans les infos, aide qui oubliait trois extensions,
phrase tronquee de la page, nom sans radical, --severity qui ne peut pas echouer).

Lancer :
    py linting-diva-code/tests/test_code_sortie.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
LINT = os.path.join(SCRIPTS, "lint_diva.py")

# Deux S02 (comparaison a VRAI/FAUX) : avertissements seuls. Sans SetModuleInfo : CI01 (info).
AVERT = "Procedure Essai\nBeginP\n   If Indicateur = VRAI\n      Indicateur = FAUX\n   EndIf\nEndP\n"
# S01 (concatenation par +) : une erreur.
ERREUR = "Procedure Essai\nBeginP\n   Texte = \"abc\" + \"def\"\nEndP\n"
# Pilote : une regle qui plante (le dispatcher .dhsp leve une exception).
PLANTE = ("import sys\nsys.path.insert(0, sys.argv[1])\nimport lint_diva\n"
          "def boom(*a, **k):\n    raise RuntimeError('regle en echec')\n"
          "lint_diva.DISPATCHERS['.dhsp'] = boom\n"
          "sys.argv = ['lint_diva.py', '--path', sys.argv[2]]\nlint_diva.main()\n")
# Fixtures dont le verdict depend du NOM du fichier (noms neutres).
PAR_LE_NOM = {
    "zzprog.dhsp": 'Module "zzprog.dhop"\nProcedure ZzTraite\nEndP\n',      # S14 (erreur)
    "zzarticle.dhsq": "<RecordSql>\n</RecordSql>\n",                         # R04 (nom conforme)
    "zzfdd.dhsd": "[BASE]\nNom=yybase\n[/BASE]\n",                          # D11 (prefixe du nom)
}


def ecrire(rep, nom, texte):
    p = os.path.join(rep, nom)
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


def empreinte(js):
    """Ce qui doit etre identique entre une sauvegarde et l'original (le chemin lu differe)."""
    if js is None:
        return None
    cles = ("rule", "severity", "line", "message", "context")
    return ([tuple(f.get(c) for c in cles) for k in ("errors", "warnings", "infos") for f in js[k]],
            [(n["rule"], n["line"], n["raison"]) for n in js["non_verifie"]], js["summary"], js["type"])


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    rep = tempfile.mkdtemp(prefix="lint_code_sortie_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    try:
        avert, erreur = ecrire(rep, "avert.dhsp", AVERT), ecrire(rep, "erreur.dhsp", ERREUR)

        # --- 1. #687 : 0 erreur, des avertissements -> 0, et ils restent dans le rapport ---
        code, js, out, err = lancer(["--path", avert])
        check("1. [#687] 0 erreur et 2 avertissements : code 0, les avertissements restent rapportes",
              code == 0 and js is not None and js["summary"]["errors"] == 0
              and js["summary"]["warnings"] >= 1, "code=%s %s" % (code, js and js["summary"]))
        code, js, out, err = lancer(["--path", avert, "--rules", "CI01"])
        check("1b. une information seule (--rules CI01) : code 0",
              code == 0 and js is not None and js["summary"]["infos"] == 1, "code=%s" % code)
        page = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        check("1c. la page ecrit le contrat 0 / 1 / 2 et ne se contredit plus (avertissements non bloquants)",
              "### Code de sortie" in page and "--fail-on" in page and "pas bloquant" in page)

        # --- 2. #891 : un seuil, et un 2 qui veut dire « pas de verdict » -------------------
        seuils = [
            (["--path", avert, "--fail-on", "warning"], 1),
            (["--path", avert, "--fail-on", "error"], 0),
            (["--path", avert, "--rules", "CI01", "--fail-on", "warning"], 0),
            (["--path", avert, "--rules", "CI01", "--fail-on", "info"], 1),
        ]
        obtenus = [lancer(a)[0] for a, _ in seuils]
        check("2. [#891] --fail-on warning / error / info : 1, 0, 0, 1",
              obtenus == [att for _, att in seuils], str(obtenus))
        code, js, out, err = lancer(["--path", erreur])
        check("2b. garde : une erreur sort en 1", code == 1, "code=%s" % code)
        pilote = ecrire(rep, "plante.py", PLANTE)
        code, js, out, err = lancer([SCRIPTS, avert], script=pilote)
        check("2c. une regle qui plante : code 2 et un message qui nomme l'endroit, pas une trace Python en code 1",
              code == 2 and "Traceback" not in err and "Erreur interne" in err
              and "plante.py:5, boom" in err,
              "code=%s %s" % (code, err[-200:]))
        code, js, out, err = lancer(["--path", os.path.join(rep, "absent.dhsp")])
        check("2d. garde : fichier introuvable -> 2", code == 2, "code=%s" % code)

        # --- 3. #688 : la sauvegarde du devkit, lintee sous son nom d'origine ---------------
        ecarts = []
        for nom, texte in PAR_LE_NOM.items():
            orig = ecrire(rep, nom, texte)
            sauvegarde = ecrire(rep, nom + ".devkit.bak", texte)
            c1, j1, _, _ = lancer(["--path", orig])
            c2, j2, _, e2 = lancer(["--path", sauvegarde])
            if not (c1 == c2 and j1 is not None and empreinte(j1) == empreinte(j2)
                    and ("lu comme " + nom) in e2):
                ecarts.append((nom, c1, c2, e2[-120:]))
        check("3. [#688] la sauvegarde x.devkit.bak rend le meme rapport que l'original (S14, R04, D11 lisent le nom)",
              not ecarts, str(ecarts))
        texte_bak = ecrire(rep, "notes.txt.bak", "x\n")
        check("3b. garde : la sauvegarde d'un fichier non DIVA reste refusee (2)",
              lancer(["--path", texte_bak])[0] == 2)

        # --- 4. #632 : un suffixe de sauvegarde libre -----------------------------------------
        orig = os.path.join(rep, "zzprog.dhsp")
        libre = ecrire(rep, "zzprog.dhsp.bak_refnum", PAR_LE_NOM["zzprog.dhsp"])
        c1, j1, _, _ = lancer(["--path", orig])
        c2, j2, _, e2 = lancer(["--path", libre])
        check("4. [#632] zzprog.dhsp.bak_refnum : lu comme zzprog.dhsp, S14 garde (pas un faux 0)",
              c2 == c1 == 1 and empreinte(j1) == empreinte(j2) and "lu comme zzprog.dhsp" in e2,
              "codes=%s %s" % (c1, c2))

        # --- D1. Decision : par defaut, seules les erreurs font echouer ----------------------
        code, js, out, err = lancer(["--path", avert, "--rules", "S02,CI01"])
        aide = lancer(["--help"])[2]
        check("D1. defaut = error : avertissements et infos melanges -> 0 ; l'aide le dit",
              code == 0 and js is not None and js["summary"]["warnings"] >= 1
              and js["summary"]["infos"] >= 1 and "defaut: error" in aide, "code=%s" % code)

        # --- E. Autres defauts ---------------------------------------------------------------
        code, js, out, err = lancer(["--path", erreur, "--rules", "S2,ZZ99"])
        check("E1. --rules sans aucun code connu : 2 (il rendait 0, rien verifie)",
              code == 2, "code=%s" % code)
        code, js, out, err = lancer(["--path", avert, "--rules", "CI01", "--format", "text"])
        check("E2. format texte : le total compte les infos",
              "Total: 1 (0 erreurs, 0 warnings, 1 infos)" in out, out[-120:])
        manquantes = [e for e in (".dhsp", ".dhsq", ".dhsd", ".dhsf", ".dhpt", ".dhps", ".dhsi",
                                  ".dhse", ".sql") if e not in aide]
        check("E3. l'aide nomme les 9 extensions traitees", not manquantes, str(manquantes))
        check("E4. la ligne CI01 de la page n'est plus tronquee",
              "n'execution." not in page and "n'expose pas sa version" in page)
        code, js, out, err = lancer(["--path", erreur, "--rules", "CI07"])
        check("E5. --rules connues mais sans aucune regle pour ce type (CI07 est pour .sql) : 2, pas un vert",
              code == 2 and "ne s'applique" in err, "code=%s %s" % (code, err[-160:]))
        ratees = []
        for nom in (".dhsp", "..dhsp", "...dhsp.bak"):
            code, js, out, err = lancer(["--path", ecrire(rep, nom, "x\n")])
            if not (code == 2 and re.search(r"extension non supportee : \S", err) and "Traceback" not in err
                    and "Erreur interne" not in err):
                ratees.append((nom, code, err[-120:]))
        check("E6. un nom sans radical (.dhsp, ..dhsp, ...dhsp.bak) : extension non supportee, ni erreur interne ni trace",
              not ratees, str(ratees))
        code, js, out, err = lancer(["--path", erreur, "--severity", "warning"])
        check("E7. --severity warning avec le seuil par defaut : code 0, et stderr previent qu'il ne peut pas echouer",
              code == 0 and "Attention" in err and "--fail-on" in err, "code=%s %s" % (code, err[-160:]))
    finally:
        shutil.rmtree(rep, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
