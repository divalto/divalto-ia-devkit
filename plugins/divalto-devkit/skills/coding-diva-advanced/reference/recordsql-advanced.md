# RecordSql -- API avancee

## Contenu

- Declarer une instance RecordSql -- la forme directe, et la macro `Declaration_<Nom>` (un `Define`)
- Acces fluent aux conditions WHERE -- tout `Where.<X>` est un `Case`
- **Le contrat de la condition** -- ou le filtre se perd, sans une erreur
- Remplacer le critere de recherche d'un zoom standard
- Un champ disponible ici, pas la -- `Erreur 27`
- Un lien `USING` aiguille par `SwitchSql` -- le record selecteur
- Lire une colonne d'une table jointe -- `<Instance>.<Alias>_<Champ>`
- Explorateur -- le masque lit le record de travail, pas la RecordSql
- Reader -- lecture sequentielle (curseur)
- Une ligne ou N lignes -- `Select` ou `Reader`, et filtrer dans le `WHERE`
- RecordSqlPtr -- pointeur generique
- Collate -- interclassement de RecordSql (moteur de ruptures)
- Paging -- lecture paginee
- **Conventions de retour** -- l'inversion silencieuse entre trois familles d'API
- Methodes Direct -- operations unitaires, et methodes d'instance
- Transactions
- Fonctions utilitaires
- Performance -- gros volumes
- Anti-pattern -- TmpRecordSql concurrent
- Callbacks modules

---


Pour la syntaxe de base du langage -- boucles, conditions, `Proto`, faux amis -- voir
[syntaxe-de-base.md](syntaxe-de-base.md).

## Declarer une instance RecordSql -- deux formes, deux portees

Deux formes produisent la meme declaration. Elles n'ont pas la meme portee.

```
; Forme directe : fichier objet, nom du RecordSql (son Name= dans le .dhsq), nom d'instance
Public RecordSql 'zzrsvue.dhoq' ZzVue ZzVue_loc

; Forme macro : Declaration_<Nom> n'est pas un mot du langage, c'est un Define
Public Declaration_ZzVue ZzVue_loc
```

**La forme directe** se compile dans n'importe quel source : module de traitement, masque, zoom.
Pas de niveau numerote devant (`1 RecordSql ...` : aucune occurrence au standard X.13). Le standard
ecrit le fichier avec ou sans guillemets (`a5tm201.dhsp:31` : `Public RecordSql GTRSPCE.dhoq Ventilation`).
Le deuxieme mot est le **nom du RecordSql**, le troisieme celui de l'instance : prendre l'un pour
l'autre donne `Erreur fatale 9` -- voir le skill compiling-diva-projects, page des erreurs de
compilation (#551).

**La forme macro** depend d'un `Define` :

```
Define Declaration_Article = RecordSql 'gtrsart.dhoq' Article    ; gttcficsql.dhsp:9
```

Un `Define` substitue un mot par une expression **dans le texte source** (documentation Divalto,
page « Define ») : la macro n'existe que dans un source qui porte ce `Define`, ou qui inclut le
fichier qui le porte. Le standard range ses macros dans les `<domaine>tcficsql.dhsp`, et les emploie
hors des zooms : `gttmctm000.dhsp` inclut `GTTCFICSQL.dhsp` (ligne 15) et declare
`Public Declaration_Article` (ligne 21). La macro n'est donc **pas reservee au zoom** : ce qui compte,
c'est d'ou vient le `Define`.

Le piege (#575) : recopier `Public Declaration_<Nom> <instance>` d'un zoom dans un module de
traitement qui ne voit pas le `Define`. Un zoom peut porter **son propre**
`Define Declaration_<Nom>` (au standard, `gttz060_sql.dhsp:34`), invisible ailleurs ; sans lui,
`Public` est suivi d'un mot inconnu.

Remede : inclure le fichier qui porte le `Define` (si c'est un include), ou ecrire la forme directe,
qui ne depend de rien.

---

## Acces fluent aux conditions WHERE

**Un `Where.<Quelque chose>` est toujours un `Case`** -- soit un `Case` genere pour vous
(`Equal_Champ`, `Like_Champ`...), soit un `Case` que **vous declarez** dans un `.dhsq`. Il
n'y a pas deux API : c'est la meme, et c'est pour cela que le contrat ci-dessous vaut pour
les deux.

```
; Un Case genere
MonRS.Where.Equal_MonChamp(valeur)
MonRS.Where.Like_MonChamp(param)

; Un Case que vous avez declare dans votre surcharge .dhsq
MonRS.Where.IK_MonCritere(param)

; Gestion des conditions nommees
MonRS.Where.RemoveCondition('nomCondition')
MonRS.Where.AddCondition('nom', <valeur accumulee>)

; Tri
MonRS.OrderBy.Par_Code()
MonRS.OrderBy.Par_Libelle()
```

### Fonctions Where courantes

| Pattern | Role |
|---------|------|
| `.Where.Equal_Champ(val)` | `Case` genere : `Champ = val` |
| `.Where.Like_Champ(val)` | `Case` genere : `Champ LIKE val` |
| `.Where.<VotreCase>(args)` | `Case` declare dans un `.dhsq` -- **la voie normale pour un critere maison** |
| `.Where.<VotreCase>()` | `Case` declare **sans parametre** : sans parentheses dans le `.dhsq` (`Case Actif`), parentheses vides a l'appel ; `Case Actif()` ne compile pas (la grammaire n'admet de parentheses qu'autour d'au moins un parametre type) |
| `.Where.<Case>_OrNull(...)` | `Case` qui garde les lignes sans date : l'`OR ... IS NULL` est **dans** son corps (skill `generating-recordsql`, section « Dates vides ») ; ne pas la reconstruire par deux `Case` combines par `AddOrCondition` sans regrouper le bloc (#608 ; voir « Un `OR` dans une accumulation ») |
| `.Where.<Case>.AddAndCondition(var)` | **accumule** le `Case` dans `var` (ne filtre rien a lui seul) |
| `.Where.<Case>.AddOrCondition(var)` | accumule le `Case` dans `var`, precede de `OR` ; **rien ne regroupe** le bloc `OR` avec ce qui l'entoure (voir « Un `OR` dans une accumulation ») |
| `.Where.AddCondition(nom, var)` | **injecte** l'accumulation sous un nom de condition |
| `.Where.AddCondition('<Case>')` | ajoute le `Case` qui vient d'etre pose, sous son nom (1 366 appels du standard suivent ainsi le `Case` du meme nom, sur 1 435 `AddCondition` a un argument) |
| `.Where.RemoveCondition(nom)` | Supprime une condition par nom |
| `<XX>_ClearAllCondition(RS, true)` (ex. `GT_ClearAllCondition`) | Supprime toutes les conditions |

**Un `Case` direct seul, suivi d'une lecture, filtre** : le standard X.13 le fait plus de
200 fois. **Plusieurs `Case` directs ne se cumulent pas** : chacun **remplace** le precedent, et
seul le dernier s'applique -- sans aucune erreur. Pour en cumuler plusieurs, poser
`AddCondition('<Case>')` apres chacun, ou les accumuler puis les injecter (ci-dessous). Le
standard ne les enchaine jusqu'a une lecture qu'une fois, sur un critere redondant ; le lint
`CI03` signale cet enchainement.

**La pratique du standard**, et celle a suivre : vider l'instance, poser la condition, puis
`AddCondition` -- par exemple `GT_ClearAllCondition(Art, true)`, `Art.Where.PK(Code)`,
`Art.Where.AddCondition('PK')`. Dans le standard, 78 % des conditions uniques ont leur
`AddCondition`, et neuf `AddCondition('<Case>')` sur dix suivent une remise a zero de
l'instance ; c'est aussi la forme qu'ecrit le generateur d'objet metier. Vider d'abord compte
quand l'instance est reutilisee : elle garde les conditions posees avant sous d'autres noms.
Mais pas sur l'instance d'un zoom, ni sur une instance que d'autres fonctions partagent : un
traitement conditionne une instance dediee (« Une condition nommee reste posee », plus bas).

**Ce que filtre `Where.PK` se lit dans le `.dhsq`, pas dans un nom.** Le nom d'une fonction
d'acces (`Exists_<T>`, `Seek_<T>`) ni celui de son parametre ne disent quelle colonne est
testee : `Where.<Case>(valeur)` applique la condition ecrite sous `Case <Case>` dans le `<Where>`
du RecordSql. Avant de conclure qu'une fonction controle une valeur, suivre la chaine jusqu'a
cette condition (`Exists_<T>` -> `SeekAndLoad_<T>` -> `Seek_<vue>` -> `Where.PK` -> `Case PK`)
et lire la colonne comparee (#635). Exemple : le parametre s'appelle `NumeroSerie`, la condition
compare un compteur.

```
<Where>
    ZZSERIE.Dos = Mz.Dos
    Case PK(Int NumeroSerie)
        ZZSERIE.Compteur = NumeroSerie
```

---

## Le contrat de la condition -- ou le filtre se perd

C'est le piege le plus couteux de cette page, parce qu'il ne produit **aucune erreur** : la
requete s'execute, elle rend des lignes, simplement **pas les bonnes**.

**Une condition accumulee n'entre dans le `WHERE` que par `AddCondition`.** Tout ce qui
precede ne fait qu'**accumuler dans une variable**. (Un `Case` direct seul, lui, filtre -- voir
plus haut.)

```diva
1 vCondition S = ' '

MonRS.Where.RemoveCondition("MACOND")                    ; 1. retirer SA condition d'avant, elle seule

MonRS.Where.Equal_SiteCod(siteCod) | MonRS.Where.Equal_SiteCod.AddAndCondition(vCondition)
MonRS.Where.IK_MonCritere(param)   | MonRS.Where.IK_MonCritere.AddAndCondition(vCondition)
                                                          ; 2. accumuler, N fois

MonRS.Where.AddCondition("MACOND", vCondition)            ; 3. INJECTER -- sans ca, l'accumulation est perdue

if MonRS.Select() <> 0                                    ; 4. non-zero = trouve
    ...
endif
```

Le `|` est un **separateur de ligne logique** : les deux moities sont la meme instruction.

### Les deux facons de tout perdre

| Ce qu'on oublie | Ce qui se passe |
|---|---|
| `.AddAndCondition(vCondition)` apres un `Case` | ce `Case`-la n'est jamais accumule : `vCondition` ne le contient pas, le filtre est **incomplet** |
| le `AddCondition(nom, vCondition)` final | **tout** ce qui a ete accumule est perdu : la requete part **quasi non filtree** |

> **Reflexe de relecture** : compter les `AddAndCondition` et chercher **le** `AddCondition`
> qui les cloture. S'il n'y en a pas, les criteres accumules ne s'appliquent pas. Ce que
> devient alors le dernier `Case` direct pose n'est pas mesure.

### Un `OR` dans une accumulation -- les parentheses sont a vous

`AddAndCondition` et `AddOrCondition` ajoutent le `Case` au texte de la variable, precede de
`AND` ou de `OR`, et **rien ne regroupe les fragments entre eux** -- or SQL evalue `AND` avant
`OR`. Accumuler `A`, puis `B` par `AddOrCondition`, puis `C` par `AddAndCondition` donne une
clause que SQL lit `A OR (B AND C)` : des que `A` est vrai, `C` ne filtre plus rien. Aucune
erreur (#608). La documentation Divalto ne dit rien de ce regroupement (pages « AddOrCondition »
et « AddAndCondition » : parametre et retour).

Le standard X.13 regroupe le bloc `OR` de trois facons :

- **le `OR` dans le corps d'une seule `Case`** du `.dhsq` (pour vous, dans une surcharge `.dhsq`)
  -- la forme des dates vides (skill `generating-recordsql`, section « Dates vides ») ;
- **des parentheses posees a la main** avant de poursuivre en `AND` (`cctmchkc5.dhsp`, extrait) :

```diva
CC_ClearAllCondition(AxeLoc, TRUE)
AxeLoc.Where.Equal_AxePrinc(C5.Axe) | AxeLoc.Where.Equal_AxePrinc.AddOrCondition(vCondition)
AxeLoc.Where.Equal_AxePere(C5.Axe)  | AxeLoc.Where.Equal_AxePere.AddOrCondition(vCondition)
vCondition = [ '(' Left(vCondition) ')' ]                 ; le bloc OR devient un seul terme
AxeLoc.Where.Equal_AxeNo(C5.AxeNo)  | AxeLoc.Where.Equal_AxeNo.AddAndCondition(vCondition)
AxeLoc.Where.AddCondition('AxeLoc', vCondition)           ; (A OR B) AND C
```

- **le bloc `OR` dans sa propre variable, injecte sous son propre nom** : il devient une
  condition nommee de plus, combinee en `AND` aux autres (#584, #612)
  -- et, comme toute condition nommee, elle reste posee jusqu'a son retrait (« Une condition
  nommee reste posee », plus bas) : un nom de plus a retirer.

> **Reflexe de relecture** : pour chaque `AddOrCondition`, chercher ce qui ferme son bloc --
> parentheses, ou `AddCondition` de sa variable -- avant tout `AddAndCondition` sur la meme
> variable. Le linter ne le signale pas : `A OR (B AND C)` peut etre voulu, seule l'intention le
> dit.

### Deux conditions dans une routine -- vider l'accumulateur entre les deux

L'accumulateur est une **variable DIVA** de la routine : chaque `AddAndCondition` **ajoute** son
`Case` a ce qu'elle contient deja. Une routine qui construit une seconde condition, independante
de la premiere, avec la **meme** variable, injecte dans la seconde le texte de la premiere -- sans
aucune erreur (#610).

`Init()` n'y change rien : il remet l'**enregistrement** a espaces (page « Init » du RecordSql :
« La méthode Init initialise un RecordSql à espaces. »), et l'accumulateur est une variable de la
routine, pas du RecordSql. Avant un bloc independant, le standard remet a zero, chacune par son
geste, les trois choses dont il repart (`gtttpce000.dhsp`, extrait) :

```diva
wEntetePiece.Init()                                ; l'enregistrement
GT_ClearAllCondition(wEntetePiece, TRUE)           ; les conditions de l'instance
vCondition = " "                                   ; l'accumulateur
```

Une variable par bloc convient aussi. `cctmcatecr.dhsp` (`Controle_Unicite_Piece_Cat`) enchaine
trois recherches avec la meme variable, et la remet a vide avant chacune : `valeur_condition = ' '`.

> **Reflexe de relecture** : un second `AddCondition(<autre nom>, var)` dans la meme routine doit
> etre precede, avant la premiere accumulation de son bloc, d'un `var = ' '`.

### Ne PAS injecter de SQL brut

`AddCondition` prend, en second parametre, **la variable d'accumulation** -- pas une chaine
SQL ecrite a la main.

```diva
; A NE PAS FAIRE
MonRS.Where.AddCondition("MACOND", "ART.Code LIKE 'X%' AND ART.Statut = 1")
```

Pour ajouter un critere qui n'existe pas, **declarez un `Case` dans une surcharge `.dhsq`**
(`<DictionarySql OverWrite=...>`), puis appelez-le comme n'importe quel autre `Case`. Le
critere devient nomme, relisible, surchargeable a son tour, et il ne depend pas des alias
internes du RecordSql -- alias que vous ne voyez pas (cf. « Un champ disponible ici, pas
la » plus bas).

> Une precedente version de cette page presentait `AddCondition(nom, 'sql_brut')` comme un
> usage normal. C'etait une erreur : elle confondait les **deux** roles de `AddCondition` --
> cloturer une accumulation (obligatoire) et injecter du SQL a la main (a eviter).

### Une condition nommee reste posee -- d'un appel, d'une fonction, d'un module a l'autre

Une condition posee par `AddCondition(nom, ...)` reste dans l'instance tant qu'on ne la retire
pas, et pese sur toute requete suivante faite sur cette instance -- d'un appel a l'autre, quelle
que soit la fonction qui l'a posee. C'est ce sur quoi le standard compte : un zoom pose sa
condition de pilotage une fois, a l'ouverture, et chaque recherche ne retire que la sienne.

| Geste | Ce qu'il retire |
|---|---|
| `.Where.RemoveCondition(nom)` | la condition de ce nom, **elle seule** |
| `<XX>_ClearAllCondition(inst, true)` | toutes les conditions de l'instance |
| `.Where.AddCondition(nom, ...)` | rien : il remplace la condition de **ce** nom, celles des autres noms restent |
| `inst.Init()` | la documentation dit seulement qu'il « initialise un RecordSql à espaces » ; quand le standard veut repartir sans conditions, il les retire **a part**, a cote de l'`Init()`, par `<XX>_ClearAllCondition` -- faire de meme |

**Qui partage l'instance.** Une instance `Public` est **une seule donnee** pour tous les modules et
masques qui la declarent `Public` (page « Public » : « A l'exécution, les données publiques sont
communes à tous les modules et masques qui ont déclaré ces données avec Public. ») -- et l'instance
d'un zoom **doit** etre `Public` dans son module de traitements (page « RecordSql associé au
Zoom »). Une instance declaree au niveau du module, `Public` ou non, sert aussi a toutes les
fonctions de ce module (page « Données publiques ou privées » : par defaut, « locales au module »).
D'ou trois pieges, aucun signale ni a la compilation ni a l'execution :

- une fonction de traitement chargee par un zoom fait `Init()` et pose ses conditions (un
  comptage, une mise a jour) sur l'instance du zoom : elles pesent sur la recherche suivante du
  zoom (#582) ;
- plusieurs blocs de code posent chacun une condition sous un nom different, sans la retirer : la
  requete suivante les porte ensemble (#584) ;
- deux traitements partagent une instance de module : apres le premier, le second porte encore sa
  condition (#612). Tester chaque fonction seule, juste apres l'ouverture de l'ecran, ne le montre
  pas : il faut enchainer les deux actions dans la meme session, sans recharger le programme.

Une trace posee sur une instance partagee decrit l'instance au moment de la trace, pas ce que
l'ecriture qui suit enregistre : ou poser la sonde, [log-anomalies.md](log-anomalies.md),
« Tracer une ecriture : ou poser la sonde ».

**La regle** : un traitement qui pose ses propres conditions travaille sur une **instance
dediee, declaree dans la fonction** -- jamais sur l'instance du zoom, ni sur une instance de module
que d'autres fonctions conditionnent, `Public` ou non. Lire la fiche courante dans l'instance du
zoom reste permis. C'est la forme du standard (`gatmgpa000.dhsp`, procedure
`GpaRacineAffaire_Creation_apres`, « commun pour le zoom affaire et l'import ») :

```diva
RecordSQL "gtrsproj.dhoq" Affaire Affaire_loc         ; instance dediee, declaree dans la procedure
beginp
    ...
    If Seek_Affaire(Affaire_loc, Affaire.Affaire) = 0  ; la cle est lue dans l'instance du zoom
        Affaire_loc.IndFoncCod = Affaire.IndFoncCod
        UpDate_Affaire(Affaire_loc, false)            ; l'ecriture passe par l'instance dediee
    EndIf
endp
```

Qu'une instance declaree dans la fonction reparte sans condition a chaque appel n'est pas
documente : la conditionner comme les autres, en retirant d'abord ce qu'elle porte. Depuis un hook
de zoom, meme regle : voir [zoom-hooks-reference.md](zoom-hooks-reference.md), section « Rechercher
depuis un hook ».

**Retirer en entree : ce que fait le standard.** Quand plusieurs routines d'un meme fichier
conditionnent une instance declaree au niveau du module, hors des zooms, 22 routines sur 30
commencent par `<XX>_ClearAllCondition` (mesure sur les sources livrees du standard X.13). Dans
les zooms (`*_sql.dhsp`), 10 sur 261 seulement : un zoom ne retire en entree que son propre nom
(139 routines) ou rien (112) -- sa condition de pilotage, posee a l'ouverture, doit rester, et un
`ClearAllCondition` l'effacerait. Le `RemoveCondition(<son nom>)` d'entree ne retire donc que ce
nom : dans un zoom c'est voulu ; dans un traitement qui partage une instance, c'est le piege.

---

## Remplacer le critere de recherche d'un zoom standard

Cas d'usage frequent : « le zoom cherche sur le nom, je veux qu'il cherche autrement ». On ne
peut **pas** retoucher la condition standard apres coup -- elle est **agregee dans une seule
chaine nommee**, injectee en un `AddCondition` unique. Il n'y a rien a editer.

### La forme du standard -- mesuree

`Construire_Condition_Selection(nom, premier)` existe **1 125 fois** dans le standard X.13,
et n'est protegee que **2 fois** : elle est donc lisible partout. La forme est stable --

| Marqueur dans le corps | Occurrences |
|---|---|
| la garde `If <champ de selection> <> ' '` | **1 051** (94 %) |
| une accumulation `.AddAndCondition(...)` | **1 064** (95 %) |
| un `RemoveCondition(<nom>)` en entree | **1 071** (95 %) |

-- ce qui suit n'est donc pas extrapole d'un exemple, mais l'ossature de ~94 % des cas :

```diva
Tbl.where.RemoveCondition(Nom)

If <RecordSel>.Conf <> ' '                        ; <-- CHAQUE critere est garde par un test
    Param = banaliser_condition(<RecordSel>.Conf, premier)
    Tbl.where.Like_Conf(Param)
    Tbl.where.Like_Conf.AddAndCondition(Valeur_Condition)
Endif
; ... autres criteres, sur le meme modele

If Valeur_Condition <> ' '                        ; rien accumule -> AUCUNE condition posee
    Tbl.where.AddCondition(Nom, Valeur_Condition)
Endif
```

**C'est ce `If <champ de selection> <> ' '` qui donne le point d'injection.** Le standard
n'accumule un critere que si son champ de selection est renseigne.

### Deux cas, et le simple est le plus frequent

> **Provenance.** L'ossature du standard ci-dessus est **mesuree** (1 125 occurrences). La
> forme du **cas 1** ci-dessous est **observee dans une surcharge de production reelle** --
> ce n'est donc plus une deduction. Elle n'a en revanche **pas ete compilee par nous**, et
> il n'existe aucun module de surcharge dans le standard qui permette de la recouper une
> seconde fois. Le **cas 2** (suppression) reste, lui, **deduit** de l'ossature : nous
> n'avons pas vu de code reel qui masque un champ de selection.
>
> Cette lecture etablit **trois points** : le masquage n'est
> pas la technique courante mais l'exception, `Standard.<proc>()` s'appelle **en premier**,
> et la production accumule aussi par un helper.

**Cas 1 -- AJOUTER un critere.** C'est le cas courant, et il ne demande **aucune ruse** :
on laisse le standard faire son travail, puis on pose ses propres criteres sous un **nom de
condition distinct**. Forme observee dans une surcharge de production :

```diva
Procedure Construire_Condition_Selection(nom, premier)
1  Nom                A
1  Premier            1,0 = false
1  Valeur_Condition   S
1  Param              S
Beginp
    Standard.Construire_Condition_Selection(nom, premier)   ; 1. LE STANDARD D'ABORD

    <Tbl>.Where.RemoveCondition('<MON_NOM>')                ; 2. sur SON nom, pas le sien

    If <RecordSel>.<MonChamp> <> ' '                        ; 3. meme ossature que le standard
        Param = Banaliser_Condition(<RecordSel>.<MonChamp>, premier)
        <Tbl>.Where.like_<MonChamp>(Param)
        Ajouter_Condition(Valeur_Condition, 'like_<MonChamp>')
    Endif
    ; ... autres criteres, sur le meme modele

    If Valeur_Condition <> ' '                              ; 4. injecter sous SON nom
        <Tbl>.Where.AddCondition('<MON_NOM>', Valeur_Condition)
    EndIf
Endp
```

Les points qui comptent :

- **`Standard.<proc>()` en premier**, conformement au pattern canonique -- pas de masquage,
  pas de contournement : on **ajoute**.
- **Nom de condition distinct.** `AddCondition` est indexe par nom : reutiliser le nom
  standard **ecrase** son travail au lieu de s'y ajouter. Et le `RemoveCondition` d'entree
  porte sur **votre** nom : il retire a chaque appel celle que vous aviez posee -- elle seule, la
  condition du standard doit rester. Verifie le 2026-09-30 sur
  une base X.13 : un `Where.Equal_Ref('toto')` suivi de trois `AddCondition('Equal_Ref')`
  produit une requete a **une seule** condition sur la reference.
- **`Ajouter_Condition(<accumulateur>, '<nom du Case>')`** est une **variante** de
  `.<Case>.AddAndCondition(<accumulateur>)` : elle prend le nom du `Case` en **chaine**.
  C'est un helper standard (module protege, donc appelable mais non lisible) -- **119**
  routines livrees l'utilisent, contre **3 456** pour `.AddAndCondition`. Les deux
  conviennent ; l'accumulation est la meme.

**Cas 2 -- SUPPRIMER un critere du standard.** Seulement si vous voulez qu'un critere
standard cesse de s'appliquer. Le standard n'accumule un critere que si son champ de
selection est renseigne : il suffit donc de **mettre ce champ a espaces avant** l'appel.

```diva
    <RecordSel>.<ChampAneutraliser> = ' '     ; son If devient faux
    Standard.Construire_Condition_Selection(nom, premier)
```

Et le critere lui-meme se declare en `Case` dans une surcharge `.dhsq`
(`<DictionarySql OverWrite=...>`) -- **pas** en SQL brut. Voir « Ne PAS injecter de SQL
brut » plus haut.

### Piloter un zoom standard -- le filtre est construit des l'entree

Un zoom **pilote** recoit de l'appelant un contexte qui restreint sa liste : `ZoomPar`, `Choix`,
`Choix2` de l'enregistrement de zoom, ou les champs de l'enregistrement d'echange du domaine
(`G3XZ` en gestion commerciale, `A5XZ`...), que le zoom recopie dans ses champs de selection. Le
standard **construit le filtre des l'entree**, dans `ZoomDebut` -- directement ou par
`Initialiser_Requete` --, avant que la surcharge reprenne la main : un critere pose **apres**
`Standard.ZoomDebut()` n'entre pas dans le premier affichage. La liste n'est filtree qu'au
prochain calcul du filtre (apres la saisie d'une cle), alors que le champ montre deja le critere.

Le poser **avant** l'appel standard ne suffit pas toujours : le standard remet parfois des
criteres a zero juste avant de construire le filtre (`Initialiser_Requete` du zoom article pose
`G7.Choix(1)`, `G7.Choix2(20)`, `G7.FamNo` et vide `ART_Sel`, `gttz000_sql.dhsp`).

La solution : une surcharge qui pilote le zoom et **remet le filtre en specifique** -- apres
l'appel standard, poser le critere, puis refaire l'appel qui construit le filtre :

```diva
; la surcharge inclut les declarations communes des zooms de son domaine (GTTCZ00.dhsp en
; gestion commerciale, A5TCZ000.dhsp...) : elles declarent ZOOM_SQL_CONDITION_NORMALE et _PILOTEE
Procedure ZoomDebut
BeginP
    Standard.ZoomDebut()                                  ; le standard a construit SON filtre
    If <RecZoom>.ZoomPar = '<MON_PILOTAGE>'
        <RecordSel>.<MonChamp> = <valeur imposee>         ; le critere du pilotage
        Construire_Condition_Selection(ZOOM_SQL_CONDITION_NORMALE, TRUE)   ; remettre le filtre
    EndIf
EndP
```

La procedure qui construit le filtre est **celle du zoom** : lire son module. Elle s'appelle
`Construire_Condition_Selection` dans 1 078 des 1 121 zooms SQL du standard qui ont un
`ZoomDebut` ; 19 l'ecrivent `Construire_ConditionSelection`, et 24 n'ont ni l'une ni l'autre.

C'est l'ordre du standard lui-meme : le zoom devise pose son critere pilote, puis construit son
filtre (`gttz047_sql.dhsp`, `ZoomDebut`). Pour un pilotage **ferme**, le standard construit en
plus une clause a part, `ZOOM_SQL_CONDITION_PILOTEE` (732 fichiers du standard la citent) : dans
`ZoomDebut`, en egalite stricte la ou la clause normale filtre en `Like` (`a5tz014_sql.dhsp`) ;
elle n'est pas retiree quand la clause normale est recalculee apres la saisie d'une cle. Une
surcharge de `Construire_Condition_Selection` traite alors les deux noms de clause.

> **Provenance.** Le piege est lu dans le source du standard (`gttz000_sql.dhsp`,
> `gttz047_sql.dhsp`) ; le geste -- refaire, apres `standard.ZoomDebut`, l'appel qui construit le
> filtre -- est observe dans une surcharge reelle, qui le fait en mode pilote (le critere y est
> pose par le standard lui-meme, a partir de `G3XZ`).
> Son effet a l'ecran n'a pas ete constate par nous, et l'exemple ci-dessus n'a pas ete compile.

---

## Un champ disponible ici, pas la -- `Erreur 27`

Un champ peut etre utilisable dans un `WHERE` **via l'alias d'une table jointe** et refuse
**via l'alias d'une autre table** du meme RecordSql -- alors que le champ existe bel et bien
dans le dictionnaire des **deux** tables physiques. Symptome :
`Erreur 27 : Champ <X> non trouve`.

**Ce n'est pas une anomalie.** La disponibilite d'un champ dans un `WHERE` ne depend pas de
son existence au dictionnaire, mais de la maniere dont **ce RecordSql-la** expose et joint
cette table : quels `Select` existent deja, quel alias porte quel synonyme. Deux tables
peuvent porter conceptuellement la meme donnee -- un numero de piece, par exemple -- sans
que les deux alias l'exposent.

**Ou regarder** : le **`.dhsq`** du RecordSql, sections `<From>` / `<Join>` et les `<Select>`
existants. C'est la source qui fait foi. Le graphe de connaissance n'en porte qu'une partie
(une vue `RecordSqlDef`, sa table `SELECTS_FROM`, ses jointures `LEFT_JOINS` / `USES_JOIN`, les
champs qu'elle selectionne `SELECTS_FIELD` -- la vue `Avenant` de `gtrsproj` n'y a aucun champ,
X.13, 2026-10-21), et si le module porteur est protege, son corps ne dira rien non plus
(cf. `overwrite-pattern.md`, section « Retrouver la signature d'une fonction protegee »).

**Le reflexe** : ne pas s'acharner a faire marcher l'alias qui refuse. Si un autre alias du
meme RecordSql expose le champ, l'utiliser ; sinon, **declarer un `Case` dans une surcharge
`.dhsq`**, ou la jointure et l'alias sont sous votre controle.

---

## Un lien `USING` aiguille par `SwitchSql` -- le record selecteur

Un RecordSql neuf joint une table par un lien `USING` du dictionnaire de jointures (`.dhsj`) du
**standard**, que personne n'a touche (issue #812).

**La cause** : le cas du lien, dans le `.dhsj`, aiguille par `SwitchSql T000.TabTyp(36)` -- le
dossier a lire depend du parametrage de la table. Le record du `SwitchSql` doit etre un record
**public du RecordSql appelant** (documentation : « Record etant obligatoirement un record
public ») ; le RecordSql ne le declare pas, et le compilateur ne le trouve qu'en lisant le `.dhsj`.

**Ou regarder** : le cas du lien dans le `.dhsj` -- ses `SwitchSql` nomment les records a declarer.

**Le reflexe** : declarer le record dans le RecordSql (`Public Record 'GTFDD.dhsd' T000`) --
pas toucher au `.dhsj`. `T000` est le plus frequent des 8 records selecteurs du standard ; le
validateur de `generating-recordsql` signale l'oubli avant la compilation (regle RSQ09, avec
la declaration a ecrire).

---

## Lire une colonne d'une table jointe -- `<Instance>.<Alias>_<Champ>`

Une colonne simple d'une jointure, ecrite `Alias.Champ` **sans `as`** dans le `<SELECT>`, se lit
en DIVA sous le nom **`<Instance>.<Alias>_<Champ>`** -- pas `<Instance>.<Champ>`, et pas sur un
autre record qui porterait un champ du meme nom (issue #188).

```
; garsgpa.dhsq, RecordSql ElemGPA : <SELECT> Article.Des ... <LeftJoin> Gtfdd.dhsd ART AS Article
RecordSql 'garsgpa.dhoq'  ElemGPA  rs_ElemGpa                    ; gattgpa100.dhsp:216
Gpa100ArbreAffaire.Libel80(4) = rs_ElemGpa.Article_Des          ; gattgpa100.dhsp:222
```

- Le prefixe d'alias separe deux colonnes de meme nom : `rs_ElemGpa.Affaire_Lib80` et
  `rs_ElemGpa.TypeArborescence_Lib80` (`gattgpa100.dhsp:219-220`).
- Avec `as NomUnique`, la colonne se lit `<Instance>.NomUnique` (documentation Divalto, page
  « Select » du chapitre RecordSql).
- Mesure : 1 687 lectures de cette forme dans 286 sources `.dhsp` du standard X.13, sur 607
  paires (alias de jointure, champ).

---

## Explorateur -- le masque lit le record de travail, pas la RecordSql

L'explorateur de pieces du standard (`gtttpceexp.dhsp`) affiche un **record de travail**,
`GTPCEEXP` (« Enregistrement ligne ») : les colonnes du masque y sont liees
(`donnee=gtpceexp,des,gtpceexp` dans `gteepceexp.dhsf`), pas a l'instance RecordSql qui lit les
lignes (`ExploLigVtl`, instance `LigneVentil`). Une colonne que vous ajoutez doit donc arriver dans
le record de travail : recopiez-la vous-meme, de l'instance RecordSql vers le record de travail,
dans un hook de chargement du module de traitement (#188).

Ajouter une colonne issue d'une table **deja jointe** touche quatre fichiers :

1. le dictionnaire : le champ receveur dans la zone reservee distributeur du record de travail
   (`UGtPceExp` pour `GtPceExp`) ;
2. la surcharge du `.dhsq` : la colonne dans le `<SELECT>`, sur l'alias deja joint
   (`Article.ZZ_MonChamp`) ;
3. la surcharge du module de traitement (`OverWrittenBy 'GTUTPCEEXP.dhop'`) : la recopie, dans le
   hook de chargement de la ligne -- `GTPCEEXP.ZZ_MonChamp = LigneVentil.Article_ZZ_MonChamp` ;
4. le masque : la colonne liee au record de travail (`donnee=gtpceexp,zz_monchamp,gtpceexp`).

Sur un alias que la requete de la liste joint deja (`Article` dans `ExploLigVtl`), la recopie ne
coute aucune lecture : la valeur arrive avec la ligne.

**Quel hook de chargement.** Aucune convention n'est fixee. Le module de traitement de
l'explorateur de pieces declare plusieurs hooks de chargement (`GTPCEEXP_ENT_`, `_MOUV_`, `_MVTL_`,
`_Ligne_`, `_Ventilation_Chargement_Av`, `GTPCEEXP_Chargement_Av`) ; celui de l'exemple du standard
est `GTPCEEXP_Ligne_Chargement_Av`, dont l'en-tete dit « Avant chargement d'une ligne de mouvement »
et « LigneVentil est en ligne ». Pour trouver le hook appele, lire le module de traitement de
l'explorateur : l'en-tete de chaque hook dit ce qu'il charge et, pour certains, quelle instance est
en ligne. Si le source du module n'est pas livre, son interface porte les memes en-tetes : skill
`searching-erp-sources`, `extract_dhop_protos.py` (section « Module livre sans source »).

### Criteres de selection et tri d'une colonne

Pour une liste quelconque, la documentation Ywpf (page « Evénements souris liés à l'objet
tableau ») distingue trois cas pour un clic dans un tableau. En saisie de masque (`XmeInput`), « le
point d'arrêt paramétré dans Xwin pour ce tableau est exécuté » et « la main est rendue au programme
appelant ». En consultation (`XmeConsult`, `XmeListConsult`), « le programme récupère le contrôle ».
En saisie de ligne (`XmeListInput`), les événements souris d'un tableau « sont normalement ignorés »,
sauf avec l'option « Arrêts en saisie de ligne ». Pour un clic sur un en-tete de colonne,
`Harmony.TabClic` vaut `LIST_CLICK_COLUMN_CONTROL` ; « XmeListConsultDefault ne traite pas cet
événement en standard », et le programme « peut par exemple le faire en effectuant un tri sur la
colonne cliquée ».

Dans l'explorateur de pieces, d'apres son source, `Gerer_Tri_ListeNumeroPiece`
(`gtttpceexp.dhsp:918`) pose le tri sur `ListeNumeroPiece` -- la liste des pieces, au niveau entete
(`GTRSPCE.dhoq`, `gtttpceexp.dhsp:44` et `:919`) -- par `OrderBy.RemoveOrder` / `OrderBy.AddOrder`
(`:973-974`), a partir des criteres de l'onglet tri (`GTSEL_Debut.Choix(11)` a `Choix(16)`,
`gttcpceexp.dhsp:131-136`), que `Recuperer_Nomchamps_Selon_Tri_Et_Activate_Col` (`:881`) traduit
d'un indice de tri en nom de champ, ou a partir d'un tri dynamique lu par des fonctions d'un module
livre sans source (`get_TriDynamique_Value`, `get_ChaineTriDynamique_Value`, `:934` et `:965`).
Aucun source livre de l'explorateur ne traite `LIST_CLICK_COLUMN_CONTROL`, et
aucun n'appelle `Gerer_Tri_ListeNumeroPiece` ni `Initialiser_ClausesWhere_ListeNumeroPiece` : ou le
clic sur un en-tete est traite, qui appelle ces procedures et si la requete est relancee, non lu.

**Un critere de selection vit dans un enregistrement de selection dedie, jamais sur l'instance des
colonnes du tableau.** L'explorateur de pieces lit ses criteres dans `GTSEL_Debut`, `GTSEL_Fin` et
`GTSEL_Msk` (`Initialiser_ClausesWhere_ListeNumeroPiece`, et les `Define` de `gttcpceexp.dhsp`),
sauf le filtre des pieces inter-agences, lu dans `GTPCE.Choix2(20)` (`gtttpceexp.dhsp:183`),
l'enregistrement d'echange de la piece ; un zoom SQL les lit dans `<Vue>_Sel`. La procedure qui pose les clauses lit la valeur de ces
variables au moment ou elle s'execute ; le moment ou elle est appelee n'est pas lu (#935).

**Ajouter un critere a l'explorateur** : un champ de l'enregistrement de selection, lie dans le
masque a `gtsel_debut` (et a `gtsel_fin` pour une fourchette), et sa clause posee dans la
surcharge de `Initialiser_ClausesWhere_ListeNumeroPiece`, sous un nom de condition distinct de
`EntetePiece` (commentaire du standard). Pour le champ, le standard prevoit dans `GtSel` une zone
reservee distributeur, `UGtSel` (200 octets) : c'est l'emplacement qu'il donne a un ajout, sans
l'imposer. Declarer un champ dans la zone `U<Table>` d'une table standard : skill
`managing-diva-dictionaries`,
[dhsd-surcharge-pattern.md](../../managing-diva-dictionaries/reference/dhsd-surcharge-pattern.md).

**Garder l'appel au standard.** `Initialiser_ClausesWhere_ListeNumeroPiece` n'est pas vide au
standard (`gtttpceexp.dhsp:143`) : elle pose les filtres sur la categorie de client et sur la
categorie de fournisseur, et celui des pieces inter-agences, reunis sous la condition `CATCOD`
(`gtttpceexp.dhsp:188`). Une surcharge qui ne rappelle pas
`Standard.Initialiser_ClausesWhere_ListeNumeroPiece` perd ces filtres, sans message (l'appel au
standard dans une surcharge : [overwrite-pattern.md](overwrite-pattern.md), « Pattern canonique de
surcharge de procedure »).

> **Provenance.** Lus dans le source du standard X.13 : le record de travail et ses liaisons
> (`gtttpceexp.dhsp`, `gteepceexp.dhsf`), les hooks de chargement et leurs en-tetes, le tri
> (`Gerer_Tri_ListeNumeroPiece`, `Recuperer_Nomchamps_Selon_Tri_Et_Activate_Col`), la lecture des
> criteres dans `GTSEL_*` (`gttcpceexp.dhsp`). Lues dans le dictionnaire `gtfdd.dhsd` du standard
> X.13, livre hors du repertoire des sources : les zones `UGtPceExp` et `UGtSel`. Lus dans
> l'interface des objets compiles (`extract_dhop_protos.py`) : celle de `gtttpceexp.dhop` porte les
> en-tetes des hooks ; celle du module livre sans source porte les fonctions du tri dynamique et ne
> montre pas les hooks qu'il appelle. Lu dans la documentation Ywpf : `LIST_CLICK_COLUMN_CONTROL`.
> Non lus : le chargement des lignes, le traitement du clic sur un en-tete, l'appel des procedures
> de tri et de clauses, la relance de la requete.
> Avec le chargement de toutes les pieces en une passe (`GTSEL_Debut.Choix(2) = 2`), l'onglet de
> tri est masque (`gtempce000.dhsf`) : le tri de colonne dans ce mode n'a pas ete verifie. Ni les
> quatre fichiers ni les exemples n'ont ete compiles.

---

## Reader -- lecture sequentielle (curseur)

```
1   ReaderId    L

ReaderOpen_MaTable(MonRS, ReaderId)
GT_ClearAllCondition(MonRS, true)
MonRS.Where.Equal_Code(valeurRecherche)
MonRS.OrderBy.Par_Code()

ReaderSelect_MaTable(MonRS, ReaderId)
Loop ReaderNext_MaTable(MonRS, ReaderId) = 0
    ; Traitement de chaque enregistrement
    If MonRS.Champ > valeurMax
        ExitLoop
    EndIf
EndLoop
ReaderClose_MaTable(MonRS, ReaderId)
```

### Sequence Reader

1. `ReaderOpen_Table(RS, &ReaderId)` -- ouvre un curseur
2. `GT_ClearAllCondition(RS, true)` -- nettoie les conditions
3. Ajouter Where / OrderBy
4. `ReaderSelect_Table(RS, ReaderId)` -- execute la requete
5. `Loop ReaderNext_Table(RS, ReaderId) = 0` -- iterer
6. `ReaderClose_Table(RS, ReaderId)` -- **fermer le curseur**

### Pieges Reader / ListMode

- **`GT_Reader_recordSql(...)` n'existe pas** en DIVA. Utiliser le pattern `ReaderOpen/Select/Next/Close_<Table>` ci-dessus (+ `AddAndCondition` / `AddCondition('Record', valCond)` pour les filtres).
- **`ListMode(id, mode, adrFct)` exige 3 parametres**, meme en mode FIFO (`mode = 0`). `GetAdressFunction(module, fonction, adresse)` rend l'adresse dans son 3e parametre -- son retour est un code, 0 = pas d'erreur (documentation « GetAdressFunction ») ; forme du standard (`gttm000.dhsp`, `EuroList_Create`) :
  ```diva
  GetAdressFunction(' ', "MaFonction", adrFct)
  ListMode(id, 0, adrFct)
  ```
- **Dans la boucle, l'instance du Reader porte la ligne courante.** `ReaderNext` la charge dans les
  champs de l'instance. Un `Init()` sur la **meme** instance, ou une recherche qui la recharge
  (`Select()`, `Select_<Nom>`, `Seek_<Nom>` -- page « Select » : « La méthode
  Select exécute la requête et renvoie la première ligne de résultat. »), remplace cette ligne,
  sans erreur : la suite du tour lit la ligne de la recherche (#967). Une recherche faite dans la
  boucle passe par une **instance dediee** : dans la boucle qui lit `Ventilation`, le standard
  cherche par `Seek_Ventilation(BlasVentilation, ...)` (`gttmwea000.dhsp`). Le skill
  `linting-diva-code` le signale (regle R12, un avertissement : une relecture de la meme ligne par
  sa propre cle n'en change pas).
- **`ListModify(id, article)` remplace l'element courant -- `ListMode` n'est pas une precondition.** L'element courant est celui que `ListNext`, `ListCurrent`, `ListSeek` ou `ListFind` vient de delivrer : la boucle `ListBegin` + `ListNext` + `ListModify` fonctionne sur une liste sans `ListMode` (le standard le fait sur une liste creee par `ListCreate`, ex. `cctmecr.dhsp`, comme sur une liste nommee obtenue par `ListGetId`, ex. `a5tcimpexp_sql.dhsp`). Deux pieges, aucun ne produit d'erreur (#789) :
  - **sans `ListMode`, la liste n'est pas retriee** : l'element modifie garde sa place, meme quand la valeur changee est celle qui sert a trier. Un ordre (d'impression, de traitement) inchange ne prouve donc pas que la modification a echoue. Pour un ordre qui suit les valeurs : `ListMode` (avec sa fonction de comparaison) **avant** les insertions, ou `ListSort(id, adrFct)` apres la passe de mise a jour -- le courant est alors indetermine, repartir de `ListBegin`.
  - **l'echec est silencieux** : `ListModify` rend `-1` (ticket invalide ou courant errone) sans arreter le programme ; tester ce retour. Apres `ListInsert` ou `ListSort` le courant est indetermine : se repositionner avant de modifier.

---

## Une ligne ou N lignes -- `Select` ou `Reader`

Le critere est le **nombre de lignes a traiter** :

| Besoin | API | Ligne trouvee quand |
|---|---|---|
| Savoir si une ligne existe, ou lire **la** ligne (par cle, ou la premiere d'un tri) | `Select_<Nom>(inst)` si cette fonction existe pour le RecordSql, sinon la methode generique `inst.Select()` | `= 0` pour la fonction ; `<> 0` pour la methode -- voir « Conventions de retour » |
| Traiter **chaque** ligne d'un resultat | `ReaderOpen` / `ReaderSelect` / `ReaderNext` / `ReaderClose` (ci-dessus) | `ReaderNext_<Nom>(...) = 0` |
| Savoir **combien** de lignes | `inst.GetCount()` | le nombre rendu |

**Pour une ligne, la fonction `Select_<Nom>(inst)` d'abord.** C'est la forme du standard (1 420
appels dans les sources livrees, contre 2 pour la methode) et du generateur d'objet metier. Elle
n'existe pas forcement pour un RecordSql maison : la chercher dans le projet ; absente, prendre
la methode generique `inst.Select()`. Attention a la convention : la fonction rend **0** quand la
ligne est trouvee, la methode rend **1** (documentation de `RecordSql.Select` : `0` = la requete
n'a pas retourne de ligne, `1` = pas d'erreur, toute autre erreur arrete le programme -- pour la
methode, `= 1`, `<> 0` et le test nu sont donc equivalents).

**Filtrer dans le `WHERE`, pas dans la boucle.** Un critere sur une colonne (actif, droit
d'acces...) s'ecrit en `Case` dans le `.dhsq` -- au besoin dans une surcharge -- et se pose par
`.Where.<Case>(...)` avant la lecture. Le tester en DIVA dans une boucle `Reader` lit des lignes
que le `WHERE` aurait ecartees, et enfouit le critere dans le code.

```diva
; A EVITER : parcourir pour trouver une ligne
ReaderOpen_MaVue(MonRS, ReaderId)
ReaderSelect_MaVue(MonRS, ReaderId)
Loop ReaderNext_MaVue(MonRS, ReaderId) = 0
    If MonRS.Actif = 1
        Trouve = 1
        ExitLoop
    EndIf
EndLoop
ReaderClose_MaVue(MonRS, ReaderId)

; PREFERER : le critere en Case dans le .dhsq, puis une lecture unitaire
GT_ClearAllCondition(MonRS, true)
MonRS.Where.Actifs()
MonRS.Where.AddCondition('Actifs')
If Select_MaVue(MonRS) = 0
    Trouve = 1
EndIf
```

Mesure sur les sources livrees du standard X.13 (4 506 `.dhsp`) : 1 207 appels `Select_<Nom>`
en condition `if`, dans 668 fichiers ; 794 boucles `Reader`, dont 9 s'interrompent par
`ExitLoop` ou `Break`. Le standard ne se sert presque jamais d'un `Reader` pour tester
l'existence d'une ligne.

---

## RecordSqlPtr -- pointeur generique

```
RecordSqlPtr  InstanceRS                ; pointeur : s'emploie ensuite comme un RecordSql

PtrRecordSql(RSNom, InstanceRS)         ; le pointe sur le RecordSql public de ce nom
```

Utile pour ecrire des fonctions generiques operant sur plusieurs types de RecordSql. Mesure sur
le standard X.13 : 116 `.dhsp` declarent un `RecordSqlPtr` ; `PtrRecordSql` y est appele 186
fois hors commentaire, dans 89 `.dhsp`, toujours le **nom** du RecordSql en premier et le
**pointeur** en second -- l'ordre de la page « PtrRecordSql » de la documentation Divalto (la
page « Pointeur de RecordSql » ecrit l'ordre inverse ; suivre le standard).

La documentation decrit aussi deux allocations d'instance, que les sources livrees du standard
X.13 n'appellent pas :

- `PtrRecordSqlNew (NomDictionnaire, NomRecordSql, PtrRecord)` (page « PtrRecordSqlNew ») : rend
  `0` sans erreur, `-1` en erreur d'allocation (message par `GetRecordSqlErrorMessage`), une
  autre valeur en erreur systeme ;
- la methode `RecordSql.DuplicateInstance (PtrRecord)` (page « DuplicateInstance ») ; l'instance
  se libere par `PtrRecordSqlFreeInstance`.

Leur signature est celle de la documentation ; aucun appel du standard n'en montre les arguments.

---

## Collate -- interclassement de RecordSql

> **Cette section ne recopie pas le manuel.** Elle porte uniquement ce que le manuel rend
> mal exploitable (l'ordre et l'optionalite des parametres, la forme du code) et un
> avertissement. **Ne PAS l'etendre de memoire** : les 5 fonctions vivent dans le module
> **`Ycollate.dhop`** et sont documentees au chapitre « Fonctions Collate » du manuel de
> reference, interrogeable via `get_native_keyword_doc` (`CollateOpen`,
> `CollateAddRecordSQL`, `CollateNext`, `CollateClose`, `CollateProgressBar`).
>
> **Pourquoi cet avertissement.** La version precedente de cette section etait **fausse sur
> trois points** parce qu'elle avait ete ecrite de memoire : signature a 2 parametres au lieu
> de 7, identifiant passe en parametre alors qu'il est la **valeur de retour**, et surtout
> aucune trace du mecanisme reel.

### Ce que `Collate` est vraiment

Pas une boucle de fusion ou l'on ecrit son traitement : un **moteur de ruptures pilote par
callbacks**. Pour **chaque** RecordSql, on declare trois procedures -- rupture de **debut**,
**detail**, rupture de **fin**. Le moteur lit la premiere ligne de chaque RecordSql, puis,
apres chaque `Detail`, avance le RecordSql concerne.

Les RecordSql peuvent etre **heterogenes** (instances de RecordSql differents) : *« la seule
obligation etant que le critere de tri des RecordSQL soit le meme »*.

> Avec **un seul** RecordSql dans la liste, `Collate` devient simplement une gestion de
> ruptures -- c'est un usage legitime et documente.

### La forme du code

```diva
1 idCollate L
1 idRs      L

idCollate = CollateOpen(<ProcFinInterclassement>)   ; l'ID est le RETOUR, pas un parametre

; ATTENTION : poser le tri (et le filtrage) AVANT d'ajouter -- CollateAddRecordSQL
; execute lui-meme le ReaderSelect et lit la premiere ligne.
RS1.OrderBy.Par_Code()
CollateAddRecordSQL(idCollate, "RS1", "Debut_T1", "Fin_T1", "Detail_T1", <FuncKey>)

RS2.OrderBy.Par_Code()                              ; MEME critere de tri
CollateAddRecordSQL(idCollate, "RS2", "Debut_T2", "Fin_T2", "Detail_T2", <FuncKey>)

Loop CollateNext(idCollate) <> H_EOF                ; sentinelle nommee : H_EOF
    ; rien a ecrire ici : le moteur appelle vos procedures Debut / Detail / Fin
Endloop

CollateClose(idCollate)
```

| Point | A retenir |
|---|---|
| `CollateOpen(EndProc)` | l'identifiant est la **valeur de retour** ; le parametre est une procedure de fin |
| `CollateAddRecordSQL(idCollate, Name, ProcBegin, ProcEnd, ProcDetail, FuncKey [, ModuleName])` | `Name` est le **nom du RecordSql public, sous forme de chaine** ; les quatre suivants sont des **noms de procedures/fonctions publiques** |
| Tri **avant** l'ajout | `CollateAddRecordSQL` execute le `ReaderSelect` et lit la 1re ligne |
| Meme critere de tri partout | c'est la **seule** obligation entre RecordSql heterogenes |
| `CollateNext` | rend `0` (normal) ou **`H_EOF`** (fin d'interclassement) -- tester `H_EOF`, la sentinelle nommee |
| `CollateProgressBar(idCollate, ProgressBar)` | barre de progression, souvent utile sur les gros volumes |

**Quand y penser** : le gain est important quand l'algorithme naif fait *un select par ligne
de la table principale*. L'exemple emblematique du manuel est le grand livre des stocks --
sans interclassement, 1 select sur les articles puis 3 selects par article.

---

## Paging -- lecture paginee

| Fonction | Role |
|----------|------|
| `GT_PagingReaderSelect_recordSql(RS, ReaderId, Offset, NB, EndFl)` | SELECT pagine |
| `GT_PagingReaderNext_recordSql(RS, ReaderId, Offset, Nb, EndFl)` | Next pagine |
| `GT_ReaderHasRows_recordSql(RS, ReaderId)` | Verifie si le reader a des lignes |

Le paging est utilise pour les affichages en grille avec chargement progressif.

---

## Conventions de retour -- l'inversion silencieuse

**Trois familles d'API de lecture cohabitent, et elles n'ont pas la meme convention de
retour.** Se tromper ne produit **aucune erreur** : le bloc s'execute quand la ligne n'est
**pas** trouvee, et inversement.

| Famille | Exemples | Succes (ligne trouvee) |
|---|---|---|
| Objet metier | `Give_<Entite>(...)`, `Find_T<nnn>(...)` | **`0`** |
| Wrappers generes | `Select_<Name>(...)`, `ReaderNext_<Name>(...)` | **`0`** |
| **Methodes d'instance** | `<inst>.Select()`, `<inst>.ReaderNext()` | **non-zero / vrai** |

```diva
; BON -- wrapper genere : 0 = on continue
Loop ReaderNext_gtrsart(RS, idReader) = 0
    ...
Endloop

; BON -- methode d'instance : non-zero = trouve
if MonRS.Select() <> 0
    ...
endif

; FAUX -- compile, et fait exactement l'inverse de ce qu'on croit
if MonRS.Select() = 0
    ; ce bloc s'execute quand AUCUNE ligne n'a ete trouvee
endif
```

### Pourquoi ce piege est particulierement traitre

Le reflexe `= 0` est **juste** dans les deux familles que l'on lit tout le temps, et **faux**
dans la troisieme -- que le standard n'utilise presque pas. Mesure sur le standard X.13
(routines livrees, corps protege exclus) :

| Forme | Routines | dont testees `= 0` |
|---|---|---|
| `ReaderNext_<Name>` (wrapper) | **642** | **628** (98 %) |
| `Select_<Name>` (wrapper) | **3 181** | -- |
| `<inst>.Select()` (methode) | **7** | **0** |
| `<inst>.ReaderNext()` (methode) | **0** | -- |

Autrement dit : **il n'y a quasiment aucun exemple dans le standard pour vous apprendre la
convention inverse.** Le reflexe se forme sur 3 800 occurrences de la forme wrapper, puis se
transpose a une methode d'instance ou il est faux -- et rien ne le contredit.

> **Regle de relecture** : des qu'on voit `.Select()` ou `.ReaderNext()` **sur une instance**
> (avec le point, sans suffixe `_<Name>`), le test correct est `<> 0` -- jamais `= 0`.

### Les formes reellement rencontrees dans le standard

Les 8 usages de `.Select()` des sources livrees du standard X.13 ont ete lus un par un -- **6 sont en commentaire**. Les formes
vivantes :

| Forme | Verdict |
|---|---|
| `if <inst>.Select()` | **test de verite nu**, sans comparaison -- correct ; dans les sources livrees, seulement en commentaire |
| `<inst>.Select() = SQL_RESULTOK` | correct, mais **voir l'avertissement ci-dessous** |
| `<inst>.Select() = 1` | correct (le tableau « Methodes Direct » donne 1=OK) -- vu en commentaire |
| `<inst>.Select() = 0` | **jamais** dans le standard, ni en commentaire |

> **`SQL_RESULTOK` n'est PAS une constante generale.** Elle vaut `1`, mais elle est
> declaree **localement, dans un seul source livre** du standard X.13 (`a5tcetl000.dhsp`,
> `Const SQL_RESULTOK = 1`), en portee `root` de son module. L'ecrire dans votre code sans la declarer donne
> `Erreur 99 : Mot inconnu`. Ne pas la reprendre par mimetisme apres l'avoir vue dans le
> standard -- **la forme portable est le test de verite nu, ou `<> 0`**.

---

## Methodes Direct -- operations unitaires

| Methode | Role | Retour |
|---------|------|--------|
| `Select()` | Execute la requete, renvoie la 1re ligne. Libere les ressources. | 1=OK, 0=echec |
| `Insert()` | Insere une nouvelle ligne dans la table de base (From). | ID SQL |
| `Update()` | Met a jour la ligne lue par `Select()`. | 1=OK |
| `Delete()` | Supprime la derniere ligne lue par `Select()`. | 1=OK |
| `GetCount()` | Nombre de lignes correspondant aux filtres. | Nombre |
| `DeleteWhere()` | Supprime toutes les lignes correspondant a la condition. | 1=OK, 0=echec |
| `UpdateWhere()` | Met a jour toutes les lignes correspondant a la condition, sans lecture prealable. Exige `InitForUpdateWhere()` avant l'assignation des champs (voir « Mettre a jour » ci-dessous). | 1=OK |
| `Init()` | Met l'enregistrement a espaces (page « Init » : « initialise un RecordSql à espaces »). Ce qu'il fait des conditions nommees n'est pas documente : les retirer a part (« Une condition nommee reste posee »). | -- |
| `InitForUpdateWhere()` | Remet les champs de l'instance a `$0` (documentation Divalto) ; **obligatoire avant `UpdateWhere`**, et les champs a mettre a jour s'assignent **apres** lui (#579). Existe aussi en fonction, prefixee par le domaine : `GT_InitForUpdateWhere(RS)`, `PV_InitForUpdateWhere(RS)` au standard. | -- |

### Methode d'instance ou fonction generee ?

Les deux formes coexistent et **compilent** toutes les deux :

```diva
RecordSql 'gtrstiers.dhoq' Client Client_loc   ; <fichier> <NomRecordSql> <instance>, sans numero de niveau

Client_loc.Update()                  ; methode d'instance
Update_Client(Client_loc, true)      ; fonction generee, avec le drapeau maj-CE
```

**Ne pas conclure qu'une methode d'instance n'existe pas parce qu'elle n'est pas
documentee** : la forme `<instance>.Update()` est valide. Elle a deja ete signalee a tort
comme a remplacer.

La fonction generee s'ecrit `Update_<Entite>(inst)` ou `Update_<Entite>(inst, majce)` : le
standard X.13 emploie les deux formes, 128 appels chacune (par exemple
`Update_FamAfrModele(FamAfrModele, true)`) ; la valeur prise sans second argument n'est ni
documentee ni mesuree.

### Mettre a jour -- la ligne lue, ou les lignes d'une condition

Deux formes, toutes deux employees par le standard X.13 : lire la ligne puis `Update` (236 appels),
et `UpdateWhere`, qui met a jour les lignes d'une condition sans les lire (32 appels).

```
; Ligne lue -- forme du standard, reservation comprise (a5tz800_sql.dhsp ; instance declaree
; dans la procedure ; deux lignes de condition nommee omises)
RecordSql "a5rscodetrait.dhoq" CodeTrait CodeTrait_loc
	CodeTrait_loc.where.PK(codetrait.Applic, codetrait.CodeTraitCod)
	if Res_mCodeTrait_Lock(codetrait.Dos, codetrait.Applic, codetrait.CodeTraitCod) = 0
		St = Select_CodeTrait(CodeTrait_loc)
		if St = 0
			Update_CodeTrait(CodeTrait_loc, false)
		endif
		Res_mCodeTrait_UnLock(codetrait.Dos, codetrait.Applic, codetrait.CodeTraitCod)
	endif

; Par condition -- l'assignation vient APRES InitForUpdateWhere, qui remet l'instance a $0
	Devis.Where.SrcId(EnteteId)
	Devis.InitForUpdateWhere()
	Devis.Geographie_ID = GeographieId
	Devis.UpdateWhere()
```

**La sequence de `UpdateWhere`** : `InitForUpdateWhere()` → assigner les champs a mettre a jour →
`UpdateWhere`. La documentation Divalto (page « InitForUpdateWhere ») : la methode « initialise un
RecordSql à $0 » et « n'est à utiliser qu'avec la méthode UpdateWhere » -- une assignation faite avant
elle est perdue (#579). Le `Where` se pose avant ou apres l'init : le standard X.13
appelle `InitForUpdateWhere` avant chacun de ses 32 `UpdateWhere` et assigne toujours les champs apres
lui ; il pose le `Where` avant l'init 29 fois, apres 2 fois (`cctmchkc8.dhsp`, `pvtmchkpvficsync.dhsp`) ;
le 32e (`gttmchkbexent.dhsp`) ne pose pas de `Where` dans la routine : il passe l'instance, avant
l'init, a une routine d'un module protege, dont le corps n'est pas lisible.
Le compilateur ne signale ni l'oubli de l'init ni l'assignation mal placee ; le skill
linting-diva-code signale l'oubli de l'init (regle R15).

---

## Transactions

```diva
1  idTrans  L

idTrans = TransactionGetId()
MonRecord.SetTransaction(idTrans)
; ... operations ...
TransactionCommit(idTrans)
; ou TransactionRollback(idTrans)
```

**Contrainte** : tous les RecordSql d'une meme transaction doivent utiliser la meme connexion.

| Fonction | Role | Retour |
|----------|------|--------|
| `TransactionGetId()` | Obtient un ID (pas de verrou) | 0=echec, sinon=ID |
| `RS.SetTransaction(idTrans)` | Affecte a une transaction | 0=OK |
| `TransactionCommit(idTrans)` | Valide | 0=OK |
| `TransactionRollback(idTrans)` | Annule | 0=OK |

---

## Fonctions utilitaires

### SqlSelect / DirectReader

Permet de composer une requete SQL par programme (jointures ajoutees dynamiquement).

```diva
TOTO.SqlSelect("JOIN TITI as TITI ON TITI.DOS = TOTO.DOS and TITI.NOM = TOTO.NOM")
idReader = TOTO.DirectReaderOpen()
idReader = TOTO.DirectReaderSelect(idReader)
Loop TOTO.DirectReaderNext(idReader) = 1
    Display TOTO.Nom
EndLoop
TOTO.DirectReaderClose(idReader)
```

### Autres fonctions

| Fonction | Role | Retour |
|----------|------|--------|
| `GetId()` | ID unique de la derniere ligne lue | ID |
| `GetInfo(commande, &resultat)` | Info sur le RecordSql (voir `zdiva.dhsp`) | 1=OK, 0=echec |
| `Exists()` | Ligne existe-t-elle ? (zoom uniquement) | 1=oui, 0=non |
| `ReadAgain(idReader, id)` | Relit une ligne par ID (zoom) | 1=OK, 0=supprimee |
| `Bind nom` | Peuple les records DIVA publics. **Uniquement avec RecordSql publics.** | — |
| `ReaderSelectDistinctValue(idReader, champ)` | SELECT DISTINCT TOP 200 sur un champ | 0=echec, sinon=ID |
| `ChangeTable(table, version)` | Remplace FROM par CHANGETABLE (BI) | 1=OK, 0=echec |

---

## Performance -- gros volumes

### ReaderOpen hors de la boucle

```diva
; MAUVAIS : ReaderSelect dans la boucle (ouverture/fermeture a chaque tour)
Do While COMPTE.ReaderNext(IdReaderCompte) <> 0
    IdReaderEcriture = ECRITURE.ReaderSelect()
    Do While ECRITURE.ReaderNext(IdReaderEcriture) <> 0
        ...
    Wend
Wend

; BON : ReaderOpen une seule fois
IdReaderEcriture = ECRITURE.ReaderOpen()
Do While COMPTE.ReaderNext(IdReaderCompte) <> 0
    ECRITURE.ReaderSelect(IdReaderEcriture)
    Do While ECRITURE.ReaderNext(IdReaderEcriture) <> 0
        ...
    Wend
Wend
ECRITURE.ReaderClose(IdReaderEcriture)
```

### Autres optimisations

- Sortir de la boucle : `Init()`, `Join.Deactivate('$ALL')`, `OrderBy.xxx()` invariants
- Affichage : `OpenTrace` / `Afficher_selection` au lieu de `XMEDISPV` a chaque iteration
- Profiling : `AnalyzeStart(200, 0)` + `AnalyzePause` pour generer un XPerf

### Resultats mesures

| Configuration | Temps | Aboutissement |
|--------------|-------|---------------|
| Code initial (ReaderSelect en boucle) | 5000s | Ne termine pas (memoire) |
| Optimisation affichage seul | 450s | Ne termine pas |
| Optimisation complete (ReaderOpen + affichage) | 396s | Termine sans erreur |

---

## Anti-pattern -- TmpRecordSql concurrent

En batch **multi-processus** (ex. `ProgramCall` lance N instances en parallele), `TmpRecordSql` peut declencher `Erreur SQL 300A` ("There is already an object named '<table>_<N>'") : le nom de table temporaire derive d'un identifiant (suffixe timestamp/SPID) qui peut se repeter entre processus proches. Le flag `KeepOnExit` aggrave le cas (table persistante apres crash -> blocage de l'execution suivante).

**Alternative recommandee** quand (a) le programme est appele par `ProgramCall` depuis plusieurs processus simultanes et (b) on passe une liste de cles : remplacer `TmpRecordSql` par le passage d'une **liste CSV via Ping**.

- Emetteur : construire une chaine CSV des cles (sans espaces, separateur `,`) et l'envoyer en un seul `Ping S` avant le `ProgramCall`.
- Recepteur : decoder avec `String(',', str, pos)` + `Mid` + `Length` + `repeat...until`.

Avantages : aucune ressource SQL partagee (zero collision), chaque processus est un silo memoire isole, et `Ping S` n'a pas de limite de taille pratique. Voir [tunnels.md](tunnels.md) pour Ping/PingReceive.

## Callbacks modules

Procedures appelees automatiquement par le framework lors des operations sur un RecordSql.
`XXXX` = le **nom du RecordSql** sur lequel porte l'operation, pas un prefixe de module :
`Facture_ReaderSelect_Av(&Facture)` (hook declare dans `rctt050_sql.dhsp`), ou `Facture` est le nom
que donne au RecordSql la macro `Define Declaration_Facture = RecordSql 'rcrsfac.dhoq' Facture`
(`rctcficsql.dhsp`) ; employee sans nom sous l'en-tete du hook (`Declaration_Facture`), la macro
declare le parametre `Facture`. Dans `RecordSql '<fichier>' <Nom> [<instance>]`, `<Nom>` est le nom
du RecordSql ; l'instance, facultative, se nomme a l'usage de la macro
(`Declaration_Facture RS_Facture`, `rctmchkr1.dhsp`). Dans `Seek_Effet` (`rctmchkr2.dhsp`,
ci-dessous), l'instance, declaree par `Declaration_Effet` seul, porte le nom du RecordSql ; le
standard declare aussi des instances d'un autre nom, comme `RS_Facture`. Quand l'instance porte un
autre nom, le prefixe reste le nom du RecordSql, pas celui de l'instance : avec
`Declaration_Facture RS_Facture`, le hook reste `Facture_ReaderSelect_Av`, et de meme pour les autres
hooks du lecteur de la meme table. Mesure au
standard X.13 : 18 des
20 declarations de hooks Reader (`_ReaderSelect_`, `_ReaderNext_`, `_ReaderUpdate_`,
`_ReaderDelete_`) portent le nom d'un RecordSql declare au pack, aucune un prefixe de module ; les
deux autres (`GPA_CalculPV_ReaderNext_Ap`) portent celui d'un traitement. Le nom du parametre est
libre (`VtlPiece_ReaderUpdate_Av(&Effet)`). Pour `Select`, le standard le dit en commentaire de
`Seek_Effet` (`rctmchkr2.dhsp`) : « Deux procedures externes sont appelees : "Effet_Select_Av" et
"Effet_Select_Ap" », `Effet` etant le nom du RecordSql et du parametre.

### Operations Reader

| Callback | Moment | Retour special |
|----------|--------|---------------|
| `XXXX_ReaderSelect_Av` | Avant execution SQL | |
| `XXXX_ReaderSelect_Ap` | Apres execution SQL | |
| `XXXX_ReaderNext_Av` | Avant lecture ligne suivante | |
| `XXXX_ReaderNext_Ap` | Apres lecture d'une ligne | `"I"` = skip, `"N"` = fin |
| `XXXX_ReaderUpdate_Av` | Avant reecriture ligne courante | |
| `XXXX_ReaderDelete_Av` | Avant suppression ligne courante | |

### Operations Direct

| Callback | Moment |
|----------|--------|
| `XXXX_Select_Av` | Avant execution SQL |
| `XXXX_Select_Ap` | Apres execution SQL |
| `XXXX_Insert_Av` | Avant insertion |
| `XXXX_Update_Av` | Avant reecriture |
| `XXXX_Delete_Av` | Avant suppression |

### Operations multi-enregistrements

| Callback | Moment |
|----------|--------|
| `XXXX_UpdateWhere_Av` | Avant reecriture multiple |
| `XXXX_DeleteWhere_Av` | Avant suppression multiple |
