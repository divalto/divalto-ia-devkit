# Un zoom n'est pas un programme classique

## Contenu

- Cle de masque et identifiant de tableau
- Traiter la selection multiple
- Rafraichir la liste

---

Un Zoom SQL et un programme classique ont, pour des besoins equivalents, des API distinctes.
Le compilateur ne signale pas la confusion : le code compile, puis casse a l'execution.

Sources : les pages de la documentation Divalto, citees par leur nom exact et lisibles par
l'outil `search_documentation` de diva-mcp ; des mesures sur les sources du standard X.13
(`.dhsp`, `.dhsf`, `.dhsi`).

Ce qui s'ecrit dans les hooks du zoom -- phases d'execution de `ZoomAvantInput` et
`ZoomAvantConsult`, unicite, recherche depuis un hook, hooks `Apres*` -- est dans
[zoom-hooks-reference.md](zoom-hooks-reference.md).

---

## Cle de masque et identifiant de tableau

**Dans un zoom, la cle du masque est `Zoom.MsqEcran`, jamais `MZ.MeCle`.** La page
« Zoom.MsqEcran » le dit : elle « contient le nom du fichier objet du masque d'écran du zoom ».
`MZ.MeCle` est la cle
qu'emploient les programmes classiques ; dans le code d'un zoom, elle peut designer le masque
d'un autre ecran.

| Besoin | Programme classique | Zoom SQL (son module `.dhsp` et le `[diva]` de son masque) |
|---|---|---|
| Cle du masque | `MZ.MeCle` | `Zoom.MsqEcran` |
| Identifiant du tableau principal | -- | `Zoom.IdTableau`, sans calcul |
| Identifiant d'un autre tableau | `XmeListGetId(MZ.MeCle, <page>, '<NomTableau>', <ligne>)` | `XmeListGetId(Zoom.MsqEcran, <page>, '<NomTableau>', <ligne>)` |

> **Le piege (#574).** `XmeListGetId(MZ.MeCle, ...)` dans le code d'un zoom designe un tableau du
> masque d'un autre ecran. Ce n'est pas la fonction qui est en cause : c'est la **cle de
> masque**. Retoucher le numero de page ou le nom du tableau est une fausse piste.

`XmeListGetId` reste utilisable dans un zoom : seule la cle change. La page « XmeListGetId »
identifie un tableau par le nom du fichier masque, le numero de page et le nom du tableau --
avec le masque d'un autre ecran, le tableau designe n'existe pas.

**Au standard X.13** : les 91 appels `XmeListGetId(MZ.MeCle, ...)` sont tous hors des fichiers
de zoom, et les 29 appels `XmeListGetId(Zoom.MsqEcran, ...)` tous dans un zoom (son module ou
le `[diva]` de son masque).

---

## Traiter la selection multiple

Pour traiter par programme les lignes cochees du tableau d'un zoom (donnee de controle
`RowInfo`, instance `ZoomSelection`), appeler **`ZoomTraiterSelection(<module>, <procedure>)`** :

```diva
Module "xzoom7.dhop"            ; necessaire pour appeler ZoomTraiterSelection

Public Procedure Traiter_Cochees
Beginp
	; module a espace : la procedure est cherchee dans le module de traitement du zoom
	ZoomTraiterSelection(' ', 'Traiter_Une_Ligne')
Endp

Public Procedure Traiter_Une_Ligne
Beginp
	; appelee une fois par ligne cochee : le RecordSql du zoom est deja lu sur cette ligne
	; ... lire et traiter les champs du RecordSql du zoom ...
	; laisser Zoom.Ok a 'O' pour passer a la ligne suivante
Endp
```

Ce que disent les pages « Sélection multiple » (chapitre « Zoom SQL : Manuel de référence ») et
« ZoomTraiterSelection » :

- la procedure nommee est executee **pour chaque ligne selectionnee** ;
- pour chaque ligne, le zoom execute la sequence **`ZoomApresRead`** avant l'appel, et pose
  `Zoom.Ok` a `'O'` ; il interrompt le traitement si `Zoom.Ok` n'est plus `'O'` au retour de la
  procedure, ou si l'operateur appuie sur Echap ;
- un module a espace fait chercher la procedure dans le module de traitement du zoom
  (`Zoom.ModTrait`) ;
- la fonction rend `'E'` si la procedure n'existe pas, sinon `Zoom.Ok` apres la derniere ligne ;
- il faut declarer le module `xzoom7.dhop`.

Pour seulement **compter** les lignes cochees : `XmeListSelectionCount(Zoom.IdTableau)`.

### Ne pas parcourir le tableau soi-meme

Une boucle `XmeListBegin` / `XmeListNext(Zoom.IdTableau, <Ligne>)` qui lit la donnee de
controle ne traite pas les bonnes lignes (#576). La documentation dit pourquoi le RecordSql ne
suit pas :

- les fonctions de lecture d'un tableau **ne garnissent pas** les donnees affichees sur la
  ligne, sauf si elles font partie de l'enregistrement passe en `Ligne` (page « Gestion de la
  liste associée à un tableau ») : lire une ligne par `XmeListNext` ou `XmeListCurrent` ne
  repositionne pas le RecordSql dont les colonnes sont affichees ;
- avec une donnee de controle, `Ligne` doit etre l'enregistrement « tableau » declare dans le
  masque (page « XmeListCurrent »).

Ni le RecordSql ni `G1T2` ne sont cet enregistrement (#572) : `G1T2` est l'enregistrement
« Tableau ventilations » du dictionnaire `gtfdd.dhsd`, pas un enregistrement commun aux tableaux de
zoom.

**Au standard X.13** : `ZoomTraiterSelection` est appele 225 fois dans 186 sources, et aucune
ne parcourt le tableau d'un zoom par `XmeListBegin`, `XmeListNext` ou `XmeListCurrent` sur
`Zoom.IdTableau`.

---

## Rafraichir la liste

`ZoomReactualiserPage` relit les lignes de la page en cours sans perdre l'element courant ;
`ZoomReactualiserListe` re-execute la requete et reaffiche le tableau depuis le debut, en
perdant l'element courant (pages « ZoomConsult » et « ZoomReactualiserListe »). Les deux
demandent `Module "xzoom7.dhop"`, et la documentation les montre appelees dans `ZoomConsult` ou
`ZoomApresModification`.

La page « XmeListGetOffset » pose une contrainte sur cette fonction : « XmeListGetOffset NE peut
être appelée QUE si la page de masque contenant le tableau est la page courante ». Elle ne vaut pas
pour toute fonction `XmeList*` : `XmeListGetId` recoit le masque **et** le numero de page, il ne
depend pas de la page courante.

**Ou placer l'appel** :

| Situation | Ou appeler | Appui |
|---|---|---|
| Traitement lance depuis la liste (bouton, menu, point d'arret) | dans la procedure qui recoit le point d'arret : `ZoomArret` en saisie, `ZoomConsult` en consultation -- le standard traite ses boutons dans les deux (page `reference/bouton-toolbar-arret.md` du skill `manipulating-dhsf-screens`) ; apres une modification de fiche, dans `ZoomApresModification` | pages « ZoomArret », « ZoomConsult » et « ZoomApresModification » ; 170 des 315 appels du standard sont dans `ZoomConsult` |
| Popup ouverte par votre code (`XmeInput(..., xme_mode_gosub)`) | apres le `XmeRet` qui la referme, dans la procedure qui l'a ouverte ou son appelant | page « XmeRet » : il restaure le contexte, page courante comprise ; standard : `a5tz203_sql.dhsp`, ou `Saisir_Rang` ouvre puis referme la popup et `Selection_multiple_Rub` rafraichit ensuite par `ZoomReactualiserListe` (l'appel `ZoomReactualiserPage` y est en commentaire) |

**Au standard X.13** : 315 appels de `ZoomReactualiserPage` et `ZoomReactualiserListe` dans 165
sources ; 207 dans un hook `Zoom*` (dont 170 dans `ZoomConsult`), aucun dans
`ZoomAvantConsult` ; 106 dans une procedure du module qu'aucun champ d'un masque de meme nom
n'appelle ; 2 dans le `diva_apres` d'un champ, tous deux sur une page qui porte le tableau.
