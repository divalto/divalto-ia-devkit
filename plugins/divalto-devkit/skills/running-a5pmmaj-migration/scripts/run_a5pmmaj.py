#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance A5PMMAJ_SQL en mode non interactif et le suit jusqu'a la fin.

Mode non interactif du programme a5pmmaj_sql : si la variable d'environnement
MIGRATION_BASE est renseignee, le programme ne charge pas l'ecran, lit MIGRATION_BASE,
MIGRATION_VERSION, MIGRATION_DICO, MIGRATION_PARAM, MIGRATION_SURCHARGE, force "Continuer apres une
erreur" a Oui, migre, puis se termine seul. MIGRATION_VERSION = numero de pack pour une cible X.10
et plus (223 pour x.13), libelle de version sinon (x.9). Chemins au format Harmony (/divalto/...),
sans slash final. Detail : reference/mode-non-interactif.md.

Les boites modales restent possibles (boites du programme, erreur runtime) : le script les
detecte (fenetres #32770 des processus Xwpf / xRtDiva apparus apres le lancement), journalise leur
texte et, avec --close-dialogs, les ferme (WM_CLOSE) pour que le programme termine.

A lancer depuis PowerShell ou cmd : Git Bash reecrit les chemins Harmony commencant par "/".

Usage :
    py run_a5pmmaj.py --base <BASE> --version 223 --dico /divalto/migration/<BASE>/install/erpdivalto
                      [--param <dossier installationSql.txt>] [--surcharge <dossier>]
                      [--close-dialogs] [--interval 60] [--copy-to <dossier logs>] [--dry-run]
Codes retour : 0 migration terminee avec succes, 1 terminee avec erreurs ou arretee, 2 lancement impossible.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch_a5pmmaj as watch  # noqa: E402

PROGRAM = "a5pmmaj_sql.dhop"
DIVALTO_PROCS = ("xwpf.exe", "xrtdiva.exe")

user32 = ctypes.windll.user32
WM_CLOSE = 0x0010
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)


def list_pids(names=DIVALTO_PROCS):
    """PID -> nom pour les processus dont le nom est dans names (tasklist, sans dependance)."""
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    pids = {}
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() in names:
            try:
                pids[int(parts[1])] = parts[0]
            except ValueError:
                pass
    return pids


def window_text(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def dialog_texts(hwnd):
    texts = []

    def cb(h, _):
        if class_name(h) in ("Static", "Button", "SysLink", "RichEdit20W"):
            t = window_text(h)
            if t.strip():
                texts.append(t.strip())
        return True
    user32.EnumChildWindows(hwnd, EnumWindowsProc(cb), 0)
    return texts


def find_dialogs(pids):
    """Fenetres #32770 (boites de dialogue) visibles appartenant aux PID donnes."""
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or class_name(hwnd) != "#32770":
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            found.append((hwnd, pid.value, window_text(hwnd), dialog_texts(hwnd)))
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found


def build_env(base, version, dico, param=None, surcharge=""):
    env = dict(os.environ)
    env.update({"MIGRATION_BASE": base, "MIGRATION_VERSION": version,
                "MIGRATION_DICO": dico.rstrip("/"), "MIGRATION_PARAM": (param or dico).rstrip("/"),
                "MIGRATION_SURCHARGE": surcharge})
    return env


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lancement non interactif d'A5PMMAJ_SQL")
    ap.add_argument("--base", required=True)
    ap.add_argument("--version", required=True, help="pack cible (223) ou version (x.9)")
    ap.add_argument("--dico", required=True, help="repertoire d'installation, chemin Harmony")
    ap.add_argument("--param", default=None, help="dossier d'installationSql.txt (defaut : --dico)")
    ap.add_argument("--surcharge", default="", help="dossier des surcharges (vide : surcharges dans les dossiers de version)")
    ap.add_argument("--sys-dir", default=r"C:\divalto\sys")
    ap.add_argument("--log-dir", default=watch.LOG_DIR)
    ap.add_argument("--close-dialogs", action="store_true", help="fermer les boites modales detectees (WM_CLOSE)")
    ap.add_argument("--interval", type=int, default=60, help="secondes entre deux lectures du journal")
    ap.add_argument("--dialog-interval", type=int, default=5, help="secondes entre deux detections de boites")
    ap.add_argument("--copy-to", default=None, help="dossier ou copier le journal a la fin")
    ap.add_argument("--dry-run", action="store_true", help="afficher la commande sans lancer")
    args = ap.parse_args(argv)

    if any(a.startswith("/") is False and a.lower().startswith("c:/") for a in (args.dico, args.param or "")):
        print("ATTENTION : chemin Harmony reecrit par le shell (Git Bash) ; relancer depuis PowerShell.", file=sys.stderr)
    env = build_env(args.base, args.version, args.dico, args.param, args.surcharge)
    for k in ("MIGRATION_BASE", "MIGRATION_VERSION", "MIGRATION_DICO", "MIGRATION_PARAM", "MIGRATION_SURCHARGE"):
        print("%-20s = %s" % (k, env[k]))
    xwpf = os.path.join(args.sys_dir, "Xwpf.exe")
    cmd = [xwpf, "-program", PROGRAM]
    print("commande :", subprocess.list2cmdline(cmd), "(dans %s)" % args.sys_dir)
    if args.dry_run:
        return 0
    if not os.path.isfile(xwpf):
        print("ERREUR : %s absent" % xwpf, file=sys.stderr); return 2

    before_logs = set(os.path.basename(p) for p in watch.glob.glob(os.path.join(args.log_dir, "a5pmmaj_sql_*.log")))
    before_pids = set(list_pids())
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=args.sys_dir, env=env)
    print("Xwpf PID %d lance a %s" % (proc.pid, time.strftime("%H:%M:%S")))

    dialog_log = os.path.join(args.copy_to, "dialogs_%s.log" % time.strftime("%Y%m%d%H%M%S")) if args.copy_to else None
    seen = set(); log_path = None; last_report = 0; st = None
    while True:
        if log_path is None:
            new = sorted(set(os.path.basename(p) for p in watch.glob.glob(os.path.join(args.log_dir, "a5pmmaj_sql_*.log"))) - before_logs)
            if new:
                log_path = os.path.join(args.log_dir, new[0]); print("journal :", log_path)
        pids = {p: n for p, n in list_pids().items() if p not in before_pids}
        for hwnd, pid, title, texts in find_dialogs(set(pids)):
            key = (hwnd, title, tuple(texts))
            if key in seen:
                continue
            seen.add(key)
            line = "%s BOITE pid=%d (%s) titre=%r texte=%r" % (time.strftime("%H:%M:%S"), pid, pids[pid], title, " | ".join(texts))
            print(line)
            if dialog_log:
                os.makedirs(args.copy_to, exist_ok=True)
                with open(dialog_log, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            if args.close_dialogs:
                user32.PostMessageW(hwnd, WM_CLOSE, 0, 0); print("   -> WM_CLOSE envoye")
        if log_path and time.time() - last_report >= args.interval:
            st = watch.parse(log_path); print(watch.summary(st)); print("-" * 60); last_report = time.time()
            if st["termine"]:
                break
        if proc.poll() is not None and not pids:
            print("Xwpf termine (code %s), plus de processus Divalto" % proc.returncode)
            if log_path:
                st = watch.parse(log_path); print(watch.summary(st))
            break
        time.sleep(args.dialog_interval)
    duree = int(time.time() - t0)
    print("duree totale : %d min %02d s" % (duree // 60, duree % 60))
    if log_path and args.copy_to:
        os.makedirs(args.copy_to, exist_ok=True)
        print("journal copie :", shutil.copy2(log_path, args.copy_to))
    return 0 if (st and st["succes"]) else 1


if __name__ == "__main__":
    sys.exit(main())
