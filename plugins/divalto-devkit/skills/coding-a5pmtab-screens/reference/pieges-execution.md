# A5PMTAB -- les pieges qui compilent

> **Pourquoi le compilateur ne les voit pas** : votre code n'appelle jamais une callback.
> A5PMTAB la resout lui-meme, a l'execution, par son nom (rien dans `Creer_Parametre` ni dans
> `AP_*_Tableaux` ne lui passe un nom de callback) : rien, a la compilation, ne confronte la
> declaration d'une callback a l'appel qu'en fait le moteur.
>
> **La regle generale** : quand un tableau A5PMTAB se comporte mal, verifier d'abord la
> **declaration des callbacks** -- leur forme, leur mode de passage, leur niveau -- contre le
> prototype, les extraits et le standard.

## 1. `Fperso` change la forme des callbacks appelees

**Le piege** : un ecran mono-tableau fonctionne avec des callbacks **non suffixees**. On
ajoute un second tableau et on reutilise les memes hooks.

**Ce qui se passe** : la forme que A5PMTAB appelle est decidee par **`Fperso`**, tableau par
tableau -- `Fperso = <vrai>` avec `Nom = '<X>'` fait appeler `DefProcInterro_<X>_*`, **qui ne
recoit pas `Id`**. Si la forme declaree n'est pas celle appelee, le compte de parametres ne
correspond plus.

**Le point qui manque a tout le monde** : **le suffixe ne s'invente pas, il se declare dans
`Nom=`.** Ecrire `DefProcInterro_MonTableau_Apres` sans avoir passe `Nom='MonTableau'` ne
produit rien -- A5PMTAB cherchera la forme non suffixee.

### Quand on ajoute un tableau : la convention suffixee

Donner au second tableau son `Fperso` et son `Nom='<X>'`, puis ecrire une serie
`DefProcInterro_<X>_*` **dediee**. Un ecran du standard fait exactement ca -- tableau principal
sans `Perso`, tableau imbrique avec.

> **Ce n'est PAS le nombre de tableaux qui commande.** Le croire est juste dans l'effet
> et faux dans la cause. Le nombre ne fait que correler.

Detail et catalogue : [callbacks-catalogue.md](callbacks-catalogue.md).

## 2. `Id` par adresse -- et le fichier de prototypes dit le contraire

**Le piege** : recopier la signature depuis `objet/proto_a5pmtab.dhsp`, qui ecrit
`DefProcInterro_Apres(Id)` **sans esperluette**.

**La realite** : `Id` est passe **par adresse**. La forme correcte est `(&Id)`.

```diva
; FAUX -- c'est pourtant la forme du fichier de prototypes
Function Int DefProcInterro_Apres(Id)
    1 Id  L

; BON -- forme des extraits de code et des ecrans du standard
Function Int DefProcInterro_Apres(&Id)
    1 Id  L
```

**Pourquoi c'est grave** : declarer un parametre par valeur quand l'appelant empile une
adresse fait **lire l'adresse comme une valeur**. Le code compile. Rien ne le signale.

**Ce que ca change dans votre facon de lire les fichiers Divalto** :
`proto_a5pmtab.dhsp` est fiable pour la **liste** des callbacks et leur **nombre** de
parametres -- pas pour leur **mode de passage**.

## 3. `1A` sur une declaration de parametre : un modificateur d'ALIGNEMENT

**Le piege** : ecrire `1A Sortie B = false` au lieu de `1 Sortie B = false`.

**Ce que `1A` signifie vraiment.** Ce n'est **pas** « un type adresse ou pointeur » -- c'est
le **niveau 1 avec forçage d'alignement**. Le manuel de reference l'ecrit :

> Diva verifie que les donnees de type **X et L** sont alignees sur des adresses paires. Les
> donnees de **niveau 1** et les enregistrements sont **automatiquement** alignes sur une
> adresse paire. L'alignement d'une **sous-donnee** sur une adresse paire est obtenu **en
> accolant un A au numero de niveau**.

Donc :

- `A` accole au niveau = **alignement sur adresse paire** ;
- il est destine aux **sous-donnees** (niveau 2 et au-dela) -- au niveau 1, l'alignement est
  **deja automatique** ;
- (au passage : `R` accole au niveau signifie **redefinition**, interdite au niveau 1).

**Ce qui rend le piege credible** : `1A` est **legitime** ailleurs dans les memes fichiers.
Le prototype ecrit `1A Retour X` -- un **local** de type `X`, ou l'alignement a un sens. On
voit donc `1A` a cote de `1` dans un fichier livre, sans indication de ce qui les distingue.

**La regle** : sur un parametre de callback, **reproduire exactement le niveau du prototype**.
Ne jamais ajouter `A` « pour faire comme la ligne du dessus ».

## 4. Le retour d'une callback, et la sortie du tableau

Le prototype d'une callback `DefProc*` a retour `Int` rend `0` :

```diva
    1 Retour  L = 0
beginf
    freturn (Retour)
endf
```

et le commentaire de l'extrait de code s'arrete sur une virgule :
`; 0 => A5PMTAB testera le parametre sortie,`. Le sens general d'un retour `0` ou `1` n'est
ecrit ni dans le prototype ni dans les extraits : ne pas le deduire de ce squelette.

### Sortir du tableau : deux voies

| Voie | Forme |
|---|---|
| depuis `ArretSpecifique` | positionner le parametre de sortie a `True` -> `AP_*_Tableaux` rend **4** |
| depuis n'importe quelle callback | **`AP_Finir_tableau(<id>)`** -- vu dans un `Defaut` livre, sur `Case K_ESCAPE` |

`AP_Finir_tableau` a un pendant, **`AP_Annule_Finir_Tableau`**. Les deux vivent dans le
module protege `a5pmtab` : appelables, corps non lisible.

## 5. L'aller-retour saisie <-> tableau : pas de `XmeNext`

**Ce que nous avons mesure** : sur les **56 routines** du standard qui appellent
`AP_Interroger_Tableaux` ou `AP_Saisir_Tableaux`, **ZERO** n'utilise `XmeNext`. Un motif qui
reprend la saisie de la page selection apres le tableau par
`XmeNext(Harmony.Retour, Harmony.Cplretour)` n'a donc **aucune base dans le standard**.

**Ce que fait le standard** quand le flux est a sens unique (selection -> tableau, sans
retour) : une boucle de saisie simple, sans drapeau et sans `XmeNext`.

```diva
XmeDispv(<masque>, <page>, XME_MODE_GOTO)
Loop <Saisie_de_la_page>(<masque>, <page>) <> 0
EndLoop
<lancement du traitement qui alimente et affiche le tableau>
XmeRet
```

## Recapitulatif

| # | Piege | La regle |
|---|---|---|
| 1 | `Fperso` / forme des callbacks | la forme declaree est celle que commande `Fperso` ; le suffixe est la valeur de `Nom=` |
| 2 | `Id` sans `&` (forme du prototype) | `&Id`, comme les extraits et les ecrans du standard |
| 3 | `1A` sur un parametre | le niveau du prototype, sans `A` ajoute |
| 4 | le retour d'une callback | son sens n'est pas ecrit dans les fichiers livres : ne pas le deduire du prototype |
| 5 | reprendre la saisie par `XmeNext` | le standard ne le fait jamais (0 des 56 routines) |

## Voir aussi

- [callbacks-catalogue.md](callbacks-catalogue.md) -- les signatures, et la regle du suffixe
- [invocation.md](invocation.md) -- `Creer_Parametre`, `AP_Interroger_Tableaux`, les options
- [keywords-verifies.json](keywords-verifies.json) -- le releve date, et les points non resolus
