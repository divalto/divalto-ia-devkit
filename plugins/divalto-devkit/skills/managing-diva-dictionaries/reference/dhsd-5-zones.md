# Les 5 zones a modifier pour ajouter une table dans un .dhsd

## Contenu

- Vue d'ensemble
- Zone 1 : [CHAMP] -- Declaration des champs
- Zone 2 : [TABLE] -- Structure de la table
- Zone 3 : [BASE] -- Fichier physique
- Zone 4 : [INDEX] -- Definition d'index
- Zone 5 : [INDEXL] -- Mapping base/table/index

---


Structure d'un dictionnaire `.dhsd` : le digest livré avec ce skill.

---

## Vue d'ensemble

Pour ajouter une table dans un dictionnaire, il faut modifier **5 zones** dans l'ordre :

```
[CHAMP] -> [TABLE] -> [BASE] -> [INDEX] -> [INDEXL]
```

Chaque zone est triee par ordre alphabetique de son nom. Le fichier est en ISO-8859-1 + CRLF.

---

## Zone 1 : [CHAMP] -- Declaration des champs

Un bloc `[CHAMP]` par champ metier **nouveau**. Les champs standard (Ce1, Dos, UserCr, UserMo, UserCrDh, UserMoDh, et le groupe UserTrace) existent deja -- ne pas les redeclarer. `Filler` est un mot-cle special sans declaration.

### Format

```ini
[CHAMP]
Version=1,20260101120000,Claude              ,20260101120000,Claude              
Nom=MonChamp,Description du champ,1
Gel=3
Nature=20
NomOdbc=MonChamp
Flags=o,1,n,n,n,n,n,n,n
```

### Champs du bloc

| Ligne | Obligatoire | Valeur |
|-------|-------------|--------|
| `Version=` | Oui | `1,{timestamp},{createur_20car},{timestamp},{modificateur_20car}` |
| `Nom=` | Oui | `{NomChamp},{Description},1` -- toujours `,1` a la fin |
| `Gel=` | Oui | `3` (standard) ou `1` (verrouille) |
| `Nature=` | Oui | Code nature (voir nature-types.md) |
| `NomOdbc=` | Non | Nom pour les requetes ODBC (documentation de l'editeur) -- **pas** le nom de la colonne SQL, qui porte le `Nom=` (mesure : sur 11 242 champs de tables du standard X.13 presentes dans une base X.13 et dont le `NomOdbc` differe, aucune colonne ne porte le seul `NomOdbc`) |
| `Flags=` | Oui | `o,1,n,n,n,n,n,n,n` (standard) |

### U-field (champ reserve distributeur)

Chaque table doit avoir un champ `U{NomTable}`. Declaration :

```ini
[CHAMP]
Version=1,{timestamp},{createur},{timestamp},{modificateur}
Nom=U{NomTable},Reserve distributeur {NomTable},1
Gel=3
Nature={taille_reserve}
NomOdbc=U{NomTable}
Flags=n,1,o,o,n,n,n,n,o
```

**Attention** : Les Flags du U-field sont differents (`n,1,o,o,n,n,n,n,o`).

### Champ reel ou groupe : ce qui a une colonne SQL

Un nom de la zone `[CHAMPS]` d'une table n'a pas toujours de colonne SQL. Un champ qui a des
sous-champs (sa composition est dans le bloc `[CHAMPR]` : `nom=<groupe>` puis `[CHAMPL]`) va en
base lui-meme, par ses sous-champs, ou **les deux** si rien n'est masque (essai ci-dessous). La
documentation de l'editeur de dictionnaire (page « Champs », propriete « Masqué pour SQL ») :
« Si "oui", le champ n’apparaît pas dans le fichier SQL ; il n’est pas créé dans la table SQL. En
effet, les Fichiers de données SQL ne connaissent pas la notion de sous-champ. Lorsqu’un champ a
des sous-champs il faut choisir si c’est le champ ou les sous-champs qui doivent être définis dans
la base SQL. » Exemple, table `Mouv`
du standard : `GrRef` -> `FullRef` (`Ref` + `ArtInd`) + `Sref` (`Sref1` + `Sref2`) ; la base porte
`REF`, `ARTIND`, `SREF1`, `SREF2`, et ni `GRREF`, ni `FULLREF`, ni `SREF`. A l'inverse, `UserCrDh`,
qui a un sous-champ `UserCrDt`, est lui-meme la colonne. Affecter `FullRef` alimente donc les
colonnes de ses sous-champs -- deduit du dictionnaire (`FullRef` recouvre les octets de `Ref` et
d'`ArtInd`), non execute (#637).

**Trancher depuis le dictionnaire : le 4e drapeau de `Flags=` est la case « Masque pour SQL ».**
**Chaque niveau dont le 4e drapeau effectif n'est pas `o` a sa colonne**, et sa composition se
lit encore en dessous de lui : `o` : pas de colonne pour ce niveau ; sinon le niveau a sa colonne,
et chacun de ses sous-champs a la sienne s'il n'est pas `o` lui-meme. Drapeau effectif : celui du
`[PROPLOC]` de la table s'il le redefinit (et ne vaut pas `i`), sinon celui du `[CHAMP]`. Sources :
la documentation dit qu'un champ masque n'est pas cree dans la table SQL, et qu'il faut choisir entre
le champ et ses sous-champs ; qu'un niveau NON masque ait sa colonne, un essai de synchro l'a mesure
sur un niveau de composition (ci-dessous). Verifie dans l'editeur : cocher la case fait passer ce drapeau de `n` a
`o` dans la declaration `[CHAMP]` ; la cocher pour une seule table ecrit, dans cette table, un bloc
`[PROPLOC]` ou le `Flags=` **precede** le `Nom=` du champ qu'il redefinit, `i` voulant dire
« herite de la declaration ». Un `Nom=` sans `Flags=` avant lui ne redefinit pas le drapeau (il
peut redefinir une autre propriete, `ZoomRes=` par exemple). Dictionnaire
fictif :

```ini
[CHAMP]
Nom=GrZz,Groupe,1
Flags=o,1,o,o,n,n,n,n,n
[CHAMP]
Nom=ZzRef,Reference,1
Flags=o,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzInd,Indice,1
Flags=o,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzMedia,Logo,1
Flags=n,1,n,n,n,n,n,n,n
[TABLE]
Nom=ZzTransac,Transaction,1
[CHAMPS]
Nom=GrZz,1,2,N,0,0,N,1
Nom=ZzMedia,21,2,N,0,0,N,1
[/CHAMPS]
[PROPLOC]
Flags=i,i,i,o,i,i,i,i,i
Nom=ZzMedia
[/PROPLOC]
[CHAMPR]
nom=GrZz
[CHAMPL]
Nom=ZzRef,1,0,0,N,1
Nom=ZzInd,16,0,0,N,1
[/CHAMPL]
[/CHAMPR]
```

Colonnes de la table `ZzTransac` : `ZZREF`, `ZZIND` -- ni `GRZZ` (masque : ce sont ses
sous-champs), ni `ZZMEDIA` (masque pour cette table seulement, par son `[PROPLOC]`). Les deux
`Flags=` de cette page en sont deux cas : champ metier `o,1,n,n,...` (colonne), U-field
`n,1,o,o,...` (pas de colonne : ce sont les champs de la surcharge qui en ont).

**Un groupe et ses sous-champs tous non masques : les deux ont leur colonne.** Mesure par un
essai de synchro sur la base d'un projet X.13 : dans le conteneur `U<Table>` d'une surcharge, deux
groupes de 20 octets de deux sous-champs de 10, aucun `[PROPLOC]`. Le groupe a `n` dont les deux
sous-champs sont a `n` a donne **trois** colonnes (`char(20)` et deux `char(10)`), alors que le
groupe recouvre, dans l'enregistrement, les octets de ses deux sous-champs ; le groupe a `o` dont
les deux sous-champs sont a `n` en a donne deux. L'essai
porte sur un seul niveau de composition. Dictionnaire fictif de la meme forme :

```ini
[CHAMP]
Nom=ZzGrA,Groupe non masque,1
Flags=n,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzPrefA,Prefixe,1
Flags=n,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzNoA,Numero,1
Flags=n,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzGrB,Groupe masque,1
Flags=n,1,n,o,n,n,n,n,n
[CHAMP]
Nom=ZzPrefB,Prefixe,1
Flags=n,1,n,n,n,n,n,n,n
[CHAMP]
Nom=ZzNoB,Numero,1
Flags=n,1,n,n,n,n,n,n,n
[CHAMP]
Nom=UZzEssai,Reserve distributeur ZzEssai,1
Flags=n,1,o,o,n,n,n,n,o
[TABLE]
Nom=ZzEssai,Essai,1
[CHAMPS]
Nom=UZzEssai,1,2,N,0,0,N,3
[/CHAMPS]
[CHAMPR]
nom=UZzEssai
[CHAMPL]
Nom=ZzGrA,1,0,0,N,1
Nom=ZzGrB,21,0,0,N,1
[/CHAMPL]
nom=ZzGrA
[CHAMPL]
Nom=ZzPrefA,1,0,0,N,1
Nom=ZzNoA,11,0,0,N,1
[/CHAMPL]
nom=ZzGrB
[CHAMPL]
Nom=ZzPrefB,1,0,0,N,1
Nom=ZzNoB,11,0,0,N,1
[/CHAMPL]
[/CHAMPR]
```

Colonnes de la table `ZzEssai` : `ZZGRA`, `ZZPREFA`, `ZZNOA`, `ZZPREFB`, `ZZNOB` -- `ZZGRA`
recouvre les octets de ses deux sous-champs (deduit du dictionnaire) ; ni `UZZESSAI`, ni `ZZGRB`
(masques).

**Dans les tables que la base porte, le standard masque toujours l'un des deux.** Table `mJoint` de `a5dd.dhsd` : le groupe `CreDh`
est a `n`, et ses sous-champs `CreDt` et `CreHe`, a `n` dans leur `[CHAMP]`, sont masques par le
`[PROPLOC]` de `mJoint` -- la base du standard X.13 ne porte que `CREDH`. Mesure (passe sur toutes
les tables de `verify_synchro.py`, skill `syncing-diva-sql`) : aucun groupe projete avec l'un de ses
sous-champs, ni dans les 1 245 tables de la base du standard X.13 confrontees a ses 27
dictionnaires, ni dans les 1 262 tables de la base d'un projet X.13 confrontees aux memes 27 et aux 2
dictionnaires du projet. Pour corriger un groupe qui a sa colonne en plus de celles de ses
sous-champs : masquer le groupe (ses
sous-champs restent les colonnes) ou masquer ses sous-champs (le groupe reste la colonne, la forme
du standard pour `CreDh`) ; le choix revient au developpeur -- garder la colonne que les requetes du
client lisent deja. `verify_synchro.py` le signale (`info_projection_double`).

Meme passe, sens inverse : 32 niveaux non masques sans colonne, dans 7 tables de la base du standard
X.13 -- tous presents dans la base du projet, absents de celle du standard (mesure) : la base du
standard n'a donc pas recu ces champs des 27 dictionnaires du pack (deduit) ; aucun dans la base du
projet.

**Ne pas conclure « absent de la base, donc groupe »** : `Filler` (bourrage), un tableau
(colonnes `<ELEMENT>_0001`...), une table homonyme, un champ ajoute au dictionnaire et pas encore
synchronise, une table que la base n'a pas -- autant d'absences qui ne sont pas des groupes. Et
la colonne porte le `Nom=` du champ, pas son `NomOdbc=`.

---

## Zone 2 : [TABLE] -- Structure de la table

### Format

```ini
[TABLE]
Version=1,{timestamp},{createur},{timestamp},{modificateur}
Nom={NomTable},{Description},1
NomOdbc={NomTable}
Taille={taille},{taille}
Pack=0,0
CE=Ce1,{ValeurCE}
[CHAMPS]
Nom=Ce1,1,2,N,0,0,N,3
Nom=Dos,{pos_dos},2,N,0,0,N,3
Nom={Champ1},{pos1},2,N,0,0,N,3
...
Nom=UserCr,{pos_usercr},2,N,0,0,N,3
Nom=UserMo,{pos_usermo},2,N,0,0,N,3
Nom=UserCrDh,{pos_usercrdh},2,N,0,0,N,3
Nom=UserMoDh,{pos_usermodh},2,N,0,0,N,3
Nom=Filler,{pos_filler},2,N,0,{taille_filler},N,1
Nom=U{NomTable},{pos_ufield},2,N,0,0,N,3
[/CHAMPS]
```

### Retrouver une structure dans un dictionnaire

Un nom de structure garde dans le dictionnaire la casse de sa declaration (`Xz`, `GtfJq`), alors
que le code le cite souvent en minuscules (`xz`) : DIVA ignore la casse, un `grep` non. La cle
s'ecrit `Nom=` dans toutes les sections, sauf `nom=` dans `[CHAMPR]` (le groupe) et `[LienDico]`.
Mesure sur les 27 dictionnaires du standard X.13 : 3 219 noms de structure sur 3 411 portent une
majuscule, et `grep -n "^nom=xz,"` ne trouve rien dans `gtfdd.dhsd`, qui porte `Nom=Xz,...` (#606).
Chercher sans tenir compte de la casse :

```bash
grep -n -i "^nom=<structure>," <dictionnaire>.dhsd
```

puis lire la section ouverte au-dessus de chaque ligne trouvee -- la meme forme `Nom=` se lit selon
la section au-dessus :

| Section au-dessus | Exemple | Ce que la ligne designe |
|-------------------|---------|-------------------------|
| `[TABLE]` | `Nom=Xz,Communication zoom - programme,1` | la structure : nom, libelle, `1` |
| `[CHAMPS]` d'une structure | `Nom=Qte,252,2,N,0,0,N,1` | un champ de cette structure, a sa position |
| `[TABLES]` d'un `[BASE]` | `Nom=Xq,0` | la structure, rangee dans ce fichier |
| `[CHAMPR]` | `nom=Sel` (minuscule) | un champ groupe (`Sel` de `Xq`) : ses sous-champs suivent dans `[CHAMPL]`, et l'un d'eux peut etre a son tour un groupe (`FamTbD`) |

La liste des champs d'une structure n'est donc pas toute dans son `[CHAMPS]` : un champ groupe s'y
lit sur une ligne, sa composition dans le `[CHAMPR]` de son nom (voir « Champ reel ou groupe »).

**Lire le dictionnaire que resout l'implicite** (standard, correctifs, puis surcharge : skill
`understanding-integrator-workspace`), jamais la copie des dictionnaires que la synchronisation SQL
garde dans le chemin de la base. Les structures memoire (une `[TABLE]` citee dans aucun `[TABLES]`,
sans table SQL, comme `Xz`) ne sont pas synchronisees, et cette copie peut ne pas etre a jour
(skill `syncing-diva-sql`) ; le dictionnaire de l'implicite, lui, est toujours juste.

### Calcul des positions (REGLE FONDAMENTALE)

**Pas de trou** entre les champs :

```
Position(champ N+1) = Position(champ N) + Nature(champ N)
```

Le premier champ (Ce1) commence a la position 1.

### Calcul de la taille

```
Taille = Position(dernier champ) + Nature(dernier champ) - 1
```

La valeur est doublee : `Taille={T},{T}`.

### Ordre des champs dans [CHAMPS]

1. `Ce1` (position 1, Nature=1)
2. `Dos` (Nature=8)
3. Champs metier (par ordre logique)
4. `UserCr` (Nature=20)
5. `UserMo` (Nature=20)
6. `UserCrDh` puis `UserMoDh` (Nature `DH`, 14 octets chacun) -- c'est ce que pose le generateur ; au
   standard, 687 tables portent a leur place le groupe `UserTrace` (Nature=28) qui les regroupe
7. `Filler` (bourrage, Gel=1, 6e champ = taille du bourrage)
8. `U{NomTable}` (reserve distributeur, dernier)

### Format d'une ligne [CHAMPS]

`Nom={NomChamp},{Position},2,N,0,{Repetition},N,{Gel}`

| Champ | Valeur |
|-------|--------|
| Position | Position en octets (commence a 1) |
| 3e | Toujours `2` |
| 4e | Toujours `N` |
| 5e | Toujours `0` |
| Repetition | `0` sauf Filler (= taille bourrage) |
| 7e | Toujours `N` |
| Gel | `3` (standard) ou `1` (Filler, verrouille) |

### CE -- Code enregistrement

`CE=Ce1,{Lettre}` : l'**identifiant** de la table, un code d'un caractere (1-9, puis A-Z) qui
distingue chaque table d'un meme fichier (bloc `[BASE]`) -- deux tables d'un fichier ne portent
jamais la meme valeur ; deux fichiers differents peuvent (CLI dans GTFPCF et DAR dans GTFAT
valent 3). `insert_dhsd_blocks.py --attach-to-base` refuse une valeur deja prise dans le fichier.
Au standard X.13, 248 tables l'ecrivent sur trois chiffres (`CE=CeBin,002`).

---

### `TableInsere=` -- embarquer une table dans une autre

Une table peut **embarquer l'integralite de l'enregistrement d'une autre table**, dans une
fenetre d'octets figee, par une directive placee **dans le `[CHAMPS]`** :

```ini
[CHAMPS]
TableInsere=<table_inseree>,<position>,<longueur>,0,<gel>
Nom=<ChampPropre1>,<position_apres_la_fenetre>,2,N,0,0,N,3
...
[/CHAMPS]
```

Ce n'est pas marginal : le dictionnaire standard `gtfdd` porte **257 directives** dans
**256 tables sur 960** -- plus d'une table sur quatre.

#### Format

| Pos | Champ | Valeurs mesurees (257 directives) |
|-----|-------|-----------------------------------|
| 1 | table inseree | -- |
| 2 | position de debut de la fenetre | `1` dans **239** cas ; sinon la table hote a des champs **avant** la fenetre |
| 3 | longueur de la fenetre | **toujours** la `Taille=` de la table inseree (voir ci-dessous) |
| 4 | -- | `0` dans **257 / 257** |
| 5 | Gel | `1` (252) ou `3` (5) -- meme semantique que le dernier champ d'une ligne `Nom=` |

Les positions restent **cumulatives et sans trou** : les champs propres de l'hote commencent
a `position + longueur`. Une table peut porter **plusieurs** directives consecutives (un cas
mesure avec deux fenetres jointives), et des champs propres **avant** la premiere.

#### La fenetre vaut exactement la taille de la table inseree

Mesure sur les 257 directives, en comparant la longueur declaree a la `Taille=` reelle de la
table inseree :

| Constat | Nombre |
|---------|--------|
| fenetre **==** `Taille=` de la table inseree | **257** |
| fenetre plus grande (marge disponible) | **0** |
| fenetre plus petite (debordement) | **0** |

**Aucune marge, aucune exception.** C'est ce qui rend la suite previsible.

#### Consequence : un champ custom se propage tout seul

Le container `U<NomTable>` de la table inseree est **a l'interieur** de sa propre `Taille=`,
donc **a l'interieur de la fenetre**. Un champ custom ajoute dans ce container par surcharge
est donc automatiquement expose sur **toutes** les tables hotes qui embarquent cette table --
**sans recopie et sans surcharger l'hote**.

C'est le cas d'usage : propager un champ d'une table de base vers une table d'arbre ou
d'affichage. Et c'est aussi une bonne surprise pour qui ne connait pas le mecanisme -- d'ou
cette section.

#### Qui peut casser la fenetre, et qui ne peut pas

| Acteur | Effet sur la fenetre |
|--------|----------------------|
| L'integrateur qui ajoute un champ dans le container `U` de la table inseree | **aucun risque**. Le container est deja compte dans la `Taille=`, donc dans la fenetre. La taille ne change pas. |
| Un changement de version qui fait **grandir la `Taille=`** de la table inseree | **la fenetre devient trop petite** : il n'y a aucune marge. C'est le seul scenario de collision. |

Le second cas se detecte avant de compiler, avec l'outil de comparaison de versions :

```
py managing-diva-dictionaries/scripts/compare_dhsd_versions.py \
    --from <ancien.dhsd> --to <nouveau.dhsd> --only-incompatible
```

Toute table listee en `incompatibles` a change de `Taille=`. Si elle est **inseree** ailleurs
(`grep TableInsere=<nom>` dans le dictionnaire), les fenetres correspondantes sont a
verifier. Voir [dhsd-diff-downgrade.md](dhsd-diff-downgrade.md), section « Compatibilite
binaire ».

> **Non verifie** : la documentation source/editeur xwin mentionnerait une syntaxe `$`
> equivalente. Elle est **absente** des dictionnaires deployes que nous avons examines (qui
> n'utilisent que `TableInsere=`), et le graphe de connaissance ne l'expose pas. Nous ne la
> documentons donc pas -- la forme ci-dessus est celle mesuree sur le standard livre.

---

### `[UNION]` -- des champs superposes

Un bloc `[UNION]` du `[CHAMPS]` superpose plusieurs champs sur une meme zone d'octets :

```ini
[CHAMPS]
Nom=<Champ>,1,2,N,0,0,N,1
[UNION]
TailleUnion=<position>,<longueur>,N,<1 ou 3>
Nom=<Membre1>,1,2,N,0,0,N,3
Nom=<Membre2>,1,2,N,0,0,N,3
[/UNION]
Nom=<ChampSuivant>,<position + longueur>,2,N,0,0,N,3
[/CHAMPS]
```

Mesure sur les 27 dictionnaires du standard X.13 : **10 unions dans 5 tables** (`G8t2` en porte
6), aucune imbriquee. L'union occupe `longueur` octets a partir de `position` : l'element
suivant commence a `position + longueur` dans les 9 cas ou un element suit (la dixieme, dans
`Df`, occupe toute la table : `TailleUnion=1,330`, `Taille=330`). Ses membres ont des positions
**relatives** au debut de l'union : `1` pour les 24 membres mesures.

`validate_dhsd.py` compte une union et une fenetre `TableInsere=` pour leur longueur
(DICT01 / DICT02, voir [dhsd-anti-patterns.md](dhsd-anti-patterns.md)).

## Zone 3 : [BASE] -- Fichier physique

### Format

```ini
[BASE]
Version=1,{timestamp},{createur},{timestamp},{modificateur}
Nom={PrefixeBase}{NomBase},{Description},1
DateM={hash}
Fichier=I,0,{PREFIXEBASE}{NOMBASE}.dhfi
Versionbase=223
DateMIndex={hash}
[TABLES]
Nom={NomTable},0
[/TABLES]
```

### Convention de prefixe

Le prefixe de la base depend du dictionnaire :

| Dictionnaire | Prefixe base |
|-------------|-------------|
| gtfdd.dhsd | Gtf |
| ccfdd.dhsd | Ccf |
| rtlfdd.dhsd | Rtl |
| ggfdd.dhsd | Ggf |
| wmsfdd.dhsd | Wms |
| ppfdd.dhsd | Ppf |
| a5dd.dhsd | A5f |

### Points cles

- `Fichier=I,0,{NOM}.dhfi` : format fixe (le nom est en MAJUSCULES)
- `Versionbase=223` : valeur standard
- Une base peut contenir **plusieurs tables** -- dans ce cas, ajouter la nouvelle table
  dans `[TABLES]`, au **rang alphabetique** (convention verifiee sur les 10 bases
  multi-tables d'un dictionnaire specifique reel de 24 bases). Outille par
  `insert_dhsd_blocks.py --attach-to-base <NomBase>` : **ne pas** creer un second bloc
  `[BASE]`, et **ne pas** se contenter de l'omettre -- sans la ligne dans `[TABLES]` la
  table reste orpheline.
- Pour une nouvelle base, creer un nouveau bloc `[BASE]`
- `DateM` et `DateMIndex` : l'heure de la modification en FILETIME Windows, 16 chiffres
  hexadecimaux majuscules (forme de tous les `DateM` d'index du standard X.13). `DateMIndex`
  date la derniere modification des index du fichier : `add_index.py` la met a jour

---

## Zone 4 : [INDEX] -- Definition d'index

### Format

```ini
[INDEX]
Version=1,{timestamp},{createur},{timestamp},{modificateur}
Nom=Index_A,{Description},1
DateM={hash}
CLE={NomBase},{LettreIndex},{ChampCondition},{Operateur},{Valeur},{ClePrimaire},{TypeIndex},{Reference}
[CHAMPS]
Nom=Dos,1,0,
Nom={Champ1},{pos},0,
Nom={Champ2},{pos},0,
[/CHAMPS]
[/INDEX]
```

### Format CLE

`CLE={NomBase},{Lettre},{ChampCondition},{Operateur},{Valeur},{ClePrimaire},{TypeIndex},{Reference}`

Les positions suivent les proprietes d'un index dans l'editeur de dictionnaire (documentation
Divalto, page Index) : lettre et cle primaire, code condition (champ, condition, valeur), type
d'index SQL et reference pour la table intermediaire.

| Pos | Champ | Description |
|-----|-------|-------------|
| 1 | NomBase | Nom du fichier (bloc [BASE]) |
| 2 | Lettre | Lettre cle, `A`-`Z` ou `a`-`z` (`A` differe de `a`) -- **ou espace** pour un index nomme, suivi d'une ligne `Alias=` (nom de cle) |
| 3 | ChampCondition | Code condition : un champ d'un caractere -- l'identifiant de la table (`Ce1`) ou un champ calcule (`Ce4`...) ; vide sans condition |
| 4 | Operateur | Operateur de la condition : `1` sans condition (pos 3 vide, pos 5 `032`), `2` egalite ; le standard emploie aussi `3`, `6`, `7` (non documentes) |
| 5 | Valeur | Valeur de la condition -- l'identifiant de la table (meme valeur que sa ligne `CE=`) ou la valeur filtree |
| 6 | ClePrimaire | `o` / `n` : la cle donne acces de maniere unique a tous les enregistrements ; une seule par table (1 260 tables sur 1 398 indexees au standard en ont exactement une) |
| 7 | TypeIndex | Type d'index SQL : `1` normal, `2` multi-tables, `3` multi-descriptions, `4` conditionnel, `5` avec identifiant (cf. ci-dessous) |
| 8 | Reference | `o` pour l'index de reference de la table intermediaire d'un type `3` (un seul par lettre), `n` sinon |

22 lignes `CLE=` du standard portent deux valeurs de plus (`n,o`), dont le sens n'est pas documente.

### Position 7 -- les 5 types d'index

Le type dit comment l'index Harmony est traite par une base SQL. Il **se deduit de la composition
de la cle** -- combien de tables la lettre sert, si l'identifiant est dans la cle, quelle condition --
jamais du nommage (lettre ou nom). Definitions de la documentation Divalto (« Declaration des index
dans le dictionnaire ») ; chaque numero est verifie sur l'exemple que cite cette documentation :

| Type | Pos. 7 | Quand | Exemple du standard X.13 | Index au standard |
|------|--------|-------|--------------------------|-------------------|
| **Normal** | `1` | La lettre sert une seule table. Condition = identifiant : ignoree. Condition d'egalite sur un sous-ensemble : le code condition passe en majeur de l'index SQL | CcfTsc `Index_A`, sans condition | 2 256 |
| **Multi-tables** | `2` | La meme lettre sert plusieurs tables, meme composition : table intermediaire SQL | GtfPcf lettre `A` (les tiers) | 4 |
| **Multi-descriptions** | `3` | Une table, plusieurs index de meme lettre a descriptions homogenes ; un seul marque reference (pos. 8) | GtfStat lettre `K` (trois codes representant) | 46 |
| **Conditionnel** | `4` | Une table, condition qui retient un sous-ensemble : table intermediaire SQL. **Obligatoire** si l'operateur n'est pas l'egalite | CcfEcr `Index_D`, ecritures non lettrees (`Ce4,2,1`) | 253 |
| **Avec identifiant** | `5` | La meme lettre sert plusieurs tables et l'identifiant est dans la cle ; meme taille de cle pour toutes (filler si besoin) ; l'identifiant doit etre positionne avant toute lecture | GtfTab lettre `A` (tables de parametres) | 429 |

Un index ajoute a **une** table est donc du type `1`, ou `4` pour un petit sous-ensemble
(`add_index.py`). Un type `0` existe une fois au standard, sens inconnu.

Exemple sur table ART (base GtfAt) : `Index_A` (normal, 1) sur Dos+Ref, `Index_I` (conditionnel, 4) sur Dos+Ean avec `Ce4='1'` (= avec EAN).

### Filtered indexes Divalto

Un index avec position 7 = `4` est materialise en SQL Server comme un **filtered index** (`CREATE INDEX ... WHERE <CeN> = '<valeur>'`). Le filtre passe par une colonne discriminante `Ce<N>` calculee par le mchk a chaque ecriture :

```diva
; Dans le mchk standard de la table ART (gttmchkart.dhsp)
ART.Ce4 = Condition(ART.Ean <> ' ', '1', ' ')
```

`Ce4` est un champ ordinaire de la table ART, automatiquement maintenu par le mchk. L'index correspondant filtre sur `Ce4='1'` -> ne contient que les articles ayant un EAN.

Pour creer un nouvel index filtre custom dans une surcharge, voir [dhsd-surcharge-indexes.md](dhsd-surcharge-indexes.md) section "Filtered indexes Divalto".

### Table sans discriminateur -- lecture seulement

Une table **peut** exister sans discriminateur : mesure sur un dictionnaire specifique
reel de 103 tables, **28 n'ont aucune ligne `CE=`** (pas une ligne `CE=` vide : la ligne
est absente du bloc `[TABLE]`), et seules 10 des 103 ont `Ce1` en premier champ.

**Ce n'est pas pour autant la bonne pratique.** Quand on **genere** une table, on prevoit
son `Ce1` -- et `generate_dhsd_block.py` le fait toujours, sans option pour s'en passer.
Cette section sert a **lire** et comprendre l'existant, pas a produire du neuf.

Sur une table sans discriminateur, la ligne `CLE=` de ses index prend une forme
particuliere : positions 3 et 5 mises a une valeur convenue, position 4 a `1`.

```ini
CLE=<NomBase>,A,,1,032,n,1,n
;              ^ ^^ ^^^
;              | |  |
;              | |  +-- pos 5 ValeurCE : les trois caracteres 032 (litteralement)
;              | +----- pos 4 operateur : 1 (sans condition)
;              +------- pos 3 ChampCE : VIDE
```

| Pos | Avec discriminateur | Sans discriminateur |
|-----|---------------------|---------------------|
| 3 -- ChampCE | `Ce1`, `Ce`, `Ce2`... | **vide** |
| 4 -- operateur | `2` (egalite) | **`1`** (sans condition) |
| 5 -- ValeurCE | la valeur CE de la table | **`032`** (chaine litterale) |

**Mesure** : sur les 115 lignes `CLE=` de ce dictionnaire, des que la position 3 est vide,
la position 4 vaut `1` et la position 5 vaut `032` -- **44 occurrences, aucune exception**.
Reciproquement, les 71 lignes avec un discriminateur ont toutes `2` en position 4.

> **Deux conventions a ne pas confondre.** L'absence de discriminateur (pos 3 vide + pos 4
> `1` + pos 5 `032`) est **independante** de la convention « pos 2 = espace + ligne
> `Alias=` », qui sert a nommer un index custom. Elles se combinent parfois, mais 39 des 44
> lignes sans discriminateur gardent une **vraie lettre** en position 2. Voir
> [dhsd-surcharge-indexes.md](dhsd-surcharge-indexes.md) pour la convention `Alias=`.

> **La position 4 est l'operateur de la condition.** `1` = pas de condition (champ vide,
> valeur `032`) ; `2` = egalite, la forme d'un index conditionne par l'identifiant de la
> table. C'est ce qui explique la mesure ci-dessus, sans exception : une famille de
> dictionnaire n'y est pour rien.

### Format `CLE=` en surcharge -- espace + Alias=

La position 2 (`Lettre`) peut etre un **espace** (caractere `0x20`), suivi d'une ligne `Alias=<NomCle>` : c'est un **index nomme** (183 au standard, ex. `AloGrp1_libelle` dans `gtfdd.dhsd`). L'`Alias=` porte le nom de cle ; `[INDEXL]` cite le `Nom=` de l'index (jamais l'alias seul au standard). Pattern observe en surcharge :

```ini
CLE=GtfAt, ,Ce4,2,1,n,4,n
Alias=ZzRajoutFl_ean
```

Detail complet du pattern de surcharge d'index : [dhsd-surcharge-indexes.md](dhsd-surcharge-indexes.md).

### Positions dans les CHAMPS d'index

Les positions sont cumulees a partir de 1 avec la taille de chaque champ :

```
Dos     pos=1   (Nature=8  -> suivant a 9)
Champ1  pos=9   (Nature=20 -> suivant a 29)
```

### Index minimum obligatoire

Au moins **Index_A** avec `Dos` + champ(s) cle metier.

---

## Zone 5 : [INDEXL] -- Mapping base/table/index

### Format

```
Nom={NomBase},{NomTable},{NomIndex},0
```

Une ligne par combinaison base/table/index, dans la section unique `[INDEXL]` du fichier.

Le dernier champ vaut `0` (2 994 lignes sur 2 996 au standard ; les deux autres ne sont pas documentees). Tri par nom de base. `Nom=` cite le **nom** de l'index, pas son `Alias=`. Sans cette ligne, l'index est ignore (regle DICT17).

### Exemple

```
Nom=GtfMonEntite,MonEntite,Index_A,0
Nom=GtfMonEntite,MonEntite,Index_B,0
```
