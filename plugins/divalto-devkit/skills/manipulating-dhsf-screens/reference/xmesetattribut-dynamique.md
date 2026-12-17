# `XmeSetAttribut` -- modification dynamique des attributs d'un composant

## Contenu

- Pourquoi cette page
- Signature et principe
- Le couple `noms=<id_logique>` + `XmeSetAttribut("<id_logique>", ...)`
- Regle de groupement
- Liste des attributs `AN_*` modifiables
- Valeurs de visibilite `AV_*`
- Cas d'usage critique -- masquer un composant standard en surcharge
- Cas particuliers
- Reaffichage
- Variante tableau -- `XmeListSetAttribut` (nom de ligne d'abord), prerequis `RowInfo`, une ligne ne porte qu'un nom
- **Masquer une COLONNE de tableau** -- deux contextes a ne pas confondre
- **Trier ou viser une colonne que l'utilisateur ne voit pas** -- `fl_aff`, choix de l'utilisateur
- Sources

---

## Pourquoi cette page

La fonction DIVA `XmeSetAttribut(noms, attribut, valeur)` permet de **modifier dynamiquement (a l'execution)** l'apparence et le comportement d'un composant d'un masque -- visibilite, taille, couleur, bordure, etc. Elle est cruciale pour :

1. **Masquer proprement un composant standard** en surcharge masque (alternative a la suppression du bloc dans le `.dhsf` user)
2. **Conditionner l'UI** selon le profil utilisateur, le contexte metier, le mode d'appel
3. **Grouper des modifications** : un seul appel peut piloter plusieurs composants

Couple avec [dhsf-overwrite-pattern.md](dhsf-overwrite-pattern.md), c'est la mecanique runtime privilegiee pour ajuster un masque sans toucher a la structure statique du standard.

---

## Signature et principe

```diva
XmeSetAttribut(Nom_des_objets, Attribut, Valeur)
```

- `Nom_des_objets` : chaine. Identifiant logique declare dans la propriete `[presentation].noms=<id_logique>` d'un ou plusieurs composants.
- `Attribut` : constante `AN_<X>` (cf. liste ci-dessous) -- quel attribut modifier.
- `Valeur` : valeur cible -- soit constante symbolique (`AV_CACHE`, `AV_GRISE`, ...) soit valeur numerique selon l'attribut (taille, position, bitmap, ...).

La modification est **persistante** durant toute la duree de vie du programme, jusqu'a `XmeResetAttribut(noms, attribut)`.

Inverse : `XmeResetAttribut(noms, attribut)` annule la modification et restaure la valeur statique du masque.

---

## Le couple `noms=<id_logique>` + `XmeSetAttribut("<id_logique>", ...)`

Le mecanisme repose sur un **nom logique** declare dans le composant du `.dhsf` et consomme par le code DIVA :

```ini
 [champ]
  [presentation]
   position=27,55
   taille=9,20
   noms="Currencycod"            ; <-- nom logique : apres position/taille, avant id
   id=51
   colonnes_saisie=8
   wstyle="CHAMP_SAISI"
  [description]
   donnee=devise,currencycod,devise_sel
```

```diva
[diva]
...
Procedure ZoomDebut
BeginP
    Standard.ZoomDebut()
    switch g7.ZoomPar
        case C_Pilote_Creation
            Devise_Sel.CurrencyCod = G3XZ.CurrencyCod
            XmeSetAttribut("Currencycod", AN_VISIBILITE, AV_GRISE)
    endswitch
EndP
```

Au runtime, si le zoom Devise est appele en mode "creation pilotee", le champ id=51 est **grise** pour empecher la modification.

> **Ordre du filtre.** Le zoom Devise standard pose deja ce critere et grise ce champ dans son
> propre `ZoomDebut`, **avant** de construire son filtre (`gttz047_sql.dhsp`). Un critere pose
> **apres** `Standard.ZoomDebut()` arrive apres la construction du filtre : le premier affichage
> n'en tient pas compte tant que le filtre n'est pas reconstruit. Voir « Piloter un zoom
> standard » dans [recordsql-advanced.md](../../coding-diva-advanced/reference/recordsql-advanced.md).

**Cle de robustesse** : un composant sans `noms=` n'est pas modifiable via `XmeSetAttribut`. Pour piloter dynamiquement un composant, il faut **systematiquement** lui donner un `noms=`.

### Conventions

- Casse insensible (cf. [diva-case-sensitivity.md](diva-case-sensitivity.md))
- Separateur `;` pour multi-noms -- le seul que le standard emploie (12 002 fois, aucune virgule)
- Un meme composant peut avoir plusieurs noms (separes par `;`) -> appartenance a plusieurs "familles"
- Plusieurs composants peuvent partager le meme `noms=` -> ciblage groupe

---

## Regle de groupement

> **Plusieurs objets peuvent partager la MEME valeur de `noms=`**, ce qui permet de les masquer / griser / restaurer **tous en un seul appel `XmeSetAttribut`**. Reciproquement, un objet peut avoir plusieurs noms (separes par `;`) -> appartenance a plusieurs "familles" -> chaque famille suffit a le cibler. Poser un meme nom sur plusieurs objets existants d'une page : `dhsf_modify.py --action set-noms` (un appel, la liste des `id`).

Pattern typique : pour grouper visuellement un ensemble de composants lies fonctionnellement (champs d'un mode "creation rapide", options reservees admin, tous les champs d'un volet specifique), donner le **meme `noms=`** a tous, puis **un seul** `XmeSetAttribut` les pilote tous en lot.

Cette mecanique evite la duplication de code et est privilegiee pour les operations groupees.

### Granularite fine

Si deux composants pointent la meme donnee DIVA mais que seul l'un doit etre modifie dynamiquement, leur donner des `noms=` distincts (ou ne donner `noms=` qu'au composant cible). Exemple observe : sur `gtez047_sql.dhsf`, le champ `currencycod` id=51 (popup creation) a `noms="Currencycod"` ; le second champ `currencycod` id=47 (fiche detaillee) n'a PAS de `noms=` -> il n'est pas affecte par `XmeSetAttribut("Currencycod", ...)`.

---

## Liste des attributs `AN_*` modifiables

Constantes definies dans `Zdiva`, que le compilateur integre d'office en tete de chaque source -- aucun `Include` a ecrire (documentation Divalto, page « Zdiva ») :

### Position / taille

| Constante | Code | Effet |
|-----------|------|-------|
| `AN_POSITION_X` | 1 | Position horizontale |
| `AN_POSITION_Y` | 2 | Position verticale |
| `AN_TAILLE_X` | 3 | Largeur |
| `AN_TAILLE_Y` | 4 | Hauteur |
| `AN_TAILLE_SAISIE` | 30 | Taille de saisie d'un champ |

### Style

| Constante | Code | Effet |
|-----------|------|-------|
| `AN_POLICE` | 5 | Police |
| `AN_COULEUR` | 6 | Couleur du texte |
| `AN_COULEUR_FOND` | 7 | Couleur de fond |
| `AN_COULEUR_FOND_GROUPE` | 32 | Couleur de fond d'un groupe |
| `AN_BORDURE` | 8 | Bordure |
| `AN_STYLE` | 26 | Style global (regroupe POLICE+COULEUR_FOND+BORDURE) |
| `AN_EPAISSEUR` | 13 | Epaisseur de trait |
| `AN_ARRONDI` | 14 | Arrondi des coins |
| `AN_ANGLE` | 9 | Angle (rotation) |

### Texte

| Constante | Code | Effet |
|-----------|------|-------|
| `AN_TITRE` | 16 | Texte affiche |
| `AN_BULLE` | 19 | Texte d'info-bulle |
| `AN_CADRAGE_TEXTE` | 10 | Alignement du texte |
| `AN_CADRAGE_BOUTON` | 15 | Alignement bouton |
| `AN_CODE_PAGE` | 31 | Code page de l'affichage |
| `AN_LARGEUR_RICH_TEXT` | 18 | Largeur d'un rich-text |

### Image / bouton

| Constante | Code | Effet |
|-----------|------|-------|
| `AN_BITMAP` | 17 | Image (cf. composants bitmap_constante / bitmap_variable) |
| `AN_BOUTON` | 27 | Bouton (regroupe BITMAP + POLICE + BULLE + ...) |
| `AN_BITMAPS_ET_TITRE` | 28 | Combinaison image+titre |
| `AN_SURVOL_BITMAP` | 22 | Image au survol |
| `AN_SURVOL_CURSEUR` | 23 | Curseur au survol |
| `AN_SURVOL_SON` | 24 | Son au survol |
| `AN_CLIC_SON` | 25 | Son au clic |

### Saisie

| Constante | Code | Effet |
|-----------|------|-------|
| `AN_HALO_CHAMP_OBLIGATOIRE` | 33 | Halo "champ obligatoire" (`TRUE` / `FALSE`) -- attribut d'affichage seul, voir ci-dessous |
| `AN_TABLE_ASSOCIEE` | 34 | Table associee au champ |

> **`AN_HALO_CHAMP_OBLIGATOIRE` est un attribut d'affichage : il ne rend pas la saisie
> obligatoire.** `TRUE` dessine le halo sur un champ que le masque ne declare pas obligatoire ;
> c'est la facon de montrer une obligation **conditionnelle**, dont le test est fait par le
> programme (objet metier, point de traitement apres saisie). A l'inverse, il n'efface pas le
> halo d'un champ declare `obligatoire=oui` : cet attribut de masque vaut pour toutes les
> fiches, le programme ne peut pas le lever (documentation Divalto, page « XmeSetAttribut »).

### Visibilite (le plus important pour la surcharge)

| Constante | Code | Effet |
|-----------|------|-------|
| **`AN_VISIBILITE`** | **20** | **Cle pour cacher / griser / restaurer -- cf. valeurs ci-dessous** |

### Special

| Constante | Code | Effet |
|-----------|------|-------|
| `AN_TOUS_ATTRIBUTS` | 0 | Tous attributs (utilise par `XmeResetAttribut` pour tout restaurer) |

> **`AN_STYLE` et `AN_BOUTON`** sont des attributs composes. Regle "le dernier a gagne" en cas de modifs combinees (ex: `XmeSetAttribut("X", AN_STYLE, ...)` puis `XmeSetAttribut("X", AN_POLICE, ...)` -- la police prend priorite).

---

## Valeurs de visibilite `AV_*`

Constantes `AV_*` pour l'attribut `AN_VISIBILITE` :

| Constante | Code | Effet runtime |
|-----------|------|---------------|
| `AV_VISIBLE` | 0 | Visible et interactif (defaut) |
| `AV_GRISE` | 1 | Apparent mais non cliquable / saisissable |
| `AV_ILLISIBLE` | 2 | Objet illisible -- seulement pour un texte, un champ (hors champ cache) et un multi-choix (hors tableau), en affichage uniquement (documentation « XmeSetAttribut ») |
| `AV_CACHE` | 3 | N'apparait plus du tout a l'ecran |

### Restrictions par type

`AV_ILLISIBLE` n'est pas applicable a :

- Bitmaps (`bitmap_constante`, `bitmap_variable`)
- Cadres (`cadre`)
- Boutons
- Cases a cocher
- Multi-choix en saisie
- Groupes, groupes de radio-boutons
- Dans un tableau : arbre, multi-choix (meme en affichage)
- Onglets
- Radio-boutons
- Rich-text
- Champs caches

Pour ces types, seul `AV_ILLISIBLE` est exclu : `AV_VISIBLE`, `AV_GRISE` et `AV_CACHE` s'appliquent (documentation « XmeSetAttribut », attributs modifiables par type d'objet).

### Cas multi-choix

`AV_VISIBLE` / `AV_CACHE` peuvent etre appliques aux **choix individuels** d'un multi-choix (masquage selectif d'entrees d'une liste).

---

## Cas d'usage critique -- masquer un composant standard en surcharge

C'est la **bonne pratique** pour faire disparaitre un composant standard d'un masque en surcharge, **sans le supprimer du fichier**. Procedure :

### Etape 1 -- dans le `.dhsf` user

Poser le nom sur le composant standard a cacher, sans toucher au reste du bloc :
`dhsf_modify.py --action set-noms --params '{"page_numero": <page>, "ids": [42], "noms": "cache_<nom_logique>"}'`.
La ligne se place comme au standard -- apres `position`/`taille`, avant `id` -- et un nom deja
porte par l'objet est complete par `;` :

```ini
 [champ]
  [presentation]
   position=<y>,<x>
   taille=<h>,<l>
   noms="cache_<nom_logique>"          ; <-- nouveau nom logique
   id=42                               ; <-- id standard preserve
  [description]
   ...
```

L'id standard est preserve (l'unicite des ids dans le masque reste assuree).

### Etape 2 -- dans la section `[diva]` du `.dhsf` user (jamais `[diva_base]`, la copie du standard)

Au point de traitement approprie (avant_saisie_page, init_module, etc.), appeler :

```diva
XmeSetAttribut("cache_<nom_logique>", AN_VISIBILITE, AV_CACHE)
```

### Avantages vs suppression du bloc

- Le composant **reste present** dans le fichier -> coherence preservee avec l'evolution du standard. Le compagnon `_base.dhsf` peut detecter les divergences si le standard change.
- **Reactivable dynamiquement** : `XmeResetAttribut("cache_<nom_logique>", AN_VISIBILITE)` ou changement contextuel.
- **Conditionnable** : on peut masquer selon profil utilisateur, contexte metier, etc.
- **Pattern conforme** a la mecanique Divalto native (pas un hack).

Voir [dhsf-overwrite-pattern.md](dhsf-overwrite-pattern.md) pour le workflow complet de surcharge masque.

---

## Cas particuliers

### Objets reproduits plusieurs fois (offsets)

Si une page Xwin est affichee plusieurs fois avec differents offsets, concatener `$L$$C$` au nom dans le masque :

```ini
[champ]
[presentation]
noms="<nom_logique>$L$$C$"
```

Puis passer un nom forme avec les offsets au format `LLLCCC` (3 chiffres ligne + 3 chiffres colonne) :

```diva
XmeSetAttribut("<nom_logique>" & FormatNum(lig, 3) & FormatNum(col, 3), AN_VISIBILITE, AV_CACHE)
```

### Boutons de barre d'outils

Les boutons de barre d'outils **NE sont PAS** concernes par `XmeSetAttribut`. Pour les griser, utiliser :

```diva
XmeToolbarEnableButton(<id_bouton>, <oui_non>)
```

---

## Reaffichage

Apres `XmeSetAttribut`, l'objet n'est **pas automatiquement reaffiche** s'il est deja a l'ecran. Reaffichage automatique au retour d'une sequence de traitement, lors d'un `Xme(List)Next`, d'un `XmeRet` ou d'une entree clavier.

Sinon, forcer le reaffichage explicitement :

| Cas | Fonction |
|-----|----------|
| Reaffichage d'un masque "fiche" | `XmeDispv(<nom_masque>)` ou `XmeConsult(<nom_masque>)` |
| Reaffichage d'un masque "liste" | `XmeListDisplay(<nom_masque>)` ou `XmeListConsult(<nom_masque>)` |

---

## Variante tableau

Pour modifier les attributs d'une **ligne** d'un tableau, ou d'une cellule de cette ligne (et non
d'une colonne complete), utiliser :

```diva
XmeListSetAttribut(<nom_de_ligne>, <noms_objets>, <attribut>, <valeur>)
```

- **1er argument : le NOM DE LA LIGNE** (32 caracteres au plus), **jamais a espace** -- pour une
  colonne complete, c'est `XmeSetAttribut`.
- **2e argument : le ou les noms d'objets** (colonnes) ; **a espace, l'attribut s'applique a toutes
  les colonnes** de la ligne, meme a un objet sans `noms=`.
- `AN_COULEUR_FOND` attend le **nom d'une couleur de la feuille de styles**.

Mesure sur le standard : **329 appels**, tous a quatre arguments ; le 1er n'est **jamais** un
litteral a espace, le 2e l'est **171 fois** (toute la ligne).

### Prerequis : nommer la ligne

Nommer une ligne exige une **donnee de controle des lignes** sur le tableau (documentation) :

1. Dans le masque, sur le tableau : `var_controle=oui` dans `[presentation]` et
   `donnee=rowinfo,rowinfo,<instance>` dans `[description]` (enregistrement `RowInfo` du
   dictionnaire systeme `ddsys.dhsd`, declare `Public` dans le programme).
2. Le nom se pose dans `<instance>.NomLigne` **avant** l'ajout ou la modification de l'element
   (`XmeListAddEnd`, `XmeListModify`...) ; `NomLigne` a espace = ligne non nommee. Pour la ligne
   **en cours de saisie**, passer par `XmeListModifyRowName`.

Un meme nom peut etre porte par plusieurs lignes : l'appel vise toutes celles qui le portent. Le
standard le fait sur des listes alimentees **par programme**, hors Zoom SQL (`gttq602.dhsp` :
`NomLigne` pose avant `XmeListInsert` / `XmeListAddEnd`, puis
`XmeListSetAttribut("TOTAL", " ", AN_POLICE, ...)`) -- lu dans le source, non verifie a
l'execution.

### Une ligne ne porte qu'un seul nom -- verifier qu'il est libre

La documentation Ywpf (page `XmeListSetAttribut`) le dit : une ligne ne porte qu'un seul nom, la
ou un objet peut en porter plusieurs. Or des tableaux du standard se servent deja de
`RowInfo.NomLigne` pour **memoriser un etat** : sur un tableau a pointage, le programme y pose
`'MARQUE'` / `'NONMARQUE'` et le **teste par egalite stricte** pour effacer ou inverser le marquage
(ex. `gttq622_sql.dhsp`). Y ecrire un nom metier -- meme prolonge, `'MARQUE...'` -- ne fait rien
echouer a la colorisation : c'est **« Effacer le marquage »** qui cesse de fonctionner, loin de
la cause.

Avant d'affecter `RowInfo.NomLigne` sur un tableau du standard :

1. chercher `NomLigne` dans les sources livrees du programme et de ses modules ;
2. **ne pas conclure sur une absence** : le traitement peut vivre dans un programme protege, dont
   la source n'est pas livree. Dans le pack X.13, 26 objets compiles portent la valeur
   `'NONMARQUE'` ; 3 seulement ont leur source livree. Un tableau qui propose « Marquer » /
   « Effacer le marquage » a son nom de ligne deja pris.

Marquage visuel qui ne touche pas au nom de ligne : une colonne image (`[bitmap_variable_tab]`)
ajoutee au tableau, alimentee par un champ de la ligne qui recoit un nom de bitmap de la feuille de
styles (ou un nom de fichier) -- la documentation (« Objet Image variable ») le prevoit pour une
image placee dans un tableau (#865). Cf.
[composant-bitmap-variable.md](composant-bitmap-variable.md).
La couleur par `RowInfo.Selection` / `RowInfo.Couleur` n'est pas plus sure : la meme procedure
de `gttq622_sql.dhsp` lit aussi `RowInfo.Selection`.

### La ligne courante garde la couleur de selection

Ordre de priorite de la couleur de fond (documentation) : ligne **courante** -> couleur de la
selection ; ligne selectionnee ou marquee (`RowInfo.Selection`) -> `RowInfo.Couleur` /
`RowInfo.CoulSelec` ; puis `XmeListSetAttribut` ; puis `XmeSetAttribut` ; puis le masque.
**Une ligne coloree n'apparait pas dans sa couleur tant que le curseur est dessus.**

### Reaffichage et inverse

Le changement n'est pas toujours reaffiche tout de suite : `XmeListDisplay`, `XmeListConsult` ou
`XmeListInput` le forcent (exception : la ligne en cours de saisie, mise a jour au retour d'un
point d'arret ou de traitement).

`XmeListResetAttribut(<nom_de_ligne>, <noms_objets>, <attribut>)` est l'inverse ; ici un nom de
ligne a espace vise **toutes** les lignes.

Source : documentation Divalto, pages « XmeListSetAttribut » et « XmeListResetAttribut ».

---

## Masquer une COLONNE de tableau -- deux contextes a ne pas confondre

Masquer conditionnellement une **colonne entiere** ne se fait pas de la meme facon selon qui
pilote le tableau. Confondre les deux coute une demi-journee : le code ecrit compile, et **la
procedure n'est simplement jamais appelee**.

| Contexte | Comment obtenir l'identifiant du tableau | Ou brancher le traitement |
|---|---|---|
| **Zoom SQL** | `Zoom.Idtableau` | la procedure `ZoomEnteteTableau` du module de traitements |
| **Programme protege ou custom, hors Zoom SQL** | **`XmeListGetId(...)`** | un traitement « avant affichage » dans une **surcharge du masque** |

> **`ZoomEnteteTableau` n'est appelee que par le moteur Zoom SQL.** Un programme protege qui
> gere son propre tableau ne la declenche **jamais** -- l'implementer n'y produit aucun effet,
> et aucune erreur.

**Mesure sur le corpus du standard**, qui separe nettement les deux mondes :

| | |
|---|---|
| Programmes appelant `ZoomEnteteTableau` | **718** -- et **718 sur 718** portent le `z` de la convention de nommage des zooms |
| Programmes appelant `XmeListGetId` | **119**, dont **93 sans aucun `z`** dans leur nom |
| Programmes a `XmeListGetId` **sans** `Zoom.Idtableau` | **106 sur 119**, soit **89 %** |
| Programmes ou les deux mondes se croisent | **13** |

`Zoom.Idtableau` n'est pas disponible hors contexte Zoom SQL : c'est ce qui rend
`XmeListGetId` necessaire hors zoom. Dans un zoom, `XmeListGetId` s'emploie aussi, pour un
tableau autre que le principal, mais avec la cle de masque `Zoom.MsqEcran`, jamais `MZ.MeCle` :
voir
[zoom-vs-programme.md](../../coding-diva-advanced/reference/zoom-vs-programme.md) du skill
`coding-diva-advanced`.

### `XmeListGetId` prend QUATRE arguments

```
XmeListGetId(<cleMasque>, <n>, '<NomDuTableau>', <idRetourne>)
```

**Le nom du tableau est le 3e argument, pas le 1er.** Mesure sur **132 appels** du standard :
**131 en passent quatre** ; le 1er est une **cle de masque** (`MZ.*` 86 fois, `Zoom.*` 29,
`HQL.*` 9, `Harmony.*` 4), et le 3e est le nom du tableau -- litteral dans 108 cas.

> Ecrire `XmeListGetId('<NomDuTableau>')` produit une erreur de nombre de parametres.

### La colonne se designe par son NUMERO -- qu'on obtient par le nom de la donnee

```diva
XmeListGetColumn(<idTableau>, <noColonne>, <COLUMNINFO>)
; ... modifier le champ voulu de COLUMNINFO ...
XmeListSetColumn(<idTableau>, <noColonne>, <COLUMNINFO>)
```

Sur **103 appels** du standard, le 2e argument est **toujours un numero** -- 38 litteraux,
65 variables -- et **jamais un nom**. Ce numero est l'ordre de la colonne **defini dans Xwin**,
calcule a la compilation du masque : il ne bouge pas quand l'utilisateur deplace ses colonnes,
mais il **change silencieusement** si on reordonne les colonnes du masque.

**Ne pas l'ecrire en dur : le demander au runtime, par le nom de la donnee.**

```diva
NoCol = XmeListGetColumnNumberByName(<idTableau>, '<instance>', '<donnee>')
If NoCol <> 0
   XmeListGetColumn(<idTableau>, NoCol, COLUMNINFO)
   ; ...
EndIf
```

| Argument | |
|---|---|
| `<instance>` | l'instance de l'enregistrement qui porte la donnee. RecordSql **lie** (Bind) a un Record public : l'instance du **Record** ; **sans** Bind : celle du RecordSql |
| `<donnee>` | le mnemonique de la donnee au dictionnaire |
| 4e a 7e (facultatifs) | les indices d'une donnee tableau (`0` par defaut) |

> **La fonction rend 0** si la donnee n'est pas une colonne du tableau, ou si sa colonne est
> cachee ou illisible par `XmeSetAttribut` (une visibilite changee par `XmeListSetAttribut`
> laisse le numero intact). **Un 0 non teste ne leve aucune erreur** : il part dans
> `XmeListGetColumn`, dans une chaine de tri... Tester le 0 et choisir explicitement le
> comportement par defaut.

Le standard compare rarement ce resultat a 0 : **3 appels sur 150**, dans les douze lignes qui
suivent (par exemple `gatmgpa000.dhsp`, `If NumCol <> 0` juste apres l'appel).
`XmeListGetColumnNumber(<idTableau>, <sequence>)` fait la meme recherche a partir du point de
sequence de la donnee.

### Le champ a modifier

`COLUMNINFO` est un enregistrement du dictionnaire systeme `ddsys.dhsd`. Il porte **40 champs**,
dont deux qui touchent a l'affichage et **qu'il ne faut pas confondre** :

| Champ | |
|---|---|
| `Affichage` | celui que vise ce cas d'usage |
| `Visibilite` | **un autre champ**, distinct |

Les champs de `COLUMNINFO` que le standard emploie reellement sont d'un tout autre ordre :
`Libelle` (133 usages), `Nomdonnee` (49), `Bulle` (42), `Bitmap1` (25), `Indices` (5),
`Sequence` (1).

> **Le champ `Affichage` existe** -- verifie dans `ddsys.dhsd`. **Les valeurs a lui affecter ne
> sont pas etablies** : le standard ne l'emploie jamais (0 usage sur les **8 022** sources livrees
> du pack, `.dhsp`, `.dhsi`, `.dhsq`, `.dhsf`).

### La demarche, en contexte non-Zoom

1. Creer une **surcharge du masque** (`<base>u.dhsf`).
2. Y ajouter un traitement **« avant affichage »** sur la page qui porte le tableau.
3. Dans ce traitement, `XmeListGetId(<cleMasque>, <n>, '<NomDuTableau>', <id>)`.
4. `XmeListGetColumn(<id>, <noColonne>, <COLUMNINFO>)`, puis apres modification
   `XmeListSetColumn(<id>, <noColonne>, <COLUMNINFO>)`.

Les etapes **1 a 4 sont mesurees** sur le standard. Changer l'affichage de la colonne par
`COLUMNINFO.Affichage` ne l'est pas -- le standard ne le fait jamais : ce skill ne le propose pas.

---

## Trier ou viser une colonne que l'utilisateur ne voit pas

L'utilisateur **choisit les colonnes** qu'il voit (la roue en haut a droite du tableau). Le
masque ne fixe que l'etat de depart, par `fl_aff` dans `[param_colonne]` :

| `[param_colonne]` | Xwin, propriete « Affichage » | Au depart |
|---|---|---|
| aucune ligne `fl_aff` | Toujours | affichee, l'utilisateur ne peut pas la retirer |
| `fl_aff=oui` | Oui par defaut | affichee, l'utilisateur peut la retirer |
| `fl_aff=non` | Non par defaut | **non affichee** -- l'utilisateur peut l'ajouter |

Au standard, `fl_aff=non` est la valeur **la plus frequente** : **21 735** colonnes de tableau
sur **52 588**, et dans **499** masques sur **1 721** la majorite des colonnes est masquee au
depart.

**Ce que voit le developpeur n'est pas ce que voit l'utilisateur.** Le profil utilisateur de
Xwin porte l'option « Afficher toutes les colonnes des tableaux (a l'execution) » : un
programme lance depuis Xwin avec cette option affiche **toutes** les colonnes. Un tri ou un
traitement de colonne verifie ainsi peut ne rien faire chez l'utilisateur, sur le meme code.

Ce qu'on fait pour une colonne que vise un tri ou un traitement :

1. Une colonne qui sert de critere de tri **reste toujours affichee** : aucune ligne `fl_aff`
   (Xwin : « Toujours ») -- `fl_aff=oui` la laisse retirable par l'utilisateur.
   `dhsf_modify.py --action add-column` pose une colonne Toujours par defaut ; `fl_aff=non` la
   masque.
2. **Resoudre le numero par le nom au runtime** (`XmeListGetColumnNumberByName`, ci-dessus) et
   **tester 0**.
3. **Savoir si l'utilisateur voit la colonne** : `XmeListGetUserColumns(<idTableau>)` rend les
   numeros des colonnes affichees, separes par `;` (ex. `"1;2;3;6;13"`), dans l'ordre Xwin ;
   `XmeListGetUserOrderedColumns`, dans l'ordre choisi par l'utilisateur. **Elle ne s'appelle
   que si la page qui porte le tableau est la page courante.** Le standard s'en sert dans
   `gattgpa110.dhsp` (liste des colonnes visibles, numero par le nom, puis recherche du numero
   dans la liste).
4. **Tester avec l'option Xwin « Afficher toutes les colonnes » desactivee**, et avec la
   colonne retiree de la mise en page.

---

## Sources

Documentation officielle Divalto (repertoire `sys` de la racine Divalto du poste) :

- `<racine Divalto>/sys/ymeg.chm` -- manuel "Ywpf - Executeur de masque d'ecran"
  - `XmeSetAttribut.htm` -- signature complete, tableau attributs, exemples
  - `XmeResetAttribut.htm` -- annulation
  - `XmeListSetAttribut.htm` / `XmeListResetAttribut.htm` -- variantes tableau
  - `XmeListGetColumnNumberByName.htm` / `XmeListGetColumnNumber.htm` -- numero de colonne par nom / par sequence
  - `XmeListGetUserColumns.htm` / `XmeListGetUserOrderedColumns.htm` -- colonnes affichees par l'utilisateur
  - `Modificationdesattributsd_affichagedesobjets.htm` -- cas particuliers offsets
- `<racine Divalto>/sys/xwin-ecran.chm`
  - `Attributsdynamiques.htm` -- vue cote masque
  - `Visibilité_des_colonnes_d_un_tableau_en_exploitation.htm` -- `Affichage` Toujours / Oui / Non par defaut, option de profil Xwin
  - `Visibilité_des_onglets.htm` -- cas onglets
- `<racine Divalto>/sys/ymeg2.chm`
  - `Visibilité_d_un_groupe_d_onglets.htm` -- cas groupes d'onglets

Constantes `AN_*` et `AV_*` definies dans `Zdiva`, integre d'office par le compilateur (aucun `Include` a ecrire).
