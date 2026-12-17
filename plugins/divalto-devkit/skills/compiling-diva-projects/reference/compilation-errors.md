# Erreurs de compilation courantes

## Format du rapport

**Deux formats reels**, selon l'action :

- **`build` incrementale** : le rapport n'a **PAS** de ligne francaise `Erreur(s)=`. Le compte
  d'erreurs est porte par l'en-tete **`[TOTAL_ERRORS]N`**, accompagne de lignes
  `[INFO]` / `[WARNING]` / `[ERROR]`. C'est le format le plus courant.
- **`buildall` complet** : idem, **plus** la ligne de resume francaise ci-dessous.

`[TOTAL_ERRORS]` est donc un resume de **1re classe** : ne jamais conclure "rapport illisible"
au motif qu'il manque `Erreur(s)=`.

Ligne de resume du `buildall` :

```
Erreur(s)=0   Warning(s)=0   Diva=42   Masques=5   Dictionnaires=3   Sql=8   Objets proteges=0
Duree=0:01:23
```

| Champ | Signification |
|-------|---------------|
| `Erreur(s)=` | Nombre d'erreurs (0 = succes) |
| `Warning(s)=` | Nombre de warnings |
| `Diva=` | Fichiers source DIVA compiles |
| `Masques=` | Masques ecran compiles |
| `Dictionnaires=` | Dictionnaires compiles |
| `Sql=` | RecordSql compiles |
| `Objets proteges=` | Objets proteges compiles |
| `Duree=` | Temps total (format H:M:S) |

---

## Extraction des erreurs

**Passer par `scripts/parse_compilation.py`** : il applique la regle de verdict complete et
extrait les erreurs avec leur fichier source. Les recettes manuelles ci-dessous sont donnees
pour comprendre le format, pas pour remplacer le script.

Deux pieges du format reel, que le script traite deja :

1. **Les lignes `[WARNING]` / `[INFO]` / `[TOTAL_ERRORS]` ne sont pas des erreurs**, meme
   quand leur texte contient le mot "erreur" (ex. un warning "risque d'erreur"). Un pattern
   qui ne les exclut pas produit de faux positifs et fausse le verdict.
2. **Le fichier source n'est PAS systematiquement sur la ligne precedente.** Il apparait
   selon les cas sur la ligne d'erreur elle-meme (`[ERROR]/chemin/monfichier.dhsp (7) ...`),
   sur la ligne **suivante** (continuation `Fichier:... Ligne:N`), ou seulement dans le
   contexte precedent. Une extraction `-Context 1,0` attribue donc l'erreur au mauvais
   fichier des qu'il y a deux erreurs consecutives.

La ligne de continuation `Fichier:... Erreur numero N` **decrit** l'erreur precedente : elle
ne compte pas comme une erreur supplementaire.

---

## Erreurs courantes et solutions

### Profil absent du projet

**Symptome** : `Profil 'x' absent du projet <nom>.` -- message emis par `compile_project.py`
**avant** xwin7, avec la liste des profils que le `.dhpt` declare ; ou, si le script est
contourne, `Profil X inexistant` emis par xwin7.

**Premiere cause a ecarter (#355)** : le profil n'est **pas declare** dans les `[profil]` du
`.dhpt`. Un `.dhpt` d'integrateur porte ses propres profils : aucun n'est « standard », et
un nom copie d'un exemple n'existe pas forcement. **Solution** : lire la liste du message (ou
`compile_project.py --project <dhpt> --list-profiles`) et passer un profil declare.

**Seconde cause, script contourne** : le nom du profil porte un accent et le `.ps1` a ete
ecrit en UTF-8 au lieu d'ISO-8859-1 (`développement` : `0xE9`, pas `0xC3A9`). **Solution** :
encoder le script .ps1 en ISO-8859-1 (voir reference/xwin7-syntax.md).

### Fichier source introuvable

**Symptome** : `Erreur : fichier "xxx.dhsp" introuvable`
**Cause** : fichier reference dans [fichiers] du .dhps mais absent du repertoire source
**Solution** : verifier que le fichier existe, ou le retirer du .dhps

### Erreur de syntaxe DIVA

**Symptome** : `Erreur de syntaxe` avec numero de ligne
**Cause** : code DIVA invalide (variable non declaree, procedure manquante, etc.)
**Solution** : corriger le code source a la ligne indiquee

### Lire la premiere erreur d'une cascade

Une seule faute peut faire remonter d'autres erreurs : le compilateur perd le fil et signale ce
qui suit. **Corriger la premiere erreur du rapport, recompiler, puis regarder ce qui reste** --
les suivantes disparaissent souvent avec elle. `parse_compilation.py` rend les erreurs dans
l'ordre du rapport : la premiere de `errors[]` est celle a lire.

| Premiere erreur | Ce qui a suivi | Source |
|---|---|---|
| `Erreur 93 : <NOM> : Double definition`, sur l'objet d'un module | `Erreur 99 : Mot inconnu : EndStructure`, d'autres doubles definitions | vecu (#594), reproduit par compilation |
| `Erreur 56` (surcharge de RecordSql mal nommee) | `Erreur 1 : Erreur de syntaxe` | essai de compilation |

L'`Erreur 135` a une cause propre, hors cascade : un fichier sans fin de ligne finale
(skill `writing-diva-files`).

### `Erreur 94 : <NOM> : Mot reserve du langage`

**Symptome** : sur la declaration d'un identifiant qui porte le nom d'une instruction (`1 smsg 1`).

**Cause** : l'identifiant porte le nom d'une **instruction** du langage. Mesure par compilation :
declarees en variable de niveau module, 144 des 145 instructions du langage sont refusees (une
erreur par ligne), `affectation` est acceptee.

**Solution** : renommer l'identifiant, puis relire la premiere erreur (section ci-dessus).
`linting-diva-code` signale un identifiant declare au nom d'une instruction (regle `S19`). Un nom
de **fonction** native n'est pas controle : son refus n'est pas observe.

La liste est celle des **instructions**, pas des noms qui ont l'air reserves : `Date` et `Error` ne
sont pas des instructions du langage, et le standard X.13 declare `Date` 40 fois (24 variables, 16
parametres), dans des sources qui compilent.

### `Erreur 93 : <NOM> : Double definition` -- attribuee a l'objet d'un module

**Symptome** (#594) : apres l'ajout d'un `Module "<module>.dhop"`, l'appelant echoue sur des
lignes de l'**objet** du module, pas de son propre source :

```
[ERROR]/.../objets/<module>.dhop (<l>) Erreur 93 : <STRUCTURE> : Double definition. Defini en ligne <n> de <inclus>.dhsp
[ERROR]/.../objets/<module>.dhop (<l>) Erreur 99 : Mot inconnu : EndStructure
```

puis d'autres doubles definitions. Le message nomme l'objet et l'inclus, pas la ligne a corriger.

**Ce que porte l'objet** : l'objet d'un module porte la definition de ses `Public Structure`
(objets du standard X.13 : 122 structures `Public` sur 122 y figurent, 0 sur 43 sans `Public`).
Le programme qui declare ce module ne l'emploie pas telle quelle : il la redefinit pour l'utiliser.

**Cause** (mesuree par compilation) : le programme definit la structure -- par l'`Include` du source
qui la declare -- **avant** la ligne `Module` d'un module dont l'objet porte la meme structure, que ce
module inclue le meme fichier, en inclue une copie ou la definisse lui-meme. Les deux erreurs sont
rattachees a l'objet du module, pas au programme.

**Correctifs** :
1. **Placer la ligne `Module` avant la definition** (avant l'`Include`) : mesure, l'erreur disparait.
   C'est l'ordre des 11 programmes du standard X.13 qui definissent une structure (8 dans leur propre
   source, 3 par un `Include`) et declarent un module dont l'objet porte la meme -- 23 paires structure /
   module ; l'un d'eux commente sa ligne `Module` : « à ne pas déplacer sinon problème de compilation ».

Hors de ce cas -- une `Public Structure` que le programme definit deja et que l'objet du module porte
aussi --, l'ordre du standard est `Module` apres les `Include` (sur 3 703 `.dhsp` du standard X.13 qui
portent les deux, 3 619 placent leur premier `Module` apres leur premier `Include`, 3 532 tous leurs
`Module` apres le dernier) : le correctif 1 ne vaut que pour la structure en double.

**Pour confirmer, compiler le fichier seul** : un build de plusieurs fichiers peut masquer l'erreur
selon l'ordre de compilation. Mesure : trois appelants dans un meme build, aucune erreur ; l'appelant
fautif compile seul, l'Erreur 93.

Une `Structure` sans `Public` ne figure pas dans l'objet.

### `Erreur 105 : Le module <X>.DHOP ne peut etre surcharge que par <y>.dhop`

**Symptome** : la compilation refuse le module de surcharge et **nomme** le seul nom qu'elle
accepte.

**Cause** : le nom du fichier de surcharge ne correspond pas a ce que le module standard
declare dans son `OverWrittenBy`. C'est le compilateur qui impose le nom, pas une convention.

**Solution** : lire le nom impose dans le message -- ou, avant meme de compiler, dans le
module standard : `grep -i "OverWrittenBy" <module_standard>.dhsp`, sans ancrage en debut de
ligne (la valeur s'ecrit entre apostrophes, entre guillemets ou apres une tabulation : skill
`coding-diva-advanced`, `reference/overwrite-pattern.md`, regle d'or).

> **Avertissement de securite, et c'est le point important.** Le nom impose est un nom
> **canonique** : il est donc **potentiellement deja utilise** par un autre developpement du
> meme client. Verifier l'existence de la cible **AVANT** tout renommage :
>
> ```bash
> py writing-diva-files/scripts/move_file.py --source <a> --dest <b>
> ```
>
> Ce script refuse d'ecraser. Un `mv` / `cp` / `>` ne refuse rien, ne declenche aucun hook,
> et une compilation verte ne prouve **pas** qu'aucun code tiers n'a ete detruit.

### `Erreur 56 : Le fichier <base>.dhoq doit avoir <declaree>.dhoq comme surcharge et non pas <autre>.dhoq`

**Symptome** : la surcharge d'un RecordSql (`.dhsq` portant `OverWrite=<base>.dhoq`) est refusee,
et le message nomme le seul nom accepte. Constat d'un essai de compilation, sur ce cas : une
surcharge creee sous un autre nom que celui que la base declare ; l'erreur est suivie d'une
`Erreur 1 : Erreur de syntaxe` (cascade : lire la premiere). Ce n'est pas l'`Erreur 105`, qui
est celle des modules.

**Cause** : la base declare sa surcharge dans sa balise `<DictionarySql ... OverWrittenBy="...">`
-- suffixe `u` pour les 267 `.dhsq` du standard X.13. Le nom se lit : `grep -i "OverWrittenBy"
<base>.dhsq` (l'attribut est dans la balise ouvrante, jamais en debut de ligne).

**Solution** : la meme precaution que pour l'`Erreur 105` -- le nom impose est canonique, donc
peut-etre deja pris par un autre developpement : verifier la cible avant de renommer
(`writing-diva-files/scripts/move_file.py`). `linting-diva-code` signale une surcharge que sa
base ne nomme pas, avant compilation (regle `R11`).

### `Erreur 106 : Le module <X>.DHOP ne peut etre surcharge`

**Cause** : le module vise ne declare aucun `OverWrittenBy` -- il ne s'est pas declare
surchargeable. C'est le cas des programmes principaux `PP` : chercher le `TT` de meme numero
(skill `coding-diva-advanced`, `reference/overwrite-pattern.md`, section « `PP` / `TT` »).

La documentation exige aussi l'`OverWrite` dans le module de surcharge ; qu'un `OverWrite`
absent produise cette erreur-la n'est **pas verifie**.

### `Erreur 99 : Mot inconnu : <NOM>` -- plusieurs causes distinctes

**Symptome** : `[ERROR]/chemin/monfichier.dhsp (7) Erreur 99 : Mot inconnu : <NOM>`

Le compilateur dit qu'un identifiant ne resout pas. Il ne dit pas **pourquoi**. Les causes, dans
l'ordre ou il faut les eliminer :

| # | Cause | Indice | Correctif |
|---|---|---|---|
| 1 | **Environnement / implicite actif** ne correspondant pas au projet | erreurs « Module absent » **en cascade**, sur des fichiers qui **existent** | valider l'implicite AVANT de compiler (cf. `understanding-integrator-workspace`) -- ne rien toucher au source |
| 2 | **Objet du module perime, compile par un autre projet** | `<NOM>` est bien `Public` dans le source du module declare, mais absent de son objet (`grep -a -c "<NOM>" <module>.dhop` rend 0) ; source plus recent que l'objet. Mesure (essai : deux projets specifiques, appel direct par `Module`, puis une surcharge de module standard) : le build de l'appelant ne recompile pas cet objet | construire d'abord le projet proprietaire du module, puis l'appelant -- ne rien toucher au source (voir l'`Erreur 98` ci-dessous) |
| 3 | **Declaration `Module` manquante** pour une fonction publique | `<NOM>` est une `Public Function` / `Public Procedure` portee par un autre module -- ou par une **surcharge** seulement : declarer le module standard ne la fait pas voir (mesure) | ajouter `Module "<le module qui la DEFINIT>.dhop"` dans **votre** source -- la surcharge elle-meme si la fonction n'existe que la |
| 4 | **Enregistrement non declare localement** | `<NOM>` est un enregistrement (`G3XZ`, `Zoom`, `RowInfo`...) | le declarer chez vous : `Public Record '<dico>.dhsd' <TYPE> <NOM>` |
| 5 | **Constante d'un `Include` absente d'une surcharge, ou du `[diva]` d'un masque** (#922, #642) | `<NOM>` est une constante (`OUI`, `NON`, `C_PICOD_BL`...) que le module standard recoit par ses `Include` ; la surcharge (`OverWrite`) ne declare que des `Module` -- ou le `[diva]` d'un masque, qui ne voit que ses propres `Include` (pas ceux des programmes du projet, zoom compagnon compris) | l'`Include` du fichier qui la declare dans **votre** source (pour un masque : en tete de son `[diva]`), ou une redeclaration locale (`Const`) : skill `coding-diva-advanced`, `reference/overwrite-pattern.md`, « Constantes » ; pour un masque, skill `manipulating-dhsf-screens`, `reference/dhsf-structure.md` |

**Ne pas confondre 3 et 4.** `Module` fait lire l'interface de l'objet -- ses fonctions et
procedures publiques, et la definition de ses `Public Structure` (voir l'`Erreur 93` ci-dessus),
que le programme redefinit pour les utiliser. Un enregistrement, lui, se declare dans le
programme qui l'utilise : c'est la convention DIVA (cause 4, et le paragraphe suivant). Et
`Module` n'est **pas transitif** -- declarer un module A qui depend de B ne donne aucun acces
aux publiques de B. Le detail des mecanismes est dans le skill `coding-diva-advanced`
(`reference/overwrite-pattern.md`, « Un enregistrement se declare dans le programme qui l'utilise »).

**Utiliser un enregistrement public declare dans un module** : le programme le **redeclare
lui-meme**, avec la meme declaration classique -- par exemple `Public RecordSql 'GTRSART.dhoq' Article`
(forme du standard) --, et la donnee est alors partagee (documentation Divalto, page « Public » :
« A l'exécution, les données publiques sont communes à tous les modules et masques qui ont déclaré
ces données avec Public. »). La notation pointee `RecordDiva <module>.<Structure> <var>` existe
(page « RecordDiva » : `[module.]structure` ; 338 emplois au standard X.13), mais ce n'est pas la
forme a privilegier.

**Piege de la cause 3** : le module manquant n'est pas toujours greppable. Certaines familles
de helpers generes vivent dans un module **compile** dont la source n'est pas livree -- la
recherche textuelle dans les sources ne trouve rien, alors que c'est bien une declaration
`Module` qui manque, pas un nom mal orthographie. Pour le trouver :
`searching-erp-sources/scripts/extract_dhop_protos.py <dossier des objets> --function <NOM>` nomme
l'objet dont l'interface declare `<NOM>` (skill `searching-erp-sources`, "Module livre sans
source"). Si aucun objet ne le declare, `<NOM>` est peut-etre un alias (`define <NOM> = <autre>`,
porte par un include) ou une constante (cause 5) : les chercher dans les sources (#830).

**La cause 5 ne se voit qu'a la compilation** : le linter analyse un fichier seul, sans resoudre
ses `Include` ni ses constantes -- `0 erreur` au lint ne dit rien de ce point.

### `Erreur 98 : Fonction <F> inconnue dans le module <Y>.dhop`

**Symptome** : l'erreur est attribuee au fichier **appelant**, sur la ligne de l'appel -- parfois
sans rapport avec la modification en cours. Elle nomme le module, pas le fichier a corriger.

| Cause | Indice | Correctif |
|---|---|---|
| `<F>` ne designe pas une fonction publique du module -- cas releve : une variable lue par `<Y>.<Variable>` (skill `coding-diva-advanced`, « Visibilite et partage inter-module ») | dans `<Y>.dhsp`, `<F>` n'est pas declaree `Public Function` / `Public Procedure` | n'appeler que des publiques ; une variable se lit par un accesseur |

**L'objet perime d'un autre projet** est mesure sous l'`Erreur 99` (cause 2), pas sous celle-ci.
Ce qui suit vaut pour lui.

**Le controle par `grep` vaut dans le sens de l'absence** : les noms publics d'un module figurent
dans son objet, a la casse exacte (echantillon du standard X.13 : 6 589 noms publics de 300
modules, tous trouves). 0 occurrence = la fonction n'est pas dans l'objet ; une occurrence ne
prouve pas qu'elle y est definie (non mesure : un nom seulement appele pourrait y figurer).

**Trouver le projet proprietaire** : `compile_project.py --project <dhpt> --declarations <Y>.dhsp`
le rend dans `a_compiler` (seul le repertoire du `.dhpt` est examine).

**Ce qui est mesure, et ce qui ne l'est pas.** Mesure (essai de compilation : deux projets
specifiques, un appel direct par `Module`, puis la surcharge d'un module standard) : construire un
projet **ne recompile pas** le module perime d'un autre projet -- l'objet reste identique, octet
pour octet --, et l'erreur obtenue est l'**`Erreur 99 : Mot inconnu : <F>`** sur la ligne de
l'appelant, dans les cinq formes d'appel essayees ; construire d'abord le projet proprietaire,
puis l'appelant, la fait disparaitre. Non mesure : le meme cas avec des projets de surcharge.

### Objet non regenere -- un rapport a `Erreur(s)=0` et un objet perime (#954)

**Symptome** : l'objet ne suit pas le source -- un element ajoute au source n'y est pas --,
alors que la derniere compilation rapporte `Erreur(s)=0`.

**Cause** : l'objet n'a **pas ete regenere**. Un build etablit la liste des fichiers a
compiler « en fonction des dates de modification des fichiers » (documentation Xwin, « Pour
construire un projet ») : quand le source est plus **ancien** que son objet, il peut n'avoir
rien a recompiler, et le rapport dit vrai en annoncant 0 erreur. Rapport exact et binaire perime coexistent donc : `Erreur(s)=0` repond
a « la compilation a-t-elle echoue ? », **jamais** a « mon objet est-il a jour ? ».

**Ce qui peut rendre un source plus ancien que son objet n'est pas etabli.** Pas un `git checkout` : git
ecrit les fichiers a l'heure du checkout, le source devient donc plus **recent** que
l'objet (mesure). Declencheurs possibles, **non verifies** : une restauration qui conserve
les dates (archive, copie horodatee), des objets eux-memes versionnes et reextraits, un
objet recompile depuis une autre copie apres la mise a jour du source.

L'objet compile se trouve cote `repobjet` / `repobjetsurcharge` du profil utilise.

**Correctif** : redonner au source un horodatage plus recent que l'objet (le reenregistrer,
`touch`), **ou** recompiler en `-action buildall` sur le sous-projet -- une reconstruction
ne consulte pas les horodatages.

### Erreur de compilation masque (.dhsf)

**Symptome** : erreur dans un fichier .dhsf
**Cause** : element graphique mal configure, reference de champ inexistant
**Solution** : verifier la structure du masque (cf. le skill manipulating-dhsf-screens)

### Erreur de compilation dictionnaire (.dhsd)

**Symptome** : erreur dans un fichier .dhsd
**Cause** : trou de position, champ non declare, section mal fermee (DICT01-DICT17 de managing-diva-dictionaries)
**Solution** : valider avec managing-diva-dictionaries

### Erreur de compilation RecordSql (.dhsq)

**Symptome** : erreur dans un fichier .dhsq
**Cause** : colonne inexistante, table inexistante, syntaxe SQL invalide
**Solution** : verifier le RecordSql (voir generating-recordsql)

### `Erreur fatale 9 : Erreur dictionnaire : RecordSql absent. <x>.dhoq : <NOM>`

**Symptome** : la declaration d'un RecordSql est refusee. Le message parle de dictionnaire et
envoie chercher un `.dhoq` perime ou un dictionnaire abime -- souvent a tort.

**Deux causes** :
- **un nom d'instance pris pour le nom du RecordSql** (#551). Dans
  `RecordSql <x>.dhoq <NomRecordSql> [<instance>]`, le second mot est le **nom du RecordSql** (un
  `<RecordSql Name=...>` du `.dhsq`), le troisieme -- facultatif -- le nom de l'instance. Pour une
  seconde instance, `RecordSql <x>.dhoq <AutreInstance>` fait chercher un RecordSql de ce nom ;
  elle s'ecrit avec les trois mots : `RecordSql <x>.dhoq <NomRecordSql> <AutreInstance>` ;
- **un RecordSql renomme** dans son `.dhsq`, que ses consommateurs nomment encore (#1002).

`linting-diva-code` signale les deux avant compilation (regle `R09`), que le fichier soit ecrit
entre guillemets ou non. Avant de renommer un RecordSql, lister ses consommateurs :
`generating-recordsql/scripts/locate_rsql.py`.

---

## Prerequis avant compilation

1. `C:\divalto\sys\xwin7.exe` accessible
2. Fichier .dhpt valide (voir managing-diva-projects)
3. Tous les .dhps references existent
4. Tous les fichiers source references existent
5. Profil lu dans les `[profil]` du `.dhpt` (`--list-profiles`) ; s'il est accentue, `.ps1` en ISO-8859-1 (`compile_project.py` le fait)
6. Repertoire de sortie du rapport existe
7. Tous les fichiers source en ISO-8859-1 + CRLF (PROJ01, PROJ02)

## Post-compilation

1. **Etablir le verdict avec `parse_compilation.py`** (source unique). Le succes exige que
   TOUT soit vrai : un resume dit 0 erreur (`[TOTAL_ERRORS]0` **ou** `Erreur(s)=0`), **ET**
   aucune ligne `[ERROR]`, **ET** aucune erreur **hors compilation** (`N ERREUR(S) autre(s)`,
   `absent ou inaccessible. Code=` -- leur cause, quand le rapport la nomme, est rangee dans
   `info_other_errors_causes`), **ET** aucune
   interruption ni abandon (`Compilation interrompue`, `Construction du projet arretee`,
   `Fin anormale`). Un build **interrompu** affiche `Erreur(s) 0` alors que les objets ne
   sont **pas** a jour : ce n'est jamais un succes.
2. Si erreurs : le script les rend avec leur fichier source et leur ligne.
3. Si succes : possibilite de lancer la synchronisation SQL (voir `syncing-diva-sql`).

---

## Quitus (compilation de livraison)

> Distinct de la **boucle de compilation de dev** (cf. SKILL.md). Le **quitus**
> est une passe de **livraison / pre-prod** : il (re)compile l'ensemble des `.dhpt`
> puis lance un **controle de coherence**.

> **Disponibilite** : `quitus.bat` / `quitus.dhop` ne fait **PAS partie du package
> Divalto de base** -- c'est un outil des **PowerTools**, telecharge separement. Un
> partenaire peut donc **ne pas l'avoir** : verifier sa presence avant de s'appuyer
> dessus (a defaut, le controle de coherence se fait autrement / manuellement).

`quitus.bat` (PowerTools) orchestre :
1. la compilation de **tous les `.dhpt`** du perimetre ;
2. si 0 erreur, l'ouverture de l'ERP via `xrtdiva.exe quitus.dhop`, qui **controle la
   coherence objets <-> sources** (via horodatages). Ce qu'il detecte au juste n'est
   **pas verifie** ici. L'idee qu'une recompilation du standard « rendrait la surcharge
   obsolete » supposerait la surcharge fusionnee dans l'objet standard : pour un `.dhsp`,
   `migrating-erp-downgrade` mesure l'inverse -- deux objets distincts, assembles en memoire
   a l'execution, l'objet standard gardant sa date de livraison apres un `buildall` du
   projet de surcharge.

**Caracteristiques** :
- **Interactif** : `quitus.bat` lit des choix `set /p` (R/C/A) -> **non pilotable en
  mode non-interactif**. Ne pas tenter de l'automatiser aveuglement.
- **Resultats** : lire les fichiers **`quitus*.txt`** produits (le rapport n'est pas
  sur stdout).

> **Piege -- automatiser un `.bat` interactif par pipe stdin** : `echo R | quitus*.bat`
> peut **boucler a l'infini**. Un `pause` lit la **console (CON)**, pas le pipe ; une
> boucle `set /p` rappelee apres `pause` ne consomme donc jamais le pipe (EOF) ->
> recursion jusqu'au stack overflow cmd. Si vous devez piper, fournir **deux** entrees
> (`(echo R & echo A)`) pour que le second `set /p` declenche la sortie ; mieux : si
> vous **possedez** le `.bat`, remplacer `pause` par `timeout /T 0 /NOBREAK >nul` ou
> court-circuiter l'interactivite par une variable d'environnement.

La **preparation de la livraison** elle-meme (mise en pack, reset de repertoires,
filtrage des surcharges, zip...) depend du processus **propre a chaque projet /
integrateur** et n'est pas couverte ici.
