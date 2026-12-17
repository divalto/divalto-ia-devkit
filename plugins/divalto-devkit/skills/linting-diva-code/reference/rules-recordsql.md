# Regles RecordSql (R01-R15)

| Code | Severite | Description | Detection |
|------|----------|-------------|-----------|
| R01 | warning | Aucun `<WHERE>` du fichier ne filtre le dossier | Texte des sections `<WHERE>`, hors commentaires -- voir ci-dessous |
| R02 | warning | Declaration `OverWrittenBy` manquante | Regex: absence de `OverWrittenBy` dans le fichier ; muette sur une surcharge (`OverWrite=`) |
| R03 | warning | Fichier vide ou tres court | Moins de 5 lignes non vides dans le `.dhsq` |
| R04 | warning | Nom de fichier `.dhsq` hors forme attendue | Le nom doit commencer par une lettre, suivie de 1 a 3 lettres ou chiffres, puis de caracteres de mot (`^[a-z][a-z0-9]{1,3}\w+\.dhsq$`) : `a5rscal.dhsq` est dans la forme (39 des 267 `.dhsq` du standard X.13 commencent par `a5`) |
| R05 | warning | Balise `<DictionarySql>` absente du fichier .dhsq | Verifier la presence de la balise racine du format RecordSql, casse libre (11 des 267 `.dhsq` du standard X.13 l'ecrivent autrement que `<DictionarySql`) |
| R06 | *V2* | Macro `Declaration_NomVue` utilisee de maniere non sure | Necessite expansion de macro |
| R07 | *V2* | Reader ouvert (par `ReaderOpen` ou `ReaderSelect`) puis abandonne avant la fin de sa lecture sans `ReaderClose`, dans un code qui se repete (boucle, bloc de detail) — chaque Reader garde une connexion : le pool s'epuise | **Necessite une analyse de flux** : le `ReaderClose` peut vivre dans une branche conditionnelle et le `ReaderOpen` dans la procedure appelante. Mesure : la formulation « aucun `ReaderClose` dans le fichier » donne 0 constat sur le standard et 9 sur un specifique partenaire, mais reste indecidable sans suivre les appels. Le standard contient par ailleurs un `ReaderSelect` sans aucun `ReaderOpen` (`a5tznotif_sql.dhsp`), ce qui disqualifie la seconde formulation prise seule. Un Reader lu jusqu'au bout se referme seul (documentation Divalto, page « Les Readers » : une lecture apres sa derniere ligne le referme) : la fuite est un Reader abandonne avant la fin de sa lecture. |
| R08 | error | Type `Long` dans une condition `<Where>` (utiliser `int`) — hors de la grammaire documentee des types `<Where>` | Nom `Long` dans un `<Where>` ; le long DIVA s'ecrit `L`, le type entier `<Where>` est `int` |
| R09 | error | RecordSql consomme, absent de son `.dhsq` et de ses surcharges (renomme ? nom d'instance pris pour le nom du RecordSql ?) — `Erreur fatale 9` a la compilation | Dans un `.dhsp`, et dans le `[diva]` et le `[enregistrements]` d'un `.dhsf` / `.dhsi` : chaque `RecordSql <x>.dhoq <nom>` (guillemets ou non) et chaque ligne `"<x>.dhoq",,<nom>,...`, confrontes, **sans casse**, aux `Name=` de `<x>.dhsq` et de ses surcharges -- voir ci-dessous |
| R10 | warning | Macro `Define ... = RecordSql '<x>.dhoq' <nom>` qui nomme un RecordSql absent | Meme recherche que R09 ; un avertissement, car on ne sait pas, du fichier, ou la macro se developpe |
| R11 | error | Surcharge que sa base ne nomme pas dans son `OverWrittenBy` — autre nom : `Erreur 56` a la compilation | Dans un `.dhsq` portant `OverWrite=<base>.dhoq` : le `OverWrittenBy` de `<base>.dhsq` doit nommer ce fichier -- voir ci-dessous |
| R12 | warning | `Init()` ou recherche sur l'instance dont la boucle lit le Reader -- la ligne courante est remplacee, sans erreur | Dans un `.dhsp` : une boucle qui lit le Reader de `X` (`ReaderNext` sur `X` dans son en-tete, son `While`, son corps ou son `Until`) ; ce qui suit ce `ReaderNext` dans la boucle : `X.Init()`, `X.Select()`, `Select_<Nom>(X)`, `Seek_<Nom>(X, ...)`... -- voir ci-dessous |
| R13 | error | Champ « Masque pour SQL » cite dans un `<SELECT>` — il n'est pas cree dans la table SQL (documentation) | `<X>.<Champ>` en tete de ligne du `<SELECT>`, `<X>` resolu par le `<FROM>` et les jointures du RecordSql (table prefixee par son dictionnaire, alias), sinon par le dictionnaire par defaut : 4e drapeau de `Flags=` du `[CHAMP]` (ou du `[PROPLOC]` de la table) a `o` -- voir ci-dessous |
| R14 | error | Colonne typee sans `Name=` dans un RecordSql `ZoomOptimize=yes` — la documentation y exige un `Name` | Ligne logique du `<SELECT>` portant `as <Alias> (>dico Champ)` ou `as <Alias> (n[,m])`, sans `Name=` -- voir ci-dessous |
| R15 | warning | `UpdateWhere` sans `InitForUpdateWhere` sur la meme instance | Dans un `.dhsp`, routine par routine : `<inst>.UpdateWhere()`, `UpdateWhere_<Vue>(<inst>, ...)` ou `<DOM>_UpdateWhere_recordSql(<inst>, ...)` sans `<inst>.InitForUpdateWhere()` / `<DOM>_InitForUpdateWhere(<inst>)` plus haut -- voir la fiche |

## Contexte RecordSql

Un fichier `.dhsq` definit des vues SQL. Ce n'est pas du XML : les balises ouvrent une section,
qui court jusqu'a la balise suivante, sans balise fermante.

**Structure, telle que le standard X.13 l'ecrit** :
```
<DictionarySql DefaultDictionary=gtfdd.dhsd Database=DAV OverWrittenBy="xxrsvueu.dhoq">

<RecordSql Name=NomVue>
<SELECT>
	TABLE.*
<FROM>
	TABLE
<WHERE>
	TABLE.Dos = MZ.Dos
	Case PK(char Ref)
		TABLE.Ref = Ref
<ORDERBY>
	TABLE.Ref
```

**R01 -- le filtre dossier.** Sans lui, une lecture peut rendre les donnees d'un autre dossier.
La regle est un **avertissement** : une lecture multi-dossier est parfois voulue.
- **Formes reconnues**, celles du standard : `X.Dos = MZ.Dos` (casse libre, et `MZ.DosCpt`...),
  `#DOSCOMMUN` (les branches d'un aiguillage `SwitchSql` / `CaseSql` du standard portent l'un ou
  l'autre), le dossier passe en parametre (`X.Dos = Dos`). Une seule suffit dans le fichier. Ne
  comptent pas : une jointure (`X.Dos = Y.Dos`, y compris `X.Dos = X.Dos`), un `SwitchSql` dont
  les branches ne filtrent pas le dossier, un filtre en commentaire, de ligne ou de fin de ligne.
- **Surcharge** (`OverWrite=` non vide dans `<DictionarySql>`) : non signalee. La documentation
  Divalto (Surcharge d'un RecordSql) : « Les criteres ajoutes sont lies aux criteres existants par
  un ET Logique (AND) » -- le filtre dossier du standard n'a pas a y etre repete.
- **Absence voulue** : la declarer par un commentaire dans le `<WHERE>`, comme le standard
  (`gtrsdhb.dhsq`) : `; Pas de MZ.Dos : <raison>`. La regle se tait.
- **Fichier sans `<WHERE>`** : non signale.
- **Tables sans champ `Dos`** (echange, log, table commune) : si aucune table des `<FROM>` n'a de
  champ `Dos`, il n'y a rien a filtrer et la regle se tait. Elle le lit au dictionnaire de chaque
  table (le `defaultDictionary`, ou celui qui prefixe la table), cherche a cote du fichier puis
  dans les repertoires `--search-dir` ; introuvable : `non_verifie`. Au standard X.13, avec ses
  dictionnaires : 40 fichiers signales avant, 11 apres.
- **Limite** : la regle juge le fichier, pas chaque vue -- une vue sans filtre passe si une autre
  du fichier en porte un.

**Types des parametres de condition `<Where>`** : `char`, `int`, `date`, `dh`, `charList`, `intList`, `dateList` (grammaire documentee ; ni `bool` ni `float`) -- **la casse est libre** (`Int`, `CHAR`, `Date`... sont valides ; c'est la convention du standard X.13). Le piege n'est PAS la casse : `Long` n'est pas un type `<Where>` valide -- le type long DIVA s'ecrit `L` (declaration de variable), et dans un `<Where>` le type entier est `int`. `(Long X)` est donc hors de la grammaire -> utiliser `(int X)` (regle R08).

## R09 / R10 -- un RecordSql consomme, defini nulle part (#1002)

Renommer un RecordSql dans son `.dhsq` casse ses consommateurs, et la compilation le dit mal. Mesure
du 2026-10-11 sur un vrai projet (RecordSql renomme, `build` du sous-projet) :
- le `build` recompile bien les consommateurs du **meme** sous-projet (un consommateur d'un autre
  sous-projet n'a pas ete teste) ;
- un module donne sa ligne : `<module>.dhsp (40) Erreur fatale 9 : Erreur dictionnaire : RecordSql
  absent. <x>.dhoq : <NOM>` ; un **ecran n'en donne aucune** (« Erreur lors de l'acces au
  dictionnaire ») ; en `buildall`, un module qui importe ce module tombe a une ligne de **l'objet**
  `.dhop` importe ;
- **la compilation qui echoue ecrase l'objet de l'ecran** (61 486 -> 1 024 octets) : l'ecran est casse
  jusqu'a la correction.

La meme erreur a une seconde cause (#551) : **un nom d'instance pris pour le nom du RecordSql**. Dans
`RecordSql <x>.dhoq <NomRecordSql> [<instance>]`, le second mot est le nom du RecordSql, le troisieme --
facultatif -- l'instance. `RecordSql <x>.dhoq <SecondeInstance>`, ecrit pour declarer une seconde
instance, fait chercher un RecordSql de ce nom ; la forme juste a trois mots :
`RecordSql <x>.dhoq <NomRecordSql> <SecondeInstance>`. Le message de R09 nomme les deux causes.

R09 le dit avant de compiler, a la ligne du consommateur :
- **Ce qui est lu** : dans un `.dhsp`, chaque `RecordSql <x>.dhoq <nom>` hors commentaire, le fichier
  entre guillemets, apostrophes ou sans rien -- 1 310 des 10 112 declarations lues au standard X.13
  s'ecrivent sans, et R09 n'en lisait que 8 802 tant qu'il exigeait les guillemets ; dans un
  `.dhsf` / `.dhsi`, le `[diva]` et chaque ligne `"<x>.dhoq",,<nom>,<instance>,...` du
  `[enregistrements]` -- **jamais le `[diva_base]`**, la copie figee du standard.
- **Ou est le nom** : `<x>.dhsq` (repertoire du fichier, puis `--search-dir` ; `--recursive` ne le
  fait pas chercher dans le reste de l'arbre parcouru), et ses surcharges,
  suivies par `OverWrittenBy` sur plusieurs niveaux (un nom peut n'etre defini que dans la surcharge).
- **Sans casse** : le compilateur l'ignore -- au standard X.13, 4 353 des 10 617 consommations
  (declarations, lignes `[enregistrements]`, macros ; presque toutes les lignes `[enregistrements]`)
  n'ont pas la casse de la definition, et compilent. Une comparaison sensible a la casse ferait 4 353 faux
  positifs.
- **`.dhsq` introuvable** : `non_verifie`, une ligne par fichier introuvable, jamais un constat. Chez un
  partenaire, les RecordSql du standard ne sont pas dans son projet : passer les sources livrees en
  `--search-dir`.
- **R10** : la meme recherche sur une macro `Define Declaration_<X> = RecordSql '<x>.dhoq' <nom>`. Un
  avertissement : la macro ne casse que la ou elle est developpee, et le fichier ne le dit pas.

Mesure : sur les 10 375 fichiers analyses du standard X.13, 0 R09 et 6 R10 -- six macros jamais
developpees (`cctcficsql.dhsp:6`, `gatcficsql.dhsp:8`, `gttcficsql.dhsp:19`, `:178`, `:635`,
`rctcficsql.dhsp:13`). Sur un projet specifique de 71 fichiers, avec les sources livrees en
`--search-dir` : 0 constat, 0 non verifie ; sans elles : 0 constat, et les RecordSql du standard en
`non_verifie`.

Avant de renommer un RecordSql, lister ses consommateurs : skill `generating-recordsql`,
`locate_rsql.py --recordsql <x>.dhoq:<nom>`.

## R11 -- une surcharge que sa base ne charge pas (#1025)

Documentation Divalto (page « DictionarySql ») : `OverWrite` est le « nom du dictionnaire surcharge »,
`OverWrittenby` le « nom du dictionnaire qui surcharge le dictionnaire courant. **Ce dictionnaire peut
ne pas exister.** » Et pour un module : « le module de surcharge est automatiquement charge au moment
du chargement du module surcharge ». Deux consequences :
- **cote base, rien a signaler** : un `OverWrittenBy` qui vise un fichier absent est normal -- les 267
  `.dhsq` du standard X.13 en declarent un, aucun n'existe. Le savoir avant d'ecrire dans la surcharge :
  `locate_rsql.py` dit « surcharge declaree, absente des racines lues » ;
- **cote surcharge, R11** : un `.dhsq` qui porte `OverWrite=<base>.dhoq` n'est charge que si
  `<base>.dhsq` le nomme dans son `OverWrittenBy`. **Un autre nom : la compilation refuse** --
  `Erreur 56 : Le fichier <base>.dhoq doit avoir <declaree>.dhoq comme surcharge et non pas
  <autre>.dhoq`, suivie d'une `Erreur 1` en cascade (constat d'un essai de compilation, #947 ; la
  version precedente de cette page disait, par deduction, « elle compile et ne s'execute jamais »).
  **Aucun `OverWrittenBy` dans la base** : non observe, ni a la compilation ni a l'execution. Le nom
  accepte est canonique, donc peut-etre deja pris : verifier la cible avant de renommer.

Base introuvable : `non_verifie`. Mesure : 0 constat sur les 5 surcharges reelles d'un projet
specifique (bases du standard en `--search-dir`) ; le standard n'en livre aucune.

## R12 -- `Init()` ou recherche sur l'instance d'un Reader, dans sa boucle (#967)

Dans la boucle, l'instance du Reader porte la **ligne courante** : `ReaderNext` la charge dans ses
champs. Un `Init()` sur la meme instance (documentation Divalto, page « Init » du RecordSql : « La
méthode Init initialise un RecordSql à espaces. ») ou une requete qui la recharge (page « Select » :
« La méthode Select exécute la requête et renvoie la première ligne de résultat. ») remplace cette
ligne, sans erreur : la suite du tour lit la ligne de la recherche. La recherche se fait sur une
**instance dediee** : dans la boucle qui lit
`Ventilation`, le standard cherche par `Seek_Ventilation(BlasVentilation, ...)` (`gttmwea000.dhsp`).

- **Signale**, apres le `ReaderNext` et dans la boucle, hors chaines et commentaires : `X.Init()` ;
  les methodes `Select` et `DirectSelect` (page « DirectSelect » : elle « exécute la requête et
  renvoie la première ligne de résultat ») ; les fonctions qui recoivent `X` en premier argument et
  dont le nom porte `Select_`, `Seek_` ou `SeekAndLoad_`. Une boucle lit le Reader de `X` quand
  un `ReaderNext` sur `X` (methode `X.ReaderNext(`, ou fonction `ReaderNext_<Nom>(X, ...)`) est
  dans son en-tete (`Loop`, `Do While`), dans le `While` d'un `Do` seul, dans son corps
  (`err = ReaderNext_<Nom>(X, ...)` avant le `While`) ou dans le `Until` d'un `Repeat` (page
  « Repeat - Until »). Tout le corps est lu quand le `ReaderNext` est dans
  l'en-tete ou le `Until`, ou quand la premiere ligne est lue juste avant la boucle ; sinon, ce qui
  suit le `ReaderNext`.
- **Pas signale** : les conditions seules (elles ne lisent rien) ; `GetCount`, qui rend un nombre ;
  `ReaderOpen` et `ReaderSelect` (methode, `DirectReaderSelect`, fonctions `ReaderSelect_<Nom>`,
  `PagingReaderSelect_`) : la documentation dit qu'ils rendent l'identifiant d'un Reader (page
  « ReaderSelect » : « La méthode retourne l'identifiant du Reader. ») et que d'autres lisent les
  lignes (page « Les Readers » : « Les méthodes ReaderFirst, ReaderNext etc. permettent de lire les
  lignes du résultat de la requête. » ; « Plusieurs Readers peuvent être ouverts simultanément sur
  la même instance d’un RecordSql »).
- **La fenetre est la boucle**, pas « entre `ReaderOpen` et `ReaderClose` » : la sequence documentee
  pose ses conditions apres le `ReaderOpen` (skill `coding-diva-advanced`, section « Reader »).
- **Non vu** : une recherche faite dans une procedure appelee depuis la boucle ; une instance passee
  sous un autre nom ; le code `[diva]` des masques ; une instruction ecrite apres le `ReaderNext` sur
  la meme ligne (`|`) ; **un second Reader ouvert sur la meme instance dans la boucle**
  (`ReaderSelect` sur `X` sous un autre identifiant, puis son `ReaderNext`) : la regle ne distingue
  pas un `ReaderNext` sur `X` d'un autre identifiant. La documentation permet plusieurs Readers sur
  une instance, et ce que la lecture du second fait de la ligne du premier n'est pas mesure ; au
  standard X.13, aucune boucle de Reader ne fait de `ReaderSelect` sur sa propre instance.
- **Un avertissement, pas une erreur** : la regle ne sait pas si la recherche rend une autre ligne.
  Une relecture de la ligne courante par sa propre cle n'en change pas -- c'est le seul constat du
  standard X.13 (4 541 `.dhsp`, 857 boucles qui lisent un Reader) : une relecture avant mise a jour.
  Sans la recherche par `Seek_` / `SeekAndLoad_`, 0 constat.

## R13 -- un champ « Masque pour SQL » cite dans un `<SELECT>` (#1006)

Documentation Divalto, page « Champs » de l'editeur de dictionnaire : « Masqué pour SQL [...] Si
"oui", le champ n’apparaît pas dans le fichier SQL ; il n’est pas créé dans la table SQL. » Le 4e
drapeau de `Flags=` est cette case (skill `managing-diva-dictionaries`, `reference/dhsd-5-zones.md`).
Un tel champ n'a donc pas de colonne a selectionner, et rien dans le nom ni dans la nature ne le
signale ; pour un champ a sous-champs, le dictionnaire
choisit de definir en base le champ OU ses sous-champs.

- **Signale** : `<X>.<Champ>` en tete de ligne du `<SELECT>` dont le 4e drapeau vaut `o` -- celui du
  `[CHAMP]`, ou celui que redefinit le `[PROPLOC]` de la table (`i` = herite). `<X>` se resout par les
  lignes de table du `<FROM>` et des jointures **du meme RecordSql** (`<JOIN>`, `<LEFTJOIN>`,
  `<RIGHTJOIN>`, `<FULLJOIN>`, `<CROSSJOIN>`, et les `<JOIN>` numerotees comme `<JOIN01>`) --
  `[<dico>.dhsd] <TABLE> [as <alias>]`, prefixe nu ou entre apostrophes ou guillemets (`'<dico>.dhsd'`),
  le nom de la table ou son alias : une table prefixee par son dictionnaire est lue dans **ce**
  dictionnaire (#1006 : la table d'un autre module, absente du dictionnaire par defaut) ; sinon dans le
  dictionnaire par defaut (`DefaultDictionary`).
- **Non vu** : un champ cite au milieu d'une expression ; une table absente du dictionnaire ou elle est
  cherchee (sous-requete, table derivee) ; un `.dhsq` sans `DefaultDictionary` dont la table n'est pas
  prefixee par son dictionnaire.
- **Dictionnaire introuvable** : `non_verifie`, jamais un constat. Chez un partenaire, passer les
  dictionnaires livres en `--search-dir`.
- **Mesure** sur le standard X.13, avec ses dictionnaires : 267 `.dhsq`, 12 488 citations jugees (4 116
  par une table prefixee par son dictionnaire, 8 370 par une table ou un alias du `<FROM>` et des
  jointures, 2 par le seul dictionnaire par defaut), 0 constat, 0 dictionnaire introuvable ; 68
  citations non jugees (table absente de son dictionnaire). Resoudre les alias
  sur tout le fichier donne deux faux constats au standard (un alias d'un autre RecordSql du meme fichier).
  Ne lire ni le prefixe entre apostrophes ou guillemets (55 lignes au standard) ni les
  sections `<JOIN01>` (118) laisse 177 citations non jugees.

## R14 -- une colonne typee sans `Name=` sous `ZoomOptimize=yes` (#646)

Documentation Divalto, page « Optimisation d'un RecordSql pour le ZoomSql » : « la présence de cet
attribut entraîne la nécessité de donner un "Name" aux expressions ». Hors `ZoomOptimize`, la forme
sans `Name` est valide -- les deux cohabitent, et la recopier d'un RecordSql a l'autre est le piege.

- **Signale** : dans le `<SELECT>` d'un `<RecordSql ... ZoomOptimize=yes>`, une ligne logique (une
  ligne finie par `\` continue sur la suivante, commentaire retire) qui porte une colonne typee --
  `as <Alias> (>dico Champ)` ou `as <Alias> (n[,m])` -- sans `Name=`.
- **Pas signale** : `CAST(x AS VARCHAR(n))` (un type SQL, pas une colonne) ; tout RecordSql sans
  `ZoomOptimize`.
- **Non vu** : une expression sans typage ; un `ZoomOptimize=yes` ecrit sur une ligne de suite de la
  balise `<RecordSql` (la regle ne lit que la ligne de la balise). Mesure : les 2 083 balises
  `<RecordSql` du standard X.13 tiennent chacune sur une ligne.
- **Mesure** sur le standard X.13 : sous `ZoomOptimize`, 1 362 colonnes typees, toutes avec `Name` ;
  hors `ZoomOptimize`, 1 550 sans `Name` (non jugees) ; 0 constat.

---

## R15 -- `UpdateWhere` sans `InitForUpdateWhere` sur la meme instance (#579)

La documentation Divalto (page « InitForUpdateWhere ») : la methode « initialise un RecordSql a
$0 », et elle « n'est a utiliser qu'avec la methode UpdateWhere ». Les champs a mettre a jour
s'assignent donc **apres** elle (#579).

- **Ce que R15 lit** : dans un `.dhsp`, routine par routine, les trois formes d'appel --
  `<inst>.UpdateWhere()`, la fonction generee `UpdateWhere_<Vue>(<inst>, ...)`, l'alias de domaine
  `<DOM>_UpdateWhere_recordSql(<inst>, ...)` -- et les deux formes d'init, `<inst>.InitForUpdateWhere()`
  et `<DOM>_InitForUpdateWhere(<inst>)` (`GT_`, `PV_` au standard). Un `UpdateWhere` dont l'instance n'a
  pas recu d'init plus haut dans la meme routine est signale, en avertissement. Casse ignoree ; le
  commentaire `;` et l'en-tete d'une routine (`UpdateWhere_<Vue>_Av(...)`) ne sont pas des appels.
- **Ce qu'elle signale a tort** (faux positif connu) : une init faite **ailleurs** que dans la routine
  de l'`UpdateWhere` -- dans une routine appelee (`Preparer(Inst)` puis `Inst.UpdateWhere()`), ou chez
  l'appelant pour une instance recue en parametre. Conduite a tenir : relire la routine qui fait l'init ;
  si elle appelle bien `InitForUpdateWhere` sur la meme instance avant l'assignation des champs, ecarter
  le constat. Le standard X.13 appelle l'init dans la routine meme de l'`UpdateWhere` (32 appels sur 32).
- **Ce qu'elle ne voit pas** : une init posee dans une branche (`If`, `Switch`) -- elle compte pour toute
  la suite de la routine, que la branche soit prise ou non ; si elle ne l'est pas, l'`UpdateWhere` part
  sans init sans que R15 ait rien dit (essai du linter sur un `If` et sur un `Switch`). Conduite a
  tenir : poser l'init sur le chemin de l'`UpdateWhere`, juste avant l'assignation des champs, comme le
  standard. Ne sont pas vues non plus une instance atteinte par un chemin pointe
  (`Rec.Inst.UpdateWhere()`) et une fonction generee sans nom de vue (`UpdateWhere_(inst)`) -- aucune
  des deux formes n'existe au standard X.13. Et la place de l'assignation : une variante qui exigeait
  les champs assignes apres l'init levait 1 faux positif sur les 32 appels du standard -- elle est
  ecartee.
- **Le `Where` se pose avant ou apres l'init** : au standard X.13, 29 fois avant, 2 fois apres
  (`cctmchkc8.dhsp`, `pvtmchkpvficsync.dhsp`) ; le 32e (`gttmchkbexent.dhsp`) ne pose pas de `Where`
  dans la routine : il passe l'instance, avant l'init, a une routine d'un module protege
  (`BEX_Initialiser_Lecture_Detail_Col`), dont le corps n'est pas lisible.
- **Mesure** sur le standard X.13 : 32 `UpdateWhere`, tous precedes de leur init -- 0 constat.
