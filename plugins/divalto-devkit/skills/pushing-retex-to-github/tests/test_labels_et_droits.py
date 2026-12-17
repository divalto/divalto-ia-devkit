"""Tests de pushing-retex-to-github : sens des labels, verdict, suivi et rattrapage, droits.

Le defaut couvert ici est une chaine a trois etages : `push_entry.py` MESURE les labels
reellement poses, `push_new_entries.py` jetait la mesure, et le hook jetait la sortie.
La classe arrivait au verdict sans jamais arriver chez ses consommateurs -- et la
documentation, elle, decrivait deja le comportement correct. Observe en conditions
reelles : des dizaines d'issues creees sans un seul label, `errors: []` a chaque fois
(issues #806, #848, #851, #940, #974, #1042).

Ce que la suite garde, en plus de la propagation :
- une creation dont des labels manquent est une ERREUR explicite, et l'entree est suivie
  `pending-labels` (pas comme un succes) -- #974, suggestion 2 ;
- un push ulterieur fait avec le droit `triage` pose les labels manquants ; sans ce droit,
  il ne tente rien et le dit ;
- une relecture impossible est DITE (« non verifies »), jamais tue ;
- le chemin `--update`, qui ne pose aucun label, n'impute pas l'ecart au droit du compte.

Etiquettes des cas : « TOMBE sur l'etat d'avant » signifie que le cas echoue sur le code
tel qu'il etait avant la correction qu'il garde (rejoue et verifie). « GARDE-FOU » : le
cas passe aussi sur l'ancien code ; il protege un acquis, il ne mesure pas la correction.
« PROUVE PAR MUTATION » : le cas ne peut pas etre rejoue sur l'ancien code (la fonctionnalite
n'y existe pas) ; sa preuve est la mutation qui le fait tomber, pas un rejeu contre HEAD.

Aucun appel `gh` n'est emis : les fonctions qui l'invoquent sont remplacees et, la ou
c'est `subprocess.run` lui-meme qui est observe, la commande construite est inspectee
sans etre lancee. Le banc `_BancPushEntry` pose en plus le garde-fou dans l'environnement et
refuse tout `gh` lance par `subprocess` qu'il ne simule pas.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"

# La ligne de classification du corps d'issue, telle qu'un script la relirait.
LIGNE_CLASSIFICATION = re.compile(
    r"^\*\*Categorie\*\* : (?P<cat>.+?) \| \*\*Severite\*\* : (?P<sev>.+?)$", re.MULTILINE)

# Les clefs que TOUT chemin de push_entry.py doit rendre. `labels` n'en fait plus partie :
# c'est precisement le nom qui portait deux sens.
CLEFS_ATTENDUES = {
    "action", "issue", "url", "labels_requested", "labels_applied", "warning", "error",
    "resync", "titre",
}


def _charge(nom: str):
    """Importe un script du skill sans l'executer."""
    spec = importlib.util.spec_from_file_location("retexpush_" + nom, SCRIPTS_DIR / f"{nom}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _lancer(module, argv: list):
    """Appelle main() avec un argv donne et rend (code, JSON de stdout, stderr brut)."""
    vieux_argv, vieux_out, vieux_err = sys.argv, sys.stdout, sys.stderr
    tampon_out, tampon_err = io.StringIO(), io.StringIO()
    sys.argv, sys.stdout, sys.stderr = argv, tampon_out, tampon_err
    try:
        code = module.main()
    finally:
        sys.argv, sys.stdout, sys.stderr = vieux_argv, vieux_out, vieux_err
    brut = tampon_out.getvalue()
    return code, (json.loads(brut) if brut.strip() else None), tampon_err.getvalue()


ENTREE = {
    "id": "R-050", "titre": "Un titre", "date": "2026-09-20",
    "skills": "naming-diva-entities", "categorie": "BUG-SKILL", "severite": "HAUTE",
    "resultat": "KO", "description": "Description.", "reproduction": "Reproduction.",
    "contournement": "Contournement.", "suggestion": "Suggestion.",
    "hash": "b" * 40,
}

# Ce que derive_labels deduit de l'entree ci-dessus avec une config sans table de mapping.
LABELS_DEDUITS = ["retex", "categorie:bug-skill", "severite:haute"]


# Le garde-fou des sous-processus, pose aussi DANS le processus de test le temps d'un appel du banc.
GARDE_FOU = {"GH_HOST": "invalid.invalid", "GH_TOKEN": "invalide", "GH_ENTERPRISE_TOKEN": "invalide"}


def _est_gh(args) -> bool:
    """Vrai si la commande lancee est `gh` (liste d'arguments ou chaine, chemin complet compris)."""
    if isinstance(args, (list, tuple)):
        tete = args[0] if args else ""
    else:
        tete = (os.fsdecode(args).split() or [""])[0] if isinstance(args, (str, bytes)) else ""
    return Path(os.fsdecode(tete).strip('"')).stem.lower() == "gh"


@contextlib.contextmanager
def _garde_gh():
    """Le banc tourne DANS le processus de test : ni faux `gh`, ni environnement de sous-processus.
    Le temps de l'appel, le garde-fou est pose dans `os.environ` et tout `gh` lance par
    `subprocess.run` ou `subprocess.Popen` leve : une fonction `gh` neuve de `push_entry.py`, oubliee
    dans la liste des faux, echoue au lieu de partir avec le compte du poste."""
    vrai_run, vrai_popen = subprocess.run, subprocess.Popen

    def _refuser(vrai):
        def appel(*a, **k):
            args = a[0] if a else k.get("args")
            if _est_gh(args):
                raise RuntimeError("banc : commande gh non simulee : %r" % (args,))
            return vrai(*a, **k)
        return appel

    with mock.patch.dict(os.environ, GARDE_FOU):
        for nom in ("GITHUB_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
            os.environ.pop(nom, None)
        with mock.patch.object(subprocess, "run", _refuser(vrai_run)), \
                mock.patch.object(subprocess, "Popen", _refuser(vrai_popen)):
            yield


class _BancPushEntry:
    """Lance le vrai push_entry.py sans jamais atteindre `gh`.

    Les fonctions qui appellent `gh` sont remplacees (et tout autre `gh` leve : `_garde_gh`) ;
    la liste `appels` enregistre ce qui AURAIT ete demande, ce qui sert aussi a prouver
    qu'aucune ecriture inattendue n'est emise. `releves` : les etats successifs que rendra la relecture des labels (None =
    relecture ratee) ; a defaut, `poses` est rendu a chaque relecture.
    """

    def __init__(self, dossier, poses, echec=None, releves=None, echec_edit=None, numero=901,
                 issue_lue=None):
        self.d = Path(dossier)
        self.d.mkdir(parents=True, exist_ok=True)
        (self.d / ".retex-github.json").write_text(
            json.dumps({"repo": "org/depot"}), encoding="utf-8")
        self.poses = poses        # ce que la relecture des labels rendra (None = ratee)
        self.releves = list(releves) if releves is not None else None
        self.echec = echec        # message d'exception a lever depuis create / comment
        self.echec_edit = echec_edit
        self.numero = numero      # numero que la creation rend (None : URL illisible)
        # Ce que la lecture de l'issue rendra (`gh api repos/<depot>/issues/<n>`) : par defaut
        # une issue ouverte ; False = lecture ratee.
        self.issue_lue = issue_lue
        # Ce que la lecture des commentaires rendra : la version est-elle deja commentee ?
        self.deja_commente = False
        self.appels = []

    def _relire(self, repo, numero):
        self.appels.append({"gh": "issue view", "issue": numero})
        if self.releves is not None:
            v = self.releves.pop(0)
        else:
            v = self.poses
        return None if v is None else list(v)

    def lancer(self, *argv_extra, entree=None, gh_present=True):
        m = _charge("push_entry")
        m.gh_available = lambda: gh_present
        m.gh_authenticated = lambda: True

        def _create(repo, title, body, labels):
            self.appels.append({"gh": "issue create", "repo": repo, "labels": list(labels)})
            if self.echec:
                raise RuntimeError(self.echec)
            return self.numero, "https://exemple.invalid/org/depot/issues/901"

        def _comment(repo, numero, body):
            self.appels.append({"gh": "issue comment", "repo": repo, "issue": numero})
            if self.echec:
                raise RuntimeError(self.echec)
            return ""

        def _edit(repo, numero, labels):
            self.appels.append({"gh": "issue edit", "issue": numero, "labels": list(labels)})
            if self.echec_edit:
                raise RuntimeError(self.echec_edit)

        m.create_issue = _create
        m.comment_issue = _comment

        def _lire_issue(repo, numero):
            # Sans ce faux, la lecture de l'issue appellerait le VRAI `gh`.
            self.appels.append({"gh": "api issue", "issue": numero})
            if self.issue_lue is False:
                return None
            return dict(self.issue_lue or {"state": "open", "title": "", "body": ""})

        def _editer_issue(repo, numero, titre=None, corps=None):
            self.appels.append({"gh": "issue edit", "issue": numero, "titre": titre,
                                "corps": corps})
            if self.echec_edit:
                raise RuntimeError(self.echec_edit)

        m.lire_issue = _lire_issue
        m.editer_issue = _editer_issue
        m.ajouter_labels = _edit
        m.read_issue_labels = self._relire

        def _commentaire_publie(repo, numero, hash_entree):
            # Sans ce faux, la lecture des commentaires appellerait `gh` (le garde-fou leverait).
            self.appels.append({"gh": "api comments", "issue": numero})
            return self.deja_commente

        m.commentaire_publie = _commentaire_publie

        argv = ["push_entry",
                "--config", str(self.d / ".retex-github.json"),
                "--source-file", str(self.d / "RETEX-skills.md"),
                "--entry-json", json.dumps(entree or ENTREE, ensure_ascii=False),
                *argv_extra]
        with _garde_gh():
            return _lancer(m, argv)

    def commandes(self):
        return [a["gh"] for a in self.appels]


class TestFormeDeLaSortie(unittest.TestCase):
    """`labels` designait les labels POSES sur le chemin `created` et les labels DEMANDES
    sur les chemins `--update` et erreur. Un consommateur ne pouvait pas savoir lequel il
    tenait -- et celui qui comptait, le hook, n'en tenait aucun."""

    def _chemins(self, d):
        cree = _BancPushEntry(Path(d) / "a", poses=LABELS_DEDUITS).lancer()[1]
        attente = _BancPushEntry(Path(d) / "p", poses=["retex"]).lancer()[1]
        maj = _BancPushEntry(Path(d) / "b", poses=["retex"]).lancer(
            "--update", "--issue", "42")[1]
        err = _BancPushEntry(Path(d) / "c", poses=["retex"], echec="depot injoignable").lancer()[1]
        rattrapage = _BancPushEntry(Path(d) / "r", poses=None,
                                    releves=[["retex"], LABELS_DEDUITS]).lancer(
            "--relabel", "--issue", "42")[1]
        return {"created": cree, "pending-labels": attente, "updated": maj, "error": err,
                "relabel": rattrapage}

    def test_tous_les_chemins_rendent_les_memes_clefs(self):
        """TOMBE sur HEAD : le chemin `created` rendait `labels` + `labels_requested`
        (+ `warning` conditionnel), les deux autres rendaient `labels` seul. Etendu aux
        chemins `pending-labels` et `--relabel`, neufs : ils n'inventent pas leur forme."""
        with tempfile.TemporaryDirectory() as d:
            for nom, sortie in self._chemins(d).items():
                self.assertEqual(set(sortie), CLEFS_ATTENDUES,
                                 f"le chemin {nom} ne rend pas la meme forme que les autres")

    def test_le_nom_ambigu_a_disparu(self):
        """TOMBE sur HEAD : `labels` existait sur les trois chemins, avec deux sens.

        La clef est SUPPRIMEE et non conservee : un consommateur reste sur l'ancien nom
        echoue franchement, la ou un alias lui aurait rendu silencieusement un sens sur
        deux."""
        with tempfile.TemporaryDirectory() as d:
            for nom, sortie in self._chemins(d).items():
                self.assertNotIn("labels", sortie,
                                 f"le chemin {nom} porte encore le nom a deux sens")

    def test_actions_et_codes_de_retour(self):
        """Le contrat de sortie, chemin par chemin. `pending-labels` sort en 1 : l'issue
        existe, mais l'effet attendu -- une issue TRIABLE -- n'est pas obtenu."""
        with tempfile.TemporaryDirectory() as d:
            code, cree, _ = _BancPushEntry(Path(d) / "a", poses=LABELS_DEDUITS).lancer()
            self.assertEqual((code, cree["action"], cree["issue"]), (0, "created", 901))
            code, att, _ = _BancPushEntry(Path(d) / "p", poses=["retex"]).lancer()
            self.assertEqual((code, att["action"], att["issue"]), (1, "pending-labels", 901))
            code, maj, _ = _BancPushEntry(Path(d) / "b", poses=["retex"]).lancer(
                "--update", "--issue", "42")
            self.assertEqual((code, maj["action"], maj["issue"]), (0, "updated", 42))
            code, err, _ = _BancPushEntry(Path(d) / "c", poses=[], echec="boum").lancer()
            self.assertEqual((code, err["action"]), (1, "error"))
            self.assertIn("boum", err["error"])


class TestUsageDeLaLigneDeCommande(unittest.TestCase):
    """Les erreurs d'usage de `push_entry.py` sortent en 2, avec la meme forme JSON que le reste."""

    def test_update_et_relabel_s_excluent(self):
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "u", poses=["retex"]).lancer(
                "--update", "--relabel", "--issue", "42")
            self.assertEqual(code, 2, sortie)
            self.assertEqual(sortie["action"], "error")
            self.assertIn("s'excluent", sortie["error"])
            self.assertEqual(set(sortie), CLEFS_ATTENDUES, "meme forme que les autres chemins")

    def test_update_et_relabel_exigent_une_issue(self):
        for mode in ("--update", "--relabel"):
            with tempfile.TemporaryDirectory() as d:
                code, sortie, _ = _BancPushEntry(Path(d) / "u", poses=["retex"]).lancer(mode)
                self.assertEqual(code, 2, (mode, sortie))
                self.assertIn("requiert --issue", sortie["error"])


class TestSensUniqueDesLabels(unittest.TestCase):
    """Un nom, une chose : `labels_requested` est ce que l'entree implique,
    `labels_applied` est ce que l'issue porte. Sur tous les chemins."""

    def test_labels_applied_est_toujours_le_releve_de_l_issue(self):
        """TOMBE sur HEAD : sur `--update`, `labels` valait la liste DEMANDEE -- lire
        l'ecart y etait impossible, et le chemin `--update` est celui de toutes les
        mises a jour d'entree."""
        with tempfile.TemporaryDirectory() as d:
            for nom, argv in (("created", ()), ("updated", ("--update", "--issue", "42"))):
                sortie = _BancPushEntry(Path(d) / nom, poses=["retex"]).lancer(*argv)[1]
                self.assertEqual(sortie["labels_applied"], ["retex"],
                                 f"{nom} : labels_applied doit etre le releve de l'issue")
                self.assertEqual(sortie["labels_requested"], LABELS_DEDUITS,
                                 f"{nom} : labels_requested doit etre ce que l'entree implique")

    def test_une_creation_sans_tous_ses_labels_est_une_erreur_explicite(self):
        """TOMBE sur l'etat d'avant (#974, suggestion 2) : `action: created`, `error:
        null` -- un succes, alors que l'issue n'est pas triable. Le message nomme les
        manquants et la cause la plus frequente, au conditionnel."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "c", poses=["retex"]).lancer()
            self.assertEqual(sortie["action"], "pending-labels")
            self.assertEqual(code, 1)
            self.assertEqual(sortie["issue"], 901, "l'issue existe : son numero doit sortir")
            self.assertIsNotNone(sortie["error"])
            for lbl in ("categorie:bug-skill", "severite:haute"):
                self.assertIn(lbl, sortie["error"])
            self.assertIn("triage", sortie["error"].lower(), "le message doit dire quoi demander")

    def test_la_mise_a_jour_n_impute_pas_l_ecart_au_droit(self):
        """TOMBE sur l'etat d'avant : « compte sans droit triage/push ? » sur un chemin qui
        ne tente JAMAIS de poser un label (`gh issue comment` seul). Un compte
        administrateur recevait le meme faux diagnostic."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushEntry(Path(d) / "u", poses=["retex"])
            code, sortie, _ = banc.lancer("--update", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (0, "updated"))
            self.assertIsNotNone(sortie["warning"], "l'ecart doit etre signale")
            self.assertIn("categorie:bug-skill", sortie["warning"])
            texte = sortie["warning"].lower()
            self.assertNotIn("triage", texte, "l'ecart est impute au droit du compte")
            self.assertNotIn("droit", texte, "l'ecart est impute au droit du compte")
            self.assertIn("ne pose aucun label", texte)
            # L'issue est lue d'abord (lecture seule) : rien ne part sur une issue fermee.
            self.assertEqual(banc.commandes(), ["api issue", "api comments", "issue comment", "issue view"],
                             "le chemin --update ne doit ni creer ni editer")

    def test_aucun_avertissement_quand_tout_est_pose(self):
        """TOMBE sur HEAD (la clef `warning` n'existait pas) ; garde aussi contre le cri au
        loup : un push nominal ne doit rien signaler."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "ok", poses=list(LABELS_DEDUITS)).lancer()
            self.assertEqual(code, 0)
            self.assertIsNone(sortie["warning"])
            self.assertIsNone(sortie["error"])
            self.assertEqual(sortie["labels_applied"], LABELS_DEDUITS)

    def test_une_relecture_impossible_est_dite_et_n_est_pas_une_absence(self):
        """TOMBE sur l'etat d'avant : `warning: null` -- rien n'etait dit, alors que rien
        n'avait ete mesure (ce qui n'a pas pu etre relu s'ecrit « non mesure »).
        Et le message ne doit pas non plus annoncer des labels absents : il ne le sait pas."""
        with tempfile.TemporaryDirectory() as d:
            for nom, argv, action in (("c", (), "created"),
                                      ("u", ("--update", "--issue", "42"), "updated")):
                code, sortie, _ = _BancPushEntry(Path(d) / nom, poses=None).lancer(*argv)
                self.assertEqual((code, sortie["action"]), (0, action), nom)
                self.assertIsNone(sortie["labels_applied"], "non mesure doit rester non mesure")
                self.assertIsNotNone(sortie["warning"], f"{nom} : la relecture ratee est tue")
                self.assertIn("non verifi", sortie["warning"])
                self.assertNotIn("absents", sortie["warning"],
                                 "un ecart non mesure est annonce comme constate")

    def test_la_relecture_reelle_distingue_echec_et_liste_vide(self):
        """TOMBE sur HEAD : `read_issue_labels` rendait [] dans les trois cas d'echec.

        Le cas precedent passe par un faux ; celui-ci mesure la vraie fonction, sinon
        rien ne relierait la semantique testee au code qui la produit."""
        m = _charge("push_entry")

        class _R:
            def __init__(self, rc, out=""):
                self.returncode, self.stdout, self.stderr = rc, out, ""

        with mock.patch.object(m.subprocess, "run", return_value=_R(1)):
            self.assertIsNone(m.read_issue_labels("org/depot", 1), "code non nul -> non mesure")
        with mock.patch.object(m.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(m.read_issue_labels("org/depot", 1), "gh absent -> non mesure")
        with mock.patch.object(m.subprocess, "run", return_value=_R(0, "")):
            self.assertEqual(m.read_issue_labels("org/depot", 1), [],
                             "lecture reussie et vide -> liste vide, pas None")
        with mock.patch.object(m.subprocess, "run", return_value=_R(0, "retex\nbug-skill\n")):
            self.assertEqual(m.read_issue_labels("org/depot", 1), ["retex", "bug-skill"])

    def test_labels_manquants_ne_parle_que_de_ce_qu_il_a_mesure(self):
        """PIN de semantique : None (non mesure) n'est ni un ecart ni une absence d'ecart."""
        m = _charge("push_entry")
        self.assertIsNone(m.labels_manquants(["retex"], None))
        self.assertEqual(m.labels_manquants(["retex"], ["retex", "autre"]), [])
        self.assertEqual(m.labels_manquants(["retex", "bug-skill"], ["retex"]), ["bug-skill"])

    def test_les_erreurs_precoces_portent_les_labels_demandes(self):
        """TOMBE sur l'etat d'avant : `gh` absent rendait `labels_requested: []` alors que
        l'entree implique trois labels -- le champ y voulait dire « non calcule », le
        double sens qu'un champ ne doit pas porter."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "g", poses=None).lancer(gh_present=False)
            self.assertEqual((code, sortie["action"]), (1, "error"))
            self.assertIn("gh CLI absent", sortie["error"])
            self.assertEqual(sortie["labels_requested"], LABELS_DEDUITS)

    def test_le_chemin_exception_garde_les_labels_demandes(self):
        """TOMBE sur l'etat d'avant (`labels_requested` n'existait pas : KeyError). Il tue
        aussi une mutation qui survivait (retirer `labels_requested` du chemin exception) :
        aucun cas ne le lisait."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "x", poses=None, echec="boum").lancer()
            self.assertEqual((code, sortie["action"]), (1, "error"))
            self.assertEqual(sortie["labels_requested"], LABELS_DEDUITS)


class TestRattrapageDUneIssue(unittest.TestCase):
    """`push_entry.py --relabel --issue N` : pose les labels que l'entree implique et que
    l'issue ne porte pas, puis RELIT. `gh issue edit --add-label` echoue franchement sans
    le droit `triage` -- contrairement a la creation, qui ignore les labels en silence."""

    def test_les_labels_manquants_sont_poses_puis_relus(self):
        """TOMBE sur l'etat d'avant : le mode n'existait pas (erreur d'usage)."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushEntry(Path(d) / "r", poses=None, releves=[["retex"], LABELS_DEDUITS])
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (0, "labels-rattrapes"))
            self.assertEqual(sortie["labels_applied"], LABELS_DEDUITS)
            self.assertEqual(banc.commandes(), ["api issue", "issue view", "issue edit", "issue view"])
            edit = [a for a in banc.appels if a["gh"] == "issue edit"][0]
            self.assertEqual(edit["labels"], ["categorie:bug-skill", "severite:haute"],
                             "seuls les MANQUANTS sont poses")
            self.assertEqual(edit["issue"], 42)

    def test_rien_a_poser_rien_n_est_edite(self):
        """TOMBE sur l'etat d'avant (mode absent). Une issue complete n'est pas touchee."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushEntry(Path(d) / "r", poses=LABELS_DEDUITS)
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (0, "labels-complets"))
            self.assertEqual(banc.commandes(), ["api issue", "issue view"])

    def test_t12_etat_illisible_pendant_le_rattrapage_rien_n_est_pose_et_c_est_dit(self):
        """GARDE (comportement deja tenu ; prouve par mutation : la garde de l'etat illisible retiree). La
        lecture de l'issue echoue pendant le rattrapage : rien n'est relu ni pose, l'entree reste
        `pending-labels`, et l'erreur dit que l'etat de l'issue n'a pas pu etre lu."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushEntry(Path(d) / "r", poses=["retex"], issue_lue=False)
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (1, "pending-labels"))
            self.assertEqual(banc.commandes(), ["api issue"])
            self.assertIn("pas pu etre lu", sortie["error"] or "")

    def test_un_refus_de_github_laisse_l_entree_en_attente(self):
        """TOMBE sur l'etat d'avant (mode absent). Le refus est rendu tel quel : c'est lui
        qui dit au partenaire quel droit manque."""
        with tempfile.TemporaryDirectory() as d:
            refus = "GraphQL: moi does not have the correct permissions to execute AddLabelsToLabelable"
            banc = _BancPushEntry(Path(d) / "r", poses=["retex"], echec_edit=refus)
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (1, "pending-labels"))
            self.assertIn("AddLabelsToLabelable", sortie["error"])
            self.assertEqual(sortie["labels_applied"], ["retex"])

    def test_une_relecture_ratee_n_est_jamais_un_rattrapage(self):
        """TOMBE sur l'etat d'avant (mode absent). Avant l'ajout : on ne sait pas ce qui
        manque, on ne pose rien. Apres l'ajout : on ne sait pas si c'est pose, on ne le
        declare pas rattrape."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushEntry(Path(d) / "a", poses=None, releves=[None])
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (1, "pending-labels"))
            self.assertEqual(banc.commandes(), ["api issue", "issue view"],
                             "rien ne doit etre pose a l'aveugle")
            self.assertIn("relecture", sortie["error"])
            banc = _BancPushEntry(Path(d) / "b", poses=None, releves=[["retex"], None])
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (1, "pending-labels"))
            self.assertIsNone(sortie["labels_applied"])
            self.assertIn("non verifi", sortie["error"])

    def test_un_label_qui_ne_prend_pas_n_est_pas_declare_pose(self):
        """TOMBE sur l'etat d'avant (mode absent). `gh` sort en 0 mais la relecture montre
        encore un manquant : l'entree reste en attente."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushEntry(Path(d) / "r", poses=None,
                                  releves=[["retex"], ["retex", "categorie:bug-skill"]])
            code, sortie, _ = banc.lancer("--relabel", "--issue", "42")
            self.assertEqual((code, sortie["action"]), (1, "pending-labels"))
            self.assertIn("severite:haute", sortie["error"])

    def test_le_rattrapage_exige_un_numero_d_issue(self):
        """TOMBE sur l'etat d'avant (option inconnue : argparse sortait en 2 sans JSON)."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "r", poses=None).lancer("--relabel")
            self.assertEqual(code, 2)
            self.assertEqual(sortie["action"], "error")

    def test_la_commande_d_ajout_ne_touche_qu_aux_labels_demandes(self):
        """TOMBE sur l'etat d'avant (la fonction est neuve). La commande est inspectee,
        jamais lancee : elle n'ajoute que les labels passes, et ne retire rien."""
        m = _charge("push_entry")
        vus = []

        class _R:
            returncode, stdout, stderr = 0, "", ""

        def _faux_run(cmd, **kw):
            vus.append(list(cmd))
            return _R()

        with mock.patch.object(m.subprocess, "run", _faux_run):
            m.ajouter_labels("org/depot", 42, ["severite:haute", "bug-skill"])
        self.assertEqual(vus, [["gh", "issue", "edit", "42", "--repo", "org/depot",
                                "--add-label", "severite:haute", "--add-label", "bug-skill"]])


class TestCorpsDeLIssue(unittest.TestCase):
    """Le corps est la seule zone qu'un compte en lecture peut ecrire. Categorie et
    Severite n'y figuraient pas : sans droit de labelliser, la classification etait
    purement perdue (22 issues mesurees sur un seul poste)."""

    def _corps(self, **remplace):
        pe = _charge("push_entry")
        entree = dict(ENTREE, **remplace)
        return pe.format_body(entree, "RETEX-skills.md")

    def test_le_corps_porte_categorie_et_severite(self):
        """TOMBE sur HEAD : `format_body` ne les reprenait nulle part."""
        m = LIGNE_CLASSIFICATION.search(self._corps())
        self.assertIsNotNone(m, "aucune ligne de classification dans le corps")
        self.assertEqual(m.group("cat"), "BUG-SKILL")
        self.assertEqual(m.group("sev"), "HAUTE")

    def test_la_ligne_est_la_meme_sans_categorie_ni_severite(self):
        """TOMBE sur HEAD. Inconditionnelle : une ligne qui n'apparait que parfois n'est
        pas un format, et un script qui la cherche ne peut pas distinguer « absente »
        de « vide »."""
        corps = self._corps(categorie="", severite=None)
        m = LIGNE_CLASSIFICATION.search(corps)
        self.assertIsNotNone(m, "la ligne doit rester presente sans categorie ni severite")
        self.assertIn("non renseignee", m.group("cat"))
        self.assertIn("non renseignee", m.group("sev"))

    def test_la_valeur_est_rendue_telle_quelle(self):
        """TOMBE sur HEAD. Les valeurs reelles portent des notes entre parentheses et des
        categories multiples : la ligne les rend verbatim, elle ne re-interprete rien."""
        corps = self._corps(categorie="SUGGESTION + BUG-SKILL (au depart SUGGESTION)",
                            severite="MOYENNE")
        m = LIGNE_CLASSIFICATION.search(corps)
        self.assertEqual(m.group("cat"), "SUGGESTION + BUG-SKILL (au depart SUGGESTION)")
        self.assertEqual(m.group("sev"), "MOYENNE")

    def test_la_classification_precede_le_premier_titre(self):
        """TOMBE sur HEAD. Placee apres les sections, elle serait hors de l'apercu que
        GitHub montre dans une liste d'issues -- c'est-a-dire invisible la ou on trie."""
        corps = self._corps()
        self.assertLess(corps.index("**Categorie** :"), corps.index("## Resultat"))

    def test_le_pied_de_page_reste_exploitable(self):
        """GARDE-FOU : l'arbitrage des numeros en double lit le hash DANS le corps de
        l'issue. Ajouter une ligne ne doit pas casser ce marqueur."""
        corps = self._corps()
        pne = _charge("push_new_entries")
        self.assertEqual(pne._hash_marque(corps), ENTREE["hash"])


ENTREE_MD = """### {eid} -- 2026-09-20 -- Un titre

- **Skill(s)** : naming-diva-entities
- **Categorie** : BUG-SKILL
- **Severite** : HAUTE
- **Resultat** : KO
- **Description** : Description.
- **Reproduction** : Reproduction.
- **Contournement** : Contournement.
- **Suggestion** : Suggestion.
"""


def _hash_de(texte: str, dossier: Path) -> dict:
    """Les hash que le vrai parseur calcule pour ce texte, par identifiant."""
    chemin = dossier / "_hash.md"
    chemin.write_text(texte, encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
                        "--retex-file", str(chemin)], capture_output=True, text=True,
                       encoding="utf-8")
    chemin.unlink()
    return {e["id"]: e["hash"] for e in json.loads(r.stdout)["entries"]}


class _BancPushLot:
    """Lance le vrai push_new_entries.py avec un push_entry simule.

    Le faux rend exactement la forme de sortie de `push_entry.py` -- c'est la seule chose
    que le lot est cense propager. `rattrapage` : ce que rendrait `push_entry.py
    --relabel` ; `droit` : ce que rendrait la lecture de `viewerPermission`. Chaque appel
    au faux est enregistre, et la lecture du droit aussi : un rattrapage qui ne doit pas
    etre tente se prouve par leur absence.
    """

    def __init__(self, dossier, poses, avertissement=None, action="created", erreur=None,
                 entrees=("R-050",), tracking=None, rattrapage=None, droit="TRIAGE",
                 liste=None):
        self.d = Path(dossier)
        self.d.mkdir(parents=True, exist_ok=True)
        (self.d / ".retex-github.json").write_text(
            json.dumps({"repo": "org/depot"}), encoding="utf-8")
        self.texte = "# RETEX\n\n## Journal\n\n" + "\n".join(
            ENTREE_MD.format(eid=e) for e in entrees)
        (self.d / "RETEX-skills.md").write_text(self.texte, encoding="utf-8")
        (self.d / ".retex-pushed.json").write_text(json.dumps(tracking or {}), encoding="utf-8")
        self.poses = poses
        self.avertissement = avertissement
        self.action = action
        self.erreur = erreur
        self.rattrapage = rattrapage or {}
        self.droit = droit
        self.liste = liste        # ce que rendrait la liste des issues du compte (None = echec)
        self.appels = []
        self.lectures_du_droit = 0
        self.lectures_de_la_liste = 0
        self.touches_du_verrou = 0

    def hash(self, eid="R-050"):
        return _hash_de(self.texte, self.d)[eid]

    def run(self, *argv_extra):
        m = _charge("push_new_entries")

        def faux_push_one(entry, config_path, source_file, update_issue, relabel_issue=None,
                          **kw):
            if relabel_issue is not None:
                self.appels.append(("relabel", entry["id"], relabel_issue))
                if self.rattrapage.get("_leve"):
                    raise RuntimeError("panne simulee pendant le rattrapage")
                r = {"action": "labels-rattrapes", "issue": relabel_issue, "url": None,
                     "labels_requested": list(LABELS_DEDUITS),
                     "labels_applied": list(LABELS_DEDUITS), "warning": None, "error": None}
                r.update(self.rattrapage)
                return r
            self.appels.append(("update" if update_issue else "create", entry["id"],
                                update_issue))
            if self.action == "timeout":
                # Ce que rend le vrai push_one quand push_entry.py depasse son delai.
                return {"action": "timeout", "error": "delai depasse (simule)"}
            return {
                "action":           self.action,
                "issue":            None if self.action == "error" else (update_issue or 901),
                "url":              None if self.action == "error" else "u/901",
                "labels_requested": list(LABELS_DEDUITS),
                "labels_applied":   None if self.poses is None else list(self.poses),
                "warning":          self.avertissement,
                "error":            self.erreur,
            }

        def faux_droit(repo):
            self.lectures_du_droit += 1
            return self.droit

        def fausse_liste(repo):
            self.lectures_de_la_liste += 1
            return None if self.liste is None else [dict(i) for i in self.liste]

        m.push_one = faux_push_one
        m.hashes_connus_de_l_issue = lambda repo, numero: []
        m.lire_permission = faux_droit
        m.lister_issues_du_compte = fausse_liste

        def faux_toucher(verrou_path):
            self.touches_du_verrou += 1

        m.toucher_verrou = faux_toucher
        code, sortie, _ = _lancer(
            m, ["push_new_entries", "--retex-file", str(self.d / "RETEX-skills.md"),
                *argv_extra])
        return code, sortie

    @property
    def journal(self):
        p = self.d / ".retex-push.log"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    @property
    def tracking(self):
        return json.loads((self.d / ".retex-pushed.json").read_text(encoding="utf-8"))


MESSAGE_ATTENTE = ("labels non poses sur l'issue : categorie:bug-skill, severite:haute "
                   "(compte sans droit `triage` ?)")


class TestPropagationDuVerdict(unittest.TestCase):
    """La regression exacte : `push_new_entries.py` ne gardait que
    `{"id","issue","action","url"}` de la sortie de `push_entry.py`. La mesure existait,
    elle mourait dans le sous-processus."""

    def test_une_creation_sans_ses_labels_sort_en_erreur_avec_son_issue(self):
        """TOMBE sur l'etat d'avant : `errors` ne portait ni le numero ni l'URL de l'issue
        -- or elle EXISTE : sans eux, on la recreerait -- ni les labels relus."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=["retex"], action="pending-labels",
                                erreur=MESSAGE_ATTENTE)
            code, sortie = banc.run()
            self.assertEqual(code, 0, sortie)
            self.assertEqual(sortie["pushed"], [], "une issue non triable n'est pas un succes")
            erreur = sortie["errors"][0]
            self.assertEqual(erreur["action"], "pending-labels")
            self.assertEqual((erreur["issue"], erreur["url"]), (901, "u/901"))
            self.assertEqual(erreur["labels_applied"], ["retex"])
            self.assertEqual(erreur["labels_requested"], LABELS_DEDUITS)
            self.assertIn("severite:haute", erreur["error"])

    def test_l_ecart_est_ecrit_dans_le_log(self):
        """TOMBE sur HEAD : le log ne portait qu'une ligne `OK created`, c'est-a-dire un
        succes. Or le log est la source de verite quand le push part depuis le hook."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=[], action="pending-labels",
                                erreur=MESSAGE_ATTENTE)
            banc.run()
            journal = banc.journal
            self.assertIn("ERROR R-050 issue#901", journal, "l'ecart doit etre trace en erreur")
            self.assertIn("pending-labels", journal)
            self.assertIn("triage", journal.lower(), "le log doit dire quoi demander")
            self.assertNotIn("OK created R-050", journal, "un succes est trace")
            self.assertIn("ERROR 1 issue(s) creee(s) sans tous leurs labels", journal,
                          "la ligne de synthese du passage manque")

    def test_un_push_nominal_ne_signale_rien_mais_porte_la_mesure(self):
        """TOMBE sur HEAD (les champs manquent). Double role : pas de cri au loup, et la
        mesure est presente meme quand elle est bonne -- sinon son absence serait
        ambigue. Et le suivi ne marque rien en attente."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=list(LABELS_DEDUITS))
            _, sortie = banc.run()
            self.assertNotIn("warnings", sortie)
            self.assertEqual(sortie["errors"], [])
            self.assertEqual(sortie["pushed"][0]["labels_applied"], LABELS_DEDUITS)
            self.assertIsNone(sortie["pushed"][0]["warning"])
            self.assertNotIn("WARN R-050", banc.journal)
            self.assertNotIn("etat", banc.tracking["R-050"])

    def test_une_erreur_garde_les_labels_demandes(self):
        """TOMBE sur HEAD : `errors` ne portait que `{"id","error"}`, donc on ne savait
        pas ce que l'entree aurait du recevoir."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, action="error",
                                erreur="gh issue create echec : 403")
            _, sortie = banc.run()
            self.assertEqual(sortie["pushed"], [])
            self.assertEqual(sortie["errors"][0]["labels_requested"], LABELS_DEDUITS)
            self.assertIn("403", sortie["errors"][0]["error"])

    def test_une_relecture_impossible_est_dite_et_suivie(self):
        """TOMBE sur l'etat d'avant : l'entree etait suivie comme un succes, donc jamais
        reverifiee. Elle est desormais en attente, pour qu'un push ulterieur la relise."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None,
                                avertissement="labels non verifies : relecture impossible")
            _, sortie = banc.run()
            self.assertEqual(sortie["warnings"][0]["id"], "R-050")
            self.assertIn("WARN R-050", banc.journal)
            fiche = banc.tracking["R-050"]
            self.assertEqual(fiche.get("etat"), "pending-labels")
            self.assertIsNone(fiche.get("labels_manquants", "absent"),
                              "non mesure : la liste des manquants est inconnue, pas vide")


class TestSuiviEnAttente(unittest.TestCase):
    """#974, suggestion 2 : « marquer l'entree `pending-labels` dans le tracking plutot
    que `created`, pour qu'un push ulterieur avec les droits suffisants puisse
    rattraper ». Sans ce marquage, une entree creee sans labels etait suivie comme les
    autres : son hash ne changeant pas, tout push ulterieur la sautait (`unchanged`)."""

    def _en_attente(self, banc, manquants=("categorie:bug-skill", "severite:haute")):
        return {"R-050": {"issue": 901, "hash": banc.hash(), "url": "u/901",
                          "last_push": "2026-09-20T10:00:00", "etat": "pending-labels",
                          "labels_manquants": list(manquants)}}

    def test_la_creation_sans_labels_marque_l_entree_en_attente(self):
        """TOMBE sur l'etat d'avant : la fiche de suivi ne portait aucun etat -- et, pour
        une action inconnue, elle n'etait meme pas ecrite : le push suivant RECREAIT
        l'issue."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=["retex"], action="pending-labels",
                                erreur=MESSAGE_ATTENTE)
            banc.run()
            fiche = banc.tracking["R-050"]
            self.assertEqual(fiche["issue"], 901, "l'issue creee doit etre suivie")
            self.assertEqual(fiche["etat"], "pending-labels")
            self.assertEqual(fiche["labels_manquants"], ["categorie:bug-skill", "severite:haute"])
            banc.run()
            self.assertEqual([a[0] for a in banc.appels], ["create", "relabel"],
                             "le second push doit rattraper, pas recreer")

    def test_un_push_ulterieur_avec_le_droit_rattrape_les_labels(self):
        """TOMBE sur l'etat d'avant : l'entree en attente etait sautee (`unchanged`)."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None)
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [("relabel", "R-050", 901)])
            self.assertEqual(sortie["labels_rattrapes"][0]["id"], "R-050")
            fiche = banc.tracking["R-050"]
            self.assertNotIn("etat", fiche, "l'entree rattrapee est toujours en attente")
            self.assertNotIn("labels_manquants", fiche)
            self.assertIn("OK rattrapage R-050", banc.journal)

    def test_sans_le_droit_rien_n_est_tente_et_c_est_dit(self):
        """TOMBE sur l'etat d'avant (rien n'etait dit). Avec le droit `READ`, chaque essai
        echouerait : on lit le droit UNE fois, on ne tente rien, et on dit pourquoi."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, droit="READ")
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [], "un rattrapage voue a l'echec a ete tente")
            self.assertEqual(banc.lectures_du_droit, 1)
            attente = sortie["labels_en_attente"][0]
            self.assertEqual((attente["id"], attente["issue"]), ("R-050", 901))
            self.assertIn("READ", attente["raison"])
            self.assertIn("Triage", attente["raison"])
            self.assertEqual(banc.tracking["R-050"]["etat"], "pending-labels")
            self.assertIn("WARN 1 entree(s) en attente de labels (pending-labels) -- rattrapage "
                          "non tente : droit `READ` sur le depot", banc.journal)

    def test_sans_aucun_droit_non_plus_rien_n_est_tente(self):
        """`NONE` est un niveau, comme `READ` : poser un label y est refuse aussi."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, droit="NONE")
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [], "un rattrapage voue a l'echec a ete tente")
            self.assertIn("NONE", sortie["labels_en_attente"][0]["raison"])

    def test_le_verrou_est_rafraichi_avant_chaque_rattrapage(self):
        """Un rattrapage peut durer jusqu'a DELAI_PUSH_ONE_S : sans rafraichir le verrou avant
        chaque appel, un passage long se le ferait reprendre (comme abandonne) par un second."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None)
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            banc.run()
            self.assertEqual(banc.appels, [("relabel", "R-050", 901)])
            self.assertEqual(banc.touches_du_verrou, 1,
                             "le verrou doit etre rafraichi avant CHAQUE rattrapage")

    def test_un_rattrapage_refuse_reste_en_attente(self):
        """TOMBE sur l'etat d'avant. Droit annonce suffisant, mais GitHub refuse : le refus
        est rendu, l'entree reste en attente, et ses manquants sont RECALCULES sur ce que la
        relecture a montre. La fiche part avec une liste differente de celle qu'on attend :
        sinon un suivi jamais mis a jour passerait pour juste (mutation mesuree)."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, rattrapage={
                "action": "pending-labels", "labels_applied": ["retex"],
                "error": "gh issue edit echec : GraphQL: refuse"})
            suivi = self._en_attente(banc, manquants=list(LABELS_DEDUITS))
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            _, sortie = banc.run()
            self.assertIn("refuse", sortie["labels_en_attente"][0]["raison"])
            fiche = banc.tracking["R-050"]
            self.assertEqual(fiche["etat"], "pending-labels")
            self.assertEqual(fiche["labels_manquants"], ["categorie:bug-skill", "severite:haute"])

    def test_labels_complets_leve_aussi_l_attente(self):
        """TOMBE sur l'etat d'avant. Une issue completee entre-temps (par un mainteneur) :
        le rattrapage n'a rien a poser, et l'attente doit tomber quand meme -- sinon elle
        serait reprise a chaque push."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None,
                                rattrapage={"action": "labels-complets"})
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run()
            self.assertNotIn("etat", banc.tracking["R-050"])
            self.assertEqual(sortie["labels_rattrapes"][0]["action"], "labels-complets")

    def test_une_mise_a_jour_non_relue_garde_l_attente(self):
        """TOMBE sur l'etat d'avant. Mise a jour d'une entree en attente, relecture ratee :
        on ne sait pas si l'issue est complete, l'attente reste (manquants inconnus)."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, action="updated",
                                avertissement="labels non verifies")
            suivi = self._en_attente(banc)
            suivi["R-050"]["hash"] = "0" * 40
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            banc.run()
            fiche = banc.tracking["R-050"]
            self.assertEqual(fiche.get("etat"), "pending-labels", fiche)
            self.assertIsNone(fiche.get("labels_manquants", "absent"))

    def test_un_droit_non_lu_n_empeche_pas_le_rattrapage(self):
        """TOMBE sur l'etat d'avant. Seul un droit LU comme insuffisant arrete le rattrapage :
        un droit non lu (reseau, gh absent) n'est pas un droit READ -- on tente, et c'est
        la reponse de GitHub qui dira."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, droit=None)
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            banc.run()
            self.assertEqual(banc.appels, [("relabel", "R-050", 901)])

    def test_une_fiche_sans_numero_d_issue_n_est_jamais_tentee(self):
        """TOMBE sur l'etat d'avant. Sans numero, `push_one` n'aurait rien a rattraper -- et
        appele sans numero, il CREERAIT une issue. Aucun appel, et c'est dit."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None)
            suivi = self._en_attente(banc)
            suivi["R-050"]["issue"] = None
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [], "un appel a ete emis sans numero d'issue")
            self.assertIn("numero d'issue inconnu", sortie["labels_en_attente"][0]["raison"])

    def test_le_dry_run_ne_touche_a_rien(self):
        """TOMBE sur l'etat d'avant (l'attente n'etait pas listee). `--dry-run` n'appelle
        pas `gh` : ni rattrapage, ni lecture du droit."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None)
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._en_attente(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run("--dry-run")
            self.assertEqual((banc.appels, banc.lectures_du_droit), ([], 0))
            self.assertEqual(sortie["labels_en_attente"][0]["id"], "R-050")
            self.assertEqual(banc.tracking["R-050"]["etat"], "pending-labels")

    def test_le_filtre_ids_borne_aussi_le_rattrapage(self):
        """TOMBE sur l'etat d'avant. `--ids R-051` ne doit rattraper que R-051."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, entrees=("R-050", "R-051"))
            suivi = self._en_attente(banc)
            suivi["R-051"] = dict(suivi["R-050"], issue=902, hash=banc.hash("R-051"))
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            banc.run("--ids", "R-051")
            self.assertEqual(banc.appels, [("relabel", "R-051", 902)])
            self.assertEqual(banc.tracking["R-050"]["etat"], "pending-labels")

    def test_une_mise_a_jour_ne_perd_pas_l_attente(self):
        """TOMBE sur l'etat d'avant : la fiche etait reecrite sans son etat, et l'entree
        disparaissait du rattrapage. Si la relecture montre l'issue complete, l'attente
        est levee ; sinon elle est gardee, manquants recalcules."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=["retex"], action="updated",
                                avertissement="l'issue ne porte pas tous les labels")
            suivi = self._en_attente(banc)
            suivi["R-050"]["hash"] = "0" * 40               # l'entree a change depuis
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            banc.run()
            self.assertEqual([a[0] for a in banc.appels], ["update"],
                             "l'entree touchee par ce passage n'est pas rattrapee dans la foulee")
            fiche = banc.tracking["R-050"]
            self.assertEqual(fiche["etat"], "pending-labels")
            self.assertEqual(fiche["labels_manquants"], ["categorie:bug-skill", "severite:haute"])

            banc2 = _BancPushLot(Path(d) / "ws2", poses=list(LABELS_DEDUITS), action="updated")
            suivi2 = self._en_attente(banc2)
            suivi2["R-050"]["hash"] = "0" * 40
            (banc2.d / ".retex-pushed.json").write_text(json.dumps(suivi2), encoding="utf-8")
            banc2.run()
            self.assertNotIn("etat", banc2.tracking["R-050"],
                             "l'issue relue complete doit sortir de l'attente")

    def test_une_entree_sortie_du_fichier_reste_listee(self):
        """TOMBE sur l'etat d'avant. Plus de texte, plus de labels a deduire : on ne tente
        rien, mais l'issue reste listee en attente."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, entrees=("R-051",))
            suivi = {"R-050": {"issue": 901, "hash": "c" * 40, "url": "u/901",
                               "etat": "pending-labels", "labels_manquants": ["retex"]},
                     "R-051": {"issue": 902, "hash": banc.hash("R-051"), "url": "u/902"}}
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [])
            self.assertIn("absente", sortie["labels_en_attente"][0]["raison"])


class _R:
    """Resultat de subprocess.run simule."""

    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


class TestPushOneReel(unittest.TestCase):
    """Le VRAI `push_one` (seul `subprocess.run` est simule) : c'est lui qui relie le lot a
    `push_entry.py`, et toutes les autres suites le remplacent."""

    def _push_one(self, effet, vus=None):
        m = _charge("push_new_entries")

        def _run(cmd, **kw):
            if vus is not None:
                vus.append(kw.get("timeout"))
            return effet(cmd, **kw)

        with mock.patch.object(m.subprocess, "run", _run):
            return m, m.push_one(dict(ENTREE), Path("c.json"), Path("RETEX-skills.md"), None)

    def test_un_code_1_avec_son_json_est_lu_quand_meme(self):
        """GARDE-FOU du contrat anti-doublon (passe sur l'etat d'avant). `push_entry.py` sort
        en 1 sur `pending-labels`, ET rend l'issue creee. Lire ce code comme une erreur
        ferait perdre le suivi -- et recreer l'issue a chaque push (mutation mesuree)."""
        verdict = {"action": "pending-labels", "issue": 901, "url": "u/901",
                   "labels_requested": ["retex"], "labels_applied": [], "warning": None,
                   "error": "labels non poses"}
        _, r = self._push_one(lambda cmd, **kw: _R(1, json.dumps(verdict)))
        self.assertEqual((r["action"], r["issue"]), ("pending-labels", 901))

    def test_un_delai_depasse_ne_fait_pas_planter_le_passage(self):
        """TOMBE sur l'etat d'avant : TimeoutExpired remontait et faisait planter le passage
        AVANT l'ecriture du suivi."""
        def _trop_lent(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

        vus = []
        m, r = self._push_one(_trop_lent, vus)
        self.assertEqual(r["action"], "timeout")
        self.assertIn("delai", r["error"])
        self.assertEqual(vus, [m.DELAI_PUSH_ONE_S], "le delai passe n'est pas la constante")

    def test_un_lancement_impossible_est_une_erreur(self):
        """TOMBE sur l'etat d'avant (FileNotFoundError remontait)."""
        def _absent(cmd, **kw):
            raise FileNotFoundError("py")

        _, r = self._push_one(_absent)
        self.assertEqual(r["action"], "error")

    def test_le_delai_couvre_le_pire_chemin_du_fils(self):
        """PIN (valeurs de configuration, pas un usage) : le delai de `push_one` doit rester
        au-dessus de TOUT ce que `push_entry.py` peut attendre. Mesure du defaut : 60 s pour
        un rattrapage qui en attend jusqu'a 75. Borne prise large : la somme des delais du
        fils, plus le plus grand (la relecture est faite deux fois)."""
        m = _charge("push_new_entries")
        delais = [int(x) for x in re.findall(r"timeout=(\d+)",
                                             (SCRIPTS_DIR / "push_entry.py").read_text(encoding="utf-8"))]
        self.assertTrue(delais, "aucun delai trouve dans push_entry.py")
        self.assertGreater(m.DELAI_PUSH_ONE_S, sum(delais) + max(delais),
                           "delais du fils %s, delai de push_one %s" % (delais, m.DELAI_PUSH_ONE_S))

    def test_la_lecture_du_droit_du_lot_ne_devine_rien(self):
        """TOMBE sur l'etat d'avant (miroir de init_config, jamais teste) : un echec de `gh`
        ou son absence rendent « non lu » (None), jamais READ -- sinon l'attente serait
        listee « droit READ » sans mesure."""
        m = _charge("push_new_entries")
        with mock.patch.object(m.subprocess, "run", return_value=_R(1, err="HTTP 502")):
            self.assertIsNone(m.lire_permission("org/depot"))
        with mock.patch.object(m.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIsNone(m.lire_permission("org/depot"))
        with mock.patch.object(m.subprocess, "run", return_value=_R(0, "\n")):
            self.assertIsNone(m.lire_permission("org/depot"))
        with mock.patch.object(m.subprocess, "run", return_value=_R(0, "triage\n")):
            self.assertEqual(m.lire_permission("org/depot"), "TRIAGE")

    def test_une_creation_sans_numero_n_est_pas_mesuree(self):
        """TOMBE sur l'etat d'avant. Une URL dont on ne tire pas de numero : rien n'a pu etre
        relu, donc `labels_applied` vaut null -- pas [], qui voudrait dire « mesure, rien de
        pose »."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, _ = _BancPushEntry(Path(d) / "n", poses=["x"], numero=None).lancer()
            self.assertEqual((code, sortie["action"]), (0, "created"))
            self.assertIsNone(sortie["labels_applied"])
            self.assertIn("non verifi", sortie["warning"])


class TestSuiviEcritAuFil(unittest.TestCase):
    """« Le suivi d'une issue creee doit etre ecrit avant tout ce qui peut echouer
    ensuite. » Il ne l'etait qu'en fin de passage."""

    def test_le_suivi_d_une_issue_creee_survit_a_une_panne_ulterieure(self):
        """TOMBE sur l'etat d'avant : R-051 est creee, puis le rattrapage de R-050 tombe en
        panne ; le suivi n'etait jamais ecrit, et R-051 etait recreee au push suivant."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=list(LABELS_DEDUITS),
                                entrees=("R-050", "R-051"), rattrapage={"_leve": True})
            suivi = {"R-050": {"issue": 900, "hash": banc.hash("R-050"), "url": "u/900",
                               "etat": "pending-labels", "labels_manquants": ["retex"]}}
            (banc.d / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                banc.run()
            self.assertEqual(banc.appels[0], ("create", "R-051", None))
            self.assertEqual(banc.tracking.get("R-051", {}).get("issue"), 901,
                             "l'issue creee n'est pas dans le suivi sur disque : %s" % banc.tracking)


class TestVerrouEntretenu(unittest.TestCase):
    """Le verrou est repris comme abandonne au-dela de 5 minutes, d'apres sa DATE. Un appel
    a `push_entry.py` peut durer jusqu'a son delai : sans rafraichissement, un passage long
    se ferait prendre le verrou par un second push -- deux pushes, des doublons."""

    def test_le_verrou_est_rafraichi_avant_chaque_appel(self):
        """TOMBE sur l'etat d'avant : la date du verrou etait posee une fois, a sa creation."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=list(LABELS_DEDUITS),
                                entrees=("R-050", "R-051"))
            verrou = banc.d / ".retex-push.lock"
            ages = []
            vieux = time.time() - 3600
            m = _charge("push_new_entries")

            def faux_push_one(entry, config_path, source_file, update_issue, relabel_issue=None,
                              **kw):
                ages.append(time.time() - verrou.stat().st_mtime)
                os.utime(verrou, (vieux, vieux))          # le verrou « vieillit » pendant l'appel
                return {"action": "created", "issue": 900 + len(ages), "url": "u",
                        "labels_requested": list(LABELS_DEDUITS),
                        "labels_applied": list(LABELS_DEDUITS), "warning": None, "error": None}

            m.push_one = faux_push_one
            m.hashes_connus_de_l_issue = lambda repo, numero: []
            m.lire_permission = lambda repo: "TRIAGE"
            m.lister_issues_du_compte = lambda repo: []
            _lancer(m, ["push_new_entries", "--retex-file", str(banc.d / "RETEX-skills.md")])
            self.assertEqual(len(ages), 2)
            self.assertLess(ages[1], 60, "le verrou n'a pas ete rafraichi entre deux appels : "
                                         "age %.0f s" % ages[1])


class TestCreationIncertaine(unittest.TestCase):
    """Un delai depasse PENDANT une creation : l'issue a peut-etre ete creee. Ne pas la
    suivre la faisait recreer ; la recreer a l'aveugle ferait un doublon. Elle est suivie
    `creation-incertaine`, puis cherchee sur GitHub par son hash (la liste des issues du
    compte), et recreee SEULEMENT si elle n'y est pas et que la creation est ancienne."""

    def _incertaine(self, banc, depuis=None, hash_=None):
        return {"R-050": {"issue": None, "url": None, "hash": hash_ or banc.hash(),
                          "last_push": depuis or datetime_now_iso(),
                          "etat": "creation-incertaine"}}

    def _issue_portant(self, banc, numero=905):
        """La liste que GitHub rendrait : d'autres issues du compte, et LA bonne.

        Les autres portent un numero PLUS PETIT et un autre hash. Sans elles, prendre la
        premiere de la liste donnerait le meme resultat que l'apparier par son hash, et le
        cas ne mesurerait pas l'appariement (mutation mesuree)."""
        return [{"number": numero - 2, "html_url": "u/%d" % (numero - 2),
                 "body": "une autre entree\n_Hash : %s_" % ("c" * 40)},
                {"number": numero, "html_url": "u/%d" % numero,
                 "body": "...\n_Hash : %s_" % banc.hash()},
                {"number": numero + 1, "html_url": "u/%d" % (numero + 1),
                 "body": "encore une autre\n_Hash : %s_" % ("d" * 40)}]

    def test_un_delai_depasse_a_la_creation_suit_l_entree(self):
        """TOMBE sur l'etat d'avant (le delai faisait planter le passage)."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, action="timeout")
            code, sortie = banc.run()
            self.assertEqual(code, 0)
            self.assertEqual(sortie["pushed"], [])
            self.assertEqual(sortie["errors"][0]["action"], "creation-incertaine")
            self.assertIn("jamais recreee", sortie["errors"][0]["error"])
            self.assertEqual(banc.tracking["R-050"]["etat"], "creation-incertaine")

    def test_l_issue_retrouvee_par_son_hash_est_suivie_sans_recreer(self):
        """TOMBE sur l'etat d'avant."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None)
            banc.liste = self._issue_portant(banc)
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._incertaine(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run()
            self.assertNotIn("create", [a[0] for a in banc.appels], banc.appels)
            self.assertEqual(sortie["creations_retrouvees"][0]["issue"], 905)
            self.assertEqual(banc.tracking["R-050"]["issue"], 905)
            # Ses labels n'ont jamais ete relus : elle passe par le rattrapage.
            self.assertEqual(banc.appels, [("relabel", "R-050", 905)])

    def test_absente_et_ancienne_elle_est_creee_une_fois(self):
        """TOMBE sur l'etat d'avant."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=list(LABELS_DEDUITS), liste=[])
            (banc.d / ".retex-pushed.json").write_text(
                json.dumps(self._incertaine(banc, depuis="2026-01-01T00:00:00")),
                encoding="utf-8")
            banc.run()
            self.assertEqual(banc.appels, [("create", "R-050", None)])
            self.assertEqual(banc.tracking["R-050"]["issue"], 901)

    def test_absente_mais_recente_elle_n_est_pas_recreee(self):
        """TOMBE sur l'etat d'avant. Un `gh` interrompu peut encore achever sa creation : tant
        qu'elle est recente, une absence n'est pas une preuve."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, liste=[])
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._incertaine(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [])
            self.assertEqual(sortie["errors"][0]["action"], "creation-incertaine")
            self.assertEqual(banc.tracking["R-050"]["etat"], "creation-incertaine")

    def test_une_verification_impossible_ne_recree_jamais(self):
        """TOMBE sur l'etat d'avant."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, liste=None)
            (banc.d / ".retex-pushed.json").write_text(
                json.dumps(self._incertaine(banc, depuis="2026-01-01T00:00:00")),
                encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [])
            self.assertIn("verification impossible", sortie["errors"][0]["error"])

    def test_une_entree_incertaine_modifiee_n_est_ni_creee_ni_commentee(self):
        """TOMBE sur l'etat d'avant. L'entree a change depuis : sans cette garde, le push la
        traiterait en mise a jour d'une fiche SANS numero, c'est-a-dire en creation."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, liste=None)
            (banc.d / ".retex-pushed.json").write_text(
                json.dumps(self._incertaine(banc, hash_="0" * 40)), encoding="utf-8")
            _, sortie = banc.run()
            self.assertEqual(banc.appels, [])
            self.assertIn({"id": "R-050", "reason": "creation-incertaine"}, sortie["skipped"])

    def test_le_dry_run_ne_cherche_rien(self):
        """TOMBE sur l'etat d'avant. `--dry-run` n'appelle pas `gh`."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancPushLot(Path(d) / "ws", poses=None, liste=[])
            (banc.d / ".retex-pushed.json").write_text(json.dumps(self._incertaine(banc)),
                                                        encoding="utf-8")
            _, sortie = banc.run("--dry-run")
            self.assertEqual((banc.appels, banc.lectures_de_la_liste), ([], 0))
            self.assertIn("dry-run", sortie["errors"][0]["error"])


def datetime_now_iso():
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


class TestPreCheckDesDroits(unittest.TestCase):
    """Le droit se lit AVANT le premier push, la ou le depot cible est choisi. Le
    decouvrir apres neuf issues coute plus cher que de le lire une fois."""

    def _init(self, dossier, niveau, detail=None):
        m = _charge("init_config")
        m.lire_permission = lambda repo: (niveau, detail)
        d = Path(dossier)
        d.mkdir(parents=True, exist_ok=True)
        (d / "RETEX-skills.md").write_text(
            "# RETEX\n\n## Journal\n\n" + ENTREE_MD.format(eid="R-001"), encoding="utf-8")
        return _lancer(m, ["init_config", "--retex-file", str(d / "RETEX-skills.md"),
                           "--repo", "org/depot"])

    def test_un_compte_en_lecture_est_annonce(self):
        """TOMBE sur HEAD : `viewerPermission` n'apparaissait nulle part dans le skill."""
        with tempfile.TemporaryDirectory() as d:
            code, sortie, err = self._init(Path(d) / "ws", "READ")
            self.assertEqual(code, 0)
            self.assertEqual(sortie["viewer_permission"], "READ")
            self.assertIs(sortie["labels_applicables"], False)
            self.assertIn("Triage", sortie["avertissement"])
            self.assertIn("NE SERONT PAS APPLIQUES", sortie["avertissement"])
            self.assertIn("Triage", err, "l'avertissement doit aussi etre visible a l'ecran")

    def test_le_message_n_affirme_pas_ce_qui_n_est_pas_verifie(self):
        """TOMBE sur l'etat d'avant : « l'acces `Write` n'est pas necessaire », affirme a
        l'ecran, alors que la page du skill ecrit que la suffisance de `Triage` n'a pas
        ete verifiee. Le message doit porter la meme reserve."""
        with tempfile.TemporaryDirectory() as d:
            _, sortie, _ = self._init(Path(d) / "ws", "READ")
            self.assertNotIn("n'est pas necessaire", sortie["avertissement"])
            self.assertIn("non verifi", sortie["avertissement"])

    def test_un_droit_suffisant_ne_declenche_rien(self):
        """TOMBE sur HEAD (les clefs manquent). Garde-fou contre un avertissement
        permanent, qu'on finirait par ne plus lire."""
        with tempfile.TemporaryDirectory() as d:
            for niveau in ("TRIAGE", "WRITE", "MAINTAIN", "ADMIN"):
                _, sortie, err = self._init(Path(d) / niveau, niveau)
                self.assertIs(sortie["labels_applicables"], True, niveau)
                self.assertIsNone(sortie["avertissement"], niveau)
                # stderr porte la ligne INFO de l'initialisation (comment envoyer l'entree
                # qu'on vient d'ecrire) ; aucun avertissement.
                self.assertNotIn("WARN", err, niveau)

    def test_un_droit_non_lu_n_est_pas_un_droit_insuffisant(self):
        """TOMBE sur HEAD. Trois etats, pas deux : quand la lecture n'aboutit pas, on ne
        sait pas, et on le dit. Annoncer un defaut non constate serait le meme geste que
        celui qu'on repare."""
        with tempfile.TemporaryDirectory() as d:
            _, sortie, _ = self._init(Path(d) / "inconnu", None)
            self.assertIsNone(sortie["viewer_permission"])
            self.assertIsNone(sortie["labels_applicables"],
                              "non verifie ne doit pas devenir insuffisant")
            self.assertIn("NON VERIFIE", sortie["avertissement"])

    def test_la_raison_d_une_lecture_ratee_est_rendue(self):
        """TOMBE sur l'etat d'avant : un depot mal orthographie (`gh` : « Could not resolve
        to a Repository ») donnait le meme message qu'un reseau coupe, et la reponse de
        `gh` etait jetee -- alors que tous les pushes suivants allaient echouer."""
        with tempfile.TemporaryDirectory() as d:
            raison = "GraphQL: Could not resolve to a Repository with the name 'org/depto'."
            _, sortie, _ = self._init(Path(d) / "faute", None, detail=raison)
            # Les trois ensemble : la raison seule pouvait sortir par hasard, recopiee dans
            # un message « niveau inconnu » qui interpretait mal ce qu'il recevait.
            self.assertIsNone(sortie["viewer_permission"])
            self.assertIn("NON VERIFIE", sortie["avertissement"])
            self.assertIn("Could not resolve to a Repository", sortie["avertissement"])

    def test_un_niveau_inattendu_n_est_pas_interprete(self):
        """TOMBE sur HEAD. GitHub peut rendre un libelle que ce script ne connait pas :
        le ranger d'office du mauvais cote serait une affirmation sans mesure."""
        with tempfile.TemporaryDirectory() as d:
            _, sortie, _ = self._init(Path(d) / "exotique", "SOMETHING_NEW")
            self.assertEqual(sortie["viewer_permission"], "SOMETHING_NEW")
            self.assertIsNone(sortie["labels_applicables"])
            self.assertIn("non interprete", sortie["avertissement"])

    def test_la_lecture_des_droits_n_ecrit_rien_sur_github(self):
        """TOMBE sur HEAD (la fonction est neuve). La commande construite est inspectee,
        jamais lancee : ce cas est aussi la preuve qu'aucune ecriture n'est emise."""
        m = _charge("init_config")
        vus = []

        class _R:
            returncode, stdout, stderr = 0, "READ\n", ""

        def _faux_run(cmd, **kw):
            vus.append(list(cmd))
            return _R()

        with mock.patch.object(m.subprocess, "run", _faux_run):
            self.assertEqual(m.lire_permission("org/depot"), ("READ", None))
        self.assertEqual(len(vus), 1, "une seule commande attendue")
        self.assertEqual(vus[0][:3], ["gh", "repo", "view"])
        interdits = ("create", "edit", "comment", "delete", "close", "reopen",
                     "label", "--method", "-X", "-f", "--field")
        for jeton in vus[0]:
            self.assertNotIn(jeton.lower(), interdits,
                             f"jeton d'ecriture dans une commande de lecture : {vus[0]}")

    def test_la_vraie_lecture_distingue_ses_echecs(self):
        """TOMBE sur l'etat d'avant : les chemins d'echec de la vraie fonction n'etaient
        exerces par aucun cas (les autres la remplacent) -- une mutation qui annoncait
        `READ` sans mesure survivait."""
        m = _charge("init_config")

        class _R:
            def __init__(self, rc, out="", err=""):
                self.returncode, self.stdout, self.stderr = rc, out, err

        with mock.patch.object(m.subprocess, "run",
                               return_value=_R(1, err="Could not resolve to a Repository")):
            niveau, detail = m.lire_permission("org/depto")
            self.assertIsNone(niveau)
            self.assertIn("Could not resolve", detail)
        with mock.patch.object(m.subprocess, "run", side_effect=FileNotFoundError):
            niveau, detail = m.lire_permission("org/depot")
            self.assertIsNone(niveau)
            self.assertIn("gh", detail)
        with mock.patch.object(m.subprocess, "run", return_value=_R(0, out="\n")):
            self.assertEqual(m.lire_permission("org/depot")[0], None, "sortie vide -> non lu")

    def test_le_niveau_lu_est_normalise_dans_les_deux_scripts(self):
        """`gh` rend le niveau en majuscules ; un `read` ou ` triage ` ne doit pas devenir un
        niveau « inconnu » (donc un droit non interprete) ni echapper a `NIVEAUX_SANS_LABEL`."""
        class _S:
            def __init__(self, out):
                self.returncode, self.stdout, self.stderr = 0, out, ""

        for nom in ("init_config", "push_new_entries"):
            m = _charge(nom)
            for brut, attendu in (("read\n", "READ"), (" triage \n", "TRIAGE"), ("None\n", "NONE")):
                with mock.patch.object(m.subprocess, "run", return_value=_S(brut)):
                    lu = m.lire_permission("org/depot")
                lu = lu[0] if isinstance(lu, tuple) else lu
                self.assertEqual(lu, attendu, (nom, brut))


class TestCasseDesLabels(unittest.TestCase):
    """GitHub rend le nom CANONIQUE d'un label, dont la casse peut differer de celle du mapping
    du partenaire : `Bug-Skill` demande et `bug-skill` pose n'est pas un ecart. Sans cela, l'issue
    etait declaree `pending-labels` a tort, et le rattrapage relisait sans jamais converger.
    Un label MANQUANT le reste, quelle que soit sa casse. Les deux scripts portent chacun leur
    comparaison : elles doivent dire la meme chose."""

    def test_la_casse_n_est_pas_un_ecart_dans_les_deux_scripts(self):
        for nom, attr in (("push_entry", "labels_manquants"), ("push_new_entries", "_manquants")):
            f = getattr(_charge(nom), attr)
            self.assertEqual(f(["Bug-Skill", "retex"], ["bug-skill", "retex"]), [], nom)
            self.assertEqual(f(["bug-skill", "retex"], ["Retex"]), ["bug-skill"], nom)
            self.assertEqual(f(["Bug-Skill"], []), ["Bug-Skill"], nom)
            self.assertIsNone(f(["retex"], None), nom + " : non mesure n'est pas un ecart")


class TestRetraitDuCasVecu(unittest.TestCase):

    def test_le_message_rapporte_par_un_partenaire_n_est_pas_cite(self):
        """TOMBE sur l'etat d'avant : la docstring de `ajouter_labels` citait le refus de `gh` tel qu'un
        partenaire l'avait obtenu (« mesure partenaire »), jamais reproduit ici. Le code rend le refus tel
        quel, quel qu'il soit : le texte d'un cas vecu n'a rien a y faire."""
        source = (SCRIPTS_DIR / "push_entry.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"mesure\s+partenaire|AddLabelsToLabelable")


class TestLeBancNeLaissePartirAucunGh(unittest.TestCase):

    def test_une_commande_gh_non_simulee_leve_une_erreur(self):
        """TOMBE sur l'etat soumis : le banc ne protegeait que par la liste des fonctions qu'il remplace
        -- une fonction `gh` neuve, oubliee ici, serait partie avec le compte du poste. Une sonde prend la
        place de `main()` dans le module que le banc a prepare : pendant l'appel, le garde-fou est dans
        l'environnement, et un `gh` lance par `subprocess.run` comme par `Popen` leve. La sonde ne lance
        jamais le vrai `gh` : elle vise un chemin INEXISTANT nomme `gh` ; sans garde, `subprocess` leve
        `FileNotFoundError` (« non refuse ») et le cas tombe sans qu'aucun binaire soit execute."""
        vu = {}
        vrai_charge = _charge
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        gh = str(Path(tmp.name) / "gh")
        self.assertFalse(os.path.exists(gh) or os.path.exists(gh + ".exe"))

        def _charge_sonde(nom):
            m = vrai_charge(nom)

            def _sonde():
                vu["env"] = tuple(os.environ.get(k) for k in sorted(GARDE_FOU))
                for quoi, lancer in (("run", lambda: m.subprocess.run([gh, "--version"], capture_output=True,
                                                                       timeout=10)),
                                     ("Popen", lambda: m.subprocess.Popen([gh, "--version"],
                                                                          stdout=subprocess.DEVNULL,
                                                                          stderr=subprocess.DEVNULL).wait(10))):
                    try:
                        lancer()
                        vu[quoi] = "lance"
                    except RuntimeError:
                        vu[quoi] = "refuse"
                    except (OSError, subprocess.SubprocessError):
                        vu[quoi] = "non refuse (binaire introuvable)"
                print("{}")
                return 0

            m.main = _sonde
            return m

        with mock.patch.dict(globals(), {"_charge": _charge_sonde}):
            _BancPushEntry(Path(tmp.name) / "s", poses=None).lancer()
        self.assertEqual((vu.get("run"), vu.get("Popen")), ("refuse", "refuse"),
                         "un gh non simule n'est pas refuse par le banc")
        self.assertEqual(vu.get("env"), tuple(GARDE_FOU[k] for k in sorted(GARDE_FOU)))


if __name__ == "__main__":
    # Meme garde que la suite soeur : une console Windows en cp1252 leve
    # UnicodeEncodeError des qu'une sortie porte un caractere hors de sa page de codes.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
