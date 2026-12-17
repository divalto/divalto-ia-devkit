"""Tests de pushing-retex-to-github : unicite des R-NNN, verrou, parsing des commentaires.

Chacun de ces cas TOMBE sur le code d'avant les correctifs -- c'est la condition pour
qu'il mesure quelque chose. Les quatre defauts couverts ont tous ete observes sur le
depot partenaire avant d'etre corriges.

Couvre :
- Commentaires HTML : bloc ferme retire, bloc NON ferme retire, citation inline preservee.
- Hash : composition (8 champs dedans, id/date/titre dehors) et pied de page complet.
- Unicite : deux entrees sous un meme R-NNN sont renumerotees AVANT tout appel GitHub ;
  l'entree deja poussee garde son numero ; le gabarit commente n'est jamais renumerote ;
  pas d'ecriture en --dry-run.
- Verrou : un second push concurrent abandonne ; un verrou perime est repris.
"""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
PARSE = SCRIPTS_DIR / "parse_retex_entries.py"


def _charge(nom: str):
    """Importe un script du skill sans l'executer."""
    spec = importlib.util.spec_from_file_location(nom, SCRIPTS_DIR / f"{nom}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ENTREE = """### {eid} -- {date} -- {titre}

- **Skill(s)** : {skills}
- **Categorie** : BUG-SKILL
- **Severite** : HAUTE
- **Resultat** : {resultat}
- **Description** : {description}
- **Reproduction** : reproduction
- **Contournement** : contournement
- **Suggestion** : suggestion
"""

GABARIT_COMMENTE = """<!-- Exemple d'entree :

### R-001 -- 2026-04-15 -- Titre court du probleme

- **Skill(s)** : nom-du-skill
- **Resultat** : KO (description courte)

-->"""


def entree(eid="R-050", date="2026-09-07", titre="Titre", skills="naming-diva-entities",
           resultat="KO", description="Description."):
    return ENTREE.format(eid=eid, date=date, titre=titre, skills=skills,
                         resultat=resultat, description=description)


def fichier(*blocs):
    return "# RETEX\n\n## Journal\n\n" + "\n".join(blocs) + "\n"


def parse(texte, tmpdir):
    chemin = Path(tmpdir) / "RETEX-skills.md"
    chemin.write_text(texte, encoding="utf-8")
    r = subprocess.run([sys.executable, str(PARSE), "--retex-file", str(chemin)],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(f"parse_retex_entries.py a echoue : {r.stderr}")
    return json.loads(r.stdout)["entries"]


class TestCommentairesHtml(unittest.TestCase):
    """Le bloc d'exemple livre avec le gabarit ne doit jamais devenir une entree, et un
    ouvrant orphelin ne doit jamais contaminer le dernier champ parse."""

    def _sans_fragment(self, entrees):
        for e in entrees:
            for champ in ("resultat", "description", "contournement", "suggestion"):
                self.assertNotIn("<!--", e.get(champ) or "",
                                 f"fragment de commentaire dans le champ {champ}")

    def test_bloc_ferme_avant_les_entrees(self):
        with tempfile.TemporaryDirectory() as d:
            e = parse(fichier(GABARIT_COMMENTE, entree()), d)
            self.assertEqual([x["id"] for x in e], ["R-050"])
            self._sans_fragment(e)

    def test_bloc_ferme_apres_les_entrees(self):
        with tempfile.TemporaryDirectory() as d:
            e = parse(fichier(entree(), GABARIT_COMMENTE), d)
            self.assertEqual([x["id"] for x in e], ["R-050"])
            self._sans_fragment(e)

    def test_ouvrant_non_ferme_apres_les_entrees(self):
        """TOMBE avant correctif : la regex exigeait un `-->`, donc l'ouvrant restait et
        atterrissait dans le champ Suggestion, puis dans le corps de l'issue ou -- jamais
        referme -- il masquait le pied de page au rendu GitHub."""
        with tempfile.TemporaryDirectory() as d:
            e = parse(fichier(entree(), "<!-- Exemple d'entree :"), d)
            self.assertEqual(len(e), 1)
            self._sans_fragment(e)

    def test_deux_blocs_le_second_non_ferme(self):
        """TOMBE avant correctif."""
        with tempfile.TemporaryDirectory() as d:
            e = parse(fichier(GABARIT_COMMENTE, entree(), "<!-- Exemple d'entree :"), d)
            self.assertEqual(len(e), 1)
            self._sans_fragment(e)

    def test_citation_inline_preservee(self):
        """TOMBE avant correctif : le retrait n'etait pas ancre en debut de ligne, donc une
        entree qui CITE `<!-- ... -->` voyait sa citation videe et sa phrase amputee."""
        cite = ("Supprimer le bloc `<!-- Exemple d'entree : ... -->` du fichier "
                "avant tout push.")
        with tempfile.TemporaryDirectory() as d:
            e = parse(fichier(entree(description=cite)), d)
            self.assertEqual(len(e), 1)
            self.assertIn("<!-- Exemple d'entree : ... -->", e[0]["description"])


class TestHash(unittest.TestCase):

    def _hash(self, d, **kw):
        return parse(fichier(entree(**kw)), d)[0]["hash"]

    def test_composition_du_hash(self):
        """8 champs entrent dans le hash ; id, date et titre en sont exclus -- c'est ce qui
        permet de retoucher un titre sans declencher un faux commentaire."""
        with tempfile.TemporaryDirectory() as d:
            ref = self._hash(d)
            self.assertEqual(ref, self._hash(d, eid="R-999"), "l'id ne doit pas entrer dans le hash")
            self.assertEqual(ref, self._hash(d, date="2026-12-31"), "la date ne doit pas entrer")
            self.assertEqual(ref, self._hash(d, titre="Autre titre"), "le titre ne doit pas entrer")
            self.assertNotEqual(ref, self._hash(d, resultat="AUTRE"), "resultat doit entrer")
            self.assertNotEqual(ref, self._hash(d, description="Autre."), "description doit entrer")
            self.assertNotEqual(ref, self._hash(d, skills="autre-skill"), "skills doit entrer")

    def test_pied_de_page_porte_le_hash_complet(self):
        """TOMBE avant correctif : le pied de page etait tronque a 8 caracteres, ce qui
        rendait l'arbitrage d'un conflit de numerotation approximatif."""
        pe = _charge("push_entry")
        with tempfile.TemporaryDirectory() as d:
            e = parse(fichier(entree()), d)[0]
            corps = pe.format_body(e, "source.md")
            self.assertIn(f"_Hash : {e['hash']}_", corps)
            self.assertEqual(len(e["hash"]), 40)


class _BancDePush:
    """Lance le vrai push_new_entries.py sans appeler gh ni le reseau."""

    def __init__(self, dossier, tracking=None, hash_issue=None):
        self.d = Path(dossier)
        self.d.mkdir(parents=True, exist_ok=True)
        (self.d / ".retex-github.json").write_text(json.dumps({"repo": "org/depot"}), encoding="utf-8")
        (self.d / ".retex-pushed.json").write_text(json.dumps(tracking or {}), encoding="utf-8")
        # Hash que GitHub "connait" pour l'issue, dans l'ordre de confiance : corps
        # d'abord, puis commentaires du plus recent au plus ancien.
        self.hashes_issue = [hash_issue] if hash_issue else []
        self.prochaine_issue = 900
        self.appels = []
        self.lectures_droit = []

    def run(self, texte=None, argv_extra=()):
        if texte is not None:
            (self.d / "RETEX-skills.md").write_text(texte, encoding="utf-8")
        m = _charge("push_new_entries")

        # Le faux rend le CONTRAT de push_entry.py, labels compris : une sortie sans
        # `labels_applied` se lit « relecture impossible », et l'entree partirait en
        # attente de rattrapage -- ce que ces cas ne mesurent pas.
        labels = {"labels_requested": ["retex"], "labels_applied": ["retex"],
                  "warning": None, "error": None}

        def faux_push_one(entry, config_path, source_file, update_issue, relabel_issue=None,
                          **kw):
            if relabel_issue is not None:
                raise AssertionError("rattrapage inattendu : aucune entree n'est en attente")
            if update_issue is not None:
                self.appels.append({"action": "COMMENTAIRE", "id": entry["id"],
                                    "hash": entry["hash"], "issue": update_issue})
                return {"action": "updated", "issue": update_issue, "url": f"u/{update_issue}",
                        **labels}
            n = self.prochaine_issue
            self.prochaine_issue += 1
            self.appels.append({"action": "CREATION", "id": entry["id"],
                                "hash": entry["hash"], "issue": n})
            return {"action": "created", "issue": n, "url": f"u/{n}", **labels}

        def droit_faux(repo):
            # Le passage lit le droit du compte AVANT son premier push. Aucun appel reseau ici :
            # un TRIAGE de convention, sous lequel les labels partent -- ces cas ne mesurent pas
            # le droit, et rien ne doit atteindre GitHub.
            self.lectures_droit.append(repo)
            return "TRIAGE"

        m.push_one = faux_push_one
        m.hashes_connus_de_l_issue = lambda repo, numero: list(self.hashes_issue)
        m.lire_permission = droit_faux

        argv = sys.argv
        sys.argv = ["push_new_entries", "--retex-file", str(self.d / "RETEX-skills.md"), *argv_extra]
        buf, old = io.StringIO(), sys.stdout
        sys.stdout = buf
        try:
            code = m.main()
        finally:
            sys.stdout, sys.argv = old, argv
        tracking = json.loads((self.d / ".retex-pushed.json").read_text(encoding="utf-8"))
        return code, json.loads(buf.getvalue()), tracking

    @property
    def texte_fichier(self):
        return (self.d / "RETEX-skills.md").read_text(encoding="utf-8")

    def derniere_ligne_conflit(self, eid):
        """Comment le dernier conflit a ete arbitre. Le CHEMIN compte autant que le
        resultat : un repli silencieux sur le tracking donne souvent la bonne reponse,
        mais par chance -- et le tracking est justement corrompu dans le cas abime."""
        lignes = [l for l in (self.d / ".retex-push.log").read_text(encoding="utf-8").splitlines()
                  if f"conflit {eid}" in l]
        return lignes[-1] if lignes else ""


class TestUniciteDesNumeros(unittest.TestCase):
    """Deux entrees sous un meme R-NNN se partagent une seule case de tracking : chacune
    trouve le hash de l'autre, conclut 'modifiee' et commente l'issue de l'autre, a chaque
    passage. Observe sur le depot : une issue a accumule 111 commentaires alternes."""

    A = dict(eid="R-024", date="2026-08-20", titre="Premier", description="Contenu A.")
    B = dict(eid="R-024", date="2026-08-21", titre="Second", description="Contenu B.")

    def test_deux_entrees_meme_numero_donnent_deux_issues(self):
        """TOMBE avant correctif : la seconde partait en COMMENTAIRE sur l'issue de la
        premiere au lieu d'avoir la sienne."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            _, sortie, tracking = banc.run(fichier(entree(**self.A), entree(**self.B)))
            actions = [a["action"] for a in banc.appels]
            self.assertEqual(actions, ["CREATION", "CREATION"])
            self.assertEqual(len(tracking), 2, "chaque contenu doit avoir sa propre fiche")
            self.assertEqual(len(sortie.get("renumerotations", [])), 1)

    def test_etat_stable_au_passage_suivant(self):
        """TOMBE avant correctif : chaque passage reproduisait deux commentaires,
        indefiniment, le tracking ne convergeant jamais."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            texte = fichier(entree(**self.A), entree(**self.B))
            banc.run(texte)
            banc.appels.clear()
            banc.run()  # le fichier a ete renumerote, on repasse dessus tel quel
            self.assertEqual(banc.appels, [], "aucun appel au second passage")

    def test_entree_deja_poussee_garde_son_numero(self):
        """L'arbitrage doit designer l'entree que l'issue existante contient : sinon on
        cree un doublon de cette issue ET on commente au mauvais endroit."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            banc.run(fichier(entree(**self.B)))          # B poussee seule
            hash_b = banc.appels[0]["hash"]
            banc.hashes_issue = [hash_b]                  # le corps de l'issue contient B
            banc.appels.clear()
            _, sortie, tracking = banc.run(fichier(entree(**self.A), entree(**self.B)))
            self.assertEqual([a["action"] for a in banc.appels], ["CREATION"],
                             "seule A doit partir, en creation")
            self.assertEqual(tracking["R-024"]["hash"], hash_b, "B garde R-024")
            self.assertEqual(sortie["renumerotations"][0]["titre"], "Premier")

    def test_entree_deja_modifiee_est_retrouvee_dans_les_commentaires(self):
        """TOMBE avant le correctif, sur le CHEMIN d'arbitrage -- pas sur le resultat.

        Le corps d'une issue est un instantane fige a la creation : une mise a jour
        n'ajoute qu'un commentaire. Des qu'une entree avait ete modifiee une fois, son
        hash courant n'etait plus dans le corps, et l'arbitrage se rabattait EN SILENCE
        sur le tracking. Mesure en conditions reelles sur une vraie issue : le hash etait
        bien connu de GitHub, dans le commentaire de mise a jour.

        Le repli donnait ici la bonne reponse -- mais par chance, et le tracking est
        precisement ce qui est corrompu dans le cas qu'on cherche a reparer. C'est donc
        le chemin qu'on asserte : l'arbitrage doit ABOUTIR sur l'issue.
        """
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            banc.run(fichier(entree(**self.B)))              # B creee -> corps de l'issue
            hash_corps = banc.appels[0]["hash"]
            B2 = dict(self.B, description="Contenu B, enrichi apres coup.")
            banc.appels.clear()
            banc.run(fichier(entree(**B2)))                   # B modifiee -> commentaire
            hash_courant = banc.appels[0]["hash"]
            self.assertNotEqual(hash_corps, hash_courant, "la modification doit changer le hash")
            # GitHub connait donc : le corps (ancien) PUIS le commentaire (courant).
            banc.hashes_issue = [hash_corps, hash_courant]
            banc.appels.clear()
            _, sortie, tracking = banc.run(fichier(entree(**self.A), entree(**B2)))
            self.assertEqual([a["action"] for a in banc.appels], ["CREATION"],
                             "seule A doit partir : B est deja suivie")
            self.assertEqual(tracking["R-024"]["hash"], hash_courant, "B garde R-024")
            self.assertEqual(sortie["renumerotations"][0]["titre"], "Premier")
            ligne = banc.derniere_ligne_conflit("R-024")
            self.assertIn("arbitre par l'issue", ligne,
                          f"l'arbitrage doit aboutir sur l'issue, pas se replier. Log : {ligne}")
            self.assertNotIn("par le tracking", ligne)

    def test_le_corps_tranche_sur_une_issue_abimee_par_le_ping_pong(self):
        """GARDE-FOU, pas un discriminant : il passe aussi sur le code d'avant.

        Quand les DEUX contenus figurent dans l'historique de l'issue -- ce qui est la
        signature du ping-pong -- c'est le corps qui fait foi : c'est ce que l'issue EST.
        Le cas protege cette priorite contre une reecriture qui classerait les hash par
        recence : on rendrait alors le numero a l'entree ayant commente en dernier, ce
        qui est arbitraire.
        """
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            banc.run(fichier(entree(**self.A)))              # A creee -> corps
            hash_a = banc.appels[0]["hash"]
            banc.appels.clear()
            banc.run(fichier(entree(**self.B)))              # B commente la meme issue
            hash_b = banc.appels[0]["hash"]
            # Historique GitHub : corps = A, commentaire le plus recent = B.
            banc.hashes_issue = [hash_a, hash_b]
            banc.appels.clear()
            _, sortie, tracking = banc.run(fichier(entree(**self.A), entree(**self.B)))
            self.assertEqual(tracking["R-024"]["hash"], hash_a,
                             "A, qui EST le corps de l'issue, doit garder R-024")
            self.assertEqual(sortie["renumerotations"][0]["titre"], "Second")

    def test_le_gabarit_commente_n_est_jamais_renumerote(self):
        """Le gabarit livre contient un `### R-001` : ce n'est pas une entree."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            banc.run(fichier(GABARIT_COMMENTE, entree(**self.A), entree(**self.B)))
            texte = banc.texte_fichier
            self.assertIn("### R-001 -- 2026-04-15 -- Titre court du probleme", texte)
            self.assertIn("<!-- Exemple d'entree :", texte)
            self.assertIn("-->", texte)

    def test_dry_run_n_ecrit_pas_le_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            texte = fichier(entree(**self.A), entree(**self.B))
            banc.run(texte, argv_extra=("--dry-run",))
            self.assertEqual(banc.texte_fichier, texte, "le fichier ne doit pas bouger")


class TestVerrou(unittest.TestCase):
    """Le hook lance un push detache a chaque ecriture du RETEX : deux editions rapprochees
    produisent deux pushes simultanes qui creent chacun leur issue. Mesure sur le depot :
    19 paires de doublons sur 19 avaient ce profil (meme id, meme hash, quelques secondes)."""

    def test_un_second_push_concurrent_abandonne(self):
        """TOMBE avant correctif : le second push creait une seconde issue."""
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(Path(d) / "ws")
            banc.run(fichier(entree()))
            m = _charge("push_new_entries")
            verrou = banc.d / m.VERROU_NOM
            verrou.write_text("autre-process\n", encoding="utf-8")
            banc.appels.clear()
            _, sortie, _ = banc.run()
            self.assertEqual(banc.appels, [], "aucun appel quand le verrou est pris")
            self.assertEqual(sortie["skipped"][0]["reason"], "push-concurrent-ignore")

    def test_verrou_perime_est_repris(self):
        """Sans peremption, un seul process tue bloquerait tous les pushes suivants."""
        with tempfile.TemporaryDirectory() as d:
            m = _charge("push_new_entries")
            chemin = Path(d) / m.VERROU_NOM
            chemin.write_text("mort\n", encoding="utf-8")
            vieux = time.time() - (m.VERROU_PERIME_S + 60)
            import os
            os.utime(chemin, (vieux, vieux))
            self.assertTrue(m.prendre_verrou(chemin, Path(d) / "log.txt"))
            m.relacher_verrou(chemin)
            self.assertFalse(chemin.exists())

    def test_le_seuil_du_verrou_est_celui_qu_annonce_la_page(self):
        """`VERROU_PERIME_S` etait relu par ses propres cas : passe a 3 600 s, la suite restait
        verte. En secondes REELLES : 200 s -> respecte, 400 s -> repris -- la page dit 5 min --
        et le seuil couvre le pire chemin d'un push (`DELAI_PUSH_ONE_S`)."""
        import os
        m = _charge("push_new_entries")
        self.assertGreater(m.VERROU_PERIME_S, m.DELAI_PUSH_ONE_S,
                           "un verrou repris pendant un push legitime ouvre la porte aux doublons")
        for age, repris in ((200, False), (400, True)):
            with tempfile.TemporaryDirectory() as d:
                chemin = Path(d) / m.VERROU_NOM
                chemin.write_text("x\n", encoding="utf-8")
                t = time.time() - age
                os.utime(chemin, (t, t))
                self.assertEqual(m.prendre_verrou(chemin, Path(d) / "log.txt"), repris,
                                 "verrou de %d s" % age)

    def test_verrou_frais_n_est_pas_repris(self):
        with tempfile.TemporaryDirectory() as d:
            m = _charge("push_new_entries")
            chemin = Path(d) / m.VERROU_NOM
            chemin.write_text("vivant\n", encoding="utf-8")
            self.assertFalse(m.prendre_verrou(chemin, Path(d) / "log.txt"))


class TestFichierDuPartenaire(unittest.TestCase):
    """La renumerotation est le SEUL endroit ou ce skill reecrit le journal du
    collaborateur. Ce qu il y ecrit doit se limiter a ce qui a ete annonce : un
    identifiant. Tout le reste -- fins de ligne comprises -- lui appartient.

    Les deux cas mesurent au niveau OCTET. Les helpers de la suite lisent en newline
    universel, ce qui effacerait justement la difference qu on cherche.
    """

    A = dict(eid="R-024", date="2026-08-20", titre="Premier", description="Contenu A.")
    B = dict(eid="R-024", date="2026-08-21", titre="Second", description="Contenu B.")
    CRLF = chr(13) + chr(10)

    def _ecrire_crlf(self, banc):
        """Ecrit la fixture en CRLF, en OCTETS : write_text traduirait."""
        texte = fichier(entree(**self.A), entree(**self.B))
        octets = texte.replace(self.CRLF, chr(10)).replace(chr(10), self.CRLF)
        octets = octets.encode("utf-8")
        with open(banc.d / "RETEX-skills.md", "wb") as f:
            f.write(octets)
        return octets

    def _relire(self, banc):
        with open(banc.d / "RETEX-skills.md", "rb") as f:
            return f.read()

    def test_les_fins_de_ligne_du_partenaire_sont_preservees(self):
        """TOMBE avant correctif : 24 CRLF avant, 0 apres.

        `read_text()` traduit les CRLF en LF a la LECTURE ; `newline=""` a
        l ecriture n empeche que la traduction de SORTIE et ne restitue rien. Les
        quatre RETEX du workspace et le gabarit livre sont tous en CRLF : le defaut
        se declenchait au premier doublon reel.
        """
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(d)
            avant = self._ecrire_crlf(banc)
            banc.run()
            apres = self._relire(banc)
            self.assertGreater(avant.count(b'\r\n'), 0, "fixture sans CRLF : le cas ne mesure rien")
            self.assertEqual(
                apres.count(b'\r\n'),
                avant.count(b'\r\n'),
                "le journal du partenaire a change de fins de ligne")
            self.assertEqual(
                apres.replace(b'\r\n', b'').count(b'\n'), 0,
                "des fins de ligne LF isolees sont apparues")

    def test_le_fichier_est_intact_octet_a_octet_hors_identifiant(self):
        """TOMBE avant correctif : une ligne vide disparaissait par entree.

        `HEADER_FICHIER_RE` finissait par `\\s*$`, et `\\s` contient le saut de ligne :
        le motif consommait le CRLF suivant le titre, que la reecriture ne
        restituait pas. Le fichier restait reparsable -- donc invisible aux autres
        cas -- mais le journal du collaborateur perdait une ligne a chaque passage.
        """
        with tempfile.TemporaryDirectory() as d:
            banc = _BancDePush(d)
            avant = self._ecrire_crlf(banc)
            code, sortie, _ = banc.run()
            self.assertEqual(code, 0, sortie)
            renum = sortie.get("renumerotations") or []
            self.assertEqual(len(renum), 1, "une seule entree devait etre renumerotee : %s" % renum)
            nouveau = renum[0]["nouveau"]
            attendu = avant.replace(
                ("### R-024 -- 2026-08-21").encode("utf-8"),
                ("### %s -- 2026-08-21" % nouveau).encode("utf-8"))
            self.assertEqual(self._relire(banc), attendu,
                             "le fichier a change au-dela du seul identifiant")


class TestOctetNonDecodable(unittest.TestCase):
    """Un seul octet corrompu bloquait tout un workspace, sans rien d'exploitable.

    Cas mesure : sur 66 535 octets, UN `0xE9` latin-1 isole, dans un fichier par ailleurs
    en UTF-8 valide portant deja 7 sequences multi-octets correctes. Le message natif --
    `'utf-8' codec can't decode byte 0xe9 in position 7993` -- est exact et inexploitable :
    il a fallu un diagnostic octet par octet. Le piege etait de conclure « fichier
    latin-1 » et de tout reencoder, ce qui aurait double l'encodage des 7 sequences saines.
    """

    def _fichier_avec_un_octet_corrompu(self):
        """Un fichier UTF-8 VALIDE, plus un seul octet latin-1 isole."""
        tete = (
            "# RETEX\n\n"
            "## R-001 -- 2026-01-01 -- Entree de reference\n\n"
            "- **Description** : entree saine.\n"
        ).encode("utf-8")
        saines = ("é" * 5).encode("utf-8")          # 5 sequences multi-octets valides
        corrompu = b"- **Note** : OK apres r" + bytes([0xE9]) + b"alignement manuel.\n"
        d = Path(tempfile.mkdtemp(prefix="octet_"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)       # rien ne reste dans %TEMP%
        p = d / "RETEX-skills.md"
        p.write_bytes(tete + b"- **Accents** : " + saines + b"\n" + corrompu)
        return p

    def test_le_message_dit_ou_quoi_et_comment_corriger(self):
        p = self._fichier_avec_un_octet_corrompu()
        r = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
             "--retex-file", str(p)],
            capture_output=True)
        err = r.stderr.decode("utf-8", "replace")
        # Le parsing ne s'arrete PLUS : un octet corrompu bloquait tout un workspace.
        # Code 0, les entrees sont rendues, et le diagnostic passe en avertissement.
        self.assertEqual(r.returncode, 0, err)
        sortie = json.loads(r.stdout.decode("utf-8"))
        self.assertTrue(sortie["entries"],
                        "aucune entree rendue : le parsing s'est arrete sur l'octet")
        self.assertTrue(any("non decodable" in w for w in sortie["warnings"]),
                        "le diagnostic n'est pas remonte en avertissement")
        for attendu, pourquoi in (
                ("0xe9", "l'octet fautif n'est pas nomme"),
                ("position", "la position n'est pas donnee"),
                ("contexte", "le texte autour n'est pas montre -- on ne peut pas viser"),
                ("sequence(s) UTF-8 valide(s)", "rien n'interdit le reencodage global"),
                ("0xC3 0xA9", "la correction chirurgicale n'est pas donnee")):
            self.assertIn(attendu.lower(), err.lower(), "%s : %s" % (pourquoi, err))

    def test_le_compte_de_sequences_saines_est_exact(self):
        """C'est ce chiffre qui interdit le reencodage global : s'il est faux, le conseil
        qu'il porte l'est aussi."""
        p = self._fichier_avec_un_octet_corrompu()
        r = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
             "--retex-file", str(p)],
            capture_output=True)
        err = r.stderr.decode("utf-8", "replace")
        self.assertIn("5 sequence(s) UTF-8 valide(s)", err,
                      "le compte de sequences saines ne correspond pas au fichier : %s" % err)

    def _avertissement(self, octets, prefixe):
        d = Path(tempfile.mkdtemp(prefix=prefixe))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)       # rien ne reste dans %TEMP%
        p = d / "RETEX-skills.md"
        p.write_bytes(octets)
        r = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
             "--retex-file", str(p)],
            capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        sortie = json.loads(r.stdout.decode("utf-8"))
        self.assertTrue(sortie["entries"], "aucune entree rendue")
        return r.stderr.decode("utf-8", "replace")

    def test_aucune_sequence_valide_le_conseil_n_interdit_plus_le_reencodage(self):
        """Un RETEX entierement en cp1252 : aucune sequence UTF-8 a doubler. Le conseil
        « ne PAS reencoder » et « ce seul octet » y etaient faux -- le fichier porte quatre
        octets fautifs, et rien qu'un reencodage global puisse abimer."""
        texte = ("# RETEX\n\n## R-003 -- 2026-01-01 -- Entrée cp1252\n\n"
                 "- **Description** : réalisée à la main.\n")
        err = self._avertissement(texte.encode("cp1252"), "cp1252_")
        self.assertIn("aucune sequence UTF-8 valide", err, err)
        self.assertNotIn("ne PAS le reencoder", err, "conseil contraire au compte : %s" % err)
        self.assertNotIn("ce seul octet", err, "quatre octets fautifs, pas un : %s" % err)
        self.assertIn("4 position(s) non decodable(s)", err, err)

    def test_plusieurs_octets_fautifs_tous_nommes(self):
        """Des sequences valides ET trois octets fautifs : on corrige chacun, donc chacun est
        nomme ; « ce seul octet » ne convient plus."""
        tete = ("# RETEX\n\n## R-004 -- 2026-01-01 -- Entree\n\n"
                "- **Description** : " + "é" * 5 + "\n").encode("utf-8")
        queue = b"- **Note** : a" + bytes([0xE9]) + b"b" + bytes([0xE8]) + b"c" + bytes([0xE0]) + b"\n"
        octets = tete + queue
        attendues = [i for i, o in enumerate(octets) if o in (0xE9, 0xE8, 0xE0)
                     and i >= len(tete)]
        err = self._avertissement(octets, "trois_")
        self.assertIn("5 sequence(s) UTF-8 valide(s)", err, err)
        self.assertIn("ne PAS le reencoder", err, err)
        self.assertIn("chacun de ces 3 octets", err, err)
        self.assertNotIn("ce seul octet", err, err)
        self.assertIn("3 position(s) non decodable(s) : %s" % ", ".join(map(str, attendues)), err, err)

    def test_le_message_ne_depend_pas_de_l_encodage_de_la_console(self):
        """Le contexte est rendu en ASCII pur. Sinon le message qui parle d'un octet
        indecodable echouerait a s'afficher pour exactement la meme raison : stderr est en
        cp1252 sur un poste Windows."""
        p = self._fichier_avec_un_octet_corrompu()
        r = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
             "--retex-file", str(p)],
            capture_output=True)
        brut = r.stderr
        self.assertTrue(all(o < 128 for o in brut),
                        "le message porte des octets non-ASCII : il peut echouer a "
                        "s'afficher sur la console qui a produit le defaut")

    def test_un_fichier_sain_n_est_pas_touche(self):
        """Le garde-fou ne doit rien changer au chemin normal."""
        d = Path(tempfile.mkdtemp(prefix="sain_"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)       # rien ne reste dans %TEMP%
        p = d / "RETEX-skills.md"
        p.write_text("# RETEX\n\n## R-002 -- 2026-01-01 -- Entree saine\n\n"
                     "- **Description** : accentuee, realisee.\n".replace("e :", "é :"),
                     encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "parse_retex_entries.py"),
             "--retex-file", str(p)],
            capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        entrees = json.loads(r.stdout.decode("utf-8"))
        self.assertTrue(entrees, "le fichier sain ne rend plus d'entree")


if __name__ == "__main__":
    # Meme garde que les suites soeurs : une console Windows en cp1252 leve
    # UnicodeEncodeError des qu'une sortie porte un caractere hors de sa page de codes.
    # La suite est ecrite en ASCII, mais elle imprime des extraits de fichiers RETEX
    # qui, eux, ne le sont pas.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
