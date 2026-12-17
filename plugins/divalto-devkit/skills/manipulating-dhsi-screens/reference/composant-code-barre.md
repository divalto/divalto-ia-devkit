# Composant `code_barre` (impression) -- code-barres

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 213 `[code_barre]` dans 134 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Composant specifique a l'impression (pas d'equivalent
documente cote .dhsf ecran).

## Contenu

- Quand utiliser
- Grammaire
- L'enumeration wtype
- Les 7 booleens de param_code_barre
- Autres proprietes
- Releves dans l'editeur
- Confrontation au pack X.13
- Points ouverts

---

## Quand utiliser

`code_barre` imprime la valeur d'un champ de donnee sous forme de
code-barres (EAN, Code 128, QR via YBarcode...). Cas d'usage corpus :
etiquettes logistiques (`a5gbarcod`, `wmbarcod`), EAN articles, liens de
paiement QR.

Comme pour le `champ`, l'enregistrement doit etre declare avant de poser
l'objet (cf. composant-champ.md).

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[code_barre]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire
  noms="<nom>"              ; optionnel (modele commun)
  id=N                      ; obligatoire
  wstyle="STD"              ; obligatoire (STD exclusif au corpus)
  assist_noms="<nom>"       ; optionnel (modele commun)
  assist_masquable=0        ; optionnel (modele commun)
 [description]
  donnee=<vue>,<champ>,<alias>[,<indice>]  ; obligatoire
 [param_code_barre]
  wtype=<type>              ; TOUJOURS ecrit -- defaut creation ean13 ; cf. enumeration
  aj_cle=non                ; "calcul de la cle" -- defaut OUI, seul non ecrit
  aff_cle=oui               ; "impression de la cle" -- defaut non
  aj_texte=non              ; "impression du texte" -- defaut OUI, seul non ecrit
  aj_titre=oui              ; "impression du type" -- defaut non (0 occ. corpus)
  vertical=oui              ; "impression verticale" -- defaut non
  aj_cadre=oui              ; "encadrement" -- defaut non (0 occ. corpus)
  digit=non                 ; "chiffres supplementaires vers le bas" -- SEMANTIQUE INVERSEE, cf. booleens
  exemple="<valeur>"        ; TOUJOURS ecrit -- valeur d'exemple designer (creation : " ")
  larg_elem=N               ; optionnel -- largeur elementaire en CENTIEMES DE MM, defaut 34 (absent)
  wnom_couleurtraitcb="TRAIT_SIMPLE_NOIR"  ; couleur des barres -- ref Type 2 fstyleimp
  wnom_couleurfondcb="TRANS"               ; couleur de fond
 [commentaires]             ; optionnel -- toujours en dernier (modele commun)
```

**Piege de nommage couleur** (3e variante du format) : `wnom_couleurtraitcb`
/ `wnom_couleurfondcb` ici, `wnom_couleurcadre`/`wnom_couleurfond` sur le
cadre, `wnom_couleur` sur bitmap_constante, `wnom_couleurfond` sur
bitmap_variable.

---

## L'enumeration wtype

`wtype` est TOUJOURS serialise (defaut creation : `ean13`). Serialisation =
libelle xwin en minuscules, espaces et tirets supprimes, abreviations.
23 valeurs relevees (v = relevee dans l'editeur, i = deduite de la regle de
nommage, c = presente dans le pack) :

| Libelle xwin | Valeur | Source |
|--------------|--------|--------|
| A l'execution | `alexecution` | v -- type determine au runtime |
| EAN 13 (defaut creation) | `ean13` | v c |
| EAN 8 | `ean8` | v |
| UPC A | `upca` | v |
| UPC E | `upce` | v |
| 2 OF 5 entrelace | `2of5entrel` | v c |
| Code 39 | `code39` | v c |
| Code 39 plus | `code39plus` | v |
| Code 93 | `code93` | v |
| Code 93 plus | `code93plus` | v |
| Code 128 A | `code128a` | v c |
| Code 128 B | `code128b` | i c |
| Code 128 C | `code128c` | i c |
| Code 128C sans test | `code128csanstest` | v |
| EAN 128 A | `ean128a` | v c |
| EAN 128 B | `ean128b` | i |
| EAN 128 C | `ean128c` | i |
| EAN 128C sans test | `ean128csanstest` | v |
| CODABAR | `codabar` | v |
| MSI | `msi` | v |
| ITF-14 | `itf14` | v |
| Code 11 | `code11` | v |
| DLL YBarcode | `ybarcode` | v c -- LE PLUS UTILISE du standard (103/213) |

**`ybarcode`** delegue le rendu a la librairie YBarcode : le type reel
(QR...) et les options passent par une chaine de format dans la donnee ou
l'exemple (corpus : `"<b>58<border>10<d>www.divalto.com"`).

---

## Les 7 booleens de param_code_barre

Ordre canonique : `aj_cle, aff_cle, aj_texte, aj_titre, vertical, aj_cadre,
digit` (entre `wtype` et `exemple`). Defauts MIXTES -- seule la valeur
non-defaut est serialisee :

| Libelle xwin | Attribut | Defaut (absent) | Serialise |
|--------------|----------|-----------------|-----------|
| Calcul de la cle | `aj_cle` | oui | `non` |
| Impression de la cle | `aff_cle` | non | `oui` |
| Impression du texte | `aj_texte` | oui | `non` |
| Impression du type | `aj_titre` | non | `oui` (0 occ. corpus) |
| Impression verticale | `vertical` | non | `oui` |
| Encadrement | `aj_cadre` | non | `oui` (0 occ. corpus) |
| Chiffres supplementaires vers le bas | `digit` | non (chiffres en haut) | **`non` quand la propriete xwin est a OUI** -- l'attribut code la position normale des chiffres, PAS la propriete affichee. Piege majeur. |

---

## Autres proprietes

| Propriete | Valeur |
|-----------|--------|
| `exemple="<X>"` | Valeur d'exemple pour le rendu designer. TOUJOURS ecrite (`" "` a la creation). Corpus : `" "` x104, chaines de format YBarcode, `"123456789"`. |
| `larg_elem=N` | Largeur elementaire d'une barre en CENTIEMES DE MM. Defaut 34 (non serialise). Corpus : 25 x64, 30 x31, 32, 50... Insere entre `exemple` et les couleurs. |
| `wnom_couleurtraitcb` / `wnom_couleurfondcb` | Couleurs barres/fond, palette Type 2 fstyleimp. Creation et corpus dominant : `"TRAIT_SIMPLE_NOIR"` / `"TRANS"` (variante corpus : `"CODE_BARRE"` x34). |

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois, objet sur `xq.pinod` :

| Test | Resultat |
|------|----------|
| Creation | `[param_code_barre]` avec `wtype=ean13`, `exemple=" "`, les 2 couleurs -- 4 cles d'emblee |
| 15 types testes un a un | Mapping libelle -> valeur du tableau wtype (pattern minuscules sans espaces/tirets) |
| Largeur element a 40 (defaut xwin 34, centiemes de mm) | `larg_elem=40` entre `exemple` et couleurs |
| Calcul de la cle a non | `aj_cle=non` juste apres `wtype` |
| Impression de la cle a oui | `aff_cle=oui` apres `aj_cle` |
| Impression du texte a non | `aj_texte=non` apres `aff_cle` |
| Impression du type a oui | `aj_titre=oui` (hors corpus) |
| Impression verticale a oui | `vertical=oui` |
| Encadrement a oui | `aj_cadre=oui` (hors corpus) |
| Chiffres supplementaires vers le bas a OUI | `digit=non` -- semantique inversee confirmee |
| Exemple | `exemple="1234567980"` |
| noms / assist_* / masquable | Modele commun, slots canoniques |

---

## Confrontation au pack X.13

213 code_barre dans 134 masques :

- Sous-sections : presentation / description / param_code_barre 100%.
- `wtype` : ybarcode 103, ean13 43, code128b 25, code128a 18, code39 14,
  code128c 5, ean128a 4, 2of5entrel 1 -- 15 des 23 valeurs jamais utilisees
  par le standard.
- `exemple` et les 2 couleurs : 100%. `larg_elem` 81%.
- Booleens : aj_texte=non x40, aj_cle=non x17, aff_cle=oui x11,
  digit=non x8, vertical=oui x6 ; aj_titre/aj_cadre 0.
- `[presentation]` : adapterfond=oui x17 et wnom_couleur="TRANS" x13
  existent aussi sur ce composant ; 7 instances dans des tableaux.
- `wstyle="STD"` exclusif (213/213).

---

## Points ouverts

- Syntaxe complete des chaines de format YBarcode (`<b>`, `<border>`,
  `<d>`...) -- documentation de la DLL a retrouver.
- Semantique exacte de `digit` (position des chiffres supplementaires EAN) :
  verifier le rendu imprime.
- `adapterfond` / `wnom_couleur` en [presentation] sur ce composant :
  proprietes xwin correspondantes non identifiees pendant le balayage.
