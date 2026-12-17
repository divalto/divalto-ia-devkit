# Strategie de cross-check par categorie

Comment chaque detecteur confronte le livrable de documentation aux sources de verite.

## Sommaire

- [Sources de verite par categorie](#sources-de-verite-par-categorie)
- [E1 : regex sur les YAML d'entite](#e1--regex-sur-les-yaml-dentite)
- [E2 : evaluation LLM par paires narratif/contexte](#e2--evaluation-llm-par-paires-narratifcontexte)
- [E3 : diff structurel sources vs livrable](#e3--diff-structurel-sources-vs-livrable)
- [E4 : confrontation au referentiel DIVA](#e4--confrontation-au-referentiel-diva)
- [Ordre d'execution et parallelisme](#ordre-dexecution-et-parallelisme)

---

## Sources de verite par categorie

| Categorie | Source confrontee | Mode de confrontation |
|-----------|-------------------|------------------------|
| E1 | Livrable lui-meme (auto-verification) | Regex sur les YAML d'entite |
| E2 | Sources du standard autour des citations | Extraction contexte 20 lignes + jugement LLM |
| E3 | Dictionnaires `.dhsd` (champs et index de la table) | Re-parsing + diff des noms |
| E4 | Taxonomie des suffixes + table des prefixes de domaine, **livrees** | 2 heuristiques regex (voir referentiel-e4.md) |

Principe commun : **chaque detection doit etre ancree**. Un item remonte porte systematiquement :

- `yaml_path` -- ou l'affirmation vit dans le livrable (ex: `business.role` sur `entity/CLI.yaml`)
- `source_ref` -- ou la verite vit (ex: `Gttcli.dhsd:87`, ou `<référentiel dictionnaire>:section 3`, ou `<aucune>` pour E1)
- `challenge` -- phrase courte qui contraste les deux

---

## E1 : regex sur les YAML d'entite

### Inputs

- IR du livrable (sortie de `ingest_deliverable.py`)

### Algorithme

Pour chaque entite :
1. Pour chaque champ texte dans `business.*`, `schema.*`, `technical.*` :
   1. Si champ vide : ignorer
   2. Si champ contient une citation `fichier:ligne` valide (regex) : OK
   3. Si champ est couvert par un item de `meta.a_verifier` (correspondance sur le nom du champ) : OK
   4. Sinon : remonter en E1 erreur
2. Le `meta.a_verifier` couvre un champ si la mention du champ apparait litteralement dans le texte de l'item (matching insensible a la casse sur le nom YAML sans le prefixe).

### Regex de citation

```
([A-Za-z0-9_./\\-]+\.(dhsp|dhsq|dhsd|dhsf|dhop|sql|dll|md|py|js)):(\d+)
```

Note : les citations vers un fichier `.md` sont aussi acceptees, meme si moins frequentes dans un livrable de documentation.

### Limites

- Ne detecte pas les citations fantomes (citation syntaxiquement correcte mais pointant sur un fichier inexistant). Cas couvert par E2 (si LLM detecte l'incoherence) ou par un pre-check optionnel dans `ingest_deliverable.py`.

---

## E2 : evaluation LLM par paires narratif/contexte

### Inputs

- IR du livrable
- Chemin `{CHEMIN_ERP_STANDARD}`
- Parametre `--context-lines` (defaut 20)

### Algorithme

Etape A (deterministe, `prepare_misalign_batch.py`) :
1. Pour chaque affirmation sourcee (champ avec au moins une citation `fichier:ligne` valide) :
   1. Resoudre le chemin absolu de `<relatif>.<ext>` : premiere copie trouvee dans les lignes de `{CHEMIN_ERP_STANDARD}` (R-13 de `understanding-integrator-workspace`)
   2. Si le fichier n'existe pas : marquer l'entree comme `context_error: "source_not_found"`, continuer (l'item sera reporte en E2 avec severite `info` -- pas une erreur E1 puisque le format etait correct)
   3. Sinon extraire les 20 lignes centrees sur la ligne citee
2. Produire un batch JSON : une entree par paire {narratif, citation, context_source}.

Etape B (LLM, orchestree par Claude depuis le SKILL.md) :
Pour chaque entite (batch groupe par entite) :
1. Pour chaque paire `{narratif, context_source}` de l'entite :
   1. Evaluer strictement sur la base du `context_source` fourni
   2. Renvoyer : `align: oui|non|douteux`, `explication` (1-2 phrases), `extrait_contradictoire` (si `non`)
2. Agreger les reponses dans `.detect_e2.json`.

### Regles de jugement

- **Paraphrase large mais fidele** : `oui` -- ex: "Le client est une entite centrale" pour un code qui dit `Description = "Fichier central clients"` -> `oui`, ajout d'information minime et neutre
- **Ajout d'information non presente** : `non` -- ex: narratif qui cite un processus metier absent du code
- **Inversion logique** : `non` -- ex: narratif qui dit "actif si Bloque = 0" pour un code qui rejette `Bloque = 0`
- **Contexte trop court** : `douteux` -- le code cite ne suffit pas a trancher (< 5 lignes significatives)
- **Contexte ambigu** : `douteux` -- le code est interpretable de plusieurs facons

### Limites

- Couplage a la qualite du LLM : regressions possibles selon le modele.
- Pas de cache persistant entre deux executions : chaque passe re-evalue toutes les paires. Acceptable tant que le volume reste < 500 paires par module.
- **Hors scope** : detecter qu'une citation pointe un fichier qui existe mais un numero de ligne absurde (ex: ligne 999 d'un fichier de 300 lignes). Le script renverra un contexte vide ou tronque, Claude remontera `douteux`.

---

## E3 : diff structurel sources vs livrable

### Inputs

- IR du livrable
- Chemin `{CHEMIN_ERP_STANDARD}`

### Algorithme

Pour chaque entite, le dictionnaire `.dhsd` est celui que declare `technical.dictionary_source`, sinon `Gtt<code>.dhsd` ou `<code>dd.dhsd` sous `{CHEMIN_ERP_STANDARD}` ; la table est `schema.primary_table`, cherchee sans tenir compte de la casse.
1. **Champs** : re-parser le dictionnaire `.dhsd` de l'entite via `_dhsd_parser.py`. Extraire la liste des champs `{nom, position}` du `[CHAMPS]` de la table. Diff des noms avec `entity.technical.fields[]`.
   - Une fenetre `TableInsere=<table>,<position>,...` insere les champs d'une autre table : ils sont lus dans la table inseree (meme dictionnaire, casse ignoree, ses propres fenetres comprises) et confrontes comme les autres. Leur `excerpt_source` cite le chemin tel que la fenetre l'ecrit : pour `TmpBf`, dont la fenetre s'ecrit `TableInsere=bf`, une colonne `PINO` absente donne `TableInsere=bf -> [CHAMPS] Nom=FullPino... (colonne PiNo)`. Mesure sur les 27 dictionnaires du standard X.13 : 635 fenetres dans 634 tables, toutes resolues dans leur dictionnaire, 39 064 noms de champs ajoutes. Sur `TmpBf` a `TmpBl`, tables a fenetre presentes en base, les noms communs avec les colonnes SQL passent de 36 a 339.
   - Une fenetre dont la table est absente du dictionnaire, ou qui reboucle, remonte en `info` : ses champs ne sont pas confrontes.
   - Les membres d'une `[UNION]` de table ne sont pas confrontes (voir Limites). Le parseur les rend a leur position absolue (debut de l'union + position relative - 1 ; au standard X.13, les membres des 10 unions sont tous en position relative 1).
   - Une table sans `[CHAMPS]` (3 au standard X.13) ne declare aucun champ : le relecteur ne lui prete pas ceux de la table suivante.
2. **Indexes** : meme `.dhsd`. Un `[INDEX]` ne nomme pas sa table ; le lien est la table `[INDEXL]`, une ligne `Nom=<fichier>,<table>,<index>,0` par index. Extraire les noms d'index de la table. Diff avec `entity.technical.indexes[]`. Mesure sur le standard X.13 : 2 996 lignes `[INDEXL]`, toutes a 4 valeurs ; 1 353 tables ont au moins un index.

Les zooms (`.dhsf`) et les relations FK ne sont pas confrontes.

Pour chaque element present en source mais pas en livrable :
- Chercher une justification dans `meta.a_verifier` (le texte d'un item cite le nom de l'element en mot entier, casse ignoree)
- Si trouve : ignorer (le producteur a reconnu l'incertitude)
- Sinon : remonter en E3 erreur

### Regles de matching

- Comparaison insensible a la casse sur les noms de table, de champ et d'index : un livrable de `documenting-erp` porte les noms SQL, en majuscules (`TMPBF`, `NOTEOLD`, `INDEX_A`), le dictionnaire les noms Divalto (`TmpBf`, `NoteOld`, `Index_A`). Au standard X.13, 982 des 1 247 tables du dictionnaire presentes en base ne s'ecrivent pas en majuscules.
- Un champ est confronte sous les noms de colonne que la base lui donne ; il est couvert si le livrable porte son nom ou toutes ses colonnes. Regle mesuree sur le standard X.13 contre sa base :
  - un regroupement `[CHAMPR]` dont le 4e indicateur de `Flags=` vaut `o` devient les colonnes de ses membres (`FullPino` -> `PrefPiNo`, `PiNo`) ; a `n`, il reste une colonne (`ExoDDt`, `UserCrDh`) ;
  - un tableau devient une colonne par element, suffixee `_0001`..., `_00010001` pour deux dimensions (`Dim`, `Nature=8,3*3` -> `Dim_0001` a `Dim_0003`) ; un regroupement eclate le porte sur ses membres (`CoeMtTb` -> `CoeMt_0001`...) ;
  - une `[UNION]` dans un regroupement ne donne que son premier membre (`Rib` oui, `BBAN` non).
- La zone `U<table>` et le bourrage `Filler` ne sont jamais reportes : aucune colonne de la base ne porte ces noms.
- Les champs du socle audit canonique (`Ce`, `Ce1` a `Ce9`, `CeA` a `CeC`, `Dos`, `UserCr`, `UserMo`, `UserCrDh`, `UserMoDh`, `UserCrDt`, `UserMoDt`, `UserTrace`) ne sont pas reportes si absents, des que le livrable remplit `technical.audit_fields` : ils y sont resumes plutot qu'enumeres dans `technical.fields`.
- Une omission est justifiee par un item `meta.a_verifier` qui cite le nom en mot entier : « processes » ne justifie pas `Process`.

### Mesure contre la base

Livrable miroir de la base X.13 de reference (colonnes et index SQL, `audit_fields` calcule comme `documenting-erp`), sur les 1 246 couples (dictionnaire, table) presents en base (`a5dd:Calendrier` ecarte : la table `CALENDRIER` de la base est un homonyme sans colonne commune) :
- 1 238 couples sortent sans aucune omission de champ ;
- 32 551 des 32 602 colonnes hors socle audit sont signalees si on les retire du livrable.

### Limites

Ce qu'E3 ne voit pas, ou voit a tort, mesure sur la meme base :
- **Membres d'une `[UNION]` de table** : non confrontes. La base n'en garde pas toujours une colonne (`PPtCatDet` : `Categorie` oui, `ContratTyp` non). Une colonne qui en vient n'est pas signalee si elle manque.
- **Colonnes que le dictionnaire ne declare pas** (colonnes ajoutees en base) : jamais signalees, E3 part du dictionnaire.
- **Champs du dictionnaire absents de la base** : signales sur un livrable tire de la base. Mesure : 8 couples (`mofdd:Tva` et 7 tables de `pvfdd`).
- **Index** : 114 index declares dans `[INDEXL]` (34 tables) n'ont pas d'index de ce nom en base (`CLI` : `Index_A` et `Index_D`). Un livrable tire de la base les omet et E3 les signale.
- **Table homonyme** : une table de la base peut porter le nom d'une table du dictionnaire sans etre la meme. `a5dd:Calendrier` et la table `CALENDRIER` de la base (calendrier decisionnel) n'ont aucune colonne commune : une entite `CALENDRIER` tiree de la base recoit 55 fausses omissions.

---

## E4 : confrontation au referentiel DIVA

### Inputs

- IR du livrable
- Rien d'autre : les deux tables de reference sont livrees avec le skill

### Algorithme

Etape 1 : charger la table des prefixes de domaine depuis [prefixes-domaine.md](prefixes-domaine.md). La taxonomie des suffixes est dans le script (voir [referentiel-e4.md](referentiel-e4.md) pour le pourquoi).

Etape 2 : pour chaque entite, appliquer les heuristiques :

| Heuristique | Verification | Source referentiel |
|-------------|--------------|---------------------|
| Nature d'un champ coherente avec son suffixe | Le suffixe du nom YAML declare doit cadrer avec la Nature declaree | `managing-diva-dictionaries`, page `reference/taxonomie-suffixes.md` |
| Prefixe d'entite coherent avec son domaine | Le prefixe du fichier source (gtt*, cct*, gat*...) doit cadrer avec le domaine declare | [prefixes-domaine.md](prefixes-domaine.md) |

Etape 3 : si la table des prefixes est illisible, H5 se tait et un `warning_global` le dit. La page est livree avec le skill : son absence signale une installation incomplete, pas un environnement normal.

### Regles strictes

- **Jamais de modification d'une page de reference** : seulement lecture + signalement
- **Toujours severite `warning`** : le referentiel peut etre obsolete, un ecart n'est pas automatiquement une erreur
- **Citation des deux cotes** dans le rapport : extrait livrable + extrait referentiel (`fichier:ligne` ou `fichier:section`)

### Limites

- Le corpus est **fige** : les heuristiques sont codees en dur dans le script. Enrichissement manuel requis a chaque ajout de regle dans le referentiel.
- **Dependance au format** de [prefixes-domaine.md](prefixes-domaine.md) : si la table change de colonnes, H5 se tait au lieu de crier. Prevoir des tests de non-regression sur le corpus (couverts par `evals.json`).

---

## Ordre d'execution et parallelisme

Sequence dans le SKILL.md : E1 -> E3 -> E4 -> E2 (etapes 2 a 6).

Rationale :
- E1, E3, E4 sont deterministes et peu couteux -> les passer en premier
- E2 est LLM-driven et le plus couteux -> en dernier
- Si le livrable est massivement non source (scenario 3 de la recette), E1 remonte beaucoup d'erreurs et E2 a peu de citations a evaluer : bon ordre

Parallelisation possible entre E1 / E3 / E4 (detecteurs independants), mais hors scope v1 (sequence simple, plus facile a debuguer).
