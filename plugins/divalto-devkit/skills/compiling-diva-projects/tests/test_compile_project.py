#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests executables de compile_project.py (aucun xwin7 requis).

Deux niveaux, tous deux hors poste Divalto :
  - fonctions pures importees (parse_util, resolve_user, parse_profiles, generate_ps1) ;
  - CLI en `--no-execute` / `--list-profiles`, qui s'arrete AVANT de lancer xwin7.

Les `.dhpt` sont fabriques dans un dossier temporaire (ISO-8859-1 + CRLF) : rien n'est
ecrit dans le depot, et aucun binaire Divalto n'est requis.

Quelques cas lancent reellement le `.ps1` genere. Deux substituts de xwin7, sans poste Divalto :
  - un `--xwin7-path` qui n'existe pas : Start-Process echoue, xwin7 ne demarre pas ;
  - un FAUX xwin7 (`xwin7.cmd` fabrique dans le dossier temporaire, qui delegue a un petit
    script Python) : il est reellement lance par le `.ps1`, recoit les memes arguments que
    xwin7, et fait ce que le cas lui demande -- copier un rapport sur `-output`, ou ne rien
    ecrire, avec le code de sortie choisi.
Le second est ce qui permet de distinguer un rapport ECRIT PAR CETTE COMPILATION d'un
fichier laisse la par une passe precedente : un rapport depose a la main avant le
lancement n'est plus lu comme le resultat de la compilation.

Le faux xwin7 imite ce qui a ete MESURE du vrai : il ecrit le nom du log en minuscules
(`Casse_Test.txt` demande -> `casse_test.txt` sur le disque, mesure du 2026-09-29). Et un
« ecrivain tiers » (un fil du test) sait ecrire le log pendant la compilation, avant ou apres
la fin du faux xwin7 : c'est ce qui rend testables l'attente du log et la seconde barriere
(un rapport frais alors que xwin7 n'a pas demarre).

Lancer :
    py compiling-diva-projects/tests/test_compile_project.py

Exit 0 = tous les comportements attendus ; exit 1 = au moins un ecart.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
SCRIPT = os.path.join(SCRIPTS, "compile_project.py")
sys.path.insert(0, SCRIPTS)

import compile_project as cp          # noqa: E402
import parse_compilation              # noqa: E402

PROFIL_ACCENT = "d\xe9veloppement"     # 'developpement' avec e accent aigu


def write_iso(path, text):
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1")
    with open(path, "wb") as f:
        f.write(data)


def dhpt(profils, util=None):
    # Un projet SPECIFIQUE (un `repobjet` dans ses profils) : un projet standard -- en-tete
    # xwin-projet sans repobjet -- est refuse, il ne se recompile jamais.
    out = ["xwin-projet        2.0", "[general]", 'nom="projet test"']
    if util:
        out.append('util="' + util + '"')
    out.append("[profildefaut]")
    for p in profils:
        out += ["[profil]", 'nom="' + p + '"', 'implicites="impl.txt"', 'repobjet="/specifs/zz/objets"']
    out += ["[sousprojets]", "[autres]", ""]
    return "\n".join(out)


def run(args, env=None):
    # timeout : certains cas lancent reellement le .ps1 (avec un xwin7 inexistant ou faux).
    # Une suite qui se bloque coute plus cher qu'une suite qui echoue.
    r = subprocess.run([sys.executable, SCRIPT] + args, capture_output=True, timeout=180,
                       env=env)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except Exception:
        js = None
    return r.returncode, js, out + err


# Le faux xwin7 : il lit ses consignes dans l'environnement, que le .ps1 lui transmet.
#   FAUX_XWIN7_MODELE      : fichier a copier sur -output (absent = n'ecrit RIEN) ;
#   FAUX_XWIN7_CODE        : son code de sortie ;
#   FAUX_XWIN7_TRACE       : fichier ou consigner les arguments recus (JSON) ;
#   FAUX_XWIN7_GARDER_DATE : 1 = remettre au log la date qu'il avait avant l'ecriture ;
#   FAUX_XWIN7_FIN         : fichier temoin ecrit juste avant de sortir.
# Comme xwin7 (mesure du 2026-09-29), il ecrit le NOM du log en minuscules.
FAUX_XWIN7_PY = (
    "import json, os, shutil, sys\n"
    "args = sys.argv[1:]\n"
    "trace = os.environ.get('FAUX_XWIN7_TRACE')\n"
    "if trace:\n"
    "    with open(trace, 'w', encoding='utf-8') as f:\n"
    "        json.dump(args, f)\n"
    "sortie = None\n"
    "for i, a in enumerate(args):\n"
    "    if a.lower() == '-output' and i + 1 < len(args):\n"
    "        sortie = args[i + 1]\n"
    "if sortie:\n"
    "    sortie = os.path.join(os.path.dirname(sortie), os.path.basename(sortie).lower())\n"
    "modele = os.environ.get('FAUX_XWIN7_MODELE')\n"
    "if sortie and modele:\n"
    "    avant = os.stat(sortie) if os.path.exists(sortie) else None\n"
    "    shutil.copyfile(modele, sortie)\n"
    "    if avant is not None and os.environ.get('FAUX_XWIN7_GARDER_DATE') == '1':\n"
    "        os.utime(sortie, ns=(avant.st_atime_ns, avant.st_mtime_ns))\n"
    "fin = os.environ.get('FAUX_XWIN7_FIN')\n"
    "if fin:\n"
    "    open(fin, 'w').close()\n"
    "sys.exit(int(os.environ.get('FAUX_XWIN7_CODE', '0')))\n"
)


def fabriquer_faux_xwin7(dossier):
    """Pose `xwin7.cmd` (+ son script Python) dans `dossier` ; rend le chemin du `.cmd`."""
    os.makedirs(dossier, exist_ok=True)
    py = os.path.join(dossier, "faux_xwin7.py")
    with open(py, "w", encoding="utf-8", newline="\n") as f:
        f.write(FAUX_XWIN7_PY)
    cmd = os.path.join(dossier, "xwin7.cmd")
    # cmd.exe lit un .cmd dans la page de code OEM de la console, pas en ANSI.
    with open(cmd, "wb") as f:
        f.write(('@"%s" "%s" %%*\r\n@exit /b %%ERRORLEVEL%%\r\n'
                 % (sys.executable, py)).encode("oem"))
    return cmd


def env_faux(modele=None, code=0, trace=None, garder_date=False, fin=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", FAUX_XWIN7_CODE=str(code))
    for k in ("FAUX_XWIN7_MODELE", "FAUX_XWIN7_TRACE", "FAUX_XWIN7_GARDER_DATE",
              "FAUX_XWIN7_FIN"):
        env.pop(k, None)
    if modele:
        env["FAUX_XWIN7_MODELE"] = modele
    if trace:
        env["FAUX_XWIN7_TRACE"] = trace
    if garder_date:
        env["FAUX_XWIN7_GARDER_DATE"] = "1"
    if fin:
        env["FAUX_XWIN7_FIN"] = fin
    return env


def ecrivain_tiers(declencheur, delai, source, cible):
    """Fil qui attend que `declencheur()` soit vrai, patiente `delai` s, puis copie `source`
    sur `cible` : un rapport qui arrive PENDANT la compilation sans que le faux xwin7 l'ait
    ecrit (antivirus qui retarde la visibilite du fichier, ou processus tiers)."""
    def ecrire():
        fin = time.time() + 60
        while time.time() < fin:
            if declencheur():
                time.sleep(delai)
                shutil.copyfile(source, cible)
                return
            time.sleep(0.02)
    fil = threading.Thread(target=ecrire)
    fil.start()
    return fil


def scripts_du_temp():
    """Les fichiers `compile_project_*` du dossier temporaire du systeme (ou de celui que TEMP / TMP
    designent pour ce processus)."""
    temp = tempfile.gettempdir()
    return {f for f in os.listdir(temp) if f.startswith("compile_project_")} if os.path.isdir(temp) else set()


def main():
    deja = scripts_du_temp()
    tmp = tempfile.mkdtemp(prefix="compileproj_tests_")
    failures = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + detail))
        if not cond:
            failures.append(label)

    try:
        p_accent = os.path.join(tmp, "projet.dhpt")
        write_iso(p_accent, dhpt([PROFIL_ACCENT], util="UTILDHPT"))
        p_multi = os.path.join(tmp, "multi.dhpt")
        write_iso(p_multi, dhpt(["profA", "profB"]))
        p_nouti = os.path.join(tmp, "sansutil.dhpt")
        write_iso(p_nouti, dhpt(["profA"]))

        # ================= fonctions pures =================
        check("parse_util lit util= du .dhpt (#235)",
              cp.parse_util(Path(p_accent)) == "UTILDHPT",
              repr(cp.parse_util(Path(p_accent))))
        check("parse_util : absent -> None", cp.parse_util(Path(p_nouti)) is None)
        check("parse_profiles lit les profils",
              cp.parse_profiles(Path(p_multi)) == ["profA", "profB"],
              repr(cp.parse_profiles(Path(p_multi))))
        check("parse_profiles conserve l'accent du profil",
              cp.parse_profiles(Path(p_accent)) == [PROFIL_ACCENT])

        # --- #235 : ordre --user > util= > X_USER > USERNAME ---
        check("resolve_user : --user prioritaire",
              cp.resolve_user("CLI", "UTILDHPT") == "CLI")
        check("resolve_user : util= du .dhpt avant les fallbacks poste",
              cp.resolve_user(None, "UTILDHPT") == "UTILDHPT")
        old_x, old_u = os.environ.get("X_USER"), os.environ.get("USERNAME")
        try:
            os.environ["X_USER"] = "ENVUSER"
            check("resolve_user : X_USER non vide -> None (xwin7 la lit lui-meme)",
                  cp.resolve_user(None, None) is None)
            os.environ["X_USER"] = ""
            os.environ["USERNAME"] = "WINUSER"
            check("resolve_user : dernier repli sur USERNAME",
                  cp.resolve_user(None, None) == "WINUSER")
        finally:
            for k, v in (("X_USER", old_x), ("USERNAME", old_u)):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        # --- #301 : le cwd est DERIVE de --xwin7-path ---
        ps1 = cp.generate_ps1(xwin7_path="K:\\Divalto\\Sys\\xwin7.exe", action="build",
                              project=p_accent, profile=PROFIL_ACCENT,
                              log_path="K:\\log.txt", stdout_path="K:\\o.txt",
                              stderr_path="K:\\e.txt", user="U")
        check("#301 : Set-Location derive du dossier de --xwin7-path",
              "Set-Location 'K:\\Divalto\\Sys'" in ps1, ps1.splitlines()[1][:70])
        check("#301 : plus de C:\\divalto\\sys code en dur",
              "C:\\divalto\\sys" not in ps1)
        check("le .ps1 propage le code de sortie xwin7",
              "exit $proc.ExitCode" in ps1)
        check("-user est passe a xwin7 quand il est resolu", '-user "U"' in ps1)
        # xwin7 coupe au premier tiret une valeur sans guillemets : `-user jean-luc` est lu `jean`
        # (mesure : `-user root-x` lu `root`, `-user "root-x"` lu en entier)
        ps1t = cp.generate_ps1(xwin7_path="K:\\Divalto\\Sys\\xwin7.exe", action="build",
                               project=p_accent, profile=PROFIL_ACCENT,
                               log_path="K:\\log.txt", stdout_path="K:\\o.txt",
                               stderr_path="K:\\e.txt", user="jean-luc")
        check("-user a tiret passe entre guillemets", '-user "jean-luc"' in ps1t,
              [l for l in ps1t.splitlines() if "ArgumentList" in l][0][:120])

        ps1b = cp.generate_ps1(xwin7_path="C:\\d\\xwin7.exe", action="buildall",
                               project=p_accent, profile=PROFIL_ACCENT, log_path="l.txt",
                               stdout_path="o.txt", stderr_path="e.txt",
                               sousproject="mon sousprojet.dhps", source_basename="fic.dhsf")
        check("-sousproject et -source repercutes dans l'ArgumentList",
              '-sousproject "mon sousprojet.dhps"' in ps1b and '-source "fic.dhsf"' in ps1b)

        # --- le .ps1 doit etre ecrit en ISO-8859-1 (octet 0xE9, pas 0xC3 0xA9) ---
        ps1_path = Path(tmp) / "r005.ps1"
        cp.write_iso(ps1_path, ps1)
        raw = ps1_path.read_bytes()
        check("profil accentue ecrit en ISO-8859-1 (0xE9)",
              b"\xe9" in raw and b"\xc3\xa9" not in raw)
        check("le .ps1 est en CRLF", raw.count(b"\n") == raw.count(b"\r\n"))

        # --- delegation du verdict : source unique ---
        check("le verdict est delegue a parse_compilation (meme module)",
              cp.parse_compilation is parse_compilation)

        # ================= CLI =================
        rc, js, txt = run(["--project", p_multi, "--list-profiles"])
        check("--list-profiles retourne les profils",
              rc == 0 and js is not None and js.get("profiles") == ["profA", "profB"],
              "rc=%s" % rc)

        rc, js, txt = run(["--project", p_multi, "--profile", "inconnu",
                           "--log-path", os.path.join(tmp, "l.txt")])
        check("profil absent : echec AVANT xwin7, en listant les profils",
              rc == 1 and "profA" in txt, "rc=%s" % rc)

        rc, js, txt = run(["--project", os.path.join(tmp, "absent.dhpt"),
                           "--profile", "p", "--log-path", "l.txt"])
        check("--project introuvable : echec propre",
              rc == 1 and "Traceback" not in txt, "rc=%s" % rc)

        rc, js, txt = run(["--project", os.path.join(tmp, "masource.dhsp"),
                           "--profile", "p", "--log-path", "l.txt"])
        check("--project sans extension .dhpt : echec propre",
              rc == 1 and "Traceback" not in txt, "rc=%s" % rc)

        rc, js, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                           "--log-path", os.path.join(tmp, "l.txt"),
                           "--source", "fic.dhsf", "--no-execute"])
        check("--source sans --sousproject : refus (couplage xwin7 obligatoire)",
              rc == 1 and "sousproject" in txt, "rc=%s" % rc)

        # --- --no-execute : le .ps1 est produit, xwin7 n'est jamais lance ---
        log = os.path.join(tmp, "run", "compil.txt")
        rc, js, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                           "--log-path", log, "--action", "buildall", "--no-execute"])
        check("--no-execute : exit 3 et JSON de contrat",
              rc == 3 and js is not None and js.get("executed") is False, "rc=%s" % rc)
        if js:
            check("--no-execute : action repercutee", js.get("action") == "buildall")
            gen = Path(js["ps1_script"]).read_bytes()
            check("le .ps1 genere est en ISO-8859-1 (profil accentue)",
                  b"\xe9" in gen and b"\xc3\xa9" not in gen)
            check("#235 : util= du .dhpt utilise sans --user",
                  b'-user "UTILDHPT"' in gen)

        # --- #235 : --user qui contredit util= doit AVERTIR ---
        rc, js, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                           "--log-path", log, "--user", "AUTRE", "--no-execute"])
        check("#235 : --user divergent du util= -> avertissement",
              rc == 3 and "WARN" in txt and "util=" in txt, "rc=%s" % rc)

        # ============ Le chemin du log : demande, transmis, relu ============
        # --no-execute : rien n'est compile, donc rien a relire -- log_file est le chemin
        # demande (absolutise). La relecture apres compilation (#1021) est testee plus bas.
        os.makedirs(os.path.join(tmp, "LOGCASE"), exist_ok=True)
        log_tape = os.path.join(tmp, "logcase", "compil.txt")
        rc, js, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                           "--log-path", log_tape, "--no-execute"])
        check("--no-execute : log_file est le chemin demande (rien n'a ete ecrit)",
              js is not None and js.get("log_file") == os.path.abspath(log_tape),
              repr(js.get("log_file") if js else None))
        # Ce que xwin7 RECOIT : le chemin RESOLU, comme `-project` et comme depuis la
        # premiere version du script -- noms longs, casse du disque (un alias 8.3 est
        # developpe). Le tmp de ce poste porte justement un alias 8.3, et le repertoire
        # LOGCASE une autre casse : les deux formes different ici.
        if js:
            ps1_case = Path(js["ps1_script"]).read_bytes().decode("iso-8859-1")
            resolu = str(Path(log_tape).resolve())
            check("-output recoit le chemin RESOLU (celui d'avant #1021), pas la saisie",
                  ('-output "%s"' % resolu) in ps1_case,
                  "attendu %s ; ligne : %s" % (
                      resolu, [l[l.find("-output"):][:90] for l in ps1_case.split("\n")
                               if "-output" in l][:1]))
            check("-project recoit aussi le chemin resolu (meme regle pour les deux)",
                  ('-project "%s"' % str(Path(p_accent).resolve())) in ps1_case)

        # Substituts de xwin7 (cf. docstring) et modeles de rapport.
        xwin7_absent = os.path.join(tmp, "pas_de_xwin7.exe")
        faux = fabriquer_faux_xwin7(os.path.join(tmp, "outil"))
        fx = os.path.join(HERE, "fixtures")
        illisible = os.path.join(tmp, "illisible.txt")
        write_iso(illisible, "ceci n'est pas un rapport xwin7\n")

        def compiler(nom, modele=None, code=0, xwin7=None, avant=None, trace=None,
                     garder_date=False, ecrit_par_tiers=None, nom_log="compil.txt"):
            """Lance compile_project dans un dossier propre (os.makedirs sans exist_ok :
            rien ne peut y preexister). `avant` = fichier deja present a l'emplacement du
            log AVANT le lancement (un log perime). `ecrit_par_tiers` = (quand, delai,
            source) : un fil ecrit `source` sur le log `delai` s apres le declencheur --
            « ps1 » (le .ps1 vient d'etre ecrit) ou « fin » (le faux xwin7 vient de sortir)."""
            dossier = os.path.join(tmp, nom)
            os.makedirs(dossier)
            log = os.path.join(dossier, nom_log)
            if avant:
                shutil.copyfile(avant, log)
            fin, fil = None, None
            if ecrit_par_tiers:
                quand, delai, source = ecrit_par_tiers
                fin = os.path.join(tmp, nom + "_fin.txt")
                if quand == "ps1":
                    def declencheur():
                        return any(f.endswith(".ps1") for f in os.listdir(dossier))
                else:
                    def declencheur():
                        return os.path.exists(fin)
                fil = ecrivain_tiers(declencheur, delai, source, log)
            res = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                       "--log-path", log, "--xwin7-path", xwin7 or faux],
                      env=env_faux(modele, code, trace, garder_date, fin))
            if fil:
                fil.join()
            return res + (log,)

        # ============ Faux succes : le rapport n'est pas celui de CETTE compilation =====
        # Un rapport de SUCCES reste a l'emplacement du log, laisse par une passe
        # precedente. Rien n'a ete compile : le verdict ne peut pas etre un succes.
        succes = os.path.join(fx, "buildall_success.txt")
        # (1) xwin7 n'existe pas.
        rc, js1, txt, _ = compiler("perime_absent", xwin7=xwin7_absent, avant=succes)
        check("log perime + xwin7 introuvable : success=false, exit 1",
              rc == 1 and js1 is not None and js1.get("success") is False,
              "rc=%s success=%s" % (rc, js1.get("success") if js1 else None))
        check("... et la sortie dit pourquoi : log_perime, xwin7_demarre=false",
              js1 is not None and js1.get("log_perime") is True
              and js1.get("xwin7_demarre") is False,
              "log_perime=%s xwin7_demarre=%s" % (
                  js1.get("log_perime") if js1 else None,
                  js1.get("xwin7_demarre") if js1 else None))
        check("... et aucun resume du log perime n'est presente comme celui du jour",
              js1 is not None and js1.get("summary") is None
              and "compiled_files" not in js1,
              "summary=%s" % (js1.get("summary") if js1 else None))
        # exit_code est le code de xwin7 : sans xwin7, il n'y en a pas. Le code du .ps1
        # lui-meme (non nul : Start-Process n'a rendu aucun processus) est a cote.
        # La CAUSE dite doit etre la bonne : « n'a pas demarre » (Start-Process sans processus)
        # n'est pas « n'a rien rapporte » (le .ps1 refuse). Deux causes, deux phrases.
        check("... et le hint dit « xwin7 n'a pas demarre » (pas « n'a rien rapporte »)",
              js1 is not None and "xwin7 n'a pas demarre" in (js1.get("error_hint") or "")
              and "n'a rien rapporte" not in (js1.get("error_hint") or ""),
              "hint=%.160s" % (js1 or {}).get("error_hint"))
        check("Start-Process en echec : exit_code null (pas de xwin7), le .ps1 sort en 1",
              js1 is not None and js1.get("exit_code") is None
              and js1.get("powershell_exit_code") == 1,
              "exit_code=%s powershell_exit_code=%s" % (
                  js1.get("exit_code") if js1 else None,
                  js1.get("powershell_exit_code") if js1 else None))
        # (2) un programme a bien tourne, mais il n'a pas reecrit le log.
        rc, js2, txt, _ = compiler("perime_muet", avant=succes)
        check("log perime + processus qui n'ecrit rien : success=false",
              rc == 1 and js2 is not None and js2.get("success") is False
              and js2.get("log_perime") is True and js2.get("xwin7_demarre") is True,
              "rc=%s %s" % (rc, {k: js2.get(k) for k in ("success", "log_perime",
                                                          "xwin7_demarre")} if js2 else None))
        # (3) temoin : le MEME rapport, ecrit PENDANT la compilation, est un succes -- et
        # un code de sortie non nul n'y change rien (#1015 : jamais l'exit code).
        rc, js3, txt, _ = compiler("frais", modele=succes, code=3)
        check("rapport ecrit pendant la compilation : success=true, meme en exit 3 (#1015)",
              rc == 0 and js3 is not None and js3.get("success") is True
              and js3.get("exit_code") == 3 and js3.get("log_perime") is False
              and js3.get("xwin7_demarre") is True,
              "rc=%s %s" % (rc, {k: js3.get(k) for k in ("success", "exit_code", "log_perime",
                                                          "xwin7_demarre")} if js3 else None))
        # (4) un log perime REECRIT pendant la compilation est frais.
        rc, js4, txt, _ = compiler("reecrit", modele=succes, avant=illisible)
        check("fichier preexistant REECRIT par la compilation : lu normalement",
              rc == 0 and js4 is not None and js4.get("success") is True
              and js4.get("log_perime") is False,
              "rc=%s success=%s" % (rc, js4.get("success") if js4 else None))
        # (5) reecrit a l'IDENTIQUE (un build « a jour » relance produit le meme fichier) :
        # meme taille, meme contenu -- c'est pourtant le rapport du jour. La DATE le dit.
        ajour = os.path.join(fx, "build_ajour_success.txt")
        rc, js5, txt, _ = compiler("identique", modele=ajour, avant=ajour)
        check("rapport reecrit A L'IDENTIQUE : frais (la date compte, pas seulement la taille)",
              rc == 0 and js5 is not None and js5.get("log_perime") is False
              and js5.get("success") is True,
              "rc=%s %s" % (rc, {k: js5.get(k) for k in ("success", "log_perime")} if js5 else None))
        # #616 : « a jour » rendait `summary: null` a cote de `success: true` (corrige le
        # 2026-09-08, mais aucun cas ne le gardait).
        check("#616 : un build « a jour » rend son resume (up_to_date, summary non nul)",
              js5 is not None and js5.get("up_to_date") is True
              and isinstance(js5.get("summary"), dict),
              "up_to_date=%s summary=%s" % ((js5 or {}).get("up_to_date"), (js5 or {}).get("summary")))
        # (6) garde de la regle « date ET taille » : contenu change, date remise a l'identique.
        rc, js6, txt, _ = compiler("date_gardee", modele=illisible, avant=succes, garder_date=True)
        check("contenu change mais date inchangee : frais (la taille compte aussi)",
              js6 is not None and js6.get("log_perime") is False and js6.get("log_present") is True,
              "%s" % ({k: js6.get(k) for k in ("log_perime", "log_present")} if js6 else None))
        # (7) seconde barriere : xwin7 N'A PAS demarre, mais un rapport de succes FRAIS arrive
        # pendant la compilation (ecrit par un tiers). Frais ne suffit pas : sans xwin7, ce
        # n'est pas le rapport d'une compilation.
        rc, js7, txt, _ = compiler("tiers_sans_xwin7", xwin7=xwin7_absent,
                                   ecrit_par_tiers=("ps1", 0.3, succes))
        check("... et le refus s'explique : « le rapport dit succes, mais rien n'etablit que xwin7 l'a ecrit »",
              js7 is not None and "rien n'etablit que xwin7 l'a ecrit" in (js7.get("error_hint") or "")
              and "Verdict : echec" in (js7.get("error_hint") or ""),
              "hint=%.200s" % (js7 or {}).get("error_hint"))
        check("rapport frais ecrit par un tiers, xwin7 non demarre : success=false",
              rc == 1 and js7 is not None and js7.get("success") is False
              and js7.get("log_perime") is False and js7.get("xwin7_demarre") is False,
              "rc=%s %s" % (rc, {k: js7.get(k) for k in ("success", "log_perime",
                                                          "xwin7_demarre")} if js7 else None))
        # (8) attente du log (#16) : xwin7 sort, et son rapport ne devient visible qu'apres
        # (antivirus, flush). Le script doit l'attendre, pas conclure « absent ».
        rc, js8, txt, _ = compiler("ecriture_differee", ecrit_par_tiers=("fin", 2.5, succes))
        check("rapport visible 2,5 s apres la fin de xwin7 : attendu, puis lu (#16)",
              rc == 0 and js8 is not None and js8.get("success") is True
              and js8.get("log_perime") is False,
              "rc=%s %s" % (rc, {k: js8.get(k) for k in ("success", "log_present",
                                                          "log_perime")} if js8 else None))
        # (9) la meme attente, un log perime etant deja la : l'attente ne s'arrete PAS sur
        # l'ancien fichier, elle attend celui de cette compilation.
        rc, js9, txt, _ = compiler("differee_sur_perime", avant=illisible,
                                   ecrit_par_tiers=("fin", 2.5, succes))
        check("... meme avec un log perime deja present : on attend le FRAIS",
              rc == 0 and js9 is not None and js9.get("success") is True
              and js9.get("log_perime") is False,
              "rc=%s %s" % (rc, {k: js9.get(k) for k in ("success", "log_perime")} if js9 else None))

        # ============ #1021 : le nom du log, tel que xwin7 l'ECRIT ============
        # Mesure du 2026-09-29 : `--log-path ...\Casse_Test.txt` -> xwin7 ecrit
        # `casse_test.txt`. Le faux xwin7 fait de meme. Le nom a rendre est celui RELU sur
        # le disque apres la compilation ; le chemin demande est rendu a cote.
        os.makedirs(os.path.join(tmp, "casse"))
        log_casse = os.path.join(tmp, "casse", "Casse_Test.txt")
        rc, js_k, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                             "--log-path", log_casse, "--xwin7-path", faux],
                            env=env_faux(succes))
        sur_disque = os.listdir(os.path.join(tmp, "casse"))
        check("#1021 temoin : le faux xwin7 a ecrit le nom en minuscules",
              "casse_test.txt" in sur_disque and "Casse_Test.txt" not in sur_disque,
              repr(sur_disque))
        check("#1021 : log_file est le nom RELU sur le disque, pas la saisie",
              js_k is not None and os.path.basename(js_k.get("log_file", "")) == "casse_test.txt"
              and os.path.isfile(js_k.get("log_file", "")),
              repr(js_k.get("log_file") if js_k else None))
        check("#1021 : ... et le chemin demande est rendu a cote (log_file_demande)",
              js_k is not None and js_k.get("log_file_demande") == os.path.abspath(log_casse),
              repr(js_k.get("log_file_demande") if js_k else None))
        # Le temoin inverse, sur le chemin REEL : un TEMP en alias 8.3 (`JDUPON~1`) fait differer
        # le chemin demande du chemin relu quoi qu'il arrive, et `log_file_demande` y serait
        # present meme sans la regle (mutation mesuree). Un nom deja en
        # minuscules, sous le chemin developpe, n'a RIEN a signaler.
        dossier_ok = os.path.join(os.path.realpath(tmp), "casse_identique")
        os.makedirs(dossier_ok)
        rc, js_ok, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                              "--log-path", os.path.join(dossier_ok, "deja_minuscule.txt"),
                              "--xwin7-path", faux], env=env_faux(succes))
        check("#1021 : nom deja en minuscules, chemin reel : pas de log_file_demande (rien a signaler)",
              js_ok is not None and js_ok.get("success") is True
              and os.path.basename(js_ok.get("log_file", "")) == "deja_minuscule.txt"
              and "log_file_demande" not in js_ok,
              repr({k: (js_ok or {}).get(k) for k in ("log_file", "log_file_demande")}))

        # ============ La regle du succes, isolee ============
        sf = getattr(cp, "succes_final", None)
        check("succes_final existe (la regle du succes, dans une fonction testable)",
              callable(sf))
        if callable(sf):
            check("succes_final : rapport OK + xwin7 demarre -> succes", sf(True, True) is True)
            check("succes_final : rapport OK, xwin7 NON demarre -> echec", sf(True, False) is False)
            check("succes_final : rapport OK, demarrage NON MESURE (.ps1 muet) -> echec",
                  sf(True, None) is False)
            check("succes_final : rapport en echec -> echec, meme si xwin7 a demarre",
                  sf(False, True) is False)

        lire = getattr(cp, "lire_demarrage", None)
        check("lire_demarrage existe (xwin7 a-t-il demarre ? lu dans la sortie du .ps1)",
              callable(lire))
        if callable(lire):
            check("lire_demarrage : 'ExitCode: 3' -> True", lire("ExitCode: 3") is True)
            check("lire_demarrage : code negatif (crash) -> True",
                  lire("ExitCode: -805306369\n") is True)
            check("lire_demarrage : marqueur de non-demarrage -> False",
                  lire(cp.MARQUEUR_NON_DEMARRE) is False)
            check("lire_demarrage : .ps1 muet (refuse par la strategie) -> None (non mesure)",
                  lire("") is None)

        # ============ #355 : deux causes indistinguables ============
        # (a) log ABSENT : xwin7 introuvable, rien n'est ecrit.
        rc, js_a, txt, log_a = compiler("p355_absent", xwin7=xwin7_absent)
        check("#355 : log ABSENT -> log_present=False, sans traceback",
              rc == 1 and js_a is not None and js_a.get("log_present") is False
              and "Traceback" not in txt, "rc=%s js=%s" % (rc, js_a))
        # (b) log PRESENT mais non reconnu : ecrit PENDANT la compilation. Deposer le
        # fichier avant le lancement ne suffit plus -- c'est le cas perime ci-dessus.
        rc, js_p, txt, log_p = compiler("p355_present", modele=illisible)
        check("#355 : log PRESENT mais non reconnu -> log_present=True",
              rc == 1 and js_p is not None and js_p.get("log_present") is True
              and js_p.get("log_perime") is False, "rc=%s js=%s" % (rc, js_p))
        # On compare a la SOURCE, pas a une orthographe : le champ doit porter le message
        # que le parseur produit lui-meme sur ce fichier.
        attendu = parse_compilation.parse_report(log_p).get("error")
        check("#355 : parser_error EST le message du parseur (pas une constante)",
              js_p is not None and js_p.get("parser_error") == attendu,
              "recu=%r attendu=%r" % (js_p.get("parser_error") if js_p else None, attendu))
        check("#355 : les deux causes ne rendent plus le MEME diagnostic",
              js_a is not None and js_p is not None
              and js_a.get("error_hint") != js_p.get("error_hint")
              and js_a.get("parser_error") != js_p.get("parser_error"),
              "a=%.70s | p=%.70s" % (js_a.get("error_hint") if js_a else "",
                                     js_p.get("error_hint") if js_p else ""))

        # ============ #892 : le perimetre compile remonte jusqu'ici ============
        rc, js_o, txt, _ = compiler("p892", modele=succes)
        check("#892 : compiled_files remonte dans la sortie de compile_project",
              js_o is not None and js_o.get("compiled_files") == [
                  "/specifs/monworkspace/sources/masource1.dhsq",
                  "/specifs/monworkspace/sources/monmasque.dhsf"],
              repr(js_o.get("compiled_files") if js_o else None))
        check("#892 : l'ecart consultatif remonte aussi, SANS toucher au verdict",
              rc == 0 and js_o is not None and js_o.get("success") is True
              and js_o.get("info_compiled_files_ecart") is not None,
              "rc=%s success=%s ecart=%s" % (
                  rc, js_o.get("success") if js_o else None,
                  js_o.get("info_compiled_files_ecart") if js_o else None))

        # ============ Tout constat du parseur arrive jusqu'au partenaire ============
        # compile_project est la couche que le partenaire lance : une cle que le parseur
        # produit et que compile_project jette est un constat perdu. On confronte donc
        # les CLES, pas une liste : une classe ajoutee demain au parseur est couverte.
        # Seules exclusions ADMISES, ecrites ICI et non relues dans le script teste (une
        # exemption lue chez l'accuse s'etend sans que le test le voie) : `file` (le chemin
        # tel que le parseur l'a ouvert -- `log_file` porte celui relu sur le disque) et
        # `warnings` (leur nombre est dans `summary.warnings`).
        exclues = {"file", "warnings"}
        # getattr : sur un script qui n'a pas la constante, le cas echoue -- il ne fait pas
        # planter la suite (un plantage masquerait tous les cas qui suivent).
        declarees = getattr(cp, "CLES_PARSEUR_NON_REMONTEES", None)
        check("les exclusions du script sont exactement celles que ce test admet",
              declarees is not None and set(declarees) == exclues, repr(declarees))
        for fixture in ("harness_implicites_absents.txt", "buildall_projet_commun_repris.txt",
                        "log_vide.txt", "echec_mauvais_implicite_310.txt"):
            modele = os.path.join(fx, fixture)
            verdict = parse_compilation.parse_report(modele)
            rc, js_f, txt, _ = compiler("remontee_" + fixture[:-4], modele=modele)
            manquantes = sorted(set(verdict) - exclues - set(js_f or {}))
            check("remontee complete des cles du parseur : " + fixture,
                  js_f is not None and not manquantes, "manquantes : %s" % manquantes)
            info = {k: v for k, v in verdict.items() if k.startswith("info_")}
            check("... et les constats info_* y arrivent intacts : " + fixture,
                  js_f is not None and all(js_f.get(k) == v for k, v in info.items()),
                  "info attendues : %s" % sorted(info))

        # ============ #622 : ou le fichier est-il declare ? ============
        # Un source peut appartenir a plusieurs projets compiles avec des implicites
        # differents ; une compilation verte n'en couvre qu'un. `--declarations` liste,
        # dans le repertoire du .dhpt, tout ce qui declare le fichier -- lecture seule.
        rep = os.path.join(tmp, "p622", "projets")
        os.makedirs(rep)

        def ecrire(nom, lignes):
            write_iso(os.path.join(rep, nom), "\n".join(lignes) + "\n")

        ecrire("principal.dhpt", ["xwin-s-projet      2.0", "[general]", 'nom="principal"',
                                  "[profildefaut]", "[profil]", 'nom="p1"', 'implicites="a.txt"',
                                  "[communs]", 'nom="grp"', 'fic="commun.dhsp"," "',
                                  "[sousprojets]", 'fic="Liste.dhps"," "', "[autres]"])
        ecrire("autre.dhpt", ["xwin-projet        2.0", "[general]", 'nom="autre"',
                              "[profildefaut]", "[profil]", 'nom="p1"', 'implicites="b.txt"',
                              "[sousprojets]", 'fic="liste2.dhps"," "', 'fic="inclus.dhps"," "',
                              "[autres]"])
        # Un projet STANDARD sans aucun lien avec le fichier : il ne compile pas la surcharge.
        ecrire("isole.dhpt", ["xwin-projet        2.0", "[general]", 'nom="isole"',
                              "[profildefaut]", "[profil]", 'nom="p1"', 'implicites="c.txt"',
                              "[sousprojets]", "[autres]"])
        ecrire("liste.dhps", ["xwin-sprojet       2.0", "[general]", "[fichiers]",
                              'fic="cible.dhsp"," "', "[includes]", "[autres]"])
        ecrire("liste2.dhps", ["xwin-sprojet       2.0", "[general]", "[fichiers]",
                               'fic="CIBLE.dhsp"," "', "[autres]"])
        ecrire("inclus.dhps", ["xwin-sprojet       2.0", "[general]", "[fichiers]",
                               "[includes]", 'fic="cible.dhsp"', "[autres]"])
        ecrire("orpheline.dhps", ["xwin-sprojet       2.0", "[general]", "[fichiers]",
                                  'fic="cible.dhsp"," "', "[autres]"])
        ecrire("masurchargeu.dhps", ["xwin-s-sprojet     2.0", "[general]", "[fichiers]",
                                     'fic="cible.dhsp"," "', "[autres]"])
        # En-tete precede d'un BOM : non reconnu. Ni « ordinaire », ni « surcharge ».
        with open(os.path.join(rep, "entete_bom.dhps"), "wb") as f:
            f.write(b"\xef\xbb\xbf" + "xwin-s-sprojet     2.0\r\n[general]\r\n[fichiers]\r\n"
                    'fic="cible.dhsp"," "\r\n[autres]\r\n'.encode("iso-8859-1"))
        rc, js_d, txt = run(["--project", os.path.join(rep, "principal.dhpt"),
                             "--declarations", "cible.dhsp"])
        decl = {d.get("fichier_projet"): d for d in (js_d or {}).get("declarations", [])}
        check("#622 : --declarations liste les 6 .dhps qui declarent le fichier "
              "([fichiers] ou [includes], casse ignoree)",
              rc == 0 and sorted(decl) == ["entete_bom.dhps", "inclus.dhps", "liste.dhps",
                                           "liste2.dhps", "masurchargeu.dhps",
                                           "orpheline.dhps"],
              "rc=%s declarations=%s %s" % (rc, sorted(decl), txt[:200] if rc else ""))
        check("#622 : ... une declaration en [includes] est vue comme telle",
              decl.get("inclus.dhps", {}).get("sections") == ["includes"],
              repr(decl.get("inclus.dhps")))
        a_compiler = sorted(p.get("dhpt") for p in (js_d or {}).get("a_compiler", []))
        check("#622 : ... et les DEUX .dhpt a compiler -- pas le projet standard sans lien",
              a_compiler == ["autre.dhpt", "principal.dhpt"], repr(a_compiler))
        check("#622 : ... [sousprojets] lu sans egard a la casse (Liste.dhps -> liste.dhps)",
              any(p.get("dhpt") == "principal.dhpt"
                  and any("liste.dhps" in r for r in p.get("raisons", []))
                  for p in (js_d or {}).get("a_compiler", [])),
              repr((js_d or {}).get("a_compiler")))
        check("#622 : ... avec leurs implicites, qui different ici",
              js_d is not None and js_d.get("implicites_differents") is True
              and all(p.get("profils") for p in js_d.get("a_compiler", [])),
              repr((js_d or {}).get("a_compiler")))
        non = [n.get("fichier_projet") for n in (js_d or {}).get("non_compile", [])]
        check("#622 : la .dhps ordinaire non listee est dite NON compilee (cas mesure)",
              non == ["orpheline.dhps"], repr(non))
        non_classe = [n.get("fichier_projet") for n in (js_d or {}).get("non_classe", [])]
        check("#622 : un en-tete NON RECONNU n'est pas range « non compile (mesure) »",
              non_classe == ["entete_bom.dhps"]
              and decl.get("entete_bom.dhps", {}).get("type", "").startswith("en-tete non reconnu"),
              "non_classe=%s decl=%s" % (non_classe, decl.get("entete_bom.dhps")))
        raisons_surcharge = [r for p in (js_d or {}).get("a_compiler", [])
                             if p.get("dhpt") == "principal.dhpt"
                             for r in p.get("raisons", []) if "masurchargeu.dhps" in r]
        check("#622 : la .dhps de surcharge (en-tete) est rattachee au projet de surcharge",
              decl.get("masurchargeu.dhps", {}).get("surcharge") is True
              and len(raisons_surcharge) == 1, repr(decl.get("masurchargeu.dhps")))
        check("#622 : ... et la consigne est de viser le sous-projet STANDARD (decision 1)",
              raisons_surcharge and "viser le nom standard" in raisons_surcharge[0]
              and "nom u" not in raisons_surcharge[0], repr(raisons_surcharge))
        # Deux projets aux implicites IDENTIQUES : pas d'alerte « implicites differents ».
        rep2 = os.path.join(tmp, "p622b", "projets")
        os.makedirs(rep2)
        for nom_dhpt, sp in (("un.dhpt", "sp1.dhps"), ("deux.dhpt", "sp2.dhps")):
            write_iso(os.path.join(rep2, nom_dhpt), "\n".join([
                "xwin-projet        2.0", "[general]", "[profildefaut]", "[profil]", 'nom="p"',
                'implicites="meme.txt"', "[sousprojets]", 'fic="%s"," "' % sp, "[autres]"]) + "\n")
            write_iso(os.path.join(rep2, sp), "\n".join([
                "xwin-sprojet       2.0", "[general]", "[fichiers]", 'fic="x.dhsp"," "',
                "[autres]"]) + "\n")
        rc, js_m, txt = run(["--project", os.path.join(rep2, "un.dhpt"), "--declarations", "x.dhsp"])
        check("#622 : deux projets aux MEMES implicites -> implicites_differents=false",
              rc == 0 and js_m is not None and len(js_m.get("a_compiler", [])) == 2
              and js_m.get("implicites_differents") is False,
              "rc=%s %s" % (rc, (js_m or {}).get("implicites_differents")))
        rc, js_c, txt = run(["--project", os.path.join(rep, "principal.dhpt"),
                             "--declarations", "commun.dhsp"])
        check("#622 : un fichier des [communs] d'un .dhpt -> ce .dhpt",
              rc == 0 and [p.get("dhpt") for p in (js_c or {}).get("a_compiler", [])]
              == ["principal.dhpt"], "rc=%s %s" % (rc, (js_c or {}).get("a_compiler")))
        rc, js_n, txt = run(["--project", os.path.join(rep, "principal.dhpt"),
                             "--declarations", "nulle_part.dhsp"])
        check("#622 : un fichier declare nulle part -> aucun projet, et c'est dit",
              rc == 0 and js_n is not None and js_n.get("declarations") == []
              and js_n.get("a_compiler") == [] and "nulle part" in js_n.get("constat", ""),
              "rc=%s %s" % (rc, js_n))

        # ---- #622 : gardes d'un code deja juste, qu'aucun cas ne tenait ----
        rep3 = os.path.join(tmp, "p622c", "projets")
        os.makedirs(rep3)

        def ecrire3(nom, lignes):
            write_iso(os.path.join(rep3, nom), "\n".join(lignes) + "\n")
        for nom_dhpt, entete in (("un.dhpt", "xwin-projet        2.0"),
                                 ("deux.dhpt", "xwin-s-projet      2.0")):
            ecrire3(nom_dhpt, [entete, "[general]", "[profildefaut]", "[profil]", 'nom="p"',
                               'implicites="i.txt"', "[sousprojets]", 'fic="commun.dhps"," "', "[autres]"])
        ecrire3("commun.dhps", ["xwin-sprojet       2.0", "[general]", "[fichiers]",
                                'fic="partage.dhsp"," "', "[autres]"])
        rc, js_2p, txt = run(["--project", os.path.join(rep3, "un.dhpt"), "--declarations", "partage.dhsp"])
        a2 = {p.get("dhpt"): p for p in (js_2p or {}).get("a_compiler", [])}
        check("#622 : un sous-projet liste par DEUX .dhpt -> les deux sont a compiler (aucun ne disparait)",
              sorted(a2) == ["deux.dhpt", "un.dhpt"], repr(sorted(a2)))
        check("... et chacun dit pourquoi (il liste commun.dhps, qui declare le fichier)",
              all(any("commun.dhps" in r for r in p.get("raisons", [])) for p in a2.values()) and len(a2) == 2,
              repr(a2))
        check("#622 : les libelles de type ne sont pas inverses (xwin-projet = projet, xwin-s-projet = projet de surcharge)",
              a2.get("un.dhpt", {}).get("type") == "projet"
              and a2.get("deux.dhpt", {}).get("type") == "projet de surcharge",
              "%s / %s" % (a2.get("un.dhpt", {}).get("type"), a2.get("deux.dhpt", {}).get("type")))
        for forme in ("sources/partage.dhsp", "C:\\autre\\poste\\Partage.DHSP", "PARTAGE.DHSP"):
            rc, js_f2, txt = run(["--project", os.path.join(rep3, "un.dhpt"), "--declarations", forme])
            check("#622 : le fichier se donne aussi sous la forme %r (basename, casse ignoree)" % forme,
                  rc == 0 and js_f2 is not None and js_f2.get("fichier") == os.path.basename(forme.replace("\\", "/"))
                  and [d.get("fichier_projet") for d in js_f2.get("declarations", [])] == ["commun.dhps"],
                  "rc=%s %s" % (rc, [d.get("fichier_projet") for d in (js_f2 or {}).get("declarations", [])]))
        rep4 = os.path.join(tmp, "p622d", "projets")
        os.makedirs(rep4)
        write_iso(os.path.join(rep4, "seul.dhpt"), "\n".join([
            "xwin-projet        2.0", "[general]", "[profildefaut]", "[profil]", 'nom="p"',
            'implicites="i.txt"', "[sousprojets]", "[autres]"]) + "\n")
        write_iso(os.path.join(rep4, "orphelineu.dhps"), "\n".join([
            "xwin-s-sprojet     2.0", "[general]", "[fichiers]", 'fic="sc.dhsp"," "', "[autres]"]) + "\n")
        rc, js_sv, txt = run(["--project", os.path.join(rep4, "seul.dhpt"), "--declarations", "sc.dhsp"])
        check("#622 : une surcharge SANS projet de surcharge dans le repertoire : avertissement (le .dhpt n'a pas ete trouve ici)",
              js_sv is not None and any("aucun projet de surcharge" in a for a in js_sv.get("avertissements", []))
              and js_sv.get("a_compiler") == [],
              "%s" % ((js_sv or {}).get("avertissements"), ))

        # ============ Apostrophe dans un chemin (projet ou log) ============
        # Le .ps1 met ces chemins entre apostrophes : une apostrophe non echappee coupe la
        # chaine, et xwin7 ne demarre pas -- ou recoit des arguments tronques.
        p_apos = os.path.join(tmp, "projets d'essai", "projet.dhpt")
        os.makedirs(os.path.dirname(p_apos))
        write_iso(p_apos, dhpt([PROFIL_ACCENT], util="UTILDHPT"))
        log_apos = os.path.join(tmp, "journal d'essai", "compil.txt")
        os.makedirs(os.path.dirname(log_apos))    # prerequis : le repertoire du log existe
        trace = os.path.join(tmp, "trace_apostrophe.json")
        # Le .ps1 est pose ailleurs (--ps1-dir) : c'est l'argument transmis qui est teste.
        rc, js_ap, txt = run(["--project", p_apos, "--profile", PROFIL_ACCENT,
                              "--log-path", log_apos, "--xwin7-path", faux,
                              "--ps1-dir", os.path.join(tmp, "ps1_apostrophe")],
                             env=env_faux(succes, 0, trace))
        recu = json.load(open(trace, encoding="utf-8")) if os.path.exists(trace) else []
        check("apostrophe dans les chemins : xwin7 demarre et recoit -project/-output ENTIERS",
              "-project" in recu and recu[recu.index("-project") + 1]
              == str(Path(p_apos).resolve())
              and "-output" in recu and recu[recu.index("-output") + 1]
              == str(Path(log_apos).resolve()),
              "arguments recus : %s ; stderr PS : %.120s" % (
                  recu, (js_ap or {}).get("powershell_stderr")))
        check("... et la compilation est lue normalement",
              rc == 0 and js_ap is not None and js_ap.get("success") is True,
              "rc=%s success=%s" % (rc, js_ap.get("success") if js_ap else None))
        # Les AUTRES chemins du .ps1 -- Set-Location, -FilePath, captures stdout/stderr --
        # vont eux aussi entre apostrophes, et PAR DEFAUT le .ps1 et ses captures vont
        # DANS le dossier du log. Genere (--no-execute) avec un log et un xwin7 ranges dans
        # des dossiers a apostrophe, le .ps1 est ANALYSE par PowerShell sans etre execute
        # (la strategie d'execution ne s'applique pas a l'analyse).
        outil_apos = os.path.join(tmp, "outil d'essai", "xwin7.exe")
        log_apos2 = os.path.join(tmp, "log d'essai", "compil.txt")
        os.makedirs(os.path.dirname(log_apos2))
        rc, js_p1, txt = run(["--project", p_apos, "--profile", PROFIL_ACCENT,
                              "--log-path", log_apos2, "--xwin7-path", outil_apos,
                              "--no-execute"])
        ps1_apos = (js_p1 or {}).get("ps1_script", "")
        texte_apos = (open(ps1_apos, "rb").read().decode("iso-8859-1")
                      if os.path.isfile(ps1_apos) else "")
        attendus = ["Set-Location '%s'" % os.path.dirname(outil_apos).replace("'", "''"),
                    "-FilePath '%s'" % outil_apos.replace("'", "''")]
        if js_p1:
            attendus += ["-RedirectStandardOutput '%s'" % js_p1["stdout_path"].replace("'", "''"),
                         "-RedirectStandardError '%s'" % js_p1["stderr_path"].replace("'", "''")]
        manquants = [a[:40] for a in attendus if a not in texte_apos]
        check("apostrophe : Set-Location, -FilePath et les captures sont echappes",
              rc == 3 and js_p1 is not None and not manquants, "manquants : %s" % manquants)
        analyse = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "$e=$null; $t=$null; [void][System.Management.Automation.Language.Parser]::"
             "ParseFile('%s', [ref]$t, [ref]$e); $e.Count" % ps1_apos.replace("'", "''")],
            capture_output=True, timeout=120)
        nb_erreurs = analyse.stdout.decode("cp850", "replace").strip()
        check("... et ce .ps1 s'analyse sans erreur de syntaxe",
              nb_erreurs == "0", "erreurs de syntaxe : %r" % nb_erreurs)
        # L'appel `& '<ps1>'` lui-meme : PAR DEFAUT le .ps1 est pose a cote du log, donc dans
        # le dossier a apostrophe. Sans `_ps_quote` sur cet appel, PowerShell s'arrete sur
        # « Le terminateur ' est manquant » et xwin7 ne demarre pas.
        log_apos3 = os.path.join(tmp, "dossier d'apostrophe du ps1", "compil.txt")
        os.makedirs(os.path.dirname(log_apos3))
        rc, js_s4, txt = run(["--project", p_apos, "--profile", PROFIL_ACCENT,
                              "--log-path", log_apos3, "--xwin7-path", faux],
                             env=env_faux(succes, 0))
        check("apostrophe dans le dossier du .ps1 LUI-MEME (defaut : a cote du log) : il se charge, xwin7 demarre",
              rc == 0 and js_s4 is not None and js_s4.get("success") is True
              and js_s4.get("xwin7_demarre") is True,
              "rc=%s %s" % (rc, {k: (js_s4 or {}).get(k) for k in ("success", "xwin7_demarre",
                                                                    "powershell_stderr")}))

        # ============ Un log ABSENT n'est pas un log PERIME ============
        rc, js_ab, txt, _ = compiler("absent_sans_avant", xwin7=xwin7_absent)
        check("aucun log avant, aucun apres (xwin7 introuvable) : log_present=false ET log_perime=false",
              js_ab is not None and js_ab.get("log_present") is False
              and js_ab.get("log_perime") is False and js_ab.get("success") is False,
              "%s" % ({k: (js_ab or {}).get(k) for k in ("log_present", "log_perime", "success")}))
        check("... et le hint dit « absent », pas « perime »",
              js_ab is not None and "ABSENT" in (js_ab.get("error_hint") or "")
              and "PERIME" not in (js_ab.get("error_hint") or ""),
              "hint=%r" % (js_ab or {}).get("error_hint"))

        # ============ Un .ps1 que PowerShell REFUSE de charger : « non mesure », au niveau JSON ==========
        # `PSExecutionPolicyPreference=Restricted` fait refuser le .ps1 au seul processus fils :
        # PowerShell sort en 0 sans rien executer. Le verdict ne peut pas etre un succes, et
        # xwin7_demarre vaut null (non mesure), pas false (mesure : il n'a pas demarre).
        env_refus = dict(env_faux(succes, 0), PSExecutionPolicyPreference="Restricted")
        dossier_r = os.path.join(tmp, "refus_ps1")
        os.makedirs(dossier_r)
        rc, js_rf, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                              "--log-path", os.path.join(dossier_r, "compil.txt"),
                              "--xwin7-path", faux], env=env_refus)
        # La condition porte sur ce que PowerShell a DIT (rien, code 0), jamais sur la valeur
        # testee : un cas qui se saute quand `xwin7_demarre` n'est pas null ne tombe pas si on
        # remplace null par false (mutation mesuree).
        if js_rf is not None and js_rf.get("powershell_exit_code") == 0 and not js_rf.get("powershell_stdout"):
            check("PowerShell refuse le .ps1 : success=false, xwin7_demarre=null (jamais false), exit_code=null",
                  rc == 1 and js_rf.get("success") is False and js_rf.get("exit_code") is None
                  and js_rf.get("xwin7_demarre") is None,
                  "%s" % ({k: js_rf.get(k) for k in ("success", "exit_code", "xwin7_demarre")}))
            check("... et le hint dit que le .ps1 n'a rien rapporte",
                  "n'a rien rapporte" in (js_rf.get("error_hint") or ""), "hint=%r" % js_rf.get("error_hint"))
            # PowerShell ecrit sa sortie en page OEM (cp850) ; la decoder en cp1252 donnait
            # « d‚sactiv‚e », « syst‹me » : le canal de diagnostic que le skill met en avant etait
            # illisible. Sur un poste sans accent dans ses messages, le cas ne discrimine pas.
            _stderr = js_rf.get("powershell_stderr") or ""
            check("... et powershell_stderr est LISIBLE (page OEM decodee comme telle, pas en cp1252)",
                  not any(c in _stderr for c in "‚ŠŒƒ"), repr(_stderr[:120]))
        else:
            print("  (la strategie d'execution ne refuse pas le .ps1 ici : cas de refus sautes)")

        # ============ Deux lancements dans la meme seconde, meme dossier ============
        # Ils obtenaient le meme `compile_project_<horodatage>.ps1` et les memes captures : le
        # second ecrasait les traces du premier (defaut ancien).
        rep_col = os.path.join(tmp, "collision")
        os.makedirs(rep_col)
        open(os.path.join(rep_col, "compile_project_20260101_000000.ps1"), "w").close()
        nom_col = cp.reserver_nom(Path(rep_col), "20260101_000000") if hasattr(cp, "reserver_nom") else None
        check("meme seconde, meme dossier : le second .ps1 recoit un autre nom, le premier reste",
              nom_col == "compile_project_20260101_000000_2"
              and os.path.isfile(os.path.join(rep_col, "compile_project_20260101_000000.ps1")),
              "nom=%r" % nom_col)
        check("... et le nom ordinaire ne change pas (sa longueur compte pour le seuil des 260)",
              hasattr(cp, "reserver_nom") and cp.reserver_nom(Path(rep_col), "20260101_000001")
              == "compile_project_20260101_000001", "")

        # ============ PowerShell ne charge pas un .ps1 dont le CHEMIN fait 260 caracteres ou plus ========
        # Mesure (2026-09-30, `& '<ps1>'` comme ici, un .ps1 d'une ligne) : chemin de 259 caracteres
        # -> charge ; 260 -> « n'est pas signe numeriquement » (message trompeur). Le .ps1 etant pose
        # PAR DEFAUT a cote du log, un dossier de logs profond suffisait a le faire refuser -- et le
        # hint accusait la strategie d'execution ou l'antivirus. La mesure elle-meme depend de
        # PowerShell et n'est pas refaite ici : on garde que le script ne LANCE jamais un .ps1
        # dont le chemin fait 260 caracteres ou plus.
        nom_ps1 = len("compile_project_20260928_153907.ps1")
        base_p, i_p = tmp, 0
        while len(base_p) + 1 + nom_ps1 < 265:
            i_p += 1
            base_p = os.path.join(base_p, "profond%d_" % i_p + "x" * 40)
        dossier_long = base_p
        try:
            os.makedirs(dossier_long)
            profond_ok = True
        except OSError:
            profond_ok = False
        # Le .ps1 deplace va dans le dossier temporaire (comportement voulu de l'outil, documente) : pour
        # ces cas, TEMP / TMP designent un dossier du test, supprime avec lui -- un test ne laisse rien
        # dans le temp du systeme (defaut ancien : trois .ps1 et six captures a chaque passage).
        secours = os.path.join(tmp, "s")
        os.makedirs(secours)

        def env_secours():
            return dict(env_faux(succes, 0), TEMP=secours, TMP=secours)
        court_ok = len(os.path.realpath(secours)) + 1 + nom_ps1 < 250
        check("le seuil mesure (260) est une constante du script, pas un nombre recopie",
              getattr(cp, "LIMITE_CHEMIN_PS1", None) == 260, "LIMITE_CHEMIN_PS1=%r" % getattr(cp, "LIMITE_CHEMIN_PS1", None))
        if not (profond_ok and court_ok):
            print("  (chemins longs non pris en charge ici, ou TEMP deja long : cas N1 sautes)")
        else:
            log_long = os.path.join(dossier_long, "compil.txt")
            rc, js_l, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                                 "--log-path", log_long, "--xwin7-path", faux], env=env_secours())
            ps1_l = (js_l or {}).get("ps1_script", "")
            check("log dans un dossier tres profond : le .ps1 n'est PAS pose a cote (son chemin ferait >= 260), "
                  "il va dans le dossier temporaire",
                  js_l is not None and 0 < len(ps1_l) < 260 and not ps1_l.startswith(dossier_long)
                  and os.path.realpath(ps1_l).lower().startswith(os.path.realpath(secours).lower()),
                  "ps1_script (%d car.) = %s" % (len(ps1_l), ps1_l[:90]))
            check("... et la compilation se deroule : success=true, xwin7 demarre (le .ps1 SE CHARGE)",
                  rc == 0 and js_l is not None and js_l.get("success") is True
                  and js_l.get("xwin7_demarre") is True,
                  "rc=%s %s" % (rc, {k: (js_l or {}).get(k) for k in ("success", "xwin7_demarre", "error_hint")}))
            check("... et la sortie dit qu'il a ete deplace, et pourquoi (260 caracteres)",
                  js_l is not None and "260" in (js_l.get("ps1_deplace") or ""),
                  "ps1_deplace=%r" % (js_l or {}).get("ps1_deplace"))
            rc, js_r, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                                 "--log-path", log_long, "--xwin7-path", faux,
                                 "--ps1-dir", dossier_long], env=env_secours())
            check("--ps1-dir dont le .ps1 ferait >= 260 caracteres : refus net (exit 1), avec la cause et la sortie de secours",
                  rc == 1 and js_r is None and "260" in txt and "--ps1-dir" in txt,
                  "rc=%s texte=%.200s" % (rc, txt))
            check("... et RIEN n'a ete ecrit ni lance : aucun .ps1 dans ce dossier",
                  not [f for f in os.listdir(dossier_long) if f.endswith(".ps1")],
                  "%s" % [f for f in os.listdir(dossier_long)][:4])

            # La FRONTIERE mesuree : 259 charge, 260 refuse. Un chemin de .ps1 de 259 caracteres
            # reste a cote du log (rien n'est deplace) ; a 260, il est deplace. C'est ce qui tue
            # un seuil decale d'un cran, que les chemins tres longs ci-dessus ne voient pas.
            def dossier_de_longueur(long_ps1, nom):
                # PowerShell charge le .ps1 par son chemin DEVELOPPE : un alias 8.3 (TEMP en
                # `JDUPON~1`) y reprend son nom long. Les longueurs se comptent donc sur le
                # chemin reel (realpath), et le dossier est cree sous ce chemin-la.
                cible = long_ps1 - 1 - nom_ps1                   # longueur du dossier du .ps1
                prefixe = os.path.join(os.path.realpath(tmp), nom)
                d = prefixe + "e" * (cible - len(prefixe))
                os.makedirs(d)
                return d
            for long_ps1, doit_deplacer in ((259, False), (260, True)):
                d_exact = dossier_de_longueur(long_ps1, "frontiere%d_" % long_ps1)
                rc, js_f, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                                     "--log-path", os.path.join(d_exact, "compil.txt"),
                                     "--xwin7-path", faux], env=env_secours())
                ps1_f = (js_f or {}).get("ps1_script", "")
                check("frontiere : un .ps1 de %d caracteres est %s" % (
                          long_ps1, "DEPLACE" if doit_deplacer else "laisse a cote du log"),
                      js_f is not None and (("ps1_deplace" in js_f) == doit_deplacer)
                      and (ps1_f.startswith(d_exact) != doit_deplacer),
                      "ps1_script (%d car.) = %.80s ; ps1_deplace=%s" % (
                          len(ps1_f), ps1_f, (js_f or {}).get("ps1_deplace") is not None))
                check("... et la compilation se deroule dans les deux cas (success=true)",
                      rc == 0 and js_f is not None and js_f.get("success") is True,
                      "rc=%s error_hint=%.100s" % (rc, (js_f or {}).get("error_hint")))

            # Alias 8.3 : `--log-path` donne sous sa forme COURTE (`JDUPON~1`) ; PowerShell charge
            # le .ps1 par le chemin DEVELOPPE, plus long. Un dossier dont la longueur NON
            # developpee fait 259 (et la reelle davantage) doit donc etre traite comme trop long.
            reel_tmp = os.path.realpath(tmp)
            if reel_tmp.lower() == os.path.abspath(tmp).lower():
                print("  (TEMP sans alias 8.3 sur ce poste : cas de l'alias saute)")
            else:
                cible_a = 259 - 1 - nom_ps1
                pref_a = os.path.join(tmp, "alias83_")
                d_alias = pref_a + "e" * (cible_a - len(pref_a))
                os.makedirs(d_alias)
                rc, js_a, txt = run(["--project", p_accent, "--profile", PROFIL_ACCENT,
                                     "--log-path", os.path.join(d_alias, "compil.txt"),
                                     "--xwin7-path", faux], env=env_secours())
                ps1_a = (js_a or {}).get("ps1_script", "")
                check("alias 8.3 : longueur NON developpee 259, reelle >= 260 -> le .ps1 est deplace, la compilation se deroule",
                      rc == 0 and js_a is not None and js_a.get("success") is True
                      and "ps1_deplace" in js_a and len(ps1_a) < 260,
                      "rc=%s ps1 (%d car.) deplace=%s hint=%.80s" % (
                          rc, len(ps1_a), "ps1_deplace" in (js_a or {}), (js_a or {}).get("error_hint")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    neufs = sorted(scripts_du_temp() - deja)
    check("le test ne laisse aucun compile_project_* dans le dossier temporaire du systeme (%s)"
          % tempfile.gettempdir(), not neufs,
          "%d fichier(s) neuf(s) : %s (un usage reel du skill pendant le test en ajouterait aussi)"
          % (len(neufs), neufs[:6]))

    print()
    print("=== " + ("TOUS OK" if not failures else "%d ECHEC(S)" % len(failures)) + " ===")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
