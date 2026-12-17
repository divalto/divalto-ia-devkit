# Composant `bitmap_constante` (impression) -- image fixe

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 47 `[bitmap_constante]` dans 10 masques -- composant rare. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant
`bitmap_constante` du .dhsf : memes deux niveaux de referencement
(ressource nommee / fichier direct), enumeration `actionbitmap` identique.

Pour l'image dont le CHEMIN est porte par un champ de donnee, voir
[composant-bitmap-variable.md](composant-bitmap-variable.md).

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- L'enumeration actionbitmap
- Releves dans l'editeur
- Confrontation au pack X.13
- Points ouverts

---

## Quand utiliser

`bitmap_constante` imprime une image FIXE (logo, pictogramme, filigrane),
independante des donnees. Pas de `[description]` ni de liaison `donnee=` --
difference structurelle avec `bitmap_variable`.

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[bitmap_constante]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire
  noms="<nom>"              ; optionnel (modele commun) -- AVANT actionbitmap
  actionbitmap=<action>     ; optionnel -- ABSENT = pas de traitement ; cf. enumeration
  adapterfond=oui           ; optionnel -- persistance inversee : absent = non
  id=N                      ; obligatoire
  wstyle="STD"              ; obligatoire
  imp_sel_resol=oui         ; optionnel -- "imprimer selon la resolution de l'image" ; persistance inversee presumee (corpus : oui seul)
  assist_noms="<nom>"       ; optionnel (modele commun)
  assist_masquable=0        ; optionnel (modele commun)
 [param_bitmapc]
  wnom="<RESSOURCE>"        ; reference par NOM (defaut creation : "STD") -- reste ecrit meme avec wfichier
  wfichier="<fichier>",N    ; reference par FICHIER direct + 2e composante N (0 observe, role inconnu)
  wnom_couleur="<COULEUR>"  ; couleur de fond -- ref Type 2 fstyleimp.dhfi (creation : "BLANC")
 [commentaires]             ; optionnel -- toujours en dernier (modele commun)
```

Slots observes (completent l'ordre canonique commun) : zone pre-id =
`position, taille, [angle,] noms, [cadrage,] actionbitmap, adapterfond, id` ;
zone post-wstyle = `wstyle, [multi_ligne,] imp_sel_resol, assist_noms,
assist_masquable`. Dans `[param_bitmapc]` : `wnom`, `wfichier`,
`wnom_couleur`.

## Sous-sections detaillees

### `[presentation]`

Modele commun + deux attributs specifiques bitmap :

| Propriete | Valeur |
|-----------|--------|
| `actionbitmap=<X>` | Traitement de l'image (cf. enumeration ci-dessous). ABSENT = "pas de traitement" (1er choix xwin, defaut creation). Slot : apres `noms`, avant `adapterfond`/`id`. |
| `adapterfond=oui` | Propriete "adapte a la couleur de fond". Persistance inversee : seul `oui` s'ecrit, absent = non. |
| `imp_sel_resol=oui` | Propriete "imprimer selon la resolution de l'image". Slot : apres `wstyle` (zone commune post-wstyle, avant les `assist_*`). Corpus : uniquement `oui` (174 occ., surtout bitmap_variable) -- persistance inversee presumee (retour a non, non teste). |

### `[param_bitmapc]`

| Propriete | Valeur |
|-----------|--------|
| `wnom="<X>"` | Reference de l'image par NOM de ressource (ex. corpus : `"ICON_KPI"`, `"HAUT"`, `"BAS"`...). Defaut creation : `"STD"`. RESTE ecrit meme quand un `wfichier` est choisi (les deux coexistent ; le fichier prime au rendu). |
| `wfichier="<fichier>",N` | Reference DIRECTE par fichier image (`"logo.png",0`). 2e composante toujours 0 au corpus -- role inconnu (meme mystere que `wfic1` des boutons graphiques .dhsf). Insere entre `wnom` et `wnom_couleur`. |
| `wnom_couleur="<X>"` | Couleur de fond, palette Type 2 de `fstyleimp.dhfi` (cf. composant-cadre.md). Creation : `"BLANC"` ; corpus : `"TRANS"` 79%, `"BLANC"` 21%. |

---

## L'enumeration actionbitmap

Mapping complet libelle xwin -> valeur, valide empiriquement (8 etats,
comme en .dhsf) :

| Libelle xwin | Valeur | Corpus (const.+var.) |
|--------------|--------|----------------------|
| Pas de traitement (1er choix) | *(absent)* | -- |
| Reduire si debordement | `reduire` | 197 (variable) |
| Pleine boite | `remplir` | 44 (constante, 94%) |
| Pleine largeur | `largeur` | -- |
| Pleine hauteur | `hauteur` | 2 |
| Taille maximum | `taillemax` | 194 (variable) |
| Centrer | `centrer` | 22 |
| Mosaique | `mosaique` | 0 |

**Piege designer** : selectionner "mosaique" alors que l'objet n'a pas de
vraie image chargee (wnom "STD" seul, pas de wfichier) FAIT PLANTER xwin.
Avec un fichier image reel charge, mosaique fonctionne et se serialise
normalement. 0 occurrence corpus.

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois :

| Test | Resultat |
|------|----------|
| Creation (image constante basique) | `[presentation]` minimal + `[param_bitmapc]` avec `wnom="STD"` et `wnom_couleur="BLANC"` ; PAS d'actionbitmap (champ "traitement de l'image" vide) |
| Traitement -> pas de traitement (1er choix) | Aucun changement : absent = pas de traitement |
| Les 7 traitements suivants | `reduire`, `remplir`, `largeur`, `hauteur`, `taillemax`, `centrer`, `mosaique` -- inseres entre `taille` et `id` |
| Mosaique SANS image reelle | CRASH xwin (reproductible) ; OK apres chargement d'un fichier |
| Choix d'un fichier logo | `wfichier="logo.png",0` insere entre `wnom` et `wnom_couleur` ; `wnom="STD"` conserve |
| Adapte a la couleur de fond oui/non | `adapterfond=oui` apres `actionbitmap` ; retour a non = ligne supprimee (persistance inversee) |
| Couleur de fond | `wnom_couleur="BLACK"` (palette Type 2 fstyleimp) |
| Imprimer selon la resolution de l'image a oui | `imp_sel_resol=oui` apres `wstyle` (pas dans la zone pre-id) |
| Nom de l'objet | `noms=` insere AVANT `actionbitmap` -- ordre zone pre-id resolu |
| Masquable + nom personnalisation | `assist_noms` puis `assist_masquable` APRES `imp_sel_resol` |
| Commentaire | `[commentaires]` en derniere position (modele commun) |

---

## Confrontation au pack X.13

47 bitmap_constante dans 10 masques (composant rare, surtout pictogrammes
KPI/fleches wmii/ppii) :

- Sous-sections : presentation + param_bitmapc uniquement (pas de
  description -- 0 occurrence).
- `actionbitmap=remplir` sur 44/47 ; `wstyle` absent sur 3 (fichiers anciens).
- `wnom` 100% (STD 10, ICON_KPI 10, BAS/HAUT/DROITE/GAUCHE 6 chacun...) ;
  `wfichier` 10 occ. (`"att_dmmo_1.png",0`...) -- toujours `,0`, et les 10
  ont TOUTES un `wnom` a cote : la coexistence est systematique.
- Ordre `wnom, wfichier, wnom_couleur` : 0 violation corpus.
- `imp_sel_resol` et `adapterfond` : 0 occurrence corpus sur la CONSTANTE
  (le standard ne les utilise que sur bitmap_variable) -- proprietes
  neanmoins exposees et serialisables via xwin (teste).
- `noms=` courts ("B", "H", "D", "G") sur 24.

---

## Points ouverts

- Role de la 2e composante de `wfichier` (toujours 0 -- indice dans un
  fichier multi-images ?). Verifier si le dialogue xwin expose un champ.
- La propriete xwin pour changer `wnom` (reference par nom de ressource) :
  ou se choisit-elle ? (le test a porte sur le choix de fichier).
- Resolution du chemin de `wfichier` au runtime (dossier bmp du dossier ?
  chemin divalto\sys ?).
- Retour de `imp_sel_resol` a non : persistance inversee relevee sur
  bitmap_variable (absent = non), non reverifiee sur la constante.
- Ordre relatif `angle`/`cadrage` vs `actionbitmap` (jamais observes ensemble ;
  `noms` avant `actionbitmap` est acquis).
