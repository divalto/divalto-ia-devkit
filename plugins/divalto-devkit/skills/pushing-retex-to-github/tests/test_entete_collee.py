"""Une en-tete `### R-NNN` collee a la fin de la ligne precedente (#998).

Le saut de ligne oublie a l'ecriture -- `- **Suggestion** : texte### R-003 -- ...` -- faisait
disparaitre l'entree sans un mot : son en-tete, invisible au parseur (ancre en debut de ligne),
rejoignait le dernier champ de l'entree precedente, dont le hash changeait. Decision gardee ici :
l'envoi CORRIGE le fichier -- il insere le saut de ligne et la ligne vide qui manquent (deux fins
de ligne, celles du fichier), et rien d'autre ; rien si le fichier a change pendant l'envoi --,
l'annonce (`entetes_decollees`, ligne au log), et jamais en `--dry-run` : le parseur lit
alors l'entree en memoire et le signale. Une citation d'en-tete au milieu d'une phrase n'est pas
une en-tete collee.

Fichiers fabriques dans un repertoire temporaire ; envoi contre le faux `gh` des tests (aucun
reseau, garde-fou herite de `_Atelier`).

Lancer :  py pushing-retex-to-github/tests/test_entete_collee.py
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
from test_bout_en_bout_faux_gh import _Atelier, _Base, SCRIPTS_DIR  # noqa: E402

CHAMPS = ("skills", "categorie", "severite", "resultat", "description", "reproduction",
          "contournement", "suggestion")


def entree(eid, date, titre, desc, contournement=True, sugg="Suggestion de l entree.", fin="\n\n"):
    lignes = [
        f"### {eid} -- {date} -- {titre}",
        "",
        "- **Skill(s)** : naming-diva-entities",
        "- **Categorie** : BUG-SKILL",
        "- **Severite** : MOYENNE",
        "- **Resultat** : KO -- court",
        f"- **Description** : {desc}",
        "- **Reproduction** : etape 1",
    ]
    if contournement:
        lignes.append(f"- **Contournement** : contournement de {eid}")
    lignes.append(f"- **Suggestion** : {sugg}")
    return "\n".join(lignes) + fin


def fichier(colle: bool, r2_contournement=True, doublon=False) -> str:
    texte = ("# RETEX skills\n\n"
             + entree("R-001", "2026-08-25", "Premiere", "Contenu R-001.")
             + entree("R-002", "2026-08-26", "Precedente", "Contenu R-002.",
                      contournement=r2_contournement, fin="" if colle else "\n\n")
             + entree("R-003", "2026-08-27", "Collee", "Contenu propre a R-003.")
             + entree("R-004", "2026-08-28", "Suivante", "Contenu R-004."))
    if doublon:
        texte += entree("R-004", "2026-08-29", "Doublon", "Contenu du doublon.")
    return texte


def lire(chemin: Path):
    """Le vrai parseur, en sous-processus : rend (entrees par id, avertissements)."""
    r = subprocess.run([sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
                        "--retex-file", str(chemin)], capture_output=True, timeout=60)
    sortie = json.loads(r.stdout.decode("utf-8"))
    return {e["id"]: e for e in sortie["entries"]}, sortie.get("warnings", [])


def _module(nom: str):
    """Importe un script du skill sans l'executer."""
    spec = importlib.util.spec_from_file_location("entete_collee_" + nom, SCRIPTS_DIR / f"{nom}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestLecture(unittest.TestCase):
    """Ce que le parseur lit (#998 : [1], [2], [3] de la reproduction, et ses deux garde-fous)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="zz_collee_", ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)

    def ecrire(self, nom, texte):
        p = self.d / nom
        p.write_bytes(texte.encode("utf-8"))
        return p

    def test_998_l_entree_collee_est_lue_et_signalee(self):
        """TOMBE sur l'etat d'avant : R-003 n'etait ni lue ni signalee (perte silencieuse)."""
        entrees, avertissements = lire(self.ecrire("colle.md", fichier(colle=True)))
        self.assertEqual(sorted(entrees), ["R-001", "R-002", "R-003", "R-004"])
        self.assertEqual(entrees["R-003"]["description"], "Contenu propre a R-003.")
        self.assertTrue(any("R-003" in a and "collee" in a and "l'envoi corrige le fichier" in a
                            for a in avertissements), avertissements)

    def test_998_l_entree_precedente_n_est_pas_contaminee(self):
        """TOMBE sur l'etat d'avant : la Suggestion de R-002 portait la ligne d'en-tete de R-003, son hash
        changeait -- donc une mise a jour parasite de son issue. Et une R-002 sans Contournement recevait
        celui de R-003."""
        juste, _ = lire(self.ecrire("juste.md", fichier(colle=False)))
        colle, _ = lire(self.ecrire("colle.md", fichier(colle=True)))
        self.assertEqual(colle["R-002"]["hash"], juste["R-002"]["hash"])
        self.assertEqual(colle["R-002"]["suggestion"], "Suggestion de l entree.")
        variante, _ = lire(self.ecrire("variante.md", fichier(colle=True, r2_contournement=False)))
        self.assertEqual(variante["R-002"]["contournement"], "")

    def test_garde_fou_fichier_juste_et_citation_lus_a_l_identique(self):
        """GARDE-FOU (passe aussi avant) : un fichier correct est lu a l'identique -- une detection trop
        large (`\\S` au lieu de `[^\\s#]`) prenait chaque `### R-NNN` pour une en-tete collee derriere
        un `#` et changeait tous les hash ; une en-tete datee CITEE entre guillemets n'est ni coupee ni
        signalee (forme mesuree dans deux issues publiees)."""
        juste, avertissements = lire(self.ecrire("juste.md", fichier(colle=False)))
        self.assertEqual((sorted(juste), avertissements), (["R-001", "R-002", "R-003", "R-004"], []))
        self.assertTrue(all(e["suggestion"] == "Suggestion de l entree." for e in juste.values()))
        cite = ('le modele "### R-009 -- 2026-04-15 -- Titre court" contenu dans le bloc, '
                'puis en fin de ligne "### R-009 -- 2026-04-15 -- Titre"')
        texte = ("# RETEX\n\n" + entree("R-001", "2026-08-25", "Premiere", cite)
                 + entree("R-002", "2026-08-26", "Seconde", "Contenu R-002."))
        entrees, avertissements = lire(self.ecrire("citation.md", texte))
        self.assertEqual((sorted(entrees), avertissements), (["R-001", "R-002"], []))
        self.assertEqual(entrees["R-001"]["description"], cite)


class TestEnvoi(_Base):
    """Ce que fait l'envoi : il corrige le fichier, et le dit."""

    def _atelier(self, texte: bytes) -> _Atelier:
        a = _Atelier()
        self.addCleanup(a.fermer)
        a.poser(permission="TRIAGE")
        (a.ws / "RETEX-skills.md").write_bytes(texte)
        return a

    def _pousser(self, a, *extra):
        r = subprocess.run([sys.executable, str(a.scripts / "push_new_entries.py"),
                            "--retex-file", str(a.ws / "RETEX-skills.md"), *extra],
                           capture_output=True, env=a._env(), timeout=600)
        return r.returncode, json.loads(r.stdout.decode("utf-8"))

    def _verifier_correction(self, fin):
        original = fichier(colle=True).replace("\n", fin).encode("utf-8")
        a = self._atelier(original)
        code, sortie = self._pousser(a)
        self.assertEqual(code, 0)
        self.assertIn("R-003", [p["id"] for p in sortie.get("pushed", [])], "R-003 n'est pas partie")
        attendu = original.replace(b"Suggestion de l entree.### R-003",
                                   b"Suggestion de l entree." + (fin * 2).encode() + b"### R-003")
        self.assertEqual((a.ws / "RETEX-skills.md").read_bytes(), attendu,
                         "le fichier differe d'autre chose que la fin de ligne inseree")
        self.assertEqual(sortie.get("entetes_decollees"), ["R-003"])
        self.assertIn("OK en-tete decollee R-003", (a.ws / ".retex-push.log").read_text(encoding="utf-8"))

    def test_998_l_envoi_corrige_le_fichier_crlf(self):
        """TOMBE sur l'etat d'avant (R-003 ne partait pas, le fichier n'etait pas corrige). Fichier en CRLF :
        ce sont deux CRLF qui sont inseres, et rien d'autre ne change, a l'octet."""
        self._verifier_correction("\r\n")

    def test_998_l_envoi_corrige_le_fichier_lf(self):
        """TOMBE sur l'etat d'avant. Temoin en LF : deux LF inseres."""
        self._verifier_correction("\n")

    def test_une_en_tete_collee_dans_un_bloc_commente_ne_touche_pas_au_fichier(self):
        """GARDE (comportement deja tenu ; prouve par mutation : l'envoi decolle aussi dans un bloc commente).
        Un gabarit COMMENTE (`<!-- -->`) qui porte une en-tete collee n'est pas une entree : le fichier reste
        identique a l'octet, et rien n'est annonce."""
        texte = fichier(colle=False) + ("<!-- gabarit :\n- **Suggestion** : y### R-009 -- 2026-01-01 -- Gabarit\n\n"
                                        "- **Skill(s)** : s\n-->\n")
        original = texte.replace("\n", "\r\n").encode("utf-8")
        a = self._atelier(original)
        code, sortie = self._pousser(a)
        self.assertEqual(code, 0)
        self.assertEqual((a.ws / "RETEX-skills.md").read_bytes(), original, "le fichier a ete modifie")
        self.assertNotIn("entetes_decollees", sortie)

    def test_decision_le_dry_run_ne_touche_pas_au_fichier_et_le_dit(self):
        """TOMBE sur l'etat d'avant (R-003 absente du dry-run, rien de dit). Le fichier reste identique a
        l'octet ; l'entree est lue en memoire ; l'avertissement sort dans la sortie."""
        original = fichier(colle=True).replace("\n", "\r\n").encode("utf-8")
        a = self._atelier(original)
        code, sortie = self._pousser(a, "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual((a.ws / "RETEX-skills.md").read_bytes(), original)
        self.assertIn({"id": "R-003", "action": "would_create", "issue": None}, sortie.get("pushed", []))
        self.assertTrue(any("R-003" in w for w in sortie.get("avertissements_lecture", [])), sortie)
        self.assertNotIn("entetes_decollees", sortie)

    def test_998_la_renumerotation_voit_les_memes_entrees_que_le_parseur(self):
        """TOMBE sur l'etat d'avant (R-003 absente). En-tete collee ET doublon R-004 : le doublon est
        renumerote, une seule R-004 part -- la renumerotation et le parseur voient les memes entrees."""
        a = self._atelier(fichier(colle=True, doublon=True).encode("utf-8"))
        code, sortie = self._pousser(a, "--dry-run")
        ids = [p["id"] for p in sortie.get("pushed", [])]
        self.assertEqual(sorted(ids), ["R-001", "R-002", "R-003", "R-004", "R-005"], ids)
        self.assertEqual([(r["ancien"], r["nouveau"]) for r in sortie.get("renumerotations", [])],
                         [("R-004", "R-005")])

    def test_le_motif_est_le_meme_dans_les_deux_scripts(self):
        """TOMBE sur l'etat d'avant (aucun motif). Le parseur lit l'entree, l'envoi corrige le fichier :
        s'ils divergent, ils ne voient plus les memes en-tetes."""
        motifs = []
        for nom in ("parse_retex_entries.py", "push_new_entries.py"):
            texte = (SCRIPTS_DIR / nom).read_text(encoding="utf-8")
            m = re.search(r"^ENTETE_COLLEE_RE = re\.compile\((.*?)^\)", texte, re.S | re.M)
            motifs.append(m.group(1).strip() if m else None)
        self.assertIsNotNone(motifs[0], "motif absent du parseur")
        self.assertEqual(motifs[0], motifs[1])


class TestFichierEcritPendantLEnvoi(unittest.TestCase):

    def test_un_retex_ecrit_pendant_l_envoi_n_est_pas_ecrase(self):
        """TOMBE sur l'etat soumis : la correction ecrivait le texte lu AVANT -- une entree ajoutee entre-temps
        (une entree s'ecrit parfois en plusieurs editions) etait perdue. Le fichier est relu juste avant
        d'etre remplace : s'il a change, rien n'est ecrit, et c'est dit au journal. L'ecriture concurrente
        est simulee entre la lecture et le remplacement (au calcul de la correction)."""
        m = _module("push_new_entries")
        with tempfile.TemporaryDirectory(prefix="zz_collee_", ignore_cleanup_errors=True) as d:
            retex = Path(d) / "RETEX-skills.md"
            journal = Path(d) / ".retex-push.log"
            retex.write_bytes(fichier(colle=True).encode("utf-8"))
            ajout = entree("R-005", "2026-08-30", "Ecrite pendant l'envoi", "Contenu R-005.")
            vrai = m.decoller_texte

            def _pendant(texte):
                with retex.open("a", encoding="utf-8", newline="") as f:
                    f.write(ajout)
                return vrai(texte)

            m.decoller_texte = _pendant
            corrigees = m.decoller_entetes_fichier(retex, False, journal)
            contenu = retex.read_bytes().decode("utf-8")
            self.assertIn(ajout, contenu, "l'entree ecrite pendant l'envoi est perdue")
            self.assertEqual(contenu, fichier(colle=True) + ajout, "le fichier a ete modifie")
            self.assertEqual(corrigees, [])
            self.assertIn("WARN en-tete collee non corrigee", journal.read_text(encoding="utf-8"))
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), [".retex-push.log", "RETEX-skills.md"],
                             "un fichier temporaire est reste")


class TestLesPagesDisentCeQuiEstInsere(unittest.TestCase):

    def test_les_pages_disent_le_saut_de_ligne_et_la_ligne_vide(self):
        """TOMBE sur l'etat soumis : SKILL.md disait « la fin de ligne qui manque ... rien d'autre ne
        change », alors que le code en insere DEUX -- le saut de ligne et une ligne vide, qui separe les
        entrees. Mesure sur le code, puis lue dans les deux pages."""
        texte = fichier(colle=True)
        neuf, decollees = _module("push_new_entries").decoller_texte(texte)
        self.assertEqual([x["id"] for x in decollees], ["R-003"])
        self.assertEqual(neuf, texte.replace("entree.### R-003", "entree.\n\n### R-003"))
        for nom in ("SKILL.md", "reference/issue-format.md"):
            page = re.sub(r"\s+", " ", (SCRIPTS_DIR.parent / nom).read_text(encoding="utf-8"))
            self.assertIn("le saut de ligne et la ligne vide qui manquent", page, nom)
            self.assertIn("a change pendant l'envoi", page, nom)
            self.assertNotIn("la fin de ligne qui manque", page, nom)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
