"""Ce qui part sur GitHub : ni identite, ni chemin du poste, ni nom de client -- et un jeton de workspace.

Le depot qui recoit les RETEX peut etre public. Le corps de chaque issue publiait pourtant le
chemin absolu du `RETEX-skills.md` (donc le dossier du client) et l'identite git du poste
(#808) ; deux workspaces qui avaient chacun un `R-011` publiaient deux issues que rien ne
distinguait, hors ce chemin (#1044). Decisions gardees ici :
- aucune identite dans le corps : GitHub montre deja le compte qui a cree l'issue ; ni
  `git config`, ni `USER_EMAIL` ne sont lus ;
- « Source » ne porte que le NOM du fichier ;
- un filet, a l'envoi, remplace ce qui designe le poste ou le client dans le titre et le
  corps ENTIER, en dernier (tous les champs, `Skill(s)` compris ; les libelles que le script
  fabrique restent tels quels) -- racine du workspace, tout autre chemin absolu ou qui part
  d'une variable (profil compris, reduit au seul nom du fichier), adresse e-mail, nom du
  dossier du workspace --, entre accolades, sans toucher au fichier local ni au hash ;
- un jeton opaque `ws-xxxxxxxx`, tire au hasard et derive de rien, prefixe le titre.

Les chemins du poste sont CONSTRUITS a l'execution (repertoire temporaire, ou concatenation
pour un profil), jamais ecrits d'un tenant dans ce fichier, et aucun cas ne lit `Path.home()` :
tous jouent sous un faux repertoire personnel. Les cas passent par le comportement public (`main()` de
`push_entry.py`, ou les scripts en sous-processus contre le faux `gh` des tests) : rejoues sur
la version d'avant, ils tombent sur une assertion, pas sur une signature.

Lancer :  py pushing-retex-to-github/tests/test_contenu_publie.py
"""

from __future__ import annotations

import importlib.util
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
from test_bout_en_bout_faux_gh import _Atelier, _Base, SCRIPTS_DIR  # noqa: E402

SKILL_DIR = TESTS_DIR.parent
PAGE_FORMAT = SKILL_DIR / "reference" / "issue-format.md"

# Identite git FABRIQUEE (GIT_CONFIG_GLOBAL pointe vers un fichier du dossier temporaire) :
# la configuration git du poste n'est jamais lue.
NOM_GIT = "Prenom Nomfabrique"
ADRESSE_GIT = "prenom.nom@exemple.invalid"
# Un chemin absolu de poste : lecteur, partage reseau, montage WSL.
CHEMIN_ABSOLU = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|/mnt/[a-z]/|(?<![A-Za-z0-9:\\])\\{2}[A-Za-z0-9._$-]+\\")
JETON = re.compile(r"^\[(ws-[0-9a-f]{8}) R-011\] ")
B = "\\"
# Le debut d'un profil Windows, CONSTRUIT : ecrit d'un seul tenant, suivi d'un nom, il serait
# refuse par le controle des traces du poste (et il en serait une).
USERS = "C" + ":" + B + "Users" + B

ENTREE = {
    "id": "R-050", "titre": "Un titre", "date": "2026-09-20",
    "skills": "naming-diva-entities", "categorie": "BUG-SKILL", "severite": "HAUTE",
    "resultat": "KO", "description": "Description.", "reproduction": "Reproduction.",
    "contournement": "Contournement.", "suggestion": "Suggestion.", "hash": "b" * 40,
}


def _charge(nom: str):
    spec = importlib.util.spec_from_file_location("contenu_publie_" + nom, SCRIPTS_DIR / f"{nom}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sans_gh(vrai):
    """`subprocess.run` / `Popen` qui levent sur une commande `gh` : seules les fonctions remplacees par
    `_publier` parlent a GitHub."""
    def appel(*a, **k):
        args = a[0] if a else k.get("args")
        tete = args[0] if isinstance(args, (list, tuple)) and args else ""
        if Path(os.fsdecode(tete) if tete else "").stem.lower() == "gh":
            raise RuntimeError("commande gh non simulee : %r" % (args,))
        return vrai(*a, **k)
    return appel


def _publier(entree: dict, source_file: str, dossier: Path, *extra):
    """Lance le vrai `push_entry.py` (main), creation simulee : rend (titre, corps) tels que publies.
    Tout `gh` lance par `subprocess` pendant l'appel leve ; un refus d'usage (option inconnue, code 2)
    rend (None, None)."""
    m = _charge("push_entry")
    m.gh_available = lambda: True
    m.gh_authenticated = lambda: True
    vus = {}

    def _creer(repo, title, body, labels):
        vus.update(titre=title, corps=body)
        return 901, "https://exemple.invalid/org/depot/issues/901"

    m.create_issue = _creer
    m.read_issue_labels = lambda repo, numero: ["retex"]
    config = dossier / "config_publier.json"
    config.write_text(json.dumps({"repo": "org/depot", "labels_default": ["retex"]}), encoding="utf-8")
    vieux = sys.argv, sys.stdout, sys.stderr
    sys.argv = ["push_entry", "--config", str(config), "--source-file", source_file,
                "--entry-json", json.dumps(entree, ensure_ascii=False), *extra]
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
    try:
        with mock.patch.object(subprocess, "run", _sans_gh(subprocess.run)), \
                mock.patch.object(subprocess, "Popen", _sans_gh(subprocess.Popen)):
            m.main()
    except SystemExit:
        pass
    finally:
        sys.argv, sys.stdout, sys.stderr = vieux
    return vus.get("titre"), vus.get("corps")


def _forme_courte(chemin: Path):
    if os.name != "nt":
        return None
    try:
        import ctypes
        tampon = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(chemin), tampon, 1024)
        return tampon.value if 0 < n < 1024 else None
    except (AttributeError, OSError, ValueError):
        return None


def _git_bash(chemin: str) -> str:
    return "/" + chemin[0].lower() + chemin[2:].replace("\\", "/")


def _section(corps: str, titre: str) -> str:
    """Le contenu de la section `## <titre>` du corps publie."""
    entete = "## %s\n\n" % titre
    debut = corps.index(entete) + len(entete)
    return corps[debut:corps.index("\n\n", debut)]


class _AtelierPoste(_Atelier):
    """Un workspace sous `<tmp>/<dossier>`, une identite git fabriquee, `USER_EMAIL` au choix."""

    def __init__(self, dossier="Specifs/zz_client", user_email=None):
        super().__init__()
        ws = self.base.joinpath(*dossier.split("/"))
        ws.mkdir(parents=True)
        for nom in (".retex-github.json", ".retex-pushed.json"):
            shutil.move(str(self.ws / nom), str(ws / nom))
        self.ws = ws
        self.gitconfig = self.base / "gitconfig_fabrique"
        self.gitconfig.write_text("[user]\n\tname = %s\n\temail = %s\n" % (NOM_GIT, ADRESSE_GIT),
                                  encoding="utf-8")
        self.user_email = user_email

    def _env(self):
        env = super()._env()
        env.pop("USER_EMAIL", None)
        if self.user_email:
            env["USER_EMAIL"] = self.user_email
        env.update({"GIT_CONFIG_GLOBAL": str(self.gitconfig), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CEILING_DIRECTORIES": str(self.base)})
        return env


def _pousser(a: _Atelier, *extra):
    """`push_new_entries.py` comme le hook le lance, plus des options. Rend (code, sortie JSON)."""
    r = subprocess.run([sys.executable, str(a.scripts / "push_new_entries.py"),
                        "--retex-file", str(a.ws / "RETEX-skills.md"), *extra],
                       capture_output=True, env=a._env(), timeout=600)
    try:
        return r.returncode, json.loads(r.stdout.decode("utf-8", "replace"))
    except ValueError:
        return r.returncode, {"NON_JSON": True}


def _entree_md(eid: str, titre: str, description: str) -> str:
    return ("### %s -- 2026-09-16 -- %s\n\n"
            "- **Skill(s)** : naming-diva-entities\n"
            "- **Categorie** : BUG-SKILL\n"
            "- **Severite** : HAUTE\n"
            "- **Resultat** : KO\n"
            "- **Description** : %s\n"
            "- **Reproduction** : Reproduction.\n"
            "- **Contournement** : Aucun.\n"
            "- **Suggestion** : Suggestion.\n") % (eid, titre, description)


class TestAucuneIdentiteNiChemin(_Base):
    """#808 : le corps publiait le chemin absolu du RETEX et l'identite git du poste."""

    def test_808_ni_chemin_ni_client_ni_identite_dans_le_corps_et_le_commentaire(self):
        """TOMBE sur l'etat d'avant : le bandeau citait `Prenom Nomfabrique <adresse>` et
        `Source : <dossier temporaire>\\Specifs\\zz_client\\RETEX-skills.md`, dans le corps comme
        dans le commentaire de mise a jour."""
        a = _AtelierPoste()
        self.addCleanup(a.fermer)
        a.poser(permission="TRIAGE")
        a.ecrire("R-001")
        code, sortie, _ = a.pousser()
        self.assertEqual(code, 0, "le push a echoue")
        self.assertEqual(len(a.issues()), 1, "la creation n'a pas eu lieu")
        corps = a.issues()["901"]["body"]
        f = a.ws / "RETEX-skills.md"
        f.write_text(f.read_text(encoding="utf-8").replace("Description de R-001.", "Description modifiee."),
                     encoding="utf-8")
        code, sortie, _ = a.pousser()
        commentaires = a.issues()["901"]["comments"]
        self.assertEqual(len(commentaires), 1, "la mise a jour n'a pas commente l'issue")
        for quoi, texte in (("corps", corps), ("commentaire", commentaires[0])):
            self.assertFalse(bool(CHEMIN_ABSOLU.search(texte)), "%s : un chemin du poste est publie" % quoi)
            self.assertNotIn("zz_client", texte, "%s : le dossier du client est publie" % quoi)
            self.assertNotIn(ADRESSE_GIT, texte, "%s : l'adresse git est publiee" % quoi)
            self.assertNotIn(NOM_GIT, texte, "%s : le nom git est publie" % quoi)
            self.assertIn("> Source : `RETEX-skills.md`.", texte, "%s : Source ne porte pas le seul nom" % quoi)

    def test_decision_aucune_identite_meme_avec_user_email(self):
        """TOMBE sur l'etat d'avant (`USER_EMAIL` etait recopie dans le bandeau). Decision : aucune
        identite dans le corps, GitHub montre le compte ; le login du compte (`moi` pour le faux
        `gh`) n'y entre pas non plus."""
        a = _AtelierPoste(user_email="%s <%s>" % (NOM_GIT, ADRESSE_GIT))
        self.addCleanup(a.fermer)
        a.poser(permission="TRIAGE")
        a.ecrire("R-001")
        code, sortie, _ = a.pousser()
        self.assertEqual(code, 0, "le push a echoue")
        corps = a.issues()["901"]["body"]
        bandeau = "\n".join(corps.splitlines()[:2])
        self.assertNotIn(ADRESSE_GIT, corps)
        self.assertNotIn(NOM_GIT, corps)
        self.assertNotIn("(GitHub)", corps)
        self.assertNotRegex(bandeau, r"(?<![\w-])moi(?![\w-])", "le login du compte est dans le bandeau")

    def test_decision_ni_git_config_ni_user_email_ne_sont_lus(self):
        """TOMBE sur l'etat d'avant (`detect_pushed_by` lisait `USER_EMAIL`, puis `git config`)."""
        for f in sorted(SCRIPTS_DIR.glob("*.py")):
            texte = f.read_text(encoding="utf-8")
            self.assertNotIn("USER_EMAIL", texte, f.name)
            self.assertIsNone(re.search(r"git\W{1,4}config", texte), "%s lit encore git config" % f.name)

    def test_decision_user_email_est_accepte_et_jamais_publie(self):
        """GARDE d'une decision deja tenue (prouvee par mutation : l'option retiree de l'un ou l'autre
        script). Un appelant qui passe encore `--user-email` (ancien hook, script maison) n'est pas refuse,
        et l'adresse ne part nulle part -- ni par `push_entry.py`, ni par `push_new_entries.py`."""
        with tempfile.TemporaryDirectory() as d:
            titre, corps = _publier(dict(ENTREE), str(Path(d) / "RETEX-skills.md"), Path(d),
                                    "--user-email", "zz.appelant@exemple.invalid")
        self.assertIsNotNone(corps, "push_entry.py refuse --user-email")
        self.assertNotIn("zz.appelant", titre + corps)
        a = _AtelierPoste()
        self.addCleanup(a.fermer)
        a.poser(permission="TRIAGE")
        a.ecrire("R-001")
        code, sortie = _pousser(a, "--user-email", "zz.appelant@exemple.invalid")
        self.assertEqual(code, 0, "push_new_entries.py refuse --user-email : %s" % sortie)
        i = a.issues()["901"]
        self.assertNotIn("zz.appelant", i["title"] + i["body"])


class TestFiletAlEnvoi(unittest.TestCase):
    """Decision : la regle d'ecriture fait ecrire tout chemin du poste sous une forme generique ;
    un filet, a l'envoi, rattrape ce qui reste -- titre et corps entier, jamais le fichier local ni
    le hash ; les libelles que le script fabrique restent tels quels. Seul un chemin SOUS la racine du
    workspace garde son chemin relatif ; tout autre chemin absolu, quelle que soit sa forme, devient
    `{chemin du poste}` suivi du seul nom de fichier : un cas par forme, les dossiers d'abord (un
    dossier publie est le defaut, la forme du marqueur vient ensuite). Les remplacements sont entre
    accolades : une forme en chevrons ressemble a une balise HTML."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zz_filet_", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.racine = self.base / "Specifs" / "zz client"
        self.racine.mkdir(parents=True)
        self.source = str(self.racine / "RETEX-skills.md")

    def _corps(self, description, titre="Un titre", racine=None, skills=None):
        entree = dict(ENTREE, description=description, titre=titre)
        if skills is not None:
            entree["skills"] = skills
        source = str(racine / "RETEX-skills.md") if racine is not None else self.source
        return _publier(entree, source, self.base)

    def _chemin(self, texte, attendu, dossiers=()):
        """Publie `texte` en Description : aucun des `dossiers` ne part, et la Description est `attendu`."""
        _, corps = self._corps(texte)
        publie = _section(corps, "Description")
        for dossier in dossiers:
            self.assertNotIn(dossier, publie, "un dossier du poste est publie : %r" % publie)
        self.assertEqual(publie, attendu)

    def test_les_graphies_de_la_racine_du_workspace_deviennent_workspace(self):
        """TOMBE sur l'etat soumis (`<workspace>`, en chevrons). Casse, `\\` ou `/`, `%20`, `/c/...`,
        `/mnt/c/...`, forme donnee, forme longue et forme courte 8.3 : toutes nomment la meme racine."""
        r = str(self.racine)
        formes = {
            r + "\\sources\\a.dhsp": "{workspace}\\sources\\a.dhsp",
            r.upper() + "\\sources\\b.dhsp": "{workspace}\\sources\\b.dhsp",
            r.replace("\\", "/") + "/sources/c.dhsp": "{workspace}/sources/c.dhsp",
            r.replace("\\", "/").replace(" ", "%20") + "/d.dhsp": "{workspace}/d.dhsp",
            _git_bash(r) + "/e.dhsp": "{workspace}/e.dhsp",
            "/mnt" + _git_bash(r) + "/f.dhsp": "{workspace}/f.dhsp",
            str(self.racine.resolve()) + "\\g.dhsp": "{workspace}\\g.dhsp",
        }
        courte = _forme_courte(self.racine)
        if courte and courte.lower() != r.lower():
            formes[courte + "\\h.dhsp"] = "{workspace}\\h.dhsp"
        _, corps = self._corps(" | ".join(formes))
        self.assertEqual(_section(corps, "Description"), " | ".join(formes.values()))
        self.assertFalse(bool(CHEMIN_ABSOLU.search(corps)), "un chemin du poste reste dans le corps")

    def test_seule_la_racine_du_workspace_garde_son_chemin_relatif(self):
        """TOMBE sur l'etat soumis (chevrons). Un dossier voisin au nom proche, ou le parent de la racine,
        est un autre chemin du poste : aucun de ses dossiers ne part."""
        r = str(self.racine)
        self._chemin(r + B + "sources" + B + "a.dhsp | " + r + "2" + B + "b.dhsp | "
                     + str(self.racine.parent) + B + "zz_autre" + B + "c.dhsp",
                     "{workspace}" + B + "sources" + B + "a.dhsp | {chemin du poste}" + B + "b.dhsp | "
                     "{chemin du poste}" + B + "c.dhsp", ("Specifs", "zz_autre", "client2"))

    def test_forme_lecteur_barre_inverse(self):
        """TOMBE sur l'etat soumis (chevrons). `X:\\...`, dossier a espaces compris."""
        self._chemin("voir D:" + B + "zz_partage" + B + "Societe Exemple" + B + "x.dhsp fin",
                     "voir {chemin du poste}" + B + "x.dhsp fin", ("zz_partage", "Societe"))

    def test_forme_lecteur_barre_oblique(self):
        """TOMBE sur l'etat soumis (chevrons). `X:/...`."""
        self._chemin("voir D:/zz_partage/Societe Exemple/x.dhsp fin", "voir {chemin du poste}/x.dhsp fin",
                     ("zz_partage", "Societe"))

    def test_forme_git_bash(self):
        """TOMBE sur l'etat soumis : `/c/...` et `/d/...` hors du workspace partaient avec leurs dossiers."""
        self._chemin("lire /c/zz_partage/x.dhsp et /d/zz_pack/y.dhsq",
                     "lire {chemin du poste}/x.dhsp et {chemin du poste}/y.dhsq", ("zz_partage", "zz_pack"))

    def test_forme_montage_wsl(self):
        """TOMBE sur l'etat soumis (chevrons). `/mnt/<lecteur>/...`."""
        self._chemin("lire /mnt/d/zz_partage/Societe Exemple/x.dhsp", "lire {chemin du poste}/x.dhsp",
                     ("zz_partage", "Societe"))

    def test_forme_partage_barres_inverses(self):
        """TOMBE sur l'etat soumis (chevrons). `\\\\serveur\\...` : le nom du serveur part avec le chemin."""
        self._chemin("lire " + B + B + "zzserveur" + B + "zzpartage" + B + "Societe Exemple" + B + "x.dhsp",
                     "lire {chemin du poste}" + B + "x.dhsp", ("zzserveur", "zzpartage", "Societe"))

    def test_forme_partage_barres_obliques(self):
        """TOMBE sur l'etat soumis : `//serveur/...` publiait le nom du serveur et ses dossiers."""
        self._chemin("lire //zzserveur/zzpartage/x.dhsp", "lire {chemin du poste}/x.dhsp",
                     ("zzserveur", "zzpartage"))

    def test_forme_longue(self):
        """TOMBE sur l'etat soumis. `\\\\?\\X:\\...` et `\\\\?\\UNC\\serveur\\...`."""
        self._chemin("lire " + B + B + "?" + B + "D:" + B + "zz_partage" + B + "x.dhsp et "
                     + B + B + "?" + B + "UNC" + B + "zzserveur" + B + "zzpartage" + B + "y.txt",
                     "lire {chemin du poste}" + B + "x.dhsp et {chemin du poste}" + B + "y.txt",
                     ("zz_partage", "zzserveur", "UNC", "?"))

    def test_forme_url_de_fichier(self):
        """TOMBE sur l'etat soumis. `file://serveur/...` et `file:///X:/...`."""
        self._chemin("lire file://zzserveur/zzpartage/x.dhsp et file:///D:/zz_partage/Societe%20Exemple/y.dhsp",
                     "lire {chemin du poste}/x.dhsp et {chemin du poste}/y.dhsp",
                     ("zzserveur", "zz_partage", "Societe", "file:"))

    def test_forme_home(self):
        """TOMBE sur l'etat soumis : `/home/<session>/...` publiait la session et ses dossiers."""
        self._chemin("lire /home/zzsession/zz_projets/x.dhsp et /home/zzsession",
                     "lire {chemin du poste}/x.dhsp et {chemin du poste}", ("zzsession", "zz_projets"))

    def test_forme_profil_session_a_espace_en_fin_de_phrase(self):
        """TOMBE sur l'etat soumis : le second mot d'une session a espace restait dans la phrase. Session
        suivie d'un mot en minuscules, puis en fin de phrase."""
        self._chemin("profil " + USERS + "Zz Session ouvert ; puis " + USERS + "Zz Session.",
                     "profil {chemin du poste} ouvert ; puis {chemin du poste}.", ("Zz", "Session", "Users"))

    def test_forme_profil_de_la_session_du_poste(self):
        """GARDE (comportement deja tenu ;prouve par mutation : aucune session du poste connue).
        La session de ce poste, ECRITE EN DUR (`zz session` : minuscules, une espace) et donnee par
        l'environnement : prise en entier apres `Users`, sous `\\` comme sous Git Bash, meme suivie d'un mot
        en minuscules. Aucun `Path.home()` : le cas joue sous un faux repertoire personnel."""
        with mock.patch.dict(os.environ, {"USERNAME": "zz session", "USER": "zz session"}):
            self._chemin(USERS + "zz session" + B + "Documents" + B + "zz.txt et /c/Users/zz session/Documents/zz.txt"
                         " et " + USERS + "zz session ouvert",
                         "{chemin du poste}" + B + "zz.txt et {chemin du poste}/zz.txt et {chemin du poste} ouvert",
                         ("session", "Documents"))

    def test_un_chemin_sous_le_profil_ne_publie_aucun_de_ses_dossiers(self):
        """TOMBE sur l'etat soumis : `<profil>\\Documents\\zz_projets\\...` publiait tous les dossiers situes
        sous le profil. Avec un nom de fichier, puis sans. Profil ECRIT EN DUR (aucun `Path.home()`)."""
        self._chemin(USERS + "zz session" + B + "Documents" + B + "zz_projets" + B + "Societe Exemple" + B + "x.dhsp et "
                     + USERS.replace(B, "/") + "zz session/Documents/zz_projets",
                     "{chemin du poste}" + B + "x.dhsp et {chemin du poste}",
                     ("Documents", "zz_projets", "Societe", "session"))

    def test_forme_onedrive(self):
        """TOMBE sur l'etat soumis : un dossier `OneDrive - <societe>` coupait le chemin, le reste partait."""
        self._chemin(USERS + "Zz Session" + B + "OneDrive - Zz Societe SA" + B + "Clients" + B + "x.dhsp et "
                     + USERS.replace(B, "/") + "Zz Session/OneDrive - Zz Societe SA/Clients/y.dhsp",
                     "{chemin du poste}" + B + "x.dhsp et {chemin du poste}/y.dhsp",
                     ("OneDrive", "Zz", "Societe", "Clients"))

    def test_forme_dossiers_de_plus_de_trois_mots(self):
        """TOMBE sur l'etat soumis : un dossier de plus de trois mots coupait le chemin, la suite partait."""
        self._chemin(B + B + "zzserveur" + B + "Clients Zz Lyon Est Nord" + B + "x.dhsp et D:" + B
                     + "Zz Groupe Industries Exemple SA" + B + "sources" + B + "y.dhsp",
                     "{chemin du poste}" + B + "x.dhsp et {chemin du poste}" + B + "y.dhsp",
                     ("zzserveur", "Lyon", "Groupe", "Industries", "sources"))

    def test_forme_pourcent_20(self):
        """TOMBE sur l'etat soumis (chevrons). `%20` dans un dossier, profil compris."""
        self._chemin("lire D:/zz_partage/Societe%20Exemple/x.dhsp et " + USERS.replace(B, "/")
                     + "Zz%20Session/Documents/y.txt",
                     "lire {chemin du poste}/x.dhsp et {chemin du poste}/y.txt",
                     ("zz_partage", "Societe", "Zz", "Documents"))

    def test_aucun_marqueur_en_chevrons(self):
        """TOMBE sur l'etat soumis : les remplacements s'ecrivaient `<workspace>`, `<client>`... -- une forme de
        balise HTML, que l'affichage d'une issue peut retirer. Titre et corps."""
        texte = " | ".join([str(self.racine) + B + "a.dhsp", "D:" + B + "zz" + B + "b.dhsp",
                            USERS + "Zz Session" + B + "c.txt", "prenom.nom@exemple.invalid", "chez zz client"])
        titre, corps = self._corps(texte, titre="Echec chez zz client sur D:" + B + "zz" + B + "b.dhsp")
        for quoi, publie in (("titre", titre), ("corps", corps)):
            self.assertIsNone(re.search(r"<[^<>\s][^<>]*>", publie), "%s : marqueur en chevrons" % quoi)
        for marqueur in ("{workspace}", "{chemin du poste}", "{adresse}", "{client}"):
            self.assertIn(marqueur, corps)

    def test_un_dossier_suivi_du_separateur_porte_n_importe_quel_caractere(self):
        """TOMBE sur une correction partielle : un dossier portant `'`, `,`, `(`, `)`, `[` ou `]` arretait le
        chemin, et la suite -- le nom du client -- partait. Un dossier SUIVI du separateur prend tout
        caractere sauf le separateur et la fin de ligne. Ses deux gardes : un autre debut de chemin dans le
        segment le termine (c'est un second chemin, masque a son tour), et un segment qui finit par un
        blanc n'est pas un dossier."""
        for dossier in ("L'Atelier du Bois", "Dupont, Fils et Cie", "Zzclient (Lyon)", "Zzclient [Lyon]"):
            with self.subTest(dossier=dossier):
                self._chemin("voir C:" + B + "Clients" + B + dossier + B + "x.dhsp fin",
                             "voir {chemin du poste}" + B + "x.dhsp fin", ("Atelier", "Fils", "Lyon", "Clients"))
        self._chemin("D:" + B + "zz" + B + "dossier, puis E:" + B + "zz_autre" + B + "y.dhsp",
                     "{chemin du poste}, puis {chemin du poste}" + B + "y.dhsp", ("dossier", "zz_autre"))
        self._chemin("D:" + B + "zz" + B + "x.dhsp et " + B + B + "zzserveur" + B + "p" + B + "y.txt",
                     "{chemin du poste}" + B + "x.dhsp et {chemin du poste}" + B + "y.txt", ("zzserveur",))

    def test_forme_chemin_qui_part_d_une_variable(self):
        """TOMBE sur une correction partielle : `~/`, `%NOM%`, `$env:NOM`, `$NOM`, `${NOM}` suivis d'un
        separateur -- la forme que Claude ecrit sous PowerShell ou Bash -- partaient tels quels, dossiers et
        nom du client compris."""
        self._chemin("~/Documents/Zzclient/a.dhsp ; %USERPROFILE%" + B + "Zzclient" + B + "b.dhsp ; $env:USERPROFILE"
                     + B + "Zzclient" + B + "c.dhsp ; $HOME/Zzclient/d.dhsp ; ${HOME}/Zzclient/e.dhsp",
                     "{chemin du poste}/a.dhsp ; {chemin du poste}" + B + "b.dhsp ; {chemin du poste}" + B
                     + "c.dhsp ; {chemin du poste}/d.dhsp ; {chemin du poste}/e.dhsp",
                     ("Zzclient", "Documents", "USERPROFILE", "HOME"))

    def test_chaque_champ_passe_au_filet(self):
        """TOMBE sur une correction partielle (le nom du dossier partait par `Skill(s)`). Un chemin, une
        adresse et le nom du dossier dans CHACUN des neuf champs que le partenaire ecrit : rien ne part, ni
        dans le corps ni dans le titre."""
        champs = ("titre", "skills", "categorie", "severite", "resultat", "description", "reproduction",
                  "contournement", "suggestion")
        entree = dict(ENTREE)
        for c in champs:
            entree[c] = "%s D:%szz_partage%s%s.txt zz.%s@exemple.invalid chez zz client" % (c, B, B, c, c)
        titre, corps = _publier(entree, self.source, self.base)
        publie = titre + "\n" + corps
        for fuite in ("zz_partage", "@exemple.invalid", "zz client"):
            self.assertNotIn(fuite, publie)
        for c in champs:
            self.assertIn("%s {chemin du poste}%s%s.txt {adresse} chez {client}" % (c, B, c), publie, c)

    def test_le_titre_porte_la_racine_et_le_nom_du_dossier(self):
        """GARDE (comportement deja tenu ;prouve par mutation : le titre passe au filet sans la
        racine du workspace). Un titre qui cite la racine et le nom du dossier."""
        titre, _ = self._corps("Description.", titre="Echec chez zz client sur " + str(self.racine) + B
                               + "sources" + B + "a.dhsp")
        self.assertEqual(titre, "[R-050] Echec chez {client} sur {workspace}" + B + "sources" + B + "a.dhsp")

    def test_decision_une_adresse_devient_adresse(self):
        """TOMBE sur l'etat soumis (chevrons). Une adresse ecrite dans un champ."""
        _, corps = self._corps("ecrire a prenom.nom@exemple.invalid demain")
        self.assertNotIn("exemple.invalid", corps)
        self.assertEqual(_section(corps, "Description"), "ecrire a {adresse} demain")

    def test_decision_le_nom_du_dossier_du_workspace_devient_client(self):
        """TOMBE sur l'etat soumis (chevrons). Le dossier du workspace porte le plus souvent le nom du client."""
        _, corps = self._corps("chez zz client, le module plante ; zz%20client aussi")
        self.assertEqual(_section(corps, "Description"), "chez {client}, le module plante ; {client} aussi")

    def _sous(self, nom, texte, skills=None):
        racine = self.base / "ws" / nom
        racine.mkdir(parents=True, exist_ok=True)
        return self._corps(texte, titre=texte, racine=racine, skills=skills)

    def test_le_nom_du_dossier_est_remplace_en_mot_entier(self):
        """TOMBE sur une correction partielle (`zzacme_X13` partait : `_` comptait comme une lettre). En
        mot entier, toute casse (MAJUSCULES comprises) ; un `_` le separe (`<client>_X13`, une base, un
        dossier derive) ; une lettre, un chiffre ou un tiret le prolonge (mot plus long, nom de skill)."""
        _, corps = self._sous("zzacme", "chez Zzacme et ZZACME, base zzacme_X13, dossier Zzacme_PROD ; "
                                        "xzzacmex, zzacme2 et naming-zzacme-x intacts")
        self.assertEqual(_section(corps, "Description"),
                         "chez {client} et {client}, base {client}_X13, dossier {client}_PROD ; "
                         "xzzacmex, zzacme2 et naming-zzacme-x intacts")

    def test_le_nom_du_dossier_est_remplace_aussi_dans_skills(self):
        """TOMBE sur une correction partielle : le champ `Skill(s)` echappait a ce remplacement, et ses
        notes entre parentheses sont du texte libre (« aucun (chez <client>, skill maison) »)."""
        _, corps = self._sous("zzacme", "chez zzacme", skills="naming-diva-entities, aucun (chez Zzacme, skill maison)")
        self.assertEqual(_section(corps, "Skill(s) concerne(s)"),
                         "naming-diva-entities, aucun (chez {client}, skill maison)")
        self.assertEqual(_section(corps, "Description"), "chez {client}")

    def test_diva_laisse_naming_diva_entities_intact(self):
        """TOMBE sur l'etat soumis : un workspace nomme `diva` publiait `naming-<client>-entities`."""
        texte = "naming-diva-entities plante ; le module diva aussi"
        titre, corps = self._sous("diva", texte, skills="naming-diva-entities")
        self.assertEqual(_section(corps, "Description"), texte)
        self.assertEqual(_section(corps, "Skill(s) concerne(s)"), "naming-diva-entities")
        self.assertEqual(titre, "[R-050] " + texte)

    def test_un_numero_de_version_ne_remplace_rien(self):
        """TOMBE sur l'etat soumis (`X13`, `x.13`, `V2026` et `7.5e` etaient remplaces). Un dossier nomme
        d'apres une version ne cache rien."""
        texte = "ERP Divalto X13, x.13, V2026 et 7.5e"
        for nom in ("X13", "x.13", "V2026", "7.5e"):
            _, corps = self._sous(nom, texte)
            self.assertEqual(_section(corps, "Description"), texte, nom)

    def test_les_autres_mots_techniques_ne_remplacent_rien(self):
        """TOMBE sur l'etat soumis (tous etaient remplaces : le seuil etait de 3 lettres). Le plugin, ses
        skills (lus sur le disque), `divalto`, `erp`, tout nom de moins de 4 lettres (2 compris) -- dans la
        Description comme dans `Skill(s)`, qui passe desormais au filet."""
        texte = "Divalto, erp, divalto-devkit, querying-diva-graph, abc et ab"
        for nom in ("Divalto", "erp", "divalto-devkit", "querying-diva-graph", "abc", "ab"):
            _, corps = self._sous(nom, texte, skills=texte)
            self.assertEqual(_section(corps, "Description"), texte, nom)
            self.assertEqual(_section(corps, "Skill(s) concerne(s)"), texte, nom)

    def test_une_source_relative_est_rendue_absolue(self):
        """TOMBE sur l'etat soumis : un `--source-file` relatif ne donnait aucune racine -- la racine du
        workspace partait comme un chemin quelconque, et le nom du dossier n'etait pas retire."""
        vieux = os.getcwd()
        os.chdir(str(self.base))
        self.addCleanup(os.chdir, vieux)
        relatif = os.path.join("Specifs", "zz client", "RETEX-skills.md")
        _, corps = _publier(dict(ENTREE, description=str(self.racine) + B + "sources" + B + "a.dhsp chez zz client"),
                            relatif, self.base)
        self.assertEqual(_section(corps, "Description"), "{workspace}" + B + "sources" + B + "a.dhsp chez {client}")

    def test_limite_un_mot_en_minuscules_apres_un_dossier_reste_dans_la_phrase(self):
        """LIMITE ecrite, pas un defaut : en fin de chemin, un dossier part avec les mots qui le suivent s'ils
        commencent par une majuscule ; un mot en minuscules reste dans la phrase, et une barre qui le
        suit n'est pas lue comme la suite du chemin."""
        self._chemin("D:" + B + "zz" + B + "dossier puis et/ou", "{chemin du poste} puis et/ou", ("dossier",))

    def test_le_titre_passe_au_filet_et_le_pied_de_page_reste_exact(self):
        """TOMBE sur l'etat soumis (chevrons). Le pied de page passe au filet avec le reste du corps, ses
        libelles gardes tels quels : le hash reste exact, il sert a retrouver l'issue."""
        titre, corps = self._corps("Description.", titre="Echec sur D:" + B + "zz_partage" + B + "x.dhsp")
        self.assertNotIn("zz_partage", titre)
        self.assertEqual(titre, "[R-050] Echec sur {chemin du poste}" + B + "x.dhsp")
        self.assertIn("_Hash : %s_" % ("b" * 40), corps)
        self.assertTrue(corps.startswith("> RETEX pousse automatiquement via le skill"), "bandeau altere")


class TestFiletNeTouchePasAuFichier(_Base):

    def test_hash_du_suivi_et_fichier_local_inchanges(self):
        """TOMBE sur l'etat d'avant (le chemin partait tel quel). Chaine reelle : le corps publie porte
        `{workspace}`, le hash suivi est celui du parseur, et le fichier local n'a pas bouge d'un octet."""
        a = _Atelier()
        self.addCleanup(a.fermer)
        a.poser(permission="TRIAGE")
        f = a.ws / "RETEX-skills.md"
        # La forme longue : celle que le push recoit (il resout le chemin du RETEX).
        racine = str(a.ws.resolve())
        f.write_text("# RETEX\n\n## Journal\n\n" + _entree_md(
            "R-001", "Titre", "lire " + racine + "\\sources\\zz.dhsp"), encoding="utf-8")
        avant = f.read_bytes()
        code, sortie, _ = a.pousser()
        self.assertEqual(code, 0, "le push a echoue")
        corps = a.issues()["901"]["body"]
        self.assertIn("lire {workspace}\\sources\\zz.dhsp", corps)
        self.assertNotIn(racine, corps)
        self.assertEqual(f.read_bytes(), avant, "le fichier local a change")
        r = subprocess.run([sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"), "--retex-file",
                            str(f)], capture_output=True, env=a._env(), timeout=60)
        attendu = json.loads(r.stdout.decode("utf-8"))["entries"][0]["hash"]
        self.assertEqual(a.suivi()["R-001"]["hash"], attendu, "le hash suivi n'est plus celui du parseur")


class TestLibellesFabriquesGardes(_Base):
    """Le corps ENTIER passe au filet, en dernier ; les libelles que le script fabrique restent tels quels."""

    def test_un_workspace_nomme_workspace_ou_hash_garde_son_pied_et_sa_mise_a_jour(self):
        """TOMBE sur une correction partielle (dossier `Workspace` : `{workspace}` devenait `{{client}}`). Un
        dossier nomme comme un libelle du pied de page : le corps porte `{workspace}` et `{client}` intacts,
        le pied de page exact (`_Workspace : ..._`, `_Hash : ..._`), et la mise a jour remplace le corps --
        sa garde relit ces deux lignes."""
        for nom in ("Workspace", "Hash"):
            with self.subTest(dossier=nom):
                a = _AtelierPoste(dossier="zz/" + nom)
                self.addCleanup(a.fermer)
                a.poser(permission="TRIAGE")
                f = a.ws / "RETEX-skills.md"
                # La forme longue : celle que le push recoit (il resout le chemin du RETEX).
                description = "chez %s, lire %s%ssources%sa.dhsp" % (nom, a.ws.resolve(), B, B)
                f.write_text("# RETEX\n\n## Journal\n\n" + _entree_md("R-001", "Titre", description),
                             encoding="utf-8")
                self.assertEqual(a.pousser()[0], 0)
                corps = a.issues()["901"]["body"]
                jeton = (a.ws / ".retex-workspace-id").read_text(encoding="utf-8").strip()
                self.assertIn("chez {client}, lire {workspace}" + B + "sources" + B + "a.dhsp", corps)
                self.assertIn("_Workspace : %s_" % jeton, corps)
                self.assertIn("_Hash : %s_" % a.suivi()["R-001"]["hash"], corps)
                for libelle in ("## Description", "## Suggestion", "_ID local : R-001_"):
                    self.assertIn(libelle, corps)
                f.write_text(f.read_text(encoding="utf-8").replace("chez %s" % nom, "chez %s, modifie" % nom),
                             encoding="utf-8")
                code, sortie, _ = a.pousser()
                self.assertTrue(((sortie.get("pushed") or [{}])[0].get("resync") or {}).get("corps"), sortie)
                self.assertIn("chez {client}, modifie", a.issues()["901"]["body"])


class TestJetonDeWorkspace(_Base):
    """#1044 : deux workspaces portant chacun un R-011 publiaient deux issues indiscernables."""

    def _workspace(self, a, chemin: Path, titre, description):
        chemin.mkdir(parents=True)
        shutil.copy2(a.base / "ws" / ".retex-github.json", chemin / ".retex-github.json")
        (chemin / ".retex-pushed.json").write_text("{}", encoding="utf-8")
        (chemin / "RETEX-skills.md").write_text("# RETEX\n\n" + _entree_md("R-011", titre, description),
                                                encoding="utf-8")
        a.ws = chemin

    def test_1044_deux_workspaces_deux_titres_distincts_sans_nom_de_dossier(self):
        """TOMBE sur l'etat d'avant : `[R-011] ...` des deux cotes, aucun jeton."""
        a = _Atelier()
        self.addCleanup(a.fermer)
        a.poser(permission="WRITE")
        wa, wb = a.base / "zz_client_a", a.base / "zz_client_b"
        self._workspace(a, wa, "conversion d'unites", "contenu du workspace A")
        code, _ = _pousser(a, "--dry-run")
        self.assertEqual(code, 0)
        self.assertFalse((wa / ".retex-workspace-id").exists(), "--dry-run a cree le jeton")
        self.assertEqual(_pousser(a)[0], 0)
        self._workspace(a, wb, "ticket zz", "contenu du workspace B")
        self.assertEqual(_pousser(a)[0], 0)
        issues = a.issues()
        self.assertEqual(sorted(issues), ["901", "902"])
        ta, tb = issues["901"]["title"], issues["902"]["title"]
        ja, jb = JETON.match(ta), JETON.match(tb)
        self.assertTrue(ja and jb, "titres sans jeton de workspace : %r / %r" % (ta, tb))
        self.assertNotEqual(ja.group(1), jb.group(1), "deux workspaces, un meme jeton")
        self.assertIn("_Workspace : %s_" % ja.group(1), issues["901"]["body"])
        self.assertIn("_Workspace : %s_" % jb.group(1), issues["902"]["body"])
        for texte in (ta, tb, issues["901"]["body"], issues["902"]["body"]):
            self.assertNotIn("zz_client_a", texte)
            self.assertNotIn("zz_client_b", texte)
        # Le jeton vit a cote du RETEX, pas dans la config (qui peut etre globale).
        self.assertEqual((wa / ".retex-workspace-id").read_text(encoding="utf-8").strip(), ja.group(1))
        self.assertNotIn("ws-", (wa / ".retex-github.json").read_text(encoding="utf-8"))
        # Stable d'un passage a l'autre : A modifie son entree, la mise a jour vise l'issue de A.
        avant = (wa / ".retex-workspace-id").read_bytes()
        a.ws = wa
        f = wa / "RETEX-skills.md"
        f.write_text(f.read_text(encoding="utf-8").replace("contenu du workspace A", "contenu A modifie"),
                     encoding="utf-8")
        code, sortie = _pousser(a)
        self.assertEqual([(p.get("action"), p.get("issue")) for p in sortie.get("pushed", [])],
                         [("updated", 901)])
        self.assertEqual((wa / ".retex-workspace-id").read_bytes(), avant, "le jeton a change")
        self.assertEqual(len(a.issues()), 2, "une issue de trop")

    def test_decision_le_jeton_n_est_derive_de_rien(self):
        """TOMBE sur l'etat d'avant (aucun jeton). Deux workspaces au MEME nom, dans deux dossiers :
        deux jetons differents -- le jeton ne vient ni du nom, ni du chemin."""
        a = _Atelier()
        self.addCleanup(a.fermer)
        a.poser(permission="WRITE")
        jetons = []
        for parent in ("un", "deux"):
            self._workspace(a, a.base / parent / "zz_ws", "meme titre", "meme contenu")
            self.assertEqual(_pousser(a)[0], 0)
            jetons.append((a.ws / ".retex-workspace-id").read_text(encoding="utf-8").strip()
                          if (a.ws / ".retex-workspace-id").exists() else None)
        self.assertTrue(all(j and re.fullmatch(r"ws-[0-9a-f]{8}", j) for j in jetons), jetons)
        self.assertNotEqual(jetons[0], jetons[1])

    def test_decision_un_jeton_supprime_est_retire_au_hasard(self):
        """GARDE (comportement deja tenu ; prouve par mutation : jeton derive du chemin du dossier). Dans le
        MEME dossier, `.retex-workspace-id` supprime puis re-tire a l'envoi suivant : un autre jeton."""
        a = _Atelier()
        self.addCleanup(a.fermer)
        a.poser(permission="WRITE")
        self._workspace(a, a.base / "zz_ws", "titre", "contenu")
        self.assertEqual(_pousser(a)[0], 0)
        fichier = a.ws / ".retex-workspace-id"
        avant = fichier.read_text(encoding="utf-8").strip()
        fichier.unlink()
        f = a.ws / "RETEX-skills.md"
        f.write_text(f.read_text(encoding="utf-8") + "\n" + _entree_md("R-012", "autre", "autre contenu"),
                     encoding="utf-8")
        self.assertEqual(_pousser(a)[0], 0)
        apres = fichier.read_text(encoding="utf-8").strip()
        self.assertRegex(apres, r"^ws-[0-9a-f]{8}$")
        self.assertNotEqual(avant, apres, "le jeton re-tire est le meme : il est derive")


class TestLaPageDitCeQuiPart(unittest.TestCase):

    def test_le_gabarit_de_la_page_est_le_bandeau_que_le_script_emet(self):
        """TOMBE sur l'etat d'avant (le gabarit annoncait « depuis le poste de <email> »). Lu dans la
        page ET dans ce que `push_entry.py` publie, comme le gabarit du commentaire."""
        page = PAGE_FORMAT.read_text(encoding="utf-8")
        m = re.search(r"## Body\s.*?```markdown\n(.*?)\n(.*?)\n", page, re.S)
        self.assertTrue(m, "gabarit du corps introuvable dans issue-format.md")
        with tempfile.TemporaryDirectory() as d:
            _, corps = _publier(dict(ENTREE), "RETEX-skills.md", Path(d))
        self.assertEqual(corps.splitlines()[:2], [m.group(1), m.group(2)])

    def test_la_page_dit_que_le_depot_peut_etre_public_et_ce_que_le_filet_remplace(self):
        """TOMBE sur une correction partielle (« hors du champ `Skill(s)` », que C3 rend faux). Lu dans la
        SECTION « Body » -- pas la page entiere : un renvoi des cas limites cite deja son intitule. Elle dit
        que le depot peut etre public, nomme les quatre remplacements entre accolades, donne les mots
        techniques que le code retient (lus dans `push_entry.py`) et la limite du filet."""
        brut = PAGE_FORMAT.read_text(encoding="utf-8")
        page = re.sub(r"\s+", " ", brut[brut.find("## Body"):brut.find("## Mise a jour d'une entree existante")])
        for attendu in ("**Le depot cible peut etre public.**", "entre accolades", "`{workspace}`",
                        "`{chemin du poste}`", "`{adresse}`", "`{client}`", "un chemin sous la racine du workspace",
                        "Seul ce chemin garde ses dossiers", "tout autre chemin absolu, quelle que soit sa forme",
                        "profil Windows compris", "suivi du seul nom de fichier", "ne reconnait que ces formes"):
            self.assertIn(attendu, page)
        self.assertNotIn("<profil>", page)
        self.assertNotIn("hors du champ `Skill(s)`", page)
        self.assertIsNone(re.search(r"`<(?:workspace|chemin du poste|adresse|client)>`", page))
        code = (SCRIPTS_DIR / "push_entry.py").read_text(encoding="utf-8")
        mots = ast.literal_eval(re.search(r"^MOTS_TECHNIQUES = (\{.*?\})$", code, re.M).group(1))
        mini = int(re.search(r"^NOM_DOSSIER_MIN = (\d+)$", code, re.M).group(1))
        for mot in sorted(m for m in mots if "-" not in m):
            self.assertIn("`%s`" % mot, page)
        self.assertIn("mot de moins de %d lettres" % mini, page)

    def test_la_page_ne_promet_pas_de_lien_au_corps_tronque(self):
        """TOMBE sur l'etat d'avant : la page promettait un « lien vers RETEX-skills.md commit hash »
        que le code n'ajoute pas. Elle cite desormais la marque que le code pose (lue dans le code)."""
        code = (SCRIPTS_DIR / "push_entry.py").read_text(encoding="utf-8")
        m = re.search(r'(_\[Tronque -- corps original > 60k chars\]_)', code)
        self.assertTrue(m, "marque de troncature introuvable dans push_entry.py")
        ligne = next((l for l in PAGE_FORMAT.read_text(encoding="utf-8").splitlines()
                      if l.startswith("| Body > 65k chars")), "")
        self.assertIn(m.group(1), ligne)
        self.assertNotIn("lien", ligne)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
