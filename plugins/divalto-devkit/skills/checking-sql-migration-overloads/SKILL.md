---
name: checking-sql-migration-overloads
description: >
  Verifie si des scripts SQL de migration BDD vont planter a cause de la
  surcharge (champs specifiques ajoutes dans la zone u d'une table). Reconstitue
  le chemin de migration depuis installationSql.txt (lu par a5pmmaj_sql.dhop),
  liste les scripts a passer, detecte les INSERT standard auxquels manquent des
  colonnes specifiques, puis (sous validation) copie les scripts a risque dans
  un dossier a part en les corrigeant (colonnes + valeur par defaut typee).
  A utiliser quand un collaborateur veut "verifier les scripts SQL avant la
  migration de la base", "savoir quels scripts vont planter a cause des champs
  specifiques", "corriger les insert qui ne listent pas les colonnes de la zone
  u", ou prepare une montee de version de la BDD ERP Divalto. Detection
  hors-ligne (dicos du projet seuls, aucune connexion SQL Server). Ne lance PAS
  la migration elle-meme (a5pmmaj_sql) ni la synchro des dicos (voir
  syncing-diva-sql).
---

# checking-sql-migration-overloads

**Announce at start:** « J'utilise `checking-sql-migration-overloads` pour verifier les scripts SQL de migration. »

## Contenu

- Le probleme
- Utilisation rapide
- Workflow complet (5 etapes)
- Verdicts et correction
- Scripts disponibles
- Pieges
- References
- Voir aussi

---

## Le probleme

`a5pmmaj_sql.dhop` migre la base en lisant `installationSql.txt` (dossier
`erpdivalto`). Pour chaque version du chemin de migration, il execute des scripts
SQL **apres la synchro des dictionnaires**. A ce moment, les champs specifiques
ajoutes par le distributeur dans la **zone u** d'une table sont deja devenus de
vraies colonnes SQL `NOT NULL` sans valeur par defaut. Un script standard du type

```sql
insert into T020 (CEBIN, DOS, ...) values (...);
```

qui ne liste pas ces colonnes **plante** (impossible d'inserer NULL). Ce skill
detecte ces INSERT et propose la correction.

---

## Utilisation rapide

> Python s'invoque avec `py`. **N'utilisez PAS la redirection PowerShell `>`** pour
> capturer le JSON (elle ecrit en UTF-16) : utilisez les options `--json-out` /
> `--out` des scripts, qui ecrivent en UTF-8. Les chemins entre `<...>` sont a fournir
> par le collaborateur.

```powershell
$Skill   = "<repertoire des skills>/checking-sql-migration-overloads/scripts"
$Projet  = "<dossier du projet client>"                         # contient implicites*.txt et fichiers/
Set-Location $Projet                                            # les sorties vont dans out/migration/
$ErpDiv  = "<dossier erpdivalto>"                               # contient installationSql.txt
$ObjStd  = "<racine>/Objets/v2026_erpX13_sp223c"                # objets std de la version FINALE
$Dico    = "$Projet/fichiers"

# 0. preflight (auto-detection des entrees)
py "$Skill/_preflight.py" --project $Projet
# -> HARD-GATE : faire VALIDER les 5 entrees (surtout versions origine/finale) avant la suite

# 1. plan de migration (origine deduite de l'implicite -> A CONFIRMER)
py "$Skill/build_migration_plan.py" --installation-sql "$ErpDiv/installationSql.txt" `
    --implicite "$Projet/implicites<projet>.txt" --to "x.13" --out "out/migration/plan.json"

# 2. detection
py "$Skill/check_overloads.py" --plan "out/migration/plan.json" `
    --objets-std $ObjStd --dico-dir $Dico `
    --out "out/migration/overload-check.md" `
    --json-out "out/migration/overload-check.json"

# 3. correction (HARD-GATE : dry-run d'abord, puis --apply apres validation)
py "$Skill/fix_scripts.py" --report "out/migration/overload-check.json" `
    --dico-dir $Dico --out-dir "out/migration/sql-corriges"                  # dry-run
# -> les scripts corriges RESTENT dans out/migration/sql-corriges : ne pas les recopier ailleurs
```

---

## Workflow complet

### Etape 1 -- Reunir les entrees

Demander / confirmer (le preflight auto-detecte la plupart depuis le projet) :

| Entree | Source | Defaut |
|--------|--------|--------|
| Version d'origine | implicite, chemins du standard (token `erpX...`) | deduite, **A CONFIRMER** |
| Version finale | a demander | -- |
| Dossier `erpdivalto` | contient `installationSql.txt` | auto-detecte |
| Objets std version **finale** | contient les `.sql` references | a demander |
| Dico de surcharge | sous-dossier `fichiers` du projet | auto-detecte |

Lancer `_preflight.py --project <projet>`. S'il signale `blocking: true`, fournir
l'element manquant a la main.

**HARD-GATE entrees (obligatoire avant l'Etape 2).** Ne JAMAIS enchainer sur le
plan avec des entrees deduites ou supposees : une entree fausse fait travailler tout
le reste sur de mauvaises donnees. Presenter au collaborateur le recapitulatif des
5 entrees (valeur retenue + source) et obtenir sa **validation explicite**, en
particulier :

- **Version d'origine** : deduite du token de pack de l'implicite (conversion
  fragile, cf Etape 2) -> faire confirmer la valeur exacte.
- **Version finale** : jamais devinee -> demander explicitement (elle determine
  aussi le dossier des objets std qui fournit les `.sql`).
- **Dossier `erpdivalto`** (`installationSql.txt`), **objets std finaux**, **dico de
  surcharge** : confirmer que les chemins pointent sur la bonne version / le bon
  projet (et non un homonyme d'une autre version).

Tant qu'une de ces entrees n'est pas validee (ou si le preflight renvoie
`blocking: true`), s'arreter et demander -- ne pas lancer `build_migration_plan.py`.

### Etape 2 -- Plan de migration

`build_migration_plan.py` deduit la version d'origine du token de pack
(`erpX2b` -> `X.2b`, `erpX13` -> `x.13`). **Cette conversion est fragile :
TOUJOURS confirmer `origin` avec le collaborateur** (le JSON contient `warnings`
et `origin_pack_token`). Le script calcule le chemin (BFS dans le graphe
`<DE>..<VERS>..`, auto-boucles ignorees) et la liste ordonnee des scripts des
versions intermediaires. Les scripts de la `BASE DECISIONNEL` sont exclus par
defaut (option `--include-decisionnel`).

Verifier `found_path: true` et la coherence de `versions_to_pass`.

### Etape 3 -- Detection

`check_overloads.py` construit la carte `{table -> colonnes specifiques}` a partir
des **overlays de surcharge** (fichiers `.dhsd` contenant des blocs `[TABLEU]`). Le dico
complet du **meme module** (`gtfddu` -> `gtfdd`) n'apporte aucune colonne, mais il est lu
pour ramener une sous-zone a sa table (`Ut020_dav` -> `T020`) et pour la definition d'un
champ que l'overlay ne definit pas ; s'il manque au dossier, `warnings` le dit. Pour
chaque script du plan, il localise le fichier dans les objets std finaux, parse
les INSERT et signale les colonnes specifiques manquantes. Sortie JSON
(`--json-out`) + rapport markdown (`--out`).

### Etape 4 -- Presenter le rapport

Presenter la synthese : nombre de scripts a risque, tables concernees, colonnes
manquantes. Mettre en avant les colonnes au **defaut incertain** (`⚠`, type
indecodable) et les INSERT en **revue manuelle** (sans liste de colonnes, `select` que l'on
ne sait pas completer), qui ne seront pas corriges automatiquement.

### Etape 5 -- Correction

**Invariant absolu : ne jamais modifier un script standard en place.** Les `.sql`
du dossier des objets std sont la reference ; on les **copie dans un dossier a part**
avant toute modification. `fix_scripts.py` applique cet invariant (il ecrit dans
`--out-dir` et ne touche jamais la source) et **refuse (exit 2)** un `--out-dir` qui
designerait le dossier du script standard.

1. Lancer `fix_scripts.py` **sans `--apply`** (dry-run) : affiche le diff unifie
   (sur **stderr** ; stdout reste du JSON pur), sans rien ecrire.
2. Presenter le diff au collaborateur. Signaler explicitement les **defauts incertains**
   (`⚠`, type indecodable) et les **cas en revue manuelle** (insert sans liste de colonnes,
   `select` avec `union` ou `*`...) : ces deux points exigent un arbitrage humain.
3. Relancer **avec `--apply`** pour produire les copies corrigees dans `--out-dir`
   (encodage CP1252, fins de ligne CRLF et balises `<execute>` conserves). Etape sure : elle ne cree que
   des copies, la source standard reste intacte.
4. **Les scripts corriges restent dans `--out-dir`** (`out\migration\sql-corriges`).
   Ne JAMAIS les recopier ni les deplacer ailleurs -- ni vers le dossier des objets
   std, ni vers la livraison de migration, ni en remplacement du standard. Le dossier
   `out` est leur emplacement final ; leur reutilisation eventuelle est laissee a la
   seule main du collaborateur.

Ne sont **pas** corriges automatiquement : `insert ... values` sans liste de colonnes,
`insert ... values` a **plusieurs tuples** `(..),(..)`, `insert ... select` dont on ne sait pas
completer la liste (`union`/`except`/`intersect`, `*`, nombre d'expressions different du nombre
de colonnes) et toute instruction que la correction ne reconnait pas
(typiquement `values` sans `;` final). Ils figurent dans
`revue_manuelle` avec la liste exacte des colonnes/defauts a ajouter manuellement. Un risque
detecte n'est jamais passe sous silence : s'il n'est ni corrige ni liste, c'est un defaut.

---

## Verdicts et correction

| Verdict (par INSERT) | Sens | Auto-corrigeable |
|----------------------|------|------------------|
| `ok` | aucune colonne specifique manquante | -- |
| `plante` | INSERT (cols) values (...) ou (cols) select ... : colonnes manquantes | oui (cols + defauts) |
| `plante_sans_colonnes` | INSERT sans liste de colonnes | non (revue manuelle) |

**`insert ... (cols) select ... from ...`** est corrige : les colonnes manquantes sont ajoutees
a la liste ET leur defaut a la fin de la liste du SELECT (une valeur par colonne, dans l'ordre).
La valeur est posee apres le dernier jeton -- et apres son commentaire `/*COL*/` s'il y en a un
sur la meme ligne, jamais apres un commentaire `--`. Les colonnes manquantes sont ajoutees a la
fin du SELECT : la correction suppose donc que le SELECT donne UNE valeur par colonne de la
liste (verifie : sinon, revue manuelle).

### Valeur par defaut selon le type (Nature)

| Type Nature | Defaut | Confiance |
|-------------|--------|-----------|
| Alphanumerique (`20`, `50`, ...) | `''` | sure |
| Numerique / signe (`10,2`, `13,D0`, `12,D2`) | `0` | sure |
| Date `D8` / Heure `H6` | `0` | sure |
| Tableau `base*K` (ex `1,0*4`) | defaut du type de base, par colonne | selon le base |
| Date+Heure `DH` | `''` | **a verifier** |
| Type indecodable (pas de bloc `[CHAMP]`) | `''` | **a verifier** |

### Nom de colonne SQL et champs tableau

- **Nom** : la colonne SQL porte le **nom du champ** (`Nom=`), **jamais son `NomOdbc`**
  (`UEvtNoA` -> `UEVTNOA`, meme avec `NomOdbc=Code_Evenement_CRM`). Un champ masque SQL
  (4e parametre de `Flags=` a `o` : sous-zone, groupe, zone tableau) n'est pas une colonne.
- **Casse** : en SQL Server, les champs DIVA sont en **MAJUSCULES**. Les scripts
  emettent donc les colonnes specifiques en majuscules (`BPBASCOD`, `OPREFACT`, ...),
  quelle que soit la casse du dico (`BpBasCod`, `OpRefact`).
- **Champs tableau** : une Nature `base*K` (ex `1,0*4`) est synchronisee en **K
  colonnes SQL** suffixees `_0001` .. `_000K` (ex `TST_TAB_0001` .. `TST_TAB_0004`),
  chacune typee selon le `base` (ici numerique -> defaut `0`). `check_overloads.py`
  expanse automatiquement ces colonnes ; `fix_scripts.py` les ajoute toutes au
  `values(...)`. Memes conventions que les tableaux deja presents dans le standard
  (`PITIT_0001..0004`, `PRGTRTTYP_0001..0030`). Une **zone tableau masquee** qui contient
  un champ (`FamTb`, `Nature=8*3`, contient `Fam`) donne `FAM_0001..0003` : le nombre
  d'indices vient de la zone, le nom du champ qu'elle contient (standard : `AXE_0001`,
  `REPR_0001`, `OP_0001`).

> Cas residuel : si une colonne specifique n'a **pas de bloc `[CHAMP]`** dans le
> dico de surcharge, sa Nature est inconnue (`nature=None`) et le defaut tombe a
> `''` (signale `⚠`). Sur une colonne numerique `NOT NULL` cela planterait :
> arbitrer manuellement (souvent `0`).

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `_preflight.py` | Auto-detecte implicite / dico / installationSql | `--project DIR` | JSON (checks, detected, blocking) |
| `build_migration_plan.py` | Version origine + chemin + scripts ordonnes | `--installation-sql --to [--from/--implicite]` | JSON (path, scripts, warnings) |
| `check_overloads.py` | Detecte les INSERT a risque | `--plan --objets-std --dico-dir` | JSON + markdown (`--out`/`--json-out`) |
| `fix_scripts.py` | Corrige (dossier a part) | `--report --dico-dir --out-dir [--apply]` | scripts corriges + recap JSON |
| `nature_to_size.py` | Nature -> taille/type + defaut SQL | `--nature [--default]` | JSON |

**Exit codes** : `_preflight` 0/1 (bloquant) ; `build_migration_plan` 0 (chemin) /
1 (erreur) / 2 (pas de chemin) ; `check_overloads` 0 (aucun risque) / 1 (erreur) /
3 (risques detectes) ; `fix_scripts` 0 / 1 (erreur) / 2 (`--out-dir` = dossier du standard).

---

## Pieges

- **Redirection PowerShell `>`** : ecrit en UTF-16 et casse le JSON. Utiliser
  `--json-out` / `--out`.
- **Version finale = source des scripts** : les `.sql` se trouvent dans les objets
  std de la version **finale** (ex. `v2026_erpX13_sp223c`), pas de l'origine.
- **Encodage** : `.dhsd` et `.sql` sont en CP1252 (ANSI). Les scripts lisent et
  reecrivent en CP1252 ; ne jamais les convertir en UTF-8.
- **Dico de surcharge vs dico complet** : seuls les overlays (`[TABLEU]`) portent
  les champs de la zone u. On n'extrait aucune colonne des dico complets (`gtfdd.dhsd`,
  `ccfdd.dhsd`, ...), pour ne pas confondre champs standard et specifiques -- mais celui du
  **meme module** est lu pour les sous-zones et les definitions de repli. Passer donc
  **tout** le dossier `fichiers` (`--dico-dir`) : avec l'overlay seul, une sous-zone
  declaree dans le dico complet sort sous un faux nom de table (`T020_DAV`).
- **Conversion de version fragile** : toujours faire confirmer `origin` deduit de
  l'implicite avant de batir le plan. Seuls les tokens `erpX<n>` sont reconnus : pour un
  pack plus ancien (sans `X`), l'origine n'est pas deduite -- la fournir avec `--from`.
- **Casse des versions** : le fichier melange `X.9` et `x.10`. `--from` / `--to` s'ecrivent
  sans tenir compte de la casse, et l'ordre des scripts suit le chemin quelle que soit la
  graphie de `<VERSION>`.

---

## Limites connues

- **Detection textuelle, pas un parseur SQL** : les commentaires (`--`, `/* */`) et le contenu
  des chaines `'...'` sont ignores (un `insert into` commente n'est ni signale ni modifie, un
  `);` dans une chaine ne coupe pas un tuple). Les commentaires imbriques (`/* /* */ */`) ne
  sont pas geres.
- **Formes d'INSERT reconnues** : `INSERT [INTO] <table> (cols) VALUES|SELECT`, `INSERT [INTO]
  <table> VALUES`, avec ou sans `INTO`, nom de table et colonnes entre crochets `[..]` ou
  guillemets `"..."` (scripts DB2). Une forme inconnue n'est pas detectee : le rapport ne dit pas
  « sain », il ne la voit pas. Ecart mesure sur les 1310 scripts du pack std X.13 : 8247 mots
  `INSERT` hors commentaires, 103 non reconnus avant l'ajout de ces formes (99 sans `INTO`,
  4 entre guillemets).
- **Les INSERT inchanges ressortent a l'octet** : la correction ne reecrit que les INSERT dont
  il manque des colonnes ; tout le reste du script (litteraux, commentaires, fins de ligne)
  est repris du texte d'origine.
- **Un seul tuple, un `;` final** : seule la forme `insert into T (cols) values (...);` est
  corrigee automatiquement ; le reste part en revue manuelle (voir etape 5).
- **`Filler` ignore** : le bourrage de l'enregistrement n'est pas une colonne SQL (aucun script
  std ne le cite) ; il n'est ni detecte ni ajoute aux INSERT corriges.
- **Tableaux a deux dimensions** (`Nature=1,0*3*4`, ou champ tableau place dans une zone
  tableau) : non decodes. Le nombre et le nom des colonnes SQL ne sont pas connus : la colonne
  sort en defaut incertain (`?` / `⚠`), a verifier.
- **Hypothese hors-ligne** : toute colonne specifique absente de l'INSERT est supposee faire
  planter (colonne `NOT NULL` sans defaut). Aucune connexion SQL Server n'est faite.

---

## References

- [Format de installationSql.txt](reference/installationsql-format.md)
- [Format du dico de surcharge (zone u)](reference/surcharge-dico-format.md)
- [Mecanisme du plantage + defauts](reference/crash-mechanism.md)
- [Mapping version / token de pack](reference/version-mapping.md)

## Voir aussi

- **Skills connexes** : `syncing-diva-sql` (synchro des dicos, prerequis a la
  migration), `managing-diva-dictionaries` (dont `nature_to_size.py` est une copie etendue),
  `migrating-erp-downgrade` (migration du specifique d'un client).
- **Tests** : `tests/test_migration_overloads.py` (29 cas, sur faux fichiers temporaires) --
  `py checking-sql-migration-overloads/tests/test_migration_overloads.py`.
