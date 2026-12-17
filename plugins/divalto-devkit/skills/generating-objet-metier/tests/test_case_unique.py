#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SwitchString FieldCod : jamais deux fois la meme valeur de Case (#876).

Le modele ecrit `case "DOS"` en dur, puis `case "<CHAMP CLE>"` et `case "<CHAMP LIBELLE>"`. SwitchString
refuse une valeur repetee a la compilation (#876). Avant correctif, un champ cle nomme `Dos`,
ou un libelle egal au champ cle, donnait un source genere avec le code 0 et `conforme: true` -- qui ne
compile pas.

Regle : un champ cle `Dos` est legitime (un complement specifique au dossier). Le
generateur ne le refuse pas ; il n'ecrit pas `Dos` deux fois -- ni dans le SwitchString, ni dans la cle,
ni dans la chaine de reservation --, sur le modele des objets metier du standard dont la cle est `Dos`
(SOC, SOCAFR, SOCCEA : `case 'DOS'` une fois, `FReturn([soc.Dos])`, `dos = soc.dos` puis
`chres = [ Formater_Res(...) dos ]`). Un libelle qui porte le nom du champ cle ou de `Dos`, lui, est
refuse : code 1, rien n'est ecrit.

S'y ajoute le module de controle des cibles FK (`--fk`), LU dans les sources (`--search-dir`), dans un
dossier de modules fabrique (petits `.dhsp` ISO-8859-1) : le generateur ne connait plus aucune table de
cibles. Cas 6 : `c3` (minuscules) -> `cctmchkc3.dhop`, la caisse -> `pvtmchkpar.dhop` ; une cible
qu'aucun module ne porte (C6, C7, C9) ne recoit ni Module ni appel (le compilateur refuse Find_C6), et
la sortie le dit, une fois par cible.
Et (cas 7) une cible sans fonction de libelle (libelle a blanc, jamais un appel inexistant) ou dont la
recherche a plusieurs parametres sans valeur par defaut : la sortie le dit.
Et (cas 8) une cible dont le module n'a aucune recherche publique : aucun appel, la sortie le dit.
Et (cas 9) `C3REV` -> `cctmchkc3rev.dhop` ; une cible inexistante (T999) -> ni Module ni appel, un
avertissement ; le temoin T013 sans avertissement. Et (cas 10) `--fk` sans `--search-dir`, ou un
`--search-dir` qui n'est pas un dossier : refus, code 2, rien n'est ecrit ; sans `--fk`, `--search-dir`
n'est pas demande. Et (cas 11) `context=true` seulement si la `Find_<cible>` lue porte ce parametre. Et
(cas 12) des FK passees dans les jetons JSON sans `--fk` : celle qui n'a pas de module n'a ni Module ni
appel, et la sortie le dit.

Lancer :
    py generating-objet-metier/tests/test_case_unique.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.abspath(os.path.join(HERE, "..", "scripts", "generate_mchk.py"))
BASE = ["--params", "--domaine", "Retail", "--entite", "FamZz", "--table", "RtlZzFam",
        "--description", "Essai", "--ce", "Ce1,5", "--msg-non-trouve", "1"]


def lancer(rep, sortie, *args):
    r = subprocess.run([sys.executable, "-B", GEN] + BASE + list(args) + ["--output", sortie],
                       capture_output=True, cwd=rep, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, r.stderr.decode("utf-8", "replace")


def lire(p):
    return open(p, "rb").read().decode("iso-8859-1")


# Modules de controle fabriques : la forme des declarations du standard (parametres sans defaut lus sur les
# lignes qui suivent l'en-tete, `Get_T013_lib` sans parentheses), aux noms de cibles du standard.
FABRIQUES = {
    "cctmchkc3.dhsp": [
        "Public function int Find_C3(&cpt, nonvide, context)", "1\tcpt\t\tA", "1\tnonvide\t\t1,0 = false",
        "1\tcontext\t\t1,0 = false\t; contexte", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_C3_Lib", "beginf", "\tfreturn(' ')", "endf"],
    "cctmchkc3rev.dhsp": [
        "Public function int Find_c3rev(&cpt,etb ,allcolumns,context)", "1 \t\tCpt \t\t>CCFDD.dhsd Cpt",
        "1 \t\tEtb \t\t>CCFDD.dhsd Etb = ' '", "1\t\tallcolumns\t\t1,0 = false", "1\t\tcontext\t\t1,0 = false",
        "beginf", "\tfreturn(0)", "endf", "Public Function char Get_C3REV_Lib(cpt)", "beginf", "\tfreturn(' ')",
        "endf"],
    "gttmchkt013.dhsp": [
        "Public function int Find_T013 (&Pay,allcolumns,context)", "1 \t\tPay \t\t\t\t>GTFDD.dhsd Pay",
        "1\t\tallcolumns\t\t1,0 = false", "1     context           1,0 = false    ; context true/false", "beginf",
        "\tfreturn(0)", "endf", "Public function char Get_T013_lib", "beginf", "\tfreturn(' ')", "endf"],
    "gttmchkt027.dhsp": [
        "Public function int Find_T027(&blmod)", "1\tblmod\t\tA", "beginf", "\tfreturn(0)", "endf",
        ";Public function char Get_T027_Lib", "beginf", "\tfreturn(' ')", "endf"],
    "gttmchkt108.dhsp": ["Function int Find_T108(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf"],
    "cctmchkc5.dhsp": [
        "Public function int Find_C5(axeNo, axeL,", "\tnonVide, context)", "1\taxeNo\t\t1,0", "1\taxeL\t\tA",
        "1\tnonVide\t\t1,0", "1\tcontext\t\t1,0 = false", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_C5_Lib", "beginf", "\tfreturn(' ')", "endf"],
    "pvtmchkpar.dhsp": [
        "Public function int Find_PAR(&caisse)", "1\tcaisse\t\tA", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_PAR_Lib", "beginf", "\tfreturn(' ')", "endf"],
    "gttmchksansctx.dhsp": [
        "Public function int Find_SANSCTX(&cod, allcolumns)", "1\tcod\t\tA", "1\tallcolumns\t\t1,0 = false",
        "beginf", "\tfreturn(0)", "endf", "Public function char Get_SANSCTX_Lib", "beginf", "\tfreturn(' ')", "endf"],
}


def fabriquer_modules(rep):
    modules = os.path.join(rep, "modules")
    os.makedirs(modules, exist_ok=True)
    for nom, lignes in FABRIQUES.items():
        with open(os.path.join(modules, nom), "wb") as fh:
            fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return modules


def cases_fieldcod(t):
    bloc = t.split("SwitchString FieldCod", 1)[1].split("endswitch", 1)[0]
    return re.findall(r'case\s+"([^"]*)"', bloc)


def corps(t, entete):
    """Les lignes entre `beginf` et `endf` de la fonction dont l'en-tete contient `entete`."""
    debut = t.index(entete)
    b = t.index("beginf", debut)
    return t[b + len("beginf"): t.index("endf", b)]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    rep = tempfile.mkdtemp(prefix="zzmchk_")
    echecs = []

    def cas(titre, ok, detail=""):
        print(("  OK   " if ok else "  ECHEC ") + titre + ("" if ok else "\n         " + detail[:300]))
        if not ok:
            echecs.append(titre)

    try:
        # 1. decision : un champ cle Dos est genere, Dos n'est ecrit qu'une fois
        code, err = lancer(rep, "zzdos.dhsp", "--champ-cle", "Dos")
        p = os.path.join(rep, "zzdos.dhsp")
        ecrit = os.path.exists(p)
        cas("1. decision -- champ cle Dos : genere (code 0, fichier ecrit)", code == 0 and ecrit,
            "code %s, ecrit %s, %s" % (code, ecrit, err[-200:]))
        t = lire(p) if ecrit else ""
        vals = cases_fieldcod(t) if ecrit else []
        cas("1b. champ cle Dos : un seul case \"DOS\" dans SwitchString FieldCod (refus a la compilation sinon)",
            vals.count("DOS") == 1, "Case %s" % vals)
        cle = corps(t, "function char Get_rtlzzfam_Key") if ecrit else ""
        cas("1c. champ cle Dos : la cle est [rtlzzfam.Dos], Dos une seule fois",
            "FReturn([rtlzzfam.Dos])" in cle, cle.strip())
        res = corps(t, "function char Get_rtlzzfam_Reservation") if ecrit else ""
        cas("1d. champ cle Dos : la chaine de reservation porte un seul Dos (forme du standard)",
            "dos = rtlzzfam.dos" in res and "chres = [ Formater_Res('RTTB') Dos ]" in res
            and "Mz.dos" not in res, res.strip())

        # 2 et 3. #876 : un libelle au nom du champ cle ou de Dos -- refus, rien n'est ecrit
        for num, titre, args in [
            (2, "#876 -- libelle egal au champ cle", ["--champ-cle", "ZzCod", "--champ-libelle", "ZzCod"]),
            (3, "#876 -- libelle nomme Dos", ["--champ-cle", "ZzCod", "--champ-libelle", "Dos"]),
        ]:
            sortie = "zz%d.dhsp" % num
            code, err = lancer(rep, sortie, *args)
            ecrit = os.path.exists(os.path.join(rep, sortie))
            # le message dit le refus a la compilation, sans le numero d'erreur rapporte (non reproduit)
            cas("%d. %s : refus (code 1, refus a la compilation dit, sans numero d'erreur rapporte), rien "
                "n'est ecrit" % (num, titre),
                code == 1 and "refusee a la compilation" in err and "268" not in err and not ecrit,
                "code %s, ecrit %s, %s" % (code, ecrit, err[-200:]))

        # 4. temoin : le cas nominal n'a pas change
        code, err = lancer(rep, "zz4.dhsp", "--champ-cle", "ZzCod")
        t = lire(os.path.join(rep, "zz4.dhsp")) if code == 0 else ""
        vals = cases_fieldcod(t) if t else []
        cas("4. temoin -- cas nominal : Case distincts, cle et reservation a Dos + champ cle",
            code == 0 and vals == ["DOS", "ZZCOD", "LIBELLE"]
            and "FReturn([rtlzzfam.Dos rtlzzfam.ZzCod])" in t
            and "chres = [ Formater_Res('RTTB') Mz.dos  rtlzzfam.ZzCod ]" in t,
            "code %s, Case %s, %s" % (code, vals, err[-200:]))
        # 5. la page du skill le dit
        page = open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read()
        cas("5. SKILL.md : le refus du libelle et l'acceptation d'un champ cle Dos sont ecrits",
            "refuse un libelle qui porte le nom du champ cle ou de `Dos`" in page
            and "un champ cle `Dos` est accepte" in page, "")
        # Le module de controle de chaque cible FK se lit dans un dossier de modules fabrique
        modules = fabriquer_modules(rep)
        sd = ["--search-dir", modules]

        def generer(sortie, *fks, avec_sd=True):
            r = subprocess.run([sys.executable, "-B", GEN] + BASE
                               + ["--champ-cle", "ZzCod"] + [a for fk in fks for a in ("--fk", fk)]
                               + (sd if avec_sd else []) + ["--output", sortie],
                               capture_output=True, cwd=rep, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
            js = json.loads(out[out.index("{"):]) if r.returncode == 0 and "{" in out else {}
            t = lire(os.path.join(rep, sortie)) if r.returncode == 0 else ""
            return r.returncode, js, t, err

        sk = " ".join(open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read().split())
        # 6. le module de controle d'une cible FK : celui que les sources donnent, jamais un nom invente
        code, js, t, err = generer("zzfk.dhsp", "ZzCpt:c3", "ZzCaisse:PAR", "ZzAna:C6", "ZzAnaSept:C7", "ZzAnaNeuf:C9")
        modules_ecrits = {m.lower() for m in re.findall(r'(?im)^\s*Module\s+"([^"]+)"', t)}
        inventes = sorted(m for m in modules_ecrits if re.match(r"(gttmchk(c\d|par)|cctmchkc[679])\.dhop$", m))
        av = js.get("avertissements") or []
        m6 = re.search(r"Public function int Check_\w+_Field_ZzAna\(", t)
        c6 = t[m6.start():] if m6 else ""
        cas("6. --fk, module lu dans les sources : c3 (minuscules) -> cctmchkc3.dhop et Find_C3, PAR -> pvtmchkpar.dhop ; "
            "C6, C7, C9, qu'aucun module ne porte : ni Module ni appel (Find_C6 et Get_C6_Lib sont refuses a la "
            "compilation), Check_ rend 0, un avertissement par cible qui la nomme avec le dossier lu (stderr et "
            "`avertissements`) ; SKILL.md le dit",
            code == 0 and {"cctmchkc3.dhop", "pvtmchkpar.dhop"} <= modules_ecrits and not inventes
            and "Find_C3(RTLZZFAM.ZzCpt" in t and "Find_c3" not in t
            and len([a for a in av if "aucun module de controle ne porte la cible" in a]) == 3
            and len([a for a in av if "C6" in a]) == 1 and all(modules in a for a in av)
            and all(any("aucun module de controle ne porte la cible %s" % c in a for a in av)
                    and "cible %s" % c in err and "Find_%s" % c not in t and "Get_%s_Lib" % c not in t
                    for c in ("C6", "C7", "C9"))
            and "freturn(0)" in c6[:c6.find("endf")]
            and "`--search-dir REP` (repetable) est **obligatoire avec `--fk`**" in sk
            and "`pvtmchkpar.dhop` (caisse)" in sk and "ni import Module ni appel" in sk,
            "code %s, modules %s, inventes %s, avertissements %s, %s" % (
                code, sorted(modules_ecrits), inventes, av, err[-200:]))
        # 7. une cible sans fonction de libelle, une recherche a plusieurs parametres, et un temoin
        code, js, t, err = generer("zzlib.dhsp", "ZzTr:T027", "ZzAxe:C5", "ZzPays:T013")
        av = js.get("avertissements") or []
        cas("7. --fk : T027, sans fonction de libelle (commentee) -> aucun appel Get_T027_Lib (procedure _Lib gardee, "
            "libelle a blanc) et un avertissement ; C5 (trois parametres sans defaut, en-tete sur deux lignes) -> "
            "avertissement d'arite, l'appel ne compile pas en l'etat ; T013 (temoin) -> Get_T013_Lib, rien a dire",
            code == 0 and "Get_T027_Lib" not in t and "Check_RTLZZFAM_Field_ZzTr_Lib" in t
            and "Lib = Get_T013_Lib" in t and any("cible T027" in a and "libelle" in a for a in av)
            and any("Find_C5 attend 3 parametres (axeNo, axeL, nonVide)" in a and "ne compile pas" in a for a in av)
            and not [a for a in av if "T013" in a] and "cible T027" in err
            and "Lib = None" not in t and "aucune fonction de libelle livree" in t
            and "ou libelle a blanc si le module de la cible n'en a pas" in sk and "qui attend plus d'un parametre" in sk,
            "code %s, Get_T027_Lib ecrit %s, avertissements %s, %s" % (code, "Get_T027_Lib" in t, av, err[-200:]))
        # 8. une cible sans recherche publique, et un temoin
        code, js, t, err = generer("zzfind.dhsp", "ZzZz:T108", "ZzPays:T013")
        av = js.get("avertissements") or []
        cas("8. --fk : T108, sans recherche publique -> aucun appel Find_T108 (la procedure Check_ rend 0 et le dit) et un "
            "avertissement ; T013 (temoin) -> Find_T013, rien a dire",
            code == 0 and "Find_T108" not in t and "aucune fonction de recherche livree pour T108" in t
            and "freturn(Find_T013(RTLZZFAM.ZzPays, context=true))" in t
            and any("cible T108" in a and "recherche" in a for a in av) and not [a for a in av if "T013" in a]
            and "cible T108" in err and "ou existence non controlee si le module n'en a pas" in sk,
            "code %s, Find_T108 ecrit %s, avertissements %s, %s" % (code, "Find_T108" in t, av, err[-200:]))
        # 9. une cible d'une autre famille, une cible inexistante, et le temoin
        code, js, t, err = generer("zzautres.dhsp", "ZzRev:C3REV", "ZzZz:T999", "ZzPays:T013")
        modules_ecrits = sorted(m.lower() for m in re.findall(r'(?im)^\s*Module\s+"([^"]+)"', t) if "tmchk" in m.lower()
                                and "tmchk000" not in m.lower())
        av = js.get("avertissements") or []
        cas("9. --fk : C3REV -> cctmchkc3rev.dhop (Find_c3rev en minuscules dans son source) ; T999, qu'aucun module ne "
            "porte -> ni Module ni appel, un avertissement ; T013 (temoin, Get_T013_lib sans parentheses) -> "
            "gttmchkt013.dhop et ses deux appels, aucun avertissement",
            code == 0 and modules_ecrits == ["cctmchkc3rev.dhop", "gttmchkt013.dhop"]
            and "Find_C3REV(RTLZZFAM.ZzRev" in t and "Lib = Get_C3REV_Lib" in t
            and "Find_T999" not in t and "Get_T999_Lib" not in t and "tmchkt999" not in t.lower()
            and "Find_T013(RTLZZFAM.ZzPays" in t and "Lib = Get_T013_Lib" in t
            and len(av) == 1 and "aucun module de controle ne porte la cible T999" in av[0] and modules in av[0],
            "code %s, modules %s, avertissements %s, %s" % (code, modules_ecrits, av, err[-200:]))
        # 10. --fk sans --search-dir : refus ; sans --fk, l'option n'est pas demandee
        code, _, _, err = generer("zzsanssd.dhsp", "ZzPays:T013", avec_sd=False)
        code_nominal, _, _, _ = generer("zzsansfk.dhsp", avec_sd=False)
        r = subprocess.run([sys.executable, "-B", GEN] + BASE + ["--champ-cle", "ZzCod", "--fk", "ZzPays:T013",
                                                                 "--search-dir", os.path.join(rep, "absent"),
                                                                 "--output", "zzpasdossier.dhsp"],
                           capture_output=True, cwd=rep, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        err_dossier = r.stderr.decode("utf-8", "replace")
        cas("10. --fk sans --search-dir : refus (code 2, le message dit quoi passer), rien n'est ecrit ; un --search-dir "
            "qui n'est pas un dossier : refus (code 2), rien n'est ecrit ; sans --fk, --search-dir n'est pas demande "
            "(code 0)",
            code == 2 and "--search-dir" in err and "sources du standard" in err
            and not os.path.exists(os.path.join(rep, "zzsanssd.dhsp")) and code_nominal == 0
            and r.returncode == 2 and "n'est pas un dossier" in err_dossier
            and not os.path.exists(os.path.join(rep, "zzpasdossier.dhsp")),
            "code %s, sans --fk %s, pas un dossier %s, %s | %s" % (code, code_nominal, r.returncode, err[-200:],
                                                                    err_dossier[-200:]))
        # 11. context=true seulement si la Find_ lue porte un parametre context
        code, js, t, err = generer("zzctx.dhsp", "ZzSc:SansCtx", "ZzPays:T013", "ZzAxe:C5")
        cas("11. --fk : Find_SANSCTX (&cod, allcolumns) appelee sans context=true ; T013 et C5 (context sur la seconde "
            "ligne de l'en-tete) avec",
            code == 0 and "freturn(Find_SANSCTX(RTLZZFAM.ZzSc))" in t
            and "freturn(Find_T013(RTLZZFAM.ZzPays, context=true))" in t
            and "freturn(Find_C5(RTLZZFAM.ZzAxe, context=true))" in t,
            "code %s, %s" % (code, re.findall(r"freturn\(Find_\w+\([^\n]*", t)))
        # 12. FK passees dans les jetons JSON, sans --fk : une FK sans module n'a ni Module ni appel, et la sortie le dit
        sys.dont_write_bytecode = True
        sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
        from _naming import compute_names
        jetons, erreur = compute_names(domaine="Retail", entite="FamZz", table_sql="RtlZzFam", champ_cle="ZzCod",
                                       description="Essai")
        sys.path.pop(0)
        jetons["fks"] = [{"champ": "ZzSans", "target": "T013", "find_fn": "Find_T013", "get_lib_fn": "Get_T013_Lib"},
                         {"champ": "ZzAvec", "target": "T007", "module_dhop": "gttmchkt007.dhop",
                          "find_fn": "Find_T007", "get_lib_fn": "Get_T007_Lib"}]
        chemin_jetons = os.path.join(rep, "jetons.json")
        with open(chemin_jetons, "w", encoding="utf-8") as fh:
            json.dump(jetons, fh)
        sorties = {}
        for mode in ("--file", "--stdin"):
            sortie = "zzjetons%s.dhsp" % mode.strip("-")
            r = subprocess.run([sys.executable, "-B", GEN, mode] + ([chemin_jetons] if mode == "--file" else [])
                               + ["--ce", "Ce1,5", "--msg-non-trouve", "1", "--output", sortie],
                               input=json.dumps(jetons).encode("utf-8") if mode == "--stdin" else None,
                               capture_output=True, cwd=rep, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            out = r.stdout.decode("utf-8", "replace")
            js = json.loads(out[out.index("{"):]) if r.returncode == 0 and "{" in out else {}
            t = lire(os.path.join(rep, sortie)) if r.returncode == 0 else ""
            sorties[mode] = (r.returncode, js.get("avertissements") or [], t, r.stderr.decode("utf-8", "replace"))
        cas("12. FK passees en jetons JSON sans --fk (--file, puis --stdin) : la FK sans module de controle n'a ni Module "
            "ni appel, un avertissement par FK qui dit de passer --fk et --search-dir ; la FK qui porte son module est "
            "ecrite telle quelle, sans avertissement",
            not erreur and all(
                c == 0 and len(av) == 1 and "FK passee en jetons sans module de controle (champ ZzSans" in av[0]
                and "passer --fk et --search-dir" in av[0] and "Find_T013" not in t and "Get_T013_Lib" not in t
                and 'Module   "gttmchkt007.dhop"' in t and "Find_T007(RTLZZFAM.ZzAvec" in t
                for c, av, t, _ in sorties.values()),
            "%s" % {k: (v[0], v[1], v[3][-200:]) for k, v in sorties.items()})


    finally:
        shutil.rmtree(rep, ignore_errors=True)
    print("\nBILAN : tous les cas passent" if not echecs else "\nBILAN : %d cas en ECHEC" % len(echecs))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
