#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Controle un dictionnaire standard Divalto avec sa surcharge via `xwin7 -action fusiondico`.

xwin7 charge le dictionnaire standard (.dhsd) avec sa surcharge `<nom>u.dhsd` (cherchee d'abord
dans le meme repertoire, sinon par les implicites du profil), execute le controle du dictionnaire
(chevauchement, trou, depassement de taille, doublon, taille memoire, index) a l'ouverture et avant
l'ecriture de la fusion, et journalise chaque message dans le fichier `-output`.

Pieges contournes ici (comportement observe de xwin7) :
- si le controle a l'ouverture trouve des erreurs, xwin7 affiche une boite modale
  "Xwin - Dictionnaire" MEME en mode pilote, et le journal n'est ecrit qu'a la fin : il faut
  fermer la boite (WM_CLOSE ; WM_COMMAND IDOK et BM_CLICK sont ignores), jamais tuer xwin7 ;
- d'autres boites apparaissent pour les commentaires de dictionnaire absents (.dhdt), une par
  champ commente, sans effet sur le controle : d'ou une scrutation rapide ;
- le journal prefixe TOUT par `[ERROR]`, y compris des messages informatifs ("fait passer la
  version du dictionnaire...") : le verdict fiable est la presence du fichier de fusion ;
- xwin7 coupe au premier tiret un argument passe SANS guillemets (`.../x-y/gtfdd.dhsd` devient
  `.../x`) : ni journal ni fusion, code 0. `subprocess` n'en met qu'aux arguments qui contiennent
  un espace ; d'ou une ligne de commande construite ici, valeurs toujours entre guillemets, options
  nues (entre guillemets, xwin7 ne les reconnait plus : TIMEOUT mesure). Le scratchpad d'une
  session Claude Code (`.../claude/C--Developpements-...`) etait dans ce cas ;
- sans fusion, un journal absent ou sans erreur ne prouve rien : verdict INDETERMINE, pas KO
  (filet de securite si un autre cas se presente). La boite "il y a eu des erreurs lors du
  chargement" fermee prouve en revanche un KO, meme sans journal.

Usage :
    py xwin_fusiondico.py --dico-origine <dir>\\gtfdd.dhsd --project "<...>.dhpt" --profile <profil>
Sortie JSON : dico, exit_code, timed_out, modals_closed[], total_errors, errors[], fusion_written,
              output, duration_sec, verdict (OK / KO / INDETERMINE / TIMEOUT / ERREUR_XWIN7), motif
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import time

WM_CLOSE = 0x0010
DIALOG_CLASS = "#32770"
DEFAULT_XWIN7 = r"C:\divalto\sys\xwin7.exe"

_user32 = ctypes.windll.user32 if os.name == "nt" else None
if _user32 is not None:
    _EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    _user32.EnumWindows.argtypes = [_EnumWindowsProc, wt.LPARAM]
    _user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    _user32.IsWindowVisible.argtypes = [wt.HWND]
    _user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
    _user32.FindWindowExW.restype = wt.HWND
    _user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]


def _window_text(hwnd):
    buf = ctypes.create_unicode_buffer(2048)
    _user32.GetWindowTextW(hwnd, buf, 2048)
    return buf.value


def dialog_text(hwnd):
    """Texte des controles Static de la boite (= message affiche), sur une ligne."""
    parts, child = [], None
    while True:
        child = _user32.FindWindowExW(hwnd, child, "Static", None)
        if not child:
            break
        txt = _window_text(child)
        if txt:
            parts.append(" ".join(txt.split()))
    return " ".join(parts)


def find_dialogs(pid):
    """Boites de dialogue (classe #32770) visibles appartenant au processus : [(hwnd, titre, texte)]."""
    found = []

    def _cb(hwnd, _):
        owner = wt.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _user32.IsWindowVisible(hwnd):
            cls = ctypes.create_unicode_buffer(128)
            _user32.GetClassNameW(hwnd, cls, 128)
            if cls.value == DIALOG_CLASS:
                found.append((hwnd, _window_text(hwnd), dialog_text(hwnd)))
        return True

    _user32.EnumWindows(_EnumWindowsProc(_cb), 0)
    return found


def close_dialog(hwnd):
    return bool(_user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def parse_journal(path):
    """Journal xwin7 : `[TOTAL_ERRORS]n` puis une ligne `[ERROR]...` par message.

    Chaque erreur de controle apparait deux fois (controle a l'ouverture puis avant la fusion) :
    on dedoublonne. Le prefixe `Dictionnaire : <chemin>. ` est retire (le chemin est connu).
    """
    total, errors = None, []
    if not os.path.isfile(path):
        return total, errors
    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if line.startswith("[TOTAL_ERRORS]"):
                try:
                    total = int(line[len("[TOTAL_ERRORS]"):].strip())
                except ValueError:
                    total = None
                continue
            if line.startswith("[ERROR]"):
                msg = line[len("[ERROR]"):].strip()
                if msg.lower().startswith("dictionnaire : "):
                    cut = msg.lower().find(".dhsd.")
                    if cut >= 0:
                        msg = msg[cut + len(".dhsd."):].strip()
                if msg not in errors:
                    errors.append(msg)
    return total, errors


def build_command(xwin7, options, flags=()):
    """Ligne de commande xwin7 : options nues, valeurs toujours entre guillemets (cf. en-tete)."""
    parts = [subprocess.list2cmdline([xwin7])]
    for opt, value in options:
        parts.append('%s "%s"' % (opt, value))
    return " ".join(parts + list(flags))


def compute_verdict(timed_out, returncode, fusion_written, total, errors, modals, journal_exists):
    """(verdict, motif). Sans fusion, seule une erreur au journal ou la boite d'erreurs prouve un KO."""
    if timed_out:
        return "TIMEOUT", ""
    if returncode != 0:
        return "ERREUR_XWIN7", ""
    if fusion_written:
        return "OK", ""                      # la fusion n'est ecrite que si le controle passe
    if total or errors or any("erreurs lors du chargement" in m for m in modals):
        return "KO", ""
    if not journal_exists:
        constat = "xwin7 n'a ecrit ni journal ni fusion"
    elif total is None:
        constat = "journal sans [TOTAL_ERRORS] et fusion non ecrite"
    else:
        constat = "journal sans erreur mais fusion non ecrite"
    return "INDETERMINE", ("%s : controle non concluant, rien ne prouve une erreur du dictionnaire. Lire les "
                           "boites fermees (modals_closed) et relancer sur une copie placee sous le projet "
                           "(ex. <projet>\\migration\\controle_dicos)" % constat)


def run_control(dico_origine, project, profile, dico_fusion=None, output=None, xwin7=DEFAULT_XWIN7,
                user="root", timeout_sec=300, poll_sec=0.15, verbose=False):
    # Chemins absolus obligatoires : un chemin relatif est resolu par xwin7 via les implicites
    # du profil ("absent ou inaccessible" dans le journal), pas depuis le repertoire courant.
    dico_origine = os.path.normpath(os.path.abspath(dico_origine))
    project = os.path.normpath(os.path.abspath(project))
    xwin7 = os.path.normpath(os.path.abspath(xwin7))
    if dico_fusion:
        dico_fusion = os.path.normpath(os.path.abspath(dico_fusion))
    if output:
        output = os.path.normpath(os.path.abspath(output))
    if not os.path.isfile(dico_origine):
        raise FileNotFoundError("DicoOrigine introuvable : %s" % dico_origine)
    if not os.path.isfile(xwin7):
        raise FileNotFoundError("xwin7 introuvable : %s" % xwin7)
    if not os.path.isfile(project):
        raise FileNotFoundError("projet introuvable : %s" % project)

    dico_dir = os.path.dirname(dico_origine)
    dico_name = os.path.basename(dico_origine)
    dico_base = os.path.splitext(dico_name)[0]
    dico_fusion = dico_fusion or os.path.join(dico_dir, "fusion", dico_name)
    output = output or os.path.join(dico_dir, "xwin_%s.txt" % dico_base)
    os.makedirs(os.path.dirname(dico_fusion), exist_ok=True)
    for stale in (dico_fusion, output):
        if os.path.exists(stale):
            os.remove(stale)

    env = dict(os.environ, X_USER=user, SILENCE="1")
    args = build_command(xwin7, [("-action", "fusiondico"), ("-project", project), ("-profile", profile),
                                 ("-user", user), ("-dicoOrigine", dico_origine), ("-dicoFusion", dico_fusion),
                                 ("-output", output)], ["-outputall"])
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 7                                   # SW_SHOWMINNOACTIVE
    start = time.time()
    proc = subprocess.Popen(args, env=env, startupinfo=startup)

    modals, seen, timed_out = [], set(), False
    while proc.poll() is None:
        for hwnd, title, text in find_dialogs(proc.pid):
            if close_dialog(hwnd) and hwnd not in seen:
                seen.add(hwnd)
                modals.append("%s [%s] %s" % (time.strftime("%H:%M:%S"), title, text))
                if verbose:
                    print("boite fermee : [%s] %s" % (title, text), file=sys.stderr)
        if time.time() - start > timeout_sec:
            timed_out = True
            proc.kill()
            break
        time.sleep(poll_sec)
    proc.wait()

    total, errors = parse_journal(output)
    fusion_written = os.path.isfile(dico_fusion)
    verdict, motif = compute_verdict(timed_out, proc.returncode, fusion_written, total, errors, modals,
                                     os.path.isfile(output))
    return {
        "dico": os.path.abspath(dico_origine),
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "modals_closed": modals,
        "total_errors": total,
        "errors": errors,
        "fusion_written": fusion_written,
        "fusion": dico_fusion,
        "output": output,
        "duration_sec": round(time.time() - start, 1),
        "verdict": verdict,
        "motif": motif,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Controle d'un dictionnaire avec sa surcharge (xwin7 fusiondico)")
    parser.add_argument("--dico-origine", required=True, help="dictionnaire standard .dhsd (surcharge a cote ou par implicites)")
    parser.add_argument("--project", required=True, help="projet .dhpt charge par xwin7")
    parser.add_argument("--profile", required=True, help="profil du projet")
    parser.add_argument("--dico-fusion", default=None, help="dictionnaire fusionne (defaut : <dir>\\fusion\\<nom>) ; jamais dans un dossier VersionXn")
    parser.add_argument("--output", default=None, help="journal xwin7 (defaut : <dir>\\xwin_<nom>.txt)")
    parser.add_argument("--xwin7", default=DEFAULT_XWIN7)
    parser.add_argument("--user", default="root")
    parser.add_argument("--timeout", type=int, default=300, help="secondes avant de tuer xwin7")
    parser.add_argument("--poll", type=float, default=0.15, help="periode de scrutation des boites (s)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_control(args.dico_origine, args.project, args.profile, args.dico_fusion, args.output,
                             args.xwin7, args.user, args.timeout, args.poll, args.verbose)
    except FileNotFoundError as exc:
        print("ERREUR : %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["verdict"] == "OK" else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
