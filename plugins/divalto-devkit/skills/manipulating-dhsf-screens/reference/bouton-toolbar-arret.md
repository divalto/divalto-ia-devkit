# Bouton de toolbar qui declenche du code -- le point d'arret

Un bouton de toolbar n'a **pas** de hook `[traitements]` comme un `[champ]` : il ne porte
pas de `diva_apres`. Son traitement est l'un des trois que donne la page « Boutons » de la
documentation Divalto : une chaine de touches, une procedure Diva du masque, ou un **point
d'arret**, que le module du zoom intercepte par son numero. Cette page traite du point d'arret :
c'est la forme du standard (21 074 `wetype_trait=arret` contre 23 `wetype_trait=procedure` dans
les masques du standard X.13), et celle qui rend la main au module du zoom (#566).

## 1. Cote masque -- le bouton

```ini
[ressources]
 [toolbar]
  ident="ZOOM"
  [item]
   [param_bouton]
    wnom=".TOOLBAR"
    wtexte="Mon action"
    wid_ressource="MON_ACTION"
    wetype_trait=arret
    warret=<code>
```

- `wetype_trait=arret` + `warret=<code>` : le traitement du bouton est le point d'arret
  `<code>` -- c'est la forme des boutons du gabarit de zoom (`PREMIER` `warret=8`,
  `DERNIER` `warret=9`, `FILTRE` `warret=10`).
- Un bouton a **un seul** type de traitement -- page « Boutons » : « Choisissez entre generation
  de caracteres, point d'arret ou point de traitement » :
  - une chaine de touches (`wtrait_chaine`) ;
  - un point d'arret (`wetype_trait=arret` + `warret`), numero « compris entre 1 et 65535 » (page
    « XmeToolbarAddButton ») ;
  - une **procedure Diva** (`wetype_trait=procedure` + `wtrait_diva="<procedure>"`), definie dans le
    `[diva]` du masque -- au standard, `wmez205_sql.dhsf` (bouton l. 2322, procedure l. 2493),
    `gteedtrfa000.dhsf` (l. 10346). Ce que dit [dhsf-structure.md](dhsf-structure.md), « Le
    `[diva]` du masque se compile seul », vaut pour elle : elle ne voit pas les procedures du module
    du zoom. Le point d'arret, lui, rend la main au module : c'est la forme a prendre quand le
    traitement en a besoin.

  Le type se declare par `wetype_trait`. Au standard, sans `wetype_trait`, un `warret` est toujours
  accompagne d'une chaine (`wtrait_chaine`) -- 1 939 boutons de toolbar, 652 choix de menu ; dans le
  gabarit de zoom, `DUPLIQ` : `warret=5` et `wtrait_chaine="#ctrl_insert"` -- et aucun bouton ne porte
  un `warret` seul. Lequel s'execute alors n'est pas verifie : pour un point d'arret, ecrire
  `wetype_trait=arret`.
  La page « XmeToolbarAddButton », qui ajoute un bouton par le code, ne permet que le point d'arret
  ou la chaine (« il n'est pas possible ici de generer un point de traitement »).
- Le bouton doit etre **identifie**. Dans le masque, l'identifiant est `wid_ressource` :
  l'**Identifiant** de la page « Boutons », « Mnemonique permettant d'identifier le bouton (ou le
  choix) de maniere unique dans la barre d'outils (ou le menu) », parametre du bouton de la feuille
  de styles « pris en compte a la creation d'un bouton de barre d'outils ou d'un choix de menu ».
  Page « XmeToolbarAddButton » (ajout par le code) : « En final, le bouton doit etre obligatoirement
  identifie : si ce parametre est absent, il faut que le parametre <Bouton> soit present et que la
  zone Identifiant du cadre Ressources soit renseignee dans la feuille de styles » -- l'identifiant
  peut donc venir de la feuille de styles. Renseigner `wid_ressource` est la forme du standard X.13 :
  aucun des 42 780 boutons de toolbar a traitement n'en est depourvu. Un bouton pose dans une page
  (`[bouton_graphique]`) n'est pas concerne.
- `wnom` n'est **pas** un nom libre : c'est le **nom du bouton dans la feuille de styles**
  (page « Bouton »). Un bouton a libelle propre (`wtexte`) prend le style generique
  `wnom=".TOOLBAR"` (2 973 boutons a traitement du standard ; `.BOUTON` : 21) ; un bouton
  predefini prend son nom (`AIDE`, `OK`, `ZOOM`...), avec un `wid_ressource` du meme nom.
  Dans les toolbars du standard, les seuls noms commencant par un point sont `.TOOLBAR`,
  `.BOUTON` et `.MENU` (1 fois) : un nom invente (`.MON_ACTION`) n'y figure pas.
- Un bouton sans `wid_ressource` ni `wnom` compile, et le masque s'ouvre sans erreur (essai,
  #832). Le bouton reste a identifier parce que la documentation l'impose ; le linter signale un
  bouton sans `wid_ressource` (regle `E23` du skill `linting-diva-code`), sans lire la feuille de
  styles.

## 2. Cote code -- ou le numero arrive

Le numero arrive dans `Harmony.DataArret` (et `Harmony.Arret`) -- page « Parametres de
sortie des fonctions de saisie » de la documentation Divalto. Dans le module d'un zoom, traiter
le bouton dans **`ZoomArret`** : c'est la que le standard traite ses boutons (`gttz000_sql.dhsp`,
`Public Procedure ZoomArret`, commentee « executee si point d'arret en mode fiche ou liste », qui
teste `Harmony.Dataarret = 5001`, `5002`...). La documentation la dit appelee « lorsqu'un point
d'arret est declenche a l'occasion de la saisie » -- d'une fiche, d'une ligne de tableau en
saisie, de la cle (page « ZoomArret »).

```diva
Public Procedure ZoomArret
Beginp
	Switch Harmony.Key
	Case Harmony.DataArret = <code>		; bouton Mon action
		Mon_Traitement
	Endswitch
Endp
```

En consultation, c'est `ZoomConsult` qui est executee, « apres une action de l'utilisateur en
consultation (tous modes d'affichage) » (page « ZoomConsult »). Quand le zoom peut etre en
consultation au moment du clic, reprendre les memes numeros dans `ZoomConsult`, comme le fait
`gttz000_sql.dhsp` (l. 3740-3817 : memes `5001`, `5002`).

## 3. Choisir le numero -- tous les canaux partagent le meme

`Harmony.DataArret` ne dit pas **d'ou** vient le numero : un bouton `warret=<code>`, un
champ `microbol_click=<code>` (clic souris), une touche de `[touches]`, un `point_arret=`
ou `arret=` de champ arrivent tous dans le meme `Case`. Le gabarit de zoom pose lui-meme
`microbol_click=8002` sur ses champs : `8002` n'est pas libre.

Avant d'allouer un numero, le chercher dans **le masque et son source de traitement** :

- `warret=` des boutons **et des choix de `[menu]`** (meme `[param_bouton]`), `microbol_click=`,
  `microbol_avant=`, `microbol_apres=` (arret avant / apres la saisie de la donnee, page « Traitements »),
  `point_arret=`, `arret=`, `arret_dem_saisie=`, valeurs de `[touches]` ;
- `Harmony.DataArret` / `Harmony.Arret` dans le source (`Case ... = <code>`, et les
  gardes de plage `in(...)`) ;
- dans une surcharge, le masque **et** le source standard surcharges.

Un partage peut etre **voulu** : le standard donne souvent a une touche, a un choix de menu
et a un bouton le meme numero pour une meme action (`a5ez200_sql.dhsf` : `warret=5004` dans
le `[menu]` et dans la `[toolbar]` ; 103 masques sur 1 135 partagent ainsi un numero de
bouton, dont 96 avec `[touches]`). Un partage non voulu fait executer le meme `Case` par
les deux canaux, sans erreur de compilation.

### Plage du specifique : 1000 a 1999

Les numeros d'arret **1000 a 1999** sont reserves au specifique : y prendre le numero d'un
bouton, d'une touche ou d'un point d'arret ajoute. Le standard X.13 y place peu de numeros --
71 valeurs `warret=` sur 24 010, dans 15 masques sur les 2 360 qui portent un `warret=`, et 9
`Harmony.DataArret = 1xxx` dans les sources --, mais il en place : **verifier, pour le masque vise, qu'un numero y est
libre**, dans le masque standard, sa surcharge et les sources du zoom.

`scripts/find_free_arret.py` propose le premier numero libre de la plage :

    py manipulating-dhsf-screens/scripts/find_free_arret.py --masque <masque standard .dhsf> [--masque <surcharge u.dhsf>]
        --source <module du zoom .dhsp> [--source <surcharge .dhsp>] [--plage 1000-1999] [--count 1]

Il lit, dans les masques, `warret=` (boutons et choix de menu), `microbol_click=`,
`microbol_avant=`, `microbol_apres=`, `point_arret=`, `arret=`, `arret_dem_saisie=` et les valeurs
de `[touches]` ; dans les sources et dans le code `[diva]` des masques, `Harmony.DataArret` ou
`Harmony.Arret` compare a un numero, les `Case` d'un `Switch` ou d'un `Switch2` sur
`Harmony.DataArret` (`Case <n>`, `Case Vsw = <n>`, `Vsw in (...)` -- `Vsw` est la valeur du
`Switch`), les gardes de plage `in(a..b)` et les numeros `<Arret>n` des boutons ajoutes par
`XmeToolbarAddButton`. Ce qu'il reconnait sans pouvoir le resoudre -- une constante
(`= C_ARRET_X`), un `<Arret>` calcule (`"<Arret>" ToString(...)`), une comparaison `>=`, `<=`,
`<>` -- est rendu dans `non_resolus`, a verifier a la main : les numeros proposes n'en tiennent pas
compte -- relire `non_resolus` avant de retenir un numero. Le numero propose est libre **dans les
fichiers lus** : passer tous les sources du zoom, standard et
surcharge. Sortie JSON ; code retour 0 = au moins un numero libre, 1 = aucun dans la plage,
2 = erreur.

### Plages a eviter

| Plage | Pourquoi |
|-------|----------|
| `1..999` | Reservee au zoom par la documentation Divalto (« Points d'arret du Zoom » : aide `1`, onglet `2`, tableau `3`, menu `4`, boutons `5..49`, impressions `70..79`, le reste reserve). Les boutons du gabarit y sont numerotes (`5`, `6`, `8`, `9`, `10`). |
| `7000..7099` | Arrets communs du standard sur des touches : 5 390 valeurs de `[touches]` des masques du standard X.13 dans la plage, dont `f1=7000` (4 170), `f1=7001` (610), `f1=7016` (175). |
| `8000..8299` | Arrets communs du standard : `8002` = clic souris (`microbol_click`, pose par le gabarit sur ses champs), `8100`..`8102` (1 384 boutons chacun), `8007`, `8200`. |
| `9000..9999` et `11000..65000` | **Numeros de zoom.** Le standard aiguille des arrets de ces plages vers l'ouverture d'un zoom : 104 gardes `Harmony.DataArret in (9000..9999, 11000..65000)` dans 100 sources du standard X.13, dont 93 suivies, dans les 3 lignes, d'un `Zoom_Call(...)` (`gttz030_sql.dhsp`, l. 364-365 : `Zoom_Call(harmony.DataArret)`) ; parfois sous condition (`gttz000_sql.dhsp`, l. 4464 : seulement sous `Harmony.Key = K_F8`, et certains numeros renvoyes vers d'autres zooms). Un numero de ces plages peut donc declencher un comportement du standard -- dans la surcharge d'un tel zoom, des que `Standard.ZoomArret()` s'execute avant votre `Case`. Les 447 boutons du standard numerotes dans ces plages portent tous un numero de zoom declare dans `a5tczoom`. |
| `10000..10999` | Arrets communs du standard sur des touches : 68 206 valeurs de `[touches]` des masques du standard X.13 dans la plage, dont `shift_f6=10000` (33 733 -- appel de note), `ctrl_f6=10300` (13 148), `shift_f6=10020` (4 686). |

## 4. Ouvrir une page popup depuis l'arret : `Saisie_Page`

Cas typique : un bouton de toolbar d'un zoom (point d'arret) ouvre une page popup du masque
(`[page]` de `type=fenetre`) ou l'utilisateur saisit une valeur, puis le code traite cette valeur.

### `Saisie_Page` rend la main quand la saisie de la page s'interrompt

`Saisie_Page(<masque>, <page>)` lance la saisie de la page et **ne rend la main a l'instruction
suivante qu'une fois cette saisie interrompue** : validation, abandon, ou point d'arret de la page
(piege de touche, bouton). Le code qui suit n'est donc pas execute avant que l'utilisateur ait agi.
C'est le comportement de la saisie de masque decrit par la documentation Ywpf (« Principes generaux
de la saisie d'un masque ») : au point d'arret, Ywpf redonne le controle au programme appelant,
dont l'execution reprend derriere l'instruction qui a lance la saisie.

Le standard s'appuie sur ce comportement : sur 69 appels de `Saisie_Page` dans les sources X.13,
68 sont suivis, dans les lignes qui suivent, d'un test de `Harmony.Key`, `Harmony.Retour`,
`Harmony.Arret` ou `Harmony.DataArret`.

**Le code qui suit doit tester la touche de sortie avant de lire les champs** : `K_F10` = page
validee ; toute autre valeur (abandon, piege de touche) = ne rien traiter, ou boucler.

```
Public Procedure ZoomArret
Beginp
	Switch Harmony.Key
		Case Harmony.DataArret = C_ARRET_TRAITER          ; bouton de toolbar
			Saisie_Page(Zoom.MsqEcran, C_PAGE_POPUP)
			If Harmony.Key = K_F10                        ; page validee
				Traiter_Valeur(ZZPOPUP.Valeur)
				ZoomReactualiserListe
			Endif
	Endswitch
Endp
```

Exemple standard du meme cas : `cctzpretech_sql.dhsp`, procedure `ZoomArret`, arret `5001`
(page popup 13 de `ccezpretech_sql.dhsf`).

Quand la page porte ses propres pieges de touche (tout cocher, tout decocher...), `Saisie_Page`
rend la main a chacun d'eux : le standard l'appelle alors dans une boucle
(`gttz500_sql.dhsp`, `Saisie_Page_Duplication_Affaire_Gpa`) :

```
	Repeat
		Saisie_Page(Zoom.MsqEcran, C_PAGE_POPUP)
		Switch2 Harmony.Key
			Case K_F5  | Tout_Cocher                        ; piege de touche de la page
			Case K_F9  | Fini = True                        ; sortie sans validation
			Case K_F10                                      ; validation
				Fini   = True
				Retour = 0
		Endswitch
	Until Fini = True
```

### Si le champ lu apres la validation est vide

`Saisie_Page` n'en est pas la cause. A verifier :

- **la touche de sortie** : sans test de `Harmony.Key`, une sortie par abandon passe dans le meme
  code que la validation ;
- **l'enregistrement du champ** : un champ de la popup est lie a un enregistrement que le
  programme du zoom doit declarer `Public` (documentation Ywpf : « obligation de declarer PUBLIC les
  enregistrements aussi utilises dans le masque »). Dans l'exemple standard, l'enregistrement de la
  popup est declare `Public Record` dans un include du zoom **et** dans le `[diva]` du masque, sous
  le meme nom d'instance.

### Controler, puis traiter la valeur

- Le **controle** de la valeur se place dans le traitement apres champ (`diva_apres`) du champ de
  la popup : refus par `Harmony.Retour = XMENEXT_TRAITEMENT_AVANT`, jamais apres un traitement
  reussi -- [composant-champ.md](composant-champ.md), section `[traitements]`.
- Le **traitement** de la valeur validee se place apres `Saisie_Page`, sous le test
  `Harmony.Key = K_F10` : il ne s'execute alors que si l'utilisateur a valide la page.
