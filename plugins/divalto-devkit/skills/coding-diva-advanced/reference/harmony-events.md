# Harmony -- Evenements et codes touches

Le record `Harmony` expose les evenements clavier, souris et systeme dans les ecrans (Zooms). Les champs sont lus dans les procedures d'arret (`ZoomArret`).

## Champs evenementiels

| Champ | Type | Role |
|-------|------|------|
| `Harmony.Key` | X | Code touche pressee (code Harmony, pas ANSI) |
| `Harmony.Arret` | integer | Identifiant du point d'arret (champ ou custom 5001, 8002...) |
| `Harmony.DataArret` | integer | Numero du point d'arret courant (documentation « Parametres de sortie des fonctions de saisie », avec `Harmony.Arret`) : bouton `warret`, clic `microbol_click` (`8002` sur les champs du gabarit de zoom), touche de `[touches]`... Choisir un numero : [bouton-toolbar-arret.md](../../manipulating-dhsf-screens/reference/bouton-toolbar-arret.md) du skill `manipulating-dhsf-screens` |
| `Harmony.Sourisbout` | code | Bouton souris (`RIGHT_BUTTON`, `LEFT_BUTTON`) |
| `Harmony.Sourisclic` | code | Type de clic (`DOUBLE_CLICK`, `SINGLE_CLICK`) |
| `Harmony.Retour` | code | Point de reprise de la saisie quand la main revient a Ywpf : une des 16 valeurs `XMENEXT_*` de la page « Points de reprise dans la saisie du masque » (ex. `XMENEXT_SIMULATION_TOUCHE`, `XMENEXT_POINT_SEQUENCE`) ; a l'impression, Ymig attend une valeur `XMINEXT_*` (page « Retour à l'impression après un point de traitement ») |
| `Harmony.Cplretour` | code | Complement de `Harmony.Retour` : la touche a simuler (`K_F8`, `K_F7`...) pour `XMENEXT_SIMULATION_TOUCHE`, le numero de point de sequence pour `XMENEXT_POINT_SEQUENCE` ; a l'impression, le numero du bloc pour `XMINEXT_AUTRE_BLOC` |
| `Harmony.DataModif` | boolean | Flag record modifie |
| `Harmony.PopupMenu` | | Declenchement menu contextuel |

## Codes touches courants

```
K_F1 .. K_F16
K_SHIFT_F1 .. K_SHIFT_F16
K_CTRL_F1 .. K_CTRL_F16
K_ALT_F1 .. K_ALT_F16
```

## Pattern ZoomArret

```
ZoomArret()
    Switch Harmony.Key
        Case K_F8
            Zoom_Call(Harmony.Arret)    ; Ouvrir sous-zoom sur le champ
        Case Harmony.DataArret = 8002   ; Clic dans la liste
            If Harmony.Sourisbout = RIGHT_BUTTON
                ; Menu contextuel
            ElsIf Harmony.Sourisclic = DOUBLE_CLICK
                Harmony.Retour = XMENEXT_SIMULATION_TOUCHE
                Harmony.Cplretour = K_F8
            EndIf
    EndSwitch
```

### Simulation de touche

Pour simuler un appui clavier (ex: ouvrir un sous-zoom au double-clic) :

```
Harmony.Retour = XMENEXT_SIMULATION_TOUCHE
Harmony.Cplretour = K_F8    ; touche a simuler
```

## Retour d'un hook `Function Char` : son sens est fixe par l'appelant

Un hook ecrit en `Function Char` (traitement `_Av` ou `_Ap`, point d'entree d'une piece, d'une ligne, d'un ecran...) rend un caractere -- le plus souvent `'O'` ou `'N'`, parfois `'I'` ou une autre valeur -- au programme qui l'appelle. **Le langage ne donne aucun sens a ces valeurs** : c'est le programme appelant qui le fixe, et c'est lui qui traite le refus. Selon l'appelant, un meme `'N'` rejette une ligne, interdit une action ou fait reafficher un ecran.

- **Lire le contrat dans l'en-tete du hook**, dans le standard. Exemple : `Selection_Ligne_Ap` (`gtttpceexp.dhsp:207`) -- « Renvoie : 'O' pour accepter la ligne, 'N' pour le rejeter ».
- **Si l'en-tete ne dit rien**, lire ce que font les implementations du meme hook dans le standard avant leur `FReturn('N')`. Exemple : dans `Controler_reemission_av` (`gtttpce000.dhsp:9750`), le standard pose `Harmony.Retour = XMENEXT_POINT_SEQUENCE` avant quatre de ses cinq refus. C'est le contrat de **ce** hook, pas une regle.
- **Si ni l'en-tete ni le standard ne disent rien** -- c'est le cas du hook de #836, `Piece_Demander_Impression_ecran_av`, qu'aucun source livre ne definit ni n'appelle --, le sens du retour n'est lisible nulle part : l'essayer dans l'ERP en prevoyant de quoi sortir si l'ecran revient en boucle.
- **En surcharge, un `FReturn('N')` seul est souvent la bonne forme** : l'appelant traite le refus et fait ce qu'il doit faire. Dans le standard X.13, plus de 640 des 657 `FReturn('N')` des hooks `Function Char` en `_Av` sont ecrits sans `Harmony.Retour`.
- **Ne pas transposer la grille `Zoom.Ok`** de [zoom-hooks-reference.md](zoom-hooks-reference.md) : c'est le contrat des procedures `Zoom*`, pas celui des autres hooks.

## Timer dans les ecrans

```
XmeSetTimer(Delay, Code, Shift, Ctrl)   ; Lance un timer pendant XmeConsult
; Delay en ms, simule un appui clavier a intervalles reguliers
; Delay = 0 pour arreter le timer
```

Le timer declenche un evenement clavier a intervalles reguliers, utile pour le rafraichissement automatique d'ecrans de monitoring.
