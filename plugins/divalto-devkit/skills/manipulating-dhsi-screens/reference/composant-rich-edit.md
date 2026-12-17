# Composant `rich_edit` (impression) -- texte enrichi RTF

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 1232 `[rich_edit]` dans 289 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `rich_edit` du .dhsf (skill
`manipulating-dhsf-screens`) : memes
attributs `[param_rich_edit]` (`largeur` en millimetres toujours ecrite,
`mode_ecriture=2`, `format=en_croix`), sans la partie saisie/ancrages.

Au niveau BLOC, deux parametres dedies au rich-edit existent aussi :
`repeter_rich=oui` et la case « Eviter les lignes orphelines pour les rich-edit », qui s'ecrit
`bloc_tmaxi=oui` (`structure-dhsi.md` ; effet a l'execution : `execution-imprime.md`, section 5).

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- Releves dans l'editeur
- Confrontation au pack X.13
- Points ouverts

---

## Quand utiliser

`rich_edit` imprime un contenu texte enrichi (RTF) ou brut : notes,
adresses multi-lignes, conditions generales... La donnee liee contient soit
un NOM DE FICHIER RTF (defaut), soit le TEXTE lui-meme (`mode_ecriture=2`).
Cas d'usage dominant du corpus : `mw,rtfnom,mw,1` (fichier RTF de note,
champ dimensionne).

Comme pour le `champ`, l'enregistrement doit etre declare avant de poser
l'objet (cf. composant-champ.md).

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[rich_edit]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire
  noms="<nom>"              ; optionnel (modele commun)
  id=N                      ; obligatoire
  wstyle="STD"              ; obligatoire (STD quasi exclusif au corpus)
  assist_noms="<nom>"       ; optionnel (modele commun)
  assist_masquable=0        ; optionnel (modele commun)
 [description]
  donnee=<vue>,<champ>,<alias>[,<indice>]  ; obligatoire -- indice si champ dimensionne
 [param_rich_edit]
  mode_ecriture=2           ; optionnel -- ABSENT = la donnee contient un NOM DE FICHIER ; 2 = la donnee contient le TEXTE
  largeur=N                 ; TOUJOURS ecrite -- largeur d'impression du texte en MILLIMETRES
  format=en_croix           ; optionnel -- ABSENT = RTF ; en_croix = texte brut (libelle xwin : "texte")
 [commentaires]             ; optionnel -- toujours en dernier (modele commun)
```

## Sous-sections detaillees

### `[param_rich_edit]`

Ordre canonique : `mode_ecriture`, `largeur`, `format`. Seules 3 cles dans
tout le corpus.

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `mode_ecriture=2` | Non | Mode d'ecriture, 2 choix xwin : ABSENT = "la donnee contient un nom de fichier" (defaut) ; `2` = "la donnee contient le texte". Valeur `1` jamais observee (le defaut s'omet). Rare au corpus (2 occ. -- le standard passe par fichier). |
| `largeur=N` | Oui | Largeur d'impression du texte en MILLIMETRES (confirme empiriquement : saisie 200 -> `largeur=200`). TOUJOURS ecrite, des la creation (190 observe a la creation ; corpus dominant 183 = largeur utile A4). INDEPENDANTE de la taille de l'objet en unites fines. |
| `format=en_croix` | Non | Format du contenu, 2 choix xwin : ABSENT = RTF (defaut) ; `en_croix` = texte brut (libelle xwin "texte" -- meme valeur heritee qu'en .dhsf). Rare au corpus (3 occ.). |

### `[presentation]` / `[description]`

Modele commun. `donnee=` supporte le quadruplet (indice de champ
dimensionne, cf. composant-case-a-cocher.md) -- c'est meme le cas dominant :
`mw,rtfnom,mw,1` (957/1234). `minmaj=majuscules` sur 78% du corpus (jamais
a la creation -- point ouvert recurrent). Pas de wstyle dedie type RTF_NOTE
en impression : `"STD"` a 98%.

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois, objet sur `xq.sref` (dictionnaire `gtfdd.dhsd`) :

| Test | Resultat |
|------|----------|
| Creation (rich_edit basique) | 3 sous-sections : presentation minimale, description (`donnee` seule), param_rich_edit avec `largeur=190` d'emblee |
| Largeur changee a 200 (mm dans xwin) | `largeur=200` -- unite millimetres confirmee |
| Format a "texte" | `format=en_croix` ajoute APRES largeur ; retour RTF = absent |
| Mode a "la donnee contient le texte" | `mode_ecriture=2` insere EN TETE de param_rich_edit (avant largeur) |
| Enumeration des 2 combos | format : RTF (absent) / texte (`en_croix`) ; mode : nom de fichier (absent) / texte (`2`) |

---

## Confrontation au pack X.13

1232 rich_edit dans 289 masques (pack 223a ; composant frequent -- notes de pieces
gtii230*) :

- Sous-sections : presentation / description / param_rich_edit 100%.
- `largeur` 100% (183 x814, 180 x67, 118 x57...) ; `format` 3 occ. ;
  `mode_ecriture` 2 occ.
- `donnee` : `mw,rtfnom,mw,1` x957 + variantes adresses (`adr_mw`, indices
  1/3/5) -- quadruplets dominants.
- 550/1232 places dans un tableau (pack 223a) (`id_tableau_parent_xmi`/`id_colonne_xmi`),
  `lien_fige=1` sur 239.
- `wstyle="STD"` a 98% (1014 presents ; 218 legacy `style="@PICA10*"`).
- `assist_noms` : "Adresse de la societe" x60, "Adresse de livraison" x19...

---

## Points ouverts

- `minmaj=` jamais ecrit a la creation (point recurrent multi_choix /
  case_a_cocher / bitmap_variable).
- Resolution du nom de fichier RTF au runtime (mode par defaut).
