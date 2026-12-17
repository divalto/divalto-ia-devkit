"""Le fond dit sur quelle version et dans quel code chaque piste a ete lue.

Ce que ces cas refusent de laisser revenir :
  * #961 -- `build_facts.py` ecrivait « Exemple X.13 » en dur : le fond d'un projet X.7
    annoncait X.13. La version lue (`scope.version_verifiee`) n'arrivait pas au livrable.
  * #899 -- une demande qui porte sur le specifique du workspace ne trouve rien dans le graphe
    (il ne decrit que le standard) ; la phase 4 refusait alors en code 3 (« bug de Cypher »)
    et la route s'arretait. Et une fonction vue dans une decouverte etait marquee confirmee.
  * regle -- chaque piste dit d'ou elle vient (standard ou specifique).
  * #661 -- une panne partielle du graphe etait lue « Neo4j disponible, bug de Cypher » ; et en
    mode direct une feature etait bloquee faute de fonctions, que le graphe absent ne pouvait rendre.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
BUILD_FACTS = SCRIPTS_DIR / "build_facts.py"


def _fixture(name: str) -> dict:
    with open(FIXTURES_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _build(request: dict, candidates: dict, evidence: dict,
           racines: tuple = ("erp",), dictionnaire_dans: str | None = None,
           fichiers: dict | None = None) -> tuple[int, dict | None, str]:
    """`racines` : lignes STANDARD (sous le dossier temporaire), passees en `--erp-root` repete ;
    `dictionnaire_dans` : celle qui porte `gtfdd.dhsd` ; `fichiers` : {racine: [noms]} a creer."""
    with tempfile.TemporaryDirectory(prefix="bpr_perim_") as tmp:
        chemins = {}
        for nom, doc in (("request", request), ("candidates", candidates), ("evidence", evidence)):
            p = Path(tmp) / f"{nom}.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            chemins[nom] = str(p)
        a_creer = dict(fichiers or {})
        if dictionnaire_dans:
            a_creer.setdefault(dictionnaire_dans, []).append("gtfdd.dhsd")
        for dossier, noms in a_creer.items():
            (Path(tmp) / dossier).mkdir(parents=True, exist_ok=True)
            for nom in noms:
                (Path(tmp) / dossier / nom).write_bytes(b"; fichier\r\n")
        options = []
        for r in racines:
            options += ["--erp-root", str(Path(tmp) / r)]
        r = subprocess.run(
            [sys.executable, "-B", str(BUILD_FACTS), "--request", chemins["request"],
             "--candidates", chemins["candidates"], "--evidence", chemins["evidence"],
             "--output-dir", tmp, "--slug", "t", "--date", "20261012"] + options,
            capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        facts = None
        p = Path(tmp) / "preaction-t-20261012.facts.json"
        if p.exists():
            facts = json.loads(p.read_text(encoding="utf-8"))
        return r.returncode, facts, r.stderr.decode("utf-8", "replace")


class TestVersionTransportee(unittest.TestCase):
    """#961 : la version du standard lu arrive dans le fond, jamais « X.13 » en dur."""

    def test_projet_x7_aucune_claim_x13(self):
        ev = _fixture("pipeline-ticket.evidence.json")
        ev["scope"] = {"version_verifiee": "X.7"}
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"),
                                _fixture("pipeline-ticket.candidates.json"), ev)
        self.assertEqual(rc, 0, err)
        textes = [c["claim"] for c in facts["claims"]]
        self.assertFalse([t for t in textes if "X.13" in t], "claims annoncant X.13 : %r" % textes)
        self.assertTrue([t for t in textes if "standard X.7" in t], "aucune claim ne dit X.7 : %r" % textes)
        self.assertEqual(facts["coverage"].get("version_verifiee"), "X.7")

    def test_version_non_dite_rien_affirme(self):
        ev = _fixture("pipeline-ticket.evidence.json")
        ev["scope"] = {}
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"),
                                _fixture("pipeline-ticket.candidates.json"), ev)
        self.assertEqual(rc, 0, err)
        self.assertFalse([c for c in facts["claims"] if "X.1" in c["claim"]])
        self.assertNotIn("version_verifiee", facts["coverage"])


class TestPerimetreSpecifique(unittest.TestCase):
    """#899 : une demande sur le specifique passe la phase 4 ; chaque piste dit son origine."""

    def _evidence_specifique(self, origine="specifique"):
        trouvaille = {"file_path": "C:/ws/specifs/clienta/sources/zzcalc_spe.dhsp",
                      "line_range": [12, 20], "pattern": "ZzRemise", "status": "NOUVEAU",
                      "context_sample": {"snippet": "x = ZzRemise",
                                         "enclosing_block": {"name": "Calcul_Remise", "decl_line": 12}}}
        if origine:
            trouvaille["origine"] = origine
        return {"confirmed": [], "new_findings": [trouvaille], "impact": {"callers": []},
                "scope": {"version_verifiee": "X.12"}}

    def _candidats_vides(self):
        return {"functions": [], "programs": [], "relations": {"callers_of": []}, "neo4j_status": "ok"}

    def test_preuve_specifique_le_fond_se_genere(self):
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats_vides(),
                                self._evidence_specifique())
        self.assertEqual(rc, 0, "la phase 4 refuse encore le specifique : %s" % err)
        self.assertIn("graphe ne couvre que le standard", err)

    def test_la_piste_dit_votre_specifique(self):
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats_vides(),
                                self._evidence_specifique())
        self.assertEqual(rc, 0, err)
        fonctions = [c for c in facts["claims"] if c["kind"] == "function"]
        self.assertTrue(fonctions, "aucune fonction produite")
        self.assertIn("votre specifique", fonctions[0]["claim"])
        self.assertEqual(fonctions[0]["sources"][0].get("origine"), "specifique")

    def test_fonction_vue_dans_une_decouverte_nest_pas_confirmee(self):
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats_vides(),
                                self._evidence_specifique())
        self.assertEqual(rc, 0, err)
        statuts = {s["status"] for c in facts["claims"] if c["kind"] == "function" for s in c["sources"]}
        self.assertEqual(statuts, {"NOUVEAU_X13"})

    def test_exemple_et_appelant_du_specifique_le_disent(self):
        """Decision : chaque piste dit d'ou elle vient -- l'exemple (type 1) et l'appelant
        (type 3) aussi, pas seulement la fonction."""
        ev = self._evidence_specifique()
        ev["confirmed"] = [{
            "from_x12": "zzcalc", "file_path": "C:/ws/specifs/clienta/sources/zzcalc.dhsp",
            "line_range": [12, 20], "status": "CONFIRME", "origine": "specifique",
            "context_sample": {"snippet": "x = ZzRemise",
                               "enclosing_block": {"name": "Calcul_Remise", "decl_line": 12}}}]
        ev["impact"] = {"callers": [{
            "file_path": "C:/ws/specifs/clienta/sources/zzappel.dhsp", "line": 5,
            "text": "Calcul_Remise(1)", "callee": "Calcul_Remise", "status": "CONFIRME",
            "origine": "specifique"}]}
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats_vides(), ev)
        self.assertEqual(rc, 0, err)
        par_kind = {}
        for c in facts["claims"]:
            par_kind.setdefault(c["kind"], []).append(c)
        exemple = par_kind.get("example") or []
        self.assertTrue(exemple and "votre specifique" in exemple[0]["claim"], "%r" % exemple)
        self.assertEqual(exemple[0]["sources"][0].get("origine"), "specifique")
        appel = par_kind.get("impact_caller") or []
        self.assertTrue(appel and "votre specifique" in appel[0]["claim"], "%r" % appel)
        self.assertEqual(appel[0]["sources"][0].get("origine"), "specifique")

    def test_copie_standard_masquee_ecartee(self):
        """Decision (un tout) : une copie standard masquee par le specifique ne s'execute pas
        chez le client -- ni fonction, ni appelant tires d'elle."""
        ev = self._evidence_specifique()
        ev["new_findings"].append({
            "file_path": "C:/std/zzcalc_spe.dhsp", "line_range": [3, 9], "pattern": "ZzRemise",
            "status": "NOUVEAU", "origine": "standard",
            "masque_par": "C:/ws/specifs/clienta/sources/zzcalc_spe.dhsp",
            "context_sample": {"snippet": "x = ZzRemise",
                               "enclosing_block": {"name": "Remise_Standard", "decl_line": 3}}})
        ev["impact"] = {"callers": [{
            "file_path": "C:/std/zzappel.dhsp", "line": 5, "text": "Remise_Standard(1)",
            "callee": "Remise_Standard", "status": "CONFIRME", "origine": "standard",
            "masque_par": "C:/ws/specifs/clienta/sources/zzappel.dhsp"}]}
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats_vides(), ev)
        self.assertEqual(rc, 0, err)
        textes = " ".join(c["claim"] for c in facts["claims"])
        self.assertNotIn("Remise_Standard", textes)

    def test_dictionnaire_cherche_dans_chaque_ligne_standard(self):
        """Un pack livre est a plat : `gtfdd.dhsd` vit dans la ligne `Fichiers`, pas sous
        `<sources>/Fichier/`. `--erp-root` se repete et le dictionnaire est cherche dans toutes."""
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"),
                                _fixture("pipeline-ticket.candidates.json"),
                                _fixture("pipeline-ticket.evidence.json"),
                                racines=("hf", "fic", "src"), dictionnaire_dans="fic")
        self.assertEqual(rc, 0, err)
        dico = [s["path"] for c in facts["claims"] if c["kind"] == "dossier_param" for s in c["sources"]]
        self.assertTrue(dico and dico[0].replace("\\", "/").endswith("/fic/gtfdd.dhsd"), "%r" % dico)

    def test_chemin_relatif_resolu_hors_du_correctif_de_tete(self):
        """La premiere ligne STANDARD peut n'etre qu'un correctif : un fichier du standard cite
        par chemin relatif (table Ce4 -> dav_sd.dhsq) est la premiere copie trouvee, a plat."""
        ev = _fixture("pipeline-ticket.evidence.json")
        ev["confirmed"][0].setdefault("context_sample", {})["snippet"] = "If ENT.Ce4 = '2'\nEndIf"
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"),
                                _fixture("pipeline-ticket.candidates.json"), ev,
                                racines=("hf", "src"), fichiers={"src": ["dav_sd.dhsq"]})
        self.assertEqual(rc, 0, err)
        tables = [s["path"] for c in facts["claims"] if c["kind"] == "literal_table" for s in c["sources"]]
        self.assertTrue(tables and tables[0].replace("\\", "/").endswith("/src/dav_sd.dhsq"), "%r" % tables)

    def test_copie_masquee_ni_propagation_ni_piste(self):
        """Un seul filtre pour tous les types : la copie masquee ne fournit pas non plus de
        site de propagation (type 3) ni de piste (type 5)."""
        sys.path.insert(0, str(SCRIPTS_DIR))
        from build_report import build_seeds  # noqa: E402
        from content_types import ctx_from_json  # noqa: E402
        req = _fixture("pipeline-ticket.request.json")
        cand = self._candidats_vides()
        masques = [{"file_path": "C:/std/zzmasque%02d.dhsp" % i, "line_range": [3, 9], "pattern": "ZzRemise",
                    "status": "NOUVEAU", "origine": "standard", "masque_par": "C:/ws/zzmasque%02d.dhsp" % i,
                    "context_sample": {"snippet": "ENT.Ce4 = '2'",
                                       "enclosing_block": {"name": "Remise_Std%02d" % i, "decl_line": 3}}}
                   for i in range(12)]
        ev = {"confirmed": [], "new_findings": masques, "impact": {"callers": []}, "scope": {}}
        seeds = build_seeds(ctx_from_json(req, cand, ev), req, cand, ev, "C:/erp")
        texte = json.dumps(seeds)
        self.assertNotIn("zzmasque", texte)

    def test_garde_sans_preuve_specifique_le_refus_reste(self):
        """Candidats vides, graphe disponible, aucune trouvaille du specifique : vrai signal."""
        rc, _, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats_vides(),
                            self._evidence_specifique(origine=None))
        self.assertEqual(rc, 3, "le refus a disparu aussi pour le cas standard : %s" % err)


class TestGrapheEnPanne(unittest.TestCase):
    """#661 : une panne partielle du graphe n'est pas « un bug de Cypher » ; et le mode direct
    ne bloque plus une feature parce que le graphe, absent, n'a rendu aucune fonction."""

    def _evidence_standard(self):
        return {"confirmed": [], "impact": {"callers": []}, "scope": {"version_verifiee": "X.13"},
                "new_findings": [{"file_path": "C:/erp/gtpm000.dhsp", "line_range": [5, 9],
                                  "pattern": "ZzRemise", "status": "NOUVEAU", "origine": "standard",
                                  "context_sample": {"snippet": "x = ZzRemise",
                                                     "enclosing_block": {"name": "Calcul", "decl_line": 5}}}]}

    def _candidats(self, statut):
        return {"functions": [], "programs": [], "relations": {"callers_of": []}, "neo4j_status": statut}

    def test_panne_partielle_ne_conclut_pas_a_un_bug_de_cypher(self):
        rc, facts, err = _build(_fixture("pipeline-ticket.request.json"), self._candidats("partial"),
                                self._evidence_standard())
        self.assertEqual(rc, 0, err)
        self.assertNotIn("bug de Cypher", err)
        self.assertIn("panne partielle", err)

    def test_mode_direct_ne_bloque_plus_une_feature(self):
        req = dict(_fixture("pipeline-ticket.request.json"), type="feature")
        for statut in ("unavailable", "partial"):
            rc, facts, err = _build(req, self._candidats(statut), self._evidence_standard())
            self.assertEqual(rc, 0, "%s : %s" % (statut, err))
            self.assertNotIn("Enrichir les keywords_techniques", err)


class TestCheminSansVersionDeduite(unittest.TestCase):
    """Un chemin ne se deduit pas d'un autre en y changeant la version : la cartographie des criteres
    reecrivait « Version X.12 » en « Version X.13 » dans le chemin d'un programme du graphe."""

    def test_aucun_version_x13_fabrique(self):
        import importlib.util
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPTS_DIR))
        try:
            spec = importlib.util.spec_from_file_location("build_report_perim", SCRIPTS_DIR / "build_report.py")
            br = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(br)
        finally:
            sys.path.remove(str(SCRIPTS_DIR))
        request = {"type": "feature", "ca_detectes": ["CA1: valider le transfert de stock"]}
        candidates = {"programs": [{"name": "gtppdtr020",
                                    "path": "C:/r/Standard/Version X.12/Achat-Vente/source/Dav/gtppdtr020.dhsp"}],
                      "functions": [{"name": "Transfert_Stock_Valider", "program": "gtppdtr020"}]}
        rendu = br._build_ca_mapping(request, candidates, {"confirmed": []})
        self.assertTrue(rendu["entries"], "temoin : le critere doit trouver la fonction candidate (%r)" % rendu)
        texte = json.dumps(rendu).replace("%20", " ")
        self.assertNotIn("X.13", texte, "un chemin X.13 a ete fabrique : %s" % texte)


if __name__ == "__main__":
    unittest.main()
