# Composant `bitmap_variable` (impression) -- image dynamique

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 415 `[bitmap_variable]` dans 186 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `bitmap_variable` du
.dhsf : le CHAMP DE DONNEE contient le chemin du fichier image a imprimer.
Pour l'image fixe sans liaison donnee, voir composant-bitmap-constante.md.

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- Differences avec bitmap_constante
- Releves dans l'editeur
- Confrontation au pack X.13
- Points ouverts

---

## Quand utiliser

`bitmap_variable` imprime une image dont le chemin est porte par un champ
de donnee (logo de societe, media article, document...). Cas d'usage
dominant du corpus : `donnee=soc,media,soc` (logo de la societe).

Comme pour le `champ`, l'enregistrement (dictionnaire + vue) doit etre
declare AVANT de poser l'objet (cf. composant-champ.md).

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[bitmap_variable]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire
  noms="<nom>"              ; optionnel (modele commun)
  actionbitmap=reduire      ; DEFAUT CREATION (difference avec la constante) -- cf. enumeration bitmap-constante
  adapterfond=oui           ; optionnel -- persistance inversee : absent = non
  id=N                      ; obligatoire
  wstyle="STD"              ; obligatoire
  imp_sel_resol=oui         ; optionnel -- persistance inversee CONFIRMEE : absent = non
  assist_noms="<nom>"       ; optionnel (modele commun)
  assist_masquable=0        ; optionnel (modele commun)
 [description]
  donnee=<vue>,<champ>,<alias>  ; obligatoire -- le champ contient le CHEMIN du fichier image
  saisie=non                ; CONSTANTE technique -- toujours ecrite (415/415 corpus)
 [param_bitmapv]
  wnom_couleurfond="TRANS"  ; couleur de fond -- ref Type 2 fstyleimp.dhfi (creation : "TRANS")
  exemple="<fichier>"       ; optionnel -- image d'exemple pour le designer, APRES la couleur
 [commentaires]             ; optionnel -- toujours en dernier (modele commun)
```

## Sous-sections detaillees

### `[presentation]`

Modele commun + les attributs bitmap (memes que la constante) :

| Propriete | Valeur |
|-----------|--------|
| `actionbitmap=<X>` | Traitement de l'image, MEME enumeration que bitmap_constante (8 etats). **Defaut de creation : `reduire`** (ecrit d'emblee), alors que la constante nait sans traitement. Corpus : reduire 197, taillemax 194, centrer 22, hauteur 2 -- present sur 100% des instances. |
| `adapterfond=oui` | "Adapte a la couleur de fond". Persistance inversee (absent = non). Corpus : 187 occ., toutes a oui. |
| `imp_sel_resol=oui` | "Imprimer selon la resolution de l'image". Persistance inversee CONFIRMEE empiriquement (retour a non = ligne supprimee). Corpus : 174 occ., toutes a oui. |

### `[description]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `donnee=<vue>,<champ>,<alias>` | Oui | Le champ lie contient le chemin du fichier image. Corpus top : `soc,media,soc` (92), `xq,logo,coxq` (82) et variantes logo par domaine. |
| `saisie=non` | Oui | CONSTANTE technique de ce composant : ecrite a la creation, 415/415 au corpus. A preserver (analogue au `type_date` du champ). |
| `minmaj=` | Non | 239 occ. corpus, pas ecrit a la creation (meme mystere que multi_choix / case_a_cocher). |

### `[param_bitmapv]`

| Propriete | Valeur |
|-----------|--------|
| `wnom_couleurfond="<X>"` | Couleur de fond, palette Type 2 de `fstyleimp.dhfi`. Creation : `"TRANS"` (100% du corpus aussi). **PIEGE de nommage** : `wnom_couleurfond` sur la variable (comme le cadre), mais `wnom_couleur` sur la constante. |
| `exemple="<fichier>"` | Image d'exemple affichee dans le designer (pas imprimee). Serialisee APRES la couleur -- contrairement au `wfichier` de la constante qui s'insere AVANT. Rare au corpus (4 occ. : `"logo.png"`, `"logo_60.png"`). |

---

## Differences avec bitmap_constante

| Point | bitmap_constante | bitmap_variable |
|-------|------------------|-----------------|
| Liaison donnee | aucune (pas de [description]) | `donnee=` obligatoire + `saisie=non` |
| Source de l'image | `wnom` (ressource) et/ou `wfichier="f.png",0` | le champ de donnee (chemin) ; `exemple=` pour le designer |
| Sous-section param | `[param_bitmapc]` | `[param_bitmapv]` |
| Attribut couleur | `wnom_couleur` | `wnom_couleurfond` |
| Defaut creation actionbitmap | absent (pas de traitement) | `reduire` |

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois, objet sur `xq.ref` (dictionnaire `gtfdd.dhsd`) :

| Test | Resultat |
|------|----------|
| Creation (image variable basique) | `actionbitmap=reduire` ecrit d'emblee (defaut creation, propriete non touchee) ; `[description]` avec `donnee=xq,ref,xq` + `saisie=non` ; `[param_bitmapv]` avec `wnom_couleurfond="TRANS"` |
| Fichier exemple | `exemple="logo.png"` ajoute APRES `wnom_couleurfond` |
| Adapte a la couleur de fond a oui | `adapterfond=oui` apres `actionbitmap`, avant `id` (slot canonique) |
| Imprimer selon la resolution a oui | `imp_sel_resol=oui` apres `wstyle` (slot canonique) |
| Imprimer selon la resolution a non | Ligne SUPPRIMEE -- persistance inversee confirmee |
| Couleur de fond | `wnom_couleurfond="TOTAL"` (palette Type 2 fstyleimp) |

---

## Confrontation au pack X.13

415 bitmap_variable dans 186 masques :

- Sous-sections : presentation / description / param_bitmapv 100%.
- `actionbitmap` 100% (reduire 197, taillemax 194, centrer 22, hauteur 2).
- `saisie=non` 415/415 ; `wnom_couleurfond="TRANS"` 415/415.
- `wstyle` seulement 176/415 (fichiers anciens sans wstyle).
- `assist_noms` 100 occ., quasi toutes `"Identification de la societe"`
  (personnalisation du logo).
- 6 instances liees a un tableau (`id_tableau_parent_xmi`/`id_colonne_xmi`).

---

## Points ouverts

- `minmaj=` : 58% du corpus, pas a la creation (point commun avec
  multi_choix / case_a_cocher).
- Resolution du chemin au runtime (relatif a quel dossier ? formats
  supportes ?).
- Comportement si le champ est vide a l'impression.
