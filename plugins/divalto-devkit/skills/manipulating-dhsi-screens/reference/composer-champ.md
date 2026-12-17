# Composer un champ d'impression à partir de plusieurs données

Besoin type : imprimer « prénom nom » d'un contact, ou « code - libellé », dans **une seule** zone,
sans que deux boîtes voisines se chevauchent quand une valeur est longue.

## 1. La forme du standard

Mesure sur les 811 masques d'impression du standard X.13 (pack 223a) : 43 affectations, dans 9
masques, composent avec `&` / `&&` **au moins deux données** la valeur d'un champ imprimé par un
objet du même masque. Ce qui est compté : une ligne du `[diva]` du masque (`[diva_base]` exclu)
de la forme `<instance>.<champ>[(...)] = <membre droit>`, dont le membre droit, chaînes et
commentaire retirés, porte un `&` et au moins deux données `x.y` distinctes, et dont la cible est
imprimée par un `donnee=<record>,<champ>,<instance>` du même masque. Le même critère sans
l'exigence de deux données (un `&` suffit) donne 61 affectations dans 15 masques : ce n'est pas le même
compte, il ajoute 13 affectations dont le membre droit ne nomme qu'une donnée `x.y` et 5 qui n'en
nomment aucune.

Les 43 visent une instance que le masque déclare deux fois : dans `[enregistrements]`, et par une
ligne `Public Record` de son `[diva]`, placée avant la première procédure du `[diva]` (43 sur 43,
9 instances distinctes). 3 des 9 masques l'écrivent `Public Record "<dico>.dhsd" <enregistrement> <instance>`
(l'exemple ci-dessous) ; les 6 autres sans guillemets et avec un seul nom, celui qu'emploie
l'affectation (`Public Record <dico>.dhsd <nom>`). 41 sont écrites dans une
procédure nommée `Bloc_<nom>_Av`, les 2 autres dans une autre procédure du masque. Une procédure
`Bloc_<nom>_Av` n'est pas toujours le traitement Avant de son bloc : au standard, ce nom est
donné 805 fois par `diva_avant=` et 176 fois par `diva_avantgestion=` ; dans l'exemple
ci-dessous, c'est le traitement Avant gestion du bloc 2.

Exemple, `ppiiecr001.dhsi` :

```
[enregistrements]
 "ppfdd.dhsd",,pplib,pplib,6000,0

  [champ]
   ...
   [description]
    donnee=pplib,lib,pplib,1

[diva]
...
Public Record "ppfdd.dhsd" pplib pplib
...
Public Procedure Bloc_2_Av
BeginP
	PPLIB.Lib(1) = PPLIGECR.Individu && "-" & tostring(PPLIGECR.Cordre) & " " & PINDIVIDU.NomUsage && " " & PINDIVIDU.Prenom
	...
```

La ligne `[enregistrements]` déclare l'instance `pplib` ; la ligne 629 du masque,
`Public Record "ppfdd.dhsd" pplib pplib`, la déclare dans son `[diva]` ; un seul `[champ]`
imprime la valeur composée (`donnee=pplib,lib,pplib,1`) ; la procédure `Bloc_2_Av` (ligne 640),
que le bloc 2 nomme par `diva_avantgestion="Bloc_2_Av"`, la compose.

La recette :

1. une **instance dédiée** déclarée dans `[enregistrements]` -- jamais un champ d'une table
   métier détourné de son sens ;
2. la même instance déclarée dans le **code du masque** : une ligne
   `Public Record "<dico>.dhsd" <enregistrement> <instance>` dans le `[diva]`, avant la première
   procédure ou fonction du `[diva]` -- la forme de `ppiiecr001.dhsi` ligne 629, l'une des deux
   formes mesurées (3 masques sur 9 ; les 6 autres écrivent `Public Record <dico>.dhsd <nom>`) ;
   les 43 affectations du standard visent une instance déclarée par un `Public Record` du
   `[diva]`, placé avant sa première procédure : une mesure, pas une règle tirée de la documentation ;
3. la composition dans le traitement **Avant** du bloc qui imprime le champ (le bloc porte
   `diva_avant="Bloc_<nom>_Av"`) -- page « Bloc » : « Ce traitement permet de rechercher des
   données dans des fichiers annexes, de calculer des cumuls, etc. » ; il s'exécute avant chaque
   impression du bloc ([execution-imprime.md](execution-imprime.md) section 2). Le standard
   compose aussi dans un traitement Avant gestion (l'exemple ci-dessus) ;
4. **un seul** `[champ]`, lié par `donnee=<record>,<champ>,<instance>[,<indice>]`, assez large
   pour la valeur composée.

## 2. `&&` plutôt que `&`

Page de documentation « Opérateurs de concaténation » (chapitre « Diva : Manuel de référence ») :
« L'opérateur & concatène les deux variables sans tenir compte de leur contenu. L'opérateur &&
concatène la partie gauche du premier opérande avec le second opérande. » ; « a && j est équivalent
à left(a) & j ». L'exemple du standard ci-dessus emploie `&&` après chaque champ alpha de
longueur fixe (`PINDIVIDU.NomUsage && " " & PINDIVIDU.Prenom`) et `&` après une constante ou un
`tostring(...)`. La syntaxe de base du langage est dans le skill `coding-diva-advanced`
([syntaxe-de-base.md](../../coding-diva-advanced/reference/syntaxe-de-base.md)).

## 3. Dans le masque ou dans un module ?

Le standard compose surtout dans le masque (43 cas) ; quelques modules chargés par des masques
composent aussi un champ imprimé (7 affectations dans 4 modules, dont une en `&=`). Composer dans le masque est
simple, et se refait dans chaque masque. Un module à soi évite de dupliquer la même composition
dans plusieurs éditions, au prix d'un module de plus à déclarer et à maintenir.

## 4. Qui fait quoi

| Étape de la recette | Outil |
|---|---|
| 1. déclarer l'instance dans `[enregistrements]` | `dhsi_modify.py --action ajouter-enregistrement --fichier <dico>.dhsd --enregistrement <table> --instance <instance> --dictionnaire <chemin du dico>` ; autre voie, et celle d'un refus du script : **l'éditeur Xwin**, boîte de dialogue « Enregistrements » (page « Enregistrements », chapitre « Utiliser l'éditeur de Masques imprimante : Manuel de référence ») : « Pour ajouter un enregistrement à la liste, garnissez les zones Dictionnaire, Enregistrement et Instance puis cliquez sur le bouton Ajouter. » |
| 2. déclarer la même instance dans le code du masque (`Public Record "<dico>.dhsd" <enregistrement> <instance>` dans le `[diva]`) | `patch_file.py` du skill `writing-diva-files`, dans la zone `[diva]`, avant la première procédure ou fonction du `[diva]` : `patch_file.py --path <masque> --op insert --position before --anchor "<ligne de la première procédure ou fonction du [diva]>" --content-file <fichier UTF-8 qui porte la ligne Public Record>`. Si le `[diva]` n'a aucune procédure ni fonction (326 des 811 masques du standard), ou si l'ancre revient ailleurs dans le fichier (dans un masque de surcharge, le `[diva_base]`, copie du code du standard, peut répéter la ligne : le script refuse, « Ancre matchee 2 fois, attendu 1 », et n'écrit rien), par numéro : `patch_file.py --path <masque> --op insert --line <N> --position before --expect-content "<texte exact de la ligne N>" --content-file <fichier UTF-8 qui porte la ligne Public Record>`, N étant la ligne de la première procédure ou fonction du `[diva]` ou, s'il n'en a aucune, celle du `[/diva]` qui le ferme |
| 3. nommer le traitement Avant du bloc (`diva_avant="Bloc_<nom>_Av"`) | `dhsi_modify.py --action set-cle-bloc --bloc <ident_unique> --cle diva_avant --valeur Bloc_<nom>_Av` quand le bloc le permet ; sinon (le bloc porte déjà un traitement Avant gestion, par exemple) **l'éditeur Xwin**, boîte de dialogue « Bloc » |
| 3. écrire la procédure `Bloc_<nom>_Av` dans le `[diva]` | `patch_file.py` du skill `writing-diva-files` |
| 4. poser le `[champ]` lié à l'instance (`donnee=`) | **l'éditeur Xwin** : `dhsi_modify.py` n'ajoute pas d'objet ; il change ensuite la valeur d'une clé existante du champ posé (`set-attribut`) |

`set-cle-bloc` ne pose un traitement que si chaque clé déjà présente dans le bloc a été vue,
dans un même bloc du standard, avant ou après lui. `diva_avant` et `diva_avantgestion` ne se
rencontrent dans aucun des 13 374 blocs du standard X.13 : dans le bloc 2 de l'exemple, qui porte
`diva_avantgestion`, poser `diva_avant` est refusé et se fait dans l'éditeur Xwin.
`ajouter-enregistrement` écrit la ligne dans la forme de celles du masque (5 ou 6 champs) et, pour
un `.dhsd`, la `Taille=` de la table lue dans le dictionnaire passé par `--dictionnaire`. Détail
des actions : [comparer-modifier.md](comparer-modifier.md) section 2.
