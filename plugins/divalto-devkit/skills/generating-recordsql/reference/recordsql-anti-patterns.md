# Anti-patterns RecordSql — Regles RSQ01-RSQ10

Anti-patterns RecordSql : le digest livré avec ce skill.

---

## Regles verifiees par validate_rsql.py

| Regle | Severite | Description | Detection | Regle linter |
|-------|----------|-------------|-----------|--------------|
| RSQ01 | **error** (warning si la lecture de tous les dossiers est annoncee) | Filtre dossier absent dans la section WHERE | Analyse du contenu entre `<WHERE>` (casse libre) et la balise suivante, hors commentaires ; muet sur une surcharge | `R01` |
| RSQ02 | warning | `OverWrittenBy` absent dans le `<DictionarySql>` | Recherche dans l'en-tete | `R02` |
| RSQ03 | warning/error | Nom RecordSql vide ou incoherent avec les tokens | Comparaison `Name=` vs `NomVue` attendu | -- |
| RSQ04 | **error** | Section `<SELECT>` ou `<FROM>` manquante dans un RecordSql | Recherche des balises, casse libre, RecordSql par RecordSql | -- |
| RSQ05 | warning | `DefaultDictionary` absent ou incoherent avec les tokens | Comparaison avec `DICT` attendu | -- |
| RSQ06 | **error** | Fichier pas en ISO-8859-1 + CRLF | Analyse binaire du fichier | -- |
| RSQ07 | warning | Table implicite du `<FROM>` sans reference dans le `<WHERE>` | Extraction des tables de FROM hors LEFT JOIN, recherche de `<table>.` dans WHERE, RecordSql par RecordSql | -- |
| RSQ08 | warning | Syntaxe `LEFT JOIN` mal formee | Attendu `LEFT JOIN <table> [alias] ON <condition>` (le `ON` peut suivre a la ligne), hors commentaire | -- |
| RSQ09 | **error** | Lien `USING` dont le cas aiguille par `SwitchSql R.Champ` sur un record `R` que le RecordSql ne declare pas en `Public Record` | Lecture du cas dans le `.dhsj` ; heritage des `Public Record` du standard dans une surcharge | -- |
| RSQ10 | **error** | `Case Nom()` : un case sans parametre declare avec des parentheses vides | Ligne `Case Nom()`, hors commentaire | -- |

> **La colonne « Regle linter ».** `validate_rsql.py` et `lint_diva.py` verifient
> parfois la meme chose et le disent avec deux codes : c'est le prix d'un prefixe par
> outil, et cette colonne fait le lien. Une cellule vide n'est pas un oubli -- elle
> dit que la verification n'existe que du cote producteur. `RSQ06` merite un mot : le
> linter controle bien l'encodage, mais seulement sur `.dhsd`, `.dhsf`, `.dhpt` et
> `.dhps` -- son registre n'applique aucune regle d'encodage au `.dhsq`.

---

## Detail des regles

### RSQ01 — Filtre multi-dossier (ERREUR CRITIQUE)

**Anti-pattern :** RecordSql sans `{TableSQL}.Dos = MZ.Dos` dans le WHERE.

**Risque :** Faille de securite — acces aux donnees de **tous les dossiers** au lieu du dossier courant uniquement.

**Bonne pratique :** Toujours inclure le filtre en dehors de tout `Case`, juste apres `<WHERE>`.

```xml
<WHERE>
    RtlFamRglt.Dos = MZ.Dos    ← OBLIGATOIRE
    ...
```

**Ce que le controle reconnait**, les formes du standard : `X.Dos = MZ.Dos` (casse libre, et
`MZ.DosCpt`...), `#DOSCOMMUN` (les branches d'un aiguillage `SwitchSql` du standard portent l'un
ou l'autre), le dossier passe en parametre (`X.Dos = Dos`), le dossier d'un `Public Record` du
RecordSql (`T000.Dos = XQ.Dos`, `a5rsetlgescom.dhsq`). Ne comptent pas : une jointure
(`X.Dos = Y.Dos`, Y etant une table et non un `Public Record` du RecordSql), un filtre en
commentaire, de ligne ou de fin de ligne. La balise se lit en casse libre : le standard ecrit
aussi `<Where>` et `<where>`.

- **Surcharge** (`OverWrite=` non vide dans `<DictionarySql>`) : non signalee. La documentation
  Divalto : « Les criteres ajoutes sont lies aux criteres existants par un ET Logique (AND) ».
- **Lecture multi-dossier voulue** : la declarer par un commentaire dans le `<WHERE>`, comme le
  standard (`gtrsdhb.dhsq`) : `; Pas de MZ.Dos : <raison>`. Le controle se tait. C'est la seule
  facon de la declarer.
- **Lecture de tous les dossiers annoncee, sans la marque** : avertissement, et non erreur, quand
  le `Comment=` du RecordSql, ou le bloc de commentaires juste au-dessus de sa balise, dit « tous
  les dossiers » ou « multi-dossier » (`rcrsrec.dhsq` : `Comment='DetailHistRec sur tous les
  dossiers'` ; `gtrspce.dhsq` : `;pour recherche selon ID en multi-dossier`), et dans un fichier de
  Divalto Search (en-tete « RecordSQL pour Divalto Search » ; la documentation, chapitre Search,
  page « Field commun », fait du dossier un champ de filtrage de la recherche). Le nom seul ne
  compte pas : au standard, `T000_All` veut dire « tous les champs ». Sans aucun de ces indices,
  l'absence reste une erreur. Pour faire taire l'avertissement : la marque ci-dessus.
- **Table sans champ `Dos`** (table d'echange, de log, commune) : il n'y a rien a filtrer, le
  controle se tait. Il le sait en lisant le dictionnaire de chaque table du `<FROM>` (le
  `defaultDictionary`, ou celui qui prefixe la table), cherche a cote du fichier puis dans les
  repertoires `--search-dir`. Dictionnaire ou table introuvable : le constat va dans
  `non_verifie`, pas dans les erreurs. Au standard X.13, avec ses dictionnaires : 261 constats
  sans cette lecture, 45 avec, tous sur une table qui a un champ `Dos` -- 23 erreurs et 22
  avertissements de lecture annoncee (18 en fichier de Divalto Search, 4 par commentaire).
- **Le second controle RSQ01** (`Public Record A5DD.dhsd MZ` absent, warning) ne parle que si le
  fichier emploie `MZ.` : sans `MZ.`, la declaration ne sert a rien.

### Surcharge -- ce qui est ecarte

Sur une surcharge (`OverWrite=` non vide), le validateur ecarte ce que la surcharge herite du
standard ou n'a pas le droit d'ecrire (voir
[dhsq-overwrite-pattern.md](dhsq-overwrite-pattern.md), « les 9 interdits ») : RSQ02
(`OverWrittenBy`), RSQ04 (`FROM` interdit, erreur 61), RSQ05 (`DefaultDictionary` herite) et les
deux controles RSQ01 (un `Public Record` y provoque l'erreur 15). La cle `ecartes` du rapport
les nomme, avec leur raison.

### RSQ02 — OverWrittenBy (WARNING)

**Anti-pattern :** `overwrittenby` absent de `<DictionarySql>`.

**Risque :** Impossible de surcharger le RecordSql cote client (personnalisation bloquee).

**Bonne pratique :**
```xml
<DictionarySql ... overwrittenby="{prefix_db}rs{base}u.dhoq" ...>
```

### RSQ03 — Nom RecordSql (WARNING/ERREUR)

**Anti-pattern :** Nom du RecordSql vide, ou ne correspondant pas au `NomVue` calcule.

**Risque :** Erreur de compilation ou incoherence entre les fichiers de l'entite.

### RSQ04 — SELECT et FROM (ERREUR)

**Anti-pattern :** Sections `<SELECT>` ou `<FROM>` manquantes.

**Risque :** RecordSql invalide — le compilateur rejette le fichier.

### RSQ05 — DefaultDictionary (WARNING)

**Anti-pattern :** `DefaultDictionary` absent ou pointant vers le mauvais dictionnaire.

**Risque :** Les tables ne sont pas trouvees a la compilation.

### RSQ06 — Encodage (ERREUR)

**Anti-pattern :** Fichier en UTF-8 ou avec des fins de ligne LF.

**Risque :** Corruption a la compilation. Tous les fichiers `.dhsq` doivent etre en ISO-8859-1 + CRLF.

---

### RSQ07 — Coherence FROM / WHERE (WARNING)

**Anti-pattern :** une table declaree dans `<FROM>` (hors `LEFT JOIN`) n'apparait dans aucune
condition du `<WHERE>`.

**Risque :** produit cartesien. La table est jointe sans condition, donc chaque ligne de
la table principale est multipliee par toutes les lignes de la seconde.

**Heuristique du controle** : la premiere table de `<FROM>` est la table principale et n'est pas
verifiee ; pour chacune des suivantes, le controle cherche `<table>.` dans le `<WHERE>`.
C'est un warning et non une erreur : une jointure peut etre exprimee autrement que par
un prefixe de table.

---

### RSQ08 — Syntaxe LEFT JOIN (WARNING)

**Anti-pattern :** un `LEFT JOIN` qui ne suit pas la forme `LEFT JOIN <table> [alias] ON <condition>`.

**Risque :** le RecordSql ne compile pas, ou la jointure est silencieusement ignoree selon
la forme employee.

---

### RSQ09 — Lien USING aiguille sans son record public (ERROR)

Un lien `USING` se resout dans le dictionnaire de jointures (`.dhsj`). Quand le cas du lien
aiguille par `SwitchSql Record.Champ(n)`, ce record doit etre declare en `Public Record` dans le
RecordSql **appelant** (documentation : « Record etant obligatoirement un record public »), meme
quand le `.dhsj` est celui du standard, intact (issue #812).

```xml
<RecordSql Name=ZzNatureProduit>
Public Record 'A5DD.dhsd'  MZ
Public Record 'GTFDD.dhsd' T000        <- exige par le SwitchSql du cas NatureProduit_ProdNat
...
<LeftJoin>
    T036 AS Nature
    USING NatureProduit_ProdNat(...)
```

Le validateur ouvre le `.dhsj` (a cote du fichier ou par `--search-dir`), lit le cas du lien, et
compare ses selecteurs `SwitchSql` aux `Public Record` du RecordSql ; dans une surcharge, un
RecordSql qui surcharge un RecordSql du standard herite de ses `Public Record`. `.dhsj`
introuvable : `non_verifie`. Au standard X.13, 2 481 liens sur 2 481 vers un cas aiguille sont dans
un RecordSql qui declare le selecteur. Les 8 selecteurs du standard et leur declaration :

| Selecteur | Declaration |
|-----------|-------------|
| `T000` | `Public Record 'GTFDD.dhsd' T000` |
| `CZ` | `Public Record 'CCFDD.dhsd' CZ` |
| `PSOC_COMMUN` | `Public Record 'PPFDD.dhsd' PSOC PSOC_COMMUN` |
| `SOCCRM_COMMUN` | `Public Record 'GTFDD.dhsd' SOCCRM SOCCRM_COMMUN` |
| `COSOCXP` / `DOSOCXP` / `GMSOCXP` / `QUSOCXP` | `Public Record 'COFDD.dhsd' COSOCXP`, `'DOFDD.dhsd' DOSOCXP`, `'GMFDD.dhsd' GMSOCXP`, `'QUFDD.dhsd' QUSOCXP` |

Voisins du meme mecanisme, non controles : un lien `_MZ` emploie `MZ.Dos` (il faut `MZ`), un lien
`_SEARCH` emploie l'alias d'une jointure `T000 as SEARCH_T000` que l'appelant porte.

---

### RSQ10 — Case Nom() : parentheses vides (ERROR)

Un `Case` sans parametre se declare **sans** parentheses et s'appelle **avec** :

```xml
<WHERE>
    Case Actif                     <- et non Case Actif()
        T.HsDt IS NULL
```

```
MonRS.Where.Actif()
```

La grammaire n'admet de parentheses que si elles contiennent au moins un `type nom` : `Case
Actif()` ne compile pas (issue #568). Au standard X.13 : 2 279 `Case` sans parentheses, aucun a
parentheses vides. Detail : [recordsql-structure.md](recordsql-structure.md), section WHERE.

---

## Validation croisee avec les tokens

Quand `--tokens` est fourni a `validate_rsql.py`, les verifications supplementaires sont :
- RSQ03 : `Name=` vs `NomVue` du JSON
- RSQ05 : `DefaultDictionary=` vs `DICT` du JSON

Sans `--tokens`, seules les verifications structurelles sont effectuees.
