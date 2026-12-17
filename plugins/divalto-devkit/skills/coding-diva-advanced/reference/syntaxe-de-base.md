# Syntaxe DIVA de base -- les faux amis et leur equivalent reel

> **Pourquoi cette page.** DIVA *ressemble* a BASIC, et le reflexe -- humain comme machine
> -- est de combler les manques avec l'analogie la plus proche. **DIVA diverge precisement
> a ces endroits**, de trois facons differentes : le mot n'existe pas (`EndFor`), il existe
> sous une autre **orthographe** (`Elsif`, pas `ElseIf`), ou il existe avec une autre
> **nature** (`Round`) voire un autre **sens** (`Continue`, `Break`). Le troisieme cas est
> le plus couteux : il compile.
>
> **Ne jamais conclure a l'inexistence sur une seule orthographe.** Cette page a d'abord
> affirme que `ElseIf` « n'existe pas » et conseille de contourner : la construction existe,
> elle s'ecrit `Elsif`. Les orthographes reellement testees sont consignees au releve.
>
> Chaque affirmation d'existence ou d'inexistence est **verifiee contre le graphe de
> connaissance** et consignee dans [keywords-verifies.json](keywords-verifies.json), avec
> son niveau de preuve. Rien ici n'est ecrit de memoire -- c'est la seule protection contre
> l'erreur que cette page corrige (voir « Le cas Round » ci-dessous).

## Contenu

- Les 4 boucles, leur terminateur, leur sortie et leur « continue »
- Faux amis : les **trois especes** (orthographe, nature, sens)
- Conditions : `If` / `Elsif` / `Else` / `Endif`
- Operateurs de test : le type est celui de l'operande de **gauche** ; une comparaison s'affecte (`0` ou `1`)
- `Switch` : la famille ou vivent `Continue` et `Break`
- **PIEGE** : `SwitchString` et `Switch2` refusent une valeur de `Case` repetee
- **PIEGE** : on ne sort pas d'un `Switch` par un `Exit*` ni par un `Goto`
- **« Mot inconnu » ne veut presque jamais dire « absent de cette version »**
- Le cas `Round` -- pourquoi « ca n'existe pas » etait faux
- **Le booleen DIVA a trois etats** -- `NON = 1`, pas `0` (convention `Oui` / `Non`, le cas
  general : la convention depend du champ)
- Concatener : l'operateur est `&`
- `&&` : concatener sans les blancs de fin
- Un type L se convertit **avant** d'entrer dans une chaine : `ToString`
- **Drapeaux de `MessageBox`** : on les additionne avec `+`, jamais `|`
- **Champ TABLEAU** : indice obligatoire, entre parentheses
- **`(i)`, `()`, `(*)`** : une case, le tableau en argument, tout le tableau en une zone
- `FReturn` / `PReturn` : deux instructions asymetriques
- Corps de fonction et de procedure, declaration des parametres
- **Passage par adresse** : un `&` dans la signature, jamais une constante a l'appel
- **Un enregistrement ne se declare PAS comme une variable** : `Record`, sans niveau
- **`Private` ne veut pas dire « prive »** -- reserve aux modules de surcharge
- Prototypes : `Proto` ... `EndProto`
- Un identifiant ne porte pas le nom d'une **instruction** (Erreur 94)
- `Nature=A` : reservee aux parametres formels

---

## Les 4 boucles, leur terminateur, leur sortie et leur « continue »

DIVA a **quatre** structures d'iteration, et chacune a **son propre** jeu d'instructions.
Il n'y a **pas** de sortie ni de relance universelle. Et attention : `Break` et
`Continue` existent bien en DIVA, mais ils appartiennent a `Switch` -- ils ne pilotent
**pas** les boucles.

| Boucle | Terminateur | Sortie anticipee | « continue » |
|--------|-------------|------------------|--------------|
| `For <cpt> = <deb> To <fin> [Step <pas>]` | `Next` | `ExitFor` | `RedoFor` |
| `Loop <expression>` | `Endloop` | `ExitLoop` | `RedoLoop` |
| `Do [While <expr>]` (2 formes, voir ci-dessous) | `Wend` | `ExitDo` | `RedoDo` |
| `Repeat` | `Until <expr>` | `ExitRepeat` | `RedoRepeat` |

**Le tableau est regulier : 4 boucles x (sortie + continue).** Utiliser `ExitFor` dans un
`Loop`, ou `ExitLoop` dans un `For`, ne compile pas.

### Deux semantiques differentes derriere « continue »

- **`RedoFor`** branche au debut du `For` **et fait passer le compteur a la valeur
  suivante** -- c'est le vrai equivalent d'un `continue`.
- **`RedoLoop`** (et ses cousins) branche au debut de la boucle : il n'y a pas de compteur,
  la condition est simplement reevaluee. Une variable d'avancement modifiee dans le corps
  reste sous votre responsabilite -- sinon, boucle infinie.

### La seule boucle a test median : `Do` forme 2

`Do` a **deux** formes, et la seconde n'a d'equivalent dans aucune des trois autres
boucles :

```
Do While <expr>          ; forme 1 -- test en entree,
    <instructions>       ;   strictement equivalente a Loop / Endloop
Wend

Do                       ; forme 2 -- test AU MILIEU
    <instructions A>     ;   A s'execute toujours
While <expr>
    <instructions B>     ;   B ne s'execute que si <expr> est vraie
Wend
```

La forme 2 est l'outil naturel de la **lecture sequentielle** : lire, tester le code
retour, traiter. Sans elle, il faut dupliquer la lecture avant la boucle et en fin de
corps. `Loop` teste en entree, `Repeat` teste en sortie ; seul `Do` teste au milieu.

### Pieges du `For`

- `Next` **n'est PAS suivi du nom du compteur** (contrairement a VB).
- Autant de `Next` que de `For` imbriques.
- Un **pas negatif doit etre une constante**. Avec une variable negative, le test de fin de
  boucle genere par le compilateur est faux -- et rien ne le signale.
- Le compteur peut etre lu **et modifie** dans le corps de la boucle.

---

## Faux amis : trois especes, a ne pas confondre

Un « faux ami » n'est pas toujours un mot absent. Il y en a **trois especes**, et les
confondre produit de mauvais conseils :

1. **L'orthographe** -- la construction existe, sous un autre nom. Le pire cas : on croit
   devoir contourner alors qu'il suffit de corriger deux lettres.
2. **Le mot present, la nature differente** -- il existe, mais ce n'est pas ce qu'on croit
   (fonction vs instruction).
3. **Le mot present, le SENS different** -- le plus dangereux : il compile, et fait autre
   chose que ce qu'on attend.

| Ecrit par reflexe | Origine | Espece | Realite DIVA |
|---|---|---|---|
| `ElseIf` | VB | orthographe | **`Elsif` existe** (un seul « e »). Ne PAS imbriquer un `If` dans le `Else` : il suffit d'ecrire `Elsif`. |
| `EndFor` | Pascal / VBScript | absent | Le terminateur du `For` est `Next`. |
| `Str$(x)` | BASIC | orthographe | `Str$` **n'existe pas** : le suffixe `$` n'appartient pas au nom, la fonction est **`Str(x)`**, 1 parametre. Sur un numerique declare (taille, decimales), `Str` n'effectue **aucun traitement** : pour une valeur cadree au plus pres, c'est `ToString` (voir « Un type L se convertit AVANT d'entrer dans une chaine »). |
| `Round(x)` | style fonction | **nature** | `Round` existe, mais comme **instruction de mode** sans parametre. Voir la section dediee. |
| `continue` (sens C) | C, Python | **SENS** | `Continue` **existe**, dans la famille `Switch` : il enchaine sur le `Case` **suivant**. Pour relancer une boucle, c'est `RedoFor` / `RedoLoop` / `RedoDo` / `RedoRepeat`. |
| `break` (sens C) | C, Python | **SENS** | `Break` **existe**, et sort du **`Switch`** -- pas d'une boucle. Pour sortir d'une boucle : `ExitFor` / `ExitLoop` / `ExitDo` / `ExitRepeat`. |
| `Exit` seul | C, VB | absent | Il n'y a pas de sortie universelle : `ExitFor`, `ExitLoop`, `ExitDo`, `ExitRepeat`. |
| `Redo` seul | -- | absent | Symetrique : `RedoFor`, `RedoLoop`, `RedoDo`, `RedoRepeat`. |
| `SplitCount` / `SplitItem` | autre ecosysteme | absent | DIVA decoupe une chaine en **un seul appel**, `SplitList`. Ce n'est pas un renommage : le modele differe (une liste construite, avec separateurs par paire, separateurs non rendus et gestion des quotes). Signature au graphe. |
| `Pos(...)` | BASIC / VB | orthographe | La recherche de position s'ecrit **`String`**. |
| `Len(...)` | BASIC / VB | orthographe | La longueur s'ecrit **`Length`**. |
| `String(n, c)` pour **fabriquer** | BASIC / VB | **SENS** | `String` existe et **cherche** : il rend une **position**. Il ne fabrique pas une chaine repetee. Et il n'a rien a voir avec **`Str`**, qui convertit un numerique en alphanumerique. |
| `Loop while <cond>` | autres langages | absent | `Loop` se termine par `EndLoop`. Le test **au milieu**, c'est `Do ... While ... Wend` -- la forme 2 du `Do`. |

### « Mot inconnu » ne veut presque jamais dire « absent de cette version »

C'est le reflexe qui coute le plus cher **apres** le faux ami lui-meme : le compilateur
refuse un nom, on travaille sur un pack ancien, et on en conclut que la fonction « n'existe
pas encore dans cette version ». On ecrit alors un contournement -- qui marche -- et on
retient une regle **fausse**.

**Exemple.** « Mot inconnu » sur `SplitCount`, `SplitItem`, `Pos`, `Len` et `Loop while`,
sur un pack ancien, n'est pas un ecart entre versions d'ERP : les **cinq** sont des faux amis.
Aucune n'a jamais existe sous ce nom, dans aucune version. Un **tableau des fonctions chaine
par version** encoderait une **cause fausse** -- un lecteur sur un pack recent croirait
pouvoir ecrire `Pos`.

**Ce qui varie et ce qui ne varie pas.** Le **standard livre** (les modules, leurs fonctions
publiques, les dictionnaires) depend evidemment de la version de l'ERP. Les **mots-cles et
fonctions natives du langage**, non : ils appartiennent au langage, pas au pack. Une
disponibilite qui dependrait reellement de la version releverait du **compilateur/runtime**
livre avec le pack -- pas du numero de version de l'ERP.

**Le reflexe correct**, dans cet ordre :

1. **Chercher le vrai nom** avant tout : le graphe de connaissance repond en une requete, et
   les inexistences deja etablies sont dans [keywords-verifies.json](keywords-verifies.json),
   chacune avec l'equivalent reel a ecrire a la place.
2. **Essayer les orthographes plausibles** -- c'est la lecon de `Elsif` : conclure a
   l'inexistence sur une seule graphie est la faute la plus facile a commettre ici.
3. **Ne conclure a un ecart de version qu'en dernier**, et alors nommer ce qui varie
   (le compilateur), pas ce qu'on suppose (le numero d'ERP).

> `String` + `Mid` + `Length` + une boucle `Repeat ... Until` n'est pas un pis-aller de
> vieille version -- **c'est la facon DIVA de faire**, avec `SplitList` quand un vrai
> decoupage est voulu.
>
> **Verifie au graphe le 2026-08-31**, avec deux precisions : la **longueur de `Mid` est
> OPTIONNELLE** -- `Mid(variable, position [, longueur])`,
> retour alphanumerique -- et `Mid` **peut se trouver a gauche d'une affectation**, il sert
> donc aussi a ecrire dans une sous-chaine, pas seulement a en extraire une. La famille
> compte six variantes typees : `Nmid` (numerique), `Bmid` (binaire), `Xmid` (16 bits),
> `Lmid` (32 bits), `Zmid` (= `Mid` avec les espaces remplaces par des zeros, utilise par les
> dates et heures) et `Znmid`.

---

> **`Continue` et `Break` sont les deux pieges les plus couteux de cette page** : ils
> compilent. Un `Break` ecrit dans une boucle pour en sortir, ou un `Continue` ecrit pour
> passer a l'iteration suivante, ne donnera pas une erreur -- il donnera un autre
> comportement.

---

## Conditions : `If` / `Elsif` / `Else` / `Endif`

```
If (expression1)
    <instructions1>
Elsif (expression2)          ; facultatif, chainable
    <instructions2>
Else                         ; facultatif
    <instructions3>
Endif                        ; OBLIGATOIRE
```

- **`Endif` est obligatoire**, et il en faut **autant que de `If` imbriques**.
- `Elsif` s'ecrit avec **un seul « e »**. `ElseIf` (VB) ne compile pas.
- Ne pas confondre avec les **pseudo-instructions** `/If` `/Else` `/Endif`, qui font de la
  **compilation conditionnelle** (couplees a `/Value`) : ce n'est pas la meme chose.
- Pour un test simple, la fonction **`Condition(expression, valeur_si_vrai, valeur_si_faux)`**
  remplace quatre lignes. Les deux valeurs doivent etre de **meme type**.

### Operateurs de test : le type vient de GAUCHE, et une comparaison s'affecte

La page Divalto « Operateurs de test » (manuel de reference Diva) porte deux regles que le
reflexe d'autres langages contredit.

**Le type de la comparaison est celui de l'operande de GAUCHE.** « Il y a possibilité de
mélanger les types, le type de la comparaison est déterminé par le type de la variable de
gauche. » Rien ne le signale, ni a la compilation, ni a l'execution. Un champ
**alphanumerique** compare au nombre `0` donne donc une comparaison **alphanumerique**, qui ne
teste pas « le champ est vide ». Essai : une variable alphanumerique `1 tmp 20` laissee vide,
`If tmp <> 0` est **vrai**. Un contenu qui *ressemble* a un nombre (`273`, alimente par
`val(...) + 1`) ne dit rien de la Nature declaree : la lire au dictionnaire avant d'ecrire le
test (#555).

```
; FAUX si NumeroUnique est alphanumerique (Nature=30) : vrai sur un champ vide
If MonRecord.NumeroUnique <> 0
Endif

; JUSTE -- un alphanumerique vide contient des espaces
If MonRecord.NumeroUnique <> ' '
Endif
```

L'inverse est documente sur la meme page : un numerique declare par longueur et decimales,
mis a espace, vaut zero, et `If v = " "` comme `If v = 0` sont vrais.

**Une comparaison rend `0` ou `1`, et elle s'affecte.** Meme page : « Tous les opérateurs de
test rendent comme résultat une valeur de type L contenant 0 pour faux et 1 pour vrai » ; son
exemple affecte le resultat et calcule avec (`i = (j < 0)+1`). Un `If` teste une expression
vraie, c'est-a-dire differente de 0. Le reflexe « une comparaison se teste, elle ne s'affecte
pas » est donc faux (#934) :

```
1   Masquer     1,0

Masquer = (Param.Flag = Oui)          ; JUSTE : 1 si le drapeau (numerique) est a Oui, 0 sinon
If Masquer                            ; teste « different de 0 »
    ; ...
Endif
```

La parenthese suit directement le `=` d'affectation : le second `=` est donc un test. Le
standard livre ecrit cette forme -- **52** affectations d'une comparaison parenthesee dans
**27** sources, dont **44** avec `=`. L'ecriture `Condition(<test>, True, False)` est
equivalente et plus repandue (**1 514** lignes) ; la boucle `If` / `Else` aussi.

**Le piege est ailleurs : ce `1` est le NON d'un drapeau.** Un drapeau Oui / Non vaut `1`
pour non et `2` pour oui dans le cas general (voir « Le booleen DIVA a TROIS etats » plus bas,
et « Quelle convention pour ce drapeau ? » : elle depend du champ). Affecter une
comparaison a un drapeau Oui / Non inverse le sens sans aucune erreur : vrai ecrit 1, c'est-a-dire Non ;
faux ecrit 0, c'est-a-dire « non renseigne ».

```
; FAUX -- vrai ecrit 1 (Non), faux ecrit 0 (non renseigne)
MonRecord.MonFlag = (vA = vB)

; JUSTE pour un drapeau Oui / Non (constantes a declarer, voir plus bas)
MonRecord.MonFlag = Condition(vA = vB, Oui, Non)
```

Et dans l'autre sens : un drapeau Oui / Non se teste contre la constante
(`If MonRecord.MonFlag = Oui`), jamais par `If MonRecord.MonFlag` seul -- un drapeau a Non vaut 1,
donc « vrai ». Un champ qui suit une autre convention se teste contre les valeurs de la
sienne (True / False, ou les constantes que declare le code qui le garnit).

---

## `Switch` : la famille ou vivent `Continue` et `Break`

```
Switch <selecteur>
Case <expression1>
    <instructions>
    [ RedoSwitch ]           ; rebranche sur Switch, selecteur REEVALUE
    [ Continue ]             ; enchaine sur le Case SUIVANT
    [ Break ]                ; sort du Switch
Case <expression2>
    <instructions>
[ Default                    ; facultatif
    <instructions> ]
Endswitch                    ; OBLIGATOIRE
```

`Case` accepte une **constante**, une **variable**, ou une **expression de test** (si elle
contient un operateur de test, elle est evaluee telle quelle, sans tenir compte du
selecteur).

**Deux variantes** : `Switch2` n'accepte que des **constantes** en selection, et son
branchement est a temps constant quel que soit le nombre de cas -- c'est la forme rapide.
`SwitchString` traite un selecteur **alpha**, et n'accepte lui aussi que des
**constantes** (alpha ou string) apres `Case`.

### PIEGE -- `SwitchString` et `Switch2` refusent une valeur de `Case` repetee

Un `Switch` classique compile avec deux `Case` portant **la meme valeur** : le doublon,
souvent un copier-coller, peut vivre des annees sans que rien ne le signale. `SwitchString`
et `Switch2`, eux, le refusent a la compilation (#876). Le message de `Switch2`, mesure par
compilation (deux `case 1` dans un `Switch2`) :

```
Erreur 57 : Valeur déjà définie dans le Switch2 en ligne N
```

Le piege se declenche au **passage** d'un `Switch` a un `SwitchString` ou a un `Switch2`
(pour la vitesse, ou pour faire taire un avertissement) : le doublon etait la avant, la
conversion le revele. **Avant de convertir, chercher les valeurs repetees du bloc**, et
n'en garder qu'une : la documentation ne dit pas lequel des deux `Case` un `Switch`
execute, donc relire les deux corps avant de choisir -- ce n'est pas une operation
mecanique.

Mesure sur le standard X.13 : **9 blocs `Switch` sur 3 584** portent une valeur de `Case`
repetee ; **aucun** des 4 597 `Switch2` ni des 4 628 `SwitchString`.

### PIEGE -- on ne sort pas d'un `Switch` par un `Exit*` ni par un `Goto`

La documentation avertit : « **la valeur du selecteur est empilee. Il ne faut jamais sortir
de la structure par un GOTO ni par un EXIT.** » Le mot « EXIT » y designe bien la **famille
`Exit*`** : `ExitFor`, `ExitLoop`, `ExitDo`, `ExitRepeat`.

**C'est le piege le plus facile a ecrire de cette page**, parce que le motif est le plus
naturel qui soit : boucler, tester, sortir des qu'on a trouve.

```
; A NE PAS FAIRE -- ExitFor traverse le Switch et laisse le selecteur sur la pile
For i = 1 To n
    Switch <selecteur>
    Case <cas trouve>
        ExitFor                  ; <-- INTERDIT
    Endswitch
Next
```

La sortie de boucle doit se faire **apres `Endswitch`**. On quitte le `Switch` par `Break`,
et on teste ensuite :

```
For i = 1 To n
    Switch <selecteur>
    Case <cas trouve>
        vIndex = i
        Break                    ; sort du Switch, PAS de la boucle
    Endswitch
    If (vIndex <> 0)
        ExitFor                  ; la sortie de boucle se fait ICI, hors du Switch
    Endif
Next
```

Meme regle pour `Goto` -- qui, par ailleurs, ne peut de toute facon pas sortir d'une
fonction ou d'une procedure : ses etiquettes y sont **locales**.

---

## Le cas `Round` -- pourquoi « ca n'existe pas » etait faux

Une remarque a circule : `Round()` etait propose dans du code genere « alors qu'il n'existe
pas en Diva procedural ». **La moitie de l'affirmation etait fausse**, et l'ecrire telle
quelle aurait fait rejeter du code correct.

`Round` **existe** -- comme **instruction de mode, sans parametre** :

> A partir de l'execution d'une instruction `Round`, les affectations se font avec arrondi.
> C'est le mode par defaut au lancement du programme. `Truncate` permet de passer en
> troncature.

Ce qui n'existe pas, c'est la **fonction** `Round(x)` qui rendrait une valeur arrondie.

### Comment arrondir, alors

Par l'**indicateur porte par l'affectation**, ecrit **apres l'expression** :

```
variable = expression A       ; A = arrondi (defaut)
variable = expression T       ; T = tronque
variable = expression S       ; S = arrondi a la valeur superieure
```

Ces indicateurs sont **prioritaires** sur le mode global defini par `Round` / `Truncate`.

> **De quel cote s'ecrit l'indicateur.** La documentation empile `[ A ]`, `[ T ]` et `[ S ]`
> autour de l'affectation sans dire de quel cote ils s'ecrivent. Le standard X.13 tranche :
> **173 lignes** les placent apres l'expression (sur le modele `x = y / 97 T`, ou `x = y T e`
> avec une etiquette), **aucune** devant la variable (mesure du 2026-10-02, `S` n'y est jamais
> employe).

**L'arrondi se fait aux decimales de la variable qui recoit.** C'est la Nature de la variable
receptrice qui fixe le nombre de decimales : `9,75` affecte a une variable `10,1` donne `9,8`
(arrondi, le defaut) ou `9,7` (avec `T`). Une variable declaree avec trop peu de decimales
arrondit donc des l'affectation, sans message -- un montant a deux decimales range dans un
`10,1` a perdu sa deuxieme decimale avant tout calcul. Le standard s'en sert volontairement :
sa fonction Round2 recoit sa valeur dans un parametre declare `10,2`, et son corps se reduit a
`freturn(valeur)` (source gttmdashboard001.dhsp).

> **Recommandation : preferer l'indicateur au mode global.** `Round` et `Truncate` fixent un
> mode « **a partir de l'execution** de l'instruction ». **Jusqu'ou ce mode porte n'est pas
> documente** -- survit-il au retour d'une procedure appelee, d'un module ? Nous ne le savons
> pas, et la question a ete posee sans reponse (cf. `non_verifie` dans
> [keywords-verifies.json](keywords-verifies.json)).
>
> Consequence pratique : **utiliser l'indicateur porte par l'affectation**, dont la portee
> est locale et certaine. Un `Truncate` pose dans une procedure partagee pourrait changer
> silencieusement l'arrondi de tout ce qui s'execute ensuite -- des montants *presque* justes,
> et un defaut introuvable.

### L'affectation numerique porte aussi un traitement du debordement

La forme complete de l'affectation numerique ne s'arrete pas a l'indicateur :

```
variable_receptrice = expression [ A | T | S [ <etiquette_ovf> ] ]
```

- `<etiquette_ovf>` provoque un **branchement** en cas de **depassement de capacite**.
- **Contrainte** : si l'etiquette de debordement est fournie, elle doit **obligatoirement
  etre precedee de l'indicateur d'arrondi**. On ne peut donc pas ecrire l'etiquette seule.
- `SharpOnOverflow` demande, lui, que la variable receptrice soit **garnie de `#`** en cas
  de debordement.
- **Sans l'un ni l'autre, la variable recoit 0** -- pas une valeur tronquee. Mesure :
  `9999999999` affecte a une variable `4,0` affiche `0000` : la valeur 0. La documentation ne le dit pas,
  et rien ne le signale a l'execution : un compteur recopie dans un champ trop court passe
  tant qu'il est petit, puis donne 0. La regle S13 du skill linting-diva-code signale la
  recopie d'un champ de dictionnaire dans un champ plus court.

### Mettre en forme un nombre : `Format`

Pour produire le texte d'un nombre -- un export CSV, une ligne de fichier, un libelle --
`Format("<format>", valeur)` rend une chaine mise en forme. Le format, entre `<` et `>`, se
compose de codes (manuel des masques d'imprimante, page « Format des donnees numeriques ») :

| Code | Action |
|------|--------|
| `9` | Chiffre ou signe ; les 0 non significatifs sont **conserves** |
| `0` | Chiffre ou signe ; les 0 non significatifs sont remplaces par des **espaces** |
| `*` | Chiffre ou signe ; les 0 non significatifs sont remplaces par des `*` |
| `+` | Signe si negatif, ou chiffre, ou espace |
| `-` | Signe, ou chiffre, ou espace |
| `V` / `v` | **Virgule** decimale / **point** decimal |
| autre | Reproduit tel quel (une espace sert de separateur de milliers) |

Au standard : `Format("<000 009V99>", TotalAxe)` (milliers separes, deux decimales, virgule),
et `NoSpaces(Format("<000 009V99>", x))` quand le texte ne doit pas porter d'espaces --
`NoSpaces` retire ceux que laissent les `0` et le separateur de milliers. Le nombre de
decimales ecrites est celui du format, pas celui de la variable : c'est le bon outil pour un
export a decimales fixes.

> **Piege du transfert alphanumerique**, dans la meme page de documentation : mettre a
> espace une donnee **structuree** qui ne contient ni type `X` ni binaire met a espace les
> zones alphanumeriques **et a zero les numeriques**. Les variables numeriques contiennent
> alors des espaces, mais **leur valeur est nulle** -- deux representations pour la meme
> chose, et c'est la valeur qui compte.

> **La lecon depasse `Round`.** Une affirmation d'inexistence est une affirmation comme une
> autre : elle se verifie. C'est pour cela que cette page s'appuie sur un releve date plutot
> que sur la memoire.

---

## Le booleen DIVA a TROIS etats -- et `NON` ne vaut pas `0`

Cette section decrit la convention `Oui` / `Non`, le cas general ; un champ peut en suivre une
autre (voir « Quelle convention pour ce drapeau ? » plus bas).

C'est un piege de **donnee**, pas de syntaxe : il ne produit aucune erreur de compilation, et
le code se trompe silencieusement d'un etat.

| Etat | Champ numerique | Champ alphanumerique |
|---|---|---|
| **non renseigne** | `0` | espace |
| **NON** | **`1`** | `1` |
| **OUI** | **`2`** | `2` |

**Le reflexe faux** est d'ecrire un test a zero pour dire « non » :

```
; FAUX -- teste « non renseigne », pas « non »
If MonRecord.MonFlag = 0
    ; ... on croit traiter les « non », on traite les champs jamais garnis
Endif

; JUSTE
If MonRecord.MonFlag = Non
    ; ...
Endif
```

Cet exemple vaut pour un drapeau **numerique** qui suit la convention `Oui` / `Non`. Le
standard declare `Oui` et `Non` comme des constantes numeriques (Const Non = 1, Const Oui = 2).
Sur un drapeau **alphanumerique**, la comparaison est alphanumerique -- le type est celui de
l'operande de gauche, voir « Operateurs de test » -- et ce que devient `Non` converti en
alphanumerique n'est pas verifie : comparez-le a une constante alphanumerique de sa convention
(voir « Quelle convention pour ce drapeau ? » plus bas).

**Ecrire les constantes nommees `Oui` / `Non`, pas les litteraux `2` / `1`.** C'est ce que fait
le standard -- voir `Initialiser_CaseACocher(<champ>, Non)` dans
[module-table.md](module-table.md). Un litteral est juste aujourd'hui et fragile pour rien.

> **Mesure (2026-08-30, base X.13).** Sur les **905** colonnes de drapeau numeriques :
> **40** portent `0`, `1` **et** `2` **dans la meme colonne** -- ce sont donc trois etats
> distincts, et `0` ne peut pas etre `NON`. Le motif dominant du drapeau correctement garni
> est **`{1, 2}`** : **143** colonnes. Sur les **29** drapeaux alphanumeriques d'un caractere,
> les valeurs sont `1`, `2` et l'espace -- **`0` n'apparait jamais**, l'espace y tenant le
> role du zero.
>
> **Ce que la mesure ne dit pas** : elle porte sur des **donnees stockees**, pas sur la
> declaration des constantes. La correspondance est deduite, coherente sur deux typages
> independants.
>
> **CONFIRME AU GRAPHE le 2026-08-31.** `Non` est declaree dans **71** programmes du
> standard, toujours a **`1`** ; `Oui` dans **81**, toujours a **`2`**. Aucune variation :
> pas un seul programme ne leur donne une autre valeur. La mesure en base et la declaration
> concordent.

### Piege : `Oui` / `Non` ne sont PAS des constantes du langage

Le graphe est net sur leur nature : ce sont des **constantes declarees au niveau de chaque
programme**, pas des mots-cles du langage. Elles sont presentes dans 71 et 81 programmes du
standard **parce que chacun les declare** (ou inclut ce qui les declare) -- et non parce que
le langage les fournirait.

**Consequence pour du specifique** : ecrire `Oui` ou `Non` dans votre propre module donne
**« Mot inconnu »** tant que ce module ne les declare pas. Ce n'est pas un ecart de version,
c'est une declaration manquante -- exactement le meme piege que la section precedente, avec
un nom qui a l'air standard parce qu'il l'est **ailleurs**.

Deux sorties, et la premiere est preferable : declarer les deux constantes dans votre module
(ou son include commun), ou -- a defaut -- ecrire les litteraux `2` / `1` en assumant la
fragilite.

> **Ne pas ecrire `NON = 0` ni « etat intermediaire = 1 ».**
> **Les deux sont faux** : `1` **est** le non, et le troisieme etat est le zero (ou
> l'espace), c'est-a-dire l'absence de saisie.

### Quelle convention pour ce drapeau ? Il n'y a pas de regle unique

`1` pour non et `2` pour oui est le **cas general**, pas une regle du langage : la convention
appartient au champ. Elle se lit au dictionnaire, dans le multichoix eventuel du champ (lignes
Choix= et NomChoix=) -- le standard commente lui-meme `Const Non = 1 ; 'Non' dans un multichoix`
(gttcdav000.dhsp, et 17 autres sources, sur la ligne Non ou Oui) -- et dans les constantes du code qui le garnit. Le
standard X.13 en montre plusieurs (releve des sources livrees, 2026-10-21) :

| Convention | Exemple du standard |
|---|---|
| `2` / `1`, sous un autre nom que `Oui` / `Non` | `Const C_OUI = 2` / `Const C_NON = 1` (cotcdcont000.dhsp, sptc000.dhsp...) ; le masque a5eenotejoint.dhsf declare `define C_OUI = 2`, puis ecrit `DOXZ.EstEnrFlg = C_OUI` |
| constantes alphanumeriques | `Const C_Cloture_Oui = "Oui"` / `Const C_Cloture_Non = "Non"` (ggttrf220.dhsp, qui garnit ainsi `GgTnt220.ClotOF`) |
| True / False | `If Zoom.FlagComboZoom = FALSE`, `If G7.Pong = TRUE` (gttz000_sql.dhsp) |

True et False compilent dans le standard sans y etre declares ; leur nature et leur valeur ne
sont pas verifiees (la documentation ne les decrit pas comme mots-cles).

Un nom en `_OUI` / `_NON` ne dit pas non plus la valeur : `C_CONFORME_OUI = 1`,
`C_CONFORME_NON = 2`, `C_CONFORME_DEROG = 3` (cotcdcont000.dhsp) sont les etats d'une liste,
pas un drapeau a deux valeurs.

**Avant d'ecrire ou de tester un drapeau**, lisez au dictionnaire la Nature du champ et son
multichoix eventuel (le skill reading-multichoix en lit les valeurs), puis cherchez la
constante qu'emploie le code qui le garnit (programme, module ou masque), et employez la meme.
Le tableau des trois etats, plus haut, vaut pour la convention `Oui` / `Non`.

---

## Concatener : l'operateur est `&`

Pas `+`, ni des crochets separes par des virgules.

```
; FAUX -- reflexes venus d'ailleurs
resultat = 'texte' + variable
resultat = ['texte', variable]          ; virgule : les crochets separent par des espaces

; JUSTE
resultat = 'texte' & variable & 'texte'
```

Le standard l'ecrit ainsi partout -- par exemple `Version_ERP_UX & ' ' & Indice_ERP_UX` dans
la procedure d'entree d'un module de domaine.

Les crochets ne sont pas fautifs en eux-memes : la documentation en fait un **operateur de
concatenation** (page « [] » : « Les crochets sont un opérateur spécial permettant de
concaténer une liste de données »), qui s'ecrit `[ v1 v2 ... vn ]`, les valeurs separees par
des **espaces**. Le standard compose ainsi la cle d'un enregistrement (fonctions Get_<Table>_Key
des objets metier : `[InvDet.Dos InvDet.InvNo ...]`). C'est la forme a virgule, celle de l'exemple
FAUX ci-dessus, qui n'est pas celle de la documentation.

### `&&` : concatener sans les blancs de fin

La documentation donne **deux** operateurs de concatenation (page « Operateurs de
concatenation ») : `&` concatene les deux variables « sans tenir compte de leur contenu », et
`&&` « concatène la partie gauche du premier opérande avec le second opérande » -- « a && j est
équivalent à left(a) & j ». La page « Operateurs : resume » appelle `&&` la « Concaténation
sans espaces ».

Pourquoi il compte : un champ alphanumerique a la longueur de sa declaration. Concatene par
`&`, il arrive avec ses blancs de fin, et ce qui le suit commence apres toute la longueur du
champ ; par `&&`, ce qui le suit vient juste apres son contenu. `&&` agit sur l'operande qui le
precede. Le standard compose ainsi un libelle d'impression :

```
; ppiiecr001.dhsi (standard X.13), procedure Bloc_2_Av
PPLIB.Lib(1) = PPLIGECR.Individu && "-" & tostring(PPLIGECR.Cordre) & " " & PINDIVIDU.NomUsage && " " & PINDIVIDU.Prenom
```

Le nom d'usage est suivi de `&&` : le blanc et le prenom viennent juste apres son contenu, pas
apres la longueur du champ.

### Un type L se convertit AVANT d'entrer dans une chaine : `ToString`

`&` concatene les donnees **telles qu'elles sont en memoire** (page « Operateurs de
concatenation » : « sans tenir compte de leur contenu »). Pour un numerique declare avec sa
taille (`1 N 10,0`), ce sont des chiffres : il se concatene tel quel. Pour les types
**binaires** -- type B (1 octet), type X (2 octets), type L (4 octets) -- ce sont des
**octets**, pas des chiffres. Une fonction declaree **Long** rend un type L : c'est le cas de
ListCount, et du ticket de liste que rend ListCreate.

```
; FAUX -- compile ; la trace sort vide ou illisible
Trace = 'n=' & NoSpaces(ListCount(IdListe))

; JUSTE -- conversion en decimal, cadree au plus pres
Trace = 'n=' & ToString(ListCount(IdListe))
```

`NoSpaces` **ne convertit rien** : il retire les espaces d'une chaine. Un compte de 3 sort
alors comme un caractere de controle -- une trace **vide** pour une liste **pleine** -- et un
identifiant sort comme une lettre. La documentation de `ToString` et de `Str` le dit : pour
un type B, X ou L, ou un calcul, la fonction convertit la valeur en decimal. `ToString`
cadre aussi un numerique declare ; `Str` le laisse tel quel (« aucun traitement n'est
effectué sur la donnée ») (#556).

C'est la pratique du standard : sur les variables declarees de type L et concatenees dans le
meme fichier, **141** passent par `ToString` ou `Str`, **aucune** par `NoSpaces`.

La meme regle vaut pour une cle d'echange Ping / Pong composee d'un nom et d'un numero : voir
[tunnels.md](tunnels.md), section « Cle composee d'un nom et d'un numero ».

> **Une trace vide ne prouve pas une valeur nulle.** Avant de conclure qu'une liste est
> vide sur la foi d'un compte journalise, verifier que le compte a ete converti -- ou
> placer la sonde dans la boucle de lecture.

---

## Drapeaux de `MessageBox` : on les additionne avec `+`, jamais `|`

`|` n'est pas un OU en DIVA : c'est le **separateur d'instructions** -- la page « Presentation
du source » fait separer par `|` plusieurs instructions ecrites sur une meme ligne. Ecrit
entre deux drapeaux, il coupe l'appel en deux instructions (#569).

```
; FAUX -- `|` separe deux instructions
choix = MessageBox(mess, titre, MB_YESNO | MB_ICONQUESTION)

; JUSTE -- les drapeaux s'additionnent
choix = MessageBox(mess, titre, MB_YESNO+MB_ICONQUESTION)
```

Le standard l'ecrit ainsi partout : **450 lignes** combinent des drapeaux avec `+`, dans
**175 sources**, aucune avec `|` -- par exemple `Mes_Alert(..., bouton=MB_YESNO+MB_ICONQUESTION, ...)`.
La regle vaut pour tout parametre qui recoit ces drapeaux, celui de `Mes_Alert` comme
celui de `MessageBox`. Ce `+` est l'addition numerique : il ne contredit pas la section
precedente, qui ne vise que la concatenation de chaines.

La documentation du langage nomme une fonction de manipulation de bits, `Bor` (OU entre
deux valeurs) ; le standard ne s'en sert pas pour ces drapeaux (aucune ligne).

---

## Un champ TABLEAU s'accede avec un indice, entre PARENTHESES

Ecrire un champ multi-occurrence sans son indice donne un **avertissement** -- un seul
message, ses deux phrases ensemble :

```
Warning 9 : Tableau sans parenthèses. Utilisez l'écriture tab(*)
```

```
; FAUX -- sans parentheses, le nom vaut (*) : TOUT le tableau, vu comme une seule zone
MonRecord.AdrTiers = <valeur>

; FAUX -- les crochets ne sont pas l'indexation DIVA
MonRecord.AdrTiers[4] = <valeur>

; JUSTE
MonRecord.AdrTiers(4) = <valeur>
```

**L'indice peut etre une variable**, pas seulement un litteral : le standard ecrit
`WMSOC.ActionCod(NumAction)`.

### Le piege : le MEME nom peut etre tableau ici et scalaire ailleurs

C'est ce qui rend l'erreur si facile a commettre -- on a vu le champ ecrit sans indice
quelque part, et on reproduit.

> **Mesure (2026-08-30, base X.13).** Sur **49 735** colonnes, **10 827** appartiennent a un
> champ multi-occurrence, soit **1 029** champs tableau portes par **615** noms distincts.
> Et **148 de ces 615 noms** designent un tableau dans un enregistrement **et un scalaire
> dans un autre**. Le nombre d'occurrences est le plus souvent petit -- 3, 2, 4, 5 ou 6 --
> avec une queue jusqu'a 40.
>
> Mesure faite sur la **projection SQL** : un champ multi-occurrence y apparait en colonnes
> `<CHAMP>_0001` ... `<CHAMP>_000N`. La correspondance avec la declaration DIVA est deduite
> de cette forme, pas lue dans le dictionnaire.

**Donc : ne jamais decider d'apres un autre programme sans verifier l'enregistrement.** Deux
moyens :

1. **Le dictionnaire** -- un champ tableau porte une `Nature` avec `*` (`X*N`, `20*3`...).
   C'est le domaine du skill managing-diva-dictionaries, qui documente la taxonomie et
   signale le suffixe `Tb`.
2. **Un usage existant du meme domaine** -- c'est aussi la seule facon de connaitre la
   **semantique de l'indice**, qui ne se devine pas.

> **L'indice porte du metier, pas un rang arbitraire.** Aucune convention generale ne dit ce
> que vaut `(4)` : cela depend du champ. Le chercher, ne pas le supposer.

### `(i)`, `()` et `(*)` : trois ecritures, trois sens

La documentation Divalto (page « Les Tableaux », Diva : Manuel de reference) distingue trois
ecritures d'un tableau, et elles valent pour un champ tableau de record comme pour une
variable :

| Ecriture | Ce qu'elle designe | Quand l'employer |
|----------|--------------------|------------------|
| `(i)` | **une case** | lire ou ecrire un element |
| `()` | le tableau comme **argument** | le passer a `Index(...)`, a une fonction, ou le remplir case par case avec l'instruction Init |
| `(*)` | **tout le tableau vu comme une seule zone** alphanumerique | copier un tableau dans un autre, le mettre a blanc |

Un nom de tableau ecrit **sans parentheses** equivaut a `(*)` : la documentation le dit, et
le compilateur le signale par l'avertissement cite plus haut (Warning 9), qui propose
l'ecriture « tab(*) ». Ce conseil ne vaut que si l'on voulait **tout le tableau en une
zone**. Pour parcourir le tableau ou le passer en argument, la correction est `()` ; pour une
case, `(i)`.

```
; JUSTE -- parcourir un champ tableau de record (ici Rem, Nature 6,2*3 dans le dictionnaire)
For i = 1 To Index(MonRecord.Rem(), 1)
    Total = Total + MonRecord.Rem(i)
Next

; FAUX -- (*) n'est pas un argument : Index attend le tableau, pas une zone
For i = 1 To Index(MonRecord.Rem(*), 1)

; JUSTE -- copier TOUT le tableau d'un record dans un autre, en une instruction
AutreRecord.Rem(*) = MonRecord.Rem(*)
```

> **Mesure (2026-10-15, sources du standard X.13, 4 541 fichiers .dhsp).** Le standard
> ecrit `(*)` sur un champ de record **918** fois (241 fichiers) -- dont **254** copies d'un
> tableau dans un autre -- et passe un champ de record a `Index(...)` avec `()` **525** fois
> (196 fichiers). Il ne passe **jamais** un `(*)` a `Index(...)` : 0 occurrence. `(*)` est
> donc valable sur un champ de record ; ce qui casse, c'est de le mettre la ou un argument
> est attendu (#829).

---

## `FReturn` / `PReturn` : deux instructions asymetriques

Ce ne sont pas deux variantes du meme mot. **Leurs contrats different sur trois points** :

| | `FReturn` (Function) | `PReturn` (Procedure) |
|---|---|---|
| Parametre | **oui** -- la valeur de retour | **aucun** |
| Obligatoire ? | **OUI** | **non**, facultatif |
| Si absent | le programme est **INTERROMPU a l'execution** | retour normal en fin de procedure |

Le point le plus dangereux : l'absence de `FReturn` dans une `Function` n'est **pas** une
erreur de compilation. Elle passe le compilateur et casse **a l'execution**. Il peut y
avoir plusieurs `FReturn` dans une meme fonction.

Et le mot-cle suit la nature de l'objet : `FReturn` dans une `Function`, `PReturn` dans une
`Procedure` -- les intervertir ne compile pas.

---

## Corps de fonction et de procedure, declaration des parametres

Le corps est encadre par une paire **qui depend elle aussi de la nature** :

| | Ouverture | Fermeture |
|---|---|---|
| `Procedure` | `Beginp` | `Endp` |
| `Function` | `Beginf` | `Endf` |

Les **parametres se declarent sur des lignes separees**, apres la signature. Une
**variable** (scalaire, tableau) s'y declare au format `<niveau> <nom> <Nature>` -- un
enregistrement, non (voir plus bas) :

```
Procedure AfficheMessage(mess)
1 mess A
Beginp
    MessageBox(mess, " ")
Endp

Function int Carre(i)
1 i 24,10
Beginf
    i = i * i
    Freturn (i)
Endf
```

La signature porte donc les noms **et le mode de passage** (le `&`, ci-dessous) ; les types
vivent dans les lignes de declaration qui suivent.

### Passage par adresse : un `&` dans la signature, jamais une constante a l'appel

Un parametre dont le nom est precede de `&` dans la signature est passe **par adresse** : la
routine travaille sur la variable de l'appelant, et peut la modifier. Sans `&`, il est passe
par valeur (le defaut). Ce `&` n'a rien a voir avec l'operateur de concatenation.

Le manuel le dit (page « Passage par valeur/adresse ») : le passage par valeur « est
obligatoire pour passer une constante comme parametre », et il est « interdit de passer une
constante par adresse ». A un parametre `&`, on ne passe donc **ni un litteral** (`1`, `'A'`)
**ni un calcul** : c'est refuse a la compilation (#819, #629). Le remede : une variable locale de
meme Nature, affectee juste avant l'appel, et c'est elle qu'on passe. Pour plusieurs appels de
suite, **reaffecter** la variable avant chacun : la routine a pu la modifier.

Les instructions natives obeissent a la meme regle : leur prototype, dans le manuel, marque le
parametre par `&` -- par exemple `SortCompare ( &V1 , &V2 )`, dont la page precise que le
passage par adresse « interdit de passer une concatenation ».

```
; au standard : Public function int Find_T018 (&depo,&lieu,allcolumns,context)
Find_T018(1, wLieu, context=true)          ; refuse : constante sur &depo
wDepo = 1
Find_T018(wDepo, wLieu, context=true)      ; accepte -- wDepo peut revenir modifie
```

`Find_T018` recopie d'ailleurs la cle trouvee dans ses deux premiers parametres : la variable
passee peut **revenir changee**, c'est la raison d'etre du `&` (#559).

**Le mode de passage ne se devine pas : il se lit.** Au standard X.13, des 1 269 fonctions
Find_* publiques des modules *tmchk*, 734 passent leur 1er parametre par adresse et les
autres par valeur. Avant d'appeler une routine du standard, lire sa signature :

1. son source livre (skill searching-erp-sources) ;
2. a defaut de source -- module protege, ou source absent du depot -- le prototype lu dans
   l'objet compile par le script extract_dhop_protos.py du meme skill (option --function),
   qui rend la signature exacte, `&` compris ;
3. a defaut, un appel existant au standard, dont on reprend la forme des arguments.

Faute de tout cela, passer une variable : elle est acceptee dans les deux modes (en sachant
qu'elle peut revenir modifiee). Le linter le controle (skill linting-diva-code, regle S15)
**seulement s'il trouve le source** du module declare -- sinon il le dit dans `non_verifie` :
le lancer avec --search-dir vers les sources du standard livre.

### Un enregistrement ne se declare PAS comme une variable

Un enregistrement de dictionnaire -- parametre ou local -- se declare par l'instruction
`Record`, **sans niveau**, le nom de l'instance **en dernier** (page « Record » du manuel
de reference : `[public | protected] Record [KeepDataNames] dico mnemo [var]`) :

```
Procedure Recopier(&cible, source)
Record gtfdd.dhsd ART cible       ; parametre passe par adresse (& dans la signature)
Record gtfdd.dhsd ART source      ; parametre passe par valeur
Record gtfdd.dhsd ART travail     ; Record local : la meme ligne
1 libelle 40                      ; une variable garde la forme numerotee
Beginp
    ; traitement
Endp
```

- **Pas de niveau.** `1 <nom> Record ...` est la forme d'une variable plaquee sur un
  enregistrement : la page « Record » n'en a pas, et le standard X.13 ne l'emploie jamais
  (0 sur 92 711 declarations `Record` mesurees, #741).
- **Ordre : dictionnaire, mnemonique de la table, instance.** L'instance est facultative :
  sans elle, la donnee porte le nom du mnemonique (usage du standard : a5tm000.dhsp ligne 271,
  `record a5dd.dhsd MDOS` pour le parametre de signature mdos).
- **Parametre ou local, c'est le meme `Record`** : ce qui en fait un parametre, c'est que
  son nom figure dans la signature -- le `&` s'y ecrit, pas sur cette ligne (section
  precedente). Les deux formes se cotoient dans la meme zone de declaration (a5tm000.dhsp
  lignes 269 a 271 : deux variables `1 ...`, puis un `record`).
- La graphie du dictionnaire (nu, entre `"` ou entre `'`), un nom de donnee egal au mnemonique,
  une declaration repetee a l'identique : des tolerances, decrites dans
  [tolerances-du-langage.md](tolerances-du-langage.md).

### `Private` ne veut pas dire « prive »

Reflexe venu d'un autre langage : marquer `private` une routine interne au module. En DIVA,
le mot n'a pas ce sens -- et une routine sans qualificateur est **deja** interne a son module.

| Qualificateur | Sens documente | Ou l'ecrire |
|---|---|---|
| aucun | module ordinaire : appelable dans son module seulement. Module de surcharge : **c'est une surcharge** | partout -- forme d'une routine interne, et forme canonique d'une surcharge |
| `Public` | appelable depuis un autre module | module ordinaire ; dans un module de surcharge, seulement pour une routine **neuve** -- jamais pour une surcharge (erreur 210) |
| `Private` | « n'est pas une surcharge » | **module de surcharge seulement** (`OverWrite`) |

`Private` s'ecrit aussi bien devant une `Procedure` que devant une `Function` : la syntaxe
documentee est `[ Public ] [ Private ] procedure nom`. Une erreur de compilation sur un
`Private` ne vient donc pas de la nature du sous-programme : verifier d'abord que le module
est un module de surcharge, puis qu'aucune routine du module de base ne porte le meme nom
(#937). Le detail, et le cas inverse d'une surcharge recopiee du standard avec son `Public` :
[overwrite-pattern.md](overwrite-pattern.md), section « `Public`, `Private` ou rien : le
qualificateur d'une surcharge ».

---

## Prototypes : `Proto` ... `EndProto`

Un prototype permet d'**appeler une fonction avant qu'elle soit definie**. Il resout les
problemes d'ordre des fonctions dans les sources et autorise les **references croisees**
dans un meme module.

```
Proto Procedure <nom> [ ( p1, ..., pn ) ]
<declaration des parametres formels>
EndProto

Proto Function <type_retour> <nom> [ ( p1, ..., pn ) ]
<declaration des parametres formels>
EndProto
```

**La declaration d'un prototype est identique a celle de la fonction ou de la procedure
elle-meme.** Deux consequences, et ce sont les deux pieges :

1. Le mot-cle `Function` ou `Procedure` doit etre **precede de `Proto`**.
2. La declaration des parametres formels doit **se terminer par `EndProto`** -- il est
   **obligatoire**.

Autrement dit, un prototype reprend les **lignes de declaration** des parametres (`1 mess A`),
pas seulement leurs noms dans la signature : c'est la meme regle que pour la fonction, et
c'est ce que la signature seule ne porte pas.

```
Proto Function int Carre(i)
1 i 24,10
EndProto
```

---

## Un identifiant ne porte pas le nom d'une instruction

Une variable, un parametre ou un membre de structure qui porte, casse ignoree, le nom d'une
**instruction** du langage est refuse : « Erreur 94 : <NOM> : Mot reserve du langage ». Le
prefixe ne protege pas : le compilateur traduit les minuscules en majuscules (manuel de
reference, page « Alphabet »), donc `sMsg` **est** `SMSG` ; et `Message`, nom naturel pour un
libelle d'erreur, est aussi une instruction.

Mesure par compilation : 144 des 145 instructions du langage sont refusees comme nom de
variable, `Smsg` et `Message` compris. Le skill linting-diva-code porte cette liste et signale un
tel identifiant avant compilation (regle S19) ; la cause et la mesure sont a l'entree
« Erreur 94 » de la page des erreurs de compilation du skill compiling-diva-projects.
La liste est celle des instructions, pas des noms qui ont l'air reserves : un nom courant
comme Date n'en fait pas partie, et le standard X.13 l'emploie.

---

## `Nature=A` : reservee aux parametres formels

Dans l'exemple ci-dessus, `1 mess A` declare un parametre de Nature `A` : alphanumerique
**de taille non fixee**, la taille reelle etant celle de la donnee passee par l'appelant.

**C'est justement pour cela que `Nature=A` n'a de sens que sur un parametre formel.** Une
variable locale declaree en `A` n'a aucune taille a heriter. Un patch reel a du remplacer
**11 declarations** de ce type par des Natures dimensionnees pour compiler.

Regle : `A` en parametre, une Nature **dimensionnee** partout ailleurs.

---

## Voir aussi

- [keywords-verifies.json](keywords-verifies.json) -- le releve, sa date, sa source et le
  niveau de preuve de chaque entree
- [overwrite-pattern.md](overwrite-pattern.md) -- surcharge, visibilite, `standard.<Proc>`
- [recordsql-advanced.md](recordsql-advanced.md) -- RecordSql, Reader, conditions
