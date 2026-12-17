"""Bout en bout : les VRAIS scripts du skill, chaines comme en production, contre un faux `gh`.

Toutes les autres suites remplacent `push_one` : le lien reel entre `push_new_entries.py` et
`push_entry.py` -- un JSON `pending-labels` rendu AVEC le code de sortie 1, que le lot doit
lire quand meme -- n'etait donc exerce par aucun test. Or c'est lui qui empeche les
doublons : lire ce code 1 comme une erreur ferait recreer l'issue a chaque push (mesure par
mutation : #901, #902, #903 pour une seule entree). Et un delai depasse pendant le
rattrapage faisait planter le passage AVANT l'ecriture du suivi : les issues creees dans ce
passage etaient recreees au suivant.

Ce dont ces cas dependent, et rien d'autre :
- `faux_gh/sitecustomize.py`, pose en tete de PYTHONPATH, redirige tout appel a `gh` vers
  `faux_gh/faux_gh.py` -- dans ce processus ET dans ceux que les scripts lancent ;
- filet : GH_CONFIG_DIR vide et aucun jeton, pour qu'un `gh` reel atteint par erreur ne soit
  meme pas authentifie ;
- le lanceur `py`, que le skill emploie pour ses sous-processus.

Pour les cas de delai, le delai de `push_one` est COMPRESSE sur une copie des scripts : seule
sa duree change, pas la logique. Les delais simules du faux `gh` restent au-dessus.

Lancer :  py pushing-retex-to-github/tests/test_bout_en_bout_faux_gh.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
FAUX_GH = TESTS_DIR / "faux_gh"

ENTREE = """### {eid} -- 2026-09-29 -- Titre {eid}

- **Skill(s)** : naming-diva-entities
- **Categorie** : BUG-SKILL
- **Severite** : HAUTE
- **Resultat** : KO
- **Description** : Description de {eid}.
- **Reproduction** : Reproduction.
- **Contournement** : Aucun.
- **Suggestion** : Suggestion.
"""

# Delai de push_one sur la copie compressee, et delais simules du faux gh au-dessus.
DELAI_COMPRESSE_S = 10
LENTEUR_S = 22


class _Atelier:
    """Un workspace jetable, un faux GitHub, et les vrais scripts (ou leur copie compressee)."""

    def __init__(self, compresse: bool = False):
        self._tmp = tempfile.TemporaryDirectory(prefix="retex_e2e_", ignore_cleanup_errors=True)
        self.base = Path(self._tmp.name)
        self.scripts = SCRIPTS_DIR
        self.compresse = compresse
        if compresse:
            self.scripts = self.base / "scripts"
            shutil.copytree(SCRIPTS_DIR, self.scripts,
                            ignore=shutil.ignore_patterns("__pycache__"))
            pne = self.scripts / "push_new_entries.py"
            texte = pne.read_text(encoding="utf-8")
            motif = re.compile(r"^DELAI_PUSH_ONE_S = \d+", re.MULTILINE)
            if len(motif.findall(texte)) != 1:
                raise AssertionError("le delai de push_one n'est plus une constante nommee "
                                     "DELAI_PUSH_ONE_S : ce cas ne peut plus le compresser")
            pne.write_text(motif.sub("DELAI_PUSH_ONE_S = %d" % DELAI_COMPRESSE_S, texte),
                           encoding="utf-8")
        self.ws = self.base / "ws"
        self.ws.mkdir()
        (self.ws / ".retex-github.json").write_text(json.dumps({
            "repo": "org/depot", "labels_default": ["retex"],
            "labels_categorie": {"BUG-SKILL": "bug-skill"},
            "labels_severite": {"HAUTE": "severite:haute"}}), encoding="utf-8")
        (self.ws / ".retex-pushed.json").write_text("{}", encoding="utf-8")
        self.etat = self.base / "etat_gh.json"
        self.journal = self.base / "appels_gh.log"
        self.gh_config = self.base / "gh_config_vide"
        self.gh_config.mkdir()
        # `depot` : le faux gh est STRICT -- une commande qui ne designe pas ce depot echoue.
        self.poser(permission="READ", issues={}, prochaine=901, depot="org/depot")

    def fermer(self):
        self._tmp.cleanup()

    def poser(self, **maj):
        etat = json.loads(self.etat.read_text(encoding="utf-8")) if self.etat.exists() else {}
        etat.update(maj)
        self.etat.write_text(json.dumps(etat, indent=2), encoding="utf-8")

    def ecrire(self, *ids):
        (self.ws / "RETEX-skills.md").write_text(
            "# RETEX\n\n## Journal\n\n" + "\n".join(ENTREE.format(eid=e) for e in ids),
            encoding="utf-8")

    def issues(self) -> dict:
        return json.loads(self.etat.read_text(encoding="utf-8")).get("issues", {})

    def suivi(self) -> dict:
        return json.loads((self.ws / ".retex-pushed.json").read_text(encoding="utf-8"))

    def _env(self):
        env = dict(os.environ)
        for k in ("PYTHONIOENCODING", "PYTHONUTF8", "GH_TOKEN", "GITHUB_TOKEN",
                  "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_HOST"):
            env.pop(k, None)
        # Garde-fou herite par tous les cas : un `gh` reel atteint par un chemin non redirige
        # vise un hote inexistant, avec un jeton invalide.
        env.update({"GH_HOST": "invalid.invalid", "GH_TOKEN": "invalide",
                    "GH_ENTERPRISE_TOKEN": "invalide"})
        env.update({"PYTHONPATH": str(FAUX_GH), "FAUX_GH_ETAT": str(self.etat),
                    "FAUX_GH_JOURNAL": str(self.journal), "GH_CONFIG_DIR": str(self.gh_config),
                    "USER_EMAIL": "test <test@exemple.invalid>", "PYTHONDONTWRITEBYTECODE": "1"})
        if self.compresse:
            # Le delai compresse tue `push_entry.py` avant qu'il retire son fichier `--body-file` :
            # ses fichiers temporaires vont dans l'atelier, et partent avec lui.
            temp = self.base / "temp_enfants"
            temp.mkdir(exist_ok=True)
            env.update({"TEMP": str(temp), "TMP": str(temp)})
        return env

    def appels_gh(self):
        if not self.journal.exists():
            return []
        return [" ".join(json.loads(l)["argv"][:2])
                for l in self.journal.read_text(encoding="utf-8").splitlines()]

    def initialiser(self):
        """Rend (code, stdout, stderr) de `init_config.py` (config existante ecrasee)."""
        if self.journal.exists():
            self.journal.unlink()
        r = subprocess.run([sys.executable, str(self.scripts / "init_config.py"),
                            "--retex-file", str(self.ws / "RETEX-skills.md"),
                            "--repo", "org/depot", "--force"],
                           capture_output=True, env=self._env(), timeout=300)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def pousser(self):
        """Rend (code, sortie JSON, commandes gh emises)."""
        if self.journal.exists():
            self.journal.unlink()
        env = self._env()
        r = subprocess.run([sys.executable, str(self.scripts / "push_new_entries.py"),
                            "--retex-file", str(self.ws / "RETEX-skills.md")],
                           capture_output=True, env=env, timeout=600)
        brut = r.stdout.decode("utf-8", "replace")
        try:
            sortie = json.loads(brut)
        except ValueError:
            sortie = {"NON_JSON": brut[-500:], "stderr": r.stderr.decode("utf-8", "replace")[-800:]}
        appels = []
        if self.journal.exists():
            appels = [" ".join(json.loads(l)["argv"][:2])
                      for l in self.journal.read_text(encoding="utf-8").splitlines()]
        return r.returncode, sortie, appels


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("py") is None:
            raise unittest.SkipTest("lanceur `py` absent : le skill ne peut pas lancer push_entry.py")

    def atelier(self, compresse=False):
        a = _Atelier(compresse)
        self.addCleanup(a.fermer)
        return a


class TestAntiDoublon(_Base):

    def test_un_second_push_ne_recree_pas_une_issue_sans_labels(self):
        """TOMBE sur l'etat d'avant (la creation sans labels y etait rapportee `created` :
        IndexError sur `errors`). Garde aussi le contrat anti-doublon : tue la mutation qui
        lit le code 1 de `push_entry.py` comme une erreur. Compte en lecture : la premiere
        creation sort `pending-labels` avec le code 1 ; le lot doit la SUIVRE quand meme."""
        a = self.atelier()
        a.ecrire("R-001")
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(len(a.issues()), 1, "la creation n'a pas eu lieu")
        self.assertEqual(sortie["errors"][0].get("action"), "pending-labels", sortie)
        self.assertEqual(a.suivi()["R-001"].get("issue"), 901, a.suivi())

        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(len(a.issues()), 1, "une issue a ete RECREEE : %s" % list(a.issues()))
        self.assertNotIn("issue create", appels, appels)
        self.assertEqual(appels, ["repo view"],
                         "avec READ, le second push ne doit que relire le droit : %s" % appels)


class TestDroitAvantLePremierPush(_Base):
    """#848, #851, #940 : le partenaire apprend qu'il n'a pas le droit de labelliser AVANT que sa
    premiere issue parte -- sur un workspace DEJA configure, seul cas des partenaires qui ont
    rapporte ces issues (`init_config.py` ne repasse jamais dessus)."""

    def test_sous_read_le_droit_est_dit_avant_la_premiere_issue(self):
        a = self.atelier()
        a.ecrire("R-001")
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        dc = sortie.get("droit_compte") or {}
        self.assertEqual((dc.get("niveau"), dc.get("labels_applicables")), ("READ", False), sortie)
        self.assertIn("Triage", dc.get("message", ""))
        self.assertIn("repo view", appels)
        self.assertIn("issue create", appels)
        self.assertLess(appels.index("repo view"), appels.index("issue create"),
                        "le droit doit etre lu AVANT la creation : %s" % appels)
        journal = (a.ws / ".retex-push.log").read_text(encoding="utf-8")
        self.assertIn("WARN droit `READ` sur le depot", journal)

    def test_le_droit_est_lu_une_seule_fois_par_passage_rattrapage_compris(self):
        a = self.atelier()
        a.ecrire("R-001")
        a.pousser()                                    # R-001 : #901, en attente de labels
        a.ecrire("R-001", "R-002")                     # une entree neuve ET une en attente
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(appels.count("repo view"), 1,
                         "le droit doit etre lu UNE fois, rattrapage compris : %s" % appels)
        self.assertIn("droit_compte", sortie)
        self.assertNotIn("issue edit", appels, "sous READ, aucun rattrapage n'est tente")

    def test_sous_triage_rien_n_est_dit_et_tous_les_labels_partent(self):
        """Tous les labels demandes sont passes a `gh issue create` (un `labels[:1]` donnait une
        issue `pending-labels` a un compte qui a pourtant le droit)."""
        a = self.atelier()
        a.poser(permission="TRIAGE")
        a.ecrire("R-001")
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("droit_compte", sortie)
        self.assertEqual(sortie["pushed"][0]["action"], "created", sortie)
        attendus = ["bug-skill", "retex", "severite:haute"]
        self.assertEqual(sorted(a.issues()["901"]["labels"]), attendus, a.issues())
        self.assertEqual(sorted(sortie["pushed"][0]["labels_applied"]), attendus, sortie)
        self.assertEqual(sortie["errors"], [], sortie)


class TestLeDepotVise(_Base):
    """Chaque commande `gh` doit designer le depot du partenaire : sans `--repo`, `gh` viserait
    le depot git du repertoire courant. Le faux `gh` est strict (clef `depot`), et refuse (99)
    toute commande qui ne le designe pas ou en designe un autre."""

    def test_une_mise_a_jour_commente_la_bonne_issue_du_bon_depot(self):
        a = self.atelier()
        a.poser(permission="TRIAGE")
        a.ecrire("R-001")
        a.pousser()
        f = a.ws / "RETEX-skills.md"
        f.write_text(f.read_text(encoding="utf-8").replace("Description de R-001.",
                                                           "Description modifiee."),
                     encoding="utf-8")
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(sortie["pushed"][0]["action"], "updated", sortie)
        self.assertIn("issue comment", appels, appels)
        self.assertEqual(len(a.issues()["901"]["comments"]), 1, a.issues())

    def test_init_config_lit_le_droit_du_depot_designe(self):
        a = self.atelier()
        a.ecrire("R-001")
        code, sortie, erreur = a.initialiser()
        self.assertEqual(code, 0, erreur)
        js = json.loads(sortie)
        self.assertEqual((js["viewer_permission"], js["labels_applicables"]), ("READ", False), js)
        self.assertEqual(a.appels_gh(), ["repo view"], a.appels_gh())

    def test_le_faux_gh_refuse_un_autre_depot(self):
        """Le temoin du faux strict : sans lui, les cas ci-dessus ne garderaient rien."""
        a = self.atelier()
        env = a._env()
        r = subprocess.run([sys.executable, "-c", "import subprocess,sys;"
                            "sys.exit(subprocess.run(['gh','repo','view','autre/depot']).returncode)"],
                           capture_output=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 99, r.stderr.decode("utf-8", "replace"))


class TestDegrades(_Base):
    """Les messages du mode degrade, tels que le partenaire les lit dans le journal."""

    def test_gh_non_authentifie(self):
        a = self.atelier()
        a.poser(auth_ko=True)
        a.ecrire("R-001")
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(sortie["errors"][0]["error"], "gh non authentifie", sortie)
        self.assertEqual(a.suivi(), {}, "une entree non poussee ne doit pas etre suivie")
        self.assertIn("ERROR R-001 : gh non authentifie",
                      (a.ws / ".retex-push.log").read_text(encoding="utf-8"))
        self.assertNotIn("issue create", appels)


class TestDelaiDepasse(_Base):

    def test_un_delai_depasse_pendant_le_rattrapage_ne_recree_rien(self):
        """PROUVE PAR MUTATION (le rattrapage et la constante `DELAI_PUSH_ONE_S` n'existent pas
        sur HEAD : ce cas n'y est pas rejouable). Le delai depasse pendant le rattrapage faisait
        planter le passage AVANT l'ecriture du suivi ; R-002, creee dans ce passage, etait
        recreee au suivant. Retirer le gestionnaire de delai, ou l'ecriture immediate du suivi,
        fait tomber ce cas."""
        a = self.atelier(compresse=True)
        a.ecrire("R-001")
        a.pousser()                                            # R-001 : #901, en attente
        a.poser(permission="TRIAGE", lent={"issue edit": LENTEUR_S})
        a.ecrire("R-001", "R-002")
        code, sortie, _ = a.pousser()                          # R-002 creee, rattrapage trop lent
        self.assertEqual(code, 0, "le passage a plante : %s" % sortie)
        self.assertEqual(a.suivi().get("R-002", {}).get("issue"), 902, a.suivi())
        attente = [e for e in sortie.get("labels_en_attente", []) if e["id"] == "R-001"]
        self.assertTrue(attente and "delai" in attente[0]["raison"], sortie)

        a.poser(lent={})
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("issue create", appels, "une issue a ete recreee : %s" % appels)
        self.assertEqual(sorted(a.issues()), ["901", "902"], "doublon : %s" % sorted(a.issues()))
        self.assertNotIn("etat", a.suivi()["R-001"], "R-001 n'a pas ete rattrapee")

    def test_un_delai_depasse_pendant_une_creation_ne_la_recree_pas(self):
        """PROUVE PAR MUTATION (la constante `DELAI_PUSH_ONE_S` que le banc comprime n'existe pas
        sur HEAD). L'issue est creee sur GitHub, mais la reponse tarde au-dela du delai :
        l'entree n'etait pas suivie, le push suivant la recreait. Elle est desormais
        suivie `creation-incertaine`, puis RETROUVEE sur GitHub par son hash."""
        a = self.atelier(compresse=True)
        a.poser(permission="TRIAGE", lent_apres={"issue create": LENTEUR_S})
        a.ecrire("R-001")
        code, sortie, _ = a.pousser()
        self.assertEqual(code, 0, "le passage a plante : %s" % sortie)
        self.assertEqual(len(a.issues()), 1)
        self.assertEqual(a.suivi()["R-001"].get("etat"), "creation-incertaine", a.suivi())
        self.assertEqual(sortie["errors"][0].get("action"), "creation-incertaine", sortie)

        a.poser(lent_apres={})
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("issue create", appels, "l'issue a ete recreee : %s" % appels)
        self.assertEqual(list(a.issues()), ["901"], "doublon : %s" % list(a.issues()))
        self.assertEqual(a.suivi()["R-001"].get("issue"), 901, a.suivi())
        self.assertEqual(sortie["creations_retrouvees"][0]["issue"], 901, sortie)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
