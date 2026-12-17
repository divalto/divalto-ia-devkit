#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les candidats d'un audit d'optimisation, et les marques `; devkit:` qui les ecartent.

Un audit du specifique avait classe en tete une duplication a 95 % entre deux modules et les
lectures SQL repetees d'un export : la duplication etait voulue (deux versions de licence), l'export
un jetable de reprise -- rien dans le code ne le disait (#1011). Decision : un outil liste des
candidats « a verifier » ; ce qui est qualifie se marque dans le source du partenaire par un
commentaire qui porte toujours le mot cle `devkit:`.

Les cas 1 a 2b rejouent #1011 ; 3 a 3d gardent ce que l'outil compte comme une lecture dans une
boucle ; D4 a D4c gardent les decisions (marques, mot cle unique, rien d'ecarte en silence).
Modules fabriques, noms neutres.

Lancer :
    py linting-diva-code/tests/test_audit_candidats.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
OUTIL = os.path.join(SKILL, "scripts", "audit_candidats.py")


def module(variante="", marques=(), lectures=()):
    """Un module de 30 lignes de calcul distinctes ; `variante` change une ligne (doublon a ~97 %)."""
    l = ["Procedure ZzTraite"] + list(marques) + ["BeginP"]
    l += ["   ZzValeur%02d = ZzCalcul(%d, ZzBase) & \"zz\"" % (i, i) for i in range(30)]
    if variante:
        l[-1] = "   ZzValeur29 = ZzAutreCalcul(%s)" % variante
    l += list(lectures) + ["EndP"]
    return l


BOUCLE_SELECT = ["   For ZzI = 1 To 10", "      ZZINDIVIDU.Where.PK(ZzI)", "      ZZINDIVIDU.Select()",
                 "   Next ZzI"]


# Pilote : la lecture d'un repertoire `zzillisible*` echoue (droits), comme sur un partage refuse.
PILOTE_ILLISIBLE = (
    "import os, sys\nsys.path.insert(0, sys.argv[1])\nimport audit_candidats\n"
    "vrai = os.scandir\n"
    "def faux(p='.'):\n"
    "    if os.path.basename(str(p)).startswith('zzillisible'):\n"
    "        raise PermissionError(13, 'acces refuse', str(p))\n"
    "    return vrai(p)\n"
    "os.scandir = faux\n"
    "sys.argv = ['audit_candidats.py'] + sys.argv[2:]\n"
    "raise SystemExit(audit_candidats.main())\n")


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


def ecrire(rep, nom, lignes):
    os.makedirs(rep, exist_ok=True)
    p = os.path.join(rep, nom)
    with open(p, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return p


def lancer(args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", OUTIL] + args, capture_output=True, env=env)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    return r.returncode, js, out, r.stderr.decode("utf-8", "replace")


def noms(paire):
    return sorted(os.path.basename(f) for f in paire["fichiers"])


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    base = tempfile.mkdtemp(prefix="audit_candidats_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    try:
        # --- 1. #1011 : la duplication a 95 % ------------------------------------------------
        r1 = os.path.join(base, "doublon")
        ecrire(r1, "zzmodulea.dhsp", module())
        ecrire(r1, "zzmodulea_n.dhsp", module("2"))
        code, js, _, err = lancer(["--path", r1])
        d = (js or {}).get("doublons", [])
        check("1. [#1011] deux modules identiques a ~97 % : un doublon candidat, code 0 (a verifier, pas une erreur)",
              code == 0 and len(d) == 1 and noms(d[0]) == ["zzmodulea.dhsp", "zzmodulea_n.dhsp"]
              and d[0]["similarite"] >= 0.9, "code=%s %s %s" % (code, d, err[-160:]))

        r1b = os.path.join(base, "doublon_voulu")
        ecrire(r1b, "zzmodulea.dhsp", module(marques=["; devkit: doublon-voulu de zzmodulea_n.dhsp"]))
        ecrire(r1b, "zzmodulea_n.dhsp", module("2", marques=["; devkit: doublon-voulu de zzmodulea.dhsp"]))
        _, js, _, _ = lancer(["--path", r1b])
        check("1b. [#1011] marque doublon-voulu dans les deux fichiers : la paire est ecartee, et comptee",
              js is not None and js["doublons"] == []
              and js["resume"]["ecartes_par_marque"]["doublon-voulu"] == 1, str(js and js["resume"]))

        r1c = os.path.join(base, "un_cote")
        ecrire(r1c, "zzmodulea.dhsp", module(marques=["; devkit: doublon-voulu de zzmodulea_n"]))
        ecrire(r1c, "zzmodulea_n.dhsp", module("2"))
        _, js, _, _ = lancer(["--path", r1c])
        d = (js or {}).get("doublons", [])
        check("1c. marque d'un seul cote (nom sans extension) : la paire reste, avec une note qui nomme l'autre fichier",
              len(d) == 1 and "zzmodulea_n.dhsp" in d[0].get("note", ""), str(d))

        # --- 2. #1011 : les lectures repetees d'un jetable --------------------------------------
        r2 = os.path.join(base, "export")
        ecrire(r2, "zzexport.dhsp", module(lectures=BOUCLE_SELECT))
        _, js, _, _ = lancer(["--path", r2])
        lec = (js or {}).get("lectures_en_boucle", [])
        check("2. [#1011] un Select dans une boucle For : lecture candidate, avec la boucle qui l'englobe",
              len(lec) == 1 and lec[0]["lecture"].lower() == "select" and lec[0]["boucle"]["context"].startswith("For"),
              str(lec))
        ecrire(r2, "zzexport.dhsp", module(marques=["; devkit: jetable"], lectures=BOUCLE_SELECT))
        _, js, _, _ = lancer(["--path", r2])
        check("2b. [#1011] module marque jetable : sa lecture est ecartee, et comptee",
              js is not None and js["lectures_en_boucle"] == []
              and js["resume"]["ecartes_par_marque"]["jetable"] == 1, str(js and js["resume"]))

        # --- 3. Ce qui compte comme une lecture dans une boucle ---------------------------------
        r3 = os.path.join(base, "lectures")
        ecrire(r3, "zzlectures.dhsp", [
            "Procedure ZzLit", "BeginP",
            "   ZZREC.Select()",                                          # hors boucle
            "   Do While ZZREC.ReaderNext(ZzId) <> 0",                    # l'iteration de la boucle
            "      ZZAUTRE.Where.Exists(ZzCle)",                          # une condition EXISTS
            "      ZZAUTRE.OrderBy.ParCode()",
            "      Seek_ZzVue(ZzVue_Loc, ZZREC.Code)",                    # lecture par Module Check
            "      ZzTexte = \"ZZX.Select()\"",                           # dans une chaine
            "      For ZzJ = 1 To ZZLIGNE.GetCount()",                     # borne, dans une boucle
            "      Next ZzJ",
            "   Wend",
            "   Repeat",
            "      ZzN = ZzN + 1",
            "   Until ZZTABLE.Exists()",                                  # a chaque tour
            "   For ZzK = 1 To ZZBORNE.GetCount()",                       # borne, hors boucle
            "   Next ZzK",
            "   Do While ZZPILE.Exists(ZzN)",                             # condition, a chaque tour
            "      ZzN = ZzN - 1",
            "   Wend",
            "EndP"])
        _, js, _, _ = lancer(["--path", r3])
        vues = sorted((c["line"], c["lecture"]) for c in (js or {}).get("lectures_en_boucle", []))
        check("3. lectures dans une boucle : Seek_<vue>, la condition d'un Do While ou d'un Until, la borne d'un For "
              "imbrique ; ni ReaderNext, ni une methode de .Where/.OrderBy, ni une chaine, ni une lecture hors boucle, "
              "ni la borne d'un For de premier niveau",
              vues == [(7, "Seek_ZzVue"), (9, "GetCount"), (14, "Exists"), (17, "Exists")], str(vues))

        r3b = os.path.join(base, "voulue")
        ecrire(r3b, "zzvoulue.dhsp", ["Procedure ZzLit", "BeginP", "   For ZzI = 1 To 3",
                                      ";DEVKIT :  Lecture-En-Boucle-Voulue",
                                      "      ZZCONTRAT.Select()",
                                      "      ZZAUTRE.Select()",
                                      "   Next ZzI", "EndP"])
        _, js, _, _ = lancer(["--path", r3b])
        vues = [c["line"] for c in (js or {}).get("lectures_en_boucle", [])]
        check("3b. la marque lecture-en-boucle-voulue (casse et espaces libres) ecarte la lecture qui la suit, pas la suivante",
              vues == [6] and js["resume"]["ecartes_par_marque"]["lecture-en-boucle-voulue"] == 1, str(vues))

        r3c = os.path.join(base, "module_check")
        ecrire(r3c, "zzmchk.dhsp", [
            "Public Function Int Give_ZZT(&ZZT, ZzCle)",                  # une definition
            "BeginF", "EndF",
            "Procedure ZzLit", "BeginP",
            "   For ZzI = 1 To 3",
            "      Give_ZZT(ZZT_Loc, ZzI)",                                # lecture par Module Check
            "      Find_ZZT(ZzCle, True, 0)",
            "      Select_Donnees_ZZT()",                                  # prefixe non retenu
            "   Next ZzI", "EndP"])
        _, js, _, _ = lancer(["--path", r3c])
        vues = sorted((c["line"], c["lecture"]) for c in (js or {}).get("lectures_en_boucle", []))
        check("3c. les fonctions d'acces d'un Module Check (Give_, Find_...) dans une boucle sont candidates ; ni leur "
              "definition, ni un prefixe qui nomme aussi des rappels (Select_)",
              vues == [(7, "Give_ZZT"), (8, "Find_ZZT")], str(vues))

        r3d = os.path.join(base, "masques")
        ecrire(r3d, "zzecranu.dhsf", ["[masque]", " lib=ZZT.Select()", "[diva]", "Procedure ZzP", "BeginP",
                                      "   Loop ZZR.ReaderNext(ZzId)", "      [ condition(ZzX) ]",
                                      "      Seek_ZzVue(ZzVue, ZZR.Code)",
                                      "   EndLoop", "EndP", "[/diva]", "[diva_base]", "Procedure ZzP", "BeginP",
                                      "   Loop ZZR.ReaderNext(ZzId)", "      Seek_ZzStd(ZzStd, ZZR.Code)",
                                      "   EndLoop", "EndP", "[/diva]"])
        ecrire(r3d, "zzecran_base.dhsf", ["[diva]", "Procedure ZzP", "BeginP", "   Loop ZZR.ReaderNext(ZzId)",
                                          "      Seek_ZzStd(ZzStd, ZZR.Code)", "   EndLoop", "EndP", "[/diva]"])
        _, js, _, _ = lancer(["--path", r3d])
        vues = [(os.path.basename(c["file"]), c["line"]) for c in (js or {}).get("lectures_en_boucle", [])]
        check("3d. dans un masque, seul le code [diva] est lu (pas [diva_base], copie du standard dans une surcharge) ; "
              "un compagnon _base n'est pas lu",
              vues == [("zzecranu.dhsf", 8)], str(vues))

        r1e = os.path.join(base, "groupe_jetable")
        ecrire(r1e, "zzaa_vieux.dhsp", module(marques=["; devkit: jetable"]))
        ecrire(r1e, "zzab_copie.dhsp", module())          # meme code, sans la marque
        ecrire(r1e, "zzbb_autre.dhsp", module("2"))
        _, js, _, _ = lancer(["--path", r1e])
        paires = sorted(noms(x) for x in (js or {}).get("doublons", []))
        check("1e. une copie jetable, premiere par ordre alphabetique, n'efface pas le doublon de l'autre copie avec "
              "son voisin", ["zzab_copie.dhsp", "zzbb_autre.dhsp"] in paires, str(paires))

        r1f = os.path.join(base, "deux_groupes")
        for k in range(3):
            ecrire(r1f, "zza%d.dhsp" % k, module(marques=["; devkit: doublon-voulu de zzb0.dhsp"]))
            ecrire(r1f, "zzb%d.dhsp" % k, module("2", marques=["; devkit: doublon-voulu de zza0.dhsp"]))
        _, js, _, _ = lancer(["--path", r1f])
        rapportes = [len(x["fichiers"]) for x in (js or {}).get("doublons", []) if "groupes" in x]
        voulus = (js or {}).get("resume", {}).get("ecartes_par_marque", {}).get("doublon-voulu")
        r1g = os.path.join(base, "quinze")
        for k in range(15):
            ecrire(r1g, "zza%02d.dhsp" % k, module())
            ecrire(r1g, "zzb%02d.dhsp" % k, module("2"))
        _, js15, _, _ = lancer(["--path", r1g])
        texte15 = lancer(["--path", r1g, "--format", "text"])[2]
        entrees = sorted((len(x["fichiers"]), "groupes" in x) for x in (js15 or {}).get("doublons", []))
        check("1f. deux groupes de copies voisins : UNE entree par couple (15 + 15 : deux groupes et un couple, pas "
              "225 paires), montree groupe contre groupe ; marque doublon-voulu au niveau du groupe -- chaque fichier "
              "nomme un fichier de l'autre groupe : le couple est ecarte",
              entrees == [(15, False), (15, False), (30, True)] and rapportes == [] and voulus == 1
              and "zza14.dhsp]  ~  [zzb00.dhsp" in texte15, "%s %s %s" % (entrees, rapportes, voulus))

        r3f = os.path.join(base, "marque_hors_diva")
        ecrire(r3f, "zzecr.dhsf", ["; devkit: jetable", "[masque]", "; devkit: doublon-voulu de zzx.dhsf", "[diva]",
                                   "Procedure ZzP", "BeginP", "   For ZzI = 1 To 3", "      Give_ZZC(ZZC, ZzI)",
                                   "   Next ZzI", "EndP", "[/diva]"])
        _, js, _, _ = lancer(["--path", r3f])
        hors = sorted(m["line"] for m in (js or {}).get("marques_non_reconnues", [])
                      if "bloc [diva]" in m.get("attendu", ""))
        check("3f. dans un masque, une marque hors du bloc [diva] est rapportee -- sans effet, pas ignoree en silence",
              hors == [1, 3] and [c["line"] for c in (js or {}).get("lectures_en_boucle", [])] == [8],
              "%s %s" % (hors, js and js["lectures_en_boucle"]))

        r3e = os.path.join(base, "marques_libres")
        ecrire(r3e, "zzlibre.dhsp", ["; devkit: jetable -- reprise de donnees, a supprimer en 2027",
                                     "Procedure ZzExport", "BeginP"] + BOUCLE_SELECT + ["EndP"])
        ecrire(r3e, "zzcomment.dhsp", ["Procedure ZzLit", "BeginP", "   For ZzI = 1 To 3",
                                       "; devkit: lecture-en-boucle-voulue",
                                       ";* les 3 contrats d'un salarie, pas plus",
                                       "",
                                       "      ZZCONTRAT.Select()", "   Next ZzI", "EndP"])
        ecrire(r3e, "zzdoubla.dhsp", module(marques=["; devkit: doublon-voulu de zzdoublb.dhsp (licence B)"]))
        ecrire(r3e, "zzdoublb.dhsp", module("2", marques=["; devkit: doublon-voulu de zzdoubla.dhsp, licence A"]))
        _, js, _, _ = lancer(["--path", r3e])
        r = (js or {}).get("resume", {})
        check("3e. une marque suivie d'un texte libre est reconnue ; des commentaires peuvent separer la marque de la lecture",
              r.get("lectures_en_boucle_candidates") == 0 and r.get("doublons_candidats") == 0
              and r.get("marques_non_reconnues") == 0
              and r.get("ecartes_par_marque") == {"doublon-voulu": 1, "jetable": 1, "lecture-en-boucle-voulue": 1},
              str(r))

        # `//` n'est pas un commentaire DIVA (seul `;` l'est, `;*` compris) : ce n'est pas une marque.
        r3g = os.path.join(base, "slash")
        ecrire(r3g, "zzslash.dhsp", ["// devkit: jetable", "Procedure ZzExport", "BeginP"] + BOUCLE_SELECT + ["EndP"])
        _, js, _, _ = lancer(["--path", r3g])
        r = (js or {}).get("resume", {})
        check("3g. une marque ecrite avec // n'en est pas une (seul ; ouvre un commentaire DIVA) : rapportee, sans effet",
              r.get("marques_non_reconnues") == 1 and r.get("lectures_en_boucle_candidates") == 1
              and r.get("ecartes_par_marque", {}).get("jetable") == 0, str(r))

        r1d = os.path.join(base, "copies")
        for k in range(21):
            ecrire(r1d, "zzcopie%02d.dhsp" % k, module())
        _, js, _, _ = lancer(["--path", r1d])
        d = (js or {}).get("doublons", [])
        r1d2 = os.path.join(base, "deux_copies")
        ecrire(r1d2, "zzcopiea.dhsp", module())
        ecrire(r1d2, "zzcopieb.dhsp", module())
        _, js2, _, _ = lancer(["--path", r1d2])
        d2 = (js2 or {}).get("doublons", [])
        check("1d. 21 copies identiques forment un groupe de 21 (une ligne portee par plus de 20 modules ne cachait plus "
              "rien) ; deux copies identiques, une seule entree",
              len(d) == 1 and d[0].get("copies_identiques") == 21 and len(d[0]["fichiers"]) == 21
              and len(d2) == 1 and d2[0].get("copies_identiques") == 2,
              str([(len(x["fichiers"]), x.get("copies_identiques")) for x in d + d2]))

        # --- D4. Decisions : marques devkit:, rien d'ecarte en silence -------------------------
        r4 = os.path.join(base, "inconnue")
        ecrire(r4, "zzmod.dhsp", module(marques=["; devkit: perenne", "   ZzX = 1 ; devkit: jetable"]))
        ecrire(r4, "zzecran_base.dhsf", ["[masque]"])
        ecrire(r4, "zzmod.dhsp.devkit.bak", module())
        ecrire(r4, ".zzcache.dhsp", module())
        code, js, _, _ = lancer(["--path", r4])
        inconnues = sorted(m["line"] for m in (js or {}).get("marques_non_reconnues", []))
        raisons = {os.path.basename(i["file"]): i["raison"] for i in (js or {}).get("ignores", [])}
        check("D4. une marque inconnue, ou posee apres du code, est rapportee -- jamais ignoree",
              inconnues == [2, 3], str(inconnues))
        check("D4b. rien d'ecarte en silence : compagnon, sauvegarde et fichier en . comptes avec leur raison",
              raisons == {"zzecran_base.dhsf": "compagnon de surcharge (copie du standard)",
                          "zzmod.dhsp.devkit.bak": "sauvegarde ou copie de travail",
                          ".zzcache.dhsp": "nom commencant par un point"}, str(raisons))
        os.makedirs(os.path.join(base, "sans_module"))
        sorties = [lancer(["--path", p]) for p in (os.path.join(base, "absent"),
                                                   ecrire(r4, "zznotes.txt", ["x"]),
                                                   os.path.join(base, "sans_module"))]
        # Le message de l'outil, pas seulement le code : un script absent sort aussi en 2.
        motifs = ("chemin introuvable", "un module .dhsp, un masque ou un repertoire est attendu",
                  "aucun source analysable")
        check("D4c. pas de verdict : chemin introuvable, fichier qui n'est pas un source, aucun source -> 2, avec la raison",
              all(s[0] == 2 and m in s[3] for s, m in zip(sorties, motifs)),
              str([(s[0], s[3][-80:]) for s in sorties]))
        r4e = os.path.join(base, "arbre")
        ecrire(r4e, "zzracine.dhsp", ["Procedure ZzP", "BeginP", "EndP"])
        ecrire(os.path.join(r4e, "sous"), "zzsous.dhsp", module(lectures=BOUCLE_SELECT))
        ecrire(os.path.join(r4e, "_back"), "zzexportu1.dhsp", module(lectures=BOUCLE_SELECT))
        ecrire(os.path.join(r4e, ".git"), "zzgit.dhsp", module(lectures=BOUCLE_SELECT))
        _, js_plat, _, _ = lancer(["--path", r4e])
        _, js_rec, _, _ = lancer(["--path", r4e, "--recursive"])
        lus = sorted(os.path.basename(c["file"]) for c in (js_rec or {}).get("lectures_en_boucle", []))
        non_parc = sorted(os.path.basename(d["dir"]) for d in (js_rec or {}).get("repertoires_non_parcourus", []))
        check("D4e. --recursive parcourt les sous-repertoires, jamais _back (sauvegardes Xwin) ni .git ; sans lui, ils sont comptes",
              lus == ["zzsous.dhsp"] and non_parc == [".git", "_back"]
              and (js_plat or {}).get("resume", {}).get("repertoires_non_parcourus") == 3, "%s %s" % (lus, non_parc))
        r4f = os.path.join(base, "liens")
        ecrire(r4f, "zzracine.dhsp", ["Procedure ZzP", "BeginP", "EndP"])
        ecrire(os.path.join(base, "ailleurs"), "zzailleurs.dhsp", module(lectures=BOUCLE_SELECT))
        ecrire(os.path.join(r4f, "zzillisible"), "zzcache.dhsp", module(lectures=BOUCLE_SELECT))
        lien = creer_jonction(os.path.join(base, "ailleurs"), os.path.join(r4f, "zzjonction"))
        pilote = os.path.join(base, "pilote.py")
        with open(pilote, "w", encoding="utf-8") as f:
            f.write(PILOTE_ILLISIBLE)
        r = subprocess.run([sys.executable, "-B", pilote, os.path.dirname(OUTIL), "--path", r4f, "--recursive"],
                           capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        js = json.loads(r.stdout.decode("utf-8")) if r.stdout.strip() else {}
        echoues = [(os.path.basename(e["file"]), e["raison"].split(" :")[0]) for e in js.get("en_echec", [])]
        non_suivis = [os.path.basename(d["dir"]) for d in js.get("repertoires_non_parcourus", [])
                      if d["raison"].startswith("lien")]
        lus = [os.path.basename(c["file"]) for c in js.get("lectures_en_boucle", [])]
        check("D4f. un repertoire illisible est en echec (pas saute en silence) ; un lien ou une jonction n'est pas suivi, il est compte",
              lien and echoues == [("zzillisible", "repertoire illisible")] and non_suivis == ["zzjonction"]
              and lus == [], "lien=%s %s %s %s %s" % (lien, echoues, non_suivis, lus, r.stderr[-200:]))
        page = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        check("D4d. la page documente les trois marques, toujours avec le mot cle devkit:",
              all(m in page for m in ("; devkit: doublon-voulu de <autre fichier>", "; devkit: jetable",
                                      "; devkit: lecture-en-boucle-voulue"))
              and "**chacun** des fichiers du doublon" in page and "audit_candidats.py" in page)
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
