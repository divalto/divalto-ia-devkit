# Structure d'un masque d'impression `.dhsi`

Un masque d'impression (un « imprimé », une édition : facture, bordereau, bon) est un fichier
texte ISO-8859-1 + CRLF, comme un masque écran `.dhsf`, mais sa structure est différente : il
n'a **pas de `[page]`**, il est fait de **blocs**, et ses tableaux rattachent leurs objets par
identifiant. Le skill écran `manipulating-dhsf-screens` ne le lit pas (il n'y voit aucun objet).

> **Sources de cette page.** Les chiffres sont mesurés sur les 811 masques d'impression du
> standard X.13 (pack 223a, mesure du 2026-11-02 rejouée avec `scripts/dhsi_parser.py`, complétée
> le 2026-11-05 avec `scripts/dhsi_inventory.py`). Le sens
> des propriétés vient de la documentation Divalto, citée par le titre de sa page (« Bloc »,
> « Objet Rich-Edit », « Constituants d'un objet Tableau »). Ce qui n'est que mesuré est dit
> comme tel : une fréquence au standard n'est pas une règle du moteur d'impression. Les comptes
> de blocs et d'objets, que citent aussi les fiches de composants, sont consignés dans le relevé
> daté [mesures-corpus.json](mesures-corpus.json).

## 1. Les sections

| Section | Rôle | Au standard |
|---|---|---|
| ligne 1 | en-tête `;>xwin4obj imprimante ...` (un masque écran porte `;>xwin4obj 7.0`) | 811 / 811 |
| `[masque]` | propriétés du masque : `taille_ligne`, `taille_colonne`, `nombre_lignes`, `feuille_style`, `dernier_id`, `dernier_id_page`, `diva_init`... ; sous-section `[adresses]` | 811 / 811 |
| `[enregistrements]` | les instances lues par les objets ; forme mesurée de ses 6 299 lignes : `"<fichier>",<2e champ>,<enregistrement>,<instance>,<5e champ>[,<6e champ>]` -- une espace d'indentation, en minuscules, six champs (5 994 lignes) ou cinq (305), le 2e champ vide dans 5 598 lignes | 811 / 811 |
| `[bloc]` | un bloc et, à sa suite, ses objets | 13 374 blocs |
| `[diva]` ... `[/diva]` | le code propre du masque (procédures appelées par les blocs) | 811 / 811 |
| `[diva_base]` ... `[/diva]` | la copie du code standard dans une surcharge ; vide au standard (810 sur 810) | 810 / 811 |

Aucun des 811 masques d'impression ne porte de `[page]` ; aucun des 2 438 masques écran ne porte
de `[bloc]`. C'est ce qui permet à `dhsi_parser.py` de refuser un fichier qui n'est pas un masque
d'impression.

L'indentation **varie d'un masque à l'autre** (`[bloc]` de la colonne 0 à la colonne 8 au standard,
153 masques en mélangent plusieurs ; `[diva]` précédé d'un espace) : elle ne porte **aucune
imbrication** -- ni bloc dans un bloc, ni objet dans un objet -- et un outil ne s'appuie jamais sur
elle. Le parseur reconnaît un objet à ce que sa ligne suivante est `[presentation]`.

### Les propriétés de `[masque]`

Relevées dans l'éditeur xwin 6.0 (une propriété modifiée à la fois, fichier comparé avant / après),
**non revérifiées ici** :

| Propriété | Rôle |
|---|---|
| ligne 1 | `;>xwin4obj imprimante 6.0 <horodatage>` ; l'horodatage (`AAAAMMJJHHMMSS`) est réécrit à chaque sauvegarde dans l'éditeur -- les scripts de ce skill, eux, le laissent intact |
| `utilisateur="<X>"`, `date_modification="<JJ/MM/AAAA>"` | dernier utilisateur, date de dernière modification |
| `feuille_style="fstyleimp.dhfi"` | feuille de style d'impression (pas `fstylewpf`) |
| `taille_ligne`, `taille_colonne` | hauteur d'une ligne, largeur d'un caractère, dans l'unité de `position` et `taille` (9 et 4 sur un masque créé dans l'éditeur) |
| `nombre_lignes`, `nombre_colonnes` | hauteur et largeur de la page ; `nombre_colonnes` n'est écrit qu'une fois les propriétés de page touchées |
| `etat=` | 20 indicateurs, rôle non élucidé |
| `dernier_id`, `dernier_id_page` | compteurs des `id` d'objets et des `ident_unique` de blocs ; leurs valeurs se croisent (bloc 1 en `ident_unique=1`, premier objet en `id=2`) |
| `[adresses]` | `type_ad1..3=rien` sur un masque vierge, non explorée |

Sections vues au standard sans rôle établi : `[defaut]` (vide sur un masque créé dans l'éditeur),
`[assistant_page]` / `[assistant_pages]`, `[type_adresse1]` / `[type_adresse2]`, `[adresse1]` /
`[adresse2]`.

## 2. Les blocs

Une clé par ligne, directement sous `[bloc]`. Les clés principales :

| Clé | Sens (page de documentation « Bloc ») |
|---|---|
| `numero` | numéro du bloc -- **pas une identité stable** (voir ci-dessous) |
| `ident_unique` | identité du bloc dans le masque |
| `libelle` | commentaire identifiant le bloc |
| `type_bloc` | `mobile` (7 034), `tableau` (3 310), `fond` (1 254), absent (1 776) |
| `taille` | « Nombre de lignes » d'un bloc mobile ou tableau |
| `debut`, `fin` | « Position début » / « Position fin » |
| `debordement`, `chainage` | numéro du bloc imprimé en cas de débordement / après le bloc |
| `diva_avantgestion`, `diva_avant`, `diva_apres` | les points de traitement « Avant gestion », « Avant », « Après » (nom d'une procédure du `[diva]`) |
| `repeter_rich` | « Répéter si impression d'un rich-edit » (`oui` : 982 blocs) |
| `bloc_tmaxi` | « Éviter les lignes orphelines pour les rich-edit » (`oui` : 13 blocs ; correspondance observée dans l'éditeur Xwin) |
| `saut_debut`, `saut_fin` | « Saut avant » / « Saut après » (`oui` seul : 67 / 1 306 blocs) |
| `masquable_utilisateur` | toujours `2` quand présent (3 168 blocs) |
| `microbol_avant` | valeur numérique (10 blocs) ; point d'arrêt avant, hypothèse non confirmée |

Ce qui complète ce tableau (le sens relevé dans l'éditeur xwin 6.0, non revérifié ici ; les comptes
mesurés au standard) :

- `fin=65535` désigne la dernière ligne de la page (3 061 blocs) ; `taille` vaut `1` sur un bloc de
  fond, où « Nombre de lignes » n'est pas modifiable. « Nombre de lignes » et « Débordement »
  n'existent pas pour un bloc fixe ou de fond, les options rich-edit pas pour un bloc de fond.
- Un bloc fixe se code par l'**absence** de `type_bloc` : aucun `type_bloc=fixe` au standard.
- `ident_unique` manque sur 4 blocs sur 13 374, tous dans `pvii001b.dhsi`.
- Clés présentes sans sens établi : `bloc_fond` (5 137 blocs) et `position_fond` (5 088),
  `bloc_principal` et `bloc_auxiliaire` (66 chacun), `_blocs_transparence` (12, avec son souligné
  initial).

Leur rôle à l'exécution : [execution-imprime.md](execution-imprime.md).

**Un bloc s'identifie par `ident_unique`, jamais par `numero`.** Entre les versions 222 et 223 du
standard, 113 objets appariés changent de numéro de bloc ; pour 103 d'entre eux, l'`ident_unique`
et le libellé du bloc ne changent pas : les blocs ont été renumérotés, les objets n'ont pas bougé.
Comparer des blocs par leur numéro sort de faux écarts.

## 3. Les objets

Douze types au standard (123 524 objets) : `champ` 56 832, `obj_texte` 35 313, `cadre` 23 714,
`multi_choix` 2 660, `colonne` 1 964, `rich_edit` 1 232, `case_a_cocher` 835, `bitmap_variable`
415, `tableau_imp` 240, `code_barre` 213, `graphe` 59, `bitmap_constante` 47. Un `[bloc_tab_xmi]`
n'en est pas un : c'est une sous-section d'un `[tableau_imp]` (section 4).

La grammaire de neuf d'entre eux a sa fiche : [composant-champ.md](composant-champ.md),
[composant-obj-texte.md](composant-obj-texte.md), [composant-cadre.md](composant-cadre.md),
[composant-multi-choix.md](composant-multi-choix.md), [composant-rich-edit.md](composant-rich-edit.md),
[composant-case-a-cocher.md](composant-case-a-cocher.md),
[composant-bitmap-variable.md](composant-bitmap-variable.md),
[composant-code-barre.md](composant-code-barre.md),
[composant-bitmap-constante.md](composant-bitmap-constante.md). `colonne` et `tableau_imp` sont
décrits en section 4 ; `graphe` n'a pas de fiche.

Un objet est une section suivie de ses sous-sections :

| Sous-section | Clés utiles |
|---|---|
| `[presentation]` | `position=<y>,<x>`, `taille=<hauteur>,<largeur>`, `id=`, `noms="a;b"`, `wstyle=`, et pour un objet d'un tableau `id_tableau_parent_xmi=` + `id_colonne_xmi=` |
| `[description]` | `donnee=<record>,<champ>,<instance>[,<indice>]` -- la donnée imprimée |
| `[texte]` | `texte="..."` -- le libellé d'un `obj_texte` |
| `[param_*]` | les paramètres propres au type (`[param_rich_edit]`, `[param_colonne]`, `[param_tableau]`...) |
| `[touches]`, `[traitements]`, `[info_bulle]`, `[aide_page]` | sous-sections plus rares, comme au `.dhsf` |
| `[commentaires]` | toujours la dernière sous-section de l'objet (aucun contre-exemple au standard) |

**Ordre des clés de `[presentation]`** -- le seul ordre de clés validé contre le standard (aucune
inversion relevée par `scripts/dhsi_inventory.py`) :

```
position, taille, angle, noms, cadrage, actionbitmap, adapterfond, id,
colonnes_saisie, wstyle, multi_ligne, imp_sel_resol, assist_noms,
assist_masquable
```

Après `wstyle` (ou après `id` quand `wstyle` manque) viennent aussi `lien_fige` (7 997 objets),
`id_tableau_parent_xmi` / `id_colonne_xmi` et les surcharges locales de style (`wnom_police`,
`wfonte`, `wtaille_fonte`, `wgras`, `witalique`, `wbarre`, `wnom_couleur`, `wcouleur_fonte`,
`wnom_encadr`). Les masques anciens portent `style="@PICA10"` (19 324 objets) à la place de
`wstyle`, avant `noms` : forme historique, à ne pas écrire. L'ordre des clés d'un **bloc**, lui,
n'est pas uniforme ([comparer-modifier.md](comparer-modifier.md)).

- **`id` est unique dans tout le masque** : 811 masques sur 811 (un masque écran, lui, répète des
  `id` d'une page à l'autre). Entre 222 et 223, sur 19 666 `id` présents des deux côtés, **aucun ne
  change de type**, et les 1 004 nouveaux `id` sont tous au-dessus de l'ancien `dernier_id`. C'est
  ce qui fonde l'appariement par `id` du comparateur.
- **`noms=`** donne à un objet un ou plusieurs noms, séparés par `;`, que le code vise par
  `XmiSetAttribut` (la casse est sans importance, d'après la page « XmiSetAttribut ») :
  [api-xmi.md](api-xmi.md). À ne pas confondre avec `assist_noms=`, la rubrique de l'objet dans
  l'assistant de personnalisation.

## 4. Les tableaux d'impression

Un `[tableau_imp]` est posé dans un bloc (souvent le bloc de fond) ; ses `[colonne]` le suivent,
chacune avec `[param_colonne] largeur_colonne=` ; ses `[bloc_tab_xmi] ident_unique_bloc=` listent
les blocs de type `tableau` imprimés dans son corps. Les objets de ces blocs désignent le tableau et
la colonne par identifiant :

```
  [rich_edit]
   [presentation]
    position=0,80
    taille=9,313
    id=331
    id_tableau_parent_xmi=324
    id_colonne_xmi=326
```

Mesures au standard :

- **somme des `largeur_colonne` = largeur du tableau (2e nombre de `taille`) − 1** : 240 tableaux
  sur 240. La largeur d'une colonne est donc dans l'unité de `position` et `taille`.
- **intervalle d'une colonne** : de `x_tableau + somme des largeurs des colonnes précédentes`
  (dans l'ordre du fichier) à la colonne suivante, `x_tableau` étant le 2e nombre de `position` du
  tableau.
- **rattachement résolu** : 17 825 références `id_colonne_xmi` sur 17 829 désignent une `[colonne]`
  du tableau nommé par `id_tableau_parent_xmi` ; 4 non (3 `cadre` d'un masque, 1 `champ` d'un
  autre). Ces 2 masques sont livrés avec leur objet compilé `.dhoi`, plus récent que leur source.
  Le comparateur signale un rattachement non résolu sans le bloquer, sauf s'il est créé par une
  modification.
- **abscisse dans sa colonne** : 549 `rich_edit` rattachés sur 550 ont leur abscisse (2e nombre de
  `position`) dans l'intervalle de leur colonne ; pour les autres objets, 16 363 sur 17 275.

La page de documentation « Constituants d'un objet Tableau » dit pourquoi un objet peut être
ailleurs : dans l'éditeur, la propriété **Colonne** d'un objet vaut *Automatique* (la position
détermine la colonne, s'il y est entièrement inclus), *un numéro de colonne* (« l'objet est
considéré comme appartenant à cette colonne, quelque soit sa largeur et sa position ») ou *Aucune*.
Elle sert à l'éditeur et à l'assistant de personnalisation (un objet « suit » sa colonne ; masquer
une colonne masque ses objets ; « La suppression d'une colonne ne supprime pas un objet qui ne lui
appartient pas »). La correspondance exacte entre ces trois valeurs et les clés du fichier n'est
pas établie : la page ne la donne pas.

## 5. Le texte riche (`rich_edit`)

1 232 au standard, dans 289 masques. Sa sous-section `[param_rich_edit]` porte `largeur=` (1 232),
plus rarement `format=` (3) ou `mode_ecriture=` (2).

**`largeur`** -- page de documentation « Objet Rich-Edit » (chapitre « Utiliser l'éditeur de
Masques imprimante : Manuel de référence ») : « Il s'agit de la largeur en millimètres du document à
éditer. Elle doit être identique à la largeur indiquée lors de la saisie du texte. » Ce n'est donc
pas la largeur de la boîte (`taille`). Au standard, le rapport largeur de boîte / `largeur` prend 91
valeurs distinctes, de 0,46 à 3,91 (1,67 dans 490 cas, 1,66 dans 216) : aucun rapport fixe n'est
imposé. Pour modifier `largeur`, partir de la largeur du texte saisi, pas de la boîte.

Ce que l'éditeur Xwin recalcule quand on redimensionne la boîte n'est pas connu : entre 222 et 223,
aucune boîte de texte riche ne change de largeur et aucune `largeur` ne change, ce qui ne permet pas
de conclure. Après une modification hors de l'éditeur, ouvrir le masque dans Xwin et le compiler.

## 6. Ce que l'éditeur écrit

Relevé dans l'éditeur xwin 6.0, non revérifié ici :

- **Une valeur par défaut n'est pas écrite** : l'absence d'une clé porte son sens (`cadrage` absent =
  défaut, `angle` absent = 0, `assist_masquable` absent = oui).
- **`[presentation]` s'écrit dans l'ordre ci-dessus** (section 3), pas dans l'ordre des
  modifications.
- **L'éditeur peut réécrire `taille` seul** : observé à l'application d'un `angle` (rectangle
  englobant recalculé) et au changement de texte d'un objet pivoté ; un changement de `wstyle` seul
  ne redimensionne pas.

## 7. Le code du masque

Le `[diva]` porte les procédures que les blocs appellent (`diva_avant="Bloc_EnTete_Av"`...) et les
appels `XmiSetAttribut` / `XmiResetAttribut` (304 et 96 appels hors commentaire au standard, dans les `[diva]`). Il se
modifie avec `patch_file.py` du skill `writing-diva-files` ; ce skill-ci n'écrit jamais de code.

Le code d'un masque appelle aussi des procédures publiques de modules. **Essai du 2026-11-02**
(compilation xwin7, deux projets jetables) : renommer la procédure dans le module puis compiler le
module donne 0 erreur et **laisse l'objet compilé du masque inchangé** ; c'est la recompilation du
masque qui signale l'appel disparu (« Erreur 99 : Mot inconnu »), rapportée sur un fichier
temporaire extrait du `[diva]` et non sous le nom du masque. Après un renommage, recompiler aussi
les masques qui appellent la procédure.
