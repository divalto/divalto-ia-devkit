---
name: generating-recordsql
description: >
  Genere un fichier source RecordSql (.dhsq) complet et valide pour une entite metier DIVA,
  a partir d'un template Jinja2 et des tokens de nommage. Inclut le filtre multi-dossier
  obligatoire (Dos = MZ.Dos), les cases WHERE/ORDERBY standard, et la declaration OverWrittenBy.
  Ecrit le fichier en ISO-8859-1+CRLF. A utiliser pour creer la couche d'acces SQL declarative
  d'une entite, et en maintenance : ajouter une requete d'agregat (MAX, COUNT) a un .dhsq
  existant, generer le RecordSql d'une table d'interface ou de journal lue sans filtre dossier,
  filtrer une plage de dates qui garde les dates vides. Le validateur signale avant compilation
  un Case declare avec des parentheses vides et un lien USING dont le record public manque.
  Avant d'ecrire ou de surcharger un RecordSql, ou de le renommer : trouver lesquels lisent une
  table, qui les consomme (ecrans, code), leur surcharge et leur definition fusionnee
  (locate_rsql.py, lecture seule des sources livrees).
---

# Generating RecordSql

## Contenu

- Utilisation rapide
- Multi-table (jointures)
- Bibliotheque de squelettes
- Table sans dossier (interface, journal, commune)
- Dates vides
- Ajouter une requete d'agregat a un .dhsq existant
- Avant d'ecrire, de surcharger ou de renommer un RecordSql : trouver le bon
- Workflow complet
- Validation
- Scripts disponibles
- References

---

## Utilisation rapide

```
py generating-recordsql/scripts/generate_rsql.py \
    --params --domaine Retail --entite FamRglt --table RtlFamRglt \
    --champ-cle RgltFam --description "Famille de reglement" \
    --output "output/rtlrsfamrglt.dhsq"
```

---

## Multi-table (jointures)

Le template supporte les **jointures parametriques** : 65 % du corpus X.13 joint >= 2 tables.
Deux types supportes :

- **Jointure implicite** (FROM + WHERE, style natif DIVA -- dominante en X.13) :
  les tables sont listees dans FROM, la condition est dans WHERE.
- **LEFT JOIN** (SQL standard -- 161 cas en X.13).

Les jointures passent **obligatoirement par JSON** (pas de flag CLI dedie pour rester deterministe).
Ajouter dans le JSON de tokens :

```json
{
  "joined_tables": [
    {
      "table_sql": "TIA",
      "alias": "TIA",
      "join_type": "implicit",
      "join_condition": "TIA.Dos = MZ.Dos AND CLI.Ticod = TIA.Ticod",
      "columns_selected": ["TIA.TiaLib"]
    }
  ],
  "additional_cases": [
    {"name": "Equal_Ref", "field": "Ref", "type": "equal", "param": "char"},
    {"name": "Between_DateMaj", "field": "DateMaj", "type": "between", "param": "date"}
  ]
}
```

Types supportes : `implicit` | `left_join` pour jointures ; pour cases `equal` | `like` | `between` |
`inf_equal` (`<=`) | `sup_equal` (`>=`), et pour une date `between_or_null` | `inf_equal_or_null` |
`sup_equal_or_null` (section « Dates vides ») ; `char` | `int` | `date` | `num` pour parametres.
En `--params`, une case se decrit aussi par `--case NOM:CHAMP:TYPE:PARAM` (repetable). Un type
inconnu est refuse dans tous les modes.

---

## Bibliotheque de squelettes

8 squelettes pre-configures couvrant les super-patterns X.12 (>900 RSQL du corpus) :

```
py generating-recordsql/scripts/generate_rsql.py \
    --params --domaine Reglements --entite DtrFa --table RCMDTRFA \
    --champ-cle NumDtr --description "Detail reglement fournisseur" \
    --skeleton zoom-reglement-19 \
    --output output/rcmrsdtrfa.dhsq
```

Le flag `--skeleton <nom>` charge un JSON de jointures canoniques (repertoire `reference/skeletons/`), substitue le placeholder `{MAIN}` par la table principale, puis merge dans les tokens. Liste complete : cf. [reference/skeletons-catalogue.md](reference/skeletons-catalogue.md).

## Jointures FK explicites (--fk)

Pour ajouter une jointure FK avec libelle, utiliser `--fk CHAMP:TARGET[:ZOOM]` (repetable) :

```
py generating-recordsql/scripts/generate_rsql.py \
    --params --domaine Retail --entite RaceChien --table RaceChien \
    --champ-cle Code --description "Race de chien" \
    --fk Pay:T013:9053 \
    --output output/rtlrsracechien.dhsq
```

Pour chaque `--fk` :
- Ajoute `LEFT JOIN <TARGET> ON <MAIN>.<CHAMP> = <TARGET>.<CHAMP> AND <MAIN>.Dos = <TARGET>.Dos` dans `<FROM>`
- Ajoute `<TARGET>.Lib AS <CHAMP>_Lib` dans `<SELECT>`

Le nom de colonne `<CHAMP>_Lib` est coherent avec le pattern callback genere par `manipulating-dhsf-screens/dhsf_add_fk.py`.

Note : ce skill genere un LEFT JOIN syntaxique avec condition `ON` explicite, **et non** la syntaxe `<LEFTJOIN ... Using ...>` du standard DAV. Un lien `USING` dont le cas, dans le `.dhsj`, aiguille par `SwitchSql T000.TabTyp(n)` exige que le RecordSql declare ce record (`Public Record 'GTFDD.dhsd' T000`) ; sans elle, l'erreur de compilation designe le `.dhsj` du standard, pas le `.dhsq`. Si le pattern `Using` est requis, l'ecrire a la main : le validateur signale l'oubli (RSQ09, detail dans [reference/recordsql-anti-patterns.md](reference/recordsql-anti-patterns.md)).

Combinable avec `--skeleton` : les FK sont concatenees aux jointures du squelette.

---

## Table sans dossier (interface, journal, commune)

Une table d'interface, de journal ou commune se lit sans filtre dossier : `--style interface`
(alias `--no-mz`) avec `--raison-sans-dossier "<raison>"`. Le RecordSql n'a ni
`Public Record A5DD.dhsd MZ`, ni `Dos = MZ.Dos`, ni tri par `Dos` ; l'absence est declaree dans le
`<WHERE>` (`; Pas de MZ.Dos : <raison>`), comme le fait le standard, et le validateur la reconnait.
Seules les recherches decrites sont generees (`--case`, ou `additional_cases` en JSON) : ni
recherche par libelle, ni cle typee en texte d'office, ni tri.

```
py generating-recordsql/scripts/generate_rsql.py \
    --params --domaine DAV --entite ZzJournal --table ZzJournal --champ-cle ZzNo \
    --description "Journal d'interface" --style interface \
    --raison-sans-dossier "journal commun a tous les dossiers" \
    --case Exists:ZzNo:equal:int --case PK:ZzNo:equal:int --output zzrsjournal.dhsq
```

Le style vaut aussi, rarement, pour une table qui a un champ `Dos` mais se lit pour tous les
dossiers : la raison ecrite le dit. `--fk` et `--skeleton` joignent sur `Dos` : refuses avec ce
style (decrire les jointures en JSON). Au standard X.13, 284 RecordSql sur 2 083 portent sur une
table sans champ `Dos`.

**Base.** `DataBase=` de l'en-tete est celle du dictionnaire de la table : `GTFDD`, `RTLFDD`,
`GGFDD`, `PVFDD`, `WMSFDD` -> `DAV` ; `A5DD`, `MOFDD` -> `COMMUN` ; `PPFDD` -> `DPAIE` ; `CCFDD` ->
`DCPT` ; `GAFDD` -> `DAFF`... (mesure sur les en-tetes des 267 `.dhsq` du standard : une base par
dictionnaire). Le generateur la deduit du dictionnaire ; `--database` la donne pour un dictionnaire
qu'il ne connait pas.

---

## Dates vides

En X.13, toute colonne de date est NULL-able en base, et une date non renseignee y vaut NULL :
`BETWEEN`, `<=` ou `>=` retirent ces lignes, sans erreur. Garder ou non une ligne sans date est
une decision metier, champ par champ ; l'outil ne change rien par defaut. Pour la garder, le type
`between_or_null` (ou `inf_equal_or_null`, `sup_equal_or_null`) ecrit l'`OR` **dans** la case :
`(T.Champ IS NULL OR T.Champ BETWEEN deb AND fin)`. Ne pas la reconstruire par deux cases
combinees par `AddOrCondition` : la condition voisine ne filtre plus rien (issue #608). Detail et
forme du standard : [reference/recordsql-structure.md](reference/recordsql-structure.md).

---

## Ajouter une requete d'agregat a un .dhsq existant

Le generateur produit le **bloc seul** ; le fichier existant n'est que lu (nom deja pris,
surcharge, source malade, dictionnaire par defaut). L'insertion passe par l'outil d'ecriture,
avec sa sauvegarde, son apercu et sa relecture.

```
py generating-recordsql/scripts/generate_rsql.py --agregat max --dans "<fichier>.dhsq" \
    --table ZZTABLE --champ NumPiece --nom ZzTable_MaxNum --borne int --sortie bloc.txt
py writing-diva-files/scripts/patch_file.py --path "<fichier>.dhsq" --op append \
    --content-file bloc.txt --dry-run
py writing-diva-files/scripts/patch_file.py --path "<fichier>.dhsq" --op append \
    --content-file bloc.txt
py generating-recordsql/scripts/validate_rsql.py --path "<fichier>.dhsq"
```

- **MAX** : `MAX(T.C) as MAX_C (>dico C)`, `<FROM Insert=No Update=No Delete=No>`, filtre
  `T.Dos = MZ.Dos` et `<GroupBy> T.Dos` -- la forme du standard (`Max_IdDoc`, `Max_IdPoint`).
  `--borne <type>` ajoute `Case Inf_C(<type> borne)`. `--sans-groupby` retire le regroupement.
- **COUNT** : `COUNT(*)` (ou `COUNT(T.C)` avec `--champ`) `as NBRE(9,0)`, sans regroupement.
- **Tester l'existence d'une ligne** : pas de requete dediee -- une `Case Exists` du RecordSql de
  l'entite si sa condition correspond, sinon un COUNT.
- `--sans-dossier --raison-sans-dossier "<raison>"` : ni MZ ni filtre ; un MAX est alors regroupe par
  `CE1`, comme le seul modele du standard (`a5rsgantt.dhsq`, `EntGantt_Max`).
- Pour l'inserer ailleurs qu'en fin de fichier : `patch_file.py --op insert --anchor ...`.

**`--output` n'ecrase jamais un fichier existant** : refus, rien n'est ecrit, sauf `--ecraser`.
Pointer `--output` sur un `.dhsq` existant le remplacait et perdait ses RecordSql sans rien dire.

---

## Avant d'ecrire, de surcharger ou de renommer un RecordSql : trouver le bon

Le workspace ne montre pas quel RecordSql lit une table, ni qui le consomme. Au standard X.13, la
table des articles est lue par 343 RecordSql (14 en `FROM`, 331 en jointure, 2 font les deux), et trois s'appellent
`Article`. `locate_rsql.py` le dit, en lecture seule, a partir des **sources** livrees (les 267
`.dhsq` du standard le sont, a cote de leurs objets compiles) :

```
py generating-recordsql/scripts/locate_rsql.py --table ART --source-root "{CHEMIN_ERP_STANDARD}" --source-root "<workspace>"
py generating-recordsql/scripts/locate_rsql.py --recordsql gtrsart.dhoq:Article --source-root "{CHEMIN_ERP_STANDARD}" --source-root "<workspace>"
```

> `{CHEMIN_ERP_STANDARD}` / `{CHEMIN_SPECIFIQUE}` : valeurs du **contrat de session** de `understanding-integrator-workspace` (sa page `reference/contrat-session.md`) -- le standard et le specifique du workspace, jamais un chemin par defaut. Ce sont des **lignes de l'implicite**, a plat : un fichier precis du standard est la premiere copie trouvee dans leur ordre (`find_canonical_file.py`, regle R-13 de `understanding-integrator-workspace`), jamais un sous-chemin ajoute a `{CHEMIN_ERP_STANDARD}`.

- `--table` : chaque RecordSql qui lit la table (`from` ou `join`), son fichier et sa ligne, ses
  consommateurs (ecran par son `[enregistrements]` et son `[diva]`, code par sa declaration, macro
  `Define` a part ; le `[diva_base]` d'un masque, copie figee du standard, est compte a part), ses
  surcharges et l'etat de celle que la base declare (« presente » : un `.dhsq` de ce nom est dans les
  racines lues ; ou « absente des racines lues » -- une base peut declarer une surcharge qui n'existe
  pas, c'est permis).
- `--recordsql <x>.dhoq:<nom>` : la definition du standard, puis ce que porte chaque surcharge
  (des ajouts, et les seules modifications que la documentation autorise :
  [reference/dhsq-overwrite-pattern.md](reference/dhsq-overwrite-pattern.md)), et **tous** les consommateurs : la liste a corriger avant de
  renommer. Un RecordSql que seule une surcharge definit se cherche aussi par la base, que ses
  consommateurs nomment. Le linter (`linting-diva-code`, regle R09) signale ensuite un consommateur
  oublie, a sa ligne, sans compiler.
- Une surcharge se reconnait a `OverWrite=`, jamais a un nom en `u` ; tout se compare sans casse.
- Les fichiers de RecordSql de **Divalto Search** (en-tete « RecordSQL pour Divalto Search » : 13
  `*_sd.dhsq` au standard X.13) servent a l'indexation de la recherche, hors du code et des ecrans :
  un RecordSql sans consommateur y est **utilise**, et l'outil le dit -- a garder.
- Le `.dhsq` d'un `.dhoq` n'est dans aucune racine : « definition introuvable en source ». L'objet
  compile n'est jamais lu.

---

## Workflow complet

### 1. Generer le fichier .dhsq

Mode autonome (calcul des tokens integre) :

```
py generating-recordsql/scripts/generate_rsql.py \
    --params --domaine {DOMAINE} --entite {ENTITE} --table {TABLE_SQL} \
    --champ-cle {CHAMP_CLE} --description "{DESCRIPTION}" \
    --output "{fichier_rsql}"
```

Mode tokens JSON (si les tokens sont deja calcules) :

```
py generating-recordsql/scripts/generate_rsql.py \
    --file tokens.json --output "{fichier_rsql}"
```

### 2. Valider le fichier genere

```
py generating-recordsql/scripts/validate_rsql.py \
    --path "{fichier_rsql}" --tokens tokens.json --search-dir "{CHEMIN_FICHIERS}"
```

`--search-dir` : le repertoire des dictionnaires (`.dhsd`) du standard livre. Sans lui, RSQ01 ne
peut pas savoir si une table a un champ `Dos`, et le dit dans `non_verifie` au lieu de conclure.

### 3. Corriger si erreurs

- **RSQ01 (Dos = MZ.Dos absent)** : erreur critique, le template l'inclut automatiquement — si absent d'un fichier genere, le template est corrompu. Sur un fichier existant, lire aussi `non_verifie` : RSQ01 y va quand le dictionnaire d'une table est introuvable
- **RSQ02 (OverWrittenBy absent)** : le template l'inclut automatiquement
- **RSQ06 (encodage)** : le script ecrit en ISO-8859-1+CRLF — si erreur, utiliser le skill `writing-diva-files` pour convertir le fichier

### 4. Verifier l'encodage

Le generateur **relit** le fichier qu'il vient d'ecrire, avec les controles du verificateur
de `writing-diva-files` (encodage, mojibake, BOM, CRLF, CRLF final, ligne physique de plus
de 251 caracteres), et compare le fichier relu a ce qu'il voulait ecrire. Un ecart donne
`conforme: false` et exit 2 : ne pas enchainer sur la compilation.

> **La description est recopiee telle quelle dans 2 lignes du template.** Mesure sur
> l'entite d'exemple (`FamRglt`) : jusqu'a **196 caracteres**, aucune ligne ne depasse 251 ;
> au-dela, XWin refuse d'**ouvrir** le fichier (le compilateur, lui, l'accepte). La borne
> exacte depend aussi des noms recopies sur les memes lignes. En cas d'ecart « ligne >
> 251 » : raccourcir la description et regenerer.

Pour un fichier modifie ensuite a la main, `writing-diva-files/scripts/verify_encoding.py`
reste le verificateur.

---

## Validation

Le script `validate_rsql.py` verifie 10 regles (RSQ01-RSQ06 anti-patterns DIVA, RSQ07-RSQ09 jointures, RSQ10 grammaire du `Case` -- detail dans [reference/recordsql-anti-patterns.md](reference/recordsql-anti-patterns.md)) :

| Regle | Severite | Quoi |
|-------|----------|------|
| RSQ01 | error (warning si la lecture de tous les dossiers est annoncee) | Filtre multi-dossier `Dos = MZ.Dos` (ou une autre forme du standard ; muet sur une surcharge, sur une absence declaree `; Pas de MZ.Dos : <raison>`, et sur une table sans champ `Dos`, lu au dictionnaire ; avertissement si un commentaire du RecordSql, ou l'en-tete Divalto Search, annonce la lecture de tous les dossiers) |
| RSQ02 | warning | `OverWrittenBy` present |
| RSQ03 | warning | Nom RecordSql coherent avec tokens |
| RSQ04 | error | Sections `<SELECT>` et `<FROM>` presentes, dans chaque RecordSql (balises en casse libre) |
| RSQ05 | warning | `DefaultDictionary` coherent |
| RSQ06 | error | Encodage ISO-8859-1 + CRLF |
| RSQ07 | warning | Chaque table implicite dans `<FROM>` apparait dans `<WHERE>` (jointures) |
| RSQ08 | warning | Syntaxe `LEFT JOIN <table> [alias] ON <condition>` bien formee |
| RSQ09 | error | Un lien `USING` dont le cas aiguille par `SwitchSql R.Champ` exige `Public Record ... R` dans le RecordSql (lu dans le `.dhsj`) |
| RSQ10 | error | `Case Nom()` : un case sans parametre se declare sans parentheses |

Avec `--tokens`, des verifications croisees supplementaires sont effectuees (RSQ03, RSQ05).

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `scripts/generate_rsql.py` | Genere le fichier .dhsq, puis le **relit** ; ou, avec `--agregat`, le bloc seul d'une requete d'agregat a inserer dans un .dhsq existant | `--params` (autonome) ou JSON tokens (stdin/fichier) + optionnels `--skeleton`, `--case`, `--style interface`, `--database`, `--ecraser` + --output ; ou `--agregat max\|count --dans --table --nom --sortie` | JSON `{path, encoding, line_endings, bytes, tokens_used, conforme, ecarts}` + fichier .dhsq. `encoding`, `line_endings` et `bytes` sont **mesures sur le fichier** (`us-ascii` si aucun accent : sous-ensemble valide de l'ISO-8859-1). `conforme: false`, la liste `ecarts` et exit 2 des que la relecture trouve un ecart |
| `scripts/validate_rsql.py` | Valide un .dhsq existant (RSQ01-RSQ10) ; sur une surcharge (`OverWrite=`), ecarte ce que la surcharge n'a pas a porter | --path fichier [+ --tokens JSON] [+ --search-dir REP, repetable : ou chercher les dictionnaires .dhsd et .dhsj] | JSON rapport (errors/warnings ; `non_verifie` : dictionnaire introuvable ; `ecartes` : controles ecartes et pourquoi) ; exit 0 si valide (avertissements compris), 1 des qu'une erreur ; 2 sans verdict (erreur d'utilisation, fichier introuvable ou illisible) |
| `scripts/locate_rsql.py` | Trouve les RecordSql qui lisent une table, leurs consommateurs et leurs surcharges ; ou un RecordSql, sa definition fusionnee et tous ses consommateurs -- lecture seule des sources | `--source-root REP` (repetable) + `--table T` ou `--recordsql X.dhoq:NOM` [+ `--json`] | texte, ou JSON `{resultats, message}` ; exit 0 trouve, 1 rien trouve, 2 racine illisible ou argument invalide |
| `scripts/templates/recordsql.dhsq.j2` | Template Jinja2 (multi-table) | (utilise par generate_rsql.py) | — |
| `scripts/templates/recordsql-agregat.dhsq.j2` | Template du bloc d'agregat | (utilise par generate_rsql.py --agregat) | — |
| `scripts/_naming.py` | Calcul des tokens de nommage (vendored) | (utilise par generate_rsql.py en mode --params) | — |
| `reference/skeletons/*.skel.json` | Bibliotheque de squelettes : 8 super-patterns pre-configures | (charge par generate_rsql.py via --skeleton) | — |

---

## References

- **Structure complete d'un RecordSql** : Voir [reference/recordsql-structure.md](reference/recordsql-structure.md)
- **Regles RSQ01-RSQ10 avec exemples** : Voir [reference/recordsql-anti-patterns.md](reference/recordsql-anti-patterns.md)
- **Surcharge .dhsq (delta strict, groupe `[communs]`)** : Voir [reference/dhsq-overwrite-pattern.md](reference/dhsq-overwrite-pattern.md) — entetes overwrite/overwrittenby, les 9 interdits empiriques, convention de rattachement
- **Arbitrage downgrade RecordSQL (migration de SP)** : Voir [reference/recordsql-downgrade-arbitration.md](reference/recordsql-downgrade-arbitration.md) — diff texte trompeur (SELECT * couple a la structure dico), collapse de chaine OverWrite, regle des 3 conditions. Complete `migrating-erp-downgrade`.
- **Callbacks, MandatoryColumns, jointures avancees** : Voir [reference/recordsql-api-reference.md](reference/recordsql-api-reference.md)
- **Patterns observes dans le corpus (advisory, snapshot de fraicheur inconnue)** : Voir [reference/corpus-patterns.md](reference/corpus-patterns.md) — signatures de jointure, super-patterns, angles morts du generateur. **Croiser avec le filesystem X.13 avant decision.**
- **Bibliotheque de squelettes** : Voir [reference/skeletons-catalogue.md](reference/skeletons-catalogue.md) — 8 super-patterns pre-configures (fichiers .skel.json dans `reference/skeletons/`).
