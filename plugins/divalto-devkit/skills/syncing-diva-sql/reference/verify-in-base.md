# Verifier en base ce que la synchro a reellement produit

## Contenu

- Posture d'acces -- lecture seule, authentification Windows
- Ce que le script verifie
- Pieges de lecture du catalogue
- Sortie et exit codes
- Anomalies et informations rendues

Le rapport `synchroauto` dit que la synchro **s'est deroulee**. Il ne dit ni sur
quelle base, ni ce qui existe apres coup. `verify_synchro.py` va le lire dans le
catalogue SQL Server.

---

## Posture d'acces -- lecture seule, authentification Windows

- **`-E` obligatoire.** Aucun mot de passe n'est accepte sur la ligne de commande :
  il finirait dans l'historique du shell et dans les journaux de processus. Pour une
  base en authentification SQL, faire la verification depuis une session `sqlcmd`
  deja authentifiee.
- **Lecture seule par construction**, pas par droits. Le compte d'un integrateur est
  souvent `sysadmin` sur sa base de travail : la retenue ne doit donc pas dependre
  des permissions. Le script ne sait fabriquer que des `SELECT` sur les vues systeme
  (`sys.tables`, `sys.columns`, `sys.indexes`, `sys.index_columns`, `sys.types`,
  `sys.partitions`, `sys.schemas`), et
  il **relit chaque requete avant de l'envoyer** -- une requete qui porte plus d'une
  instruction, qui ne commence pas par `SELECT`, ou qui porte un mot-cle d'ecriture hors
  de ses litteraux (`INTO`, `EXEC`, `sp_...`, `KILL`, `DBCC`...), n'est pas emise.
- **`--server` et `--database` sont obligatoires et n'ont aucune valeur par defaut.**
  Une valeur par defaut serait celle du poste qui a ecrit le skill, pas celle du
  partenaire.

Cette posture est reprise de `check_table_scope.py` (skill `querying-client-sql`) et
**recopiee** ici : aucun script d'un skill n'appelle celui d'un autre.

---

## Ce que le script verifie

### 1. Les colonnes attendues, avec leur type

```bash
--expect "REF,DES:char(80),QTE:numeric(12,3)"
```

- `REF` : presence seulement ;
- `DES:char(80)` : presence **et** type exact, longueur comprise ;
- `DES:char` : presence **et** famille de type, longueur libre.

Anomalies rendues : `colonne_absente`, `type_divergent`.

### 2. Les index

```bash
--index "INDEX_A=DOS,REF,ARTIND"
```

`--index` verifie un index que la synchro cree, sous la convention ci-dessous : nom en
MAJUSCULES, `<TABLE>_ID` ajoute en fin de liste. Un index pose a la main ne s'y verifie pas --
mesure, sur la base du standard X.13 : l'index unique de la table systeme `sysdiagrams`, attendu
`unique:UK_PRINCIPAL_NAME=principal_id,name`, sort `index_casse_divergente` et
`index_ordre_divergent`. Le prefixe `unique:` existe, mais aucun index du dictionnaire n'est unique
(mesure ci-dessous) : `unique:` devant `INDEX_A` de `ART` sort `index_unicite_divergente`.

Cinq choses sont verifiees, pas seulement la presence :

| Verifie | Anomalie si divergent |
|---------|-----------------------|
| Le nom existe | `index_absent` |
| Le nom SQL est le nom dico en MAJUSCULES | `index_casse_divergente` |
| `type_desc` vaut `NONCLUSTERED` | `index_type_divergent` |
| L'unicite attendue | `index_unicite_divergente` |
| L'**ordre** des colonnes de la cle | `index_ordre_divergent` |

**La convention d'index Divalto**, observee et confirmee sur deux bases
differentes : nom SQL = **nom du dictionnaire en MAJUSCULES**, `NONCLUSTERED`,
**colonnes de la cle puis `<TABLE>_ID` en DERNIERE position**. Le script ajoute donc
`<TABLE>_ID` d'office a la fin de la liste donnee ; l'ecrire soi-meme ne le double
pas.

Mesure sur la base du standard X.13 et sur la base d'un projet X.13 synchronisee par
`synchroauto`, confrontees aux 27 dictionnaires du pack (2 718 et 2 742 index `NONCLUSTERED`
hors cle primaire ; 2 267 et 2 281 index des dictionnaires, de type 1 ou 4, retrouves en base) :

- **le champ de condition d'abord**, pour un index de type 1 (position 7 du `CLE=`) dont le
  `CLE=` porte un champ `CeN` different du discriminant de la table : ce champ est la premiere
  colonne de l'index SQL (244 index sur 244, dans les deux bases). C'est ce que dit la
  documentation Divalto (Xlan SQL, page « Structure des index ») : « Si l'index comporte un code
  de condition, la donnée correspondant à la condition est ajoutée en donnée majeure de l'index
  pour les index de type normal. » Il faut donc l'ecrire dans `--index`
  (`--index "CLES=CE2,CLICODE"`) -- sinon l'ordre sort divergent, a tort ;
- **aucun index unique** : la position 6 du `CLE=` (`o`, cle primaire) ne rend pas l'index SQL
  `UNIQUE` -- 892 et 903 index a `o`, aucun unique ; le seul index unique hors cle primaire de
  chaque base est celui de la table systeme `sysdiagrams`. Ne pas ecrire `unique:` pour un index
  du dictionnaire : `index_unicite_divergente` sortirait a tort ;
- **aucun taux de remplissage** (0 index sur 2 718 et 2 742), et **un filtre seulement sur un
  index conditionnel** (type 4 du `CLE=`) : les 243 index filtres de chaque base sont des index de
  type 4, et aucun des index de type 1 retrouves en base n'est filtre. Le script les lit
  (`has_filter`, `fill_factor`) et signale un index attendu qui en porte par
  l'**information** `info_index_filtre_ou_remplissage`, jamais par une anomalie.

> L'index `PK__<TABLE>__<hash>` que SQL Server cree pour la cle primaire ne suit pas
> cette convention : il est `CLUSTERED`, unique, sur la seule colonne `<TABLE>_ID`,
> et son nom est genere par le serveur. C'est normal, ce n'est pas un index du
> dictionnaire.

Un index `NONCLUSTERED` dont la derniere colonne n'est pas `<TABLE>_ID` est remonte
en **information** (`info_index_hors_convention`), jamais en anomalie : la
convention decrit ce que la synchro produit, pas ce que la base a le droit de
porter -- un index ajoute a la main par un DBA est legitime.

### 3. La perte de colonnes -- `<TABLE>_oldcolumns`

Avant un `ALTER TABLE DROP COLUMN`, la synchro cree `<TABLE>_oldcolumns` et y
recopie les donnees des colonnes qu'elle supprime. **Cette table est le signal meme
de la perte**, pas un artefact a ignorer : elle **porte la liste** des colonnes
disparues.

Le script la cherche systematiquement et rend `sauvegarde_oldcolumns : {table,
presente, create_date, colonnes}`.

**Pourquoi `--since`.** Une `_oldcolumns` peut dater d'une synchro bien plus
ancienne. Sans savoir quand la synchro qu'on verifie a tourne, on ne peut pas
trancher -- et le script ne le pretend pas :

| Situation | Resultat |
|-----------|----------|
| Pas de `--since` | `info_oldcolumns_anterieure` -- signale, **non bloquant**, avec la `create_date` |
| `--since` donne, `create_date` **anterieure** | `info_oldcolumns_anterieure` -- elle ne vient pas de cette synchro |
| `--since` donne, `create_date` **posterieure ou egale** | `perte_colonnes` -- **bloquant**, exit 1 |

Donner l'heure de lancement de la synchro en `--since`
(`AAAA-MM-JJTHH:MM:SS`) est donc ce qui rend le controle concluant.

**Ce que ce controle suppose, et que rien n'a mesure.** `--since` est compare, tel quel, a la
`create_date` que SQL Server porte : l'heure saisie doit donc etre celle du **serveur SQL**
(meme horloge, meme fuseau que la machine de l'appelant -- non verifie). Et si la synchro
**complete** une `<TABLE>_oldcolumns` deja presente au lieu d'en creer une neuve lors d'une
seconde perte, sa `create_date` reste ancienne : une vraie perte sort alors en
`info_oldcolumns_anterieure`, non bloquante -- non mesure. Le delta du journal
(`parse_synchro.py --changes`) est l'autre garde : il nomme le `DROP COLUMN` quelle que soit la
date de la sauvegarde.

### 4. Le nombre de lignes

```bash
--lignes-avant 1520
```

Le script rend `lignes`, le nombre de lignes que SQL Server tient pour la table dans
`sys.partitions`. C'est le **catalogue**, pas la table : le script ne lit que des vues
systeme, et un `COUNT(*)` parcourrait en entier une table ERP de plusieurs millions de
lignes. SQL Server documente ce nombre comme **approximatif** ; mesure sur trois tables
d'une base au repos, il valait exactement le `COUNT(*)`.

| Situation | Resultat |
|-----------|----------|
| `--lignes-avant` donne, moins de lignes apres | `lignes_perdues` -- **bloquant**, exit 1 |
| `--lignes-avant` donne, autant ou plus | rien |
| Pas de `--lignes-avant`, table vide | `info_table_vide` -- signale, **non bloquant** : une table peut etre vide legitimement |

Relever le nombre de lignes **avant** la synchro -- ce script lance avant, ou un
`COUNT(*)` -- est ce qui rend le controle concluant.

### 5. La reconstruction inachevee -- `<TABLE>_old`

Pour **reconstruire** une table (mesure sur une colonne dont la longueur a ete
reduite), la synchro la renomme en `<TABLE>_old`, recree la table, y recopie les
lignes, puis supprime `<TABLE>_old`. Mesure : quand la recopie echoue (valeur plus
longue que la nouvelle taille, erreur 8152), la synchro **valide quand meme** -- la
table sort **vide** et ses lignes restent dans `<TABLE>_old`.

Le script cherche donc toute `<TABLE>_old` restee en base (et `<TABLE>_old<n>`, par
prudence : cette forme n'a jamais ete mesuree ; `<TABLE>_oldcolumns` a sa propre
regle, ci-dessus), avec `lignes_table`, `lignes_old` et la `modify_date` -- pas la
`create_date` : un renommage garde la date de creation de la table d'origine. Il la cherche
aussi quand la table elle-meme est absente : une reconstruction arretee entre le
renommage et la recreation laisserait exactement cela (non mesure).

Elle n'est **bloquante que quand les faits portent la cause mesuree** -- une recopie
echouee puis validee. Une `<TABLE>_old` peut aussi etre une copie faite a la main
(`SELECT * INTO ART_OLD FROM ART`, geste courant), et l'ordre d'y reprendre des lignes
serait alors faux :

| Situation | Resultat |
|-----------|----------|
| `modify_date` a partir de `--since` | `reconstruction_inachevee` -- **bloquant** |
| La table est vide, a perdu des lignes (`--lignes-avant`), ou est absente | `reconstruction_inachevee` -- **bloquant** |
| Sinon (anterieure a `--since`, ou pas de `--since`, et table intacte) | `info_old_non_rattachee` -- signale, **non bloquant** |

**Quoi faire** d'une `reconstruction_inachevee` : ne relancer **aucune** synchro avant
d'avoir remis les lignes de `<TABLE>_old` dans `<TABLE>`. C'est leur seule copie. Une fois
les lignes remises et comptees, une verification sans `--since`, ou avec l'heure d'une
synchro posterieure, la rend en `info_old_non_rattachee` tant qu'elle reste en base ;
avec l'heure de la synchro fautive, elle reste bloquante -- c'est bien d'elle qu'elle vient.

### 6. Les colonnes que la base porte et qu'aucun dictionnaire ne declare

```bash
--dictionnaire "<standard>.dhsd" --dictionnaire "<surcharge>u.dhsd"
```

Le fait que le script mesure : la colonne est en base, et aucun des dictionnaires fournis ne
la declare. Ce qu'un essai de synchro a mesure, sur la base d'un projet X.13 : un champ qu'un
dictionnaire declarait et ne declare plus est retire par la synchro suivante (`ALTER TABLE ...
DROP COLUMN`, sans reconstruire la table), ses donnees archivees dans `<TABLE>_oldcolumns`. A
lister **au pre-vol**, une table a la fois, ou toutes les tables d'un coup (§ 7).

Fournir **le dictionnaire standard qui declare la table, et sa surcharge** (plus le
dictionnaire specifique s'il y en a un) : c'est la configuration dans laquelle tout ce
qui suit est mesure.

Le script lit les dictionnaires fournis (ISO-8859-1) et compare chaque colonne de la
table au **nom du champ** -- mesure : la colonne SQL porte le nom du champ, pas son
`NomOdbc` -- sans la casse.

**Chaque dictionnaire est confronte a part.** Un `.dhsd` porte son nom LOGIQUE dans son
bloc `[Dictionnaire]` : une surcharge `<dict>u.dhsd` porte celui de son standard, ce qui
les reunit -- et separe les autres. Sans cette separation, tout se melangeait dans un seul
espace de noms, et le champ compose d'un dictionnaire pouvait « declarer » une colonne
d'une table d'un autre. Si plusieurs dictionnaires logiques declarent une table de ce nom
(2 sur 1 291 dans la base mesuree, aucun dans la configuration ci-dessus), celui qui
explique le plus de colonnes est retenu, et les autres sont nommes dans la sortie.

**Comment un dictionnaire se projette en colonnes -- mesure** sur la base complete d'un
projet X.13 (1 291 tables, 49 016 colonnes) confrontee a ses 29 dictionnaires (les 27 du
standard, la surcharge, le specifique) :

| Regle | Colonnes qu'elle porte |
|-------|------------------------|
| un champ du `[CHAMPS]` de la table | 27 077 |
| un element de tableau : `<ELEMENT>_0001`, ou `_00010001` a deux dimensions -- **un groupe de 4 chiffres par dimension**, et chaque indice tient dans la dimension que donne la `Nature` (`TexCodTb`, `Nature=11*2*4`, a pour element `TexCod` : `TEXCOD_00010001` a `TEXCOD_00020004`). Une occurrence hors borne, ou sur un champ scalaire, est donc SIGNALEE : c'est ce que laisse une reduction de tableau (`*5` -> `*3`), et ce que la synchro suivante retirera | 11 566 |
| un niveau d'un champ **compose** : sa composition est dans le bloc `[CHAMPR]` du dictionnaire (`nom=<compose>` puis `[CHAMPL]`), et les composes s'emboitent (`GrRef` -> `FullRef` + `Sref` -> `Sref1` + `Sref2`). Les conteneurs `U<Table>` qu'une surcharge remplit suivent la meme forme. **Le SECOND bloc `[CHAMPR]` d'un fichier est ignore**, comme xwin7 l'ignore (`managing-diva-dictionaries`) : ce qu'il declare n'arrive jamais en base | 7 149 |
| un champ d'une table embarquee par `TableInsere=` (8 tables) | 439 |
| `<TABLE>_ID`, colonne technique de la synchro | 1 261 |
| `<TABLE>_ROWVERSION` (`timestamp`), colonne technique : aucune dans cette base, 1 261 dans la base du standard X.13 (1 275 tables) -- un partenaire peut en avoir. Ni declaree ni signalee, comme `<TABLE>_ID` | 0 |

Une table se rapproche par son `Nom=` **seulement**. Le `NomOdbc=` d'une table n'a
rapproche aucune table de plus sur les donnees mesurees, et une AUTRE table dont le
`NomOdbc` aurait valu le nom cherche lui aurait donne ses champs : la regle est retiree.

**Le niveau d'un compose qui porte la colonne : le 4e drapeau, que le script lit.** Le
4e drapeau de `Flags=` est la case « Masque pour SQL » de l'editeur (`o` : pas de colonne ;
redefinissable pour une table dans son `[PROPLOC]`) --
[dhsd-5-zones.md](../../managing-diva-dictionaries/reference/dhsd-5-zones.md). Drapeau
effectif : celui du `[PROPLOC]` de la table qui porte le champ dans son `[CHAMPS]` s'il le
redefinit (et ne vaut pas `i`), sinon celui du `[CHAMP]` ; un `[CHAMP]` sans `Flags=` est lu
non masque (aucun des 25 614 `[CHAMP]` des 27 dictionnaires du standard n'en est depourvu).
**Chaque niveau dont le 4e drapeau effectif n'est pas `o` a sa colonne, et la composition se
deplie sous un niveau a `n` comme sous un niveau a `o`.** Ce que dit la documentation Divalto
(page « Champs » de l'editeur de dictionnaire, propriete « Masqué pour SQL ») : « Si "oui", le
champ n’apparaît pas dans le fichier SQL ; il n’est pas créé dans la table SQL. En effet, les
Fichiers de données SQL ne connaissent pas la notion de sous-champ. Lorsqu’un champ a des
sous-champs il faut choisir si c’est le champ ou les sous-champs qui doivent être définis dans la
base SQL. » Qu'un niveau NON masque ait sa colonne, c'est un essai de synchro qui l'a mesure, sur
la base d'un projet X.13 et sur un niveau de composition : un groupe a `n` dont les deux
sous-champs sont a `n` a donne trois colonnes (le groupe et ses deux sous-champs), un groupe a `o`
aux deux sous-champs a `n`, deux. Au-dela d'un niveau de composition, le script applique la meme
regle ; l'essai n'en porte qu'un. Pour un champ d'une table embarquee par `TableInsere=`, le script applique le
`[PROPLOC]` de la table embarquee ; sur les deux bases mesurees, aucune table de la base ne
departage cette lecture de celle de la table hote (les 72 niveaux ou elles different sont dans des
tables absentes de la base). `Filler` et les niveaux sans `[CHAMP]` n'entrent pas dans cette regle.

Ce drapeau donne deux **informations**, jamais bloquantes :

- **`info_champs_sans_colonne`** -- un niveau qui porte une colonne, et que la table n'a ni sous
  son nom, ni en occurrence `_NNNN` dont les indices tiennent dans les dimensions de sa `Nature`
  (la regle des colonnes non declarees). Mesure (essai de synchro) : synchroniser ce dictionnaire
  cree la colonne (`ALTER TABLE ... ADD`, sans reconstruire la table). Pas emise quand la
  comparaison n'a pas de sens (table absente, homonyme, table que les dictionnaires ne declarent
  pas).
- **`info_projection_double`** -- un niveau qui porte une colonne sous un groupe qui en porte une
  aussi (une entree par groupe, avec ses sous-champs et ceux qui sont deja en base). Les deux ont
  leur colonne, alors que le groupe recouvre, dans l'enregistrement, les octets de ses sous-champs
  (deduit du dictionnaire). Deux correctifs, **le choix reste au
  developpeur** : masquer le groupe (ses sous-champs restent les colonnes), ou masquer les
  sous-champs (le groupe reste la colonne : la forme du standard pour `CreDh`). Garder la colonne
  que les requetes du client lisent deja ; a defaut, la forme du standard. C'est un constat du
  dictionnaire : il sort que les colonnes soient deja en base ou non, pour une table presente en
  base. L'entree porte `niveaux_de_composition` (l'ecart entre le groupe et ses sous-champs) ; au-dela
  d'un niveau, le message cite la documentation, pas l'essai.

La regle des colonnes non declarees ne change pas : tous les niveaux atteints, masques compris,
restent « declares » pour elle -- une colonne qui porterait le nom d'un niveau masque n'est pas
signalee (non mesure).

**Resultat de la mesure, dans la configuration ci-dessus**, passe sur toutes les tables (§ 7) :

| Base | Dictionnaires | Tables confrontees | Colonnes non declarees | `info_champs_sans_colonne` | `info_projection_double` | Non concluantes |
|------|---------------|--------------------|------------------------|----------------------------|--------------------------|-----------------|
| base d'un projet X.13 (1 291 tables) | les 27 du standard, la surcharge, le specifique | 1 262 | 0 | 0 | 0 | 1 (homonyme) |
| base du standard X.13 (1 275 tables) | les 27 du standard | 1 245 | 9, dans 7 tables | 32 niveaux, dans 7 tables | 0 | 1 (homonyme) |

Sur la base d'un projet X.13, **aucune colonne signalee a tort** ; sur la base du standard X.13,
**aucune colonne signalee a tort** non plus : les 9 colonnes (`RAJOUTTEST` de `C8`, `MIFILIALE` de
`FOU`, `MIMODELE` de `SART`...) ne sont declarees dans leur table par aucun des 27 dictionnaires, et aucune
`<TABLE>_ROWVERSION` n'est rendue -- avant d'etre tenue pour technique, elle faisait signaler 1 237
tables de cette base pour elle seule. Les 32 niveaux sans colonne de la base du standard X.13
(`PVF`, `PVDOS`, `PAR`...) ont tous leur colonne dans la base du projet, et aucun dans celle du
standard (mesure) : la base du standard n'a donc pas recu ces champs des 27 dictionnaires du pack
(deduit). L'homonyme est `CALENDRIER`
(`aucune_colonne_declaree`).

Et **sans** les dictionnaires du projet, sur la base d'un projet X.13, le script signale **23
colonnes dans 5 tables** standard -- les 23 sont exactement celles que la surcharge et le
specifique declarent : il voit ce qu'on lui cache (`BANQUE` sur `SOC`, 9 colonnes sur `MOUV`...),
et 0 des que les deux dictionnaires du projet sont fournis.

| Situation | Resultat |
|-----------|----------|
| Des colonnes qu'aucun dictionnaire fourni ne declare | `colonnes_non_declarees` -- **bloquant**, avec leur liste et leur type |
| Aucun dictionnaire fourni ne declare la table | `table_absente_des_dictionnaires` -- **bloquant** : la comparaison est **non concluante**, rien n'est liste (mesure : 29 tables de la base, que les 29 dictionnaires ne declarent pas) |
| La table porte le nom d'une table du dictionnaire, mais AUCUNE de ses colonnes n'y est declaree | `aucune_colonne_declaree` -- **bloquant**, **non concluant**, rien n'est liste : c'est un homonyme (mesure : une table `CALENDRIER` decisionnelle, rapprochee d'une table `Calendrier` sans aucun champ commun) |
| Une table embarquee (`TableInsere=`) absente des dictionnaires | la liste est rendue, `concluant: false` : ses colonnes peuvent venir de la table manquante |
| Un champ de la table sans declaration `[CHAMP]` dans ce dictionnaire | `champs_sans_declaration` -- **bloquant** si rien d'autre n'est signale, et **toujours** `concluant: false` : sa projection en colonnes est inconnue. Fournir le dictionnaire qui le declare. (`Filler`, mot-cle de bourrage, en est exclu : mesure, c'est le seul champ sans `[CHAMP]` sur 29 dictionnaires) |
| Une colonne qui porte le `NomOdbc` d'un champ | rendue, avec une `note` : la mesure dit qu'elle ne devrait pas exister -- a verifier |
| Un niveau projete en colonne par son 4e drapeau, que la table n'a pas | `info_champs_sans_colonne` -- **non bloquant**, avec la liste des niveaux |
| Un groupe et l'un de ses sous-champs, tous deux non masques | `info_projection_double` -- **non bloquant**, avec les deux correctifs |
| `--full` (avec `--table`) | chaque colonne d'un niveau declare porte la `Nature=` du dictionnaire a cote de son type SQL (`colonnes.natures` : `{"colonne": "REF", "nature": "25", "type": "char(25)"}`) -- **montree, jamais jugee** : aucune correspondance Nature -> type n'est mesuree |

Fournir **le standard ET la surcharge** : sans la surcharge, ses champs remontent comme
non declares -- ce qui est vrai, faute de l'avoir lue. Le journal nomme les
dictionnaires qu'une synchro a traites (lignes `*** Dico`).

**Quoi faire** d'une colonne non declaree qui doit rester : la declarer dans le conteneur
`U<Table>` de la surcharge, avant de synchroniser.

### 7. Toutes les tables d'un coup -- sans `--table`

```bash
--dictionnaire "<standard>.dhsd" --dictionnaire "<surcharge>u.dhsd"   # sans --table
```

Avec `--dictionnaire` et sans `--table`, le script lit **une seule fois** le catalogue (les
colonnes de toutes les tables du schema `dbo`, une requete, sous la meme garde de lecture
seule), puis confronte au dictionnaire chaque table que les dictionnaires declarent **et** que la
base porte : colonnes non declarees, `info_champs_sans_colonne`, `info_projection_double` --
memes cles, memes regles qu'en mode table. **Ni les index, ni le nombre de lignes, ni
`<TABLE>_oldcolumns`, ni `<TABLE>_old`** : ceux-la se verifient table par table. Sans
`--dictionnaire`, `--table` reste obligatoire (exit 2), et `--expect`, `--index`, `--since`,
`--lignes-avant` l'exigent.

La sortie nomme le serveur et la base **en tete**, puis les dictionnaires lus, un `resume`
chiffre (`tables_de_la_base`, `tables_confrontees`, `tables_non_concluantes`,
`tables_avec_constat`, `tables_avec_anomalie`, `constats_par_cle`, `tables_hors_dictionnaires`,
`tables_absentes_de_la_base`), et `tables` : **seulement** les tables qui ont une anomalie ou une
information. Avec `--full`, les deux listes `tables_hors_dictionnaires` et
`tables_absentes_de_la_base` sont rendues ; la seconde compte toutes les `[TABLE]` des
dictionnaires, records de travail compris (le script ne lit pas `[BASE]`). Exit 1 si une anomalie
bloquante existe, dans une table ou au niveau de la base (`aucune_table_confrontee` : aucune table
de la base n'est declaree par les dictionnaires fournis, la comparaison n'a pas eu lieu).

**Ce que veut dire l'exit 1.** Les regles sont celles du mode table : une table homonyme
(`aucune_colonne_declaree`) est bloquante. La passe sort donc en 1 sur une base qui porte la table
decisionnelle `CALENDRIER` -- mesure sur les deux bases, et c'est le seul constat bloquant de la
base du projet. Lire alors `tables` : une table a `concluant: false` (comptee dans
`resume.tables_non_concluantes`) n'est pas un ecart du dictionnaire, la comparaison n'y a pas de
sens ; les ecarts sont les autres anomalies (`colonnes_non_declarees`).

Mesure sur les deux bases : voir le tableau du § 6. La passe confronte 1 245 tables de la base du
standard X.13 en une lecture du catalogue.

### 8. La copie deployee d'un dictionnaire -- `--copie-deployee`

```bash
--dictionnaire "<surcharge>u.dhsd" --copie-deployee "<repertoire de la base>"
```

Le dictionnaire confronte est **la source** donnee en `--dictionnaire`. `--copie-deployee` donne en
plus le repertoire de la base dans Harmony -- celui qui porte `fhsql.dhfi`, le chemin SQL que
resolvent les regles R-7/R-8 du skill `understanding-integrator-workspace` : jamais un chemin
ecrit en dur. Chaque `--dictionnaire` y est confronte au fichier de meme nom (casse ignoree) :

| Situation | Resultat |
|-----------|----------|
| Pas de fichier de ce nom | `info_copie_deployee_absente` -- non bloquant |
| Fichier different (octets) | `info_copie_deployee_differente` -- non bloquant, avec les champs `[CHAMP]` declares dans la source et pas dans la copie, l'inverse, et les 4e drapeaux qui different (`[CHAMP]` et `[PROPLOC]`) ; s'il n'y en a aucun : « le fichier differe sans ecart de champ ni de drapeau » |
| Fichier identique | rien |

**Ce que l'essai de synchro a mesure** : apres chacune des deux synchros qui MODIFIAIENT un
dictionnaire, sa copie dans ce repertoire a ete recopiee a l'identique (octet pour octet), et le
sous-repertoire `back\` a recu la famille modifiee (`gtfdd_6/7.dhsd`, `gtfdd_6u/7u.dhsd`) et
`fhsql_9/10` (`.dhfd`, `.dhfi`). La copie est
donc le dernier etat que la synchro a recopie pour ce dictionnaire ; une source qui en differe n'est
pas celle de la derniere synchro qui a modifie ce dictionnaire. Temoin, sur la base d'un projet
X.13 : la surcharge `gtfddu.dhsd` est identique a sa copie (rien n'est rendu) ; le dictionnaire
specifique du projet, modifie dans l'editeur apres sa copie (un `[PROPLOC]` sans `Flags=`, un index
deplace), sort en `info_copie_deployee_differente`
sans ecart de champ ni de drapeau. Avec les 27 dictionnaires du standard en plus, 22 ont une copie
identique et 5 n'en ont pas dans ce repertoire (`a5majfdd`, `bifdd`, `ccfimpdd`, `ccfqdd`,
`ddsys` : `info_copie_deployee_absente`).

---

## Pieges de lecture du catalogue

### Le nom SQL est celui du CHAMP, pas du `NomOdbc`

Mesure : `COL_LENGTH('ART','ARTCODE')` rend la colonne **absente** -- elle s'appelle
`REF`. **La colonne SQL porte le nom du champ du dictionnaire, pas son `NomOdbc`.**
Un post-check ecrit sur les `NomOdbc` conclut a un echec de synchro qui n'a pas eu
lieu.

Le script attache ce rappel a **chaque** anomalie `colonne_absente` : relire la zone
`[CHAMP]` du `.dhsd` avant de conclure.

### Les bases Divalto sont sensibles a la casse

Les bases mesurees sont en collation `Latin1_General_BIN` : `WHERE name = 'art'` ne
trouve **pas** `ART`. Le script force donc un `COLLATE Latin1_General_CI_AS` sur
chaque comparaison de nom, et rend le nom reellement porte par le catalogue.

### Conflit de collation sur une concatenation

Concatener deux valeurs issues du catalogue systeme, ou une valeur du catalogue avec
une valeur d'une table metier, peut lever `Msg 451 -- Impossible de resoudre le
conflit de classement`. Le script **ne concatene jamais** : chaque colonne sort dans
son propre champ et l'assemblage se fait cote Python. Si vous ecrivez votre propre
requete, forcer un `COLLATE` explicite des deux cotes de la comparaison.

> Honnetete : ce conflit **n'a pas ete reproduit** sur les bases mesurees ici, toutes
> en `Latin1_General_BIN` de bout en bout. Il apparait quand la collation des
> donnees differe de celle du catalogue. La parade -- ne pas concatener -- ne coute
> rien et ferme le cas.

### Ce qui entre dans le texte SQL

Les noms de colonnes et d'index attendus ne sont **jamais** envoyes au serveur : le
script lit tout le catalogue de la table et compare cote Python. Entrent dans le texte
SQL : `--table`, et les noms que le catalogue rend pour les `<TABLE>_old` (qu'on compte
ensuite). Chacun est valide comme identifiant SQL simple (`[A-Za-z_][A-Za-z0-9_]*`) par
la fonction qui l'interpole, avant d'etre interpole ; toute autre forme est refusee avec
exit 2. Sans `--table`, la seule requete emise ne porte aucun nom : elle lit tout le schema
`dbo`.

---

## Sortie et exit codes

```json
{
  "table": "ART",
  "table_presente": true,
  "colonnes": {"attendues": 2, "observees": 237, "verifiees": [...]},
  "index": {"attendus": 1, "observes": 13, "detail": {"INDEX_A": "NONCLUSTERED | DOS,REF,ARTIND,ART_ID"}},
  "sauvegarde_oldcolumns": {"table": "ART_oldcolumns", "presente": false, "create_date": null, "colonnes": []},
  "lignes": 1520,
  "tables_old": [],
  "anomalies": [],
  "informations": [],
  "succes": true
}
```

`--full` remplace le resume par le detail complet (toutes les colonnes, index
structures). Sans `--full`, une table de 237 colonnes ne noie pas le verdict.

Sans `--table` (§ 7), la sortie a une autre forme :

```json
{
  "serveur": "<instance>",
  "base": "<base>",
  "dictionnaires": ["a5dd.dhsd", "...", "gtfdd.dhsd", "gtfddu.dhsd", "..."],
  "resume": {"tables_de_la_base": 1291, "tables_confrontees": 1262, "tables_non_concluantes": 1,
             "tables_avec_constat": 1, "tables_avec_anomalie": 1,
             "constats_par_cle": {"aucune_colonne_declaree": 1},
             "tables_hors_dictionnaires": 29, "tables_absentes_de_la_base": 2059},
  "anomalies": [],
  "informations": [],
  "tables": [{"table": "CALENDRIER", "tables_du_dictionnaire": ["Calendrier (a5dd.dhsd)"],
              "concluant": false, "anomalies": [...], "informations": []}],
  "succes": false
}
```

| Exit | Signification |
|------|---------------|
| 0 | Verification faite, aucune anomalie |
| 1 | Verification faite, anomalies trouvees |
| 2 | La verification n'a **pas pu** se faire : arguments invalides (`--table` absent sans `--dictionnaire`, `--copie-deployee` sans `--dictionnaire` ou introuvable), `-E` absent, dictionnaire introuvable, `sqlcmd` introuvable, connexion refusee |

La distinction compte : un exit 2 ne dit **rien** sur la base. Ne jamais le lire
comme « la synchro a echoue ».

---

## Anomalies et informations rendues

| Cle | Bloquant | Ce qu'elle dit |
|-----|----------|----------------|
| `table_absente` | oui | La table n'existe pas dans cette base -- verifier d'abord que la synchro a porte sur la bonne base |
| `colonne_absente` | oui | Colonne attendue absente (lire le rappel `NomOdbc`) |
| `type_divergent` | oui | Colonne presente, type different de l'attendu |
| `index_absent` | oui | Index attendu absent |
| `index_casse_divergente` | oui | Nom SQL different du nom dico en majuscules |
| `index_type_divergent` | oui | Index non `NONCLUSTERED` |
| `index_unicite_divergente` | oui | Unicite differente de l'attendue |
| `index_ordre_divergent` | oui | Colonnes de la cle dans un autre ordre, ou `<TABLE>_ID` mal place |
| `perte_colonnes` | oui | Une `_oldcolumns` creee depuis `--since` : cette synchro a supprime des colonnes |
| `info_oldcolumns_anterieure` | non | Une `_oldcolumns` existe mais ne peut pas etre rattachee a cette synchro |
| `lignes_perdues` | oui | Moins de lignes qu'avant la synchro (`--lignes-avant`) |
| `lignes_non_mesurees` | oui | `--lignes-avant` donne, mais le nombre de lignes n'a pas pu etre lu : la comparaison n'a pas eu lieu |
| `reconstruction_inachevee` | oui | Une `<TABLE>_old` datee de cette synchro, ou a cote d'une table videe, absente ou qui a perdu des lignes : la recopie d'une reconstruction a echoue |
| `info_old_non_rattachee` | non | Une `<TABLE>_old` que rien ne rattache a la synchro verifiee (copie manuelle, reconstruction ancienne) |
| `colonnes_non_declarees` | oui | Des colonnes qu'aucun des dictionnaires fournis (`--dictionnaire`) ne declare |
| `table_absente_des_dictionnaires` | oui | Aucun dictionnaire fourni ne declare la table : comparaison non concluante |
| `aucune_colonne_declaree` | oui | La table du meme nom dans le dictionnaire ne declare aucune de ses colonnes : homonyme, comparaison non concluante |
| `champs_sans_declaration` | oui | Un champ de la table n'a aucune declaration `[CHAMP]` dans ce dictionnaire : sa projection est inconnue, comparaison non concluante |
| `aucune_table_confrontee` | oui | Sans `--table` : aucune table de la base n'est declaree par les dictionnaires fournis, la comparaison n'a pas eu lieu |
| `info_champs_sans_colonne` | non | Des niveaux que leur 4e drapeau projette en colonne, et que la table n'a pas : une synchro de ce dictionnaire cree la colonne (essai) |
| `info_projection_double` | non | Un groupe et des sous-champs tous non masques : chacun a sa colonne, et le groupe recouvre les octets de ses sous-champs ; deux correctifs, le choix reste au developpeur |
| `info_copie_deployee_absente` | non | `--copie-deployee` : aucun fichier du nom du dictionnaire dans le repertoire de la base |
| `info_copie_deployee_differente` | non | `--copie-deployee` : la source differe de sa copie (champs ajoutes, retires, 4e drapeaux) : elle n'est pas celle de la derniere synchro qui a modifie ce dictionnaire |
| `info_table_vide` | non | Table vide, sans `--lignes-avant` pour dire si elle l'etait avant |
| `info_index_hors_convention` | non | Index `NONCLUSTERED` dont la derniere colonne n'est pas `<TABLE>_ID` |
| `info_index_filtre_ou_remplissage` | non | Index attendu filtre, ou avec un taux de remplissage -- a confronter au dictionnaire (un index conditionnel est filtre) |
| `info_aucune_attente` | non | Aucune attente donnee : `succes` ne dit que l'existence de la table et l'absence de perte signalee |
