#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Une surcharge ne rapporte pas les defauts herites du standard.

Sur 183 masques d'un specifique, 67 etaient des compagnons `<masque>_base.dhsf` -- copies du
standard -- et leurs avertissements (E12, E21, E09, E19) noyaient l'audit (#996). Ecarter le
compagnon ne suffit pas : la surcharge `<masque>u.dhsf` garde a l'identique les defauts de mise
en page du standard (30 des 40 avertissements d'un echantillon). Decision : un constat present a
l'identique dans le compagnon est herite -- retire du rapport, compte, sans effet sur le code de
sortie ; ce que le partenaire a modifie reste rapporte.

Le cas 1 rejoue #996 ; D2 a D2f gardent la decision. Masques fabriques, noms neutres.

Lancer :
    py linting-diva-code/tests/test_compagnons_herites.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")

# Le masque standard : E19 (taille hors normes) et E09 (ID 101 duplique).
STANDARD = ["[masque]", " nb_lig=22", " nb_col=40", " [page]", "  numero=1",
            "  [champ]", "   id=101", "  [champ]", "   id=101", "[diva_base]"]


def surcharge(lignes_partenaire=()):
    """La surcharge : le standard, `surcharge=oui` en tete de [masque] (les lignes se decalent),
    et ce que le partenaire ajoute."""
    m = list(STANDARD)
    m.insert(1, " surcharge=oui")
    m[-1:-1] = list(lignes_partenaire)
    return m


def ecrire(rep, nom, lignes):
    os.makedirs(rep, exist_ok=True)
    p = os.path.join(rep, nom)
    with open(p, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return p


def lancer(args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", LINT] + args, capture_output=True, env=env)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    return r.returncode, js, r.stderr.decode("utf-8", "replace")


def constats(js):
    return [f for k in ("errors", "warnings", "infos") for f in js[k]] if js else []


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    base = tempfile.mkdtemp(prefix="lint_herites_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    try:
        _, js_std, _ = lancer(["--path", ecrire(os.path.join(base, "std"), "zzecran.dhsf", STANDARD)])
        du_standard = {f["rule"] for f in constats(js_std)}

        # --- 1. #996 : le pack d'un partenaire, compagnon et surcharge non modifiee ----------
        pack = os.path.join(base, "pack")
        ecrire(pack, "zzecran_base.dhsf", STANDARD)
        ecrire(pack, "zzecranu.dhsf", surcharge())
        code, js, err = lancer(["--path", pack, "--fail-on", "warning"])
        check("1. [#996] audit : ni le compagnon ni la surcharge non modifiee ne rapportent les defauts du standard",
              {"E19", "E09"} <= du_standard and js is not None and js["summary"]["total"] == 0
              and js["summary"]["companions_not_analysed"] == 1 and code == 0,
              "code=%s total=%s %s" % (code, js and js["summary"]["total"], err[-160:]))

        # --- D2. Decision : un constat herite n'est pas rapporte, il est compte --------------
        code, js, err = lancer(["--path", os.path.join(pack, "zzecranu.dhsf"), "--fail-on", "warning"])
        h = (js or {}).get("herites_du_standard") or {}
        check("D2. surcharge non modifiee : 0 constat rapporte, les herites comptes, code 0 meme avec --fail-on warning",
              js is not None and constats(js) == [] and h.get("nombre") == len(constats(js_std))
              and os.path.basename(h.get("compagnon") or "") == "zzecran_base.dhsf" and code == 0,
              "code=%s %s %s" % (code, constats(js), h))
        e09 = [f for f in h.get("constats", []) if f["rule"] == "E09"]
        e09_std = [f for f in constats(js_std) if f["rule"] == "E09"]
        check("D2a. le numero de ligne ne compte pas : E09 cite une autre ligne dans la surcharge, il reste herite",
              e09 and e09_std and e09[0]["message"] != e09_std[0]["message"], str((e09, e09_std)))

        modif = os.path.join(base, "modif")
        ecrire(modif, "zzecran_base.dhsf", STANDARD)
        ecrire(modif, "zzecranu.dhsf", surcharge(["  [champ]", "   id=205", "  [champ]", "   id=205"]))
        code, js, _ = lancer(["--path", os.path.join(modif, "zzecranu.dhsf"), "--fail-on", "warning"])
        rapportes = sorted((f["rule"], f["context"].strip()) for f in constats(js))
        # Ses deux [champ] sans [presentation] (E01) s'ajoutent aux deux du standard, herites.
        check("D2b. ce que le partenaire a ajoute reste rapporte, et seulement cela (E09 sur l'ID 205, ses deux E01)",
              rapportes == [("E01", "[champ]"), ("E01", "[champ]"), ("E09", "id=205")] and code == 1,
              "code=%s %s" % (code, rapportes))

        double = os.path.join(base, "double")
        ecrire(double, "zzecran_base.dhsf", STANDARD)
        ecrire(double, "zzecranu.dhsf", surcharge(["  [champ]", "   id=101"]))
        _, js, _ = lancer(["--path", os.path.join(double, "zzecranu.dhsf")])
        e09 = [f for f in constats(js) if f["rule"] == "E09"]
        check("D2c. apparier, pas compter : un troisieme ID 101 donne deux E09 a l'identique, un seul est herite",
              len(e09) == 1 and (js or {}).get("herites_du_standard", {}).get("nombre") == len(constats(js_std)),
              "%s %s" % (e09, (js or {}).get("herites_du_standard")))

        seule = os.path.join(base, "seule")
        ecrire(seule, "zzecranu.dhsf", surcharge())
        code, js, _ = lancer(["--path", os.path.join(seule, "zzecranu.dhsf")])
        h = (js or {}).get("herites_du_standard") or {}
        check("D2d. surcharge sans compagnon : tout est rapporte, et le rapport dit pourquoi",
              {f["rule"] for f in constats(js)} >= {"E19", "E09"} and h.get("compagnon") is None
              and "compagnon absent" in h.get("raison", ""), str(h))

        ordinaire = os.path.join(base, "ordinaire")
        ecrire(ordinaire, "zzmenu.dhsf", STANDARD)
        _, js, _ = lancer(["--path", os.path.join(ordinaire, "zzmenu.dhsf")])
        check("D2e. garde : un masque ordinaire (ni compagnon, ni surcharge=oui) n'a pas de herites_du_standard",
              js is not None and "herites_du_standard" not in js and {"E19", "E09"} <= {f["rule"] for f in constats(js)})

        _, js, _ = lancer(["--path", pack, "--format", "json"])
        h = (js or {}).get("summary", {}).get("inherited_from_standard", {})
        check("D2f. la synthese d'un audit compte les herites et les surcharges",
              h.get("overrides") == 1 and h.get("findings_not_reported") == len(constats(js_std)), str(h))

        # Le code [diva] : dans le compagnon, celui du standard ; dans la surcharge, celui du
        # PARTENAIRE (le standard y est passe en [diva_base]). Le meme defaut au meme endroit n'est
        # pas herite : c'est le code du partenaire.
        code = ["[diva]", "Procedure Valider", "BeginP", "   Return", "EndP", "[/diva]"]
        diva = os.path.join(base, "diva")
        ecrire(diva, "zzecran_base.dhsf", STANDARD[:-1] + code + ["[diva_base]", "[/diva]"])
        ecrire(diva, "zzecranu.dhsf", surcharge()[:-1]
               + ["[diva]", "Procedure Valider", "BeginP", "   Appel_Specifique_Client()", "   Return", "EndP",
                  "[/diva]", "[diva_base]"] + code[1:-1] + ["[/diva]"])
        _, js_c, _ = lancer(["--path", os.path.join(diva, "zzecran_base.dhsf")])
        code_ret, js, _ = lancer(["--path", os.path.join(diva, "zzecranu.dhsf")])
        regles = {f["rule"] for f in constats(js)}
        check("D2g. un constat sur le code [diva] (S16 : Return sans Gosub) n'est jamais herite : dans la surcharge, "
              "c'est le code du partenaire ; la mise en page (E19, E09), elle, l'est",
              "S16" in {f["rule"] for f in constats(js_c)} and "S16" in regles and code_ret == 1
              and not regles & {"E19", "E09"}, "code=%s %s" % (code_ret, sorted(regles)))

        # --- E2. Defaut ancien : E09 comptait comme ID d'objet une affectation du code [diva] -----
        e09 = os.path.join(base, "e09")
        _, js, _ = lancer(["--path", ecrire(e09, "zzcode.dhsf", [
            "[masque]", " [page]", "  [champ]", "   id=301", "  [champ]", "   id=301",
            "[diva]", "Procedure ZzP", "BeginP", "   ZzRs.Id = 5", "   ZzAutre.Id = 5", "EndP", "[/diva]",
            "[diva_base]", "[/diva]"])])
        dup = sorted(f["context"].strip() for f in constats(js) if f["rule"] == "E09")
        _, js_sf, _ = lancer(["--path", ecrire(e09, "zzsansfin.dhsf", [
            "[masque]", "[diva]", "   ZzRs.Id = 5", " [page]", "  [champ]", "   id=401", "  [champ]", "   id=401",
            "[diva]", "   [ condition(ZzX) ]", "   ZzRs.Id = 6", "   ZzAutre.Id = 6", "[/diva]"])])
        dup_sf = [f["context"].strip() for f in constats(js_sf) if f["rule"] == "E09"]
        check("E2. E09 lit les ID des objets du masque, pas une affectation du code [diva] (ZzRs.Id = 5 deux fois) ; "
              "un vrai ID duplique reste signale, meme apres un bloc [diva] non referme ; une ligne de code qui "
              "commence par [ n'est pas une section -- et la regle de mise en page ne lit pas le code",
              dup == ["id=301"] and dup_sf == ["id=401"], "%s %s" % (dup, dup_sf))

        # --- E1. Defaut ancien : la page decrivait E08 autrement que la regle ne le verifie ----
        e08 = os.path.join(base, "e08")
        _, js_milieu, _ = lancer(["--path", ecrire(e08, "zzmilieu.dhsf",
                                                   ["[masque]", "[diva_base]", "[/diva]", "[diva]", "[/diva]"])])
        _, js_sans, _ = lancer(["--path", ecrire(e08, "zzsans.dhsf", ["[masque]", "[diva]", "[/diva]"])])
        regles = open(os.path.join(SKILL, "reference", "rules-project.md"), encoding="utf-8").read()
        ligne = next((l for l in regles.splitlines() if l.startswith("| E08 ")), "")
        check("E1. E08 verifie la PRESENCE de [diva_base], pas sa place -- et la page le dit (elle annoncait "
              "« manquant en fin de fichier »)",
              "E08" not in {f["rule"] for f in constats(js_milieu)} and "E08" in {f["rule"] for f in constats(js_sans)}
              and "en fin de fichier |" not in ligne and "presence" in ligne, ligne)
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
