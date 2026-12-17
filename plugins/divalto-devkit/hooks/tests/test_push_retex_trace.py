"""Tests du hook push_retex_to_github : la trace du push detache.

Le hook est le chemin NOMINAL : le partenaire ecrit son RETEX, le push part tout seul.
Il partait avec `stdout=DEVNULL, stderr=DEVNULL` puis `sys.exit(0)` -- son verdict etait
donc jete par construction. Un push qui cree ses issues sans poser un seul label n'avait
aucun moyen de le dire, et c'est exactement ce qui s'est produit chez plusieurs
partenaires (issues #851, #940, #974).

Aucun appel `gh` n'est emis : le sous-processus lance est un bouchon local qui ecrit
deux marqueurs et sort.

Couvre :
- La sortie du push atterrit dans `.retex-push.out.log` (cas simule et cas reel detache).
- Le hook rend la main sans attendre la fin du push.
- Le log du skill n'est plus ECRASE quand le skill est introuvable.
- Le journal est borne, et c'est la FIN qui survit.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "push_retex_to_github.py"

# Bouchon de push : il ecrit sur les DEUX flux, attend, puis sort. L'attente sert a
# mesurer que le hook ne l'attend pas.
BOUCHON = """import sys, time
sys.stdout.write("MARQUEUR-STDOUT-{jeton}\\n")
sys.stdout.flush()
time.sleep({attente})
sys.stderr.write("MARQUEUR-STDERR-{jeton}\\n")
sys.stderr.flush()
"""


def _charge_hook():
    spec = importlib.util.spec_from_file_location("hook_push_retex", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _atelier(racine: Path, avec_skill: bool, attente: float = 0.0, jeton: str = "X",
             bouchon: str | None = None):
    """Monte une arborescence complete : hook + (eventuellement) bouchon + workspace.

    Le hook se localise par rapport a SON propre chemin : il faut donc le copier, pas
    l'appeler depuis le depot, sinon il trouverait le vrai script du skill.
    """
    hooks = racine / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy2(HOOK, hooks / HOOK.name)
    if avec_skill:
        scripts = racine / "skills" / "pushing-retex-to-github" / "scripts"
        scripts.mkdir(parents=True)
        (scripts / "push_new_entries.py").write_text(
            bouchon if bouchon is not None else BOUCHON.format(jeton=jeton, attente=attente),
            encoding="utf-8")
    ws = racine / "ws"
    ws.mkdir(parents=True)
    (ws / "RETEX-skills.md").write_text("# RETEX\n", encoding="utf-8")
    (ws / ".retex-github.json").write_text('{"repo": "org/depot"}', encoding="utf-8")
    # Un workspace initialise porte son suivi : sans lui, le hook ne lance rien.
    (ws / ".retex-pushed.json").write_text("{}", encoding="utf-8")
    return hooks / HOOK.name, ws


def _lancer_hook(chemin_hook: Path, retex: Path):
    """Lance le hook comme Claude Code le lance. Rend (code, duree en secondes)."""
    charge = json.dumps({"tool_input": {"file_path": str(retex)}})
    debut = time.monotonic()
    r = subprocess.run([sys.executable, str(chemin_hook)], input=charge,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    return r.returncode, time.monotonic() - debut


def _attendre_contenu(chemin: Path, attendu: str, limite: float = 25.0) -> str:
    """Attend que `attendu` apparaisse dans le fichier. Rend le contenu lu."""
    fin = time.monotonic() + limite
    contenu = ""
    while time.monotonic() < fin:
        if chemin.exists():
            contenu = chemin.read_text(encoding="utf-8", errors="replace")
            if attendu in contenu:
                return contenu
        time.sleep(0.2)
    return contenu


def _dossier_jetable():
    """Repertoire temporaire tolerant a un handle encore ouvert.

    Le sujet meme de ces cas est un process DETACHE qui ecrit dans un fichier du
    repertoire : sous Windows, tant qu'il n'a pas rendu son handle, le fichier ne peut
    pas etre supprime. Le menage echouait donc par intermittence -- selon l'ordre des
    suites, pas selon le code mesure.
    """
    return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)


def _attendre_relachement(chemin: Path, limite: float = 10.0) -> None:
    """Attend que le process detache rende son handle, pour que le menage aboutisse."""
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        try:
            with chemin.open("a"):
                pass
            chemin.unlink()
            return
        except OSError:
            time.sleep(0.2)


class TestTraceSimulee(unittest.TestCase):
    """Ce que le hook DONNE au process detache : un fichier ouvrable, pas DEVNULL."""

    def test_le_hook_ne_passe_plus_devnull(self):
        """TOMBE sur HEAD : `stdout` valait `subprocess.DEVNULL`, un entier -- ecrire
        dedans leve, et c'est le seul flux ou le verdict du push existe."""
        with tempfile.TemporaryDirectory() as d:
            ws = Path(d) / "ws"
            ws.mkdir()
            retex = ws / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()
            # Le VRAI nom du journal : la precondition portait sur un nom que le hook
            # n'emploie pas, elle etait donc vraie par construction.
            journal = ws / m.JOURNAL_SORTIE
            self.assertFalse(journal.exists(), "le journal ne doit pas preexister")

            m.config_present = lambda chemin: True
            m.suivi_present = lambda chemin: True
            m.find_skill_script = lambda: Path(d) / "faux_push.py"
            vus = {}

            def faux_popen(cmd, **kw):
                vus.update(kw)
                # Le vrai process ecrirait ici. S'il recoit DEVNULL, ceci leve.
                kw["stdout"].write("VERDICT-SIMULE\n")
                kw["stdout"].flush()
                return None

            charge = json.dumps({"tool_input": {"file_path": str(retex)}})
            # Une vraie entree standard porte des OCTETS (`.buffer`) : le hook les lit en
            # UTF-8. Un `StringIO` n'a pas de `.buffer` et ferait sortir le hook avant le
            # lancement -- le cas passerait alors a cote de ce qu'il mesure.
            entree = io.TextIOWrapper(io.BytesIO(charge.encode("utf-8")), encoding="utf-8")
            with mock.patch.object(m.subprocess, "Popen", faux_popen), \
                    mock.patch.object(sys, "stdin", entree):
                with self.assertRaises(SystemExit) as sortie:
                    m.main()
            self.assertEqual(sortie.exception.code, 0, "le hook doit rester non bloquant")
            self.assertNotEqual(vus["stdout"], m.subprocess.DEVNULL)
            self.assertEqual(vus["stderr"], m.subprocess.STDOUT,
                             "stderr doit rejoindre le meme flux, pas disparaitre")
            # Le push tourne DETACHE : l'entree standard est fermee (il ne lit rien), et sous
            # Windows il ne meurt pas avec la session (DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP).
            self.assertEqual(vus["stdin"], m.subprocess.DEVNULL, "le push detache ne doit rien lire")
            if os.name == "nt":
                self.assertEqual(vus["creationflags"], 0x00000008 | 0x00000200,
                                 "le push doit etre detache de la session")
            trace = (ws / m.JOURNAL_SORTIE).read_text(encoding="utf-8")
            self.assertIn("VERDICT-SIMULE", trace)
            self.assertIn("push declenche", trace, "chaque passage doit etre date et titre")

    def test_le_journal_est_ajoute_jamais_ecrase(self):
        """TOMBE sur HEAD (le journal n'existe pas). Un journal qui s'ecrase a chaque
        ecriture du RETEX ne conserve rien : le hook se declenche a chaque edition."""
        with tempfile.TemporaryDirectory() as d:
            ws = Path(d) / "ws"
            ws.mkdir()
            retex = ws / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()
            (ws / m.JOURNAL_SORTIE).write_text("PASSAGE-PRECEDENT\n", encoding="utf-8")
            f = m.ouvrir_journal(str(retex))
            self.assertIsNotNone(f)
            f.write("PASSAGE-COURANT\n")
            f.close()
            trace = (ws / m.JOURNAL_SORTIE).read_text(encoding="utf-8")
            self.assertIn("PASSAGE-PRECEDENT", trace)
            self.assertIn("PASSAGE-COURANT", trace)

    def test_le_journal_reste_supprimable_pendant_un_push(self):
        """Le handle est tenu par un push detache pendant toute sa duree. Sans le partage en
        SUPPRESSION, le repertoire du partenaire devient impossible a nettoyer (et le menage
        de ses propres outils echoue) tant que le push tourne."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            ws = Path(d) / "ws"
            ws.mkdir()
            retex = ws / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()
            f = m.ouvrir_journal(str(retex))
            self.assertIsNotNone(f)
            try:
                (ws / m.JOURNAL_SORTIE).unlink()
            except OSError as e:
                self.fail("journal non supprimable alors qu'un push le tient : %s" % e)
            finally:
                f.close()

    def test_sans_ajout_garanti_le_journal_reste_ouvert(self):
        """L'ajout garanti par le systeme passe par l'API Windows (`ctypes`). Si elle
        echoue, on retombe sur l'ouverture d'avant -- pas sur DEVNULL, et surtout pas sur
        une exception qui empecherait le lancement du push."""
        with tempfile.TemporaryDirectory() as d:
            ws = Path(d) / "ws"
            ws.mkdir()
            retex = ws / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()

            def _panne(chemin):
                raise RuntimeError("API indisponible (simule)")

            m._ouvrir_en_ajout = _panne
            f = m.ouvrir_journal(str(retex))
            self.assertIsNotNone(f, "le journal n'est plus ouvert : la trace est perdue")
            f.write("PASSAGE\n")
            f.close()
            self.assertIn("PASSAGE", (ws / m.JOURNAL_SORTIE).read_text(encoding="utf-8"))

    def test_le_journal_est_borne_et_c_est_la_fin_qui_survit(self):
        """TOMBE sur HEAD (la fonction est neuve). Sans borne, le journal grossirait a
        chaque edition du RETEX ; ecreter par la tete garde ce qu'on diagnostique."""
        with tempfile.TemporaryDirectory() as d:
            ws = Path(d) / "ws"
            ws.mkdir()
            retex = ws / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()
            journal = ws / m.JOURNAL_SORTIE
            # La borne annoncee par la page : 256 Kio. Le cas se servait de la constante du
            # code pour fabriquer son bourrage : passee a 1 Mio, la suite restait verte.
            self.assertEqual(m.JOURNAL_MAX_OCTETS, 256 * 1024)
            bourrage = "z" * (m.JOURNAL_MAX_OCTETS + 50000)
            journal.write_text("DEBUT-ANCIEN\n" + bourrage + "\nFIN-RECENTE\n", encoding="utf-8")
            f = m.ouvrir_journal(str(retex))
            f.close()
            taille = journal.stat().st_size
            self.assertLessEqual(taille, m.JOURNAL_MAX_OCTETS,
                                 "le journal n'est pas borne")
            trace = journal.read_text(encoding="utf-8", errors="replace")
            self.assertIn("FIN-RECENTE", trace, "la fin du journal doit survivre")
            self.assertNotIn("DEBUT-ANCIEN", trace, "c'est la tete qui doit partir")


class TestTraceReelle(unittest.TestCase):
    """Le cas simule mesure ce que le hook passe ; celui-ci mesure ce qui ARRIVE dans le
    fichier une fois le process reellement detache -- l'heritage du handle en depend."""

    @classmethod
    def setUpClass(cls):
        if shutil.which("py") is None and os.name == "nt":
            raise unittest.SkipTest("lanceur `py` absent : le hook ne peut pas lancer le push")

    def test_la_sortie_du_push_detache_atterrit_dans_le_journal(self):
        """TOMBE sur HEAD : rien n'arrivait jamais, les deux flux partaient dans DEVNULL.

        Mesure aussi le NON-BLOCAGE : le bouchon attend 3 s entre ses deux marqueurs, le
        hook doit avoir rendu la main bien avant."""
        with _dossier_jetable() as d:
            chemin_hook, ws = _atelier(Path(d), avec_skill=True, attente=3.0, jeton="REEL")
            m = _charge_hook()
            journal = ws / m.JOURNAL_SORTIE
            self.assertFalse(journal.exists(),
                             "le journal ne doit pas preexister : sinon le cas passerait "
                             "grace au fichier d'un autre")

            code, duree = _lancer_hook(chemin_hook, ws / "RETEX-skills.md")
            self.assertEqual(code, 0, "le hook doit toujours sortir en 0")
            self.assertLess(duree, 2.5,
                            "le hook a attendu la fin du push : il n'est plus non bloquant")

            trace = _attendre_contenu(journal, "MARQUEUR-STDERR-REEL")
            self.assertIn("MARQUEUR-STDOUT-REEL", trace,
                          "la sortie du push n'est pas arrivee dans le journal")
            self.assertIn("MARQUEUR-STDERR-REEL", trace,
                          "stderr du push n'est pas arrive dans le journal")
            _attendre_relachement(journal)

    def test_le_log_du_skill_n_est_plus_ecrase_quand_le_skill_est_introuvable(self):
        """TOMBE sur HEAD : ce chemin ecrivait avec `write_text`, qui TRONQUE. Signaler
        que le skill manque effacait au passage tout l'historique des pushes."""
        with _dossier_jetable() as d:
            chemin_hook, ws = _atelier(Path(d), avec_skill=False)
            log = ws / ".retex-push.log"
            log.write_text("[2026-01-01 00:00:00] OK created -> issue#1 (passage precedent)\n",
                           encoding="utf-8")
            code, _ = _lancer_hook(chemin_hook, ws / "RETEX-skills.md")
            self.assertEqual(code, 0)
            contenu = log.read_text(encoding="utf-8")
            self.assertIn("passage precedent", contenu,
                          "l'historique du log a ete efface")
            self.assertIn("introuvable", contenu,
                          "le diagnostic n'a pas ete ecrit")


# Bouchon qui imite le vrai push face au verrou : le premier prend le verrou, ecrit une
# progression, attend, puis ecrit son verdict A LA FIN ; le second trouve le verrou pris
# et sort tout de suite -- c'est le scenario pour lequel le verrou existe (deux editions
# successives du RETEX, cf. `push_new_entries.py`).
BOUCHON_VERROU = """import os, sys, time
retex = sys.argv[sys.argv.index("--retex-file") + 1]
dossier = os.path.dirname(retex)
verrou = os.path.join(dossier, ".retex-push.lock")
temoin = os.path.join(dossier, "second-push-a-ecrit")
try:
    fd = os.open(verrou, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    premier = True
except FileExistsError:
    premier = False
if premier:
    sys.stderr.write("PROGRESSION-PUSH1 " + "p" * 200 + "\\n")
    sys.stderr.flush()
    # ATTENDRE que le second ait ecrit son verdict, au lieu de dormir un temps fixe : sous
    # charge, un push detache demarre 2,7 a 4,1 s apres son hook, donc un `sleep(3)` se
    # terminait avant que le second n'ecrive -- le cas rougissait sans defaut (6 fois sur
    # 12). Le chevauchement est la CONDITION de ce qu'on mesure, pas un effet de bord.
    fin = time.monotonic() + {garde}
    while not os.path.exists(temoin) and time.monotonic() < fin:
        time.sleep(0.05)
    if not os.path.exists(temoin):
        sys.stdout.write("SECOND-PUSH-JAMAIS-VU\\n")
    # Un verdict de la taille d'un vrai JSON de sortie : assez long pour recouvrir tout ce
    # qui aurait ete ecrit apres sa position s'il n'ecrivait pas en fin de fichier.
    sys.stdout.write("VERDICT-PUSH1 " + "v" * 400 + "\\n")
    sys.stdout.flush()
    os.unlink(verrou)
else:
    sys.stdout.write("VERDICT-PUSH2-IGNORE\\n")
    sys.stdout.flush()
    open(temoin, "wb").close()
"""


class TestTraceConcurrente(unittest.TestCase):
    """Deux ecritures rapprochees du RETEX : deux hooks, deux pushes detaches, UN journal.

    Le hook ouvrait le journal « en ajout » avec `open(..., "a")`. Sous Windows, c'est la
    bibliotheque C qui se replace en fin de fichier avant chaque ecriture ; le handle
    transmis au push detache n'emporte pas ce comportement, et le push ecrivait a SA
    position. Mesure : le verdict du premier push ecrasait l'en-tete et le verdict du
    second ; un ecretage pendant qu'un push ecrivait encore laissait ~196 000 octets NUL.

    L'ordre des evenements est FORCE (on attend la progression du premier push avant le
    second declenchement) : sans cela, le cas pourrait passer par chance de calendrier.
    """

    @classmethod
    def setUpClass(cls):
        if shutil.which("py") is None and os.name == "nt":
            raise unittest.SkipTest("lanceur `py` absent : le hook ne peut pas lancer le push")

    # Temps d'attente du premier bouchon pour le verdict du second. Large : il n'est
    # consomme que si le second push ne demarre jamais, et le cas le dit alors franchement
    # (« SECOND-PUSH-JAMAIS-VU ») au lieu de rougir sur une absence de chevauchement.
    GARDE_S = 60

    def _deux_declenchements(self, d: Path, prerempli: int = 0) -> bytes:
        chemin_hook, ws = _atelier(d, avec_skill=True,
                                   bouchon=BOUCHON_VERROU.format(garde=self.GARDE_S))
        m = _charge_hook()
        journal = ws / m.JOURNAL_SORTIE
        if prerempli:
            journal.write_bytes(b"a" * prerempli)
        retex = ws / "RETEX-skills.md"
        self.assertEqual(_lancer_hook(chemin_hook, retex)[0], 0)
        self.assertIn("PROGRESSION-PUSH1", _attendre_contenu(journal, "PROGRESSION-PUSH1"),
                      "le premier push n'a pas demarre : le cas ne mesurerait rien")
        self.assertEqual(_lancer_hook(chemin_hook, retex)[0], 0)
        contenu = _attendre_contenu(journal, "VERDICT-PUSH1", limite=self.GARDE_S + 30)
        self.assertNotIn("SECOND-PUSH-JAMAIS-VU", contenu,
                         "le second push n'a jamais ecrit : les deux pushes ne se sont pas "
                         "chevauches, le cas ne mesure rien")
        brut = journal.read_bytes()
        _attendre_relachement(journal)
        return brut

    # Un en-tete de passage COMPLET. Compter une sous-chaine (« push declenche ») ne suffit
    # pas : un ecrasement partiel en laisse la fin intacte, et le compte tombe juste.
    ENTETE = re.compile(r"===== \d{4}-\d\d-\d\d \d\d:\d\d:\d\d -- push declenche par "
                        r"l'ecriture de RETEX-skills\.md =====")

    def test_deux_declenchements_rapproches_gardent_les_deux_traces(self):
        """TOMBE avant correction : le verdict final du premier push, ecrit a SA position,
        recouvrait l'en-tete et le verdict du second -- tous deux perdus."""
        with _dossier_jetable() as d:
            brut = self._deux_declenchements(Path(d))
            texte = brut.decode("utf-8", "replace")
            self.assertEqual(len(self.ENTETE.findall(texte)), 2,
                             "un en-tete de passage a ete ecrase : %r" % texte[-300:])
            self.assertIn("VERDICT-PUSH2-IGNORE", texte, "le verdict du second push est perdu")
            # En ajout, ce qui est ecrit en dernier arrive en dernier.
            self.assertLess(texte.index("VERDICT-PUSH2-IGNORE"), texte.index("VERDICT-PUSH1"))
            self.assertTrue(texte.rstrip().endswith("v" * 400), texte[-120:])

    def test_l_ecretage_pendant_un_push_ne_laisse_pas_de_trou(self):
        """TOMBE avant correction : le push detache ecrivait a son ancienne position,
        au-dela de la nouvelle fin du fichier ecrete -- le trou etait rempli d'octets NUL."""
        with _dossier_jetable() as d:
            m = _charge_hook()
            # Juste sous le seuil : c'est la progression du premier push qui le fait
            # franchir, et le second declenchement qui ecrete.
            brut = self._deux_declenchements(Path(d), prerempli=m.JOURNAL_MAX_OCTETS - 150)
            # assertFalse et non assertNotIn : en cas d'echec, assertNotIn deverserait
            # tout le journal (des centaines de Kio) dans la sortie du test.
            self.assertFalse(b"\x00" in brut, "%d octets NUL dans le journal"
                             % brut.count(b"\x00"))
            self.assertIn(b"VERDICT-PUSH1", brut)
            self.assertIn(b"VERDICT-PUSH2-IGNORE", brut)
            self.assertLessEqual(len(brut), m.JOURNAL_MAX_OCTETS,
                                 "le journal a redepasse sa borne")


class TestEntreeInattendue(unittest.TestCase):
    """« Le hook sort en 0 dans tous les cas » : la docstring le promettait, une entree qui
    n'est pas un objet JSON le faisait sortir en 1 avec une trace Python."""

    def test_une_entree_qui_n_est_pas_un_objet_sort_en_0(self):
        """TOMBE avant correction pour les formes `[]`, `"texte"`, `{"tool_input": null}` :
        AttributeError, exit 1."""
        for brut in (b"[]", b'"texte"', b'{"tool_input": null}',
                     b'{"tool_input": {"file_path": 5}}', b'{"tool_input": []}', b""):
            r = subprocess.run([sys.executable, str(HOOK)], input=brut, capture_output=True,
                               timeout=60)
            self.assertEqual(r.returncode, 0, "%r -> exit %d : %r"
                             % (brut, r.returncode, r.stderr[-160:]))
            self.assertNotIn(b"Traceback", r.stderr, "%r -> trace Python" % brut)

    def test_une_panne_imprevue_sort_en_0(self):
        """Le filet de main() lui-meme. Les entrees ci-dessus sont ecartees proprement EN
        AMONT : aucune ne le sollicite, et le retirer les laissait toutes vertes. Une
        panne est donc injectee dans le process."""
        with tempfile.TemporaryDirectory() as d:
            retex = Path(d) / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()

            def _panne(chemin):
                raise RuntimeError("panne simulee")

            m.config_present = _panne
            charge = json.dumps({"tool_input": {"file_path": str(retex)}})
            entree = io.TextIOWrapper(io.BytesIO(charge.encode("utf-8")), encoding="utf-8")
            with mock.patch.object(sys, "stdin", entree):
                with self.assertRaises(SystemExit) as sortie:
                    m.main()
            self.assertEqual(sortie.exception.code, 0)


class TestEchecDuLancement(unittest.TestCase):
    """Si le push ne peut pas etre lance, le journal doit le dire -- sinon il porte un
    en-tete « push declenche » et rien d'autre, c'est-a-dire l'annonce d'un succes."""

    def test_l_echec_du_lancement_est_ecrit_dans_le_journal(self):
        """TOMBE avant correction : l'exception etait avalee sans trace."""
        with tempfile.TemporaryDirectory() as d:
            ws = Path(d) / "ws"
            ws.mkdir()
            retex = ws / "RETEX-skills.md"
            retex.write_text("# RETEX\n", encoding="utf-8")
            m = _charge_hook()
            m.config_present = lambda chemin: True
            m.suivi_present = lambda chemin: True
            m.find_skill_script = lambda: Path(d) / "faux_push.py"

            def popen_en_panne(cmd, **kw):
                raise OSError("lanceur introuvable (simule)")

            charge = json.dumps({"tool_input": {"file_path": str(retex)}})
            entree = io.TextIOWrapper(io.BytesIO(charge.encode("utf-8")), encoding="utf-8")
            with mock.patch.object(m.subprocess, "Popen", popen_en_panne), \
                    mock.patch.object(sys, "stdin", entree):
                with self.assertRaises(SystemExit) as sortie:
                    m.main()
            self.assertEqual(sortie.exception.code, 0, "le hook doit rester non bloquant")
            trace = (ws / m.JOURNAL_SORTIE).read_text(encoding="utf-8")
            self.assertIn("ECHEC du lancement", trace)
            self.assertIn("lanceur introuvable (simule)", trace)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
