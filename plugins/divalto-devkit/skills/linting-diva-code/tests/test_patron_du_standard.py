#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M02, Z02, Z11 : trois regles qui levaient sur ce que le standard X.13 ecrit.

- **M02** cherchait `= INIT`, qu'aucun des 1 264 Module Check du standard ne porte : elle levait
  sur 1 263 d'entre eux, et sur l'objet metier que genere `generate_mchk.py`. Le record de
  reference `<X>_INIT` s'initialise par `Initialize_<entite>_New(<X>_INIT)` (1 202 Module Check,
  et le gabarit). Un module sans record `<X>_INIT`, ou dont le record n'est cite nulle part, n'a
  rien a initialiser. Apres correction : 1 constat sur le standard.
- **Z11** (`Initialize_*_PostFetch` dans les 5 lignes qui suivent un `Seek_*`) : la recherche de
  PostFetch dans la documentation Divalto (X.13) ne rend aucune page, et aucun `Seek_*` du standard
  n'est suivi d'un PostFetch sur l'enregistrement lu (4 024 constats). Retiree.
- **Z02** (`preturn` dans les 3 lignes qui suivent `Zoom.Ok = 'I'/'S'/'C'`) : la documentation
  Divalto (page « Zoom.Ok ») dit que la donnee est testee au retour de la procedure, et la page
  « Preturn » que l'instruction est facultative (1 208 constats). Retiree.

S'y ajoutent deux renvois du skill : un scenario d'`evals.json` ne cite qu'un fichier qui existe,
et aucun fichier du skill ne porte un numero interne dans son nom. Et **D01 / D02**, que la page
presentait comme le controle des positions d'une table : elles ne lisaient que des lignes
`<nom>=<position>,<taille>`, forme qu'aucun dictionnaire Divalto n'a (0 constat sur les 27 du
standard X.13). Retirees ; la page renvoie a validate_dhsd.py de managing-diva-dictionaries.

Lancer :
    py linting-diva-code/tests/test_patron_du_standard.py
"""
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
REGLES = os.path.join(SKILL, "reference", "rules-architecture.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
EVALS = os.path.join(SKILL, "evals.json")

# Un Module Check reduit a ce que M02 lit, dans la forme du standard et du gabarit.
ENTETE = [
    "Shared   Record 'ZZFDD.dhsd'\tzzent zzent_INIT",
    "Function int Init_Module",
    "beginF",
    "\tChkData_ZZENT = GT_Get_CheckObject_Data(RS_ZzEnt)",
]
INIT_STANDARD = "\tInitialize_zzent_New(zzent_INIT)\t\t;initialisation enreg de reference"
PIED = [
    "\tFReturn(0)",
    "endF",
    "1\tInitModule 1,0 = Init_Module()",
    "Public Function Char Get_ZZENT_INIT",
    "beginf",
    "\tfreturn(zzent_INIT)",
    "endf",
]
# `ret = Seek_*` sans PostFetch : le patron des Module Check du standard.
SEEK = [
    "Public Function Int Check_ZzEnt_Key(&zzent, zzcod)",
    "1\tret\t2,0",
    "Beginf",
    "\tret = Seek_ZzVue(ZzVue_Loc, zzcod)",
    "\tif ret <> 0",
    "\t\tFReturn(1)",
    "\tendif",
    "\tFReturn(0)",
    "Endf",
]
# La structure « tester l'acceptation » de la page des surcharges, avec un refus sans message.
ZOOM = [
    "Public Record DDSYS.dhsd ZOOM",
    "Procedure ZoomSuppression",
    "BeginP",
    "\tStandard.ZoomSuppression()",
    "\tif Zoom.Ok = 'O'",
    "\t\tif ZZREC.Cod = 'ZZ'",
    "\t\t\tZoom.Ok = 'I'",
    "\t\tendif",
    "\tendif",
    "EndP",
]


def ecrire(rep, nom, lignes):
    p = os.path.join(rep, nom)
    with open(p, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return p


def lancer(path, *options):
    """(code de sortie, [constats], stderr) du linter."""
    r = subprocess.run([sys.executable, LINT, "--path", path] + list(options), capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    i = out.find("{")
    js = json.loads(out[i:]) if i >= 0 else {}
    tous = [c for cle in ("errors", "warnings", "infos") for c in js.get(cle) or []]
    return r.returncode, tous, r.stderr.decode("utf-8", "replace")


def codes_cites(texte):
    """Codes de regle cites, plages `Z02-Z03` developpees."""
    vus = set()
    for pref, deb, fin in re.findall(r"\b([A-Z]{1,3})(\d{2})-(?:[A-Z]{1,3})?(\d{2})\b", texte):
        for n in range(int(deb), int(fin) + 1):
            vus.add("%s%02d" % (pref, n))
    vus.update(re.findall(r"\b([A-Z]{1,3}\d{2})\b", texte))
    return vus


def charger_lint():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_lint_patron", LINT)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(LINT))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="lint_patron_")
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + detail))
        if not cond:
            fails.append(label)

    def m02(nom, lignes):
        _, constats, _ = lancer(ecrire(tmp, nom, lignes), "--rules", "M02")
        return [c for c in constats if c["rule"] == "M02"]

    try:
        # --- M02 ---------------------------------------------------------------------------------
        a = m02("zztmchkzza.dhsp", ENTETE + [INIT_STANDARD] + PIED)
        check("1. M02 -- Init_Module initialise le record de reference par Initialize_<entite>_New(<X>_INIT), "
              "forme du standard et du gabarit : rien", a == [], "%s" % a)

        a = m02("zztmchkzzb.dhsp", ENTETE + PIED)
        check("2. M02 -- temoin : le record zzent_INIT est cite et Init_Module ne l'initialise pas : un "
              "constat, qui nomme le record", len(a) == 1 and "zzent_INIT" in a[0]["message"], "%s" % a)

        a = m02("zztmchkzzc.dhsp", ENTETE + ["\t; Initialize_zzent_New(zzent_INIT)"] + PIED)
        check("3. M02 -- une initialisation en commentaire ne compte pas : un constat", len(a) == 1, "%s" % a)

        a = m02("zztmchkzzd.dhsp", ENTETE + ["\tINITIALIZE_ZZENT_NEW( ZzEnt_init )"] + PIED)
        check("4. M02 -- la casse est libre (le compilateur l'ignore) : rien", a == [], "%s" % a)

        # Une procedure dont le nom finit par `_Init` n'est pas un record (`A5_Log_Ano_Init()` au standard).
        commun = ["Function int Init_Module", "beginF", "\tInit_Module_DAV", "\tZz_Trace_Init()",
                  "\tFReturn(0)", "endF", "1\tInitModule 1,0 = Init_Module()"]
        a = m02("zztmchk000.dhsp", commun)
        check("5. M02 -- module commun sans record <X>_INIT (un appel a Zz_Trace_Init n'en est pas un) : "
              "rien a initialiser, rien", a == [], "%s" % a)

        a = m02("zztmchkzze.dhsp", ENTETE + PIED[:3])
        check("6. M02 -- record <X>_INIT declare, cite nulle part ailleurs : rien", a == [], "%s" % a)

        # --- Z11 et Z02 retirees -----------------------------------------------------------------
        mod = charger_lint()
        for code, fonction in (("Z11", "check_Z11"), ("Z02", "check_Z02")):
            check("7. %s retiree -- ni au catalogue, ni dans le moteur" % code,
                  code not in mod.RULES and not hasattr(mod, fonction),
                  "RULES=%s %s=%s" % (code in mod.RULES, fonction, hasattr(mod, fonction)))
            rc, _, err = lancer(ecrire(tmp, "zz%s.dhsp" % code.lower(), SEEK), "--rules", code)
            check("8. %s retiree -- --rules %s n'est plus un code connu : code 2" % (code, code), rc == 2,
                  "code %s, stderr %s" % (rc, err.strip()[:120]))

        # Un linter qui plante ne rend aucun constat : le code de sortie doit etre un verdict (0 ou 1).
        rc, constats, err = lancer(ecrire(tmp, "zztmchkzzseek.dhsp", ENTETE + [INIT_STANDARD] + PIED + SEEK))
        regles = sorted({c["rule"] for c in constats})
        check("9. le patron ret = Seek_* sans PostFetch d'un Module Check, au jeu par defaut : ni Z11 ni M02",
              rc in (0, 1) and "Z11" not in regles and "M02" not in regles,
              "code %s, regles %s, stderr %s" % (rc, regles, err.strip()[-160:]))
        rc, constats, err = lancer(ecrire(tmp, "zzuz900.dhsp", ZOOM))
        regles = sorted({c["rule"] for c in constats})
        check("10. Zoom.Ok = 'I' dans la structure « tester l'acceptation », au jeu par defaut : pas de Z02",
              rc in (0, 1) and "Z02" not in regles,
              "code %s, regles %s, stderr %s" % (rc, regles, err.strip()[-160:]))

        # --- les pages ---------------------------------------------------------------------------
        page = io.open(REGLES, encoding="utf-8").read()
        lignes_table = [l for l in page.splitlines() if l.startswith("| Z02 |") or l.startswith("| Z11 |")]
        check("11. la page ne range plus Z02 ni Z11 dans sa table, et dit pourquoi elles sont retirees",
              not lignes_table and "**Z02 retiree" in page and "**Z11 retiree" in page
              and "Zoom.Ok" in page and "Preturn" in page and "PostFetch" in page,
              "lignes %s" % lignes_table)
        ligne_m02 = next((l for l in page.splitlines() if l.startswith("| M02 |")), "")
        check("12. la ligne M02 de la page nomme la forme reconnue, Initialize_<entite>_New(<X>_INIT)",
              "Initialize_<entite>_New(<X>_INIT)" in ligne_m02, ligne_m02[:160])
        md = io.open(SKILL_MD, encoding="utf-8").read()
        restes = sorted(codes_cites(md) & {"Z02", "Z11"})
        check("13. le SKILL.md ne cite plus Z02 ni Z11 (plages developpees)", not restes, "%s" % restes)

        # --- evals.json et noms de fichiers ------------------------------------------------------
        scenarios = json.load(io.open(EVALS, encoding="utf-8"))["scenarios"]
        absents = sorted({(s["id"], f) for s in scenarios for f in s.get("files") or []
                          if not os.path.exists(os.path.join(SKILL, f))})
        check("14. evals.json : chaque fichier cite par un scenario existe dans le skill", not absents,
              "%s" % absents)
        attend_z = [s["id"] for s in scenarios
                    for e in s.get("expected_behavior") or [] if re.search(r"Detecte (Z02|Z11)\b", e)]
        check("15. evals.json : aucun scenario n'attend Z02 ni Z11", not attend_z, "%s" % attend_z)

        noms = []
        for dossier, sous, fichiers in os.walk(SKILL):
            sous[:] = [d for d in sous if d not in ("__pycache__", ".pytest_cache")]
            noms += [os.path.relpath(os.path.join(dossier, n), SKILL) for n in fichiers
                     if re.search(r"(?i)(?<![a-z])sc-?\d{3}", n)]
        check("16. aucun fichier du skill ne porte un numero interne dans son nom", not noms, "%s" % noms)

        # --- D01 / D02 retirees : elles ne lisaient aucune ligne d'un dictionnaire Divalto -----------
        check("18. D01 / D02 retirees -- ni au catalogue, ni dans le moteur",
              "D01" not in mod.RULES and "D02" not in mod.RULES and not hasattr(mod, "check_D01_D02"),
              "RULES D01=%s D02=%s check_D01_D02=%s"
              % ("D01" in mod.RULES, "D02" in mod.RULES, hasattr(mod, "check_D01_D02")))
        dico = ecrire(tmp, "zzd01.dhsd", ["[TABLE]", "Nom=ZzTab,Table d'essai,1", "[CHAMPS]",
                                          "Nom=ZzA,1,2,N,0,0,N,3", "[/CHAMPS]"])
        rc, _, err = lancer(dico, "--rules", "D01,D02")
        check("19. D01 / D02 retirees -- --rules D01,D02 n'est plus un code connu : code 2", rc == 2,
              "code %s, stderr %s" % (rc, err.strip()[:120]))
        projet = io.open(os.path.join(SKILL, "reference", "rules-project.md"), encoding="utf-8").read()
        lignes_d = [l for l in projet.splitlines() if l.startswith("| D01 |") or l.startswith("| D02 |")]
        restes_d = sorted(codes_cites(md) & {"D01", "D02"})
        check("20. la page ne range plus D01 / D02 dans sa table, dit pourquoi elles sont retirees et renvoie "
              "a validate_dhsd.py ; le SKILL.md ne les cite plus",
              not lignes_d and "**D01 et D02 retirees" in projet and "Nom=<champ>,<position>" in projet
              and "validate_dhsd.py" in projet and not restes_d,
              "lignes %s | SKILL.md %s" % (lignes_d, restes_d))

        # --- un motif, un nom (repris de la suite de Z11, pour Z08 qui lit `_PROTO`) -------------
        arbre = ast.parse(io.open(LINT, encoding="utf-8").read())
        vus = {}
        for n in arbre.body:
            if isinstance(n, ast.Assign):
                for cible in n.targets:
                    if isinstance(cible, ast.Name):
                        vus.setdefault(cible.id, []).append(n.lineno)
        doubles = {k: v for k, v in vus.items() if len(v) > 1}
        check("17. aucun nom n'est assigne deux fois au niveau du module de lint_diva.py", not doubles,
              "%s" % doubles)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if fails:
        print("%d cas en echec." % len(fails))
        sys.exit(1)
    print("Tous les cas passent.")


if __name__ == "__main__":
    main()
