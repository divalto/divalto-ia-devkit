#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests executables de parse_compilation.py contre des logs de compilation xwin7.

Les fixtures (tests/fixtures/*.txt) reproduisent le FORMAT REEL de xwin7 (capture sur
un vrai projet puis anonymisee : noms/chemins generiques, marqueurs de format reels).
2 fixtures sont reconstruites : `interrompu_abandon_236.txt` (a partir des chaines verbatim de
l'issue) et `harness_implicites_seuls_561.txt` (combinaison de #561, pied repris de la capture).

Lancer :
    py compiling-diva-projects/tests/test_parse_compilation.py

Couvre aussi le perimetre reellement compile (`compiled_files`, #892) : les DEUX formes
de ligne -- avec et sans prefixe `[INFO]`, la seconde etant celle des logs produits par
l'IDE -- et le fait que l'ecart avec le resume reste CONSULTATIF (il n'inverse aucun
verdict, et il ne s'invente pas quand le resume ne porte aucun compteur).

Et la classification des erreurs HORS compilation (`info_other_errors_causes`) : le meme
signal `N ERREUR(S) autre(s)` recouvre des causes differentes, et le rapport NOMME
certaines d'entre elles (le fichier des chemins implicites du profil) mais pas toutes.
Les cas lisent les captures reelles qui l'ont montre, et la combinaison exacte de #561.

Une seconde liste, CONSTRUITS, porte des journaux ecrits par le test lui-meme : les formes
qu'aucune capture ne porte encore, mais que le code promet de traiter.

Exit 0 = tous les verdicts attendus ; exit 1 = au moins un ecart.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PARSER = os.path.join(HERE, "..", "scripts", "parse_compilation.py")
FIXTURES = os.path.join(HERE, "fixtures")

# Un fichier "compile" de plus de 2048 octets, stable et toujours present : sert de faux
# output valide pour les cas --check-outputs (le seuil est 2048B, 1024B = stub d'echec).
BIG_OUTPUT = os.path.abspath(PARSER)

# (fixture, args CLI supplementaires, exit attendu, assertions sur le JSON de sortie)
CASES = [
    ("build_ajour_success.txt", [], 0, {"success": True, "up_to_date": True}),
    ("buildall_success.txt", [], 0, {"success": True, "errors": 0}),
    ("echec_syntaxe.txt", [], 1, {"success": False, "min_errors": 1}),
    ("echec_mauvais_implicite_310.txt", [], 1, {"success": False, "other_errors": True}),
    ("echec_include_absent.txt", [], 1, {"success": False}),
    ("interrompu_ide.txt", [], 1, {"success": False, "build_incomplet": True}),
    ("interrompu_abandon_236.txt", [], 1, {"success": False, "build_incomplet": True}),

    # --- Regression : --check-outputs NE DOIT PAS surcharger le verdict ---
    # Le rattrapage est reserve au log REELLEMENT vide. Il rendait auparavant success:true
    # sur un build interrompu / un cas #310 sans ligne de resume (faux positif).
    ("interrompu_ide.txt", ["--check-outputs", BIG_OUTPUT], 1,
     {"success": False, "build_incomplet": True}),
    ("echec_mauvais_implicite_310.txt", ["--check-outputs", BIG_OUTPUT], 1,
     {"success": False, "other_errors": True}),
    ("echec_syntaxe.txt", ["--check-outputs", BIG_OUTPUT], 1, {"success": False}),
    # Cas legitime conserve : log vide + tous les outputs presents et valides = succes.
    ("log_vide.txt", ["--check-outputs", BIG_OUTPUT], 0, {"success": True}),
    # Log vide + output absent : diagnostic propre (jamais un traceback KeyError).
    ("log_vide.txt", ["--check-outputs", os.path.join(FIXTURES, "_absent.dhop")], 1,
     {"success": False}),

    # --- Regression : attribution du fichier source sur erreurs consecutives ---
    # Avant le fix, la 2e erreur heritait du fichier de la 1re (ligne precedente).
    ("deux_erreurs_fichiers.txt", [], 1,
     {"success": False, "source_files": ["premier.dhsp", "second.dhsp"]}),
    # Un nom DIVA peut contenir des ESPACES : il doit etre capture ENTIER.
    ("noms_avec_espaces.txt", [], 1,
     {"success": False, "source_files": ["gt_piece nouvellepiece.dhps"]}),
    # Une ligne de continuation " Fichier:... Erreur numero N" DECRIT l'erreur precedente :
    # elle ne doit PAS etre comptee comme une erreur de plus (compteur gonfle).
    ("erreur_avec_continuation.txt", [], 1,
     {"success": False, "exact_errors": 1, "source_files": ["monprojet.dhpt"]}),

    # --- #892 : perimetre reellement compile (`compiled_files`) ---
    # FORME A -- "[INFO]<chemin>  version : NNNN-NNN".
    # Et surtout : l'ecart avec le resume (2 fichiers nommes contre 3 annonces, sur une
    # capture REELLE) laisse `success` a True. L'ecart informe, il ne juge pas.
    ("buildall_success.txt", [], 0,
     {"success": True,
      "compiled_files": ["/specifs/monworkspace/sources/masource1.dhsq",
                         "/specifs/monworkspace/sources/monmasque.dhsf"],
      "ecart": {"fichiers_nommes": 2, "resume": 3}}),
    # FORME B -- le log produit par l'IDE ne porte AUCUN prefixe entre crochets. Une
    # extraction ancree sur "[INFO]" rend ici une liste VIDE alors que le log nomme
    # deux fichiers : c'est le cas qui distingue les deux formes.
    ("interrompu_ide.txt", [], 1,
     {"success": False, "build_incomplet": True,
      "compiled_files": ["/specifs/monworkspace/sources/masource1.dhsq",
                         "/specifs/monworkspace/sources/masource2.dhsq"],
      "no_ecart": True}),
    # Un rapport en ECHEC nomme quand meme ce qu'il a compile : la lecture porte sur le
    # log complet, pas sur le filtre des erreurs -- lequel ecarte les lignes [INFO],
    # c'est-a-dire exactement celles qui nomment les fichiers.
    ("echec_syntaxe.txt", [], 1,
     {"success": False,
      "compiled_files": ["/specifs/monworkspace/sources/monentite.dhsp"]}),
    # Resume SANS aucun compteur Diva=/Masques=/Sql=/Dictionnaires= : il n'y a RIEN a
    # confronter. Sans ce garde-fou, tout build incremental se verrait reprocher
    # "1 fichier nomme contre 0 annonce".
    ("deux_erreurs_fichiers.txt", [], 1,
     {"success": False, "compiled_files_count": 1, "no_ecart": True}),
    ("echec_include_absent.txt", [], 1,
     {"success": False, "compiled_files_count": 1, "no_ecart": True}),
    # Rien de nomme : la liste existe et elle est vide (contrat uniforme, pas d'absence).
    ("build_ajour_success.txt", [], 0,
     {"success": True, "compiled_files": [], "no_ecart": True}),
    ("log_vide.txt", [], 1, {"success": False, "compiled_files": []}),

    # --- Erreurs HORS compilation : la CAUSE, quand le rapport la nomme ---
    # Capture reelle du 2026-09-28 (harness pointe vers un fichier d'implicites absent) :
    # les deux lignes nomment le fichier des CHEMINS IMPLICITES du profil. Le verdict reste
    # un echec (Erreur(s)=100 de toute facon), et le message ne parle pas d'un objet absent.
    ("harness_implicites_absents.txt", [], 1,
     {"success": False, "other_errors": True,
      "causes": {"compteur": 1, "chemins_implicites": 2},
      # la cause ET la conduite : sans « verifier implicites= du profil », le message dit
      # ce qui manque sans dire quoi faire.
      "message_contient": ["CHEMINS IMPLICITES", "verifier implicites= du profil"],
      "message_exclut": ["OBJET du projet", "frequent"]}),
    # Capture reelle du 25/08 (#310) : la ligne nomme un fichier du projet, pas sa cause.
    # Le message ne l'invente pas : il dit que le rapport ne le dit pas, et ce qu'il faut
    # verifier d'abord (l'implicite actif).
    ("echec_mauvais_implicite_310.txt", [], 1,
     {"success": False, "causes": {"compteur": 1, "objet_absent": 1},
      "message_contient": ["le rapport ne dit pas pourquoi", "#310"],
      "message_exclut": ["(mauvais implicite actif :"]}),
    # #561, combinaison exacte (reconstruite, pied verbatim) : 0 erreur de compilation et
    # SEULEMENT le pied « chemins implicites ». Le verdict reste un echec -- decision
    # ecrite dans le SKILL.md : les chemins du profil n'ont pas ete charges, la compilation
    # n'a donc pas eu lieu dans l'environnement du projet --, mais la cause est NOMMEE.
    ("harness_implicites_seuls_561.txt", [], 1,
     {"success": False, "errors": 0,
      "causes": {"compteur": 1, "chemins_implicites": 2},
      "compiled_files_count": 1, "message_contient": ["CHEMINS IMPLICITES"]}),

    # --- `sera automatiquement recompile` : ce qui l'a fait entrer dans le plan ---
    # Capture reelle du 2026-09-28, `buildall` du PROJET : 68 fichiers nommes, 68 comptes.
    ("buildall_projet_commun_repris.txt", [], 0,
     {"success": True, "compiled_files_count": 68, "no_ecart": True,
      "auto_recompiled": ["/specifs/monworkspace/sources/moncommun.dhsp"]}),
    # Capture reelle du 2026-09-29, `buildall -sousproject` sur le nom STANDARD d'un
    # sous-projet surcharge : la ligne sort AUSSI sur un -sousproject, et le masque de
    # surcharge (declare dans la seule .dhps `u`) est compile.
    ("buildall_sousprojet_surcharge.txt", [], 0,
     {"success": True, "compiled_files_count": 5, "no_ecart": True,
      "compiled_files_contient": ["/specifs/monworkspace/sources/monmasqueu.dhsi"],
      "auto_recompiled": ["/specifs/monworkspace/sources/masource4.dhsp"]}),
]

# Journaux ecrits par le test (ISO-8859-1 + CRLF) : (nom, contenu, exit, assertions).
CONSTRUITS = [
    # Une ligne « absent ou inaccessible » d'une forme qu'aucune capture ne porte : le
    # parseur ne lui prete pas une cause qu'il ne reconnait pas. Elle bloque le verdict
    # comme les autres, mais sous `autre`, pas sous `objet_absent`.
    ("absent_forme_inconnue",
     "[TOTAL_ERRORS]0\r\n[INFO]\r\n========== Erreur(s)=0   Warning(s)=0 ==========\r\n"
     "\r\n\n1 ERREUR(S) autre(s) que des erreurs de compilation\r\n"
     "Fichier  /divalto/sys/licence.dat  absent ou inaccessible. Code=0x14\r\n", 1,
     {"success": False, "causes": {"compteur": 1, "autre": 1},
      "message_contient": ["cause non reconnue"]}),
    # Le discriminant ne tient pas a un espace : xwin7 double deja les blancs ailleurs dans
    # ces lignes (« Fichier  /divalto/... »).
    ("implicites_double_blanc",
     "[TOTAL_ERRORS]0\r\n========== Erreur(s)=0   Warning(s)=0 ==========\r\n\r\n\n"
     "1 ERREUR(S) autre(s) que des erreurs de compilation\r\n"
     "Ouverture du fichier des chemins  implicites Fichier  /divalto/sys/x.txt  absent ou "
     "inaccessible. Code=0x14\r\n", 1,
     {"success": False, "causes": {"compteur": 1, "chemins_implicites": 1}}),
    # Un nom DIVA porte couramment des espaces : l'annonce doit capturer le chemin ENTIER.
    ("recompile_auto_espaces",
     "[TOTAL_ERRORS]0\r\n"
     "[INFO]/specifs/mon workspace/sources/gt_piece commun.dhsp sera automatiquement "
     "recompil\xe9\r\n"
     "[INFO]</specifs/mon workspace/sources/gt_piece commun.dhsp>  version : 6.1-101a\r\n"
     "========== Erreur(s)=0   Warning(s)=0   Diva=1 ==========\r\n", 0,
     {"success": True, "auto_recompiled": ["/specifs/mon workspace/sources/gt_piece commun.dhsp"],
      "compiled_files": ["/specifs/mon workspace/sources/gt_piece commun.dhsp"]}),
    # Deux promesses de `extract_compiled_files` : seul le prefixe [INFO] (ou aucun) vaut
    # « compile », et un chemin annonce deux fois n'est compte qu'une fois.
    ("perimetre_prefixes_et_doublon",
     "[TOTAL_ERRORS]0\r\n"
     "[INFO]</src/a.dhsp>  version : 7.1-203c\r\n"
     "[WARNING]</src/b.dhsp>  version : 7.1-203c\r\n"
     "</src/a.dhsp>  version : 7.1-203c\r\n"
     "========== Erreur(s)=0   Warning(s)=1 ==========\r\n", 0,
     {"success": True, "compiled_files": ["/src/a.dhsp"]}),
]


def run(fixture, extra_args=()):
    chemin = fixture if os.path.isabs(fixture) else os.path.join(FIXTURES, fixture)
    r = subprocess.run(
        [sys.executable, PARSER, "--path", chemin] + list(extra_args),
        capture_output=True,
    )
    try:
        out = json.loads(r.stdout.decode("utf-8"))
    except Exception as e:
        out = {"_parse_error": str(e), "_stdout": r.stdout.decode("utf-8", "replace")[:200]}
    return r.returncode, out


def verifier(rc, o, want_exit, want):
    """Confronte une sortie du parseur aux attentes ; rend la liste des ecarts."""
    why = []
    if rc != want_exit:
        why.append(f"exit={rc} (attendu {want_exit})")
    if "success" in want and o.get("success") is not want["success"]:
        why.append(f"success={o.get('success')} (attendu {want['success']})")
    if want.get("up_to_date") and not o.get("up_to_date"):
        why.append("up_to_date manquant")
    if want.get("build_incomplet") and not o.get("build_incomplet"):
        why.append("build_incomplet manquant")
    if want.get("other_errors") and not o.get("other_errors"):
        why.append("other_errors manquant")
    if "errors" in want and o.get("summary", {}).get("errors") != want["errors"]:
        why.append(f"summary.errors={o.get('summary', {}).get('errors')} (attendu {want['errors']})")
    if "exact_errors" in want and len(o.get("errors", [])) != want["exact_errors"]:
        why.append(f"nb errors={len(o.get('errors', []))} (attendu exactement {want['exact_errors']})")
    if "min_errors" in want and len(o.get("errors", [])) < want["min_errors"]:
        why.append(f"nb errors={len(o.get('errors', []))} (attendu >= {want['min_errors']})")
    if "source_files" in want:
        got = [e.get("source_file") for e in o.get("errors", [])]
        if got != want["source_files"]:
            why.append(f"source_files={got} (attendu {want['source_files']})")
    # --- #892 : perimetre compile ---
    if "compiled_files" in want and o.get("compiled_files") != want["compiled_files"]:
        why.append(f"compiled_files={o.get('compiled_files')} "
                   f"(attendu {want['compiled_files']})")
    if "compiled_files_count" in want and \
            o.get("compiled_files_count") != want["compiled_files_count"]:
        why.append(f"compiled_files_count={o.get('compiled_files_count')} "
                   f"(attendu {want['compiled_files_count']})")
    for f in want.get("compiled_files_contient", []):
        if f not in (o.get("compiled_files") or []):
            why.append(f"{f} absent de compiled_files")
    # Invariant impose a TOUS les cas : le compte doit decrire la liste rendue.
    # Deux champs qui peuvent diverger en silence, c'est le defaut qu'on evite.
    if isinstance(o.get("compiled_files"), list) and \
            o.get("compiled_files_count") != len(o["compiled_files"]):
        why.append(f"compiled_files_count={o.get('compiled_files_count')} ne decrit pas "
                   f"la liste de {len(o['compiled_files'])} element(s)")
    if want.get("no_ecart") and "info_compiled_files_ecart" in o:
        why.append("info_compiled_files_ecart emis alors qu'il n'y a rien a confronter")
    if "ecart" in want:
        got_e = o.get("info_compiled_files_ecart")
        if not got_e:
            why.append("info_compiled_files_ecart manquant")
        else:
            for k, v in want["ecart"].items():
                if got_e.get(k) != v:
                    why.append(f"ecart.{k}={got_e.get(k)} (attendu {v})")
    # --- erreurs hors compilation : la classification EXACTE, cause par cause ---
    if "causes" in want:
        got_c = {k: len(v) for k, v in (o.get("info_other_errors_causes") or {}).items()}
        if got_c != want["causes"]:
            why.append(f"causes={got_c} (attendu {want['causes']})")
    message = (o.get("summary") or {}).get("message", "")
    for m in want.get("message_contient", []):
        if m not in message:
            why.append(f"message sans {m!r} : {message[:160]!r}")
    for m in want.get("message_exclut", []):
        if m in message:
            why.append(f"message porte {m!r} : {message[:160]!r}")
    # --- ce qui a fait entrer un fichier dans le plan de compilation ---
    if "auto_recompiled" in want and o.get("info_auto_recompiled") != want["auto_recompiled"]:
        why.append(f"info_auto_recompiled={o.get('info_auto_recompiled')} "
                   f"(attendu {want['auto_recompiled']})")
    return why


def main():
    failures = 0
    for fixture, extra, want_exit, want in CASES:
        rc, o = run(fixture, extra)
        why = verifier(rc, o, want_exit, want)
        label = fixture + (" " + " ".join(
            os.path.basename(a) if os.sep in a else a for a in extra) if extra else "")
        print(("OK   " if not why else "FAIL ") + label
              + ("" if not why else "  -> " + " ; ".join(why)))
        failures += bool(why)
    tmp = tempfile.mkdtemp(prefix="parse_construits_")
    try:
        for nom, contenu, want_exit, want in CONSTRUITS:
            chemin = os.path.join(tmp, nom + ".txt")
            with open(chemin, "wb") as f:
                f.write(contenu.encode("iso-8859-1"))
            rc, o = run(chemin)
            why = verifier(rc, o, want_exit, want)
            print(("OK   " if not why else "FAIL ") + "(construit) " + nom
                  + ("" if not why else "  -> " + " ; ".join(why)))
            failures += bool(why)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # ---- Le discriminant des erreurs hors compilation (#561) : les FORMES VOISINES. ----
    # Les fixtures gardent la forme exacte ; rien ne gardait qu'une ligne VOISINE reste ailleurs
    # (mutations mesurees : un motif elargi a 'implicites' seul, ou a
    # 'ouverture' seul, ou deux branches permutees, changeaient la sortie sans rien faire tomber).
    sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
    import parse_compilation as pc
    voisines = [
        ("implicites SANS 'chemins' : un fichier qui s'appelle 'mes implicites' est un objet absent",
         "Erreur ouverture du fichier /specifs/x/mes implicites.dhsp absent ou inaccessible. Code=0x14",
         "objet_absent"),
        ("'absent ou inaccessible' SANS 'erreur ouverture du fichier' : cause non devinee",
         "Le fichier /specifs/x/y.dhsp absent ou inaccessible. Code=0x14", "autre"),
        ("'erreur ouverture du fichier' SANS 'absent ou inaccessible' : cause non devinee",
         "Erreur ouverture du fichier /specifs/x/y.dhsp. Code=0x5", "autre"),
        ("les deux motifs a la fois : les chemins implicites l'emportent (le rapport NOMME le fichier)",
         "Erreur ouverture du fichier des chemins implicites Fichier /a/b.txt absent ou inaccessible",
         "chemins_implicites"),
        ("le compteur l'emporte sur tout autre motif de la meme ligne",
         "2 ERREUR(S) autre(s) que des erreurs de compilation : chemins implicites", "compteur"),
        ("la forme reelle du pied #561 reste 'chemins_implicites'",
         "Ouverture du fichier des chemins implicites Fichier /divalto/sys/impl.txt absent ou inaccessible. Code=0x14",
         "chemins_implicites"),
    ]
    for etiquette, ligne, attendu in voisines:
        obtenu = sorted(pc.classer_causes([ligne]))
        ok = obtenu == [attendu]
        print(("OK   " if ok else "FAIL ") + "(voisine) " + etiquette
              + ("" if ok else "  -> attendu %r, obtenu %r" % ([attendu], obtenu)))
        failures += not ok

    print()
    print("=== " + ("TOUS OK" if failures == 0 else f"{failures} ECHEC(S)") + " ===")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
