# API des imprimés : `XmiSetAttribut` / `XmiResetAttribut`

Un programme change à l'exécution l'apparence d'objets d'un masque d'impression (les cacher,
changer un libellé, un style) en les désignant par **nom**. Source : la page de documentation
« XmiSetAttribut » (chapitre « Ymig, exécuteur de masques d'imprimante : Manuel de référence »),
et « Liste récapitulative des fonctions de Ymig » (même chapitre).

## 1. Les deux fonctions

```
XmiSetAttribut(<noms des objets>, <attribut AN_...>, <valeur>)
XmiResetAttribut(<noms des objets>, <attribut AN_...>)    ; AN_TOUS_ATTRIBUTS : tous
```

- L'appel affecte **tous les objets qui portent ce nom**, dans « n'importe quel bloc (déjà
  imprimé auparavant ou non) de n'importe quel masque d'imprimante (déjà chargé ou non par
  XmiLoad) ».
- Un nom se donne dans l'éditeur, propriété « Noms de l'objet » -- dans le fichier, la clé
  `noms=` de `[presentation]` ([structure-dhsi.md](structure-dhsi.md) section 3). Plusieurs noms
  par objet, séparés par `;` ; un même nom sur plusieurs objets ; la casse est sans importance.
- Deux appels sur le même couple (nom, attribut) : le second remplace le premier ; « Le dernier a
  gagné ».
- `XmiResetAttribut` rend à l'objet les attributs déclarés dans Xwin.
- Il n'existe pas de `XmiGetAttribut` : la liste récapitulative des fonctions de Ymig compte
  `XmiInfoBloc`, `XmiInfoMask`, `XmiLoad`, `XmiModifyBloc`, `XmiNewDocument`, `XmiPageLength`,
  `XmiPrint`, `XmiPrint1`, `XmiResetAttribut`, `XmiRet` et `XmiSetAttribut`.
- Ymig ne tient pas compte d'un `XmiSetAttribut` qui vise les choix d'un multi-choix.

Attributs les plus employés (valeur du define entre parenthèses) : `AN_VISIBILITE` (20) avec
`AV_VISIBLE` (0), `AV_GRISE` (1), `AV_ILLISIBLE` (2), `AV_CACHE` (3) ; `AN_TITRE` (16) ;
`AN_STYLE` (26) ; `AN_LARGEUR_RICH_TEXT` (18), « Largeur de ligne d'un rich-text » ;
`AN_POSITION_X` / `_Y`, `AN_TAILLE_X` / `_Y`. La liste complète et les attributs permis par type
d'objet sont dans la page « XmiSetAttribut ».

## 2. Aucune erreur n'est signalée

« Ymig ne détecte aucune erreur sur un XmiSetAttribut ou XmiResetAttribut » :

- **un nom d'objet inexistant est ignoré** (aucun objet ne sera jamais affecté) ;
- un attribut inconnu pour un objet est ignoré ;
- une valeur alphanumérique affectée à un attribut numérique devient nulle ; une valeur numérique
  affectée à un attribut alphanumérique est ignorée ;
- un `XmiResetAttribut` sur un couple absent de la liste est ignoré ;
- la valeur n'est pas contrôlée (une police ou une couleur absente de la feuille de styles est
  ignorée).

Une faute de frappe dans un nom ne se voit donc ni à l'impression ni à la compilation : au standard
X.13, des masques compilés et livrés appellent `XmiSetAttribut` sur des noms qu'aucun de leurs
objets ne porte.

## 3. La liste des attributs vaut pour tout le programme

« Ymig constitue une liste des modifications demandées ; cette liste est globalement valable pour
tous les masques chargés par votre programme et elle reste valide durant toute la durée de vie de
ce dernier (hors fonction XmiResetAttribut). »

Conséquences :

- **le risque n'est pas le nom absent** (sans effet) **mais le nom présent ailleurs** : un
  `AV_CACHE` posé pour l'impression d'un masque reste actif pour le masque suivant du même
  programme qui porte ce nom, tant qu'aucun `XmiResetAttribut` ne l'a retiré ;
- une procédure partagée par plusieurs masques passe un contrat de noms avec chacun d'eux ; avant
  de la brancher sur un nouveau masque, lister les noms qu'elle vise et ceux que le masque porte
  (`dhsi_parser.py` donne les deux : `noms` et `code.appels_xmi`), et remettre l'attribut
  (`XmiResetAttribut`) avant de le poser quand la condition peut changer d'un document à l'autre ;
- un nom visé par le code d'un masque et porté par aucun de ses objets peut être un usage
  légitime (l'objet est dans un autre masque du même programme). Au standard X.13 (pack 223a) :
  25 appels `XmiSetAttribut` à nom littéral dans 8 masques visent un nom qu'aucun objet du masque
  ne porte ; 18 de ces appels visent un nom porté par un autre masque du standard, 7 un nom
  porté par aucun.

C'est pourquoi le comparateur ne signale un nom visé et absent **qu'en delta** -- un nom qui
existait avant une modification et a disparu après, alors que le code du masque le vise encore
(`DHSI01`) -- et jamais en absolu : [comparer-modifier.md](comparer-modifier.md).

## 4. Usage au standard

Dans les `[diva]` des 811 masques d'impression du standard X.13 (pack 223a, rejoué avec
`dhsi_parser.py`) : 304 appels `XmiSetAttribut` hors commentaire dans 82 masques -- 294 à nom littéral, 10 dont le nom est construit à l'exécution
(`'Ligne' & i`) ou porté par une variable -- et 96 appels `XmiResetAttribut` hors
commentaire. Aucun dans les `[diva_base]`.

## 5. Différence avec `XmeSetAttribut` (écrans)

`XmeSetAttribut` est la fonction de **Ywpf**, l'exécuteur de masques **d'écran** : page
« XmeSetAttribut » (chapitre « Ywpf, exécuteur de masques d'écran - Manuel de référence (1ère
partie) »), « Modification des attributs d'affichage d'un ou plusieurs objets ».
`XmiSetAttribut` est celle de **Ymig**, pour les attributs **d'impression**. Au standard, les
masques d'impression appellent `XmiSetAttribut` (304 appels hors commentaire) et `XmeSetAttribut` une seule fois. Pour
un masque écran : le skill `manipulating-dhsf-screens`, page
[xmesetattribut-dynamique.md](../../manipulating-dhsf-screens/reference/xmesetattribut-dynamique.md).
