# Tests — `reviewing-erp-doc`

Tests **exécutables** des détecteurs et de l'assemblage du skill. **Aucun ERP, aucune
base SQL** : les quatre détecteurs consomment un IR en JSON, et la fixture en fournit un
vrai. L'assemblage (`build_review.py`) exige Jinja2, déclaré dans le `requirements.txt`
du plugin.

## Lancer

```
py reviewing-erp-doc/tests/run_all.py
```

…ou une suite à la fois :

```
py reviewing-erp-doc/tests/test_detecteurs.py
py reviewing-erp-doc/tests/test_e4_heuristiques.py
py reviewing-erp-doc/tests/test_fenetres_unions.py
py reviewing-erp-doc/tests/test_index_et_casse.py
py reviewing-erp-doc/tests/test_decoupage_lignes.py
py reviewing-erp-doc/tests/test_build_review.py
```

## Les suites

| Suite | Cas | Ce qu'elle mesure |
|-------|-----|-------------------|
| `test_detecteurs.py` | 8 | E1, E3, E4 et le batch E2 sur le **cas d'exemple livré** en entier |
| `test_e4_heuristiques.py` | 9 | chaque règle de E4 séparément, sur l'entrée minimale qui la déclenche |
| `test_fenetres_unions.py` | 5 | E3 sur une table à fenêtre `TableInsere=` et à `[UNION]` : les champs de la table insérée sont confrontés au livrable (casse ignorée, fenêtre dans la fenêtre), une fenêtre non résolue remonte en info, un membre d'union est à sa position absolue, une table sans `[CHAMPS]` n'emprunte pas ceux de la suivante |
| `test_index_et_casse.py` | 8 | E3 sur un livrable aux noms SQL en majuscules (table, champs, index et socle audit compares sans la casse), les index lus dans `[INDEXL]` plutôt que dans le premier `[INDEX]` du fichier, les regroupements `[CHAMPR]` et les tableaux confrontés sous les colonnes de la base (zone `U<table>` et `Filler` exclus), et la justification par mot entier |
| `test_decoupage_lignes.py` | 1 | la ligne d'un zoom ne bouge pas avec un 0x85 au-dessus (`splitlines()` coupait sur cet octet, #746) |
| `test_build_review.py` | 5 | l'assemblage sur les détections du cas d'exemple (10 items), le refus d'un `.detect_eN.json` absent (exit 2, aucun rapport), le libellé E4 du rapport, et les commandes du `SKILL.md` et de `reference/exemple-de-cas.md` confrontées aux options de leur script : options existantes, obligatoires présentes, chemins résolus depuis le répertoire des skills, et l'étape 8 qui lit exactement les fichiers écrits par les étapes 1 à 6 |

## La fixture

`fixtures/ir-fixture-simple.json` est le **vrai IR** produit par `ingest_deliverable.py`
sur `test_fixtures/fixture-simple`. Trois champs ont été neutralisés : `deliverable_root`
et le `source_file` des deux entités (qui portaient un chemin de poste), et `generated_at`.
Aucun détecteur ne lit `source_file`.

Les valeurs attendues des assertions ont été **mesurées** en lançant les détecteurs, pas
déduites de ce que les règles devraient trouver : `OKK.yaml`, l'entité bien sourcée, n'est
pas exempte de détections (E3 en signale deux et E4 un).

## Ce que le cas d'exemple démontre réellement

| | `BAD.yaml` | `OKK.yaml` |
|---|---|---|
| **E1** affirmations non sourcées | **6 erreurs** | 0 |
| **E3** omissions structurelles | 1 info (aucun `.dhsd` ne lui correspond) | **2 erreurs** (un champ et un index déclarés dans `Gttokk.dhsd`, absents du livrable) |
| **E4** contradictions | 0 | **1 warning** (`AnnulFl` déclaré `C20` pour un suffixe `Fl`) |
| **batch E2** | — | 6 citations, 5 résolues, 1 source absente |

La leçon que les assertions gardent : **un livrable peut satisfaire la règle de citation
et rester structurellement incomplet.** `OKK` est muet sur E1 et parle sur E3 et E4.

## Ce qui n'est pas couvert, et pourquoi

`ingest_deliverable.py` exige **`pyyaml`** (prérequis du `SKILL.md`) : sans elle, le
script s'arrête à l'import avec un message explicite. Les cinq autres CLI sont couvertes
ici : `build_review.py` exige Jinja2, les quatre détecteurs sont en bibliothèque standard.
Les commandes de l'ingestion sont confrontées à ses options (`test_build_review.py`, lues
dans le source), pas exécutées.

Couvrir l'ingestion demande donc `py -m pip install pyyaml`, et ce serait la couverture à
ajouter en premier : c'est le premier maillon du pipeline, et le seul à lire le livrable.
