#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le lecteur de demandes : ce que le partenaire colle, et ce qu'il en recoit.

Chaque cas rejoue une situation vecue (issue citee) :

- #696 : une apostrophe d'elision (« l'ecran », « n'est ») etait prise pour un guillemet.
  Le message d'erreur rendu etait un fragment de phrase, et il masquait le besoin de
  demander le message exact.
- #564 : les regles de gestion `RG1 :` d'une user story etaient perdues sans signal.
- #890 : la reference d'une carte, collee a la place de son texte, etait analysee comme
  une demande -- mots-cles « https », « local », analyse partie sur rien.

Les cas de refus passent par la commande (`_cli`), comme le partenaire.

Lancer, depuis le dossier du skill :
    py -m unittest discover -s tests -t .
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
SCRIPT = os.path.join(SCRIPTS, "parse_request.py")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import parse_request  # noqa: E402


def lancer(texte, *args):
    octets = texte if isinstance(texte, bytes) else texte.encode("utf-8")
    # Sans PYTHONIOENCODING ni PYTHONUTF8 : un poste qui les pose masquerait une lecture de
    # stdin dans l'encodage du poste, et le cas des accents ne pourrait plus echouer.
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    r = subprocess.run([sys.executable, "-B", SCRIPT] + list(args), input=octets,
                       capture_output=True, env=env)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


class MessageErreur(unittest.TestCase):

    def test_elision_n_ouvre_pas_un_message(self):
        """#696 : sans message cite, rien n'est invente -- le besoin de le demander est leve."""
        d = parse_request.parse(
            "Anomalie a la validation de la commande : le client signale que l'ecran de "
            "saisie d'une commande se bloque, l'article n'est pas disponible.")
        self.assertEqual(d["type"], "ticket")
        self.assertIsNone(d["message_erreur"], "fragment de phrase pris pour un message")
        self.assertTrue(d["needs_clarification"])

    def test_message_entre_guillemets_francais(self):
        """#696 : le message cite entre « » est lu, apostrophes d'elision autour comprises."""
        d = parse_request.parse(
            "Anomalie : l'ecran affiche « Article inexistant dans le depot » a la validation.")
        self.assertEqual(d["message_erreur"], "Article inexistant dans le depot")
        self.assertFalse(d["needs_clarification"])

    def test_apostrophe_isolee_reste_un_guillemet(self):
        """Decision : une apostrophe qui n'est collee a aucune lettre cite encore un message."""
        d = parse_request.parse("Anomalie : message 'Quantite negative interdite' a la saisie.")
        self.assertEqual(d["message_erreur"], "Quantite negative interdite")

    def test_elision_ne_ferme_pas_un_message(self):
        """#696 : l'apostrophe de « l'article » ne ferme pas le message ouvert plus tot."""
        d = parse_request.parse("Anomalie : le message 'Stock insuffisant pour l'article' s'affiche.")
        self.assertIsNone(d["message_erreur"], "fragment de phrase pris pour un message")

    def test_le_mot_erreur_sans_deux_points_n_ouvre_pas_un_message(self):
        """#696 : « une erreur dans la roue crantee, ... » n'est pas un message cite."""
        d = parse_request.parse("Bug : une erreur dans la roue crantee, la classe n'est pas "
                                "disponible pour l'article")
        self.assertIsNone(d["message_erreur"])
        self.assertTrue(d["needs_clarification"])
        self.assertEqual(parse_request.parse("Anomalie : message d'erreur : Stock insuffisant")
                         ["message_erreur"], "Stock insuffisant")

    def test_guillemets_droits_avant_le_libelle_d_un_bouton(self):
        """Decision : « » encadre aussi un libelle de bouton ; le message entre "" passe d'abord."""
        d = parse_request.parse('Anomalie : en cliquant sur « Valider la commande » le message '
                                '"Stock insuffisant pour cet article" apparait.')
        self.assertEqual(d["message_erreur"], "Stock insuffisant pour cet article")

    def test_message_accentue_par_la_commande(self):
        """Le texte d'un tube est lu en UTF-8 : il etait lu dans l'encodage du poste, et
        « dépôt » arrivait altere."""
        rc, sortie, _err = lancer("Anomalie : l'ecran affiche « Article inexistant dans le dépôt ».")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(sortie)["message_erreur"], "Article inexistant dans le dépôt")


class ReglesDeGestion(unittest.TestCase):

    US = ("En tant que gestionnaire, je veux saisir la famille sur la fiche client.\n"
          "RG1 : la famille est obligatoire\n"
          "RG2 : si Bloque vaut Oui, la saisie est refusee\n")

    def test_regles_gardees_avec_leur_numero(self):
        """#564 : chaque regle arrive au CP1, numerotee -- elle n'est pas un critere."""
        d = parse_request.parse(self.US)
        self.assertEqual(d["type"], "feature")
        self.assertEqual(d["ca_detectes"], ["RG1 : la famille est obligatoire",
                                            "RG2 : si Bloque vaut Oui, la saisie est refusee"])

    def test_regles_sur_une_meme_ligne_et_apres_les_criteres(self):
        d = parse_request.parse("En tant que vendeur, je veux un controle.\n"
                                "CA1 : le controle bloque la saisie\n"
                                "RG1 : stock positif. RG2 : depot actif\n")
        self.assertEqual(d["ca_detectes"], ["le controle bloque la saisie",
                                            "RG1 : stock positif.", "RG2 : depot actif"])

    def test_regles_apres_une_section_de_criteres_a_puces(self):
        """#564 : le format le plus courant -- une section a puces, puis les regles."""
        d = parse_request.parse("En tant que vendeur, je veux un controle.\n"
                                "Criteres d'acceptation :\n- la saisie est bloquee\n"
                                "- RG1 : stock positif\nrg-2 : depot actif\n")
        self.assertEqual(d["ca_detectes"], ["la saisie est bloquee", "RG1 : stock positif",
                                            "RG2 : depot actif"])

    def test_regles_en_liste_sur_une_ligne(self):
        """#564 : une liste de regles sur une ligne -- une perte partielle ne se voit pas au CP1."""
        for texte in ("Regles de gestion : RG1 : stock positif ; RG2 : depot actif",
                      "RG1 : stock positif, RG2 : depot actif",
                      "Un controle (RG1 : stock positif) et (RG2 : depot actif)."):
            self.assertEqual(parse_request._regles(texte),
                             ["RG1 : stock positif", "RG2 : depot actif"], texte)
        self.assertEqual(parse_request._regles("\N{BULLET} RG1 : puce ronde\n**RG2** : en gras\n1. RG3 : numerotee"),
                         ["RG1 : puce ronde", "RG2 : en gras", "RG3 : numerotee"])

    def test_regle_dont_le_texte_est_sur_la_ligne_suivante(self):
        """#564 : « RG1 : » seul sur sa ligne -- la regle etait perdue sans signal."""
        d = parse_request.parse("En tant que gestionnaire, je veux saisir la famille.\n"
                                "RG1 :\nla famille est obligatoire\nRG2 : depot actif\n")
        self.assertEqual(d["ca_detectes"], ["RG1 : la famille est obligatoire", "RG2 : depot actif"])
        self.assertEqual(parse_request._regles("RG1 :\n- la famille est obligatoire"),
                         ["RG1 : la famille est obligatoire"])

    def test_regle_vide_n_emprunte_ni_critere_ni_titre(self):
        """Une regle sans texte reste visible et vide : prendre la ligne suivante quand elle
        ouvre un critere ou une section inventait une regle, ou doublait un critere."""
        us = "En tant que gestionnaire, je veux un controle.\nRG1 :\n"
        self.assertEqual(parse_request.parse(us + "CA1 : la saisie est bloquee\n")["ca_detectes"],
                         ["la saisie est bloquee", "RG1 :"])
        self.assertEqual(parse_request.parse(us + "Criteres d'acceptation :\n- la saisie est bloquee\n")
                         ["ca_detectes"], ["la saisie est bloquee", "RG1 :"])
        self.assertEqual(parse_request._regles("RG1 :\nRG2 : depot actif"), ["RG1 :", "RG2 : depot actif"])
        # Dans une liste a puces, la puce suivante est une soeur : le critere sortait en double.
        self.assertEqual(parse_request.parse(
            "En tant que vendeur, je veux un controle.\nCriteres d'acceptation :\n"
            "- a est fait\n- RG1 :\n- b est fait\n")["ca_detectes"], ["a est fait", "RG1 :", "b est fait"])

    def test_parentheses_imbriquees_et_gras_ferme_apres_les_deux_points(self):
        self.assertEqual(parse_request._regles("Un controle (RG1 : stock (hors depot) positif) est requis"),
                         ["RG1 : stock (hors depot) positif"])
        self.assertEqual(parse_request._regles("**RG1 :** stock positif"), ["RG1 : stock positif"])

    def test_regle_citee_dans_une_phrase_n_est_pas_une_regle(self):
        d = parse_request.parse("En tant que vendeur, je veux un controle comme la RG3 : deja livree.\n"
                                "CA1 : la saisie est bloquee\n")
        self.assertEqual(d["ca_detectes"], ["la saisie est bloquee"])


class EntreeNonTexte(unittest.TestCase):

    def test_reference_de_carte_refusee(self):
        """#890 : adresse ou numero seul -> code 2, et le message demande le texte."""
        for entree in ("https://dev.azure.com/org/projet/_workitems/edit/56",
                       "  https://exemple.local/carte/56  \n", "#56", "DMS-12345", "dms-12345",
                       "#56 https://exemple.local/carte/56", "<https://exemple.local/c/56>",
                       "trello.com/c/AbCd12/56", "\ufeffhttps://exemple.local/carte/56"):
            rc, sortie, err = lancer(entree)
            self.assertEqual(rc, 2, "accepte : %r" % entree)
            self.assertEqual(sortie, "")
            d = json.loads(err)
            self.assertEqual((d["error"], d["nature"]), ("input_not_text", "reference"), entree)
            self.assertIn("Demander au collaborateur le texte", d["message"])

    def test_contenu_brut_json_refuse(self):
        for entree in ('{"id": 56, "fields": {"System.Title": "Famille client"}}', '[{"id": 56}]'):
            rc, _sortie, err = lancer(entree)
            self.assertEqual(rc, 2, entree)
            self.assertEqual(json.loads(err)["nature"], "document_json")

    def test_fichier_avec_bom_refuse_par_l_option_input(self):
        """Un fichier ecrit par PowerShell commence par un BOM : il masquait la reference."""
        import tempfile
        with tempfile.TemporaryDirectory(prefix="zz890_") as d:
            f = os.path.join(d, "demande.txt")
            with open(f, "w", encoding="utf-8-sig", newline="\r\n") as h:
                h.write("#56\n")
            rc, _sortie, err = lancer(b"", "--input", f)
        self.assertEqual((rc, json.loads(err)["error"]), (2, "input_not_text"))

    def test_fichier_utf16_lu_et_non_pris_pour_du_texte(self):
        """`Out-File` de PowerShell 5.1 ecrit en UTF-16 : lu en cp1252, il donnait une analyse
        de charabia sans erreur, et une adresse de carte n'etait plus refusee."""
        import tempfile
        with tempfile.TemporaryDirectory(prefix="zz890_") as d:
            f = os.path.join(d, "demande.txt")
            with open(f, "w", encoding="utf-16") as h:
                h.write("https://exemple.local/carte/56\n")
            rc_ref, _s, err = lancer(b"", "--input", f)
            with open(f, "w", encoding="utf-16") as h:
                h.write("Anomalie : le zoom article plante\n")
            rc_txt, sortie, _e = lancer(b"", "--input", f)
        self.assertEqual((rc_ref, json.loads(err)["nature"]), (2, "reference"))
        self.assertEqual(rc_txt, 0)
        self.assertEqual(json.loads(sortie)["titre"], "Anomalie : le zoom article plante")
        # Sans BOM, de l'UTF-16 se lit comme de l'UTF-8 truffe d'octets nuls : refuse, pas analyse.
        rc_nul, _s, err = lancer("Anomalie : le zoom article plante".encode("utf-16-le"))
        self.assertEqual((rc_nul, json.loads(err)["nature"]), (2, "encodage"))

    def test_mot_suivi_d_un_numero_n_est_pas_une_reference(self):
        """Decision : « Erreur 500 » est parse, pas refuse comme une carte ; la precision est demandee."""
        for entree in ("Erreur 500", "Carte 56"):
            rc, sortie, _err = lancer(entree)
            self.assertEqual(rc, 0, entree)
            self.assertTrue(json.loads(sortie)["needs_clarification"], entree)

    def test_texte_qui_cite_une_adresse_accepte(self):
        """Decision : seule une entree faite UNIQUEMENT d'une reference est refusee."""
        rc, sortie, _err = lancer("En tant que vendeur, je veux un controle de stock "
                                  "(maquette : https://exemple.local/m/3).\n"
                                  "CA1 : la saisie est bloquee si le stock est negatif\n")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(sortie)["ca_detectes"],
                         ["la saisie est bloquee si le stock est negatif"])


if __name__ == "__main__":
    unittest.main()
