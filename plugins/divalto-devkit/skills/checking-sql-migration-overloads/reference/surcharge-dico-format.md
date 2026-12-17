# Format du dico de surcharge (zone u)

Les champs specifiques ajoutes par le distributeur vivent dans des **overlays de
surcharge** : fichiers `.dhsd` (texte, **ISO-8859-1 / CP1252**) du dossier
`fichiers` du projet (ex. `a5ddu.dhsd`, `gtfddu.dhsd`, `ccfddu.dhsd`, ...).

## Overlay de surcharge vs dico complet

| | Overlay de surcharge | Dico complet |
|--|----------------------|--------------|
| Declare ses tables via | `[TABLEU]` | `[TABLE]` (+ `[CHAMPS]`) |
| Contenu | uniquement les ajouts | toutes les colonnes |
| Exemple | `a5ddu.dhsd`, `gtfddu.dhsd` | `gtfdd.dhsd`, `ccfdd.dhsd`, `mifdd.dhsd` |

**Discriminant retenu** : un dico est un overlay de surcharge **s'il contient au
moins un bloc `[TABLEU]`**. On n'extrait **aucune colonne** d'un dico complet (sans
`[TABLEU]`), sinon on confondrait des champs standard avec des champs specifiques.

Le dico complet **du meme module** que l'overlay (`gtfddu.dhsd` -> `gtfdd.dhsd`,
`a5ddu.dhsd` -> `a5dd.dhsd`) est pourtant **lu**, pour deux choses seulement :

- la **hierarchie des zones** : le decoupage d'une zone u en sous-zones peut n'y etre
  declare que la (voir plus bas) ;
- la **definition de repli** d'un champ que l'overlay place sans le definir (`Nature=`,
  `Flags=`).

Jamais le dico d'un **autre** module : un meme nom de zone ou de champ existe dans
plusieurs modules, avec des definitions differentes. Si le dico complet du module est
absent du dossier, le rapport le signale (`warnings`).

## Structure d'un overlay

```
[CHAMP]                              <- definition d'un champ specifique
Nom=vil2,Ville abrege,1             <- nom = nom de la colonne SQL (en MAJUSCULES)
Gel=1
Nature=50                            <- type (-> nature_to_size -> defaut)
Flags=n,1,n,n,n,n,n,n                <- 4e parametre = masque SQL (o = pas une colonne)
...
[CHAMPR]                             <- zones reservees (decoupage des zones u)
nom=UA5Adr                           <- conteneur U<Table> -> table A5Adr
[CHAMPL]
Nom=vil2,1,0,0,N,1                   <- champ place dans la zone u de A5Adr
[/CHAMPL]
nom=Umuser                           <- conteneur U<Table> -> table mUser
[CHAMPL]
Nom=Conf,1,0,0,N,1
Nom=CodeLang,5,0,0,N,1
[/CHAMPL]
[/CHAMPR]
[TABLEU]                             <- table surchargee (nom canonique)
Nom=A5Adr,Enregistrement adresse,1
[TABLEU]
Nom=mUser,Utilisateur,1
```

## Sous-zones : une zone u decoupee

Une zone u peut etre decoupee en **sous-zones**, elles-memes decoupees en champs :

```
[CHAMPR]
nom=UT020                            <- zone u de la table T020 (dico complet gtfdd)
[CHAMPL]
Nom=Ut020_sav,1,0,0,N,1              <- sous-zone
Nom=Ut020_dav,11,0,0,N,1             <- sous-zone
[/CHAMPL]
...
nom=Ut020_dav                        <- (overlay gtfddu) : les champs de la sous-zone
[CHAMPL]
Nom=UEvtNoA,1,0,0,N,3
Nom=uconf2,10,0,0,N,1
[/CHAMPL]
```

La table SQL est celle de la zone **racine** : `UEvtNoA` est une colonne de `T020`. Il
n'existe pas de table `T020_DAV`. On remonte de zone en zone jusqu'a la racine, y compris
a travers un `[UNION]` (`UG1T1` > `[UNION]` > `U_Zones_Dist` -> table `G1T1`).

## Regles de detection des colonnes specifiques

1. Ne traiter que les fichiers ayant des `[TABLEU]` (overlays).
2. Dans `[CHAMPR]`, ramener chaque conteneur a sa **zone racine** (sous-zones, ci-dessus),
   et ne retenir que les racines **prefixees `U`/`u`** (la zone u). Le nom de table =
   racine sans le `U` initial (`UA5Adr` -> `A5Adr`), recale sur le nom canonique d'un
   `[TABLEU]` quand il existe.
3. `Filler` (bourrage de l'enregistrement) est **ignore** : ce n'est pas une colonne SQL.
4. Un champ dont le **4e parametre de `Flags=`** vaut `o` est **masque SQL** : ce n'est
   pas une colonne (une sous-zone, un groupe, une zone tableau). Les champs qu'il contient
   restent des colonnes. Le 3e parametre (masque ODBC) ne decide rien. Sans `Flags=`, le
   champ est visible. Les champs masques sont listes a part dans le rapport.
5. **Nom de colonne SQL = `Nom=` du champ, en MAJUSCULES -- jamais `NomOdbc=`.** Mesure
   sur les scripts du standard X.13 : des champs dont `NomOdbc` differe du nom, 141 y sont
   cites sous leur nom, aucun sous leur `NomOdbc`. Deux champs peuvent d'ailleurs porter le
   meme `NomOdbc` : le prendre pour nom ferait disparaitre une colonne.
6. **Tableau** : une colonne par indice, suffixee `_0001` .. `_000K`, nommee d'apres le
   champ qui **porte la valeur** :
   - champ tableau (`Nature=1,0*4`) : `TST_TAB_0001` .. `TST_TAB_0004` ;
   - zone tableau **masquee** qui contient un champ (`FamTb`, `Nature=8*3`, masquee, contient
     `Fam`) : `FAM_0001` .. `FAM_0003` -- le nombre d'indices vient de la zone, le nom du champ.
   - Un tableau dans un tableau n'est pas decode : colonne en defaut incertain, a verifier.
7. Type = via le `Nature=` du bloc `[CHAMP]` (overlay, sinon dico complet du module). Un
   champ reference dans une `[CHAMPL]` mais **sans bloc `[CHAMP]`** (ex. `Conf`) a un type
   indecodable -> defaut incertain (`''`, marque `⚠`).

> Le flag `Gel` n'est **pas** un discriminant fiable (`Gel=1` cote surcharge ici,
> `Gel=3` cote standard ailleurs). On se fie a l'appartenance a un overlay
> `[TABLEU]` + zone u `[CHAMPR]`.

## Nom de table SQL

Le nom de table SQL est l'uppercase du nom Divalto (`A5Adr` -> `A5ADR`,
`MIcpEntite` -> `MICPENTITE`). Le matching avec le nom de table d'un INSERT se
fait en **insensible a la casse**, apres avoir retire un eventuel prefixe de
schema (`dbo.`) et les crochets (`[T020]` -> `T020`).
