# Reference des hooks Zoom* -- codes retour et semantique

## Contenu

- Principe
- Grille de codes retour (zooms a operation simple)
- Couverture validee
- Hooks que la page Zoom.Ok ne couvre pas
- Pattern d'utilisation
- Hooks executes dans plusieurs phases : ZoomAvantInput, ZoomAvantConsult, Maj_Menu_Boutons
- Controler une unicite qui n'est pas l'index principal
- Rechercher depuis un hook : sur une instance distincte de celle du zoom
- Hooks Apres* : executes aussi apres un abandon
- Anti-patterns connus

---

## Principe

Les procedures `Zoom*` du framework Divalto (`ZoomCreation`, `ZoomDuplication`, `ZoomModification`, `ZoomAbandon`, `ZoomSuppression`, ...) sont des **hooks** : declarees `Public Procedure` dans le module standard du zoom (ex : `gttz021_sql.dhsp`), elles sont invoquees par le framework au moment approprie (clic bouton, action utilisateur).

Une surcharge `OverWrite` peut redefinir ces hooks pour ajouter du comportement specifique sans modifier le standard. Pour qu'une surcharge **fonctionne au runtime**, il faut connaitre **les codes retour valides** que la procedure doit positionner dans le flag de sortie (`Zoom.Ok` typiquement).

> **Source** -- la page « Zoom.Ok » de la documentation Divalto (chapitre « Zoom SQL : Manuel de référence »), lisible par l'outil `search_documentation` de diva-mcp, donne procedure par procedure les valeurs de `Zoom.Ok` et leur effet. Cette reference la resume, et y ajoute ce que le terrain a confirme et ce que la page ne couvre pas (decouvertes a remonter en RETEX, categorie SUGGESTION).

---

## Grille de codes retour (zooms a operation simple)

Pour les hooks d'**action utilisateur simple** (`ZoomCreation`, `ZoomDuplication`, `ZoomModification`, `ZoomSuppression`), le flag de retour `Zoom.Ok` accepte les codes suivants (page « Zoom.Ok ») :

| Code | Semantique | Hooks qui l'acceptent | Message utilisateur |
|------|------------|-----------------------|---------------------|
| `'O'` | Acceptation (valeur par defaut, generalement positionnee avant l'appel de la procedure) | tous | Aucun |
| `'N'` | Refus avec message : l'action est interdite | `ZoomCreation`, `ZoomDuplication`, `ZoomModification`, `ZoomSuppression` | Message standard "interdit(e)" affiche |
| `'I'` | Refus sans message : l'action est interdite | les memes | Aucun (le specifique a deja gere l'UX) |
| `'C'` | Sauter la saisie de la cle : elle devra etre affectee par programme avant l'ecriture (`ZoomAvantWrite`) | `ZoomCreation` et `ZoomDuplication` (dans `ZoomApresCleCreation`, `'C'` fait au contraire **ressaisir** la cle) | -- |

La page donne aussi les valeurs des variantes (`ZoomCreationRes`, `ZoomAvantWrite` et `ZoomAvantRewrite` -- `'S'` = retour a la saisie de la fiche --, `ZoomAvantDelete`, `ZoomApresRead`, `ZoomDebut`, `ZoomInitListe`...) : la lire pour ces hooks.

**Niveau de confiance** : documente par Divalto (page « Zoom.Ok ») ; `'N'` sur `ZoomCreation` et `ZoomDuplication` est en plus confirme sur le terrain (ci-dessous).

Le flag est consulte par le framework **apres** le retour de la procedure surchargee. La surcharge a donc la responsabilite de positionner le flag avant de sortir.

> **Ne pas transposer cette grille** a un autre hook : elle est le contrat de `Zoom.Ok` et des procedures `Zoom*`. Le `'O'` / `'N'` rendu par un hook `Function Char` (traitement `_Av`, point d'entree d'une piece...) a le sens que lui donne son appelant : voir [harmony-events.md](harmony-events.md), « Retour d'un hook `Function Char` ».

---

## Couverture validee

Hooks essayes dans l'ERP X.13 (pack `v2026_erpX13_p223a`), le 2026-05-04 :

| Hook | Codes testes | Status |
|------|--------------|--------|
| `ZoomCreation` | `'O'`, `'N'` | Conforme a la grille -- `'N'` bloque la creation avec message "Creation interdite" |
| `ZoomDuplication` | `'N'` | Conforme a la grille -- `'N'` bloque la duplication avec message "Duplication interdite" |

La page « Zoom.Ok » tranche l'hypothese de travail d'origine : `ZoomCreation` et `ZoomDuplication` partagent la grille `O/N/I/C` ; `ZoomModification` et `ZoomSuppression` acceptent `'N'` et `'I'`, **pas** `'C'`.

---

## Hooks que la page Zoom.Ok ne couvre pas

Procedures du zoom absentes de la page « Zoom.Ok » : elle ne leur donne aucun code de retour. La page « Tableau récapitulatif des séquences » liste les procedures documentees du zoom, phase par phase.

- `ZoomAbandon` -- la page « ZoomAbandon » de la documentation Divalto dit qu'il est execute **a la sortie du zoom apres un abandon** (touche Echap, ou `ZoomDebut` qui a positionne `'A'`). L'abandon a deja eu lieu : `Zoom.Ok = 'I'` ne le bloque pas. Aucun moyen documente d'empecher l'abandon n'a ete trouve.
- `ZoomFin` (sortie du zoom) et `ZoomArret` (point d'arret dans la saisie, en mode liste ou fiche) -- pas de refus
- Hooks transverses (`Pre/PostInsert`, `Pre/PostUpdate`, `Pre/PostDelete`, hooks de tarification, calcul...) -- hors du chapitre Zoom SQL : meme principe, mais flag de retour different selon le module

**Pour les procedures du zoom** : lire leur page dans la documentation Divalto -- `search_documentation` de diva-mcp, chapitre « Zoom SQL : Manuel de référence », une page par procedure ; a defaut, le portail d'informations Divalto, que le partenaire lit lui-meme (les skills ne le lisent pas : en coller la page dans la conversation), ou le support Divalto via myService N1. Toute decouverte terrain merite une remontee RETEX (categorie SUGGESTION, sources type "test runtime sur version ERP X.NN") afin d'enrichir cette reference.

---

## Pattern d'utilisation

```diva
; Surcharge minimale ZoomDuplication interdisant la duplication
Procedure ZoomDuplication
BeginP
    Standard.ZoomDuplication()    ; appel standard d'abord (cf. overwrite-pattern.md)
    Zoom.Ok = 'N'                 ; -> "Duplication interdite" affiche par le framework
EndP

; Surcharge ZoomAvantWrite : controle de la fiche saisie, avant l'ecriture
; (ZoomCreation est appelee AVANT la saisie : la fiche n'y est pas encore remplie)
Procedure ZoomAvantWrite
BeginP
    Standard.ZoomAvantWrite()
    if Zoom.Ok = 'O'              ; le standard accepte
        if T013.Pay = 'XX'        ; controle metier specifique
            MessageBox("Code pays XX interdit.")
            Zoom.Ok = 'S'         ; retour a la saisie de la fiche
        endif
    endif
EndP
```

Voir [overwrite-pattern.md](overwrite-pattern.md) sections "Declaration des procedures surchargees" et "Pattern canonique de surcharge de procedure" pour les conventions structurelles.

---

## Hooks executes dans plusieurs phases : ZoomAvantInput, ZoomAvantConsult, Maj_Menu_Boutons

Ces hooks ne sont pas propres a l'affichage de la liste :

- **`ZoomAvantInput`** -- page « ZoomAvantInput » : executee **avant toute saisie ou
  consultation**. La phase se lit dans `Zoom.TypeInput` : `ZOOM_S_CONSULT` (avant une
  consultation), `ZOOM_S_DEPART` (avant la saisie de la cle de depart), `ZOOM_S_SAISIE` (avant la
  saisie d'une fiche en mode liste ou en mode fiche, ou de la cle en creation). La page
  « Zoom.TypeInput » ne donne cette donnee valide que dans `ZoomAvantInput`.
- **`ZoomAvantConsult`** -- page « ZoomAvantConsult » : executee avant l'entree en
  consultation, **tous modes d'affichage**.
- **`Maj_Menu_Boutons`** n'est pas une sequence du zoom (la page « Tableau récapitulatif des
  séquences » ne la connait pas) : c'est une procedure du module, que le standard appelle depuis
  `ZoomAvantConsult` (435 appels) et `ZoomAvantInput` (419 appels). Elle s'execute donc dans
  toutes leurs phases.

**Ce que le standard X.13 y fait** (1 166 `ZoomAvantInput`, 1 057 `ZoomAvantConsult`, 451
`Maj_Menu_Boutons`) : griser menu et barre d'outils (`XmeMenuEnableItem`,
`XmeToolBarEnableButton`, `XmeSetAttribut`) selon la phase. On n'y trouve **jamais** `MZ.MeCle`,
`XmeListGetId` ni `XmeListSelectionCount`. Quand `ZoomAvantInput` touche au tableau du zoom, il le
designe par `Zoom.IdTableau`, et 13 des 15 procedures qui le font testent la phase avant d'y
toucher.

Regles qui en decoulent :

1. **Cle de masque et tableau** : `Zoom.MsqEcran` et `Zoom.IdTableau`, jamais `MZ.MeCle`. La
   regle et son piege sont ecrits une fois, dans [zoom-vs-programme.md](zoom-vs-programme.md),
   section « Cle de masque et identifiant de tableau ».
2. **Tester la phase avant de toucher au tableau**, comme le standard (`a5tz205_sql.dhsp`) :

```diva
Public Procedure ZoomAvantInput
Beginp
	Maj_Menu_Boutons
	If Zoom.TypeInput = ZOOM_S_CONSULT And Zoom.ModeLF = ZOOM_MODE_LISTE
		; seulement dans cette phase, le tableau affiche est celui de la liste du zoom
		XmeListGetColumn(Zoom.IdTableau, 1, COLUMNINFO)
		; ...
	EndIf
Endp
```

3. **Un controle qui depend de la selection se fait au moment de l'action** -- dans le
   traitement du bouton ou du champ qui la declenche --, pas dans ces hooks (#573).
4. **Ni le compilateur ni le linter ne le voient** : l'erreur ne sort qu'a l'execution, et
   seulement dans la phase concernee. Apres toute modification de ces hooks, demander au
   collaborateur un essai dans le client : liste, fiche, creation, et les listes de choix de
   l'ecran.

---

## Controler une unicite qui n'est pas l'index principal

Le zoom ne controle qu'une unicite : celle de l'**index principal**, en **creation et
duplication**, et seulement si `ZoomApresCleCreation` appelle `<RecordSql>.Where.Exists(...)` --
a defaut, dit la page « ZoomApresCleCreation », il autorise les doublons sur cet index. La page
« ZoomAvantRewrite » ne decrit, en modification, aucun controle d'unicite fait par le zoom.

Toute autre unicite -- un couple de champs qui n'est pas l'index principal, des champs
modifiables en modification -- est a la charge du code, au **point d'ecriture** :
`ZoomAvantWrite` (creation, duplication) **et** `ZoomAvantRewrite` (modification), avec
`Zoom.Ok = 'S'` pour revenir a la saisie (pages « ZoomAvantWrite » et « ZoomAvantRewrite » :
`Harmony.Retour` et `Harmony.CplRetour` choisissent ou la saisie reprend). En modification, la
recherche **exclut la ligne en cours**, sinon elle se trouve elle-meme ; et elle se fait sur une
instance distincte de celle du zoom (section « Rechercher depuis un hook »). Un controle attache
a un champ (sa sequence apres saisie) ne voit pas une modification faite sur un autre champ de la
cle : modifier la seule autre composante cree le doublon sans controle (#639).

Quand une cle d'unicite gagne une composante, inventorier **d'abord** tous les tests de la forme
« si la cle a change » (`if <champ> <> <valeur lue avant>`) : ecrits quand la cle tenait en un
champ, ils ne regardent que ce champ et deviennent silencieusement incomplets. Chacun compare
toutes les composantes, ou cede la place au controle au point d'ecriture.

Precedent du standard X.13, `gatz032_sql.dhsp` : `ZoomModification` sauve les deux bornes de la
periode ; `ZoomAvantWrite` **et** `ZoomAvantRewrite` appellent le controle d'existence ; dans
`ZoomAvantRewrite`, il n'est relance que si la periode s'est elargie d'un cote **ou** de l'autre
-- le garde regarde les deux composantes --, et il recoit l'identifiant de la ligne courante,
« a exclure de la recherche ». La fonction de controle declare sa propre instance.

---

## Rechercher depuis un hook : sur une instance distincte de celle du zoom

Le zoom travaille sur l'instance RecordSql declaree pour lui dans son module, et il regle
lui-meme, sur cette instance, quelles jointures et quelles colonnes entrent dans la requete. La
page « Optimisation d'un RecordSql pour le ZoomSql » (chapitre « RecordSql ») le decrit : a
l'entree du zoom, il desactive les jointures qui ne portent pas le nom `ZOOM` et retire de la
requete les champs que le tableau n'affiche pas.

Une fonction `Seek_<Vue>` d'objet metier coupe les jointures (`<PP>_DeactivateJoin`) et n'active
aucune colonne : c'est sa forme au standard X.13 (1 237 des 1 379 `Seek_` definis) et celle
qu'ecrit le skill `generating-objet-metier`. `SeekAndLoad_<T>` active d'abord les colonnes, puis
appelle `Seek_<Vue>`. Appelee depuis un hook avec l'instance du zoom, une recherche reecrit
l'etat des jointures et des colonnes du tableau et, si elle trouve une ligne, la charge dans
cette instance (page « Select » : la methode « renvoie la première ligne de résultat ») (#641,
#754).

**Regle** : depuis un hook de zoom, une recherche se fait sur une **instance distincte** de celle
du zoom, jamais sur l'instance du zoom.

- Controle d'existence : `Exists_<T>(<cle>)`, qui declare sa propre instance (1 206 des 1 209
  `Exists_` du standard).
- Lecture dont on veut les champs : une instance declaree dans le hook. Standard,
  `gttz500_sql.dhsp`, dans `ZoomAvantWrite` : `recordSQL "gtrsproj.dhoq" Affaire Affaire_Seek`,
  puis `Seek_Affaire(Affaire_Seek, Affaire.Affaire)` -- l'instance du zoom est `Affaire`.

Reactiver toutes les colonnes, ou ne plus couper les jointures, sur l'instance du zoom n'est pas
la forme a suivre : la ligne trouvee resterait chargee dans l'instance que la fiche affiche. Au
standard X.13, aucun des 23 appels de `Seek_` des `ZoomAvantWrite` et `ZoomAvantRewrite` ne recoit
l'instance du zoom.

---

## Hooks Apres* : executes aussi apres un abandon

Les pages « ZoomApresCreation », « ZoomApresModification » et « ZoomApresSuppression » disent que
ces procedures s'executent apres l'ecriture de la fiche **ou apres l'abandon** de l'operation ;
le zoom ne pose `Zoom.Ok` a `'O'` que si l'ecriture s'est bien passee. Tout code qui, dans ces
hooks, depend de la reussite de l'ecriture teste d'abord `if Zoom.Ok = 'O'` -- comme le gabarit
de `generating-zoom-sql` le fait avant `PostInsert` et `PostUpdate`.

Deux pieges (#754), sur un RecordSql dont les champs sont a l'ecran :

- **Pas d'`Init()`** : la page « Init » dit que la methode « initialise un RecordSql à
  espaces » -- ce que l'operateur a saisi est perdu.
- **Pas de recherche sur cette instance** : un `Select` y charge la ligne trouvee par-dessus la
  saisie. Sonder sur une instance distincte (section « Rechercher depuis un hook »).

**Ou mettre a jour une table liee a la fiche** (une table complementaire saisie dans le meme
ecran) : il n'y a pas de regle, cela depend du contexte. L'ideal est de centraliser la mise a
jour des tables liees dans l'objet metier de l'entite, plutot que de la repartir dans les hooks
de l'ecran. Au standard X.13, aucun corps de `ZoomApresCreation`, `ZoomApresModification` ou
`ZoomApresSuppression` n'appelle directement `Insert` ou `Update` (une ecriture deleguee a une
fonction n'est pas vue par cette mesure).

---

## Anti-patterns connus

1. **Deduire un code retour par analogie** -- chaque hook a sa grille : lire sa ligne dans la page « Zoom.Ok ». Un `'I'` qui marche sur `ZoomCreation` ne fait rien sur `ZoomAbandon`, absent de la page. Tester sur la version ERP cible.
2. **Omettre `Standard.<hook>()`** -- meme si le standard est vide aujourd'hui, ca cree une dette de compatibilite ascendante (cf. [overwrite-pattern.md](overwrite-pattern.md) "Pattern canonique de surcharge de procedure", regle 1).
3. **Positionner le flag de retour AVANT `Standard.<hook>()`** -- le standard ecrasera la valeur ou se comportera de maniere imprevue selon le hook.
4. **Compter sur le compilateur pour signaler un mauvais code retour** -- le compilateur accepte `Zoom.Ok = 'Z'` (chaine arbitraire). Le bug est silencieux au runtime.
