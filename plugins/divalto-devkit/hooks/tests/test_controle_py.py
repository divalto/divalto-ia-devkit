# -*- coding: utf-8 -*-
"""Cas de test du controle du lanceur `py`, declare en PowerShell dans hooks.json (SessionStart).

Tous les hooks du devkit sont lances par `py`. Sans lanceur dans le PATH vu par Claude Code, aucun
ne s'execute : la protection de l'encodage DIVA et celle du plugin sont desactivees, et Claude Code
ne le dit que par un avis d'erreur non bloquant, que le collaborateur ne voit pas forcement (#946).
Un controle ecrit en Python ne pourrait pas dire que Python manque : celui-ci est en PowerShell
(le devkit ne tourne que sous Windows), il n'ecrit qu'un `systemMessage`, et il ne bloque rien.

Le controle est lance tel que hooks.json le declare, avec un PATH restreint passe au seul
sous-processus. LOCALAPPDATA reste le vrai : un LOCALAPPDATA factice fait telecharger un runtime
au Python install manager.

Lancer :
    py hooks/tests/test_controle_py.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DECLARATION = Path(__file__).resolve().parent.parent / "hooks.json"


def controles():
    d = json.loads(DECLARATION.read_text(encoding="utf-8"))
    return [(e.get("matcher"), h) for e in d.get("hooks", {}).get("SessionStart", [])
            for h in e.get("hooks", []) if h.get("command") == "powershell"]


def lancer(h, path):
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell",
                      "v1.0", "powershell.exe")
    t = time.monotonic()
    r = subprocess.run([ps] + h["args"], capture_output=True, env=dict(os.environ, PATH=path),
                       timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip(), time.monotonic() - t


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    trouves = controles()
    cas("#946 -- un controle du lanceur est declare, une fois, au demarrage (startup), en PowerShell",
        len(trouves) == 1 and trouves[0][0] == "startup", str(trouves)[:200])
    if len(trouves) != 1:
        print("\nBILAN : %d cas en ECHEC" % len(echecs))
        return 1
    h = trouves[0][1]
    script = (h.get("args") or [""])[-1]
    cas("il execute py (la presence d'un alias dans le PATH ne prouve rien) et fait taire toute sa "
        "sortie (*>$null) : seul le JSON doit sortir",
        h.get("args", [])[:3] == ["-NoProfile", "-NonInteractive", "-Command"]
        and "& py -c 'import sys' *>$null" in script, script[:160])

    if sys.platform != "win32" or not shutil.which("powershell"):
        print("  SAUTE l'execution : pas de PowerShell sur ce poste")
    else:
        systeme = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        sans_py = os.pathsep.join([systeme, os.path.join(systeme, "WindowsPowerShell", "v1.0")])
        rc, out, duree = lancer(h, sans_py)
        try:
            message = json.loads(out).get("systemMessage", "")
        except ValueError:
            message = ""
        cas("#946 -- sans py dans le PATH : un systemMessage le dit, en JSON seul sur la sortie",
            "py" in message and "redemarrez Claude Code" in message, "sortie %r" % out[:160])
        cas("decision -- il previent sans bloquer : code de sortie 0 meme quand py manque",
            rc == 0, "exit %d" % rc)
        # Un py PRESENT mais inoperant (le stub d'un alias, un lanceur casse) : c'est son code de
        # sortie qui compte, pas sa presence dans le PATH.
        faux = Path(tempfile.mkdtemp(prefix="faux_py_"))
        try:
            (faux / "py.bat").write_bytes(b"@exit /b 103\r\n")
            rc, out, duree = lancer(h, os.pathsep.join([str(faux), sans_py]))
            try:
                message = json.loads(out).get("systemMessage", "")
            except ValueError:
                message = ""
            cas("un py present mais qui echoue (code 103) : le message le dit aussi",
                rc == 0 and "py" in message, "exit %d, sortie %r" % (rc, out[:160]))
        finally:
            shutil.rmtree(faux, ignore_errors=True)
        if shutil.which("py"):
            rc, out, duree = lancer(h, os.environ.get("PATH", ""))
            cas("avec py : silence et exit 0 (%.1f s)" % duree, rc == 0 and out == "",
                "exit %d, sortie %r" % (rc, out[:160]))
        else:
            print("  SAUTE le temoin avec py : py absent de ce poste")

    print("")
    if echecs:
        print("BILAN : %d cas en ECHEC" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
