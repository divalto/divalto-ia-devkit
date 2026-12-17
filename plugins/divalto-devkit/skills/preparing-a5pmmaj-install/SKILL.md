---
name: preparing-a5pmmaj-install
description: >
  A utiliser quand un integrateur prepare le repertoire d'installation A5PMMAJ d'une migration de
  base Divalto (ex. X.5 -> X.13) : "repertoire d'installation", "installationSql.txt", "cheminement
  de migration", "preparer les repertoires de version", "fusiondico", "surcharges de dictionnaire
  compatibles avec la cible", "cannibalisation de dictionnaire", "dictionnaire specifique a
  aligner". | Extrait l'archive du pack cible, calcule le cheminement depuis installationSql.txt,
  controle chaque surcharge *u.dhsd contre le standard de chaque version via xwin7 fusiondico,
  donne la matrice et les ruptures, guide la correction (objets repris par le standard,
  chevauchement apres agrandissement de GrRef en X.7), place les surcharges et leurs variantes par
  version, puis finit chaque dossier : taille memoire, cannibalisations, alignement des
  dictionnaires specifiques. Fait verifier et corriger les scripts SQL du pack par
  checking-sql-migration-overloads. Ne lance pas A5PMMAJ_SQL (voir running-a5pmmaj-migration).
---

# preparing-a5pmmaj-install

Etape "repertoire d'installation" de la migration de base Divalto : structure d'un repertoire
d'installation, recuperation d'un repertoire vierge, identification et preparation des
repertoires de version. `<skill>` = dossier de base de ce skill (indique au chargement). Rejouee de bout en bout sur un projet reel : 30 minutes de machine, dont
20 de controles xwin7, pour 5 surcharges et 8 versions.

## Contenu

- [Le probleme](#le-probleme)
- [Prerequis](#prerequis)
- [Parametres a collecter](#parametres-a-collecter)
- [Workflow](#workflow)
- [Scripts disponibles](#scripts-disponibles)
- [Pieges](#pieges)
- [Limites connues](#limites-connues)
- [References](#references)
- [Voir aussi](#voir-aussi)

## Le probleme

A5PMMAJ migre la base version par version, en s'appuyant sur un repertoire d'installation : un
dossier `Version<V>` par version avec les dictionnaires standard, et `installationSql.txt` qui
decrit le cheminement et les scripts. Il faut lui fournir, pour **chaque** version intermediaire
et la version finale, des dictionnaires standard **avec le specifique du client** (surcharges
`<dico>u.dhsd`). Or une surcharge ecrite pour la version de depart casse souvent plus loin : un
champ standard grandit (`GrRef` 41 -> 49 en X.7), un objet specifique est repris par le standard
(double declaration). La procedure de migration demande d'"ouvrir chaque dictionnaire surcharge" dans xwin pour
le verifier : 5 surcharges x 8 versions = 40 ouvertures manuelles. Ce skill les fait en ligne de
commande, trouve la version de rupture, aide a produire la variante corrigee et place le tout.

## Prerequis

- Poste integrateur Windows avec Harmony (`C:\divalto\sys\xwin7.exe`) et un projet `.dhpt` du
  client avec un profil (le profil fixe les implicites ; xwin7 charge ce projet pour piloter
  `fusiondico`).
- 7-Zip (`C:\Program Files\7-Zip\7z.exe`) si l'archive est un `.7z` (les `.zip` passent par Python).
- Python 3 (`py`).
- Les surcharges de dictionnaire du projet (`fichiers\*u.dhsd` et leurs `.dhdt`).
- Skills devkit pour la correction : `managing-diva-dictionaries` (lecture de l'ecart, DICT16)
  et `writing-diva-files` (patches ISO-8859-1 + CRLF).

## Parametres a collecter

| Parametre | Exemple | Comment l'obtenir |
|-----------|---------|-------------------|
| Archive du repertoire d'installation (version finale, SP et fix compris) | `\\<serveur>\versions\pack_vX\install\install_p223c_f4.7z` | propre a chaque integrateur (partage interne ou plateforme de telechargement Divalto). Le nom porte le PACK, pas la version UX |
| Version initiale | `X.5` | implicite du projet (chemin du standard `v2022_erpX5_sp215c`) ou FHSQL de la base client |
| Version finale | `x.13` | en-tete de `installationSql.txt` (`<VERSIONUX>x.13<PACK>223`) |
| Dossier de migration | `<projet>\migration` | hors git (plusieurs centaines de Mo) |
| Dossier des surcharges | `<projet>\fichiers` | `*u.dhsd` + `*u.dhdt` |
| Projet et profil xwin7 | `<projet>\projets\<projet>u.dhpt`, `<profil>` | n'importe quel projet du poste avec un profil (celui de la surcharge du client convient) ; section `[profil]` du `.dhpt` |
| Objets du pack final (scripts `.sql`) | `<racine Harmony>\Objets\v2026_erpX13_sp223c` | pack de la version finale installe sur le poste ; c'est la que se trouvent les scripts joues par A5PMMAJ (etape 2 bis) |

> CHECKPOINT 1 -- Faire valider ces sept parametres (surtout les versions) avant toute extraction :
> une version finale fausse prepare le mauvais cheminement, et l'archive pese 800 Mo extraits.

## Workflow

### Etape 1 -- Extraire et reperer

```
py "<skill>/scripts/extract_install.py" \
    --archive "<archive>" --dest "<projet>\migration"
```

Renvoie `install_dir` (`...\migration\install\erpdivalto`), `installation_sql`, la liste des
dossiers `Version*` (38 pour un pack X.13, de `61` a `X13`). Dix secondes pour 4758 fichiers.

### Etape 2 -- Cheminement

```
py "<skill>/scripts/migration_path.py" --installation-sql "<install_dir>\installationSql.txt" --from X.5 --to x.13
```

Liste ordonnee des versions a preparer (la version initiale exclue), dossiers, packs, existence
des dossiers ; la ligne `versions=X6,X7,...` alimente les etapes suivantes. Format et regles :
[reference/installationsql-format.md](reference/installationsql-format.md).

> CHECKPOINT 2 -- Montrer le cheminement. Un dossier absent ou un avertissement "deux transitions"
> s'arbitre ici (archive incomplete, mauvaise version).

### Etape 2 bis -- Scripts SQL du pack : verification et correction

Apres chaque synchro, A5PMMAJ joue les scripts SQL du pack ; un `INSERT` standard plante sur une
table dont la zone u porte des champs specifiques (colonnes `NOT NULL` qu'il ne liste pas).
Invoquer le skill **`checking-sql-migration-overloads`** et suivre son workflow, controles compris
(validation des entrees, dry-run puis `--apply`). Lui transmettre ce que le checkpoint 1 a deja
valide, pour ne pas le redemander :

| Entree de `checking-sql-migration-overloads` | Valeur |
|---|---|
| Versions d'origine et finale | celles du checkpoint 1 |
| Dossier `erpdivalto` (`installationSql.txt`) | `<install_dir>` |
| Objets std de la version finale | objets du pack final (checkpoint 1) |
| Dico de surcharge | `<projet>\fichiers`, le dossier entier |

Le lancer depuis le dossier du projet : ses sorties vont dans `<projet>\out\migration\` (plan,
rapport, scripts corriges dans `sql-corriges\`).

- **Controle croise** : la liste `versions_to_pass` de son `plan.json` doit etre la ligne
  `versions=` de l'etape 2. Un ecart = deux lectures differentes de `installationSql.txt`, a
  elucider avant de continuer.
- **Scripts corriges** : ils restent dans `<projet>\out\migration\sql-corriges\` (regle de
  `checking-sql-migration-overloads` : jamais recopies). A5PMMAJ prend le premier script trouve
  dans l'ordre des implicites : `running-a5pmmaj-migration` ajoute ce dossier aux implicites de
  migration, avant le pack (`setup_migration_dir.py --impl-sql-corriges
  /specifs/<projet>/out/migration/sql-corriges/`).
- **Variante de surcharge** : si l'etape 4 retire de la surcharge des objets repris par le
  standard, `checking-sql-migration-overloads`, qui lit les surcharges d'origine, peut encore les
  compter comme colonnes specifiques : relire ces cas avant `--apply`.

> CHECKPOINT 2 bis -- Presenter son rapport (scripts a risque, revue manuelle, defauts incertains)
> et le diff du dry-run ; `--apply` seulement apres accord. Les cas en revue manuelle se corrigent
> a la main dans `sql-corriges\`, jamais dans les objets du pack.

### Etape 3 -- Matrice de compatibilite

```
py "<skill>/scripts/check_overloads_matrix.py" --install-dir "<install_dir>" --versions X6,X7,X8,X9,X10,X11,X12,X13 \
    --surcharge-dir "<projet>\fichiers" --work-dir "<projet>\migration\controle_dicos" \
    --project "<projet>\projets\<projet>u.dhpt" --profile <profil>
```

Pour chaque (version, surcharge) : copie standard + surcharge dans le dossier de travail, controle
xwin7, verdict. Rapport markdown (`rapport_controle_dicos.md`) avec la matrice, les **ruptures**
(premiere version KO par surcharge), le detail des erreurs et les messages informatifs. Compter
5 a 30 s par couple. Fonctionnement et pieges de xwin7 :
[reference/xwin7-fusiondico.md](reference/xwin7-fusiondico.md).

> CHECKPOINT 3 -- Presenter la matrice et les ruptures. Pas de rupture : passer a l'etape 5 avec
> un seul jeu de surcharges (cas a). Une rupture par surcharge : etape 4. Une case `INDETERMINE`
> n'est ni OK ni rupture : relancer depuis un dossier sous le projet avant de conclure.

### Etape 4 -- Variante corrigee par rupture (assistee, jamais automatique)

Pour chaque surcharge en rupture a la version N :

1. Lire l'ecart surcharge / standard N (`managing-diva-dictionaries`, `validate_dhsd.py
   --dhsd-standard`, comparaison des blocs cites par xwin7) et l'expliquer : objets repris par le
   standard, champ standard agrandi.
2. Proposer les gestes (tableau de [reference/correction-surcharge.md](reference/correction-surcharge.md))
   et **attendre l'accord** : le collaborateur sait si les objets repris ont la meme semantique
   et ou sont les donnees.
3. Appliquer sur une **copie** `<migration>\surcharges\<N>\<dico>u.dhsd` avec `writing-diva-files`
   (`patch_file.py --force-structured`), de bas en haut, contenu attendu ecrit en clair.
4. Verifier : `verify_encoding.py`, diff origine/variante, `validate_dhsd.py --dhsd-standard`,
   puis la matrice de la variante seule sur **toutes** les versions :

```
py "<skill>/scripts/check_overloads_matrix.py" ... --surcharge-dir "<migration>\surcharges\X7" --dicos gtfdd \
    --work-dir "<migration>\controle_dicos_x7"
```

> CHECKPOINT 4 -- Montrer le diff et la matrice de la variante. Attendu : OK de N a la finale ;
> KO sur les versions precedentes si la variante contient des decalages (cas b : deux jeux).

### Etape 5 -- Placer les surcharges dans les dossiers de version

```
py "<skill>/scripts/place_overloads.py" --install-dir "<install_dir>" --versions X6,...,X13 \
    --surcharge-dir "<projet>\fichiers" --variant X7="<migration>\surcharges\X7" --dry-run
```

Le plan liste, par version et surcharge, la source retenue (origine ou variante active a partir
de sa rupture). Relancer sans `--dry-run` apres accord. Les `.dhdt` manquants sont crees vides.

> CHECKPOINT 5 -- Accord explicite avant la copie : on ecrit dans le repertoire d'installation.

### Etape 6 -- Controle final, dossier par dossier

Pour chaque version, la surcharge est lue **a cote du standard** comme le fera A5PMMAJ :

```
py "<skill>/scripts/check_overloads_matrix.py" --install-dir "<install_dir>" --versions X7 \
    --surcharge-dir "<install_dir>\VersionX7" --work-dir "<migration>\controle_final" \
    --report "<migration>\controle_final\rapport_X7.md" --project ... --profile ...
```

(une execution par version). Tout OK pour les surcharges : il reste a finir chaque dossier de
version (etapes 7 a 9), detaillees dans
[reference/dictionnaires-specifiques.md](reference/dictionnaires-specifiques.md).

### Etape 7 -- Passe sur les dictionnaires standard

```
py "<skill>/scripts/check_std_memory.py" --install-dir "<install_dir>" --versions X6,...,X13
```

Regle de xwin7 "taille memoire >= taille + 2 x LgPack" appliquee hors ligne a tous les `[TABLE]`
des dictionnaires standard du cheminement (25 000 tables en quelques secondes). Attendre 0 anomalie
sur un pack recent ; une anomalie sur un standard se remonte a Divalto, elle ne se corrige pas.

### Etape 8 -- Cannibalisations et inventaire des dictionnaires

```
py "<skill>/scripts/find_cannibalisations.py" --pack-dir "<dossier fichiers du pack initial>" \
    --project-files "<projet>\fichiers" --fhsql-dir "<FHSQL de depart>" --install-dir "<install_dir>" --versions X6,...,X13
```

`--pack-dir` est le dossier **fichiers** du pack de la version initiale (chemin du standard dans
les implicites, ex. `/fichiers/v2022_erpX5_sp215c/`) : les dossiers `sources` et `objets` du pack n'ont
pas de `.dhsd`, et le script les refuse. `--fhsql-dir` est le FHSQL de la base **avant** migration :
un FHSQL deja migre fait apparaitre des milliers de lignes d'ecart sur tous les dictionnaires.

Pour chaque dictionnaire standard modifie dans le projet : lignes ajoutees et retirees, en service
ou non chez le client, et la premiere version du standard qui contient deja la modification. Liste
aussi les copies sans objet, les dictionnaires specifiques et les dictionnaires hors pack. Lancer
cette etape sur un repertoire d'installation **vierge** (avant tout report) : apres report, la
cannibalisation est evidemment "rattrapee" des la premiere version.

> CHECKPOINT 6 -- Pour chaque cannibalisation : garder (reporter sur les versions qui ne l'ont
> pas, par `writing-diva-files`, ancrage verifie dans chaque version) ou abandonner. Pour chaque
> dictionnaire hors pack : perimetre a confirmer.

### Etape 9 -- Dictionnaires specifiques

```
py "<skill>/scripts/compare_spe_fields.py" --spe "<projet>\fichiers\mifdd.dhsd" \
    --std-from-dir "<install_dir>\Version<initiale>" --std-to-dir "<install_dir>\Version<finale>"
```

Champs du specifique homonymes d'un champ standard dont la Nature change entre version initiale
et finale, avec les tables qui les utilisent (SQL ou travail). Verdict **A CONVERTIR** pour un
champ devenu sous-champ d'un compose du standard final (`blno` -> `FullBlNo` = `PrefBlno` +
`BlNo`, famille des numeros de piece, des W3) : changer sa Nature ne suffit pas, voir
`--convert` ci-dessous ; **A VERIFIER** quand le standard le garde encore seul dans certaines
tables (`Ref` / `FullRef`). Liste mesuree :
[reference/dictionnaires-specifiques.md](reference/dictionnaires-specifiques.md). Aligner sur une copie
(`modify_field_nature.py` du devkit pour un champ simple, puis **corriger la taille memoire** ;
patch manuel pour un champ tableau), controler avec `xwin_fusiondico.py` (le dictionnaire seul
suffit), puis placer :

```
py "<skill>/scripts/place_overloads.py" ... --spe-dicos mifdd --variant X6="<migration>\surcharges\X6"
```

Changer la Nature ne suffit pas : A5PMMAJ ne migre un fichier du specifique que si son
dictionnaire a **reellement** change pour XPSQL, c'est-a-dire aussi sa decomposition `[CHAMPL]`
(colonnes SQL) et la version du fichier (`Versionbase=` du `[BASE]`). Apres `modify_field_nature.py`,
completer la variante :

```
py "<skill>/scripts/align_spe_dictionary.py" --spe "<migration>\surcharges\X6\mifdd.dhsd" \
    --std-to-dir "<install_dir>\Version<finale>" --fields GrRef --pack 223 --user <login> [--apply]
```

Pour les champs "A CONVERTIR", apres `modify_field_nature.py` (taille memoire corrigee) et
`--fields` (le decalage se calcule sur les positions du moment) :

```
py "<skill>/scripts/align_spe_dictionary.py" --spe "<migration>\surcharges\X6\mifdd.dhsd" \
    --std-to-dir "<install_dir>\Version<finale>" --convert blno,cdno,fano --pack 223 --user <login> [--apply]
```

Il remplace le champ par le compose dans les tables (champs suivants decales, `Taille=`
conservee si le compose y tient), ajoute les `[CHAMP]` et le `[CHAMPL]` du standard final et
aligne la Nature du sous-champ. En SQL le compose est un surchamp sans colonne : `BLNO` reste,
`PREFBLNO` est ajoutee. Il refuse, avec une note, un champ present dans un `[INDEX]` du
specifique (recalcul des cles non gere) et une table trop petite.

Le plan montre, de bas en haut : le `[CHAMPL]` du champ recopie du standard final (`GrRef` =
`FullRef,1` + `Sref,34`), les `[CHAMP]` / `[CHAMPL]` references et manquants (`FullRef`, `ArtInd`,
copies du standard avec `Gel=1`), et `Versionbase=<pack>` sur chaque `[BASE]` dont une table
utilise le champ. `--apply` l'execute par `patch_file.py`, copie embarquee dans `scripts/` de
celui de `writing-diva-files`. Sans cela la premiere migration reelle a laisse la table `ft` sans colonne `ARTIND`.
Ne jamais copier la variante dans le dossier FHSQL de la base : XPSQL l'y copie lui-meme.

> CHECKPOINT 7 -- Strategie de variante (unique alignee sur la version finale, ou par rupture) et
> relecture du diff avant placement. Trancher les champs "A VERIFIER" (le specifique suit-il le
> compose du standard ?). Transmettre la vigilance donnees (valeurs d'un champ
> transforme par le standard, ex. GrRef avec indice en X.7 ; dans une table SQL convertie, la
> colonne prefixe ajoutee, ex. `PREFBLNO`, est vide sur les lignes existantes) et la synchro du specifique a
> l'etape A5PMMAJ / post-migration (skill `running-a5pmmaj-migration`).

### Sorties a transmettre

- `install_dir` prepare, cheminement (versions, dossiers, packs), matrice et rapports.
- Scripts SQL corriges : dossier `<projet>\out\migration\sql-corriges\` et son chemin Harmony
  (`/specifs/<projet>/out/migration/sql-corriges/`) pour les implicites de migration, plus les cas
  laisses en revue manuelle.
- Variante(s) de surcharge et leur version de rupture (cas b) ou dossier `dicos_spes` unique (cas a).
- **Vigilance donnees** pour le lancement d'A5PMMAJ : colonnes et tables specifiques reprises par
  le standard (elles existent deja en base client sous le nom standard ; verifier leur conservation
  apres synchro).

## Scripts disponibles

| Script | Role | Entrees | Sortie |
|--------|------|---------|--------|
| `scripts/extract_install.py` | extrait `.7z`/`.zip` et repere `installationSql.txt` et les `Version*` | `--archive` (optionnel) `--dest` [`--sevenzip`] | JSON install_dir, versions, nb_fichiers |
| `scripts/migration_path.py` | cheminement depuis `installationSql.txt` | `--installation-sql --from --to` [`--format json`] | tableau ordonne, `versions=...`, dossiers absents |
| `scripts/xwin_fusiondico.py` | un controle xwin7 (ferme les boites, parse le journal) | `--dico-origine --project --profile` [`--dico-fusion --output --timeout --poll`] | JSON verdict OK/KO/INDETERMINE/TIMEOUT, motif, errors[], modals_closed[] ; code 0 si OK |
| `scripts/check_overloads_matrix.py` | matrice surcharges x versions + ruptures + rapport | `--install-dir --versions --surcharge-dir --work-dir --project --profile` [`--dicos --report --json`] | markdown + JSON ; code 0 si tout OK |
| `scripts/place_overloads.py` | placement par version avec variantes, surcharges et specifiques | `--install-dir --versions --surcharge-dir` [`--variant V=dir`]* [`--dicos --spe-dicos --dry-run --json`] | plan / copies |
| `scripts/check_std_memory.py` | passe "taille memoire" hors ligne (standard du cheminement, ou un dictionnaire) | `--install-dir --versions` ou `--dhsd` [`--include-overloads --format json`] | anomalies ; code 1 s'il y en a |
| `scripts/find_cannibalisations.py` | cannibalisations (diff hors `Version=`/`DateM=`, en service, rattrapage par le standard), copies sans objet, specifiques, hors pack ; refuse un `--pack-dir` sans `.dhsd` | `--pack-dir` (dossier `fichiers` du pack initial) `--project-files` [`--fhsql-dir --install-dir --versions --format json`] | inventaire ; code 1 si cannibalisation |
| `scripts/compare_spe_fields.py` | champs d'un specifique a aligner ou a convertir (sous-champ devenu compose) sur le standard (initiale vs finale), tables et rattachement SQL | `--spe --std-from-dir --std-to-dir` [`--std-dicos --format json`] | lignes a aligner, a convertir ou a verifier ; code 1 s'il y en a |
| `scripts/patch_file.py` | copie embarquee de `patch_file.py` (`writing-diva-files`) : ecriture ISO-8859-1 + CRLF des patches de `align_spe_dictionary.py --apply` | (appele par le script) | |
| `scripts/align_spe_dictionary.py` | complete l'alignement d'un specifique : `[CHAMPL]` du champ recopie du standard final, `[CHAMP]`/`[CHAMPL]` manquants, `Versionbase=<pack>` des bases touchees ; `--convert` : sous-champ remplace par son compose dans les tables ; plan puis `--apply` via `patch_file.py` (copie embarquee) | `--spe --std-to-dir --pack` + `--fields` et/ou `--convert` [`--user --work-dir --apply --json`] | plan ; code 1 s'il reste a appliquer, 0 si aligne |
| `tests/test_scripts.py`, `tests/test_bdd02_scripts.py`, `tests/test_align_spe.py`, `tests/test_orchestration.py`, `tests/test_conversion_composes.py`, `tests/test_verdict_xwin7.py` | 41 tests sans xwin7 (verdict INDETERMINE et valeurs entre guillemets par un faux xwin7, conversion d'un sous-champ devenu compose, orchestration de checking-sql-migration-overloads a l'etape 2 bis, cheminement, journal, ruptures, placement, zip, taille memoire, cannibalisations et refus d'un pack sans dictionnaire, champs specifiques, alignement [CHAMPL] / Versionbase, application par la copie embarquee de patch_file.py) | `py tests/<fichier>.py` | |

Une seule instance xwin7 a la fois : les scripts sont sequentiels, ne pas en lancer deux en parallele.

## Pieges

- **Chemins absolus** pour xwin7 : un chemin relatif est resolu par les implicites du profil
  ("absent ou inaccessible"). Les scripts normalisent, mais la commande manuelle non.
- **`-dicoFusion` jamais dans un dossier `VersionXn`** : il ecraserait le dictionnaire standard.
- **Ne jamais tuer xwin7** sur une boite modale : le journal n'est ecrit qu'a la fin. Les scripts
  ferment la boite par `WM_CLOSE` ; `WM_COMMAND IDOK`, `BM_CLICK` et `SILENCE=1` sont sans effet.
- **`[ERROR]` n'est pas toujours une erreur** : les messages "fait passer la version du
  dictionnaire ..." n'empechent pas la fusion. Le verdict se lit sur le fichier de fusion.
- **Boites "commentaire n'existe plus"** par dizaines (`ccfdd` 143, `rcfdd` 89) : le repertoire
  d'installation n'a pas de `.dhdt`. Sans effet, mais c'est pour cela que la scrutation est a
  150 ms et qu'un `.dhdt` vide est cree a cote de chaque surcharge.
- **Nom d'archive = pack, pas version** : `install_p223c_f4` = x.13 fix 4 ; lire l'en-tete
  `<VERSIONUX>` de `installationSql.txt` pour la correspondance.
- **Patch par numeros de ligne** : contenu attendu ecrit en clair, patches de bas en haut,
  controle xwin7 apres (il a rattrape une erreur de lecture d'une ligne en 45 s).
- **Fichiers d'essai dans le repertoire d'installation** : toute copie modifiee a la main dans
  un `VersionXn` sera utilisee par A5PMMAJ. Travailler dans `controle_dicos\`, et refaire le
  controle final (etape 6) apres tout placement.

## Limites connues

- Les corrections (etape 4) restent assistees : pas de script de suppression d'objet ni de
  decalage de positions dans une table specifique (pistes d'evolution de
  `managing-diva-dictionaries`).
- Le controle xwin7 n'a pas signale un champ deplace derriere un `TableInsere=` dans une table
  specifique (recalcul de positions au chargement) : "0 erreur" n'est pas une preuve de
  coherence des tables inserees.
- `installation.txt` (migrations depuis 6.x) n'est pas traite.
- Le report d'une cannibalisation et l'alignement d'un champ tableau restent des patches assistes
  (`writing-diva-files`), pas des scripts ; `modify_field_nature.py` (devkit) n'augmente pas la
  taille memoire des tables qu'il decale : toujours repasser `check_std_memory.py --dhsd` et xwin7.
- Le FHSQL de la version finale (declarations des `.dhfi` specifiques : `a5fu`, `c3fu`,
  `mifdmc`...) et les dictionnaires d'un autre produit (Paie) sont hors de ce skill.

## References

- [reference/installationsql-format.md](reference/installationsql-format.md) : les trois blocs,
  regles de cheminement, noms des dossiers.
- [reference/xwin7-fusiondico.md](reference/xwin7-fusiondico.md) : commande, resolution de la
  surcharge, journal, boites modales, messages du controle.
- [reference/correction-surcharge.md](reference/correction-surcharge.md) : lire l'ecart, gestes par
  message, discipline de patch, vigilance donnees, cas a / cas b, exemple gtfddu X5 -> X7.
- [reference/dictionnaires-specifiques.md](reference/dictionnaires-specifiques.md) : passe standard,
  cannibalisations (report, rattrapage), dictionnaires specifiques (alignement, variante, piege
  de la taille memoire), dictionnaires hors pack, exemple mifdd.
- Doc Confluence "xwin7 en ligne de commandes" (espace RDB, pageId 11780292651) : syntaxe des
  actions pilotees de xwin7, dont `fusiondico`.

## Voir aussi

- `checking-sql-migration-overloads` : invoque a l'etape 2 bis pour verifier et corriger les
  scripts SQL du pack (zone u ; meme `installationSql.txt`, bloc des scripts).
- `managing-diva-dictionaries` (devkit) : structure des `.dhsd`, surcharge, `validate_dhsd.py --dhsd-standard`.
- `writing-diva-files` (devkit) : `patch_file.py`, `verify_encoding.py`.
- `running-a5pmmaj-migration` : l'etape suivante, lancer A5PMMAJ_SQL sur la base du client.
