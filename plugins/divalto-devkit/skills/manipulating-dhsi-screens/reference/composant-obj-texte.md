# Composant `obj_texte` (impression) -- texte statique dans un bloc

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 35313 `[obj_texte]` dans 759 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `obj_texte` du .dhsf (skill `manipulating-dhsf-screens`),
avec des attributs specifiques a l'impression (`angle`, `assist_*`).

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- Releves dans l'editeur
- Points ouverts

---

## Quand utiliser

`obj_texte` est le composant **texte statique** d'un masque d'impression :
un texte fixe imprime a une position donnee dans un bloc (fond, fixe,
mobile ou tableau). Usage typique : libelle accompagnant un champ imprime,
titre d'etat, mention legale sur le bloc de fond.

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin (les attributs
optionnels absents = valeur par defaut) :

```ini
[obj_texte]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines (Y=ligne, X=colonne)
  taille=H,L                ; obligatoire -- hauteur,largeur en unites fines
  angle=N                   ; optionnel -- rotation en degres, entier LIBRE (pas une enum), defaut 0
  noms="<nom>"              ; optionnel -- nom logique (AVANT cadrage, valide corpus)
  cadrage=gauche|droite|centre  ; optionnel -- defaut : absent
  id=N                      ; obligatoire -- compteur [masque].dernier_id
  wstyle="STD"              ; obligatoire -- ref style de fstyleimp.dhfi
  multi_ligne=1             ; optionnel -- defaut non (absent)
  assist_noms="<nom>"       ; optionnel -- "nom pour la personnalisation" (avant assist_masquable)
  assist_masquable=0        ; optionnel -- defaut oui (absent) ; 0 = non masquable par l'utilisateur
 [texte]
  texte="<contenu>"         ; obligatoire -- apostrophes stockees telles quelles
 [commentaires]             ; optionnel -- TOUJOURS en dernier
<lignes brutes>
```

Sous-sections : `[presentation]` + `[texte]` obligatoires, `[commentaires]`
optionnelle en fin de composant.

---

## Sous-sections detaillees

### `[presentation]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `position=Y,X` | Oui | Unites fines : 1 ligne = `taille_ligne` unites (Y), 1 caractere = `taille_colonne` unites (X). Coordonnees relatives au bloc (a confirmer : relatives au bloc ou a la page pour un bloc fond). |
| `taille=H,L` | Oui | Idem unites fines. ATTENTION : xwin la recalcule seul lors d'une rotation (`angle`) ou d'un changement de texte sur un objet pivote. |
| `angle=N` | Non | Rotation en degres. **Entier libre** (37 accepte), pas une enumeration 0/90/180/270. Defaut 0 (absent). |
| `cadrage=<X>` | Non | Alignement du texte dans la boite : `gauche` / `droite` / `centre`. Defaut : absent. S'insere entre `taille` et `id` (ordre canonique). |
| `id=N` | Oui | Identifiant unique d'objet, alloue par `[masque].dernier_id`. |
| `wstyle="<X>"` | Oui | Reference d'un style de `fstyleimp.dhfi` (ex. `"STD"`, `"PETIT"`). Cf. skill `reading-fstyle`. |
| `multi_ligne=1` | Non | Texte multi-ligne. Defaut non (absent). |
| `assist_masquable=0` | Non | "Masquable par l'utilisateur" : defaut OUI (absent), `0` = non. |
| `assist_noms="<X>"` | Non | "Nom pour la personnalisation" (libelle xwin dhsi) : nom de l'objet pour la personnalisation/masquage par l'utilisateur final. S'ecrit AVANT `assist_masquable`. NE PAS confondre avec `noms=` ("nom de l'objet", nom logique classique comme en .dhsf) qui existe AUSSI en .dhsi, dans un slot different (entre `taille` et `id`). |

Le prefixe `assist_` regroupe les proprietes liees a l'assistant de
masquage/selection des objets par l'utilisateur final.

### `[texte]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `texte="<X>"` | Oui | Texte imprime. L'apostrophe est stockee telle quelle dans les guillemets doubles, sans echappement (`texte="c'est un texte"`). |

### `[commentaires]`

Texte libre multi-lignes ecrit BRUT en colonne 0 (sans indentation, sans
`cle=`), jusqu'a la prochaine section entre crochets. Pas de balise de
fermeture. Toujours en derniere position du composant.

```ini
  [commentaires]
un comm
sur 2 lignes
```

Piege parseur : la fin de section est detectee par la prochaine ligne
`[...]` -- comportement inconnu si le commentaire lui-meme commence une
ligne par `[` (point ouvert).

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois. Objet cree dans un bloc de fond :

| Test | Resultat |
|------|----------|
| Ajout d'un texte "un texte" (8 car.) | `[obj_texte]` insere sous le `[bloc]` ; `taille=9,32` = 1 ligne (9) x 8 caracteres (8x4) ; `dernier_id` 1 -> 2, `id=2` |
| Deplacement bas + droite puis droite seule | `position=Y,X` confirme (seule la 2e coordonnee bouge sur un deplacement horizontal) ; +12 unites = 3 caracteres |
| Multi-ligne a oui | `multi_ligne=1` ajoute APRES `wstyle` |
| Cadrage gauche/droite/centre | `cadrage=gauche|droite|centre` insere ENTRE `taille` et `id` ; enumeration complete, defaut = absent |
| Angle a 90 puis a 37 | `angle=90` puis `angle=37` insere entre `taille` et `cadrage` ; valeur libre en degres ; xwin a recalcule `taille` 9,32 -> 28,32 a l'application de la rotation |
| Masquable utilisateur a non | `assist_masquable=0` ajoute en fin de `[presentation]` ; retour a oui = attribut supprime |
| Nom pour la personnalisation | `assist_noms="nom_selection"` en fin de `[presentation]` |
| Commentaire 2 lignes | Sous-section `[commentaires]` ajoutee apres `[texte]`, contenu brut colonne 0 |
| Changement du texte ("c'est un texte") | Apostrophe non echappee ; `taille` recalculee 28,32 -> 33,32 (objet pivote a 37 degres) |
| Changement de style STD -> PETIT | `wstyle="PETIT"` ; PAS de recalcul de `taille` |

---

## Confrontation au pack X.13

35313 obj_texte dans 759 des 811 masques (pack 223a) : sous-sections =
`[presentation]` + `[texte]` uniquement (pas d'`[info_bulle]` observee).
Ordre canonique corrige : `noms` s'ecrit AVANT `cadrage`
(`position,taille,noms,cadrage,id,wstyle`). Les surcharges cosmetiques
locales EXISTENT dans `[presentation]` (`wnom_police`, `wgras`, `witalique`,
`wbarre`, `wnom_couleur`, `wcouleur_fonte`, `wnom_encadr`...) -- observees
corpus, non testees. Fichiers anciens : `style="@PICA10"` au lieu de
`wstyle`, dans un slot different (avant `noms`) -- ne pas generer.

## Points ouverts

- Surcharge locale de police/couleur : attributs identifies au corpus, semantique a tester.
- Coordonnees relatives au bloc ou a la page (teste uniquement dans le bloc
  fond ou les deux referentiels coincident).
- Comportement du writer si le texte contient un guillemet double.
- Sequence d'allocation `id` vs `ident_unique` (en partie dans `structure-dhsi.md`, section 3 ; les compteurs `dernier_id`
  et `dernier_id_page` sont distincts mais leurs valeurs se croisent).
