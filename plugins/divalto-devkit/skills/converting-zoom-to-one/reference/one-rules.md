# Directives d'affichage ONE pour les masques de zoom — reference

ONE est le moteur d'affichage web/responsive de Divalto. Par defaut il agence les
objets automatiquement sur **deux colonnes** (principale a gauche, secondaire a
droite), les uns sous les autres. Adapter un zoom a ONE = **poser des directives
ONE** qui disent au moteur quoi mettre en avant et comment repartir les objets.

Ces directives vivent **dans l'attribut `noms`** des objets (jamais en ajoutant des
groupes).

**Source des chiffres de cette page** : scan de tous les `.dhsf` du pack standard X.13 (2443
masques, dont 189 portant une directive ONE sur 1133 zooms `type_masque=2`), recoupe sur les packs
X.7, X.9, X.11 et X.12. **Quand elles sont apparues** : entre X.7 et X.9 (X.7 : 2 `SFKMATRICE` dans
tout le pack ; X.9 : 385 `SFKALIGN`, 192 `SFKMATRICE`, 173 `SFKPOSITION*`, 16 masques avec
`PRINCIPALE_DIV_ONE`) ; `Header` a partir de X.11. Deux masques de reference qu'un partenaire peut
rejouer avec ses packs : `gtez031_sql` (0 directive en X.10, 1 en X.11, 16 en X.12) et `gtez000_sql`
(0 en X.7, 17 `SFKALIGN` en X.9).

> ⚠️ **L'adaptation ONE n'est PAS d'envelopper les champs dans des `[groupbox]`.**
> C'est une erreur. On pose des marqueurs `noms` sur les objets et on insere des
> **cadres invisibles** (`epaisseur=0`) portant des mots-cles SFK.

## L'attribut `noms` : une liste de jetons separes par `;`

`noms` peut contenir plusieurs jetons separes par `;` : le nom logique de l'objet
ET/OU un ou plusieurs mots-cles ONE. Exemples reels du standard X.13 :

```
noms="numbfa;PRINCIPALE_DIV_ONE"      ; champ numbfa, marque colonne principale
noms="PRINCIPALE_DIV_ONE;Header"      ; principal + remonte au header
noms="tiers;tierslg;bonexpe"          ; noms logiques multiples (pas de mot-cle ONE)
noms="sfkmatrice;devistravaux"        ; cadre matrice + nom logique
```

Le matching d'un mot-cle ONE se fait **sur les jetons, insensible a la casse**
(`SFKALIGN`, `sfkalign`, `SfkAlign` sont equivalents).

## Famille 1 — Marqueurs sur objets existants

Poses dans `noms` d'un `[champ]` ou `[champ_tableau]` existant.

| Mot-cle | Pose sur | Effet ONE |
|---------|----------|-----------|
| `PRINCIPALE_DIV_ONE` | **colonne de liste** : `champ_tableau` (94 dans X.13) ou `multi_choix_tableau` (4) ; **jamais un `champ` de fiche** (0) | designe l'objet **principal** (mis en avant). 1 par masque, 2 dans 6 masques. |
| `Header` | `champ` de la fiche (17 ; un seul cas sur `champ_tableau`) | remonte le champ dans la **zone header** du zoom (ex. code dossier, date de modif). |
| `tableau_diva` | -- | **une seule occurrence dans tout le standard** (`gteeedc001.dhsf`), placee dans le bloc `[param_onglet_page]` d'une page d'onglets, pas dans `[presentation]`. L'outil ne la pose pas : copier l'exemple du standard a la main. |

Pour ajouter un marqueur : on **ajoute le jeton** a `noms` (en le separant par `;` du
nom logique existant), sans supprimer ce dernier. Ex. `noms="dos"` → `noms="dos;Header"`.

## Famille 2 — Cadres invisibles de mise en page (`[cadre]`)

Un cadre invisible enveloppe **geometriquement** un bloc d'objets (par sa
`position` + `taille`) et porte le mot-cle SFK dans `noms`. Structure exacte du
standard (X.12 `gtez031`) :

```
 [cadre]
  [presentation]
   position=<lig>,<col>
   taille=<h>,<w>                      ; doit couvrir tous les objets du bloc
   noms="SFKPOSITIONLEFT"              ; le mot-cle ONE (casse libre)
   id=<id libre>
   wstyle="STD"
  [param_cadre]
   epaisseur=0                         ; <-- rend le cadre INVISIBLE
   wnom_couleurcadre="TRAIT_SIMPLE_NOIR"
   wnom_couleurfond="TRANS"            ; fond transparent (voir la note ci-dessous)
```

> Note : l'invisibilite vient de **`epaisseur=0`** (1453 cadres SFK sur 1453 dans X.13). Les cles
> ci-dessus sont celles de 1444 de ces cadres ; 8 portent en plus `options`, 1 porte `nature`.
> Reproduire la structure ci-dessus telle quelle.
>
> **Fond du cadre** : le standard X.13 met `TRANS` sur 1064 cadres SFK (73 %) et `STD` sur 391. Le ratio
> est le meme en X.9 et en X.11 et ne depend pas du mot-cle ; il vient d'une habitude par masque (145
> masques sur 173 n'utilisent qu'une seule valeur). L'outil ecrit `TRANS`. Effet visuel de `STD` : non
> verifie (le cadre a une epaisseur 0). Dans un masque dont les cadres sont deja en `STD`, garder la
> valeur du masque.

| Mot-cle | Effet ONE |
|---------|-----------|
| `SFKPOSITIONLEFT` | force le bloc encadre dans la **colonne principale (gauche)**. |
| `SFKPOSITIONRIGHT` | force le bloc encadre dans la **colonne secondaire (droite)**. |
| `SFKALIGN` | garde les objets encadres **sur une meme ligne**, repartis sur la largeur du parent (3 objets : 300 cadres ; 4 : 196 ; 5 a 13 : 123 ; sur 782). |
| `SFKMATRICE` | presente le bloc encadre **en tableau** ; les objets doivent etre deja alignes en grille. Cas du groupe : si le cadre contient un `[groupbox]` avec des objets dans son en-tete, ceux-ci deviennent les en-tetes de colonnes et le groupe est retire. |

Exemple de dosage reel : sur `gtez031_sql`, X.12 a ajoute **15 cadres** (6
`SFKPOSITIONLEFT`, 4 `SFKPOSITIONRIGHT`, 2 `SFKALIGN`, 3 `SFKMATRICE`) et 1 `PRINCIPALE_DIV_ONE`.
`SFKPOSITION*` enveloppe surtout des groupes « Informations generales » (36), « Creation » (19) et
« Derniere modification » (17). Creation **et** Derniere modification ne sont enveloppes ensemble que sur
17 pages sur les 993 qui portent les deux groupes (1,7 %). Un `SFKMATRICE` est aussi pose sur un
`groupbox` (1 cas).

**Ne pas systematiser** : 83 % des zooms X.13 (943 sur 1133) n'ont aucune directive et s'affichent avec
l'agencement automatique. Les directives se posent pour corriger un rendu, pas par principe.

## Le modele d'affichage ONE : deux colonnes

L'ecran fiche d'un zoom ONE = colonne principale (gauche) + secondaire (droite). La
moulinette choisit automatiquement la repartition selon le nombre d'objets/groupes.
`SFKPOSITIONLEFT/RIGHT` servent a forcer ce choix quand un objet important part du
mauvais cote ; `SFKALIGN`/`SFKMATRICE` structurent un bloc.

## SFKALIGN : le cas code/libelle

`SFKALIGN` est l'implementation ONE de la regle « un couple code/libelle doit rester
sur la meme ligne » : sans lui, ONE empile verticalement l'intitule, le code et leur
libelle. On enveloppe donc dans un cadre `SFKALIGN` **tous les objets d'une meme
ligne** a garder cote a cote.

**Ce que le standard fait vraiment** (782 cadres `SFKALIGN` de X.13, par nombre de champs englobes) :
0 champ : 68 ; 1 champ : 73 ; **2 champs : 459** ; 3 champs ou plus : 182. Composition la plus
frequente : intitule + code + libelle (`obj_texte` + 2 `champ`, 215). Seuls 148 cadres (19 %)
englobent un champ dont la `donnee` se lit comme un libelle (`g7,lib`, `*_lib*`, `*lib80`) : le
standard aligne donc **toute ligne de deux champs ou plus**, pas seulement code + libelle. Le plan
(`plan_one.py`) propose de meme toute ligne de 2 champs ou plus (4 objets au plus, sans
chevauchement) : le nom des champs (`_lib`, `_nom`, `_des`...) ne compte pas. Une simple ligne
intitule + un seul champ n'est que rarement alignee (9 %).

Pattern type du standard (X.9 `gtez000_sql`, ou SFKALIGN a ete introduit avec les
autres directives entre X.7 et X.9) : un cadre fin pleine largeur (`taille=10,~305`),
sur la ligne, qui enveloppe le triplet **`obj_texte` (intitule) + `champ` (code) +
`champ` (libelle)** :

```
[SFKALIGN] -> obj_texte "Statut" + champ statutcod + champ statutarticle_lib80
[SFKALIGN] -> obj_texte "Type"   + champ typeartcod + champ typeart_lib80
```

Reperage des candidats : les lignes (meme premiere coordonnee `position`) portant au moins
deux champs (`champ`, `multi_choix`, `case_a_cocher`...), par exemple un champ **code** et son
champ **libelle**, avec ou sans intitule. Un cadre `SFKALIGN` par ligne logique.

**Ce qui fait une zone en tableau** (`SFKMATRICE`, mesure X.13) : au moins 2 lignes consecutives d'un
meme groupe, de **meme disposition** (memes types d'objets, colonne par colonne, a 3 points pres),
portant chacune **au moins 2 champs**, avec **plus de 4 objets par ligne** ou un **champ indice sur
chaque ligne** dont l'indice varie (`t,nomcout,t,1`, `t,nomcout,t,2`...). Quand il adapte une telle
zone, le standard la met en `SFKMATRICE` 8 a 9 fois sur 10 (plus de 4 objets : 38 contre 9 en
`SFKALIGN` ; indice sur chaque ligne : 106 contre 10). Restent des lignes : les lignes empilees sans
ces signes (alignees aussi souvent que mises en matrice, 98 contre 73), l'indice present sur une
partie des lignes seulement (14 contre 10) et la pile d'intitules + **un** champ (matrice 4 fois sur
61, rien sinon). Le cadre englobe aussi la **ligne d'en-tetes** de
colonnes quand elle existe -- une ligne de textes seuls juste au-dessus, dans l'emprise de la grille
(137 `SFKMATRICE` sur 272 en ont une) -- et reste **dans** son groupe (6 cadres seulement englobent un
groupe entier : un groupe englobe peut etre retire de la page).

**Ce qui forme une ligne** (mesure X.13) :
- les objets d'**un meme groupe** : 779 cadres `SFKALIGN` sur 780 n'englobent que des objets d'un seul
  groupe (le plus interne qui les contient). Deux groupes cote a cote (Creation / Derniere
  modification) ne partagent jamais un cadre de ligne ;
- a la **meme hauteur, a un point pres** : sur les 597 cadres d'une seule ligne, 573 englobent des
  objets alignes exactement et 24 un intitule decale d'un point. Comparer les coordonnees exactes
  exclurait l'intitule ou couperait la ligne en deux. Exemple applique sur
`miez_procurage` p11 : lignes op+libelle, depot+libelle, emplacement+libelle.

## Images de header (rappel)

Une image destinee au header ONE se marque par l'option HMP `<DO_EntityPicture>` dans `options=` de
la `[presentation]` de l'objet image. La valeur **nomme l'entite** : le standard X.13 porte 15
occurrences dans 10 masques, toutes de la forme `options="<DO_EntityPicture>article$media"` (aussi
`client$media`, `fournisseur$media`, `dossiercourant$media`, `etb$media`, `prospect$media`,
`individu$media`, `artexterne$media`), jamais avec la valeur `1`. Objet porteur : `[bitmap_variable]`
dans 12 cas sur 13, un `[champ]` dans le dernier.

```
 [bitmap_variable]
  [presentation]
   position=224,240
   taille=57,71
   actionbitmap=reduire
   id=248
   options="<DO_EntityPicture>article$media"
```

## Sources

Le comportement des directives (cadre `SFKALIGN` : 4 objets sur une ligne, repartis sur la largeur du
cadre ; `SFKMATRICE` : objets alignes, groupe d'en-tete transforme en en-tetes de colonnes ;
`SFKPOSITIONLEFT/RIGHT` : forcer la colonne quand la moulinette repartit sur plusieurs colonnes ; image
de header) est decrit dans la documentation Divalto « Objets specifiques pour optimiser la
presentation » et ses sous-pages (Matrices, Aligner horizontalement, Positionnement dans la colonne de
gauche ou de droite, Images), ainsi que « Differentes presentations en fonction du nombre
d'objets/groupes ». Cette documentation donne le principe ; les **valeurs et les frequences** de ce
fichier sont mesurees sur les masques du pack standard X.13. Ou les deux divergent (limite de 4 objets
pour `SFKALIGN`, valeur `1` de l'option image), c'est la mesure qui est reportee ici.

## Cas des masques de surcharge (`*u.dhsf`)

Une surcharge herite du masque standard. Au re-merge avec la base de la version
cible, les directives ONE du standard reviennent automatiquement. Le travail manuel
porte sur les **champs ajoutes specifiquement** par la surcharge : aucun cadre du
standard ne les couvre, donc ils doivent en general etre **places dans un cadre**
(`SFKPOSITIONLEFT/RIGHT` pour les ranger dans une colonne, `SFKALIGN`/`SFKMATRICE`
pour structurer un bloc), ou integres a une zone SFK existante.

Pour identifier ces champs : comparer la surcharge a son snapshot de base voisin
`<stem>_base.dhsf` (les objets dont l'`id` est dans la surcharge mais pas dans la
base sont les ajouts specifiques). L'audit `audit_one.py` fait ce diff
automatiquement quand le `_base.dhsf` existe.

## Conseil de fiabilite

Pour ecrire un cadre ou un marqueur, **copier la structure d'un exemple du standard**
(meme version cible) plutot que de l'inventer. Le helper `apply_one_directive.py`
genere la structure exacte ci-dessus et ecrit en cp1252.
