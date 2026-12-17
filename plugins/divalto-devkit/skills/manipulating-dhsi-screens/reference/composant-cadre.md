# Composant `cadre` (impression) -- element graphique pur dans un bloc

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 23714 `[cadre]` dans 699 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `cadre` du .dhsf (skill `manipulating-dhsf-screens`) :
l'enumeration `nature=` est PARTAGEE entre les deux formats (meme liste dans
l'editeur), seuls les comportements et la palette de couleurs different.

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- Natures et geometrie forcee
- Couleurs : palette fstyleimp
- Releves dans l'editeur
- Points ouverts

---

## Quand utiliser

`cadre` est l'element graphique pur d'un masque d'impression : rectangle
plein ou vide, trait horizontal/vertical, arrondi, ellipse, oblique --
sans contenu ni liaison donnee. Usage typique : cadre de page sur le bloc
de fond, filets de separation, fond colore d'une zone.

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[cadre]
 [presentation]
  position=Y,X                             ; obligatoire -- unites fines
  taille=H,L                               ; obligatoire -- forcee a H=1 ou L=1 pour les traits
  noms="<nom>"                             ; optionnel -- "nom de l'objet" (nom logique, comme en .dhsf)
  id=N                                     ; obligatoire -- compteur [masque].dernier_id
  wstyle="STD"                             ; obligatoire
 [param_cadre]
  nature=<valeur>                          ; optionnel -- defaut vide (absent) ; enum partagee dhsf
  epaisseur=N                              ; optionnel -- defaut 1 (absent)
  arrondi=N                                ; optionnel -- rayon, pour les natures *_arrondi
  wnom_couleurcadre="TRAIT_SIMPLE_NOIR"    ; couleur du trait -- ref Type 2 de fstyleimp.dhfi
  wnom_couleurfond="TRANS"                 ; couleur du fond -- ref Type 2 de fstyleimp.dhfi
 [commentaires]                            ; optionnel -- TOUJOURS en dernier, lignes brutes colonne 0
```

Sous-sections : `[presentation]` + `[param_cadre]`, toutes deux presentes des
la creation ; `[commentaires]` optionnelle en fin de composant (meme regle que
sur obj_texte : contenu brut sans indentation, fin de section = prochaine
ligne `[...]`). Les deux couleurs sont serialisees d'emblee (creation xwin :
`TRAIT_SIMPLE_NOIR` / `TRANS`).

---

## Sous-sections detaillees

### `[param_cadre]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `nature=<X>` | Non | Enumeration PARTAGEE avec le .dhsf (19 valeurs, cf. la fiche `composant-cadre.md` du skill `manipulating-dhsf-screens`). Absent = vide. Distribution corpus X13 (23714 cadres) : `vertical` 10524, `vertical_d` 3663, `horizontal` 3028, `vide_arrondi` 1777, `plein` 1496, `plein_arrondi` 990, `horizontal_b` 647, variantes `_i` 924 (concues pour l'impression), `rectangle_int*` 92. Ellipses et obliques : 0 occurrence en .dhsi. |
| `epaisseur=N` | Non | Epaisseur du trait. **Defaut 1** (absent du fichier -- confirme corpus : valeurs ecrites 2/3/0/4 uniquement, jamais 1). Serialisee entre `nature` et `arrondi`/couleurs. |
| `arrondi=N` | Non | Rayon d'arrondi, pour les natures `*_arrondi` (1563 occ. corpus). |
| `wnom_couleurcadre="<X>"` | Systematique (100% corpus) | Couleur du trait. Reference une couleur nommee Type 2 de `fstyleimp.dhfi`. Canoniques corpus : `TRAIT_SIMPLE_NOIR` 78%, `TRAIT_SIMPLE_GRISFONCE` 11%, `TRAIT_SIMPLE` 9%. |
| `wnom_couleurfond="<X>"` | Quasi-systematique (78% corpus) | Couleur du fond. Idem. Canoniques : `TRANS` 84%, `TITRE_ENCADRE_FOND` 14%. |
| `style_cadre=` / `hachures=` | Non | Observes corpus (5377 / 5088 occ.), non testes empiriquement. |
| `lienhaut=` / `lienbas=` | Non | Observes corpus (1327 / 1966 occ.), non testes. |
| `wcouleur_cadre=` / `wcouleur_fondcadre=` / `type=` | Non | Rares (164/28/67 occ.), probablement RGB direct historique. |

---

## Natures et geometrie forcee

Quand on passe a une nature "trait", xwin **ecrase la geometrie** dans
`[presentation]` :

| Nature | Geometrie forcee |
|--------|------------------|
| `horizontal` / `horizontal_b` | `taille=1,L` (hauteur ecrasee a 1) |
| `vertical` / `vertical_d` | `taille=H,1` (largeur ecrasee a 1) |
| retour a `plein` / `plein_arrondi` | dimensions d'origine RESTAUREES |

xwin memorise donc en interne la taille d'origine du cadre et la restitue
quand on revient a une nature surfacique. La `position` n'est jamais touchee
(elle reste le coin haut-gauche / le bord du trait).

---

## Couleurs : palette fstyleimp

Les attributs `wnom_couleurcadre` / `wnom_couleurfond` referencent les
entrees **Type 2 (couleur RGB nommee)** de `fstyleimp.dhfi` -- **340
couleurs** disponibles (verifie via le skill `reading-fstyle`,
`--variant imp`) : noms HTML standard (BLACK, ALICEBLUE...) + noms
fonctionnels Divalto (TOTAL, BUDGET, CARTECONT_*...).

Valeurs decodees rencontrees :

| Nom | RGB | Note |
|-----|-----|------|
| `TRANS` | 255,255,255 alpha 0 | Transparent -- fond par defaut a la creation |
| `TRAIT_SIMPLE_NOIR` | 0,0,0 | Noir -- trait par defaut a la creation |
| `TRAIT_SIMPLE` | 225,225,225 | **Piege** : gris tres clair en impression (en WPF ecran c'est le blanc quasi invisible -- valeur differente mais piege identique : preferer `TRAIT_SIMPLE_NOIR`) |
| `TOTAL` | (fonctionnelle) | Couleur "ligne de total" des etats |

Lister la palette : `py read_fstyle.py --variant imp --list` (skill
`reading-fstyle`), filtrer type 2.

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois. Cadre cree dans un bloc de fond :

| Test | Resultat |
|------|----------|
| Creation d'un cadre (apres suppression de l'obj_texte id=2) | `id=3` : les ids d'objets supprimes ne sont PAS reutilises, `dernier_id` ne redescend jamais |
| Creation | `[param_cadre]` cree avec `nature=plein`, `wnom_couleurcadre="TRAIT_SIMPLE_NOIR"`, `wnom_couleurfond="TRANS"` |
| Nature a vide | Ligne `nature=` supprimee (vide = defaut implicite, comme en dhsf) |
| Trait horizontal haut / bas | `nature=horizontal` / `horizontal_b` ; `taille` forcee a `1,L` |
| Trait vertical gauche / droite | `nature=vertical` / `vertical_d` ; `taille` forcee a `H,1` ; hauteur d'origine restituee au changement |
| Epaisseur a 2 | `epaisseur=2` inseree entre `nature` et les couleurs ; defaut 1 non serialise |
| Plein + arrondi, arrondi=5 | `nature=plein_arrondi` + `arrondi=5` ; dimensions d'origine restaurees |
| Fond a TOTAL | `wnom_couleurfond="TOTAL"` -- palette = Type 2 de fstyleimp.dhfi (340 couleurs) |
| Nom de l'objet | `noms="nom_objet"` insere entre `taille` et `id` -- attribut DISTINCT de `assist_noms` ("nom pour la personnalisation", en fin de section) |
| Masquable utilisateur a non | `assist_masquable=0` en fin de `[presentation]`, identique a obj_texte -- les attributs `noms`/`assist_*` sont communs a tous les objets |
| Nom pour la personnalisation | `assist_noms="nom_personnalisation"` insere AVANT `assist_masquable` (ordre canonique du groupe assist_*) |
| Commentaire multi-lignes | `[commentaires]` en fin de composant, apres `[param_cadre]` -- sous-section commune a tous les objets |

---

## Points ouverts

- `[info_bulle]` : existe en dhsf ecran, non testee en impression (probablement absente).
- Natures non testees en .dhsi (ellipses, obliques, rectangles interieurs, variantes `_i`) : mapping presume identique au dhsf, a valider a l'occasion.
- `epaisseur` sur les natures arrondies et les traits : non testee.
- Comportement de `wstyle` sur un cadre (toujours "STD" observe).
