"""La mise a jour d'une entree deja publiee : ce que devient son issue.

#853 : corriger une entree (diagnostic faux, titre faux) ne corrigeait que dans un commentaire ;
le titre et le corps de l'issue -- ce qu'on lit d'abord -- restaient faux, et un titre corrige
seul n'etait publie nulle part. Decisions gardees ici :
- le push lit l'issue d'abord (lecture seule) ; fermee : RIEN, ni edition ni commentaire, la
  fiche de suivi est gardee (rouverte, l'issue recoit la mise a jour) ; illisible : rien, erreur ;
- issue ouverte creee par cette version (sa fiche memorise le titre pose) : titre et corps
  remplaces, puis le commentaire, en trace ; le titre seulement s'il est encore celui que
  l'envoi avait pose, le corps seulement s'il porte encore le hash et le jeton de la version
  publiee ; une edition refusee : le commentaire part (une fois par version), l'entree sort en
  erreur, la fiche n'avance pas et la mise a jour est retentee au push suivant ;
- issue creee avant (fiche sans titre memorise) : le commentaire seul, rien n'est rattrape, aucun
  jeton ajoute ;
- un titre corrige seul est repris, sans commentaire ;
- le rattrapage des labels ne pose rien sur une issue fermee.

Chaine reelle : `push_new_entries.py` -> `push_entry.py`, contre le faux `gh` des tests (etat
d'issue, edition simules ; aucun reseau, garde-fou herite de `_Atelier`).

Lancer :  py pushing-retex-to-github/tests/test_mise_a_jour_issue.py
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))
from test_bout_en_bout_faux_gh import _Atelier, _Base  # noqa: E402

ENTREE = """### R-001 -- 2026-09-04 -- {titre}

- **Skill(s)** : naming-diva-entities
- **Categorie** : BUG-SKILL
- **Severite** : HAUTE
- **Resultat** : KO
- **Description** : {description}
- **Reproduction** : Reproduction.
- **Contournement** : Aucun.
- **Suggestion** : {suggestion}
"""

FAUX = dict(titre="Plante sur un fichier encode ISO-8859-1",
            description="Diagnostic FAUX : le fichier serait en ISO-8859-1.",
            suggestion="Suggestion FAUSSE : repli cp1252 global.")
CORRIGE = dict(titre="Plante sur un fichier UTF-8 portant un octet corrompu",
               description="Diagnostic CORRIGE : UTF-8 avec un octet corrompu.",
               suggestion="Suggestion CORRIGEE : signaler l'octet fautif.")
TITRE = re.compile(r"^\[ws-[0-9a-f]{8} R-001\] (.*)$")


class _AtelierMaj(_Atelier):

    def entree(self, **valeurs):
        (self.ws / "RETEX-skills.md").write_text("# RETEX\n\n## Journal\n\n" + ENTREE.format(**valeurs),
                                                 encoding="utf-8")

    def issue(self, numero="901"):
        return self.issues().get(numero)

    def retoucher(self, numero="901", **champs):
        """Modifie l'issue sur le faux GitHub (titre, corps, etat) -- un geste fait hors envoi."""
        etat = json.loads(self.etat.read_text(encoding="utf-8"))
        etat["issues"][numero].update(champs)
        self.etat.write_text(json.dumps(etat, indent=2), encoding="utf-8")


class _BaseMaj(_Base):
    def atelier_maj(self, permission="TRIAGE") -> _AtelierMaj:
        a = _AtelierMaj()
        self.addCleanup(a.fermer)
        a.poser(permission=permission)
        return a


class TestMiseAJourDUneIssueDeCetteVersion(_BaseMaj):

    def test_853_titre_et_corps_remplaces_puis_commentaire(self):
        """TOMBE sur l'etat d'avant : titre et corps restaient ceux de la premiere version, la correction
        n'etait que dans un commentaire. Compte en lecture, comme le partenaire de #853."""
        a = self.atelier_maj(permission="READ")
        a.entree(**FAUX)
        code, _, _ = a.pousser()
        self.assertEqual(code, 0)
        fiche = a.suivi()["R-001"]
        for cle in ("titre", "titre_local", "workspace"):
            self.assertIn(cle, fiche, "la fiche ne memorise pas l'issue creee (%s)" % cle)
        a.entree(**CORRIGE)
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0)
        self.assertIn("issue edit", appels)
        self.assertIn("issue comment", appels)
        self.assertLess(appels.index("issue edit"), appels.index("issue comment"),
                        "le commentaire doit suivre la reecriture")
        i = a.issue()
        m = TITRE.match(i["title"])
        self.assertTrue(m and m.group(1) == CORRIGE["titre"], "titre perime : %r" % i["title"])
        self.assertIn(CORRIGE["description"], i["body"])
        self.assertNotIn(FAUX["description"], i["body"])
        self.assertIn(CORRIGE["suggestion"], i["body"])
        self.assertEqual(len(i["comments"]), 1)
        self.assertIn(CORRIGE["description"], i["comments"][0])
        self.assertEqual(sortie["pushed"][0].get("resync"), {"titre": True, "corps": True})
        self.assertEqual(a.suivi()["R-001"]["titre"], i["title"], "la fiche ne suit pas le titre reecrit")

    def test_decision_un_titre_retouche_sur_github_est_garde(self):
        """TOMBE sur l'etat d'avant (le corps n'etait pas remplace). Le titre n'est remplace que s'il est
        encore celui que l'envoi avait pose : retouche depuis par un mainteneur, il est garde, et c'est dit."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        a.retoucher(title="[R-001] Titre retouche par un mainteneur")
        a.entree(**CORRIGE)
        code, sortie, appels = a.pousser()
        i = a.issue()
        self.assertEqual(i["title"], "[R-001] Titre retouche par un mainteneur")
        self.assertIn(CORRIGE["description"], i["body"], "le corps n'a pas ete remplace")
        self.assertIn("titre retouche", sortie["pushed"][0].get("warning") or "")
        self.assertEqual(len(i["comments"]), 1)

    def test_decision_un_corps_modifie_hors_envoi_n_est_pas_ecrase(self):
        """TOMBE sur l'etat d'avant (rien n'etait dit). Le corps ne porte plus le hash de la version
        publiee : il n'est pas ecrase, c'est dit, et la nouvelle version part en commentaire."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        a.retoucher(body="Corps reecrit a la main sur GitHub.")
        a.entree(**CORRIGE)
        code, sortie, _ = a.pousser()
        i = a.issue()
        self.assertEqual(i["body"], "Corps reecrit a la main sur GitHub.")
        self.assertIn("corps modifie hors envoi", sortie["pushed"][0].get("warning") or "")
        self.assertEqual(len(i["comments"]), 1)
        self.assertIn(CORRIGE["description"], i["comments"][0])

    def test_decision_une_edition_refusee_est_une_erreur_retentee_sans_second_commentaire(self):
        """TOMBE sur l'etat soumis : l'entree sortait `updated` (un simple warning), la fiche prenait le
        nouveau hash, et la mise a jour n'etait jamais retentee -- titre et corps restaient faux. Decision :
        le commentaire part, l'entree sort en erreur `edition-refusee`, la fiche garde l'ancien etat ; au
        push suivant, titre et corps sont remplaces, sans second commentaire."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        avant = a.suivi()["R-001"]
        a.poser(edit_ko=True)
        a.entree(**CORRIGE)
        code, sortie, _ = a.pousser()
        i = a.issue()
        self.assertIn(FAUX["description"], i["body"])
        self.assertEqual(len(i["comments"]), 1, "le commentaire de la nouvelle version n'est pas parti")
        self.assertEqual(a.suivi()["R-001"], avant, "la fiche a avance malgre le refus")
        self.assertEqual(sortie.get("pushed"), [], "une edition refusee sort comme une mise a jour")
        erreurs = [e for e in sortie.get("errors", []) if e.get("id") == "R-001"]
        self.assertTrue(erreurs and erreurs[0].get("action") == "edition-refusee", sortie.get("errors"))
        self.assertIn("edition de l'issue refusee", erreurs[0].get("error") or "")
        a.poser(edit_ko=False)
        code, sortie, _ = a.pousser()
        self.assertEqual(code, 0)
        i = a.issue()
        self.assertIn(CORRIGE["description"], i["body"], "la mise a jour n'a pas ete retentee")
        m = TITRE.match(i["title"])
        self.assertTrue(m and m.group(1) == CORRIGE["titre"], "titre perime : %r" % i["title"])
        self.assertEqual(len(i["comments"]), 1, "la version deja commentee l'est une seconde fois")
        self.assertEqual([(p.get("id"), p.get("action")) for p in sortie.get("pushed", [])],
                         [("R-001", "updated")])
        self.assertEqual(a.suivi()["R-001"]["titre_local"], CORRIGE["titre"])

    def test_decision_un_titre_corrige_seul_est_repris_sans_commentaire(self):
        """TOMBE sur l'etat d'avant (« unchanged » : le titre corrige n'etait publie nulle part)."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        a.entree(**dict(FAUX, titre="Titre retouche seul"))
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0)
        i = a.issue()
        m = TITRE.match(i["title"])
        self.assertTrue(m and m.group(1) == "Titre retouche seul", "titre non repris : %r" % i["title"])
        self.assertNotIn("issue comment", appels, "un titre seul ne commente pas")
        self.assertEqual(i["comments"], [])
        self.assertEqual(a.suivi()["R-001"]["titre_local"], "Titre retouche seul")
        _, _, appels = a.pousser()
        self.assertNotIn("issue edit", appels, "le titre est repris a chaque passage")

    def test_decision_un_titre_seul_refuse_est_retente(self):
        """TOMBE sur l'etat soumis : le refus sortait `updated`, la fiche prenait le nouveau titre, et
        l'essai n'etait jamais refait. Un titre corrige seul et refuse : erreur, fiche inchangee, aucun
        commentaire ; au push suivant, le titre est repris."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        avant = a.suivi()["R-001"]
        a.poser(edit_ko=True)
        a.entree(**dict(FAUX, titre="Titre retouche seul"))
        code, sortie, appels = a.pousser()
        self.assertEqual(a.suivi()["R-001"], avant, "la fiche a pris le titre refuse")
        self.assertNotIn("issue comment", appels)
        erreurs = [e for e in sortie.get("errors", []) if e.get("id") == "R-001"]
        self.assertTrue(erreurs and erreurs[0].get("action") == "edition-refusee", sortie.get("errors"))
        a.poser(edit_ko=False)
        code, sortie, appels = a.pousser()
        m = TITRE.match(a.issue()["title"])
        self.assertTrue(m and m.group(1) == "Titre retouche seul", "titre non retente : %r" % a.issue()["title"])
        self.assertEqual(a.suivi()["R-001"]["titre_local"], "Titre retouche seul")
        self.assertEqual(a.issue()["comments"], [])

    def test_decision_un_corps_qui_a_perdu_le_jeton_n_est_pas_ecrase(self):
        """GARDE-FOU (passe aussi sur l'etat soumis) : la seconde garde du corps, que l'eval omettait. Le
        corps porte encore le hash publie mais plus le jeton du workspace : il n'est pas ecrase, c'est dit,
        et la nouvelle version part en commentaire."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        corps = re.sub(r"(?m)^_Workspace : ws-[0-9a-f]{8}_ *\n?", "", a.issue()["body"])
        self.assertNotIn("_Workspace :", corps)
        a.retoucher(body=corps)
        a.entree(**CORRIGE)
        code, sortie, _ = a.pousser()
        i = a.issue()
        self.assertEqual(i["body"], corps)
        self.assertIn("corps modifie hors envoi", sortie["pushed"][0].get("warning") or "")
        self.assertEqual(len(i["comments"]), 1)
        self.assertIn(CORRIGE["description"], i["comments"][0])

    def test_decision_un_corps_qui_a_perdu_le_hash_n_est_pas_ecrase(self):
        """GARDE (comportement deja tenu ; prouve par mutation : la condition sur le `_Hash` retiree). L'inverse
        du cas precedent : le corps garde le jeton du workspace mais plus le hash publie -- il n'est pas
        ecrase, c'est dit, et la nouvelle version part en commentaire."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        corps = re.sub(r"(?m)^_Hash : [0-9a-f]{40}_ *\n?", "", a.issue()["body"])
        self.assertNotIn("_Hash :", corps)
        self.assertIn("_Workspace :", corps)
        a.retoucher(body=corps)
        a.entree(**CORRIGE)
        code, sortie, _ = a.pousser()
        i = a.issue()
        self.assertEqual(i["body"], corps)
        self.assertIn("corps modifie hors envoi", sortie["pushed"][0].get("warning") or "")
        self.assertEqual(len(i["comments"]), 1)
        self.assertIn(CORRIGE["description"], i["comments"][0])

    def test_decision_un_jeton_supprime_entre_deux_envois_ne_change_pas_l_issue(self):
        """GARDE (comportement deja tenu ; prouve par mutation : le jeton transmis est le jeton courant, pas
        celui de la fiche). `.retex-workspace-id` supprime entre la creation et la mise a jour : un nouveau
        jeton est tire, mais l'issue garde le prefixe de son titre, et son corps est remplace -- sa garde
        cherche le jeton que la fiche a memorise."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        prefixe = re.match(r"^\[(ws-[0-9a-f]{8}) R-001\] ", a.issue()["title"]).group(1)
        (a.ws / ".retex-workspace-id").unlink()
        a.entree(**CORRIGE)
        code, sortie, _ = a.pousser()
        self.assertEqual(code, 0)
        self.assertNotEqual((a.ws / ".retex-workspace-id").read_text(encoding="utf-8").strip(), prefixe)
        i = a.issue()
        self.assertTrue(i["title"].startswith("[%s R-001] " % prefixe), i["title"])
        self.assertIn(CORRIGE["description"], i["body"], "le corps n'a pas ete remplace")
        self.assertIn("_Workspace : %s_" % prefixe, i["body"])


class TestIssueFermeeOuIllisible(_BaseMaj):

    def test_decision_issue_fermee_rien_n_est_envoye_rouverte_la_mise_a_jour_part(self):
        """TOMBE sur l'etat d'avant (un commentaire partait sur l'issue fermee)."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        a.retoucher(state="closed")
        avant = a.suivi()["R-001"]
        a.entree(**CORRIGE)
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0)
        self.assertNotIn("issue edit", appels)
        self.assertNotIn("issue comment", appels)
        self.assertIn({"id": "R-001", "reason": "issue-fermee", "issue": 901}, sortie["skipped"])
        self.assertEqual(a.suivi()["R-001"], avant, "la fiche d'une issue fermee a change")
        self.assertEqual(a.issue()["comments"], [])
        a.retoucher(state="open")
        _, sortie, appels = a.pousser()
        self.assertIn("issue comment", appels, "rouverte, l'issue doit recevoir la mise a jour")
        self.assertIn(CORRIGE["description"], a.issue()["body"])

    def test_decision_issue_illisible_rien_n_est_envoye_la_fiche_est_gardee(self):
        """TOMBE sur l'etat d'avant (l'erreur ne disait pas que l'issue etait illisible : le commentaire
        avait ete tente). Rien ne part, l'erreur le dit, la meme mise a jour sera retentee."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        avant = a.suivi()["R-001"]
        etat = json.loads(a.etat.read_text(encoding="utf-8"))
        del etat["issues"]["901"]
        a.etat.write_text(json.dumps(etat), encoding="utf-8")
        a.entree(**CORRIGE)
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0)
        self.assertNotIn("issue comment", appels)
        self.assertNotIn("issue edit", appels)
        self.assertIn("illisible", (sortie.get("errors") or [{}])[0].get("error", ""))
        self.assertEqual(a.suivi()["R-001"], avant)

    def test_decision_le_rattrapage_ne_pose_rien_sur_une_issue_fermee(self):
        """TOMBE sur l'etat d'avant (les labels etaient poses sur l'issue fermee). L'attente est gardee, et
        sa raison le dit."""
        a = self.atelier_maj(permission="READ")
        a.entree(**FAUX)
        a.pousser()
        self.assertEqual(a.suivi()["R-001"].get("etat"), "pending-labels")
        a.retoucher(state="closed")
        a.poser(permission="TRIAGE")
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0)
        self.assertNotIn("issue edit", appels, "des labels ont ete poses sur une issue fermee")
        attente = [e for e in sortie.get("labels_en_attente", []) if e["id"] == "R-001"]
        self.assertTrue(attente and "issue fermee" in attente[0]["raison"], sortie.get("labels_en_attente"))
        self.assertEqual(a.suivi()["R-001"].get("etat"), "pending-labels")


class TestIssueDAvant(_BaseMaj):

    def test_decision_issue_d_avant_commentaire_seul_sans_jeton(self):
        """TOMBE sur l'etat d'avant (l'issue n'etait pas lue : une issue fermee recevait le commentaire).
        Une issue creee avant cette version -- fiche sans titre memorise, titre `[R-NNN] ...` -- recoit le
        commentaire seul : ni titre ni corps reecrits, aucun jeton ajoute. Rien n'est rattrape."""
        a = self.atelier_maj()
        a.entree(**FAUX)
        a.pousser()
        suivi = a.suivi()
        for cle in ("titre", "titre_local", "workspace"):
            suivi["R-001"].pop(cle, None)
        (a.ws / ".retex-pushed.json").write_text(json.dumps(suivi), encoding="utf-8")
        corps_avant = a.issue()["body"]
        a.retoucher(title="[R-001] " + FAUX["titre"])
        a.entree(**CORRIGE)
        code, sortie, appels = a.pousser()
        self.assertEqual(code, 0)
        self.assertTrue(any(x.startswith("api repos/org/depot/issues/901") for x in appels),
                        "l'issue n'a pas ete lue avant la mise a jour")
        self.assertNotIn("issue edit", appels)
        i = a.issue()
        self.assertEqual(i["title"], "[R-001] " + FAUX["titre"], "le titre d'une issue d'avant a change")
        self.assertEqual(i["body"], corps_avant)
        self.assertEqual(len(i["comments"]), 1)
        self.assertNotIn("_Workspace :", i["comments"][0], "un jeton est ajoute a une issue d'avant")
        self.assertIsNone(sortie["pushed"][0].get("resync", "absent"))


class TestLesPagesDisentLesGardes(unittest.TestCase):

    def test_la_page_et_l_eval_disent_les_deux_gardes_du_corps(self):
        """TOMBE sur l'etat soumis : SKILL.md disait « titre et corps reecrits » sans condition, et l'eval
        omettait le jeton -- une issue dont le corps a perdu le jeton n'est pas reecrite, l'eval aurait
        juge le contraire correct."""
        skill = re.sub(r"\s+", " ", (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("titre et corps reecrits s'ils sont encore ceux de l'envoi", skill)
        self.assertIn("| Une entree est en `errors`, action `edition-refusee` |", skill)
        evals = json.loads((SKILL_DIR / "evals.json").read_text(encoding="utf-8"))
        attendu = next((e["expected_behavior"] for e in evals
                        if "hash de la version precedente" in e["expected_behavior"]), "")
        self.assertIn("le hash de la version precedente et le jeton du workspace", attendu)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
