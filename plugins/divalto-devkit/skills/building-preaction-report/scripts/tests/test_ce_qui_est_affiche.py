"""Ce que le rapport affiche ne dit que ce qui est mesure.

Ce que ces cas refusent de laisser revenir :
  * #901 -- pour une feature, la proposition « Endroit ou agir » disait « reutiliser le pattern
    de X comme reference » et « Pattern confirme dans le code du workspace » : un code trouve par
    la recherche etait presente comme un modele a decliner. La recherche mesure qu'il est present,
    pas ce qu'il est pour la demande : le comportement demande deja programme, un code voisin, ou
    un code sans rapport.
  * le claim de la proposition passait par `capitalize()`, qui met tout le reste en minuscules :
    le symbole cite sortait sous un nom qui n'existe pas (`actionerp_contremarque_...`).
  * la table Ce4 citait `Achat-Vente/source/Dav/dav_sd.dhsq` : le pack des sources livre est a
    plat (mesure sur X.13 p223a : `dav_sd.dhsq` a la racine, ligne 453 = `CASE ENT.Ce4 ...`).
  * la commande de la page ecrivait dans `--output-dir output`, relatif au repertoire courant :
    lancee depuis le repertoire des skills du plugin, la sortie atterrissait dans le plugin.
  * la commande de la page omettait `--erp-root`, obligatoire ; et la page annoncait 19 tests en
    2 classes quand la suite des fragments en portait 53 en 7.
"""

from __future__ import annotations

import ast
import re
import shlex
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import build_facts  # noqa: E402
import build_report  # noqa: E402

SYMBOLE = "ActionERP_Contremarque_Client_SupprLienCtm"
CONFIRMED = [{
    "file_path": "C:/ws/std/gttmaction.dhsp",
    "line_range": [540, 560],
    "targeted_symbol": SYMBOLE,
    "context_sample": {
        "snippet": "Public Procedure %s(FULLPINO, enrno, entDejaCharge)" % SYMBOLE,
        "enclosing_block": {"name": SYMBOLE, "decl_line": 540},
    },
}]


def _proposition(request_type: str) -> tuple[dict, str]:
    req = {"type": request_type, "keywords_techniques": ["Contremarque"], "keywords_metier": []}
    seeds = {"type_4": build_report._seed_type_4({"confirmed": CONFIRMED}, req)}
    claims = build_facts._seeds_to_claims_t4(seeds, [0])
    return seeds["type_4"]["propositions"][0], claims[0].claim


class TestPropositionFeature(unittest.TestCase):

    def test_le_code_trouve_n_est_pas_presente_comme_un_modele(self):
        prop, claim = _proposition("feature")
        texte = " ".join((prop["action_kind"], prop["hypothese"], prop["next_uc"], claim)).lower()
        for interdit in ("confirme", "comme reference", "reutiliser le pattern", "ce pattern", "decliner"):
            self.assertNotIn(interdit, texte, "le code trouve est presente comme un modele : %r" % interdit)

    def test_dit_ce_qui_est_mesure_et_ce_qui_reste_a_lire(self):
        prop, _ = _proposition("feature")
        h = prop["hypothese"]
        self.assertIn("`%s` est present dans le code du workspace" % SYMBOLE, h)
        self.assertIn("pas qu'il soit un modele a reproduire", h)
        self.assertIn("le comportement demande, deja programme", h)
        self.assertTrue(prop["action_kind"].startswith("lire `%s`" % SYMBOLE), prop["action_kind"])

    def test_le_texte_passe_le_validateur_du_livrable(self):
        """Rendu dans le livrable : aucun motif que `render_livrable.py` refuse."""
        _, claim = _proposition("feature")
        for motif in (r"\ba\s+completer\b", r"\bTODO\b", r"\[a\s+(?:definir|preciser|completer)\]"):
            self.assertIsNone(re.search(motif, claim, re.IGNORECASE), motif)


class TestCasseDuSymbole(unittest.TestCase):

    def test_le_claim_garde_la_casse_du_symbole(self):
        for request_type in ("feature", "ticket"):
            _, claim = _proposition(request_type)
            debut = claim.split(".", 1)[0]
            self.assertIn("`%s`" % SYMBOLE, debut, "%s : %r" % (request_type, debut))
            self.assertTrue(debut[:1].isupper(), debut)


class TestCheminTableCe4(unittest.TestCase):

    def test_la_table_ce4_cite_le_fichier_par_son_nom(self):
        canon = build_report._KNOWN_LITERAL_TABLES["Ce4"]["canonical_source_code"]
        chemin, _, ligne = canon.partition(":")
        self.assertEqual(chemin, "dav_sd.dhsq", "chemin d'une arborescence que le pack livre n'a pas : %r" % canon)
        self.assertEqual(ligne, "453")


class TestClaimTableCe4(unittest.TestCase):

    def test_le_claim_rend_les_codes_et_leurs_libelles(self):
        """`build_facts` lisait `valeur` / `libelle` sur une table qui porte `code` / `label` :
        le claim rendu dans le livrable disait « Table : ?=?, ?=?, ... »."""
        seeds = {"type_7": build_report._seed_type_7(("Ce4",))}
        claims = build_facts._seeds_to_claims_t7(seeds, "", [0])
        self.assertTrue(claims, "aucun claim pour la table Ce4")
        texte = claims[0].claim
        self.assertNotIn("?=?", texte)
        for ligne in build_report.CE4_TABLE:
            self.assertIn("%s=%s" % (ligne["code"], ligne["label"]), texte)


class TestPisteElargir(unittest.TestCase):

    def test_la_commande_proposee_lit_le_dossier_du_workspace_et_couvre_le_pack(self):
        """La piste « Elargir la recherche » est recopiee dans un claim du livrable : elle lisait
        `output/...` (relatif) avec `--max-files 50`, soit 50 des 8 075 sources du pack plat."""
        hints = build_report._seed_type_5({"type": "ticket"}, {"confirmed": [], "new_findings": []})["hints"]
        cmd = next(h["command"] for h in hints if h["intent"].startswith("Elargir la recherche"))
        self.assertIsNone(re.search(r"(?<![\w{}/\\.\-])output/", cmd), cmd)
        self.assertIn('"{REPERTOIRE_SORTIE}/candidates_x12.json"', cmd)
        self.assertIn('"{REPERTOIRE_SORTIE}/request.json"', cmd)
        n = int(re.search(r"--max-files\s+(\d+)", cmd).group(1))
        self.assertGreaterEqual(n, 8075, "--max-files %d ne couvre pas les 8 075 sources du pack" % n)


class TestSortieDeLaCommande(unittest.TestCase):

    def test_la_commande_de_la_page_n_ecrit_pas_dans_un_output_relatif(self):
        page = (SCRIPTS_DIR.parent / "SKILL.md").read_text(encoding="utf-8")
        blocs = re.findall(r"```[^\n]*\n(.*?)```", page, re.S)
        valeurs = [m.group(1) for b in blocs for m in re.finditer(r"--output-dir\s+(\S+)", b)]
        self.assertTrue(valeurs, "aucune commande avec --output-dir dans SKILL.md")
        self.assertEqual({v.strip('"') for v in valeurs}, {"{REPERTOIRE_SORTIE}"}, valeurs)
        relatifs = [l for b in blocs for l in b.split("\n")
                    if re.search(r"(?<![\w{}/\\.\-])output(?=/|[\"'\s]|$)", l)]
        self.assertEqual(relatifs, [], relatifs)


def _commandes_de_la_page() -> list[list[str]]:
    page = (SCRIPTS_DIR.parent / "SKILL.md").read_text(encoding="utf-8")
    res = []
    for bloc in re.findall(r"```[^\n]*\n(.*?)```", page, re.S):
        bloc = re.sub(r"\\\s*\n\s*", " ", bloc)
        res += [shlex.split(l.strip()) for l in bloc.splitlines() if l.strip().startswith("py ")]
    return res


def _argparse_de(script: Path) -> tuple[set, set]:
    """(options declarees, options obligatoires), lues dans le source du script."""
    declarees, obligatoires = set(), set()
    for n in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "add_argument":
            noms = {a.value for a in n.args
                    if isinstance(a, ast.Constant) and str(a.value).startswith("--")}
            declarees |= noms
            if any(k.arg == "required" and getattr(k.value, "value", False) is True
                   for k in n.keywords):
                obligatoires |= noms
    return declarees, obligatoires


class TestOptionsDesCommandes(unittest.TestCase):

    def test_chaque_commande_de_la_page_porte_les_options_obligatoires_de_son_script(self):
        """La commande « Utilisation rapide » omettait `--erp-root`, obligatoire : elle echouait."""
        cmds = [c for c in _commandes_de_la_page() if c[1].startswith("building-preaction-report/")]
        self.assertGreaterEqual(len(cmds), 2, cmds)
        for cmd in cmds:
            script = SCRIPTS_DIR.parent.parent / cmd[1]
            self.assertTrue(script.is_file(), cmd[1])
            declarees, obligatoires = _argparse_de(script)
            utilisees = {t for t in cmd[2:] if t.startswith("--")}
            self.assertEqual(sorted(utilisees - declarees), [], cmd[1])
            self.assertEqual(sorted(obligatoires - utilisees), [], cmd[1])


class TestComptesDeLaPage(unittest.TestCase):

    def test_les_tests_annonces_sont_ceux_de_la_suite(self):
        """La page annoncait 19 tests en 2 classes ; la suite en portait 53 en 7."""
        page = (SCRIPTS_DIR.parent / "SKILL.md").read_text(encoding="utf-8")
        arbre = ast.parse((SCRIPTS_DIR / "tests" / "test_fragments.py").read_text(encoding="utf-8"))
        reels = {c.name: sum(1 for f in c.body if isinstance(f, ast.FunctionDef)
                             and f.name.startswith("test_"))
                 for c in arbre.body if isinstance(c, ast.ClassDef)}
        reels = {k: v for k, v in reels.items() if v}
        annonces = {m.group(1): int(m.group(2))
                    for m in re.finditer(r"^- `(Test\w+)` \((\d+) tests?\)", page, re.M)}
        self.assertEqual(annonces, reels)
        total = re.search(r"`tests\.test_fragments` \((\d+) tests, (\d+) classes\)", page)
        self.assertIsNotNone(total, "compte global absent de la page")
        self.assertEqual((int(total.group(1)), int(total.group(2))),
                         (sum(reels.values()), len(reels)))
        fichiers = re.search(r"lance les (\d+) fichiers `tests/test_\*\.py`", page)
        self.assertIsNotNone(fichiers, "nombre de fichiers de test absent de la page")
        self.assertEqual(int(fichiers.group(1)),
                         len(list((SCRIPTS_DIR / "tests").glob("test_*.py"))))


if __name__ == "__main__":
    unittest.main()
