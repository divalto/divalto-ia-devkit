"""Tests des hooks : l'entree standard est du JSON UTF-8, et c'est ainsi qu'il faut la lire.

Claude Code ecrit l'entree d'un hook en JSON UTF-8 BRUT : un `e` accentue y arrive sur
deux octets (`C3 A9`), il n'est pas echappe en `\\u00e9`. Les hooks la lisaient avec
`json.load(sys.stdin)`, c'est-a-dire dans l'encodage de la CONSOLE -- cp1252 sous Windows.
Un chemin comme `Developpements` accentue devenait `DÃ©veloppements`, introuvable, et
chaque hook se trompait en silence :

- le hook de demarrage ne voyait plus le workspace et se taisait ;
- le hook de push annoncait « push non configure » alors que la config etait la ;
- le garde-fou de version diva-mcp ne trouvait plus le transcript et LAISSAIT PASSER.

Les suites existantes ne pouvaient pas le voir : elles construisent leur entree avec
`json.dumps(...)`, qui echappe tout caractere non ASCII -- donc une entree que cp1252
decode sans dommage.

Chaque cas discriminant envoie l'entree telle que Claude Code l'ecrit, dans un chemin
accentue, et TOMBE sur la version d'avant correction. L'encodage de la console du hook
est FORCE a cp1252 (`PYTHONIOENCODING`) : sans ce forcage, le cas passerait sur une
machine deja configuree en UTF-8, et un cas qui ne peut pas echouer ne protege rien.

Aucun appel `gh`, aucun reseau : le push lance est un bouchon local.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent


def _env(faux_home: Path) -> dict:
    """Environnement du hook : console en cp1252, rien d'herite qui masquerait le defaut."""
    env = dict(os.environ)
    for k in ("PYTHONUTF8", "PYTHONIOENCODING", "CLAUDE_PROJECT_DIR"):
        env.pop(k, None)
    env["PYTHONIOENCODING"] = "cp1252"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # Aucune config globale reelle ne doit etre lue : ~/.claude est un repertoire jetable.
    env["USERPROFILE"] = str(faux_home)
    env["HOME"] = str(faux_home)
    return env


def _brut(obj) -> bytes:
    """L'entree telle que Claude Code l'ecrit : UTF-8, non-ASCII NON echappe."""
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def _lancer(hook: Path, octets: bytes, env: dict, cwd: Path):
    r = subprocess.run([sys.executable, str(hook)], input=octets, capture_output=True,
                       env=env, cwd=str(cwd), timeout=60)
    return r.returncode, r.stdout, r.stderr


class _Atelier(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.racine = Path(self._tmp.name)
        self.faux_home = self.racine / "faux_home"
        (self.faux_home / ".claude").mkdir(parents=True)
        self.env = _env(self.faux_home)
        # Le repertoire accentue : c'est le seul ingredient du defaut.
        self.accentue = self.racine / "Développements Hélène"
        self.accentue.mkdir()

    def tearDown(self):
        self._tmp.cleanup()


class TestHookDeDemarrage(_Atelier):
    """`check_retex_present.py` : la racine du workspace vient du champ `cwd`."""

    HOOK = HOOKS_DIR / "check_retex_present.py"

    def _message(self, ws: Path) -> bytes:
        """Lance le hook AILLEURS que dans le workspace (et hors de ses parents).

        Le repertoire courant est le dernier repli du hook : lance depuis un PARENT du
        workspace, un hook qui n'appellerait meme pas son entree standard y trouverait la
        source DIVA et passerait le cas. Mesure : la mutation « ne plus lire stdin »
        survivait a cette suite. Le repli est teste a part (cas 5 de la suite voisine)."""
        (ws / "module.dhsp").write_bytes(b"x\r\n")
        ailleurs = self.racine / "lancement_neutre"
        ailleurs.mkdir(exist_ok=True)
        code, out, _ = _lancer(self.HOOK, _brut({"cwd": str(ws),
                                                 "hook_event_name": "SessionStart"}),
                               self.env, ailleurs)
        self.assertEqual(code, 0, "un hook de demarrage sort toujours en 0")
        return out

    def test_un_workspace_accentue_est_vu(self):
        """TOMBE avant correction : le chemin decode en cp1252 n'existait pas, le hook ne
        trouvait aucun signal et se taisait -- le defaut meme qu'il devait signaler."""
        ws = self.accentue / "ws_client"
        ws.mkdir()
        self.assertTrue(self._message(ws).strip(),
                        "workspace DIVA sans RETEX, chemin accentue : le hook s'est tu")

    def test_temoin_le_meme_workspace_en_ascii(self):
        """TEMOIN : passe dans les deux etats du code. Il montre que seul l'accent fait la
        difference dans le cas precedent."""
        ws = self.racine / "ws_ascii"
        ws.mkdir()
        self.assertTrue(self._message(ws).strip())


class TestHookDePush(_Atelier):
    """`push_retex_to_github.py` : le chemin du RETEX vient de `tool_input.file_path`."""

    BOUCHON = "import sys\nprint('BOUCHON-LANCE', sys.argv[1:])\n"

    def test_la_config_locale_d_un_retex_accentue_est_trouvee(self):
        """TOMBE avant correction : le hook cherchait `.retex-github.json` a cote d'un
        chemin qui n'existe pas, annoncait « push non configure » et ne lancait rien --
        alors que la config etait la."""
        atelier = self.racine / "atelier"
        (atelier / "hooks").mkdir(parents=True)
        shutil.copy2(HOOKS_DIR / "push_retex_to_github.py", atelier / "hooks")
        scripts = atelier / "skills" / "pushing-retex-to-github" / "scripts"
        scripts.mkdir(parents=True)
        (scripts / "push_new_entries.py").write_text(self.BOUCHON, encoding="utf-8")

        ws = self.accentue / "ws_push"
        ws.mkdir()
        retex = ws / "RETEX-skills.md"
        retex.write_text("# RETEX\n", encoding="utf-8")
        (ws / ".retex-github.json").write_text('{"repo": "org/depot"}', encoding="utf-8")
        (ws / ".retex-pushed.json").write_text("{}", encoding="utf-8")

        charge = {"tool_name": "Edit",
                  "tool_input": {"file_path": str(retex), "old_string": "a",
                                 "new_string": "é"}}
        code, out, _ = _lancer(atelier / "hooks" / "push_retex_to_github.py",
                               _brut(charge), self.env, self.racine)
        self.assertEqual(code, 0)
        self.assertNotIn(b"configur", out,
                         "faux diagnostic « push non configure » : %r" % out[:120])
        journal = ws / ".retex-push.out.log"
        fin = time.monotonic() + 25
        contenu = ""
        while time.monotonic() < fin:
            if journal.exists():
                contenu = journal.read_text(encoding="utf-8", errors="replace")
                if "BOUCHON-LANCE" in contenu:
                    break
            time.sleep(0.2)
        self.assertIn("BOUCHON-LANCE", contenu, "le push n'a pas ete lance")
        # Le push detache garde un handle sur le journal : on le laisse le rendre.
        time.sleep(0.5)


class TestGardeFouDeVersion(_Atelier):
    """`check_mcp_version.py` : le transcript vient de `transcript_path`. S'il est
    introuvable, le hook LAISSE PASSER -- une lecture ratee y est donc une porte ouverte."""

    HOOK = HOOKS_DIR / "check_mcp_version.py"
    OUTIL = "mcp__plugin_divalto-devkit_diva-mcp__search_code"

    def _transcript(self, texte_utilisateur: str) -> Path:
        dossier = self.accentue / ".claude" / "projects" / "p"
        dossier.mkdir(parents=True, exist_ok=True)
        tr = dossier / "session.jsonl"
        tr.write_text(json.dumps({"type": "user", "message": {
            "role": "user", "content": texte_utilisateur}}) + "\n", encoding="utf-8")
        return tr

    def _appel(self, transcript: Path, version="X.13"):
        charge = {"tool_name": self.OUTIL,
                  "tool_input": {"version": version, "query": "calcul"},
                  "transcript_path": str(transcript)}
        return _lancer(self.HOOK, _brut(charge), self.env, self.racine)

    def test_une_version_jamais_dite_est_bloquee_meme_sous_un_profil_accentue(self):
        """TOMBE avant correction : exit 0. Le transcript d'un utilisateur dont le nom de
        profil Windows est accentue n'etait jamais trouve, et le garde-fou laissait passer
        un appel sur une version que personne n'avait validee."""
        code, _, err = self._appel(self._transcript("cherche la fonction de calcul"))
        self.assertEqual(code, 2, "le garde-fou a laisse passer : %r" % err[:160])

    def test_temoin_une_version_dite_passe(self):
        """TEMOIN : passe dans les deux etats du code (avant correction, parce que le
        transcript n'etait pas lu du tout). Avec le cas precedent, il montre que le
        transcript est LU, et pas seulement qu'on bloque tout."""
        code, _, err = self._appel(self._transcript("on travaille en X.13"))
        self.assertEqual(code, 0, err[:160])

    def test_une_entree_inattendue_ne_fait_pas_passer_l_appel(self):
        """TOMBE avant correction : `tool_input` non-objet levait AttributeError, exit 1 +
        trace. Pour un PreToolUse, tout code autre que 2 LAISSE PASSER : le garde-fou
        s'ouvrait sur l'entree qu'il ne comprenait pas. Il manque la version, donc il
        bloque -- comme pour tout appel sans version."""
        for charge in ({"tool_name": self.OUTIL, "tool_input": []},
                       {"tool_name": self.OUTIL, "tool_input": "X.13"},
                       {"tool_name": self.OUTIL, "tool_input": None}):
            code, _, err = _lancer(self.HOOK, _brut(charge), self.env, self.racine)
            self.assertEqual(code, 2, "%r -> exit %d" % (charge["tool_input"], code))
            self.assertNotIn(b"Traceback", err, "%r -> trace Python" % charge["tool_input"])
        # Une entree qui ne designe PAS un outil diva-mcp reste hors sujet : exit 0, sans trace.
        for charge in ({"tool_name": 5}, {"tool_name": None}, {"tool_name": "Edit",
                                                               "tool_input": []}):
            code, _, err = _lancer(self.HOOK, _brut(charge), self.env, self.racine)
            self.assertEqual(code, 0, "%r -> exit %d" % (charge, code))
            self.assertNotIn(b"Traceback", err, "%r -> trace Python" % charge)

    def test_un_transcript_non_textuel_ne_fait_pas_passer_l_appel(self):
        """TOMBE avant correction : `transcript_path` non-chaine levait dans os.path.exists."""
        charge = {"tool_name": self.OUTIL, "tool_input": {"version": "X.13"},
                  "transcript_path": 5}
        code, _, err = _lancer(self.HOOK, _brut(charge), self.env, self.racine)
        self.assertIn(code, (0, 2), "exit %d : %r" % (code, err[-160:]))
        self.assertNotIn(b"Traceback", err)

    def test_le_message_de_blocage_reste_lisible_en_utf8(self):
        """GARDE-FOU, passe dans les deux etats : il protege contre une correction faite
        a moitie. Avant, l'entree lue en cp1252 puis reecrite en cp1252 sur stderr
        retombait par chance sur les octets d'origine. Corriger la LECTURE sans corriger
        l'ECRITURE ferait sortir un `e` accentue en cp1252 -- illisible pour qui lit la
        sortie en UTF-8."""
        code, _, err = self._appel(self._transcript("rien"), version="X.13é")
        self.assertEqual(code, 2)
        self.assertIn("X.13é", err.decode("utf-8", "replace"),
                      "message de blocage illisible : %r" % err[:200])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
