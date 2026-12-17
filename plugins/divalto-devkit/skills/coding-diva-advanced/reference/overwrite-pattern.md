# Surcharge -- OverWrittenBy / OverWrite

> ## Regle d'or -- le nom de la surcharge se LIT, il ne se deduit pas
>
> Il est **ecrit dans le module standard lui-meme**, et une commande suffit :
>
> ```bash
> grep -i "OverWrittenBy" <module_standard>.dhsp      # modules (.dhsp)
> head -1 <recordsql_standard>.dhsq                   # RecordSql : dans la balise
> ```
>
> Sans ancrage `^` : l'attribut n'est pas toujours en debut de ligne, et sur un
> `.dhsq` il vit **dans la balise ouvrante**.
>
> Deduire le nom d'une convention fait perdre un aller-retour de compilation dans le
> meilleur cas. Dans le pire, le nom deduit est **deja pris par un autre developpement** :
> le renommage qui suit ecrase son travail, la compilation reste verte, et le defaut ne se
> voit pas.

## Contenu

- Principe
- Hierarchie de surcharge -- niveaux `u`, surchargeabilite **opt-in**, add-ons `AS alias`
- Declaration des procedures surchargees -- `Public` / `Private` / aucun modificateur
- Visibilite des declarations dans une surcharge (records, fichiers, RSQL, constantes)
- Pattern canonique de surcharge de procedure
- Visibilite et partage inter-module -- fonctions, puis donnees (`Public` / `Protected` / `Extern`)
- La declaration `Module` n'est **pas transitive**
- `PP` / `TT` : ce qui est surchargeable et ce qui ne l'est pas -- et quel `TT` : celui que nomme le choix de menu lance
- Retrouver la signature d'une fonction protegee
- Surcharge RecordSql
- Regles
- Advisory -- analyse d'impact avant surcharge (via diva-mcp)

---


Mecanisme de verticalisation : un module utilisateur surcharge les fonctions du module standard sans modifier le code original.

## Principe

```
; Module original (fichier standard) -- ici gttpce000.dhsp
OverWrittenBy 'GTUPCE000.dhop'    ; le nom est DECLARE ici, il ne se deduit pas
                                  ; (substitution t -> u : 99,4 % des modules)

; Module de surcharge (fichier utilisateur) -- gtupce000.dhsp
OverWrite 'GTTPCE000.dhop'

; Appeler la version originale depuis la surcharge
Standard.MaFonction(params)    ; Prefixe Standard.
```

## Hierarchie de surcharge -- deux familles, et c'est le TYPE DE FICHIER qui tranche

**Mesure sur le pack `v2026_erpX13_p223a`** (le X.13 livre) :

| Type | Fichiers | Declarent un `OverWrittenBy` | Forme |
|---|---|---|---|
| `.dhsp` (modules) | 4 541 | **4 193** | **substitution `t` -> `u`** : 4 168, soit **99,4 %** |
| `.dhsq` (RecordSql) | 267 | **267** | **suffixe `u`** : 267, soit **100 %** |

```
gttpce000.dhsp  ->  OverWrittenBy "GTUPCE000.dhop"     ; substitution -- 99,4 % des modules
gtrsart.dhsq    ->  overwrittenby="gtrsartu.dhoq"      ; suffixe -- 100 % des RecordSql
```

**La substitution remplace le `t` du prefixe par un `u`** : 18 prefixes de 3 lettres, tous
en `t` (`gtt` x1265, `a5t` x355, `wmt` x331, `rct` x306, `cct` x295, `ggt` x260...). Les
fichiers prefixes `ia_` decalent la meme regle de trois caracteres (`ia_cotmmes000` ->
`ia_coummes000`, 24 cas).

**Les 25 exceptions** sont des noms sans `t` a substituer : les `divaltouser<domaine>_sql`
(11), `divaltot`, `iat`, `qufdd`, `clientswdhub`, `clientswrest`, et quelques `ia_*` et
`rctztre*`. Elles prennent le suffixe `u`.

C'est la regle qu'applique deja `naming-diva-entities` : voir
[domain-prefixes.md](../../naming-diva-entities/reference/domain-prefixes.md), ou chaque
domaine porte son prefixe module (`gtt`) et son prefixe de surcharge (`gtu`).

> ### Trois graphies, et pourquoi ca compte
>
> L'attribut ne s'ecrit pas d'une seule facon. Sur les modules :
>
> ```
> OverWrittenBy 'GTUPCE000.dhop'      ; apostrophes        --   787 fichiers
> OverWrittenBy "A5UM000.dhop"        ; guillemets doubles -- 3 206 fichiers
> OverWrittenBy	A5UT500.dhop         ; tabulation, valeur nue --  202 fichiers
> ```
>
> Et sur les RecordSql il n'est pas sur sa propre ligne du tout : il est **dans la balise
> ouvrante**, avec l'une ou l'autre graphie de guillemet.
>
> ```
> <DictionarySql DefaultDictionary='GTFDD.DHSD' DataBase=DAV overwrittenby="gtrsartu.dhoq" ...>
> ```
>
> **Un `grep` qui ne connait qu'une graphie conclut a tort a une absence.** C'est arrive :
> une premiere mesure, ancree en debut de ligne et limitee aux apostrophes, voyait 787
> modules sur 4 193 et **zero** RecordSql -- et concluait que les RecordSql ne declaraient
> rien. Pour etablir une **inexistence**, enumerer les formes plutot que d'en essayer une.

> **Le niveau 2 (`uu`) n'est pas mesure ici.** Deux cibles en `uu` existent parmi les
> RecordSql du pack ; aucune regle generale n'en a ete tiree. Traiter un niveau 2 comme un
> niveau 1 : en lisant l'`OverWrittenBy` du fichier a surcharger.
## Declaration des procedures surchargees

### La surchargeabilite est **declaree par la base**, pas acquise

Un objet n'est pas surchargeable par defaut : la **base** doit l'annoncer. Pour un
dictionnaire de RecordSql, c'est l'attribut `OverWrittenBy` de la balise `<DictionarySql>`
qui le rend surchargeable ; sans lui, la surcharge est refusee. La reciproque `OverWrite`
declare, dans la surcharge, ce qu'elle surcharge -- et **l'objet surcharge doit etre present
pour compiler la surcharge**. A l'execution, en revanche, la presence de la surcharge est
**facultative**.

C'est ce principe d'**opt-in** qui explique l'erreur 106 sur les modules non surchargeables
(voir la section `PP` / `TT` plus bas).

> **Montee de version** : apres modification de la base -- nouvelle version ou service pack
> -- il est **vivement conseille de recompiler les dictionnaires de surcharge**. Certaines
> modifications de la base ne se manifestent qu'a **l'execution** si la surcharge n'a pas
> ete recompilee.

### Surcharges multiples (add-ons) : `Module ... AS alias`

Quand **plusieurs add-ons** surchargent le meme module, la declaration peut nommer l'add-on
et recevoir un **alias**, qui remplace ensuite le nom du module a l'appel :

```diva
Module addon1.modulegttmfic.dhop as addon1_modulegttmfic
Module addon2.modulegttmfic.dhop as addon2_modulegttmfic

; l'alias remplace le nom du module
addon2_modulegttmfic.gttmfic_Proc1()    ; Proc1 du module de l'add-on 2
```

Utile des qu'un partenaire livre un add-on destine a cohabiter avec d'autres.

### `Public`, `Private` ou rien : le qualificateur d'une surcharge

Dans une `.dhsp` `OverWrite`, une procedure qui surcharge une procedure publique du
standard **ne doit pas repeter `Public`** -- meme si la procedure d'origine le porte.
La visibilite est heritee du module standard. **Forme canonique : aucun modificateur.**

| Modificateur | Sens **documente** | Sur une surcharge |
|---|---|---|
| aucun | dans un module de surcharge : **c'est une surcharge** | **forme canonique.** Mesure : 141 surcharges prouvees d'un specifique reel, toutes sans modificateur |
| `Public` | la fonction est appelable depuis un autre module | **refuse** -- erreur compilateur 210 : « La fonction/procedure est une surcharge. Elle ne peut etre PUBLIC » |
| `Private` | **« cette fonction n'est PAS une surcharge »** -- et n'est pas publique. Ne peut se trouver que dans un **module de surcharge** | sert a declarer une fonction **neuve**, absente du module de base -- pas a surcharger. Voir la mise en garde ci-dessous |
| `Protected` | modificateur de **DONNEES**, pas de fonction (`HFile`, `HTmpFile`, `Record`, `RecordDiva`) | **hors sujet ici** : il ne peut pas preceder une `Procedure` ni une `Function` |

**La regle qui structure tout le reste** : *toute fonction d'un module de surcharge qui
n'est declaree **ni** `Public` **ni** `Private` est une fonction de surcharge.* C'est de la
que vient l'erreur 210 -- `Public` affirme « je suis une nouvelle fonction publique », ce qui
contredit le fait d'en surcharger une.

> **Correction 2026-08-28.** Les deux dernieres lignes de ce tableau disaient autre chose :
> `Private` y etait donne « non verifie » et `Protected` « inexistant en pratique, 0
> declaration mesuree ». Les deux etaient faux. `Private` est un mecanisme **documente**, et
> `Protected` n'avait 0 declaration que parce qu'on le cherchait **la ou il ne peut pas
> apparaitre** : ce n'est pas un modificateur de fonction.

### Mise en garde -- `Private` compile meme quand il ne devrait pas

Le compilateur ne verifie qu'une fonction non-`Private` est bien une surcharge **que si
l'option de profil « Verifier que les fonctions non private sont des surcharges » est a
oui**. Option desactivee : du code non conforme compile sans un mot. C'est pourquoi on
trouve du `Private` -- et son absence -- dans du specifique de production sans que rien
n'ait jamais proteste.

Deux consequences a connaitre, sans en faire une regle d'ecriture :

- **Asymetrie selon ce qu'on surcharge.** Pour une fonction **absente du code de base**, la
  regle s'inverse selon le support :

  | Support surcharge | Fonction absente de la base |
  |---|---|
  | **Masque** (`[diva]` d'un `.dhsf`) | doit etre **`Private`** |
  | **Traitement de dictionnaire** (bloc `[diva]` dans un `.dhsd`) | doit etre **`Public`** |

  **Le cas courant est celui du masque.** Le second est **rare et en voie d'abandon** :
  c'est du code DIVA place dans un bloc `[diva]` **a l'interieur d'un `.dhsd`**, sur le
  meme principe que dans un masque.

  > **Ne pas confondre avec le travail habituel sur un `.dhsd`.** Declarer une table, un
  > champ, un index -- ce que couvre le skill `managing-diva-dictionaries` -- n'a **rien a
  > voir** : ce sont des zones de declaration, pas du code, et cette regle de visibilite ne
  > s'y applique pas. Elle ne concerne que les rares `.dhsd` qui portent un bloc `[diva]`.

- **Piege de montee de version -- et sa sortie.** Vous ajoutez `Private Procedure ApresRead`
  parce qu'elle n'existe pas dans la base. Une version ulterieure de Divalto ajoute
  `Public Procedure ApresRead` au standard. La recompilation de votre surcharge **echoue** :
  la fonction `Private` est devenue, par homonymie, une surcharge -- et `Private` dit
  l'inverse. Rien ne l'annonce avant la montee de version.

  La correction ne consiste pas a bricoler le modificateur : **votre fonction est devenue
  une vraie surcharge**, il faut donc l'ecrire comme telle et chainer sur le standard.

  ```diva
  ; AVANT -- legitime tant que rien de ce nom n'existait dans la base
  Private Procedure ApresRead
  Beginp
      ; lecture des donnees complementaires
  Endp

  ; APRES la montee de version, le standard porte Public Procedure ApresRead
  Procedure ApresRead              ; plus de Private : c'est une surcharge
  Beginp
      Standard.ApresRead()         ; on chaine sur le nouveau code de base
      ; lecture des donnees complementaires
  Endp
  ```

  On retombe exactement sur le **pattern canonique** decrit plus haut -- `Standard.<proc>()`
  en premier, specifique ensuite.

```diva
; MAUVAIS -- erreur compilateur xwin7 #210
;   "La fonction/procedure ZoomAbandon est une surcharge.
;    Elle ne peut etre PUBLIC"
Public Procedure ZoomAbandon
BeginP
    ...
EndP

; BON -- la visibilite est heritee du standard
Procedure ZoomAbandon
BeginP
    ...
EndP
```

Verifier la declaration du standard (`Public Procedure ZoomAbandon` dans le module original) confirme la visibilite, mais ne pas la repeter dans la surcharge.

## Visibilite des declarations dans une surcharge

Les `Record`, fichiers, `RecordSql` et constantes utilises par une procedure surchargee **ne sont PAS herites** du module standard. Ils doivent etre **redeclares localement** au fichier de surcharge.

```diva
; Fichier standard : gttz040_sql.dhsp (pack X.13, lignes 7, 18 et 93) -- substitution t -> u
OverWrittenBy "GTUZ040_sql.dhop"
Public Record DDSYS.dhsd ZOOM

Public Procedure ZoomCreation
BeginP
    ...
EndP

; -----------------------------------------------------
; Fichier de surcharge, a ecrire : gtuz040_sql.dhsp (le nom que donne l'OverWrittenBy)
OverWrite 'GTTZ040_sql.dhop'

Public Record DDSYS.dhsd ZOOM   ; <-- OBLIGATOIRE : redeclaration locale
                                ;     sinon erreur compilateur xwin7 #99
                                ;     "Mot inconnu : Zoom"

Procedure ZoomCreation          ; <-- sans Public (cf. section precedente)
BeginP
    Standard.ZoomCreation()
    if Zoom.Ok = 'O'
        ; specifique
    endif
EndP
```

Regle : seules les `Procedure` / `Function` sont surchargees au sens runtime. Tout symbole non-procedural (record, file, RecordSql, constante, define) utilise dans le corps doit etre redeclare en haut de la `.dhsp` de surcharge, **identique a la declaration du standard**.

### Constantes : re-`Include` ou redeclaration locale minimale

Les constantes d'un `.dhsp` standard (ex `GTTC000.dhsp`) **ne sont pas heritees** dans une surcharge -- les y utiliser sans rien faire donne `Erreur 99 : Mot inconnu`. Une surcharge ne recoit **pas** les `Include` du module qu'elle surcharge : une constante vient d'un `Include` de son **propre** source (la pseudo-instruction `Include` « permet d'insérer un fichier source » -- documentation Divalto, page « Include »). Deux options :

1. **Re-`Include` explicitement** le `.dhsp` qui fournit les constantes, meme si le standard l'inclut deja.
2. **Redeclarer localement et minimalement** la seule constante manquante :
   ```diva
   Const C_PICOD_BL = 3   ; cf. gttcdav000.dhsp, inclus par GTTC000.dhsp -- redeclaration locale minimale
   ```

Exemple concret : une surcharge `OverWrite` qui ne declare que des `Module`, sans aucun `Include`, n'a aucune des constantes metier (`C_PICOD_BL`, `C_PICOD_CDE`...) -> declarer `Const C_PICOD_BL = 3` directement dans le `.dhsp` de surcharge. Ne pas chercher la correction dans les `[includes]` du `.dhps` : la documentation Divalto (page « L'arbre du projet ») dit que le dossier Includes d'un sous-projet « est automatiquement garni par la construction du sous-projet ».

### Record commun redeclare localement

Un `Record` commun (ex un parametrage via `<dico>.dhsd`) utilise dans un module qui n'inclut pas le `.dhsp` le fournissant doit etre redeclare localement, sinon `Erreur 31 : Signe egal attendu` :

```diva
Record "<dico>.dhsd" X LocX   ; redeclaration locale du Record commun
```

## Pattern canonique de surcharge de procedure

Trois regles, dans l'ordre :

1. **Par defaut, appeler `Standard.<proc>()`** -- meme si le standard est vide aujourd'hui ; ne pas l'appeler doit etre un remplacement voulu et dit. L'omettre cree une dette de compatibilite ascendante invisible : ca casse au prochain upgrade de pack si Divalto enrichit la procedure (cleanup, journalisation, validation metier).
2. **`Standard.<proc>()` en PREMIER**, code specifique ensuite. Le specifique observe l'etat post-standard et peut decider de ne pas s'executer si le standard a deja tranche (ex: standard a deja mis `Zoom.Ok = 'I'` -> ne pas afficher de pop-up de confirmation).
3. **Structurer en "tester l'acceptation"** (`if <flag> = 'O'`) plutot qu'en "tester le refus avec preturn". Un seul `if`/`endif` imbrique, branchement unique, plus lisible.

```diva
; Pattern canonique
Procedure ZoomSuppression
BeginP

    Standard.ZoomSuppression()

    if Zoom.Ok = 'O'                       ; le standard accepte la suppression
        if T013.Pay = 'FR'                 ; controle specifique (exemple)
            Zoom.Ok = 'N'                  ; on interdit, avec le message standard
        endif
    endif

EndP
```

A comparer au pattern "tester l'echec" (fonctionnellement equivalent mais moins lisible) :

```diva
Procedure ZoomSuppression
BeginP

    Standard.ZoomSuppression()

    if Zoom.Ok <> 'O'                      ; standard a refuse ('N' ou 'I')
        preturn                            ; sortie precoce 1
    endif

    if T013.Pay = 'FR'
        Zoom.Ok = 'N'
        preturn                            ; sortie precoce 2
    endif

EndP
```

Deux `preturn`, deux branches de sortie = code moins maintenable.

**Le pattern s'applique a toutes les procedures surchargees**, pas seulement aux `Zoom*` : modules de pieces (`Pre/PostInsert`, `Pre/PostUpdate`, `Pre/PostDelete`), tarification, calcul, etc. L'ordre "Standard puis specifique" + test du flag d'acceptation est la convention solide.

**En relecture**, une procedure surchargee qui n'appelle pas `Standard.<proc>()` est souvent un
oubli : a verifier et a signaler, sauf remplacement voulu et dit -- exemple, les filtres perdus de
l'explorateur de pieces ([recordsql-advanced.md](recordsql-advanced.md), section « Explorateur »).

> Note : la grille des flags de retour (`'O'`, `'N'`, `'I'`, `'C'`...) varie selon le hook, et un hook comme `ZoomAbandon`, execute apres l'abandon, ne se refuse pas. Voir [zoom-hooks-reference.md](zoom-hooks-reference.md) pour les codes par hook Zoom*.

## Visibilite et partage inter-module

Au-dela de la surcharge, le partage de symboles entre modules DIVA obeit a des regles strictes. Ce qui **ne marche pas** (confirme au compile) :

| Tentative | Erreur | A la place |
|-----------|--------|-----------|
| `Public Structure` contenant un champ type `S` (string variable) | 216 | Champs de type fixe uniquement ; passer les chaines en parametres individuels |
| `public 1 xxx L` (variable simple en `Public`) | 82 | `PUBLIC` doit etre suivi de `FILE`/`HFILE`/`RECORD`/`FUNCTION`/`PROCEDURE` |
| `module.Variable` (lire une variable d'un autre module) | 98 ("Fonction inconnue dans le module") | N'exposer que des `Public Function`/`Public Procedure` ; lire via un accesseur |
| `RecordDiva StructureType Var` local a une fonction d'un autre module | "table absente" | L'objet du module porte la definition d'une `Public Structure`, mais le programme ne l'emploie pas telle quelle : la redefinir chez soi, **apres** la ligne `Module` (avant, c'est l'`Erreur 93` -- skill `compiling-diva-projects`), ou passer les champs en parametres. La notation pointee `RecordDiva <module>.<Structure>` existe (page « RecordDiva ») mais n'est pas la forme a privilegier : un enregistrement public d'un module se redeclare avec sa declaration classique (skill `compiling-diva-projects`, Erreur 99, « Utiliser un enregistrement public declare dans un module ») |
| `XmeListGetPosition(<id>, <var L>)` | 142 | Le 2e parametre recoit l'adresse du courant **et l'etat** de la liste : ce n'est pas un `L`, il faut un **buffer alphanumerique** |

Regle pour les **fonctions** : n'exposer entre modules que des `Public Function` /
`Public Procedure`.

### Les DONNEES, elles, ont un mecanisme dedie : `Extern`

Le tableau ci-dessus dit ce qui ne marche pas pour exposer une **variable** ou une
**structure**. Il ne faut pas en conclure que tout doit passer en parametres : DIVA a un
mecanisme documente pour partager des **fichiers et enregistrements** entre modules.

| Modificateur | Ce que Diva alloue | Qui y accede |
|---|---|---|
| `Public` | une donnee **commune** | tous les modules et masques qui la declarent `Public`. Les enregistrements utilises dans un **masque** sont **toujours** publics |
| `Protected` | une instance **propre a chaque module** declarant | ce module, plus ceux qui declarent la meme donnee `Extern`. Un `Record` `Protected` ne peut **pas** etre affiche ni saisi dans un masque |
| `Extern` | **rien** -- aucune memoire | a l'appel, la donnee pointe sur l'instance `Public` ou `Protected` **du module appelant** |

Ces trois-la precedent une declaration `HFile`, `HTmpFile`, `Record` ou `RecordDiva` --
jamais une `Function` ni une `Procedure`.

Le patron : un module de service declare ses donnees `Extern` ; chaque appelant declare les
siennes `Protected` (instance isolee) ou `Public` (instance partagee). Le module de service
travaille alors sur les donnees **de son appelant courant**, sans les connaitre.

> Si une donnee `Extern` n'a jamais ete allouee par aucun module au moment de l'appel, elle
> est allouee en `Public` par le module appele.

### Une `Public` definie dans un module de surcharge exige sa declaration chez l'appelant

Le mecanisme `OverWrite` expose au **runtime** les symboles connus du module standard.
Mais la **compilation** d'un appelant resout contre l'interface des modules qu'il
declare. Une `Public Function` / `Public Procedure` definie **uniquement** dans le
module de surcharge (ici `GTUTPCE000`, substitution de `GTTTPCE000`) n'est donc pas
visible d'un appelant qui ne declare que le module standard :

```diva
; MAUVAIS -- chez l'appelant
Module "GTTTPCE000.dhop"        ; le module STANDARD seul
; ... appel d'une Public definie uniquement dans gtutpce000 -> ne compile pas (Erreur 99 : Mot inconnu, mesure)

; BON -- declarer AUSSI le module de surcharge
Module "GTTTPCE000.dhop"
Module "GTUTPCE000.dhop"        ; le module de SURCHARGE qui porte la nouvelle Public
```

Regle : **une nouvelle `Public` dans un module de surcharge, appelee ailleurs, exige la
declaration `Module "<u>.dhop"` chez chaque appelant.**

### Avant de renommer, deplacer ou supprimer une `Public`, recenser ses appelants

La resolution d'un appel inter-module est **figee a la compilation de l'appelant**.
Deplacer une `Public` d'un module a un autre, ou la supprimer, **ne casse pas la
compilation des modules modifies** : les appelants non recompiles continuent de
referencer l'ancien module, et la rupture n'apparait qu'a **l'execution**.

Pour un renommage, un essai de compilation (xwin7, X.13) montre ceci : un module et un
masque d'impression qui appelle sa `Public` depuis son `[diva]`, chacun dans son propre
projet. Le build du module, la `Public` renommee, rend 0 erreur : il ne signale pas le
masque qui appelle encore l'ancien nom, et ne le recompile pas -- l'objet compile du
masque reste celui d'avant. Recompiler le masque signale l'appel disparu :
`Erreur 99 : Mot inconnu`, a la ligne du `[diva]`, rapportee sur un fichier temporaire
et non sous le nom du masque.

Avant tout renommage, deplacement ou suppression d'une `Public` :

1. **Rechercher chaque nom dans tout le projet**, pas seulement dans son module
   d'origine : le code des modules (`.dhsp`) **et** la zone `[diva]` des masques ecran
   (`.dhsf`) et d'impression (`.dhsi`) -- le `[diva_base]` d'une surcharge est la copie
   du code standard. Ecarter les sauvegardes (`x.dhsp.bak`, repertoire `_back`). L'outil :
   `find_callers.py --symbol <nom>` du skill `searching-erp-sources`, sans plafond.
2. Recompiler **les appelants**, pas uniquement les modules touches -- masques compris.

> **Piege aggravant** : une `Public` exposee via `OverWrite` apparait, dans le message
> d'erreur runtime, comme appartenant au **module standard** (`gttz000_sql`) et non au
> module de surcharge qui la definit reellement. Le message oriente donc vers le mauvais
> fichier.

---

### Fonctions partagees dhsp + dhsf : deux formes au standard

Pour reutiliser des fonctions a la fois depuis un `.dhsp` ET depuis le `[diva]` d'un `.dhsf`, le standard X.13 livre deux formes :

- **le masque declare le module** : les fonctions sont `Public` dans le `.dhsp`, et le `[diva]` du masque declare `Module "<dhsp>.dhop"`. Mesure sur le pack : 77 masques declarent dans leur `[diva]` le module de meme nom (3e lettre `e` -> `t`), dont 71 masques de zoom ; 55 y appellent une de ses `Public`, dont 53 masques de zoom -- `ccez203_sql.dhsf` declare `Module "cctz203_sql.dhop"` (ligne 1154) et appelle `MajAffichage` (ligne 1196), `Public procedure` de `cctz203_sql.dhsp` (ligne 40) ;
- **un module tiers** (`.dhop`) declare par les deux consommateurs : `gttmzprjap.dhsp` porte les attributs du zoom Affaire ; `gttz500_sql.dhsp` (ligne 27) et le `[diva]` de `gtez500_sql.dhsf` (ligne 8833) declarent tous deux `Module "gttmzprjap.dhop"` et appellent sa `Public Procedure Maj_Attributs`.

Le module tiers se valide en harness multi-sources :
```
--sources <module_tiers>.dhsp <appelant>.dhsp
```
(le `.dhsp` appelant seul echoue, le `.dhop` tiers etant absent). Pour le harness multi-sources, voir le skill `compiling-diva-projects`.

## La declaration `Module` n'est **pas transitive**

Le reflexe venu d'autres ecosystemes -- ou les dependances se propagent -- ne s'applique
pas. La documentation est explicite : *un module qui veut utiliser une fonction/procedure
d'un module externe **doit declarer** le module externe par la declarative `Module`.*

**Chacun pour soi** : declarer un module A qui depend lui-meme de B ne donne **aucun** acces
aux publiques de B. Il faut declarer B aussi, dans **votre** source.

```diva
; MAUVAIS -- gttmpce depend de gtpmpce, mais ca ne se propage pas
Module "gttmpce.dhop"
; ... appel de Piece_Imprimer (definie dans gtpmpce) -> Erreur 99 : Mot inconnu

; BON -- declarer chaque module dont on appelle DIRECTEMENT une publique
Module "gttmpce.dhop"
Module "gtpmpce.dhop"
```

Le fait que `get_program_overview` montre `gtpmpce` dans les dependances de `gttmpce` ne
change rien : le graphe decrit les dependances **internes** du module, pas ce que **votre**
source a le droit d'appeler.

**Le cas inverse est encore plus net.** Un appelant reclamait `Mode_Lecture_Impression`
-- une `Public function int` de **`gttmpce`**, source livree -- en n'ayant declare que
`Module "gtpmpce.dhop"`. Or `gtpmpce` **ne declare meme pas** `gttmpce` : la dependance
n'existe que dans l'autre sens. Aucune transitivite, meme imaginaire, n'aurait pu le sauver.
Le programme du standard qui utilise les deux fonctions, `gttt545`, declare **les deux**.

**Regle operatoire** : une declaration `Module` par module dont vous appelez directement une
`Public`, etablie a partir du module qui **definit** la fonction -- jamais a partir de celui
qui a l'air proche.

**Corollaire pratique -- le module manquant n'est pas toujours greppable.** Les familles de
helpers generees (par exemple les helpers `RecordSql` d'un groupe `fic-sql` : effacement de
conditions, `Select_<instance>`) vivent dans un module **compile** dont la source n'est pas
dans l'arborescence standard livree. Symptome typique : les methodes `.Where.*` de
l'instance resolvent correctement, mais les helpers du groupe donnent `Erreur 99 : Mot
inconnu`. La recherche textuelle dans les sources ne trouvera rien -- c'est bien une
declaration `Module "<le .dhop>"` qui manque, pas un nom mal orthographie.

**Les deux blocs d'un masque surcharge.** Un `.dhsf`/`.dhsi` de surcharge porte **deux** blocs
de code -- `[diva] … [/diva]`, votre surcharge, et `[diva_base] … [/diva]`, la copie figee du
standard. Les `Module` dont **vos** procedures ont besoin se declarent dans `[diva]` ; ne
jamais ajouter une declaration dans `[diva_base]` : modifier la copie figee casse le diff de
surcharge. C'est aussi la regle de `converting-diva-lectures`, qui n'insere ses directives
`Module` que dans le bloc `[diva]` et le verifie sur chaque masque produit (sa page
`reference/regles.md`).

```diva
; [diva_base] -- copie du standard, INTOUCHABLE
Module "gttmpce.dhop"

; [diva] -- votre surcharge : declarer ce dont VOS procedures ont besoin
Module "gttmpce.dhop"
```

---

### Un enregistrement se declare dans le programme qui l'utilise

La non-transitivite ci-dessus porte sur les fonctions et les procedures. Pour les **donnees**,
la convention DIVA est que **chaque programme declare lui-meme l'enregistrement qu'il utilise** :

```diva
; chaque programme qui utilise l'enregistrement le declare LUI-MEME
Public Record 'GTFDD.dhsd' XZ G3XZ
```

Le manuel l'impose explicitement pour des enregistrements partages :

- Zoom SQL -- dans le module de traitements d'un zoom, l'enregistrement `Zoom` **doit**
  etre declare `Public` ; idem pour le `RecordSql` considere.
- Ywpf -- l'enregistrement `RowInfo` **doit** etre declare `Public` dans votre programme.

> **Mesure (X.13)** : **1 306 declarations** d'un enregistrement de type `XZ`, reparties sur
> **1 050 programmes**. La declaration locale n'est pas un contournement : c'est la norme.

Le mecanisme qui partage une donnee entre modules, c'est le trio `Public` / `Protected` /
`Extern` decrit plus haut.

> **Le meme message, plusieurs causes.** `Erreur 99 : Mot inconnu` ne dit pas laquelle : un
> **implicite actif** qui ne correspond pas au projet, l'**objet perime** d'un module compile
> par un autre projet, un **`Module` manquant** pour une fonction, un **enregistrement non
> declare** chez vous, ou une **constante d'`Include`** absente d'une surcharge. Le tri est dans
> le skill `compiling-diva-projects` (`reference/compilation-errors.md`) -- y aller **avant** de
> toucher au source : les deux premieres causes n'en relevent pas.

## `PP` / `TT` : ce qui est surchargeable et ce qui ne l'est pas

Convention de nommage **non documentee** mais massive dans le standard :

| Infixe | Role | Source livree ? | Surchargeable ? |
|---|---|---|---|
| `PP<nnn>` | **Programme Principal** | **non** | **non** -- `OverWrite` echoue en `Erreur 106 : Le module X.DHOP ne peut etre surcharge` |
| `TT<nnn>` | module de **Traitement** associe, **meme numero** | **oui** | **oui**, et il porte souvent des hooks prevus pour ca |

**Mesure sur le standard X.13** (via le graphe de connaissance) :

- **410** programmes `PP`, **399** programmes `TT` ;
- **392 des 410 `PP` (95,6 %) ont un `TT` de meme numero** -- quasi systematique, mais **pas
  absolu** : 18 exceptions. Verifier, ne pas presupposer ;
- **`PP` : 11 558 routines sur 11 558 sont protegees** (corps non livre) ;
- **`TT` : aucune sur 6 392** -- autrement dit `TT` **est** livre (ces deux comptes : X.13,
  2026-10-21 ; le releve precedent donnait 11 169 sur 11 169 et 40 sur 6 447).

La protection porte sur le **module compile entier**, pas sur une fonction precise : c'est
pour cela que l'erreur 106 parle du module et non de la procedure visee. C'est le pendant
du principe d'opt-in vu plus haut -- un `PP` ne se declare pas surchargeable.

### Ou aller quand la cible est un `PP`

Vers le `TT` de meme numero, qui porte tres souvent le point d'extension deja prevu :

- **301** modules `TT` portent au total **3305** hooks nommes `..._Av` / `..._Ap` (avant /
  apres) ;
- **2195 de ces hooks (66 %) ont un corps quasi vide** -- ils existent precisement pour
  qu'on y ajoute du specifique.

Exemple verifie : `Traitement_Validation_Av` et `Traitement_Validation_Ap` sont presents,
avec des corps de 4 a 5 lignes, dans de nombreux `TT`.

Le reflexe utile : **ne pas s'acharner sur le `PP`**. Chercher d'abord le hook vide du `TT`
de meme numero.

**Quel `TT` ? Celui que nomme le choix de menu lance, pas celui qu'on deduit du nom.** Un
traitement peut exister en deux variantes, historique et `_sql` (`gttt420` / `gttt420_sql`), et le
menu porter alors deux choix de meme libelle. Lire, **dans le menu du client**, le choix que
l'utilisateur lance : `ChoixActif` et `ChoixVisible` (1 = non, 2 = oui ; skill `reading-isam-files`,
structure M2), et le module de traitement que nomme sa zone `Echange` (sous-champ « Module de
traitement » :
[xmenuf-echange-zones.md](../../writing-isam-files/reference/xmenuf-echange-zones.md)). Puis
surcharger ce traitement-la. Mesure sur les menus livres du standard X.13 :

- sur 16 programmes doubles cites par un menu, **9 gardent un choix historique actif** -- 8 masques
  (`ChoixVisible` a 1), un actif et visible (`gtppres700`) ;
- « Impression des BL » (et les huit autres choix « Impression des ... » du menu livre
  `g3f.dhfi`) : le seul choix actif lance `GTPP420_SQL.dhop`, dont la zone `Echange` nomme
  `GTTT420_SQL.dhop` ; le choix `GTPP420.dhop`, qui nomme `GTTT420.dhop`, est inactif. Une
  surcharge de `gttt420` ne porte que sur le traitement que nomment les choix inactifs ; celui que
  nomme le choix actif est `gttt420_sql` (`OverWrittenBy "GTUT420_SQL.dhop"`) ;
- ne pas en tirer « toujours `_sql` » : `GTPP043_SQL.dhop` et `GTPP470_SQL.dhop` nomment un
  traitement historique (`gttt043`, `gttt470` n'ont pas de variante `_sql`).

> **Le menu du client n'est pas celui du standard.** La mesure ci-dessus vaut pour le menu livre.
> Un client peut avoir masque, reactive ou ajoute des choix : le signaler dans l'analyse, et lire
> son menu a lui avant de choisir le fichier de surcharge.

**Deux variantes, deux jeux de hooks.** Elles n'exposent pas les memes points d'accroche : sur les
12 traitements doubles du standard X.13, 37 des 135 hooks `_Av` / `_Ap` de la variante historique
n'existent pas dans la variante `_sql` (`ENT_AJOUT_TABLEAU_AV` est dans `gttt420`, pas dans
`gttt420_sql`). Reporter une surcharge d'une variante a l'autre n'est pas un renommage : verifier
que le hook existe, et ce qu'il recoit, dans la variante lancee.

Un hook du `TT` ne part que quand le `PP` l'appelle, et pas forcement dans tous les modes :
`ENT_Write_Av` ne part pas en modification d'une piece, `ENT_Principale_Rewrite_Av` pas en
creation. La carte de la saisie de piece : [points-accroche-piece.md](points-accroche-piece.md) ;
celle de l'impression : [points-accroche-impression-piece.md](points-accroche-impression-piece.md).

---

## Retrouver la signature d'une fonction protegee

Ecrire une surcharge ou un appel demande la signature exacte. Quand le corps n'est pas
livre, le graphe rend litteralement la chaine **« Programme protégé, non livré. »** a la
place du code -- mais **la liste des parametres y est** : la relation `HAS_PARAM` de la routine
donne chaque parametre avec sa position, son passage (`byval` / `byref`) et son type, meme pour
une routine protegee (verifie sur X.13 le 2026-10-21 : les 12 parametres de `Piece_Imprimer`).
La propriete `params_raw`, elle, n'en a que les noms.

**Recouper par un appelant livre.** Un appel depuis du code livre montre les arguments reels au
site d'appel. Exemple mesure : `Piece_Imprimer` est protegee, mais elle est appelee depuis
`gttt545.dhsp` / `Integration_BL_Ap` -- une routine `TT`, donc livree, dont le corps est
lisible -- avec 6 arguments.

**Dans l'autre sens, cette recette rend 0 ligne.** Quand un module protege appelle le point
d'accroche d'une ouverture, il n'y a pas d'appelant livre a lire : verifie au graphe X.13 le
2026-11-03 sur `Bb_chargement_ap` (declare vide dans `ggtt003.dhsp`), dont les six appelants sont
dans `ggpp003` et `ggpp004`. Garder alors les appelants proteges : la requete est dans la meme
page de `querying-diva-graph` (section 4, « Le sens inverse »), et la demarche hors graphe dans le
skill `searching-erp-sources`, section « Module livre sans source ».

Marche a suivre (les deux requetes) : voir
[mcp-query-pitfalls.md](../../querying-diva-graph/reference/mcp-query-pitfalls.md), section 4,
dans le skill `querying-diva-graph`.

---

## Surcharge RecordSql

```xml
; Dans le .dhsq d'origine -- premiere ligne de gtrsart.dhsq (pack X.13)
<DictionarySql DefaultDictionary='GTFDD.DHSD' DataBase=DAV overwrittenby="gtrsartu.dhoq" ...>
```

La surcharge se declare sur le **dictionnaire de RecordSql**, pas sur une vue : la page
« OverWrite - OverWrittenBy » de la documentation Divalto (chapitre « RecordSql », section
« Surcharge des RecordSql ») place les deux parametres -- est une surcharge, est surcharge --
dans la balise `<DictionarySql>`. Aucune balise `<RecordSql ...>` du pack ne porte
`overwrittenby`.

Convention de nommage : `gtrsart.dhoq` → `gtrsartu.dhoq` → `gtrsartuu.dhoq`

> **Verifie.** Les **267** `.dhsq` du pack `v2026_erpX13_p223a` declarent un
> `overwrittenby`, et **tous les 267 en suffixe `u`** -- `gtrsart.dhsq` porte litteralement
> `overwrittenby="gtrsartu.dhoq"`. L'attribut est **dans la balise ouvrante**
> `<DictionarySql ...>`, pas sur une ligne a lui : c'est pourquoi un `grep` ancre en debut
> de ligne n'en trouve aucun.

La surcharge RecordSql ne fait que ce que la documentation Divalto autorise expressement (page
« Surcharge d'un RecordSql », chapitre « RecordSql » : « Tout ce qui n'est pas expressément
autorisé est interdit »). Elle peut **ajouter** :
- des `Public Record`, des champs au `<SELECT>`, des jointures (et le `BIND` de ces seules tables ajoutees) ;
- des criteres de selection (`<WHERE>` / `<HAVING>`) et de tri (`<ORDERBY>`) ; a un critere existant, des
  conditions liees aux siennes par un ET, des criteres de tri mineurs, des dependances.

Elle peut aussi **modifier** :
- remplacer integralement un critere de selection declare public dans le standard -- le mot cle
  `Standard` y reprend la condition d'origine ; un critere declare `Private` ne se modifie pas ;
- changer le libelle d'un critere de selection ou de tri ;
- reprendre une jointure existante -- sa table et son alias du standard -- pour lui ajouter des noms,
  des dependances et des `ColumnNames`, sans changer sa condition.

**Important** : hors de ces reprises, repeter ce que le standard declare deja provoque des erreurs explicites au compile. Voir la doc dediee du skill `generating-recordsql` : [dhsq-overwrite-pattern.md](../../generating-recordsql/reference/dhsq-overwrite-pattern.md) pour les 9 interdits empiriques, le pattern delta correct, et la convention de rattachement via groupe `[communs]`.

## Regles

- **Ne jamais modifier le module standard** -- toujours surcharger
- Le fichier surcharge doit etre dans le meme sous-projet (ou un sous-projet de surcharge dedie)
- `Standard.` est le seul moyen d'appeler la version originale depuis la surcharge
- Le nom de la surcharge **se lit dans `OverWrittenBy`**, il ne se deduit pas (cf. la regle d'or en tete). La casse suit le fichier standard : majuscule dans le `OverWrittenBy`, minuscule dans le nom de fichier
- Pas de modificateur de visibilite sur la procedure surchargee -- **`Public` est refuse**
  (erreur 210) ; l'absence de modificateur EST ce qui la designe comme surcharge
- Declarer, dans **son propre** source, **chaque** module dont on appelle directement une
  publique : la declaration `Module` n'est pas transitive
- Ne pas s'acharner sur un `PP<nnn>` (non livre, non surchargeable) -- chercher le hook du
  `TT<nnn>` de meme numero, ou plutot du traitement que nomme le choix de menu lance chez le client
- Redeclarer localement tout symbole non-procedural utilise (records, fichiers, RSQL, constantes)
- Appeler `Standard.<proc>()` par defaut, en premier, et structurer le test sur le flag d'acceptation ; ne pas l'appeler doit etre un remplacement voulu et dit

---

## Advisory -- analyse d'impact avant surcharge (via diva-mcp)

> **Graphe de la version du projet, non bloquant**. Toujours croiser avec le code du workspace avant decision -- le graphe est une aide a la decouverte, pas une validation. Ne jamais utiliser ces resultats comme garde-fou.

Avant de surcharger un module (zoom, mchk, recordsql), il est utile d'identifier **qui depend deja** des exports publics du module. Le graphe `diva-mcp` permet des explorations rapides.

### Reutilisateurs d'une procedure / fonction publique

Typiquement utile pour mchk (`Get_TABLE_Record`, `Check_TABLE`, `Initialize_*_New` sont tres reutilises).

```cypher
// Nombre de reutilisateurs d'une procedure/fonction publique (hors fichier d'origine), appels
// statiques. Une routine est un noeud Routine (`file` = son fichier ; le `name` garde sa casse).
MATCH (proc:Routine)
WHERE toLower(proc.name) = toLower($nom_procedure) AND proc.visibility = 'public'
OPTIONAL MATCH (proc)<-[c:CALLS]-(caller:Routine)
  WHERE c.mode = 'static' AND caller.file <> proc.file
WITH proc, count(DISTINCT caller) AS nb_callers_externes,
     collect(DISTINCT caller.file) AS programmes
RETURN proc.file AS module_source, proc.name AS procedure,
       nb_callers_externes, programmes[..15] AS sample_programs
ORDER BY nb_callers_externes DESC;
```

Verifie sur X.13 (2026-10-21) : `GT_Get_CheckObject_Data` (`gttmchk000.dhsp`) a 411 appelants
statiques hors de son fichier. Les appels `xmt` et `dynamic` sont d'autres modes de `CALLS`.

L'agregat est tranche **apres** le `WITH` : `collect(...)[..15]` dans le `WITH` rend `null` sur ce moteur
(`querying-diva-graph/reference/mcp-query-pitfalls.md`, section 5.5).

### RecordSql deja utilises dans le standard

Utile pour mesurer qui consomme une vue avant de la surcharger. La surcharge se declare par
**fichier**, pas par vue : l'attribut `overwrittenby` de `<DictionarySql>`, en tete du `.dhsq`,
nomme le fichier de surcharge, et le graphe le porte sur le fichier de vues :
`RecordSqlFile.overwritten_by` (`a5rsaction` -> `a5rsactionu.dhoq`, X.13, 2026-10-21). Pour un
**module** `.dhsp`, le graphe courant ne porte pas l'objet de surcharge declare : aucune propriete
de `File` ne le nomme ; il se lit dans la directive `OverWrittenBy` du source.

```cypher
// Les RecordSql declares par un fichier : vue (name) et instance (instance)
MATCH (f:File {key: $cle_fichier})-[:CONTAINS]->(rec:Record)
WHERE rec.kind = 'recordsql'
RETURN f.name AS fichier, rec.name AS vue, rec.instance AS instance LIMIT 50;

// Pour un RecordSql donne, quels fichiers le declarent (Record -> DEFINED_BY -> RecordSqlDef).
// La vue est `RecordSqlDef.name`, dans sa casse (`Avenant`) : comparer en minuscules ;
// l'instance est `Record.instance` (`AffaireAvenant` pour la vue `Avenant`).
MATCH (d:RecordSqlDef)
WHERE toLower(d.name) = toLower($nom_vue)
MATCH (d)<-[:DEFINED_BY]-(rec:Record)
RETURN DISTINCT rec.file AS program, rec.instance AS instance, d.dhsq_file AS query_file LIMIT 30;
```

Verifie sur X.13 (2026-10-21) : `$cle_fichier` = `'File:gttz502_sql.dhsp'` rend la vue `Avenant`
(instances `AffaireAvenant`, `AffaireAvenant_sel`) ; `$nom_vue` = `'Avenant'` rend 11 declarations,
toutes du fichier de vues `gtrsproj`.

### Impact "en amont" d'une surcharge de zoom

Les procedures `Zoom*` (ZoomDebut, ZoomCreation, ...) ne sont typiquement pas appelees par du code applicatif mais par le framework via hook. En revanche, les **constantes de zoom** (numeros) et les **libelles exposes** sont tres consommes.

```cypher
// Constantes declarees dans un zoom. Le graphe ne porte pas leur visibilite (pas de
// propriete de visibilite sur Constant) : la lire dans la declaration du source.
MATCH (f:File {key: $cle_zoom})-[:CONTAINS]->(c:Constant)
RETURN c.name, c.value, c.line ORDER BY c.line;

// Defines declarees dans le mchk associe au zoom
MATCH (f:File {key: $cle_mchk})-[:CONTAINS]->(d:Define)
RETURN d.name, d.line ORDER BY d.line;
```

La cle d'un fichier est `File:` suivi de son nom en minuscules, extension comprise
(`'File:gttz502_sql.dhsp'`), passee entiere : une expression dans `{key: ...}` ne trouve rien.
Verifie sur X.13 (2026-10-21) : `C_Pilote_ParAffaire` (`gttz502_sql.dhsp`, ligne 41) ;
`PRJAVT_FieldNames_Min` (`gttmchkprjavt.dhsp`, ligne 37). Dans un programme protege, la valeur
d'une constante n'est pas livree.

### Bonnes pratiques advisory

- Lancer ces requetes **avant** de decider de la portee de la surcharge (standard, standard + uU, ou uniquement uU).
- Reflechir a la compatibilite ascendante : une surcharge qui change la signature d'une fonction publique peut casser tous les reutilisateurs identifies.
- **Ne pas bloquer sur ces chiffres** -- croiser avec le standard de la version du client si la surcharge vise le code actuel (grep dans le filesystem standard, inspection SQL).
