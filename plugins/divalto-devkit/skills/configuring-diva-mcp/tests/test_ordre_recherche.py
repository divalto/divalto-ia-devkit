#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'ordre de recherche que `locate_mcp_json.py --help` annonce est celui que le code suit.

Le `--help` affiche la docstring du script (`description=__doc__`). Elle placait la remontee
depuis le repertoire courant AVANT l'install marketplace ; le code cherche l'install marketplace
d'abord (emplacement reellement charge par Claude Code), comme le dit SKILL.md.

Le cas fabrique un poste (un HOME temporaire avec un cache marketplace, CLAUDE_PLUGIN_ROOT,
un repertoire courant), lit l'ordre REEL des candidats (`candidate_paths`), et le confronte a
l'ordre des etapes numerotees du `--help`.

Lancer :
    py configuring-diva-mcp/tests/test_ordre_recherche.py
"""
import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "locate_mcp_json.py")

# Etape -> (mot qui la reconnait dans une ligne numerotee du --help, prefixe du `via` du code)
ETAPES = [
    ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", ("CLAUDE_PLUGIN_ROOT",)),
    ("marketplace", "marketplace", ("cache marketplace", "source marketplace")),
    ("remontee", "remontee", ("adjacent au cwd", "plugins/divalto-devkit sous", "plugin/ sous")),
    ("defaut", "par defaut", ("Claude Code defaut",)),
]


def ordre_du_code():
    spec = importlib.util.spec_from_file_location("locate_mcp_json", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="zz_ordre_"))
    vraie_home, env_avant = pathlib.Path.home, os.environ.get("CLAUDE_PLUGIN_ROOT")
    try:
        mcp = tmp / "home" / ".claude" / "plugins" / "cache" / "zz" / "divalto-devkit" / "1.0" / ".mcp.json"
        mcp.parent.mkdir(parents=True)
        mcp.write_text("{}", encoding="utf-8")
        (tmp / "cwd").mkdir()
        pathlib.Path.home = classmethod(lambda cls: tmp / "home")
        os.environ["CLAUDE_PLUGIN_ROOT"] = str(tmp / "racine_plugin")
        vias = [via for _p, via in mod.candidate_paths(tmp / "cwd")]
    finally:
        pathlib.Path.home = vraie_home
        if env_avant is None:
            os.environ.pop("CLAUDE_PLUGIN_ROOT", None)
        else:
            os.environ["CLAUDE_PLUGIN_ROOT"] = env_avant
        shutil.rmtree(tmp, ignore_errors=True)
    ordre = []
    for via in vias:
        nom = next((n for n, _mot, prefixes in ETAPES if via.startswith(prefixes)), "?" + via)
        if nom not in ordre:
            ordre.append(nom)
    return ordre


def ordre_du_help():
    r = subprocess.run([sys.executable, "-B", SCRIPT, "--help"], capture_output=True)
    aide = r.stdout.decode("utf-8", "replace")
    # argparse recompose la description en paragraphe : les etapes numerotees se suivent sur une
    # meme ligne. On decoupe donc le texte aplati sur « <chiffre>. ».
    # La derniere etape s'arrete ou commence la liste des options (dont l'aide de --cwd dit
    # « remontee »). Dans une etape, le mot reconnu est celui qui vient le premier.
    plat = " ".join(aide.split()).split(" options:")[0]
    ordre = []
    for ligne in re.split(r"(?:^|\s)\d\.\s", plat)[1:]:
        vus = [(ligne.lower().find(mot.lower()), n) for n, mot, _p in ETAPES if mot.lower() in ligne.lower()]
        nom = min(vus)[1] if vus else None
        if nom and nom not in ordre:
            ordre.append(nom)
    return ordre, aide


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(titre, ok, detail=""):
        print(("  OK    %s" % titre) if ok else ("  ECHEC %s  -- %s" % (titre, detail)))
        if not ok:
            echecs.append(titre)

    code = ordre_du_code()
    aide, brut = ordre_du_help()
    cas("1. le code est lu : les quatre etapes, chacune reconnue",
        sorted(code) == sorted(n for n, _m, _p in ETAPES), "%r" % code)
    cas("2. le --help nomme les quatre etapes", sorted(aide) == sorted(n for n, _m, _p in ETAPES),
        "%r -- %s" % (aide, brut[:300]))
    cas("3. le --help les donne dans l'ordre du code", aide == code, "help %r / code %r" % (aide, code))

    print("")
    if echecs:
        print("BILAN : %d/3 cas en ECHEC" % len(echecs))
        return 1
    print("BILAN : 3/3 cas OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
