"""L'etude d'impact (section 4) et la section 5 du rapport : ce que le LLM redige, d'apres la page
`reference/report-sections.md`.

Ce que ces cas gardent :
  * #634 -- une cle de reservation deplacee par une VARIANTE de la fonction : les sites oublies restaient
    sur l'ancienne cle, sans erreur. La page renvoyait « tous les callers de 4.1 », une recherche bornee.
  * decision -- projet client : changer la signature (le compilateur designe chaque
    appel) ; fonction publique d'un add-on multi-clients : variante et retrait programme.
  * #750 -- une fonction de comparaison de liste etendue d'un champ : elle n'a pas d'appelant ecrit
    (atteinte par son nom), et un `ListSeek` qui ne renseigne pas le champ ne trouve plus rien.
  * #644 -- une demande qui fixe la valeur d'un champ : la liste des sites qui le testent, renvoyee a la
    methode de `analyzing-diva-request`.
  * #635, et decision -- le meme controle porte en plusieurs points (creation ET modification) : liste
    d'office, avec la colonne que teste chaque `Case`.
  * #901, et decision -- un mecanisme deja programme en N exemplaires : les deux voies avec leur cout.
  * ces listes n'arrivent dans le livrable que si le type 3 est retenu : la consigne est liee au code
    qui le selectionne (`content_types.score_type_3_etude_impact`).
  * defauts anciens -- une source « interne » en section 3 ; « UC » dans le code du rapport.

Lancer (depuis building-preaction-report/scripts) :
    py -B -m unittest tests.test_sections_impact -v
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = SCRIPTS_DIR.parent
PAGE = SKILL_DIR / "reference" / "report-sections.md"
WORKFLOW_ADR = SKILL_DIR.parent / "analyzing-diva-request" / "reference" / "workflow.md"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS_DIR))

import content_types  # noqa: E402


def _plat(texte: str) -> str:
    """Sans emphase ni accents graves, sur une seule ligne."""
    return " ".join(re.sub(r"[*`]", "", texte).split())


def _entre(texte: str, debut: str, fin: str) -> str:
    """Le texte de la ligne qui commence par `debut` jusqu'a la ligne qui commence par `fin` (exclue)."""
    lignes = texte.splitlines()
    i = next((k for k, l in enumerate(lignes) if l.startswith(debut)), None)
    if i is None:
        return ""
    j = next((k for k in range(i + 1, len(lignes)) if lignes[k].startswith(fin)), len(lignes))
    return "\n".join(lignes[i:j])


class SectionsImpact(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.page = PAGE.read_text(encoding="utf-8")
        cls.s42 = _plat(_entre(cls.page, "### 4.2 ", "### 4.3 "))
        cls.s44 = _plat(_entre(cls.page, "### 4.4 ", "## Section 5"))
        cls.s5 = _plat(_entre(cls.page, "## Section 5", "## Section 6"))
        cls.s3 = _plat(_entre(cls.page, "## Section 3", "## Section 4"))

    def test_634_cle_partagee_et_conditions_du_compilateur(self):
        """#634 : la cle partagee deplacee, et les trois conditions sous lesquelles le compilateur designe les appels."""
        for attendu in ("Cle partagee deplacee", "4.1 n'en est pas la liste", "une recherche bornee",
                        "pas de valeur d'initialisation", "appels par le nom", "echappent au compilateur",
                        "le compilateur ne signale que ce qu'il recompile",
                        "deux cles pour la meme chose", "(#634)"):
            self.assertIn(attendu, self.s42)
        self.assertNotIn("tous les callers de 4.1", self.page)

    def test_decision_projet_client_ou_add_on(self):
        """Regle : projet client -> changer la signature ; add-on -> variante et retrait programme."""
        for attendu in ("Dans le code d'un projet client, changer la signature : cela permet de corriger tous les "
                        "appelants, le compilateur designant chaque appel a migrer",
                        "Pour une fonction publique d'un add-on, appelee par le code de plusieurs clients, une "
                        "variante, et le retrait programme de l'ancienne"):
            self.assertIn(attendu, self.s42)

    def test_750_cle_d_identite_etendue(self):
        """#750 : la fonction de comparaison est atteinte par son nom ; ListSeek sans le champ ne trouve rien."""
        for attendu in ("Cle d'identite etendue", 'GetAdressFunction(" ", "<Nom>", adr)', "ListMode(<liste>, 1, adr)",
                        "ListSeek(<liste>", "ListSearch(<liste>", "recherche infructueuse", "(#750)"):
            self.assertIn(attendu, self.s42)

    def test_644_valeur_fixee_et_renvoi(self):
        """#644 : la valeur fixee renvoie a la methode, et la section citee existe dans la page de l'orchestrateur."""
        self.assertIn("Valeur d'un champ fixee", self.s42)
        self.assertIn("toujours vrai / toujours faux / inchange", self.s42)
        self.assertIn("analyzing-diva-request, page reference/workflow.md, « Recenser avant de modifier »", self.s42)
        if not WORKFLOW_ADR.is_file():
            self.skipTest("skill analyzing-diva-request absent : renvoi non verifiable")
        self.assertRegex(WORKFLOW_ADR.read_text(encoding="utf-8"), r"(?m)^### Recenser avant de modifier\s*$")

    def test_listes_dans_le_livrable_type_3(self):
        """Les listes 4.2 / 4.4 n'arrivent au livrable que par le type 3 : consigne de le forcer, liee au code."""
        for attendu in ("impact_caller", "score_type_3_etude_impact", "Forcer alors l'inclusion du type 3 au CP5a",
                        "Meme regle pour la section 4.4"):
            self.assertIn(attendu, _plat(self.page))
        # La consigne ne vaut que tant que le code ecarte le type 3 sans appelant ni trouvaille : si ce test
        # tombe, le code a change -- la consigne est a revoir.
        ctx = content_types.ReportContext(request_type="feature", confirmed_x13=1, new_findings=0, disappeared_x13=0)
        type3 = next(t for t in content_types.CATALOG if t.id == 3)
        self.assertLess(content_types.score_type_3_etude_impact(ctx), type3.threshold)

    def test_635_meme_controle_creation_et_modification(self):
        """#635 : section 4.4, creation ET modification, et la colonne que teste chaque Case."""
        self.assertTrue(self.s44.startswith("### 4.4 Autres points qui portent le meme controle"), self.s44[:80])
        for attendu in ("au minimum la creation ET la modification", "quel Case du RecordSql, donc quelle colonne",
                        "(#635)"):
            self.assertIn(attendu, self.s44)

    def test_decision_liste_d_office(self):
        """Regle : le rapport liste d'office tous les points qui portent le controle."""
        self.assertIn("le LLM liste d'office tous les points qui le portent", self.s44)

    def test_901_mecanisme_deja_en_place(self):
        """#901 : chacun des N exemplaires, et ce qu'il couvre critere par critere."""
        for attendu in ("### Mecanisme deja en place", "chacun de ses N exemplaires (fichier, signature, point d'appel)",
                        "critere d'acceptation par critere : couvert / a completer / non couvert",
                        "l'impact estime compte les N exemplaires"):
            self.assertIn(attendu, self.s5)

    def test_decision_deux_voies_avec_leur_cout(self):
        """Regle : presenter les deux voies avec leur cout."""
        self.assertIn("les deux voies avec leur cout, sans en recommander une : completer chaque exemplaire, ou les "
                      "faire appeler une fonction commune", self.s5)

    def test_borne_des_propositions(self):
        """La borne de 3 compte les actions, pas les sites."""
        self.assertIn("la borne compte les actions, pas les sites : une proposition liste tous ses sites", self.s5)

    def test_defauts_anciens_section_3_et_uc(self):
        """Defauts anciens : la section 3 ne renvoie plus a une reference « interne » ; « UC » quitte build_report.py."""
        self.assertNotIn("interne", self.s3)
        self.assertIn("Ajouter des fonctions du langage DIVA pertinentes a la demande (skill coding-diva-advanced)", self.s3)
        code = (SCRIPTS_DIR / "build_report.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\bUC\b", code), "« UC » encore present dans build_report.py")


if __name__ == "__main__":
    unittest.main()
