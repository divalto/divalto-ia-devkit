---
name: managing-diva-dictionaries
description: >
  Ajoute une table complete dans un dictionnaire Divalto (.dhsd) en generant les 5 zones
  obligatoires : [CHAMP] (declaration des champs), [TABLE] (structure avec positions calculees),
  [BASE] (fichier physique), [INDEX] (index avec positions cumulees), et [INDEXL] (mapping).
  Inclut le socle audit canonique (Ce1, Dos, UserCr, UserMo, UserCrDh, UserMoDh, Filler, U-field),
  le calcul automatique des positions sans trou, la taxonomie de suffixes typés
  via suggest_nature.py, et la validation de coherence DICT01-DICT17.
  Preserve l'encodage ISO-8859-1+CRLF. A utiliser pour declarer une nouvelle table metier
  dans le dictionnaire avant de generer le code, pour ajouter un index a une table existante
  (add_index.py), ou pour modifier la Nature d'un champ existant avec recalcul des positions
  (tables + index) lors d'une migration (modify_field_nature.py). Compare deux versions d'un .dhsd :
  quelles tables ont change de Taille=, donc quel specifique recompiler. Inventorie une surcharge
  ([TABLEU] etendues, leurs champs).
---

# Managing DIVA Dictionaries

## Contenu

- Utilisation rapide
- Workflow complet
- Validation
- Ajouter un champ a une table existante
- Ajouter un index a une table existante
- Options pour une table specifique integrateur
- Changement de version : quelles tables obligent a recompiler
- Scripts disponibles
- References

---

## Utilisation rapide

```
echo '{
  "table": "MonEntite",
  "description": "Ma table metier",
  "ce_value": "A",
  "base": "GtfMonEntite",
  "base_prefix": "Gtf",
  "dict_name": "gtfdd",
  "creator": "<login_diva>",
  "u_field_size": 0,
  "filler_size": 0,
  "fields": [
    {"name": "MonCode", "nature": "20", "description": "Code entite"},
    {"name": "MonLib", "nature": "80", "description": "Libelle"}
  ],
  "indexes": [
    {"name": "Index_A", "description": "Index primaire", "unique": false,
     "fields": ["Dos", "MonCode"]}
  ]
}' | py managing-diva-dictionaries/scripts/generate_dhsd_block.py \
    --stdin --user <login_diva> --output blocs.json
```

---

## Workflow complet

### 1. Preparer les parametres

Determiner :
- **table** : nom de la table DIVA (PascalCase, ex: `MonEntite`)
- **ce_value** : identifiant de la table (1-9, A-Z), **distinct de celui des autres tables
  du meme fichier** (bloc `[BASE]`) -- le rattachement a un fichier existant le refuse sinon
- **base** : nom de la base physique = `{PrefixeDict}{NomBase}` (ex: `GtfMonEntite`)
- **dict_name** : dictionnaire cible (ex: `gtfdd`)
- **fields** : liste des champs metier avec nom + Nature (voir `reference/nature-types.md`)
- **indexes** : au minimum `Index_A` avec `Dos` + champ(s) cle

Les champs du socle audit canonique sont ajoutes automatiquement : `Ce1`, `Dos`, `UserCr`, `UserMo`, `UserCrDh`, `UserMoDh`. Le groupe `UserTrace` (Nature=28 ; ses sous-champs `UserCrDh` et `UserMoDh` sont declares en `[CHAMPR]`) n'est pas ajoute : le socle porte ces deux champs directement. Au standard X.13, 687 tables portent `UserTrace` et 150 `UserInfoCommun` (`UserCrDh`, `UserMoDh`, `UserCr`, `UserMo`) a la place des champs directs : leurs champs d'audit existent -- les chercher dans `[CHAMPR]`/`[CHAMPL]` du dictionnaire, pas seulement dans les `[CHAMPS]` de la table (#754).

**Proposer une Nature ET une FK pour un champ metier** : utiliser `suggest_nature.py`
qui applique (a) la taxonomie de suffixes DIVA (Dt->D8 93 %, Dh->DH 98 %, Fl->1,0 95 %, etc.)
et (b) la taxonomie "foreign key par zoom standard" (table `SUFFIX_FK_TARGET` du script, qui fait
reference ; extrait et regles : [reference/taxonomie-suffixes.md](reference/taxonomie-suffixes.md)) :

```
py managing-diva-dictionaries/scripts/suggest_nature.py --name CdeDt
# -> {"nature": "D8", "confidence": 0.93, "rule": "suffix:Dt", "fk_target": null}

py managing-diva-dictionaries/scripts/suggest_nature.py --name RacPays
# -> {"nature": null, "fk_target": {"target": "T013", "zoom_num": 9053,
#      "module_dhop": "Gttmchkt013.dhop", "find_fn": "Find_T013",
#      "get_lib_fn": "Get_T013_Lib", "confidence": 1.0, "kind": "t-table"}}

py managing-diva-dictionaries/scripts/suggest_nature.py --name RacCod
# -> fk_target=null + fk_note="Code generique -- multiples cibles possibles. DEMANDER le contexte."
```

Utilisation :
- Si `fk_target` est non null avec `confidence >= 0.90`, proposer automatiquement au CP1bis de `creating-diva-entity`
- Si `fk_note` est present (suffixe ambigu : Cod, Lib, Ref, ...), demander le contexte au collaborateur
- Si les deux sont nuls, pas de FK deduite (champ metier simple)

Voir :
- [reference/taxonomie-suffixes.md](reference/taxonomie-suffixes.md) pour la matrice Nature complete
- Le skill [`binding-zoom-to-field`](../binding-zoom-to-field/SKILL.md) et son `reference/fk-pattern.md` pour le pattern FK 3 couches (la table suffixe -> cible FK est celle du script de ce skill)

### 2. Generer les 5 blocs

```
py managing-diva-dictionaries/scripts/generate_dhsd_block.py \
    --stdin --user <login_diva> --output blocs.json < params.json
```

Le script calcule automatiquement les positions, la taille totale, et les positions cumulees dans les index.

### 3. Valider les blocs generes

```
py managing-diva-dictionaries/scripts/validate_dhsd.py \
    --blocks blocs.json
```

### 4. Inserer dans le .dhsd

```
py managing-diva-dictionaries/scripts/insert_dhsd_blocks.py \
    --dhsd "chemin/dictionnaire.dhsd" --blocks blocs.json
```

Le script insere automatiquement les 5 blocs au bon endroit (tri alphabetique) :
- Blocs `[CHAMP]` : position alphabetique (champs globaux existants skippes avec rapport)
- Bloc `[TABLE]` : position alphabetique parmi les [TABLE]
- Bloc `[BASE]` : position alphabetique parmi les [BASE] -- ou, si la base existe
  deja, rattachement de la table a son `[TABLES]` via `--attach-to-base` (voir la section
  `Options pour une table specifique integrateur`)
- Blocs `[INDEX]` : groupes par base, position alphabetique
- Lignes `[INDEXL]` : avant `[/INDEXL]`

Options : `--dry-run` (previsualiser sans ecrire), `--no-backup` (pas de sauvegarde). **Tout script
qui reecrit un dictionnaire** sauvegarde en `<fichier>.devkit.bak` -- une par fichier, remplacee a chaque
ecriture (`backup_replaced`) ; une copie `<fichier>.bak` faite a la main n'est **jamais** touchee ; sauvegarde impossible = rien ecrit.
Detection automatique des doublons (table, base → erreur ; champ global → skip).
Validation post-insertion automatique via `validate_dhsd.py`.

#### Comportement sur champs globaux existants

Le script lit la section `[CHAMP]` globale du dictionnaire cible et utilise
la **Nature reelle** des champs deja declares (ex: `Lib` Nature=40). Un
parametre utilisateur divergent (ex: Nature=80) declenche un warning dans
`nature_warnings` mais **ne remplace PAS** la declaration globale -- le
champ est utilise tel qu'il existe dans le dictionnaire.

**Consequence pratique** : avant de definir un bloc table avec un champ
global, verifier sa Nature dans la section `[CHAMP]` globale du dictionnaire
cible. Si vous utilisez `Lib` (40 octets), definissez le bloc avec cette
taille, pas avec une nature/taille differente -- sinon les positions
calculees seront fausses.

Reference code : `insert_dhsd_blocks.py:342-359`.

### 5. Valider le .dhsd modifie

```
py managing-diva-dictionaries/scripts/validate_dhsd.py \
    --path "chemin/dictionnaire.dhsd" --table MonEntite
```

---

## Validation

Le skill porte **seize regles**, `DICT01`-`DICT17`, le numero 3 n'existant plus (la zone `U<Table>` n'est plus
controlee), mais elles ne sont pas toutes verifiees au meme endroit -- et le savoir evite
d'attendre seize verdicts de la meme commande (detail dans
[reference/dhsd-anti-patterns.md](reference/dhsd-anti-patterns.md)) :

- **douze** sont emises par `validate_dhsd.py` : `DICT01`, `DICT02`, `DICT04`-`DICT09` et
  `DICT14`-`DICT17` ;
- **deux** sont des garde-fous de GENERATION portes par `generate_dhsd_block.py`
  (`DICT12`, `DICT13`) : elles arretent la generation, elles n'apparaissent dans
  aucune sortie du validateur ;
- **deux** ne sont pas codees dans ce skill (`DICT10`, `DICT11`) -- le linter les
  implemente sous `D10` et `D11`, lancer `lint_diva.py` sur le `.dhsd` les couvre.

| Regle | Severite | Quoi |
|-------|----------|------|
| DICT01 | error | Champs qui se chevauchent (positions) |
| DICT02 | error | Trous entre les champs (positions) |
| DICT04 | error | Champ sans declaration [CHAMP] (dans le fichier, ou dans la base pour une surcharge) |
| DICT05 | error | Encodage pas ISO-8859-1 |
| DICT06 | error | Fins de ligne pas CRLF |
| DICT07 | error | [/CHAMPS] manquant |
| DICT08 | error | [/TABLES] manquant |
| DICT09 | error | [/INDEX] manquant |
| DICT10 | *non implementee* | CE incoherent dans l'index -- le linter la porte sous `D10` |
| DICT11 | *non implementee* | Prefixe base incorrect -- le linter la porte sous `D11` |
| DICT12 | error | Discriminant autre que `Ce1`, ou `ce_value` hors 1 caractere A-Z / 0-9 (pre-generation) |
| DICT13 | error | Lettre cle d'index non alphanumerique 1 char (pre-generation) |
| DICT14 | error (avec `--dhsd-standard`) | Metadonnees [BASEU]/[TABLEU] divergentes du standard |
| DICT15 | error (avec `--dhsd-standard`) | [CHAMPR] sur table sans U-container standard |
| DICT16 | error (avec `--dhsd-standard`) ; warning sur un dictionnaire propre | [CHAMP] surcharge redeclare un champ standard avec attributs differents (option C interdite) ; sur le dictionnaire propre de l'integrateur, un homonyme plus court qu'un champ standard (Nature) |
| DICT17 | error (`--path --table`) | Index d'un fichier de la table sans ligne `[INDEXL]` (il est ignore), ou ligne `[INDEXL]` de la table sans `[INDEX]` |

Trois modes de validation :
- `--blocks` : valide les blocs generes (avant insertion)
- `--path --table` : valide une table dans un .dhsd existant (apres insertion)
- `--path --dhsd-standard <chemin_standard>` : valide une surcharge contre son .dhsd standard (DICT14/DICT15/DICT16) -- ou le dictionnaire propre de l'integrateur, dont DICT16 signale alors les homonymes plus courts qu'un champ standard (avertissement : une recopie du champ standard dans l'homonyme change la valeur, ce que la regle S13 de `linting-diva-code` voit a l'affectation)

**Zone U<Table>** : elle n'est **plus controlee**. Une table propre a l'integrateur sans zone U
est valide ; mesure terrain : 45 % des tables standard X.13 et 67 % des tables specifiques n'en
ont pas. `--migration` et `--no-u-field`, qui assouplissaient ce controle, sont acceptees sans
effet. La surcharge d'une table standard garde son controle (DICT15).

**Table d'une surcharge** : un dictionnaire de surcharge se reconnait a son en-tete (le `Nom=`
de `[Dictionnaire]` est celui du standard, pas celui du fichier). Une de ses tables peut employer
un champ declare seulement dans la base : `--dhsd-standard` fait lire les declarations de la base ;
sans lui, le champ est rendu dans `non_verifie` au lieu d'une erreur, et la position du champ qui
le suit aussi (sa taille est inconnue). Avec `--table`, `--dhsd-standard` lance en plus DICT14 a
DICT16 sur **tout** le fichier : une anomalie d'une autre table rend le rapport `valid: false`.
Le champ que nomme la ligne
`CE=` de la table (son discriminant) vaut 1 octet s'il n'est pas declare dans le fichier.
`Zonei` est exempte de declaration ; il n'existe pas au standard X.13, ou le groupe d'audit s'appelle `UserInfoCommun`.

---

## Ajouter un champ a une table existante (#199 / #167)

Cas distinct de la creation d'une table complete et de la surcharge d'une table
standard : ajouter **un** champ a une table qui existe deja dans **votre** dictionnaire.

Trois points decident du travail, detailles dans
[reference/ajout-champ-table-existante.md](reference/ajout-champ-table-existante.md) :

1. **Les 5 lignes obligatoires** du bloc `[CHAMP]` -- `Version`, `Nom`, `Gel`, `Nature`, `Flags` (359/359 sur un dictionnaire reel). `DateM` et `NomOdbc` sont
   **facultatifs** -- ne pas inventer de `DateM`.
2. **Ou placer le champ** : en **fin** de table rien ne se decale ; **au milieu**, tous
   les champs en aval se decalent dans la table **et** dans chaque index.
3. **Faut-il synchroniser SQL ?** Le critere est le **rattachement a une `[BASE]`** (le
   nom de la table figure-t-il dans un `[TABLES]` ?), **pas** la presence de `NomOdbc`.
   Une structure de travail en memoire n'a besoin d'aucune synchro -- 25 % des tables
   mesurees sont dans ce cas.

> Pour un champ sur une table **du standard**, ce n'est pas cette page : passer par la
> surcharge (voir « Ajouter un champ a une table standard via `generate_surcharge_field.py` »).

---

## Options pour une table specifique integrateur (#207 / #245)

Les valeurs par defaut du generateur suivent la convention d'une table dont
**l'integrateur est proprietaire**, pas celle d'une table du standard.

| Option | Defaut | Effet |
|--------|--------|-------|
| `--user <login_diva>` | **aucun -- obligatoire** | Login DIVA estampille dans chaque ligne `Version=`. Le script **refuse** sans. |
| `--u-field-size N` | **`0`** | `0` = **pas de container U**. En ajouter un (`--u-field-size 500`) n'est pas faux, c'est un choix explicite. |
| `--no-audit` | absent | Retire `UserCr`, `UserMo`, `UserCrDh`, `UserMoDh`. |

`Ce1` est **toujours** genere : une table peut exister sans discriminateur (cf.
[reference/dhsd-5-zones.md](reference/dhsd-5-zones.md), « Table sans discriminateur »),
mais en prevoir un fait partie des bonnes pratiques -- il n'y a donc **pas** d'option pour
s'en passer a la generation.

### `--user` : pourquoi obligatoire

Le login DIVA du developpeur (ex. `xyz_dev222`) **ne se devine pas** -- ce n'est pas le
login Windows. Avant, toutes les lignes `Version=` portaient `"Claude"` : la tracabilite
des modifications du dictionnaire etait rompue. Le script voisin
`generate_surcharge_field.py` exigeait deja `--user` ; les deux sont desormais coherents.

Deux garde-fous, pour la raison meme qui a motive la demande :

- une **virgule** est refusee (elle casserait la ligne `Version=`, a champs separes par des
  virgules) ;
- au-dela de **20 caracteres**, le script **refuse** au lieu de tronquer en silence -- une
  troncature muette detruirait la tracabilite recherchee.

Le login peut aussi venir de la cle `creator` du JSON ; l'option CLI est prioritaire.

### Container U absent : la table est valide

Une table propre a l'integrateur sans container U est **valide** : le validateur ne controle
plus la zone U, ni sur les blocs generes ni sur un fichier existant. Le JSON du generateur porte
toujours `summary.u_field = null` quand aucun container n'est demande.

### Base deja existante : rattacher, pas recreer

Si la base est deja declaree dans le dictionnaire, l'insertion echoue sur
`Base 'X' existe deja`. La table se rattache alors a la base existante :

```
py managing-diva-dictionaries/scripts/insert_dhsd_blocks.py \
    --dhsd "chemin/dictionnaire.dhsd" --blocks blocs.json --attach-to-base GtfTrace
```

Aucun bloc `[BASE]` n'est cree ; une ligne `Nom=<table>,0` est inseree au **rang
alphabetique** dans le `[TABLES]` de la base cible. Ce cas n'a rien d'exotique : sur un
dictionnaire specifique reel, **10 bases sur 24** portent plusieurs tables.

> **Ne pas se contenter d'omettre le bloc `[BASE]`.** C'est la ligne dans `[TABLES]` qui
> attache la table a son fichier physique : sans elle, la table est **orpheline**.

Le nom passe a `--attach-to-base` doit etre celui que referencent les blocs generes
(`CLE=` des index et lignes `[INDEXL]`). Sinon le script **refuse sans rien ecrire** --
autrement la table serait rattachee a une base et ses index pointeraient vers une autre.
Meme refus, fichier inchange, si la base est introuvable ou la table deja rattachee.

**Identifiant deja pris : refus.** Deux tables d'un meme fichier se distinguent par leur identifiant
(`CE=`) : une valeur deja portee dans le fichier est refusee (le message liste les valeurs prises).

> **Une table specifique va dans un fichier specifique**, jamais dans un fichier du standard ; les champs
> ajoutes a une table standard vont dans sa zone U. Rattacher a un fichier surcharge (`[BASEU]`) est refuse.

---

## Ajouter un index a une table existante (#993)

```
py managing-diva-dictionaries/scripts/add_index.py --dhsd "chemin/dictionnaire.dhsd" \
    --table Commande --name Commande_cliCode --fields Dos,CliCode --user <login_diva> [--dry-run]
```

Il ecrit le bloc `[INDEX]` a la fin du groupe de son fichier, la ligne `[INDEXL]` -- **sans elle
l'index est ignore** -- et la date de modification des index du fichier (`DateMIndex`), puis revalide
la table (`DICT17` compris). Positions de la cle d'apres les `Nature=` ; `DateM` en FILETIME.

- **Index nomme** : lettre a blanc + ligne `Alias=` (nom de cle, `--key-name`, defaut : le nom),
  comme `AloGrp1_libelle` dans `gtfdd.dhsd`. `[INDEXL]` cite le **nom** (`Nom=`, nom de l'index SQL).
- **Type** (position 7 de `CLE=`) : il se deduit de la composition de la cle, jamais du nommage.
  `1` normal par defaut ; `4` conditionnel sur demande (`--type 4 --condition <Champ>=<Valeur>`).
  Une condition qui n'est pas une egalite impose le `4`, mais son code d'operateur n'est pas
  documente : refus, la declarer dans l'editeur. Types `2`, `3`, `5` (plusieurs tables) : refus.
- **Refus, rien ecrit** : nom deja pris dans le fichier, champ absent ou tableau, table sans
  fichier, table du standard ([reference/dhsd-surcharge-indexes.md](reference/dhsd-surcharge-indexes.md)).

---

## Changement de version : quelles tables obligent a recompiler (#110)

Quand l'integrateur recoit une nouvelle version ou un Service Pack, la question operationnelle
est : **quelles tables ont change de taille ?** Car un objet compile **memorise la taille**
des tables qu'il utilise ; un specifique compile contre l'ancien dictionnaire leve a
l'execution `enregistrement deja alloue avec la taille X par le module Y`.

```
py managing-diva-dictionaries/scripts/compare_dhsd_versions.py --from "ancien/gtfdd.dhsd" --to "nouveau/gtfdd.dhsd" --format text
```

Le critere est la **`Taille=`** du bloc `[TABLE]`, **jamais le nombre de champs** -- qui se
trompe dans les deux sens (mesures dans
[reference/dhsd-diff-downgrade.md](reference/dhsd-diff-downgrade.md)).

| Sortie | Contenu |
|--------|---------|
| `incompatibles` | tables dont la `Taille=` a change -> **recompiler le specifique qui les utilise** (obligatoire) |
| `compatibles_nb_champs_change` | nombre de champs **change a taille constante** -- en hausse, le standard a consomme son `Filler` ; en baisse, des champs sont retires ou ranges dans une zone (le script ne les distingue pas) -> rien a recompiler |
| `containers_u_modifies` | capacite d'une zone `U<NomTable>` modifiee -> une **reduction** est anormale, a remonter a Divalto |
| `tables_ajoutees` / `tables_supprimees` | apparitions / disparitions |

**Codes retour** : `0` aucun changement de taille, `1` au moins un (utilisable en garde-fou
de script), `2` erreur. `--only-incompatible` reduit la sortie au perimetre a recompiler ;
`--format json` pour un traitement automatise.

> **Ce que l'integrateur ne peut pas faire** : corriger un dictionnaire standard. Les sources
> du standard sont protegees (pas de recompilation possible) et l'objet compile porte deja la
> taille. Face a une anomalie du standard -- y compris une zone `U` reduite -- la seule action
> est de la **remonter a Divalto**.

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `scripts/nature_to_size.py` | Convertit un code Nature en taille octets | `--nature "20"` ou `--stdin` JSON | JSON {nature, size, type, description} |
| `scripts/generate_dhsd_block.py` | Genere les 5 blocs INI (nouvelle table) | JSON params (stdin ou fichier) + `--user` **obligatoire** [+ `--u-field-size` `--no-audit`] | JSON {table, blocks, positions, taille, summary{creator, u_field, audit_fields}} |
| `scripts/generate_surcharge_field.py` | Ajoute un champ a une table standard via surcharge (mode `--output` creation ou `--append-to` ajout) | `--dhsd-standard --table --field-name --nature --label --user [--prefix --dry-run --no-backup]` | JSON {status, file, mode, dry_run, backup, backup_replaced, field, nature, size_bytes, container, container_capacity, offset_in_container, capacity_remaining, table_metadata_source, bases_metadata_source, filetime_le} |
| `scripts/insert_dhsd_blocks.py` | Insere les blocs dans un .dhsd (tri alpha, sauvegarde, validation) | `--dhsd` + `--blocks` [+ `--attach-to-base` `--dry-run` `--no-backup`] | JSON {success, backup, backup_replaced, insertions, validation} |
| `scripts/add_index.py` | **Ajoute un index nomme a une table existante** : bloc `[INDEX]`, ligne `[INDEXL]`, `DateMIndex` | `--dhsd --table --name --fields --user` [+ `--base --key-name --label --condition --type --dry-run --no-backup`] | JSON {status, table, base, index{nom, nom_de_cle, type, ligne_cle, champs}, indexl, date_m_index, backup, backup_replaced, validation} ; exit 1 si refus (rien ecrit) |
| `scripts/modify_field_nature.py` | **Modifie la Nature d'un champ existant** + re-propage les positions (tables + index) | `--path` + `--field` + `--new-nature` [+ `--filler-policy` `--dry-run`] | JSON {field, delta, tables[], indexes[], warnings[], validation[]} |
| `scripts/compare_dhsd_versions.py` | **Compare deux versions d'un `.dhsd`** : quelles tables ont change de `Taille=` (= a recompiler) | `--from` + `--to` [+ `--only-incompatible` `--format json|text`] | JSON {resume, incompatibles[], compatibles_nb_champs_change[], containers_u_modifies[], tables_ajoutees[], tables_supprimees[], action} -- exit 1 si une taille a change |
| `scripts/inventorier_surcharge.py` | **Inventaire d'un dictionnaire** : tables propres (`[TABLE]`) et tables standard etendues (`[TABLEU]`), avec les champs ajoutes dans leur zone `U<Table>`. Lecture seule | `--path` [+ `--format text|json`] | JSON {est_surcharge, compte{TABLE, TABLEU}, tables_propres[], tables_etendues{table: [{champ, offset, nature}]}, zones{table: zone}, tables_etendues_sans_champ[], zones_u_sans_tableu[], autres_composes[], champr_ignores[]} ; exit 2 si fichier absent ou pas un dictionnaire |
| `scripts/validate_dhsd.py` | Valide blocs generes ou .dhsd existant | `--blocks` JSON ou `--path` .dhsd + `--table` [+ `--dhsd-standard` pour une surcharge] | JSON {target, valid, errors, warnings, summary, non_verifie} ; exit 0 si valide (avertissements compris), 1 des qu'une erreur, 2 sans verdict (erreur d'utilisation, fichier introuvable ou illisible) |

---

## Surcharge dictionnaire

Le skill couvre aussi la **surcharge** d'un dictionnaire standard (ajout de champs custom sur des tables existantes via `<dict>u.dhsd`). Deux references dediees :

- [reference/dhsd-surcharge-pattern.md](reference/dhsd-surcharge-pattern.md) -- pattern complet (structure `[CHAMP]/[CHAMPR]/[CHAMPL]/[TABLEU]/[BASEU]`, regle d'offset cumule dans le U-container, metadonnees recopiees du standard, options A/B/C)
- [reference/dhsd-surcharge-indexes.md](reference/dhsd-surcharge-indexes.md) -- pattern d'ajout d'index custom en surcharge (les 6 ecarts marketplace, filtered indexes via `Ce<N>` calcules mchk, types d'index)

> **Avant d'ajouter un champ : quelles tables standard ce dictionnaire etend-il deja ?** Compter les `[TABLE]` ne voit
> aucune `[TABLEU]` (#906) : `py managing-diva-dictionaries/scripts/inventorier_surcharge.py --path "<dict>u.dhsd"` rend
> les tables propres, les tables etendues et leurs champs (decalage dans la zone `U<Table>`).

### Ajouter un champ a une table standard via `generate_surcharge_field.py`

Operation deterministe une fois `(table, champ, Nature)` connus. Le script `generate_surcharge_field.py` automatise le pattern complet (parse metadonnees standard pour DICT14, verif U-container et capacite DICT15, calcul offset cumule, FILETIME courant, ecriture ISO-8859-1+CRLF). Deux modes mutuellement exclusifs :

**Mode `--output` -- creation d'une nouvelle surcharge :**

```
py managing-diva-dictionaries/scripts/generate_surcharge_field.py \
    --dhsd-standard "<gtfdd.dhsd du standard>" \
    --table T143 \
    --field-name speTrajetKmMax \
    --nature 5,0 \
    --label "Plafond km deplacement" \
    --user rootSPE \
    --prefix spe \
    --output "{CHEMIN_SPECIFIQUE}/fichiers/gtfddu.dhsd"
```

> `{CHEMIN_ERP_STANDARD}` / `{CHEMIN_SPECIFIQUE}` : valeurs du **contrat de session** de `understanding-integrator-workspace` (sa page `reference/contrat-session.md`) -- le standard et le specifique du workspace, jamais un chemin par defaut. Ce sont des **lignes de l'implicite**, a plat : un fichier precis du standard est la premiere copie trouvee dans leur ordre (`find_canonical_file.py`, regle R-13 de `understanding-integrator-workspace`), jamais un sous-chemin ajoute a `{CHEMIN_ERP_STANDARD}`.

**Mode `--append-to` -- ajout dans une surcharge existante :**

```
py managing-diva-dictionaries/scripts/generate_surcharge_field.py \
    --dhsd-standard "<gtfdd.dhsd du standard>" \
    --table T143 \
    --field-name speTrajetKmMin \
    --nature 5,0 \
    --label "Plancher km deplacement" \
    --user rootSPE \
    --prefix spe \
    --append-to "{CHEMIN_SPECIFIQUE}/fichiers/gtfddu.dhsd"
```

Le script calcule automatiquement l'**offset cumule** en re-parsant la surcharge existante (`--append-to`) ou demarre a 1 (`--output`). Il genere `[BASEU]` pour **chaque** base concernee (cas multi-bases : `c3` ancre simultanement sur `CcfJCA` + `Ccfm`).

**`--dry-run` avant d'ecrire** : il rend le meme JSON que l'ecriture -- offset dans la zone U et
place restante (`capacity_remaining`) -- sans rien ecrire. Avant d'ajouter plusieurs champs, il dit
lesquels rentreront. En `--append-to`, la surcharge est sauvegardee en `<fichier>.devkit.bak`.

**Argument `--prefix` (optionnel)** : garde-fou anti-typo uniquement. Il **n'existe aucune regle universelle** pour identifier un champ specifique depuis son nom -- selon les postes integrateur, le prefixe peut etre 1/2/3 caracteres, n'importe quelle casse, ou totalement absent (PascalCase pur identique au standard). Si `--prefix` est fourni, le script verifie juste que `field_name.startswith(prefix)`. Sans `--prefix`, n'importe quel nom est accepte. **Consequence linter** : la regle `D12` de `linting-diva-code` (PascalCase -- rien a voir avec `DICT12`) reste un warning informatif structurel -- faux positifs frequents sur les surcharges avec prefixe poste.

**Limitations v1** : champs tableau (`Nature=20*3`), multi-table composite (un meme champ ancre sur `U-A` et `U-B` simultanement), index custom en surcharge -- non couverts par le script. Pour ces cas, voir [reference/dhsd-surcharge-pattern.md](reference/dhsd-surcharge-pattern.md) et [reference/dhsd-surcharge-indexes.md](reference/dhsd-surcharge-indexes.md) (rédaction manuelle).

**Validation post-ecriture** -- enchainer avec `validate_dhsd.py --dhsd-standard` :

```
py managing-diva-dictionaries/scripts/validate_dhsd.py \
    --path "<dict>u.dhsd" --dhsd-standard "<{dict_name}.dhsd du standard>"
```

Verifie DICT14 (metadonnees divergentes), DICT15 (table sans U-container), DICT16 (option C interdite). Necessite l'acces au `.dhsd` standard de l'ERP livre (premiere copie trouvee dans les lignes de `{CHEMIN_ERP_STANDARD}`, R-13 de `understanding-integrator-workspace`).

---

## Modifier la Nature d'un champ existant

Changer la Nature d'un champ **deja declare** (ex. alignement de version : `Dos` 3->8,
`Lib` 40->50) decale les positions de **tous les champs suivants** dans **chaque**
`[TABLE]/[CHAMPS]` et **chaque** `[INDEX]/[CHAMPS]` qui l'utilisent. Le script
`modify_field_nature.py` automatise ce recalcul (la modification de Nature est
**globale** -- une seule declaration `[CHAMP]` -- donc la re-propagation couvre
**toutes** les tables/index, jamais un sous-ensemble).

```
py managing-diva-dictionaries/scripts/modify_field_nature.py \
    --path "chemin/dictionnaire.dhsd" --field Lib --new-nature 50
```

Le script : (1) lit la Nature actuelle du `[CHAMP]` global -> `delta` ; (2) met a jour
la ligne `Nature=` ; (3) decale les positions en aval dans chaque table et index ;
(4) reecrit en ISO-8859-1+CRLF (apres sauvegarde `.devkit.bak`) ; (5) valide chaque table touchee via
`validate_dhsd` en **mode migration**.

**Politique Filler** (`--filler-policy`) :

| Valeur | Effet sur la table | Quand |
|--------|--------------------|-------|
| `shift` **(defaut)** | tout decale, `Taille` grandit de `delta`, Filler inchange | migration / creation / **table sans Filler** / on accepte que le record grandisse (= comportement standard Divalto) |
| `cannibalize` | zone champ->Filler decalee, **Filler reduit de `delta`**, champs apres le Filler figes, `Taille` **constante** | preserver la taille du record **sans reconstruire le fichier** (donnees en prod, downgrade) -- **erreur explicite si `Filler < delta` ou absent** |

> **`cannibalize` s'applique a VOTRE dictionnaire, jamais a un dictionnaire standard.** Le `Filler` d'une table standard est la **reserve de Divalto**, qu'il consomme lui-meme a chaque version (262 tables mesurees) : y prendre des octets, c'est se placer sur le chemin de ses futurs champs, **a taille de table constante** -- donc sans qu'aucun controle de compatibilite ne le detecte. Sur une table standard, la seule zone utilisable est le container `U<NomTable>` (cf. [reference/dhsd-surcharge-pattern.md](reference/dhsd-surcharge-pattern.md), section « `Filler` vs container `U` »). Et de toute facon un dictionnaire standard **ne se modifie pas** : on le surcharge.

**Limites v1 (signalees, non traitees)** :
- couche relationnelle `[CHAMPL]` (records logiques RecordSQL) **non re-propagee** ->
  le script emet un **warning** si le champ y figure (cf. [reference/dhsd-diff-downgrade.md](reference/dhsd-diff-downgrade.md), regle des 3 couches) ;
- champs **tableau** (Nature avec `*`) et **multi-table composite** -> **refuses**
  (rediger a la main, cf. [reference/dhsd-surcharge-pattern.md](reference/dhsd-surcharge-pattern.md)).

Toujours relire le `validation[]` du JSON avant de compiler : une violation `DICT01`
(chevauchement) ou `DICT02` (trou) signale un recalcul casse, et un `non_verifie` (dictionnaire de
surcharge lu sans sa base) ce que le validateur n'a pas pu trancher.

---

## References

- **Les 5 zones avec format et exemples** : Voir [reference/dhsd-5-zones.md](reference/dhsd-5-zones.md) (Zone 2 dit comment **retrouver une structure** dans un dictionnaire -- casse, sens d'une ligne `Nom=`, quelle copie lire ; Zone 4 documente les 5 types d'index et les filtered indexes Divalto)
- **Surcharge -- pattern complet** : Voir [reference/dhsd-surcharge-pattern.md](reference/dhsd-surcharge-pattern.md)
- **Surcharge -- index custom** : Voir [reference/dhsd-surcharge-indexes.md](reference/dhsd-surcharge-indexes.md)
- **Table Nature -> taille** : Voir [reference/nature-types.md](reference/nature-types.md) (couverture ~40 % des Nature reelles du standard -- inviter a enrichir)
- **Ajouter un champ a une table existante** : Voir [reference/ajout-champ-table-existante.md](reference/ajout-champ-table-existante.md) (5 lignes obligatoires du `[CHAMP]`, placement, decision de synchro SQL)
- **Anti-patterns DICT01-DICT17** : Voir [reference/dhsd-anti-patterns.md](reference/dhsd-anti-patterns.md)
- **Diff de dictionnaire & arbitrage downgrade (3 couches, 3 voies)** : Voir [reference/dhsd-diff-downgrade.md](reference/dhsd-diff-downgrade.md) (compatibilite binaire **outillee** par `compare_dhsd_versions.py` ; arbitrage 3-voies methodologique)
