"""Tests du hook push_retex_to_github : un workspace dont l'envoi n'a jamais ete initialise n'envoie rien.

Decision : une config trouvee -- souvent la config globale, partagee entre workspaces -- et
aucun suivi `.retex-pushed.json` a cote du RETEX, c'est un workspace NON INITIALISE. Le hook
lancait pourtant le push, et chaque entree existante, « absente du suivi », partait d'un coup :
un backfill sans la confirmation qu'il exige. Il ne lance plus rien et le dit, a chaque
ecriture du RETEX. Le message « non configure » cite `--global` et la facon d'envoyer
l'entree qu'on vient d'ecrire (`--ids`) (#779).

Le hook est charge dans ce processus ; `subprocess.Popen` est remplace par un enregistreur :
aucun push n'est lance, aucun appel `gh`. Le repertoire personnel est remplace par un
repertoire du test (verifie avant chaque cas) : aucune config reelle n'est lue.

Lancer :  py hooks/tests/test_push_retex_initialisation.py
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "push_retex_to_github.py"


def _charge_hook():
    spec = importlib.util.spec_from_file_location("hook_push_retex_init", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestWorkspaceNonInitialise(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zz_hook_init_", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.racine = Path(self._tmp.name)
        self.home = self.racine / "faux_home"
        (self.home / ".claude").mkdir(parents=True)
        self.ws = self.racine / "ws"
        self.ws.mkdir()
        self.retex = self.ws / "RETEX-skills.md"
        self.retex.write_text("# RETEX\n", encoding="utf-8")

    def _declencher(self):
        """Lance le hook comme Claude Code apres une ecriture du RETEX. Rend (message, lancements)."""
        m = _charge_hook()
        lancements = []

        class _Enregistreur:
            def __init__(self, args, *a, **kw):
                lancements.append([str(x) for x in args])

        charge = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(self.retex)}})
        entree = io.TextIOWrapper(io.BytesIO(charge.encode("utf-8")), encoding="utf-8")
        sortie = io.StringIO()
        with mock.patch.dict(os.environ, {"USERPROFILE": str(self.home), "HOME": str(self.home)}):
            # Garde-fou : le repertoire personnel vu par le hook est bien le faux.
            self.assertEqual(Path.home().resolve(), self.home.resolve())
            with mock.patch.object(m.subprocess, "Popen", _Enregistreur), \
                    mock.patch.object(sys, "stdin", entree), mock.patch.object(sys, "stdout", sortie):
                with self.assertRaises(SystemExit) as fin:
                    m.main()
        self.assertEqual(fin.exception.code, 0, "le hook doit rester non bloquant")
        brut = sortie.getvalue().strip()
        message = json.loads(brut).get("systemMessage", "") if brut else ""
        return message, [l for l in lancements if any(x.endswith("push_new_entries.py") for x in l)]

    def _verifier_message_non_initialise(self, message):
        self.assertIn("n'est pas initialisé", message)
        self.assertIn("init_config.py", message)
        self.assertIn("--global", message)
        self.assertIn("--ids R-NNN", message)
        self.assertIsNone(re.search(r"R-0\d\d", message), "un numero d'entree reel dans le message")

    def test_config_locale_sans_suivi_rien_n_est_lance(self):
        """TOMBE sur l'etat d'avant : le push etait lance, et toutes les entrees partaient."""
        (self.ws / ".retex-github.json").write_text('{"repo": "org/depot"}', encoding="utf-8")
        message, lancements = self._declencher()
        self.assertEqual(lancements, [], "le push a ete lance sur un workspace non initialise")
        self._verifier_message_non_initialise(message)

    def test_config_globale_sans_suivi_rien_n_est_lance(self):
        """TOMBE sur l'etat d'avant. Le cas du poste multi-projets : la config globale est trouvee
        depuis un workspace qui n'a jamais ete initialise."""
        (self.home / ".claude" / ".retex-github.json").write_text('{"repo": "org/depot"}', encoding="utf-8")
        message, lancements = self._declencher()
        self.assertEqual(lancements, [], "le push a ete lance sur un workspace non initialise")
        self._verifier_message_non_initialise(message)

    def test_temoin_config_et_suivi_le_push_est_lance(self):
        """TEMOIN (passe aussi avant) : un workspace initialise lance son push, sans message."""
        (self.ws / ".retex-github.json").write_text('{"repo": "org/depot"}', encoding="utf-8")
        (self.ws / ".retex-pushed.json").write_text("{}", encoding="utf-8")
        message, lancements = self._declencher()
        self.assertEqual(len(lancements), 1, "le push n'a pas ete lance")
        self.assertEqual(message, "")

    def test_779_sans_config_le_message_cite_global_et_ids(self):
        """TOMBE sur l'etat d'avant : le message ne citait que `init_config.py` -- ni `--global` (poste
        a plusieurs workspaces), ni la facon d'envoyer l'entree qu'on vient d'ecrire."""
        message, lancements = self._declencher()
        self.assertEqual(lancements, [])
        self.assertIn("n'est pas configuré", message)
        self.assertIn("--global", message)
        self.assertIn("--ids R-NNN", message)
        self.assertIsNone(re.search(r"R-0\d\d", message), "un numero d'entree reel dans le message")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
