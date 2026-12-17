# -*- coding: utf-8 -*-
"""Charge par Python au demarrage de chaque processus des tests de bout en bout.

Les tests posent ce repertoire en tete de PYTHONPATH : Python importe alors ce module
avant tout script, dans le processus de test ET dans ceux que les scripts du skill
lancent eux-memes (`py push_entry.py`, puis `gh`). Tout appel a `gh` y est redirige vers
`faux_gh.py`. Rien d'autre n'est touche.

Il ne fait RIEN si FAUX_GH_ETAT n'est pas posee : un PYTHONPATH pose par erreur n'active
pas le faux. Filet en plus, pose par les tests : un GH_CONFIG_DIR vide et aucun jeton, pour
qu'un `gh` reel atteint par un chemin non redirige ne soit meme pas authentifie.
"""
import os
import subprocess
import sys

if os.environ.get("FAUX_GH_ETAT"):
    _FAUX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "faux_gh.py")
    _Popen = subprocess.Popen

    class _PopenRedirige(_Popen):
        def __init__(self, args, *a, **kw):
            if isinstance(args, (list, tuple)) and args and \
                    os.path.basename(str(args[0])).lower() in ("gh", "gh.exe"):
                args = [sys.executable, _FAUX] + [str(x) for x in args[1:]]
            super().__init__(args, *a, **kw)

    # subprocess.run construit son Popen a l'appel : ce remplacement couvre les deux.
    subprocess.Popen = _PopenRedirige
