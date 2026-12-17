"""Ce qui part, et quand : le perimetre du devkit, le workspace initialise, la relance de l'initialisation.

Cas reels :
- #983 : une entree sur un outil d'un autre outillage partait en issue, avec la description de
  l'infrastructure du client ;
- #779 : sur un poste multi-projets, `init_config.py --global` refusait un second workspace
  (« config existe deja »), et un workspace sans suivi, la config globale trouvee, envoyait
  d'un coup toutes ses entrees ;
- #846 : relancer `init_config.py` sur un etat deja conforme sortait en 1 et conseillait
  `--force` ou `--reset-tracking` ;
- #1043 : apres l'initialisation, l'entree qui l'avait motivee ne pouvait plus partir, et
  `--backfill --ids` effacait le suivi des autres entrees (doublons au passage suivant).
Decisions gardees ici :
- une entree ne reste locale que si son champ `Skill(s)` ne cite QUE des noms etrangers au
  plugin ; « aucun » part (le signal d'un skill qui manque), une entree mixte part entiere ;
  la liste du plugin est lue sur le disque ; illisible, le filtre n'est pas applique et la
  sortie le dit ; le push lance par le hook applique le meme filtre ;
- config trouvee et aucun suivi a cote du RETEX : workspace non initialise, rien ne part
  (code 1) ; `--dry-run` montre ce qui partirait, avec le message ; `--backfill
  --yes-i-want-to-push-everything` part ;
- un suivi illisible arrete l'envoi (hors `--backfill`) : repartir de zero enverrait tout ;
- l'initialisation dit comment envoyer seule la derniere entree du fichier (`--ids`).

Tout passe par les scripts en sous-processus, contre le faux `gh` des tests (aucun reseau,
garde-fou herite de `_Atelier`). Le repertoire personnel est un faux, VERIFIE dans un
sous-processus avant chaque cas : `--global` n'ecrit jamais dans le vrai `~/.claude`.

Lancer :  py pushing-retex-to-github/tests/test_perimetre_et_initialisation.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
from test_bout_en_bout_faux_gh import _Atelier, _Base, SCRIPTS_DIR  # noqa: E402

SKILL_DIR = TESTS_DIR.parent
HOOK = SKILL_DIR.parent.parent / "hooks" / "push_retex_to_github.py"

# Lance init_config.py APRES avoir verifie, dans le processus meme, que le repertoire personnel est
# le faux ; peut simuler un echec du parsing (premier passage interrompu apres la config).
LANCEUR = r'''
import importlib.util, sys
from pathlib import Path
script, faux_home, echec_parse = sys.argv[1], sys.argv[2], sys.argv[3]
if Path.home().resolve() != Path(faux_home).resolve():
    sys.stderr.write("GARDE-FOU : repertoire personnel inattendu\n")
    sys.exit(97)
spec = importlib.util.spec_from_file_location("init_config_sous_test", script)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
if echec_parse == "1":
    def _echec(_):
        raise RuntimeError("echec de parsing simule")
    m.parse_entries = _echec
sys.argv = ["init_config.py"] + sys.argv[4:]
sys.exit(m.main())
'''

GABARIT = """### {eid} -- 2026-09-16 -- Titre {eid}

- **Skill(s)** : {skills}
- **Categorie** : BUG-SKILL
- **Severite** : MOYENNE
- **Resultat** : KO
- **Description** : Description de {eid}.
- **Reproduction** : Reproduction.
- **Contournement** : Aucun.
- **Suggestion** : Suggestion.
"""


class _AtelierInit(_Atelier):
    """Un workspace NEUF (ni config ni suivi), un faux repertoire personnel, le faux `gh`."""

    def __init__(self):
        super().__init__()
        for nom in (".retex-github.json", ".retex-pushed.json"):
            (self.ws / nom).unlink()
        self.home = self.base / "faux_home"
        (self.home / ".claude").mkdir(parents=True)
        self.lanceur = self.base / "lanceur_init.py"
        self.lanceur.write_text(LANCEUR, encoding="utf-8")
        self.poser(permission="TRIAGE")

    def _env(self):
        env = super()._env()
        env.update({"USERPROFILE": str(self.home), "HOME": str(self.home)})
        return env

    def home_verifie(self) -> bool:
        r = subprocess.run([sys.executable, "-c", "from pathlib import Path; print(Path.home())"],
                           capture_output=True, env=self._env(), timeout=60)
        return Path(r.stdout.decode("utf-8", "replace").strip()).resolve() == self.home.resolve()

    @property
    def config_globale(self) -> Path:
        return self.home / ".claude" / ".retex-github.json"

    def retex(self, entrees, ws=None):
        """`entrees` : liste de (id, Skill(s))."""
        ws = ws or self.ws
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "RETEX-skills.md").write_text(
            "# RETEX\n\n## Journal\n\n" + "\n".join(GABARIT.format(eid=e, skills=s) for e, s in entrees),
            encoding="utf-8")

    def init(self, *extra, ws=None, echec_parse=False):
        ws = ws or self.ws
        r = subprocess.run([sys.executable, str(self.lanceur), str(self.scripts / "init_config.py"),
                            str(self.home), "1" if echec_parse else "0",
                            "--retex-file", str(ws / "RETEX-skills.md"), "--repo", "org/depot", *extra],
                           capture_output=True, env=self._env(), timeout=300)
        if r.returncode == 97:
            raise AssertionError("garde-fou : le repertoire personnel n'est pas le faux")
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def envoyer(self, *extra, ws=None):
        """Rend (code, sortie JSON, commandes gh emises)."""
        ws = ws or self.ws
        if self.journal.exists():
            self.journal.unlink()
        r = subprocess.run([sys.executable, str(self.scripts / "push_new_entries.py"),
                            "--retex-file", str(ws / "RETEX-skills.md"), *extra],
                           capture_output=True, env=self._env(), timeout=600)
        try:
            sortie = json.loads(r.stdout.decode("utf-8", "replace"))
        except ValueError:
            sortie = {"NON_JSON": True}
        return r.returncode, sortie, self.appels_gh()

    def config_locale(self, ws=None, repo="org/depot"):
        ws = ws or self.ws
        ws.mkdir(parents=True, exist_ok=True)
        (ws / ".retex-github.json").write_text(json.dumps({"repo": repo}), encoding="utf-8")

    def titres(self):
        return sorted(i["title"] for i in self.issues().values())


class _BaseInit(_Base):
    def atelier_init(self) -> _AtelierInit:
        a = _AtelierInit()
        self.addCleanup(a.fermer)
        if not a.home_verifie():
            self.fail("garde-fou : un sous-processus ne voit pas le faux repertoire personnel")
        return a


def _cree(titres, eid):
    """Une issue de cette entree existe : `[R-NNN] ...` ou `[ws-xxxxxxxx R-NNN] ...`."""
    return any(re.match(r"^\[(?:ws-[0-9a-f]{8} )?%s\] " % re.escape(eid), t) for t in titres)


class TestLesPagesDisentCeQuiPart(_Base):

    def test_779_l_utilisation_rapide_cite_global_et_ids(self):
        """TOMBE sur l'etat d'avant : la premiere section lue ne citait pas `--global` (poste a
        plusieurs workspaces), ni la facon d'envoyer l'entree qu'on vient d'ecrire."""
        texte = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        debut = texte.find("## Utilisation rapide")
        section = texte[debut:texte.find("\n## ", debut + 5)] if debut >= 0 else ""
        self.assertIn("--global", section)
        self.assertIn("--ids R-NNN", section)

    def test_la_page_et_le_code_nomment_la_meme_raison(self):
        """TOMBE sur l'etat d'avant (ni la raison, ni la section). La raison que le code emet --
        constante lue dans push_new_entries.py -- est celle que les deux pages nomment."""
        code = (SCRIPTS_DIR / "push_new_entries.py").read_text(encoding="utf-8")
        m = re.search(r'^RAISON_HORS_PERIMETRE = "([^"]+)"', code, re.M)
        self.assertTrue(m, "la raison n'est pas une constante nommee du code")
        page = (SKILL_DIR / "reference" / "issue-format.md").read_text(encoding="utf-8")
        section = page[page.find("## Ce qui part"):page.find("## Body")]
        self.assertIn("`%s`" % m.group(1), section)
        # Dans SA section de SKILL.md : la ligne des symptomes cite aussi la raison.
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        debut = skill.find("### Ce qui part, ce qui reste local")
        self.assertIn("`%s`" % m.group(1), skill[debut:skill.find("\n### ", debut + 5)] if debut >= 0 else "")


class TestWorkspaceNonInitialise(_BaseInit):
    """Decision : config trouvee et aucun suivi a cote du RETEX -- rien ne part."""

    def test_779_config_locale_sans_suivi_rien_ne_part(self):
        """TOMBE sur l'etat d'avant (mesure de #779 : les 4 entrees preexistantes partaient). Puis
        TEMOIN : `--backfill --yes-i-want-to-push-everything`, le parcours explicite, part."""
        a = self.atelier_init()
        a.config_locale()
        a.retex([("R-001", "naming-diva-entities"), ("R-002", "naming-diva-entities"),
                 ("R-003", "naming-diva-entities")])
        code, sortie, appels = a.envoyer()
        self.assertEqual(code, 1, "un workspace non initialise doit sortir en 1")
        self.assertNotIn("issue create", appels, "une issue est partie")
        for attendu in ("NON INITIALISE", "init_config.py", "--ids R-NNN"):
            self.assertIn(attendu, (sortie.get("errors") or [{}])[0].get("error", ""))
        self.assertFalse((a.ws / ".retex-pushed.json").exists(), "un suivi a ete cree")
        code, sortie, appels = a.envoyer("--backfill", "--yes-i-want-to-push-everything")
        self.assertEqual(code, 0)
        self.assertEqual(appels.count("issue create"), 3, "le backfill confirme doit partir")

    def test_779_config_globale_sans_suivi_rien_ne_part(self):
        """TOMBE sur l'etat d'avant. Le cas du poste multi-projets : la config globale est trouvee
        depuis un workspace qui n'a jamais ete initialise."""
        a = self.atelier_init()
        a.config_globale.write_text(json.dumps({"repo": "org/depot"}), encoding="utf-8")
        a.retex([("R-001", "naming-diva-entities"), ("R-002", "naming-diva-entities")])
        code, sortie, appels = a.envoyer()
        self.assertEqual(code, 1)
        self.assertNotIn("issue create", appels)
        for attendu in ("NON INITIALISE", "init_config.py", "--ids R-NNN"):
            self.assertIn(attendu, (sortie.get("errors") or [{}])[0].get("error", ""))
        self.assertFalse((a.ws / ".retex-pushed.json").exists())

    def test_decision_dry_run_montre_ce_qui_partirait_avec_le_message(self):
        """TOMBE sur l'etat d'avant (aucun message : le dry-run annoncait des creations sans dire qu'un
        envoi reel ne partirait pas). Il n'envoie rien, ne cree ni suivi ni jeton, sort en 0."""
        a = self.atelier_init()
        a.config_locale()
        a.retex([("R-001", "naming-diva-entities"), ("R-002", "naming-diva-entities")])
        code, sortie, appels = a.envoyer("--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(appels, [], "le dry-run a appele gh")
        for attendu in ("NON INITIALISE", "init_config.py", "--ids R-NNN"):
            self.assertIn(attendu, sortie.get("workspace_non_initialise") or "")
        self.assertEqual([p.get("action") for p in sortie.get("pushed", [])], ["would_create"] * 2)
        self.assertFalse((a.ws / ".retex-pushed.json").exists())
        self.assertFalse((a.ws / ".retex-workspace-id").exists())

    def test_sans_config_rien_ne_part_et_le_message_dit_quoi_faire(self):
        """GARDE (comportement deja tenu ; prouve par mutation : `--ids R-NNN` retire du message). Ni config
        locale ni globale : rien ne part, code 1, et le message nomme `init_config.py`, `--global` et
        `--ids R-NNN` (pour une entree ecrite avant la configuration)."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities")])
        code, sortie, appels = a.envoyer()
        self.assertEqual(code, 1)
        self.assertNotIn("issue create", appels)
        message = (sortie.get("errors") or [{}])[0].get("error", "")
        for attendu in ("NON CONFIGURE", "init_config.py", "--global", "--ids R-NNN"):
            self.assertIn(attendu, message)


class TestSuiviIllisible(_BaseInit):

    def test_suivi_illisible_rien_ne_part(self):
        """TOMBE sur l'etat d'avant (« repart de zero » : toutes les entrees partaient, sans la
        confirmation du backfill). Sous `--backfill` confirme, le comportement d'avant reste."""
        a = self.atelier_init()
        a.config_locale()
        a.retex([("R-001", "naming-diva-entities"), ("R-002", "naming-diva-entities")])
        (a.ws / ".retex-pushed.json").write_text("{ suivi casse", encoding="utf-8")
        code, sortie, appels = a.envoyer()
        self.assertEqual(code, 1)
        self.assertNotIn("issue create", appels)
        self.assertIn("suivi illisible", (sortie.get("errors") or [{}])[0].get("error", ""))
        self.assertFalse((a.ws / ".retex-push.lock").exists(), "le verrou n'a pas ete relache")
        code, sortie, appels = a.envoyer("--backfill", "--yes-i-want-to-push-everything")
        self.assertEqual(appels.count("issue create"), 2)


class TestPerimetre(_BaseInit):
    """#983, et les decisions sur ce qui part."""

    def _initialise(self, entrees):
        a = self.atelier_init()
        a.config_locale()
        (a.ws / ".retex-pushed.json").write_text("{}", encoding="utf-8")
        a.retex(entrees)
        return a

    def _verdict(self, sortie):
        return ({p["id"] for p in sortie.get("pushed", [])},
                {s["id"] for s in sortie.get("skipped", []) if s.get("reason") == "hors-perimetre-plugin"})

    def test_983_un_outil_d_un_autre_outillage_reste_local(self):
        """TOMBE sur l'etat d'avant : R-002 partait, avec la description de l'infrastructure du client."""
        a = self._initialise([("R-001", "naming-diva-entities"), ("R-002", "zz-deployer-pack"),
                              ("R-003", "aucun (outillage Claude Code)")])
        code, sortie, appels = a.envoyer()
        self.assertEqual(code, 0)
        partis, locaux = self._verdict(sortie)
        self.assertEqual((partis, locaux), ({"R-001", "R-003"}, {"R-002"}))
        self.assertEqual(appels.count("issue create"), 2)
        self.assertNotIn("R-002", a.suivi(), "une entree hors perimetre ne doit pas etre suivie")

    def test_decision_aucun_et_le_gabarit_partent(self):
        """TOMBE sur l'etat d'avant (le temoin etranger partait). « aucun », avec ou sans note, et le
        gabarit `nom-du-skill` ne sont pas des noms etrangers : l'entree part ; un nom etranger
        cite entre parentheses ne compte pas."""
        a = self._initialise([("R-001", "aucun (verification manuelle de code DIVA)"),
                              ("R-002", "nom-du-skill"), ("R-003", "aucun (zz-outil)"),
                              ("R-004", "zz-outil-maison")])
        _, sortie, _ = a.envoyer()
        self.assertEqual(self._verdict(sortie), ({"R-001", "R-002", "R-003"}, {"R-004"}))

    def test_decision_une_entree_mixte_part_entiere(self):
        """TOMBE sur l'etat d'avant (le temoin etranger partait). Un nom du plugin suffit : l'entree part
        avec tous ses noms."""
        a = self._initialise([("R-001", "naming-diva-entities, zz-outil-maison"), ("R-002", "zz-outil-maison")])
        _, sortie, _ = a.envoyer()
        self.assertEqual(self._verdict(sortie), ({"R-001"}, {"R-002"}))
        corps = [i["body"] for i in a.issues().values()]
        self.assertTrue(any("naming-diva-entities, zz-outil-maison" in c for c in corps), "entree tronquee")

    def test_decision_une_entree_publiee_devenue_etrangere_reste_locale(self):
        """GARDE (comportement deja tenu ; prouve par mutation : le filtre ne vaut plus pour une entree deja
        suivie). Une entree publiee dont `Skill(s)` ne cite plus que des noms etrangers : sa mise a jour
        reste locale -- `skipped` hors perimetre, ni commentaire ni edition, la fiche gardee."""
        a = self._initialise([("R-001", "naming-diva-entities")])
        code, sortie, appels = a.envoyer()
        self.assertEqual(appels.count("issue create"), 1)
        fiche = a.suivi()["R-001"]
        a.retex([("R-001", "zz-deployer-pack")])
        code, sortie, appels = a.envoyer()
        self.assertEqual(code, 0)
        self.assertEqual(self._verdict(sortie), (set(), {"R-001"}))
        self.assertNotIn("issue comment", appels)
        self.assertNotIn("issue edit", appels)
        self.assertEqual(a.suivi()["R-001"], fiche)

    def test_decision_fichiers_hooks_et_noms_fixes_du_plugin_comptent(self):
        """TOMBE sur l'etat d'avant (le temoin etranger partait)."""
        a = self._initialise([("R-001", "install.py"), ("R-002", "hooks.json"), ("R-003", "push_retex_to_github"),
                              ("R-004", "divalto-devkit"), ("R-005", "zz-autre-plugin")])
        _, sortie, _ = a.envoyer()
        self.assertEqual(self._verdict(sortie), ({"R-001", "R-002", "R-003", "R-004"}, {"R-005"}))

    def test_decision_le_dry_run_montre_le_saut(self):
        """TOMBE sur l'etat d'avant (`would_create` pour l'entree etrangere)."""
        a = self._initialise([("R-001", "naming-diva-entities"), ("R-002", "zz-deployer-pack")])
        code, sortie, appels = a.envoyer("--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(appels, [])
        self.assertEqual(self._verdict(sortie), ({"R-001"}, {"R-002"}))

    def _mini_plugin(self, a) -> Path:
        """Une copie reduite du plugin : ce skill (SKILL.md + scripts), un hook. Rend sa racine."""
        racine = a.base / "plug"
        skill = racine / "skills" / "pushing-retex-to-github"
        shutil.copytree(SCRIPTS_DIR, skill / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(SKILL_DIR / "SKILL.md", skill / "SKILL.md")
        (racine / "hooks").mkdir()
        (racine / "hooks" / "zz_hook.py").write_text("# hook de test\n", encoding="utf-8")
        a.scripts = skill / "scripts"
        return racine

    def test_decision_la_liste_du_plugin_est_lue_sur_le_disque(self):
        """TOMBE sur l'etat d'avant (l'entree partait des le premier envoi). Un skill ajoute au plugin
        fait partir, a l'envoi suivant, l'entree qui le cite : rien n'est fige dans le script."""
        a = self._initialise([("R-001", "zz-skill-neuf")])
        racine = self._mini_plugin(a)
        _, sortie, _ = a.envoyer()
        self.assertEqual(self._verdict(sortie), (set(), {"R-001"}))
        (racine / "skills" / "zz-skill-neuf").mkdir()
        (racine / "skills" / "zz-skill-neuf" / "SKILL.md").write_text("---\nname: zz-skill-neuf\n---\n",
                                                                      encoding="utf-8")
        _, sortie, _ = a.envoyer()
        self.assertEqual(self._verdict(sortie), ({"R-001"}, set()))

    def test_decision_liste_illisible_le_filtre_n_est_pas_applique_et_c_est_dit(self):
        """TOMBE sur l'etat d'avant (la sortie ne disait rien). Scripts copies seuls : la liste du plugin
        est introuvable, rien n'est ecarte en silence."""
        a = self._initialise([("R-001", "zz-deployer-pack")])
        copie = a.base / "scripts_seuls"
        shutil.copytree(SCRIPTS_DIR, copie, ignore=shutil.ignore_patterns("__pycache__"))
        a.scripts = copie
        _, sortie, appels = a.envoyer()
        self.assertEqual(appels.count("issue create"), 1, "rien ne doit etre ecarte")
        self.assertIn("filtre de perimetre non applique", sortie.get("perimetre_non_applique") or "")

    def test_decision_un_plugin_sans_ce_skill_n_applique_pas_le_filtre(self):
        """GARDE (comportement deja tenu ; prouve par mutation : la garde « ce skill absent de la liste »
        retiree). Une copie dont `skills/` est LISIBLE mais ne porte pas ce skill n'est pas le plugin : le
        filtre n'est pas applique, rien n'est ecarte en silence, et la sortie le dit."""
        a = self._initialise([("R-001", "zz-deployer-pack")])
        racine = a.base / "plug_sans"
        scripts = racine / "skills" / "zz-autre-skill" / "scripts"
        shutil.copytree(SCRIPTS_DIR, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        (racine / "skills" / "zz-autre-skill" / "SKILL.md").write_text("---\nname: zz-autre-skill\n---\n",
                                                                        encoding="utf-8")
        a.scripts = scripts
        _, sortie, appels = a.envoyer()
        self.assertEqual(appels.count("issue create"), 1, "une entree a ete ecartee")
        self.assertIn("plugin incomplet", sortie.get("perimetre_non_applique") or "")

    def test_decision_le_push_lance_par_le_hook_applique_le_filtre(self):
        """TOMBE sur l'etat d'avant. Chaine reelle : le hook, copie dans un plugin reduit, lance le push
        detache comme chez le partenaire ; l'entree etrangere ne part pas."""
        a = self._initialise([("R-001", "naming-diva-entities"), ("R-002", "zz-deployer-pack")])
        racine = self._mini_plugin(a)
        (racine / "skills" / "naming-diva-entities").mkdir()
        (racine / "skills" / "naming-diva-entities" / "SKILL.md").write_text("---\nname: x\n---\n",
                                                                             encoding="utf-8")
        shutil.copy2(HOOK, racine / "hooks" / HOOK.name)
        charge = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(a.ws / "RETEX-skills.md")}})
        r = subprocess.run([sys.executable, str(racine / "hooks" / HOOK.name)], input=charge.encode("utf-8"),
                           capture_output=True, env=a._env(), timeout=60)
        self.assertEqual(r.returncode, 0)
        log = a.ws / ".retex-push.log"
        fin = time.monotonic() + 90
        while time.monotonic() < fin:
            texte = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            if "OK created R-001" in texte and not (a.ws / ".retex-push.lock").exists():
                break
            time.sleep(0.3)
        else:
            self.fail("le push lance par le hook n'a pas abouti")
        time.sleep(0.5)
        titres = a.titres()
        self.assertTrue(_cree(titres, "R-001"), "le temoin n'est pas parti")
        self.assertFalse(_cree(titres, "R-002"), "l'entree etrangere est partie par le hook")


class TestJetonSousConfigGlobale(_BaseInit):

    def test_1044_deux_workspaces_sous_une_config_globale_deux_jetons(self):
        """GARDE (comportement deja tenu ; prouve par mutation : jeton ecrit a cote de la config). Deux
        workspaces sous UNE config globale : deux jetons distincts, chacun a cote de son RETEX, aucun dans
        le `~/.claude` (faux) que la config partage."""
        a = self.atelier_init()
        a.config_globale.write_text(json.dumps({"repo": "org/depot"}), encoding="utf-8")
        jetons = []
        for nom in ("zz_ws_a", "zz_ws_b"):
            ws = a.base / nom
            a.retex([("R-011", "naming-diva-entities")], ws=ws)
            (ws / ".retex-pushed.json").write_text("{}", encoding="utf-8")
            code, sortie, appels = a.envoyer(ws=ws)
            self.assertEqual(code, 0, sortie)
            self.assertTrue((ws / ".retex-workspace-id").exists(), "aucun jeton a cote du RETEX de %s" % nom)
            jetons.append((ws / ".retex-workspace-id").read_text(encoding="utf-8").strip())
        self.assertTrue(all(re.fullmatch(r"ws-[0-9a-f]{8}", j) for j in jetons), jetons)
        self.assertNotEqual(jetons[0], jetons[1], "deux workspaces, un meme jeton")
        self.assertFalse((a.home / ".claude" / ".retex-workspace-id").exists(), "un jeton a cote de la config")
        self.assertEqual(sorted(t.split(" ")[0][1:] for t in a.titres()), sorted(jetons))


class TestInitialisationRelancee(_BaseInit):
    """#846 (et le second workspace de #779) : relancer l'initialisation sur un etat conforme."""

    def _personnaliser(self, config: Path):
        d = json.loads(config.read_text(encoding="utf-8"))
        d["labels_default"] = ["retex", "label-maison"]
        config.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

    def _ni_force_ni_reset(self, err):
        self.assertNotIn("--force", err, "un etat conforme ne doit pas orienter vers --force")
        self.assertNotIn("--reset-tracking", err)

    def test_846_relance_locale_sans_effet(self):
        """TOMBE sur l'etat d'avant (code 1, « Utiliser --force »)."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities")])
        self.assertEqual(a.init()[0], 0)
        cfg, suivi = a.ws / ".retex-github.json", a.ws / ".retex-pushed.json"
        self._personnaliser(cfg)
        avant = (cfg.read_bytes(), suivi.read_bytes())
        code, _, err = a.init()
        self.assertEqual(code, 0, "relancer la meme commande doit etre sans effet")
        self.assertEqual((cfg.read_bytes(), suivi.read_bytes()), avant, "config ou suivi modifie")
        self.assertIn("config deja conforme", err)
        self._ni_force_ni_reset(err)

    def test_846_relance_globale_sans_effet(self):
        """TOMBE sur l'etat d'avant."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities")])
        self.assertEqual(a.init("--global")[0], 0)
        suivi = a.ws / ".retex-pushed.json"
        avant = (a.config_globale.read_bytes(), suivi.read_bytes())
        code, _, err = a.init("--global")
        self.assertEqual(code, 0)
        self.assertEqual((a.config_globale.read_bytes(), suivi.read_bytes()), avant)
        self._ni_force_ni_reset(err)

    def test_779_846_second_workspace_sous_config_globale(self):
        """TOMBE sur l'etat d'avant : le second workspace etait refuse, et `--force` -- seule sortie --
        perdait les labels personnalises de la config partagee."""
        a = self.atelier_init()
        wb = a.base / "ws_b"
        a.retex([("R-001", "naming-diva-entities")])
        self.assertEqual(a.init("--global")[0], 0)
        self._personnaliser(a.config_globale)
        avant = a.config_globale.read_bytes()
        a.retex([("R-%03d" % i, "naming-diva-entities") for i in range(1, 5)], ws=wb)
        code, _, err = a.init("--global", ws=wb)
        self.assertEqual(code, 0, "le second workspace doit s'initialiser")
        self.assertEqual(len(json.loads((wb / ".retex-pushed.json").read_text(encoding="utf-8"))), 4)
        self.assertEqual(a.config_globale.read_bytes(), avant, "la config partagee a ete modifiee")

    def test_846_premier_passage_interrompu_la_relance_cree_le_suivi(self):
        """TOMBE sur l'etat d'avant : config ecrite, suivi absent, et la relance refusee."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities")])
        code, _, _ = a.init(echec_parse=True)
        self.assertEqual(code, 1)
        self.assertTrue((a.ws / ".retex-github.json").exists())
        self.assertFalse((a.ws / ".retex-pushed.json").exists(), "etat a moitie initialise non obtenu")
        code, _, _ = a.init()
        self.assertEqual(code, 0)
        self.assertTrue((a.ws / ".retex-pushed.json").exists())

    def test_846_une_config_vers_un_autre_depot_est_refusee_et_le_dit(self):
        """TOMBE sur l'etat d'avant (le refus ne disait pas quel depot la config vise). Locale et globale."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities")])
        a.config_locale(repo="org/autre-depot")
        avant = (a.ws / ".retex-github.json").read_bytes()
        code, _, err = a.init()
        self.assertEqual(code, 1)
        self.assertIn("org/autre-depot", err)
        self.assertEqual((a.ws / ".retex-github.json").read_bytes(), avant)
        self.assertFalse((a.ws / ".retex-pushed.json").exists())
        (a.ws / ".retex-github.json").unlink()
        a.config_globale.write_text(json.dumps({"repo": "org/autre-depot"}), encoding="utf-8")
        avant = a.config_globale.read_bytes()
        code, _, err = a.init("--global")
        self.assertEqual(code, 1)
        self.assertIn("org/autre-depot", err)
        self.assertEqual(a.config_globale.read_bytes(), avant)
        self.assertFalse((a.ws / ".retex-pushed.json").exists())

    def test_846_une_config_illisible_ou_sans_depot_est_refusee_et_le_dit(self):
        """TOMBE sur l'etat d'avant (« sans depot » n'etait pas dit). Illisible : refus, fichier intact."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities")])
        cfg = a.ws / ".retex-github.json"
        cfg.write_text("{ pas du json", encoding="utf-8")
        code, _, err = a.init()
        self.assertEqual((code, cfg.read_text(encoding="utf-8")), (1, "{ pas du json"))
        cfg.write_text(json.dumps({"labels_default": ["retex"]}), encoding="utf-8")
        code, _, err = a.init()
        self.assertEqual(code, 1)
        self.assertIn("ne designe aucun depot", err)
        self.assertNotIn("None", err)

    def test_decision_l_init_dit_comment_envoyer_la_derniere_entree(self):
        """TOMBE sur l'etat d'avant. L'entree qu'on vient d'ecrire est marquee comme les autres : le script
        dit comment l'envoyer seule."""
        a = self.atelier_init()
        a.retex([("R-001", "naming-diva-entities"), ("R-002", "naming-diva-entities"),
                 ("R-003", "naming-diva-entities")])
        code, sortie, err = a.init()
        self.assertEqual(code, 0)
        self.assertIn("(R-003)", err)
        self.assertIn("--ids R-003", err)
        self.assertEqual(json.loads(sortie)["entries_marked"], 3, "la sortie JSON a change")


class TestInitialisationEncodage(_BaseInit):

    def test_un_titre_hors_cp1252_n_empeche_pas_l_initialisation(self):
        """TOMBE sur l'etat d'avant (defaut ancien) : la sortie du parseur, en UTF-8,
        etait lue dans l'encodage du poste ; un octet sans equivalent cp1252 faisait echouer
        l'initialisation (« ERROR: parsing RETEX »)."""
        a = self.atelier_init()
        (a.ws / "RETEX-skills.md").write_text(
            "# RETEX\n\n" + GABARIT.format(eid="R-001", skills="naming-diva-entities").replace(
                "Titre R-001", "Loupe \U0001F50D et \u00cdle"), encoding="utf-8")
        code, sortie, err = a.init()
        self.assertEqual(code, 0, "l'initialisation a echoue")
        self.assertEqual(json.loads(sortie)["entries_marked"], 1)


class TestInitPuisIds(_BaseInit):
    """#1043 : l'entree qui a motive l'initialisation, et le suivi des autres sous --backfill."""

    ANCIENNES = [("R-%03d" % i, "naming-diva-entities") for i in range(1, 11)]

    def test_1043_ids_envoie_l_entree_marquee_par_l_init(self):
        """TOMBE sur l'etat d'avant : `--ids R-011` ne creait rien (« unchanged »)."""
        a = self.atelier_init()
        a.retex(self.ANCIENNES + [("R-011", "naming-diva-entities")])
        self.assertEqual(a.init()[0], 0)
        _, _, appels = a.envoyer()
        self.assertNotIn("issue create", appels, "sans --ids, rien ne doit partir (temoin)")
        code, sortie, appels = a.envoyer("--ids", "R-011")
        self.assertEqual(code, 0)
        self.assertEqual(appels.count("issue create"), 1)
        self.assertEqual([p["id"] for p in sortie.get("pushed", [])], ["R-011"])

    def test_1043_backfill_ids_garde_le_suivi_des_autres(self):
        """TOMBE sur l'etat d'avant : les dix marques etaient effacees, et le push suivant creait dix issues."""
        a = self.atelier_init()
        a.retex(self.ANCIENNES + [("R-011", "naming-diva-entities")])
        self.assertEqual(a.init()[0], 0)
        _, _, appels = a.envoyer("--backfill", "--yes-i-want-to-push-everything", "--ids", "R-011")
        self.assertEqual(appels.count("issue create"), 1)
        suivi = a.suivi()
        self.assertTrue(all(e in suivi for e, _ in self.ANCIENNES), "des marques ont ete perdues")
        _, _, appels = a.envoyer()
        self.assertNotIn("issue create", appels)

    def test_1043_backfill_ids_sur_des_entrees_deja_poussees_sans_doublon(self):
        """TOMBE sur l'etat d'avant (mesure M4 : deux issues recreees au push suivant)."""
        a = self.atelier_init()
        a.retex([])
        self.assertEqual(a.init()[0], 0)
        a.retex([("R-001", "naming-diva-entities"), ("R-002", "naming-diva-entities"),
                 ("R-003", "naming-diva-entities")])
        _, _, appels = a.envoyer()
        self.assertEqual(appels.count("issue create"), 3)
        _, _, appels = a.envoyer("--backfill", "--yes-i-want-to-push-everything", "--ids", "R-002")
        self.assertEqual(appels.count("issue create"), 1)
        _, _, appels = a.envoyer()
        self.assertNotIn("issue create", appels, "des issues deja poussees sont recreees")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
