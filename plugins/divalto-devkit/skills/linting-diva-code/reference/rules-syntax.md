# Regles Syntaxe (S01-S19) et Langage inexistant (L01-L04)

## Syntaxe

| Code | Severite | Description | Detection |
|------|----------|-------------|-----------|
| S01 | error | Concatenation avec `+` au lieu de `&` | Regex: `+` entre expressions string |
| S02 | warning | `VRAI`/`FAUX` au lieu de `True`/`False` | Keyword match |
| S04 | error | `Function` sans `FReturn` | Parse blocs Function -- `[Public\|Private\|Protected] Function <type> <nom>`, le premier mot apres `Function` etant le type de retour --, verifier FReturn. Mesure X.13 : 70 757 declarations lues (4 767 tant que la visibilite n'etait pas lue), 0 constat |
| S06 | error | Code DIVA dans un `.dhsf` (hors blocs `[diva]` / `[diva_base]`) | Type de fichier + pattern code |
| S07 | error | Code DIVA dans un `.dhsq` | Type de fichier + pattern code |
| S08 | *V2* | `Zoom.Valretour` utilise sans initialisation | Analyse de flux semantique |
| S09 | *V2* | `public` sur une procedure surchargee (Erreur 210) | Necessite de savoir si la proc surcharge le standard. Un critere intra-fichier **sur** existe (une procedure `X` dont le corps appelle `Standard.X()` **est** une surcharge, sinon l'appel ne resoudrait pas) mais il ne trouve **rien** : 0 constat sur 5241 `.dhsp` reels. La regle serait juste et sans prise -- voir la fiche ci-dessous |
| S10 | error | `OverWrittenBy` pointant un `.dhsp` (source) au lieu d'un `.dhop` (compile) | Regex sur la ligne `OverWrittenBy` ; signale si la cible finit par `.dhsp` |
| S11 | error | Procedure/Function **locale** appelee avant sa definition, **sans `Proto`** | Releve les definitions et les `Proto` du fichier, puis tout appel a un nom defini plus bas sans prototype prealable |
| S12 | error | Ligne **physique** de plus de **251 caracteres** | Longueur de chaque ligne. Portee : **`.dhsp` et `.dhsf`** seulement -- les `.dhpt`/`.dhps` en sont exclus sur preuve contraire |
| S13 | warning | Champ de dictionnaire **recopie dans un champ plus court** : valeur tronquee a droite (alphanumerique), ou **0** au-dela de la partie entiere (numerique) | `<inst>.<a> = <inst>.<b>` ; enregistrements declares dans le fichier, Natures lues au dictionnaire. Decimales et Natures `N,D<m>` non comparees -- voir la fiche ci-dessous |
| S14 | error | Le fichier se declare **lui-meme** comme `Module` (directement, ou par un fichier qu'il inclut) : erreur de compilation | Suit les `Include` a toute profondeur et cherche `Module "<lui>.dhop"` -- voir la fiche |
| S15 | error | Calcul ou litteral passe a un parametre declare **par adresse** (`&`) : la routine attend une variable de l'appelant | Signatures du fichier, de ses inclus et des modules declares (source introuvable : `non_verifie`) ; `.dhsp` et bloc `[diva]` -- voir la fiche |
| S16 | error | `Return` dans une procedure ou une fonction **sans `Gosub`** (sortir par `PReturn` / `FReturn`) | Blocs Procedure/Function ; `.dhsp` et bloc `[diva]` -- voir la fiche |
| S17 | info | Declaration de portee module (`HFile`, `Record`, variable) **jamais citee** -- HORS jeu par defaut (`--rules S17`) | Nom en mot entier hors de sa ligne, inclus lus ; declarations publiques exclues -- voir la fiche |
| S18 | error | Mot-cle de **l'autre nature** dans une routine : `Beginp`/`Endp` ou `PReturn` dans une `Function`, `Beginf`/`Endf` ou `FReturn` dans une `Procedure` | De la declaration de la routine a son premier `End` ; `.dhsp` et bloc `[diva]` -- voir la fiche |
| S19 | error | Identifiant declare au nom d'une **instruction** du langage (Erreur 94 : Mot reserve du langage) | Ligne `<niveau> <nom> ...` dont le nom est l'une des 144 instructions du langage que le compilateur refuse (mesure) ; `.dhsp` et bloc `[diva]` -- voir la fiche |

## Langage inexistant

| Code | Severite | Description | Detection |
|------|----------|-------------|-----------|
| L01 | error | `ForEach` (n'existe pas en DIVA) | Keyword: `\bForEach\b` |
| L02 | error | `Try`/`Catch`/`Finally` (pas d'exceptions en DIVA) | Keyword: `\bTry\b`, `\bCatch\b` |
| L03 | error | `Class` (pas d'OOP en DIVA) | Keyword: `\bClass\b` suivi d'un nom |
| L04 | error | Threads (n'existent pas en DIVA) | Keyword: `\bThread\b`, `\bCreateThread\b` |

## Contexte DIVA

- **Concatenation string** : operateur `&` (pas `+` qui est addition numerique). S01 ignore desormais un `+` a l'interieur d'un litteral (ex `Modify('+','%2B',...)`).
- **Booleens** : `True`/`False` (pas `VRAI`/`FAUX` qui n'existent pas)
- **Boucles** : `Loop`/`EndLoop`, `For`/`Next`, `Repeat`/`Until`, `Do`/`While`/`Wend`
- **Separateurs** : `|` separe deux instructions sur une meme ligne logique -- ce n'est NI un commentaire NI un OU ; le commentaire est `;`
- **Pas de** : ForEach, Try/Catch, Class, Thread
- **Surcharge / `OverWrittenBy`** (S10) : la directive doit referencer l'objet **compile** qui surcharge, dont l'extension depend du type de fichier source : `.dhsp` -> `.dhop`, `.dhsq` -> `.dhoq`, `.dhsd` -> `.dhod`. Les jointures `.dhsj` font exception (elles restent en `.dhsj`). S10 est donc **scopee aux `.dhsp`** : detecter un `.dhsp` la ou l'on attend un `.dhop`. Une regle generique « doit finir en `.dhop` » produirait des faux positifs sur tous les `.dhsq` (qui utilisent legitimement `.dhoq`).

## S11 -- appel avant definition, sans prototype

Une procedure ou fonction **locale** doit etre **declaree avant son premier appel** :
le compilateur DIVA resout les appels au fil du module. Le mot-cle `Proto` existe
exactement pour lever cette contrainte -- *« le prototype d'une fonction permet
d'appeler la fonction avant qu'elle soit reellement definie. Cela permet de resoudre
les problemes d'ordre des fonctions dans les sources »* (Manuel de reference DIVA,
« Les prototypes ») :

```diva
Proto Procedure Piece_Calculer_Marge(bMajPaTotMt, RemPiedFl)
  ; declaration des parametres formels
EndProto

; ... l'appel peut desormais preceder la definition
Piece_Calculer_Marge(True, 0)
```

**Mesure sur le standard X.13** (4245 `.dhsp` portant au moins une procedure locale) :
**37** appels anticipes, **tous** couverts par un `Proto` prealable, et **aucun sans**.
1215 fichiers declarent au moins un prototype. La regle est donc muette sur le standard
et ne signale que le vrai defaut (#274).

> **Piege d'implementation** : les commentaires de **milieu de ligne** doivent etre
> retires avant de chercher les appels. Sans ca, `;a totaliser (sous total, total)`
> ressemble a un appel de la procedure `Totaliser` -- faux positif reellement constate
> dans `cctmdeverse.dhsp` du standard en mettant cette regle au point.

---

## S12 -- ligne physique de plus de 251 caracteres

Une telle ligne **compile sans erreur**, mais l'editeur XWin **refuse d'ouvrir le
fichier** : « Edition du fichier impossible : une ligne depasse 251 caracteres »
(#198). Le source devient donc non modifiable dans l'IDE, ce qui est plus penalisant
qu'une erreur de compilation -- d'ou la severite `error`.

La limite porte sur la ligne **physique**. Le caractere de continuation DIVA -- `\` --
reste legitime : il coupe une ligne **logique** en plusieurs lignes physiques, chacune
devant rester sous la limite. **Mesure (2026-09-25) : il fonctionne aussi dans un `If`**,
qui est pourtant le cas le plus frequent de ligne longue. Le comptage se fait en
**caracteres bruts, tabulation = 1** -- cf. `writing-diva-files`,
[encoding-rules.md](../../writing-diva-files/reference/encoding-rules.md).

**Portee : `.dhsp` et `.dhsf` uniquement**, les deux types qu'atteste #198.

- Les **`.dhpt` / `.dhps` sont exclus sur preuve contraire** : le standard livre contient
  une ligne `filtres="??pp*;??pc*;..."` de **282 caracteres** dans
  `divalto modules communs.dhpt`, fichier qui fonctionne. La limite ne s'applique donc
  pas aux fichiers projet -- c'est mesure, pas suppose.
- Les autres types (`.dhsq`, `.dhsd`, `.dhsi`, `.dhse`) sont **non testes** : aucune
  source reelle mesuree n'y depasse la limite, donc ni preuve ni contre-preuve. Ils
  restent hors portee tant qu'un cas concret ne tranche pas.

> `writing-diva-files` fait respecter la meme limite sur le **chemin d'ecriture**, et en
> exempte aussi les `.dhpt` ; il l'applique en revanche aux autres types, `.dhps` et types
> non testes compris. Ici elle est verifiee a la **lecture**, sur un source deja ecrit --
> les deux sont complementaires, pas redondantes.

---

## S13 -- un champ recopie dans un champ plus court

Une affectation entre deux champs de Natures differentes ne leve **aucune erreur** et
**aucun message** (Manuel de reference, page « = Affectation ») :

- **alphanumerique** : la valeur est cadree a gauche et **tronquee a droite** ;
- **numerique** : au-dela de la partie entiere de la destination, la valeur recue est
  **0** -- pas une valeur tronquee. Mesure : `9999999999` affecte a un `4,0` affiche
  `0000`. La documentation ne decrit que le branchement a une etiquette de depassement
  et les `#` de `SharpOnOverflow` ; elle ne dit pas ce que recoit la destination sans
  eux.

C'est le pire cas pour un diagnostic : un compteur de 14 chiffres recopie dans un champ
de 4 passe tant qu'il vaut moins de 10 000, puis donne 0 -- en production seulement, et
un 0 ressemble a un champ jamais alimente. Le champ de 4 portait le nom du champ
standard, dans le dictionnaire de l'integrateur : le controle du dictionnaire le voit
(regle DICT16 de `managing-diva-dictionaries`, avec le dictionnaire standard en option) ;
**renomme**, il lui echappe, et seule la recopie le montre.

**Ce que S13 compare** : une ligne `<instance>.<champ> = <instance>.<champ>`, dont les
deux enregistrements sont declares dans le fichier (`[Public] Record <dico>.dhsd <table>
[<instance>]`) et dont les dictionnaires sont trouves (repertoire du fichier, puis
`--search-dir`). Le champ doit figurer dans la table ; sa Nature se lit au dictionnaire.
En alphanumerique, la longueur ; en numerique `N,M`, la partie entiere : `N` sans
decimales, `N - M - 1` avec, la virgule occupant une position (page « Natures » des
concepts de dictionnaire : un `10,2` va jusqu'a `9999999,99`, sept chiffres entiers).

**Ce qu'il ne compare pas** :

- les **decimales** : l'arrondi aux decimales de la destination est le comportement
  documente, et le standard s'en sert expres (cf. `coding-diva-advanced`, page
  [syntaxe-de-base.md](../../coding-diva-advanced/reference/syntaxe-de-base.md), « Le cas
  Round ») ;
- une Nature `N,D<m>` : ses decimales sont **variables** (le `m` en designe le type), sa
  partie entiere n'est donc pas connue ;
- une recopie numerique suivie d'une **etiquette de depassement** (`= expression A etiquette`,
  ou `T` / `S` a la place de `A`) : le depassement y est traite ;
- une recopie entre un alphanumerique et un numerique : c'est une conversion, pas une
  largeur a comparer ;
- une recopie de **champ indice** (`inst.champ(i)`) : comptee dans `non_verifie`, pas
  comparee (3 523 lignes dans 524 fichiers du standard) ;
- ce qui ne se resout pas (enregistrement declare dans un inclus ou sur plusieurs
  tables, dictionnaire introuvable, champ absent de sa table) : rendu dans
  `non_verifie`, une entree par fichier avec le compte. Une meme instance declaree sur
  plusieurs tables existe au standard (52 instances dans 31 fichiers) : on ne devine pas
  laquelle vaut a la ligne.

**Severite `warning`** : le standard raccourcit souvent volontairement. Mesure sur les
4 506 `.dhsp` du standard X.13 : **32 constats dans 28 fichiers** -- des zones d'echange
entre modules (600 <- 800), des libelles (40 <- 80), des retours de zoom (256 vers un
code) ; quelques-uns a juger au cas par cas (un code tiers de 20 vers 12 ou 17, un numero
de serie de 30 vers 20) ; 2 sur la partie entiere, a un seuil pratiquement hors d'atteinte
(un volume 15,3 vers 12,3). Aucun du cas decrit plus haut.

---

## S14 -- un module qui se declare lui-meme

Un module M qui inclut un fichier commun dont la liste porte `Module "M.dhop"` se declare
lui-meme : erreur de compilation. La regle le voit depuis le module seul : elle suit ses
`Include`, a toute profondeur (repertoire du fichier, puis `--search-dir`), et cherche une
ligne `Module "<lui>.dhop"`. Un inclus introuvable va dans `non_verifie`.

**Le conseil : retirer l'`Include` du module**, plutot que le module de la liste du commun --
le commun sert souvent a d'autres sources, qu'un retrait casserait.

**Ce qu'elle ne vise pas** : deux modules qui se declarent l'un l'autre. Le standard X.13 en
compte 157 paires, et il compile. Mesure au standard (4 541 `.dhsp`) : 0 constat, 54 inclus
introuvables dans le pack.

---

## S15 -- un calcul ou un litteral passe a un parametre par adresse

Un parametre declare avec `&` (`Procedure Cumuler(&total, ajout)`) est passe par adresse : la
routine travaille sur la variable de l'appelant. On ne peut pas lui passer un calcul
(`Cumuler(a + b, 1)`), ni une constante (page « Quel passage de parametres utiliser ? » :
« Il est impossible de passer une constante par adresse ») (#629, #819). Le remede : porter la
valeur par une variable, et passer la variable.

**Ce que S15 lit** : la signature des routines du fichier, de ses inclus, et les routines
**publiques** des modules qu'il declare (source `<module>.dhsp` trouve -- introuvable, la regle
le dit dans `non_verifie` et ne juge pas ses appels : la situation d'un specifique qui appelle le
standard sans `--search-dir` (#559) ; celles que ce source
tient d'un inclus ne sont pas lues) -- une routine privee d'un module ne s'appelle pas d'ailleurs. Un nom declare deux fois avec des signatures
differentes n'est pas juge. Un argument nomme (`b = valeur`) se rattache a son parametre par
le nom : la page « Appel d'une fonction/procedure » permet de les passer « dans un ordre
quelconque ». Pour les **instructions natives**, la regle connait celles dont le prototype
documente marque le parametre par `&` -- 49 dans le manuel de reference X.13, dont
`SortCompare ( &V1 , &V2 )` (sa page le dit : le passage par adresse « interdit de passer une
concatenation »), `JsonGetValue`, `DictionaryNext`, `WebRequestSend`, `JsonParse`, `XmlRead` ;
au standard, aucun de leurs 507 appels ne passe un calcul ni un litteral a ces positions. La table
compte aussi `XmeListSetOffset` (2e parametre), bien que sa page ne marque pas ce parametre par `&`
(#629). Une instruction
absente de cette table n'est pas jugee : son prototype documente (manuel de reference, ou
diva-mcp s'il est configure) dit quel parametre passe par adresse.

**Ce qu'elle ne signale pas** : le resultat d'une fonction passe par adresse -- il compile
(`Find_GMTINTFAM(Get_GMTINT_IntFam(), context= true)`, 5 fichiers du standard). Un appel ecrit
sur plusieurs lignes n'est pas lu : il est compte dans `non_verifie`. **Non lus non plus**,
sans `non_verifie` : l'appel d'une procedure sans parentheses (`P 1, y`, que le langage
permet), l'appel prefixe par son module (`Module.Routine(...)`), et un argument positionnel
qui suit un argument nomme -- le standard en ecrit (`Controler_Rubrique_Sql(RubDef_Glo,
A2.RbqChamp, dt=Today, TRUE, A1.Entite)`), et la page ne dit pas quel parametre le recoit.

Les arguments se separent par une virgule, **ou par une espace** : le standard ecrit aussi
`Controle_DonneeFin(c3xq.tvacoddeb c3xq.tvacodfin, 1, 7953)`, quatre arguments. Les crochets
d'une concatenation (`[a ' ' b]`) groupent comme des parentheses. Mesure au standard
(4 541 `.dhsp`, 2 438 `.dhsf`) : 0 constat -- 13, dans 9 masques, tant que l'espace n'etait
pas lue comme separateur, et 1 tant qu'elle coupait une concatenation entre crochets ;
193 appels sur plusieurs lignes non lus, dans 131 fichiers.

---

## S16 -- Return dans une procedure ou une fonction sans Gosub

Le manuel ne decrit `Return` que comme la fin d'un sous-programme appele par `Gosub` (page
« Gosub - Return »). On sort d'une procedure par `PReturn`, d'une fonction par `FReturn` :
un `Return` dans une routine qui ne contient aucun `Gosub` est une erreur. Portee : tout le
`.dhsp`, et le bloc `[diva]` d'un masque. Mesure au standard : 2 cas (`cctm000.dhsp`,
`gttmswteliae.dhsp`).

---

## S17 -- une declaration jamais citee (hors jeu par defaut)

Une declaration de portee module (`HFile`, `Record`, variable `1 nom`), hors procedures et
fonctions, dont le nom n'apparait nulle part ailleurs dans le fichier ni dans ses inclus.
Information, **hors jeu par defaut** : `--rules S17` (619 constats dans 414 fichiers du
standard).

**Ce qui n'est pas juge** :

- une declaration `Public`, `Protected`, `Extern` ou `Shared` : une donnee publique sert
  aussi aux masques (page Public), une donnee `Extern` jamais allouee est allouee par le
  module appele (page Extern). Un enregistrement **sans** `Public` n'est pas celui du masque,
  qui n'emploie que les instances publiques : il reste juge ;
- un fichier inclus, qui fournit ses declarations a celui qui l'inclut : inclus par un autre
  source du repertoire (ou de `--search-dir`), ou sans procedure ni fonction (257 des 296
  fichiers inclus du standard n'ont aucune routine, 34 des 4 245 autres) ;
- les membres d'une `Structure ... EndStructure` : ils decrivent un type, pas une donnee
  (123 faux constats au standard tant qu'ils etaient lus) ;
- une variable dont l'initialiseur appelle une fonction (`1 InitModule 1,0 = Init_Module()`) :
  elle existe pour cet appel.

Le nom est cherche en mot entier, sans tenir compte de la casse, chaines comprises
(`DataCompute` nomme des champs en chaine). Un inclus introuvable : `non_verifie`. Un
**`HFile` non cite** ouvre quand meme son fichier au chargement et en controle la version :
le message conseille de verifier avant de le retirer.

---

## S18 -- un mot-cle de l'autre nature dans une routine

Une `Procedure` s'encadre par `Beginp` / `Endp` et se quitte par `PReturn` ; une `Function`
s'encadre par `Beginf` / `Endf` et se quitte par `FReturn` (manuel de reference : pages
« Beginf/Endf Beginp/Endp », « Preturn », « Freturn »). Une seule regle pour tous les
croisements -- meme cause, meme correction :

- une `Function` ouverte par `Beginp` ou fermee par `Endp` ;
- un `FReturn` dans une `Procedure`. La sortie d'une procedure est `PReturn`, pas `Return` (que
  S16 refuse sans `Gosub`) ;
- le sens inverse : `Beginf`/`Endf` dans une `Procedure`, `PReturn` dans une `Function`.

La regle repose sur ces pages du manuel et sur la mesure ci-dessous ; aucun numero d'erreur de
compilation n'est reproduit pour ces croisements, et le message n'en cite aucun.

**Ce que S18 lit** : chaque routine, de sa declaration (`[Public|Private|Protected] Procedure`
ou `Function`) a son premier `End` ; dans le corps, `FReturn` / `PReturn` hors chaines et
commentaires. Le decoupage des autres regles attend la paire de la nature et ne verrait jamais
la paire croisee. Portee : `.dhsp`, et le bloc `[diva]` d'un masque.

**Mesure** sur le standard X.13 (`.dhsp`, `[diva]` des `.dhsf`) : 166 805 routines ouvertes
(95 882 procedures, 70 923 fonctions), 91 269 `FReturn` et 11 376 `PReturn` lus dans un corps,
0 constat.

---

## S19 -- un identifiant au nom d'une instruction du langage

`1 sMsg S` est refuse : `Erreur 94 : SMSG : Mot reserve du langage` ; meme refus pour `Message`.
La casse n'y change rien : le compilateur traduit les minuscules en majuscules (manuel de reference,
page « Alphabet »). La regle
signale une declaration `<niveau> <nom> ...` (variable, parametre, membre de structure) dont le nom
est l'une des **144 instructions du langage dont le refus est mesure** (liste dans le script).

**Le refus est mesure par compilation** (2026-10-20) : les 145 mots natifs de categorie
« TableDesInstructions » du graphe de connaissance X.13, declares chacun `1 <nom> 1` au niveau
module : **144 refuses** (`Erreur 94 : <NOM> : Mot reserve du langage`, une erreur par ligne, sans
cascade), **1 accepte, `affectation`**, qui n'est pas dans la liste. Portee de la mesure : une
variable de niveau module ; un parametre ou un membre de structure n'a pas ete compile -- la regle
les signale aussi, sur la meme forme de declaration. Portee de la regle : `.dhsp`, et le bloc
`[diva]` d'un masque.

**Ce qu'elle ne signale pas, par decision** : un nom de **fonction** native -- seul le refus des
instructions est controle.

**Non vu** : un groupe sans type, `<niveau> <nom>` seul sur sa ligne et suivi de sous-niveaux (la
regle attend quelque chose apres le nom). Mesure : aucune telle ligne dans les `.dhsp` ni dans le
`[diva]` des `.dhsf` du standard X.13.

**Mesure** sur le standard X.13 : 171 525 declarations lues, aucune ne porte un nom
d'instruction ; 0 constat.

---

## S09 -- pourquoi elle reste reportee

`public` sur une procedure surchargee provoque l'erreur 210 (« La fonction/procedure
est une surcharge. Elle ne peut etre PUBLIC »). Un critere **sur** existe sans quitter
le fichier : dans un `.dhsp` portant une directive `OverWrite`, une procedure `X` dont
le corps appelle `Standard.X()` **est** prouvablement une surcharge -- sinon l'appel ne
resoudrait pas.

Mais la mesure ne justifie pas la regle : sur **5241 `.dhsp` reels** (standard X.13 +
un specifique partenaire), ce critere donne **0 constat**. Les 62 fichiers `OverWrite`
du specifique contiennent 141 surcharges prouvees, **aucune** en `public`. La regle
serait juste et sans prise ; le besoin est couvert par la documentation du pattern de
surcharge dans `coding-diva-advanced`.

> **Ne pas generaliser aux masques.** Dans un `.dhsf` de surcharge, le code standard
> vit en `[diva_base]`, ou les `public procedure` ne sont **pas** traitees comme des
> surcharges -- donc pas d'erreur 210, sans aucune transformation. C'est un biais deja
> invalide empiriquement : voir `manipulating-dhsf-screens`,
> `reference/dhsf-overwrite-pattern.md`, section « Biais 1 ».

---

> **S05 retiree (2026-06-16)** : un commentaire de fermeture `EndP`/`EndF` n'est pas une convention DIVA -- regle supprimee (faux positifs sur le code legacy non commente, sans signal utile).

> **S03 retiree (2026-10-21)** : la documentation Divalto (page « Déclaration des variables locales »)
> dit : « Les variables locales peuvent être déclarées avant ou après beginp/beginf. » La regle classait
> cette forme en **erreur** -- 1 284 constats sur le standard X.13, qui compile ; 7 une fois la casse
> ignoree (#677). Regle supprimee, sans regle inverse. Ce que la page ajoute reste vrai : une
> constante, une initialisation par une expression complexe ou un `define` ne s'ecrivent qu'apres
> `beginp` / `beginf`.
