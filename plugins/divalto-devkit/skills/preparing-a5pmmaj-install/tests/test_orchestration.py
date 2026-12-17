#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de l'orchestration de `checking-sql-migration-overloads` par ce skill (etape 2 bis).

L'etape est une orchestration au niveau du SKILL.md : Claude invoque l'autre skill, aucun script
de celui-ci n'est appele. Un script ne peut donc pas l'executer ; ces cas gardent ce que le texte
doit dire pour qu'elle soit suivie correctement :

- **La description** (cas 1) annonce la verification des scripts SQL et ne dit plus le contraire.
- **L'entree manquante** (cas 2) : les scripts `.sql` sont dans les objets du pack FINAL, que le
  checkpoint 1 doit faire valider.
- **L'etape et son checkpoint** (cas 3) : place juste apres le cheminement, entrees transmises,
  controles de l'autre skill conserves (dry-run puis `--apply`), controle croise des versions.
- **Le passage a running-a5pmmaj-migration** (cas 4) : les scripts corriges restent dans
  `sql-corriges` et entrent dans les implicites de migration par `--impl-sql-corriges` ; si le
  skill voisin est present, l'option doit y exister (sinon le texte promet une option fantome).

Lancer :
    py <skill>/tests/test_orchestration.py
"""
import io
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
VOISIN = os.path.join(os.path.dirname(SKILL), "running-a5pmmaj-migration", "scripts", "setup_migration_dir.py")


def lire(p):
    with io.open(p, encoding="utf-8") as fh:
        return fh.read()


def plat(texte):
    return " ".join(re.sub(r"\n[ \t]*>", "\n", texte).split())


class TestOrchestration(unittest.TestCase):
    def setUp(self):
        self.t = lire(SKILL_MD)
        self.p = plat(self.t)

    def test_1_description(self):
        d = " ".join(re.search(r"^description: >\s*\n(.*?)\n---", self.t, re.S | re.M).group(1).split())
        self.assertLessEqual(len(d), 1024)
        self.assertIn("Fait verifier et corriger les scripts SQL du pack par checking-sql-migration-overloads", d)
        self.assertNotIn("ne corrige pas les scripts SQL", d)

    def test_2_objets_du_pack_final_au_checkpoint_1(self):
        self.assertRegex(self.t, r"\n\| Objets du pack final \(scripts `\.sql`\) \|")
        self.assertIn("CHECKPOINT 1 -- Faire valider ces sept parametres", self.p)

    def test_3_etape_2_bis(self):
        i2 = self.t.index("### Etape 2 -- Cheminement")
        ib = self.t.index("### Etape 2 bis -- Scripts SQL du pack")
        i3 = self.t.index("### Etape 3 -- Matrice de compatibilite")
        self.assertTrue(i2 < ib < i3, "l'etape 2 bis se place entre le cheminement et la matrice")
        etape = plat(self.t[ib:i3])
        self.assertIn("Invoquer le skill **`checking-sql-migration-overloads`**", etape)
        self.assertIn("dry-run puis `--apply`", etape)
        for entree in ("| Dossier `erpdivalto` (`installationSql.txt`) | `<install_dir>` |",
                       "| Objets std de la version finale | objets du pack final (checkpoint 1) |",
                       "| Dico de surcharge | `<projet>\\fichiers`, le dossier entier |"):
            self.assertIn(entree, etape)
        self.assertIn("`versions_to_pass` de son `plan.json` doit etre la ligne `versions=` de l'etape 2", etape)
        self.assertIn("CHECKPOINT 2 bis", etape)
        self.assertIn("`--apply` seulement apres accord", etape)

    def test_4_passage_a_running(self):
        self.assertIn("ils restent dans `<projet>\\out\\migration\\sql-corriges\\`", self.p)
        self.assertIn("--impl-sql-corriges", self.p)
        sorties = plat(self.t[self.t.index("### Sorties a transmettre"):self.t.index("## Scripts disponibles")])
        self.assertIn("/specifs/<projet>/out/migration/sql-corriges/", sorties)
        if os.path.isfile(VOISIN):
            self.assertIn('"--impl-sql-corriges"', lire(VOISIN),
                          "le texte promet une option que running-a5pmmaj-migration n'a pas")


if __name__ == "__main__":
    unittest.main(verbosity=2)
