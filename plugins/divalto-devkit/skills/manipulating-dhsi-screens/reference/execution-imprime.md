# Exécution d'un imprimé : blocs, points de traitement, débordement

À l'exécution, un masque d'impression est imprimé par **Ymig**, l'exécuteur de masques
d'imprimante, à la demande du programme. Cette page résume ce que dit la documentation Divalto ;
chaque point cite le titre de sa page. Les pages « Principes généraux de l'impression d'un
masque », « Algorithme de l'impression des blocs » et « Retour à l'impression après un point de
traitement » sont au chapitre « Ymig, exécuteur de masques d'imprimante : Manuel de référence » ;
la page « Bloc » au chapitre « Utiliser l'éditeur de Masques imprimante : Manuel de référence » ;
« L'objet Rich-Edit » au chapitre « Masques imprimante : concepts généraux ». Rien ici ne vient
d'un comportement observé sans documentation ni essai.

Les clés du fichier qui portent ces paramètres sont décrites dans
[structure-dhsi.md](structure-dhsi.md) section 2.

## 1. Qui imprime quoi

« Principes généraux de l'impression d'un masque » :

- le programme demande explicitement l'impression du **premier** bloc d'en-tête : « l'impression
  de l'en-tête de la première page n'est pas implicite » ; les en-têtes suivantes sont imprimées
  par Ymig, « du fait du chaînage entre le bloc pied de page et le bloc en-tête » ;
- le programme demande **chaque** bloc détail ; Ymig imprime de lui-même le bas de cadre
  (débordement), le pied de page (chaînage), le saut de page, puis l'en-tête suivante (chaînage) ;
- en cas de débordement : le bloc de débordement d'abord, puis le ou les blocs chaînés, puis le
  bloc détail initial sur une nouvelle page ;
- la dernière page est un cas particulier : invalider les chaînages forcés (`XmiPrint1`) avant
  d'imprimer le dernier bas de cadre, puis commander explicitement le dernier pied de page.

## 2. L'ordre des étapes pour un bloc

« Algorithme de l'impression des blocs » : « Ymig applique toujours le même algorithme lorsqu'il
procède à l'impression d'un bloc ». Ses étapes, dans l'ordre :

```
Traitement Avant gestion
  -> test de débordement (si le bloc ne tient pas : bloc de débordement d'abord)
  -> Traitement Avant -> saut de page avant -> impression du bloc
  -> Traitement Après -> saut de page après -> chaînage éventuel au bloc suivant
```

**Conséquence** : les traitements **Avant** et **Après** sont dans la boucle de l'algorithme : ils
s'exécutent à chaque impression du bloc, qu'il soit demandé par le programme ou imprimé par Ymig
(chaînage, débordement). Une initialisation qui ne doit avoir lieu qu'une fois par document (vider
une liste, remettre un cumul à zéro) ne va donc pas dans le traitement Avant ou Après d'un bloc
imprimé plusieurs fois, ou elle se garde (section 6). Au standard, aucun des 811 masques
d'impression n'appelle `ListErase` ni `ListCreate`.

## 3. Les trois points de traitement

Paramètres « (Traitement) Avant », « Après », « Avant gestion » de la page « Bloc » (clés
`diva_avant`, `diva_apres`, `diva_avantgestion` ; au standard 872, 1 035 et 452 blocs) :

- **Avant** : « le gestionnaire ymig fait ses calculs sur le bloc avant d'appeler cette séquence.
  Ceci implique qu'en cas de débordement, le chaînage au bloc de débordement est effectué avant le
  point de traitement » -- on y cherche des données, on y calcule ; il est déconseillé d'y changer
  de bloc ;
- **Avant gestion** : exécuté « avant tout traitement sur le bloc » ; il peut **annuler** le bloc
  ou le **remplacer** par un autre, même de taille différente ;
- **Après** : peut demander l'impression d'un bloc **en supplément**.

Le traitement rend son ordre à Ymig par `Harmony.Retour` et `Harmony.CplRetour` (« Retour à
l'impression après un point de traitement ») :

| `Harmony.Retour` | `Harmony.CplRetour` | Ordre donné à Ymig |
|---|---|---|
| `XMINEXT_DEFAUT` (0) | -- | imprimer le bloc courant / poursuivre (valeur par défaut) |
| `XMINEXT_SAUT_BLOC` (1) | -- | annuler l'impression du bloc courant (Avant gestion) |
| `XMINEXT_AUTRE_BLOC` (2) | numéro du bloc | le substituer au bloc courant (Avant gestion), ou l'imprimer en supplément (Après) |

« Les valeurs XMINEXT_SAUT_BLOC et XMINEXT_AUTRE_BLOC sont à utiliser dans la séquence de
traitement Avant Gestion de préférence à la séquence Avant Impression. »

## 4. Types de blocs et débordement

Page « Bloc », paramètre « Type de Bloc » :

- **Fixe** : imprimé à une ligne précise, une seule fois par page (en-tête, pied de page) ;
- **Fond** : « traité comme un bloc fixe qui ne fait pas progresser le numéro de ligne courant.
  Lors de l'impression d'un tel bloc, il n'y a pas de test de débordement. En général, il s'agit du
  premier bloc imprimé d'une page » ;
- **Mobile** : position variable, imprimable plusieurs fois par page (lignes de détail) ;
- **Tableau** : un bloc mobile imprimé dans le corps d'un tableau, après le bloc qui porte le
  tableau.

Le type ne dit pas combien de fois les traitements Avant et Après d'un bloc s'exécutent : c'est le
nombre d'impressions du bloc (section 2). Un bloc d'en-tête chaîné depuis le pied de page est
réimprimé à chaque page, quel que soit son type (section 1).

« Nombre de lignes » (`taille`) « permet au gestionnaire de masque ymig de prévoir les débordements
avant de commencer l'impression du bloc, évitant ainsi que celui-ci soit coupé par un saut de
page » : un bloc n'est jamais imprimé à cheval sur deux pages. Xwin ne contrôle pas la cohérence de
`debut` / `fin` ; une valeur erronée peut produire un débordement permanent (« l'édition peut
devenir une boucle sans fin »).

## 5. Le texte riche qui dépasse sa boîte

Page « Bloc », « Répéter si impression d'un rich-edit » (clé `repeter_rich`, 982 blocs au
standard), et page « L'objet Rich-Edit » :

- **case non cochée** : le texte est limité à la boîte, « éventuellement tronqué » ;
- **case cochée**, bloc mobile ou tableau : la boîte s'agrandit en hauteur jusqu'à la « Position
  fin » du bloc ; si le texte ne tient pas sur la page, il y a débordement et le bloc est répété
  sur la page suivante. La boîte est une **taille minimum** : un texte de 3 lignes dans une boîte de
  6 s'imprime sur 6 lignes, les 3 dernières blanches ;
- **case cochée**, bloc fixe : la boîte reste telle quelle et le bloc est répété avec un saut de
  page entre chaque répétition ;
- contraintes : la case ne peut pas être cochée pour un bloc de fond ; elle est interdite si le
  bloc contient un tableau ; le bloc ne doit contenir qu'un seul texte riche ; en bloc mobile ou
  tableau, aucun objet après le texte riche (la boîte s'agrandit) ;
- pendant la répétition : le traitement **Avant** est exécuté **à chaque répétition** (comme le
  saut de page avant) ; le traitement **Avant gestion une seule fois** ; le bloc de débordement à
  chaque répétition ; le bloc chaîné après la dernière répétition seulement.

La page « Bloc » décrit aussi la case **« Éviter les lignes orphelines pour les rich-edit »** : « Si
l'objet rich-edit déborde de la page en cours et qu'il peut être imprimé en entier sur la page
suivante, Ymig saute à la page suivante. » Dans le fichier, la case cochée s'écrit
`bloc_tmaxi=oui` sous `[bloc]` -- observé dans l'éditeur Xwin sur `gtii230pla.dhsi` : la case est
cochée sur le bloc 28, qui porte la clé, et décochée sur les blocs 27 et 29, réglés de même sans
elle. Au standard X.13, 13 blocs dans 13 masques la portent, toujours à `oui`.

## 6. Ne faire agir un traitement qu'à la première page : formes du standard

Le numéro de page courant est dans `System.ZPage` (page « Bloc », remarque : `zpage` et `zligne`
de l'enregistrement `system` ; `zligne` n'est actualisé qu'en fin de bloc). Formes lues dans le
standard X.13 :

- **une variable de première impression** -- `ggiq074.dhsi`, traitement Après du bloc de fond :

  ```
  1		Premier	B = true
  ...
  Public Procedure Bloc_Fond_Ap
  Beginp
  	If Premier
  		Premier = false
  		Harmony.Retour 		= XMINEXT_AUTRE_BLOC
  		Harmony.Cplretour 	= 2
  	EndIf
  Endp
  ```

- **le numéro de page dans un traitement Avant gestion** -- `a5ii502.dhsi`, `BLOC_2_GESTION`
  (commentaire du source : « Impression des selections uniquement en PREMIERE PAGE ») :
  `If System.ZPage <> 1` -> `XMINEXT_AUTRE_BLOC` avec `HARMONY.CPLRETOUR = C_Bloc_EnteteCol`,
  sinon `XMINEXT_DEFAUT` ;
  `cciq030a.dhsi` teste `SYSTEM.ZPAGE = 1` dans un traitement Avant gestion ;
- **deux blocs distincts** -- `ccii315.dhsi` : bloc 1 « En-tête première page » et bloc 2
  « En-tête pages suivantes », tous deux de type fond ;
- **une donnée par page** -- `pvii001a.dhsi` lit une liste dont le nom porte le numéro de page
  (`'List_coupure'&ToString(system.Zpage)`, `pvii001a.dhsi:4464`) : réexécuter le traitement ne
  mélange pas les pages.

Pour changer de bloc, la forme du standard et de la documentation est `XMINEXT_AUTRE_BLOC` dans un
traitement **Avant gestion**.
