# Structure d'un fichier RecordSql (.dhsq)

## Contenu

- Vue d'ensemble
- En-tete DictionarySql
- Section RecordSql
- Section SELECT
- Section FROM
- Section WHERE
- Section ORDERBY
- Colonnes calculees et jointures
- Fichier dedie vs fichier multi-entites

---


Source : squelettes internes + fichier ERP reel `rtrstab.dhsq`.

---

## Vue d'ensemble

Un RecordSql est une vue SQL declarative en syntaxe XML/DIVA. Il definit comment acceder a une table SQL depuis le framework Divalto.

```
<DictionarySql ...>     ← En-tete : dictionnaire, surcharge, module info
  <RecordSql Name=...>  ← Definition du RecordSql
    Public Record ...    ← Records partages (MZ pour multi-dossier)
    <SELECT> ...         ← Colonnes selectionnees
    <FROM ...> ...       ← Table source + droits Insert/Update/Delete
    <WHERE> ...          ← Filtre obligatoire + Cases nommes
    <ORDERBY> ...        ← Ordres de tri nommes
```

---

## En-tete DictionarySql

```xml
<DictionarySql DefaultDictionary={DICT}.dhsd DataBase=DAV
    overwrittenby="{overwrittenby_rsql}"
    ModuleInfo='$Id: {fichier_rsql} 1 {date} user $'>
```

| Attribut | Role | Obligatoire |
|----------|------|:-----------:|
| `DefaultDictionary` | Dictionnaire par defaut pour les tables | Oui |
| `DataBase` | Base de donnees logique (toujours `DAV`) | Oui |
| `overwrittenby` | Nom de la surcharge possible (personnalisation client) -- elle peut ne pas exister ; seule celle-ci est chargee avec la base | Oui (RSQ02) |
| `ModuleInfo` | Version du fichier (format `$Id:`) | Oui |

---

## Section RecordSql

```xml
<RecordSql Name={NomVue} Comment="{Description}" ZoomOptimize=Yes>
Public Record A5DD.dhsd    MZ
```

- **Name** : nom unique du RecordSql (attention a la non-collision avec le Record — voir naming-diva-entities)
- **Comment** : description metier
- **ZoomOptimize=Yes** : optimisation de chargement pour les zooms
- **Public Record A5DD.dhsd MZ** : necesaire pour acceder a `MZ.Dos` (filtre multi-dossier)

---

## Section SELECT

```xml
<SELECT>
    {TableSQL}.*
```

`{TableSQL}.*` selectionne toutes les colonnes de la table. Pour des jointures, ajouter les colonnes des tables jointes avec alias `as`.

---

## Section FROM

```xml
<FROM Insert=Yes Update=Yes Delete=Yes>
    {TableSQL}
```

Les attributs `Insert`, `Update`, `Delete` controlent les droits DML sur la table.

---

## Section WHERE

```xml
<WHERE>
    {TableSQL}.Dos = MZ.Dos            ← Filtre multi-dossier OBLIGATOIRE (RSQ01)

    Case Equal_{ChampCle}(char code)   ← Recherche exacte par cle
        {TableSQL}.{ChampCle} = code

    Case Like_{ChampCle}(char code)    ← Recherche partielle par cle
        {TableSQL}.{ChampCle} LIKE code

    Case Like_Libelle(char libelle)    ← Recherche partielle par libelle
        {TableSQL}.Libelle LIKE libelle

    Case Exists(char code)             ← Test d'existence
        {TableSQL}.{ChampCle} = code

    Case PK(char code)                 ← Recherche par cle primaire
        {TableSQL}.{ChampCle} = code

    Case ID(Int id)                    ← Recherche par ID SQL auto-genere (casse libre : Int = int)
        {TableSQL}.{TableSQL}_ID = id
```

Le filtre `{TableSQL}.Dos = MZ.Dos` est **en dehors de tout Case** — il s'applique a toutes les requetes. C'est une **obligation de securite** pour le multi-dossier.

**Typage des parametres de Case** : les parametres declares entre parentheses d'un
Case (`<Where>`, mais aussi `<Having>` / `<SubQuery>`) prennent un type comme `char`, `int`,
`date`. **La casse est LIBRE** : `CHAR`, `INT`, `DATE` (capitalises) compilent aussi bien que
les minuscules. Le seul piege : le type **`long` n'est pas valide** dans une condition
`<Where>` (quelle que soit la casse) : il est hors de la grammaire documentee (#34) ;
utiliser **`int`**. (Le linter detecte ce cas -- regle R08 de `linting-diva-code`, qui ne
flague QUE `long`, jamais la casse.)

**`Case` sans parametre : pas de parentheses a la declaration, des parentheses vides a
l'appel.** Dans la grammaire du `<Where>`, le groupe entre parentheses est facultatif, mais
s'il est ecrit il contient au moins un parametre type
(`case Nom [ ( type param [, ...] ) ] [Commentaire]`). Des parentheses **vides** a la
declaration ne compilent pas : `Case Actif()` est refuse (issue #568). Le validateur le
signale avant la compilation (regle RSQ10).

```xml
<WHERE>
    {TableSQL}.Dos = MZ.Dos
    Case Actif                         <- declaration : PAS de parentheses
        {TableSQL}.HsDt IS NULL
```

```
MonRS.Where.Actif()                    ; appel : parentheses VIDES, comme MonRS.OrderBy.Par_Code()
```

Standard X.13 (267 `.dhsq`) : 2 279 `Case` du `<Where>` sans parentheses, 23 926 avec
parametres, **aucun** `Case Nom()` ; les conditions sans parametre y sont choisies par
`.Where.Nom()` (1 159 appels), jamais par `.Where.Nom` seul -- `.Where.Nom.AddAndCondition(v)`
est l'accumulation, autre chose. `<OrderBy>` suit la meme regle (`Case Par_Code "Par code"`
declare, `.OrderBy.Par_Code()` appele).

**Dates vides : une ligne sans date sort d'un filtre par plage.** En X.13, les 3 784 colonnes de
date de la base sont NULL-ables, et une date non renseignee y vaut NULL (601 des 1 243 colonnes
de date mesurees en contiennent). Une comparaison avec NULL n'est jamais vraie : `BETWEEN`, `<=`
ou `>=` retirent la ligne, sans erreur -- sur la table des articles, « date de fin `<= 31/12/2999` »
garde 6 lignes sur 1 949. Garder la ligne ou non est une decision metier, champ par champ. Pour la
garder, l'`OR` s'ecrit **dans le corps d'une seule `Case`**, entre parentheses :

```xml
    Case Between_DelDt_OrNull(Date DateDebut, Date DateFin)
        (MVTL.DelDt IS NULL OR MVTL.DelDt BETWEEN DateDebut AND DateFin)
```

C'est la forme du standard (434 `Case` de date sur 1 464 reintegrent les dates vides, toujours
dans la meme `Case`), souvent declaree a cote de la `Case` stricte avec le suffixe `_OrNull`
(`gtrspce.dhsq` : `Between_DelDt` et `Between_DelDt_OrNull`). Une telle `Case` s'accumule en ET
avec les autres criteres sans dommage. **Ne pas** la reconstruire par deux `Case` combinees par
`AddOrCondition` dans la meme accumulation : le texte produit devient `(A) OR (B) AND (C)`, et la
condition voisine ne filtre plus rien (issue #608). Le generateur ecrit cette forme avec les types
`between_or_null`, `inf_equal_or_null` et `sup_equal_or_null`.

---

## Section ORDERBY

```xml
<ORDERBY>
    Case Par_Code         "Par {ChampCle}"
        {TableSQL}.Dos
        {TableSQL}.{ChampCle}

    Case Par_Libelle      "Par libelle"
        {TableSQL}.Dos
        {TableSQL}.Libelle
        {TableSQL}.{ChampCle}
```

Le `Dos` est toujours le premier critere de tri (coherent avec le filtre WHERE).

---

## Colonnes calculees et jointures

Source : documentation RecordSql (pages « Select », « Join », « From », « Optimisation d'un
RecordSql pour le ZoomSql ») et mesure sur les 267 `.dhsq` du standard X.13 (numeros de ligne
de cette version) (#813).

### Colonne calculee (expression)

```
Expression as NomUnique { (Format) | (>Dictionnaire.dhsd Champ) } [ Name='nom' ] [ NoActivate ] [ GroupBy=yes|no ]
```

- Le typage est **toujours** obligatoire : une reference au dictionnaire `(>GTFDD.dhsd Mt)`
  ou un format de stockage `(10,2)`.
- `Name=` est **obligatoire des que le RecordSql porte `ZoomOptimize=Yes`** (page « Optimisation
  d'un RecordSql pour le ZoomSql » : « la présence de cet attribut entraîne la nécessité de donner
  un "Name" aux expressions »). Hors ZoomOptimize, il est facultatif.
- Mesure : dans les RecordSql `ZoomOptimize=Yes` du standard, chaque expression porte un
  typage et un `Name` (1 313 typees par le dictionnaire, 48 par un format, aucune sans).

### A quoi renvoie le `Name`

Le `Name` sert au zoom a retrouver les jointures necessaires au calcul de la colonne : il renvoie
a une jointure, a la table du `<FROM>` ou a un tri (table ci-dessous).

```
<SELECT>
    COALESCE(CLI.Nom, FOU.Nom) as NomTiers (>GTFDD.dhsd Nom) Name='Tiers_Nom'
<LeftJoin Name='Zoom' ColumnNames='Tiers_Nom' NoActivate>
    CLI as CLI
    USING Client
<LeftJoin Name='Zoom' ColumnNames='Tiers_Nom' NoActivate>
    FOU as FOU
    USING Fournisseur
```

| Le `Name` vaut | Exemple du standard | Occurrences (ZoomOptimize=Yes) |
|----------------|---------------------|-------------------------------:|
| un nom de la liste `ColumnNames=` d'une jointure (separateur `;`) | `gtrsalo.dhsq:14` avec `:24` et `:27` | 785 |
| la table (ou l'alias) du `<FROM>` | `gtrsalo.dhsq:23`, `a5rscal.dhsq:16` | 507 |
| le nom par defaut d'une jointure : sa table, ou son alias | `gtrscbn.dhsq:1222` | 68 |
| un nom de la liste `ColumnNames=` d'une `Case` d'`<OrderBy>` | `ccrsecr.dhsq:2157` | 2 |

Forme minimale sans jointure : `Name='<TABLE_DU_FROM>'`. **`NoActivate` n'en fait pas partie** :
il retire la colonne de la requete par defaut, et elle ne se calcule plus que si un programme
l'active (`RecordSql.Column.Activate`). 147 des 507 colonnes nommees d'apres la table du
`<FROM>` n'ont pas `NoActivate` (`gtrsalo.dhsq:23`).

### Colonne simple d'une table jointe

```
{ table | alias }.Champ [ as NomUnique ] [ NoActivate ] [ GroupBy=yes|no ]
```

Exemple :

```
    CLI.Nom as NomClient
```

Ni typage ni `Name` : le zoom retrouve la jointure par l'alias de la table. Mesure : aucune
des 12 847 colonnes simples du standard (dont 10 764 de tables jointes) ne porte de typage ou
de `Name` ; `NoActivate` y est admis. Pour typer ou nommer une colonne simple, le standard
l'ecrit entre parentheses, ce qui en fait une expression :
`(C8.Etb) as Etb (>ccfdd.dhsd Etb) Name='C8_Etb'` (`ccrsecr.dhsq:2118`).

Sans `as`, le code lit la colonne sous le nom `<Instance>.<Alias>_<Champ>` (avec `as`,
`<Instance>.NomUnique`), et un masque la lie sous la meme forme,
`donnee=<recordsql>,<alias>_<champ>,<instance>` (`donnee=specart,article_des,specart`,
`coezbas110_sql.dhsf`) : skill `coding-diva-advanced`,
[recordsql-advanced.md](../../coding-diva-advanced/reference/recordsql-advanced.md), section
« Lire une colonne d'une table jointe ».

### Table d'un autre dictionnaire

```
<LeftJoin Name='Zoom'>
    GTFDD.dhsd CLI as Client
    USING Client_MZ
```

Une table absente du `DefaultDictionary` se prefixe par son dictionnaire, dans `<FROM>` comme
dans une jointure (`pvrstick.dhsq:65-67`). `USING` cherche alors la jointure dans le `.dhsj`
de ce dictionnaire ; `ON` reste possible. Mesure : aucune jointure sans prefixe vers une table
d'un autre dictionnaire ; 2 791 jointures prefixees vers un autre dictionnaire. Le prefixe du
dictionnaire par defaut est admis (786 jointures).

---

## Fichier dedie vs fichier multi-entites

Le ERP standard utilise des fichiers **multi-entites** (ex: `rtrstab.dhsq` contient toutes les RecordSql du domaine Retail). Le skill genere un fichier **dedie par entite** (ex: `rtlrsfamrglt.dhsq`) pour simplifier la gestion et la surcharge.

Les deux approches sont valides. Le fichier dedie est recommande pour les nouvelles entites.
