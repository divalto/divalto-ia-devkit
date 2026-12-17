# Tolerances du langage -- ce qu'il ne faut pas signaler

Une forme que le standard X.13 ecrit, et que le compilateur accepte, n'est pas une anomalie --
meme quand une autre forme est plus courante. Avant de signaler une « faute » de syntaxe, verifier
qu'une regle du linter la porte (skill linting-diva-code, ses pages de regles) : un constat
qu'aucune regle ne porte est une analyse improvisee, pas le verdict de l'outil, et « corriger » du
code qui compile ne fait que le mettre en risque. La derniere section ne parle pas du compilateur :
elle ecarte une lecture fausse d'un en-tete de fichier.

Chaque section dit aussi ce qui **reste** interdit ou n'est pas etabli : une tolerance ne veut pas
dire « tout passe ».

## Contenu

- La casse des instructions et des noms
- RecordSql : la virgule entre deux colonnes de `<Select>` et de `<OrderBy>`
- Affectation : l'indicateur d'arrondi ecrit apres l'expression
- Declaration `Record` : un nom de donnee identique au mnemonique, la graphie du dictionnaire, la
  meme declaration repetee
- En-tete : la date de la balise `$Id:` ne dit pas l'age du code

---

## La casse des instructions et des noms (#677)

Le compilateur **ignore la casse** du texte source : `PReturn`, `Preturn`, `preturn` et `PRETURN`
sont la meme instruction ; `Compteur`, `compteur` et `COMPTEUR` la meme variable. Il en va de meme
des noms de champs, de records, de procedures et de fonctions.

- **Ce qui le prouve** : la documentation Divalto (Manuel de reference, page « Alphabet ») -- tous
  les caracteres en minuscule sont traduits en majuscules par le compilateur, et
  `DISPLAY`, `display`, `Display` y sont donnes pour equivalents. Le standard X.13 melange les
  graphies : sur ses 4 541 `.dhsp`, `preturn` s'ecrit 4 653 fois, `Preturn` 1 865, `PReturn` 1 481 ;
  `beginp` 32 175, `Beginp` 23 581, `BeginP` 9 317.
- **Ne pas signaler** une difference de casse, ni « corriger » une graphie qui compile. Dans un
  fichier existant, suivre sa graphie. Les regles du linter qui cherchent un mot du langage le
  lisent sans la casse.
- **Ce qui reste sensible a la casse** : les **valeurs**. Le contenu d'une chaine se compare tel
  quel (`CH = "Dupont"` : `CH MATCH "DUPONT"` est faux, page « Match » ; seul `Like` convertit en
  majuscules), et les identifiants destines a SQL suivent leurs propres regles (voir le skill
  querying-client-sql).

---

## RecordSql : la virgule entre deux colonnes de `<Select>` et de `<OrderBy>` (#668)

Une colonne par ligne : la virgule de fin de ligne est **facultative**. Les deux formes
compilent, et un meme bloc peut les melanger :

```
<OrderBy>
	Case Par_Reference		"Par reference"
		ZZTAB.Dos,
		ZZTAB.Ref,
		ZZTAB.Ind
		ZZTAB.Num
```

- **Ce qui le prouve** : le standard X.13 livre les deux formes, et leurs objets `.dhoq` compiles.
  Sur ses 267 `.dhsq`, entre deux colonnes simples consecutives (`Table.Champ`, avec ou sans
  `as` / `ASC` / `DESC`) : en `<OrderBy>`, 7 240 fois une virgule et 5 175 fois aucune ; en
  `<Select>`, 6 362 et 4 213. Un meme bloc melange les deux formes 148 fois en `<OrderBy>`
  (50 fichiers) et 231 fois en `<Select>` (90 fichiers). Exemples : `a5rsini.dhsq` (un `<OrderBy>`
  dont l'avant-derniere colonne n'a pas de virgule), `a5_sd.dhsq` (un `<Select>`),
  `gtrsart.dhsq` (des `<OrderBy>` sans aucune virgule).
- **La documentation Divalto** (page « Select » du dictionnaire de RecordSql) decrit des colonnes
  separees par une virgule, et la page « OrderBy » une colonne par ligne, sans parler de virgule :
  le standard montre que, d'une ligne a l'autre, la fin de ligne suffit.
- **Ne pas signaler** l'absence de virgule, ni l'ajouter dans un fichier qui compile. Pas de forme
  recommandee : dans un fichier existant, suivre sa forme (le gabarit du skill generating-recordsql
  ecrit l'`<OrderBy>` sans virgule).
- **Ce qui n'est pas etabli** : deux colonnes sur une **meme** ligne sans virgule (non mesure --
  y garder la virgule) ; `<GroupBy>`, ou le standard met toujours la virgule (759 paires de
  colonnes simples, aucune sans). `<Where>` n'est pas une liste de colonnes : ses conditions ne se
  separent pas par des virgules.

---

## Affectation : l'indicateur d'arrondi ecrit apres l'expression (#670)

`x = expression T` -- indicateur d'arrondi porte par l'affectation (`A` arrondi, defaut ; `T`
tronque ; `S` arrondi superieur), ecrit apres l'expression, eventuellement suivi d'une etiquette de
depassement. Valide et courant dans le standard ; le linter ne le signale pas. Il regle les
**decimales** gardees par la variable qui recoit. Voir [syntaxe-de-base.md](syntaxe-de-base.md),
« Le cas `Round` ».

---

## Declaration `Record` (#678, #681, #683)

La documentation Divalto (Manuel de reference, page « Record ») donne la declaration
`[Public | Protected] Record [KeepDataNames] dico mnemo [var]` ; `Extern` et `Shared` se placent au
meme endroit -- sans niveau numerote : la grammaire est dans [syntaxe-de-base.md](syntaxe-de-base.md),
« Un enregistrement ne se declare PAS comme une variable ». Trois formes y passent pour des
anomalies, et n'en sont pas.

### Un nom de donnee identique au mnemonique (#678)

Le troisieme mot nomme la donnee. Sans lui, la donnee porte le nom du mnemonique. L'ecrire
identique au mnemonique est donc **valide**, et ne change rien : les deux lignes ci-dessous
declarent la meme donnee `zztab`.

```
Extern Record ZZDD.dhsd zztab zztab
Extern Record ZZDD.dhsd zztab
```

- **Ce qui le prouve** : le standard X.13 l'ecrit partout. Sur ses 96 051 declarations `Record`,
  54 659 nomment leur donnee comme le mnemonique (casse ignoree), dont 124 des 1 468
  `Extern Record` et 10 015 des 37 880 `Public Record` ; leurs fichiers sont des `.dhsp`, des
  `.dhsf`, des `.dhsi` et des `.dhsq`. Exemples livres avec leur objet compile :
  `a5tm201.dhsp` (`Extern Record a5dd.dhsd MCALENJOUR MCALENJOUR`), `cctmdhbecr.dhsp`
  (`extern record CCFDD.dhsd C4 C4`). Le gabarit du skill generating-objet-metier l'ecrit
  aussi (`Record <dico>.dhsd <TABLE> <TABLE>`).
- **Sans le troisieme mot**, le mnemonique sert de nom, casse ignoree : `gttmchkart.dhsp` declare
  `Record 'GTFDD.dhsd' SARTEAN` et lit `SartEan.Ref`.
- **Ne pas signaler** ce nom, ni le retirer, ni le renommer. Sous `Extern`, c'est lui qui relie la
  donnee a celle du module appelant (page « Extern » : la donnee `Tdf` du module appele pointe sur
  la donnee `Tdf` du module appelant) : le renommer change la donnee qu'on lit.
- **Ce qui reste une erreur** n'a rien a voir avec l'egalite : un nom de donnee deja pris dans le
  module par autre chose. Le skill naming-diva-entities documente le cas d'un RecordSql nomme
  comme la table (sa page `reference/non-collision-rule.md`).

### Le dictionnaire entre apostrophes, entre guillemets ou nu (#681)

Les trois graphies du dictionnaire sont **equivalentes** -- aucune n'est une anomalie :

```
Public Record 'ZZDD.dhsd'	ZZTAB
Public Record "ZZDD.dhsd"	ZZTAB
Public Record ZZDD.dhsd	ZZTAB
```

- **Ce qui le prouve** : le standard X.13 livre les trois et les compile, parfois dans un meme
  fichier : `a5tmchk000.dhsp` declare `Public Record 'GTFDD.dhsd' SOC` puis
  `public Record "a5dd.dhsd" MDOS`, et son objet `a5tmchk000.dhop` est livre. Sur 95 904
  declarations `Record` du standard : 71,7 % nues, 16,5 % entre guillemets, 11,8 % entre
  apostrophes ; la forme `Public Record 'GTFDD.dhsd' SOC` (casse ignoree) se lit dans 193 sources
  `.dhsp`.
- **La documentation Divalto** (page « Record ») donne la syntaxe sans parler de quotes, et la page
  « Les constantes » admet trois delimiteurs pour une chaine : la quote simple, la double et la
  quote inverse. Aucune page ne recommande une graphie.
- **Ne pas signaler** une graphie, ni la « corriger » dans un fichier qui compile : le linter
  (linting-diva-code) lit les trois de la meme facon. Pas de forme recommandee ; dans un
  fichier existant, suivre sa forme. Meme liberte pour `OverWrittenBy` (page
  [overwrite-pattern.md](overwrite-pattern.md), « Trois graphies »).
- **Ce qui n'est pas etabli** : la quote inverse autour d'un dictionnaire -- aucune declaration
  `Record` du standard ne l'emploie, elle n'est donc pas mesuree.

### La meme declaration repetee a l'identique dans un module (#683)

Une declaration `Record` ecrite **deux fois a l'identique** au niveau module d'un `.dhsp` (meme
qualificatif, meme dictionnaire, meme mnemonique, meme nom de donnee ; seuls la casse et les blancs
different) est **acceptee** par le compilateur. Ce n'est ni une erreur, ni un conflit de noms :

```
Public Record KeepDataNames GTFDD.dhsd  XQ      G3XQ
Public Record KeepDataNames GTFDD.dhsd  XQ      G3XQ
```

- **Ce qui le prouve** : le standard X.13 livre ce motif et ses objets `.dhop` compiles. Sur ses
  4 541 `.dhsp`, 109 declarations `Record` sont repetees a l'identique au niveau module, dans
  93 fichiers, dont 87 ont leur `.dhop` livre. Exemples : `a5tm201.dhsp` (la declaration
  ci-dessus, lignes 39 et 40), `ggtq080.dhsp` (`Public Record GTFDD.dhsd CLI`, lignes 37 et 41).
- **La documentation Divalto** (page « Record ») ne parle pas de la repetition ; c'est le standard
  qui etablit qu'elle est admise.
- **Ne pas signaler** la repetition, ni la presenter comme une anomalie. La retirer est un
  nettoyage, pas une correction : dans un fichier du standard, ne rien toucher ; dans le
  specifique, seulement si on y travaille deja.
- **Ce qui n'est pas couvert** :
  - un meme nom de donnee declare par deux `Record` **differents** (autre dictionnaire ou autre
    mnemonique) : le standard n'en contient aucun au niveau module d'un `.dhsp` (0 sur 4 541) --
    ne pas l'ecrire ;
  - la surcharge d'un RecordSql (`.dhsq`) : y repeter un `Public Record` du standard donne
    « Double definition » a la compilation (skill generating-recordsql, page
    `dhsq-overwrite-pattern.md`) -- la surcharge herite deja des declarations du standard ;
  - dans un `.dhsq` du standard, un meme `Public Record` revient dans **chaque** bloc
    `<RecordSql>` : ce sont des portees distinctes, pas une repetition dans le meme bloc.

---

## En-tete : la date de la balise `$Id:` ne dit pas l'age du code (#682)

`SetModuleInfo('$Id: <fichier> <revision> <date> <auteur> $')`, et `ModuleInfo='$Id: ... $'` en tete
d'un RecordSql : ce contenu est le mot-cle `$Id$` developpe par le gestionnaire de sources
(Subversion). Il n'est reecrit qu'au commit d'une modification **de ce fichier** : la revision et la
date sont celles de sa derniere modification, pas celles de la livraison. Un fichier stable garde
indefiniment sa date d'origine. Un ecart de date entre deux fichiers ne signale donc aucune
obsolescence, aucun risque, aucune dette.

- **Ce qui le prouve** : la documentation de Subversion (mots-cles `LastChangedRevision` et
  `LastChangedDate`, que `$Id$` resume : la derniere revision ou le fichier a change, pas la
  derniere revision du depot). Et le standard X.13 : ses 8 022 sources livrees dans le meme pack
  portent des dates de 2009 a 2026 ; 793 (9,9 %) datent d'avant 2020, 59 de 2009. Exemple :
  `gttt093.dhsp` (balise du 2009-07-21) est declare dans un sous-projet du standard, et son objet
  `gttt093.dhop`, livre avec le pack, recopie cette balise telle quelle.
- **En specifique, la balise n'est souvent pas celle du fichier** : une surcharge et son compagnon
  `_base` gardent la balise du masque standard qu'ils copient (nom, revision, date et auteur du
  standard) ; un fichier produit par les gabarits du devkit porte la revision `1` et la date de sa
  generation.
- **Ne pas** deduire de cette date une obsolescence, un risque ou une priorite de migration, ni la
  porter dans un rapport d'audit. Pour savoir si un fichier sert encore : le sous-projet `.dhps`
  qui le declare, les programmes qui l'appellent ou l'incluent.
- **Ce que la balise peut dire** : comparee a la balise du **meme** fichier dans une autre version
  du standard, sa revision est un indice d'origine, jamais une preuve -- c'est l'usage qu'en fait le
  controle des compagnons de surcharge (skill manipulating-dhsf-screens). Aucune regle de
  linting-diva-code ne lit cette date.

---

## Voir aussi

- [syntaxe-de-base.md](syntaxe-de-base.md) -- les faux amis, l'affectation et son indicateur
- [overwrite-pattern.md](overwrite-pattern.md) -- les graphies de `OverWrittenBy`
- [keywords-verifies.json](keywords-verifies.json) -- le releve des mots-cles verifies
