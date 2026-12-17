# Composant `champ` (impression) -- champ de donnee dans un bloc

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 56832 `[champ]` dans 802 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `champ` du .dhsf :
liaison donnee identique (`donnee=vue,champ,alias`), mais pas de saisie --
le champ imprime la valeur du record au moment de l'edition.

## Contenu

- Prerequis : l'enregistrement
- Grammaire
- Sous-sections detaillees
- Releves dans l'editeur
- Points ouverts

---

## Prerequis : l'enregistrement

Poser un objet `champ` **exige** que l'enregistrement (dictionnaire + vue)
soit deja declare dans le masque -- l'ajout d'un champ ne cree JAMAIS
l'enregistrement. Ce sont deux operations distinctes dans xwin :

1. **Declarer l'enregistrement** : une ligne dans `[enregistrements]`,
   `"<fichier>",<2e champ>,<enregistrement>,<instance>,<taille>,<6e champ>`
   (ex. `"gtfdd.dhsd",,xq,xq,13500,0`). Six champs ou cinq, jamais melanges dans un masque ; le
   6e vaut 0 pour un `.dhsd`, 1 pour un `.dhoq`. Detail mesure et outil : `comparer-modifier.md`
   (action `ajouter-enregistrement`). La declaration DIVA `Public Record` est une etape
   separee, dans le code `[diva]` : `composer-champ.md`, etape 2.
2. **Poser l'objet champ** dans un bloc, en choisissant un champ de la vue.

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[champ]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire -- recalculee par xwin si angle
  angle=N                   ; optionnel -- degres, entier libre, defaut 0
  noms="<nom>"              ; optionnel -- nom logique de l'objet (AVANT cadrage, valide corpus)
  cadrage=gauche|droite|centre  ; optionnel -- defaut absent
  id=N                      ; obligatoire -- compteur [masque].dernier_id
  colonnes_saisie=N         ; DERIVE -- longueur du champ en caracteres (dico/format), non editable dans xwin
  wstyle="STD"              ; obligatoire -- style fstyleimp.dhfi
  multi_ligne=1             ; optionnel -- defaut non (absent)
  assist_noms="<nom>"       ; optionnel -- nom pour la personnalisation
  assist_masquable=0        ; optionnel -- defaut oui (absent)
 [description]
  donnee=<vue>,<champ>,<alias>  ; obligatoire -- liaison donnee, comme en .dhsf
  format="<fmt>"            ; optionnel -- masque d'impression : "0099" (alpha), "jj/mm/aa" (date)
  multilingue=oui|non       ; optionnel -- TERNAIRE : absent = d'apres le dictionnaire (defaut)
 [param_saisie]
  type_date=jj/mm/aaaa      ; toujours ecrite a la creation, sans propriete xwin editable ; valeur d'apres le champ du dictionnaire
  esp_si_zero=oui           ; numeriques -- persistance INVERSEE : absent = non, seul oui est ecrit (defaut creation xwin = oui)
 [commentaires]             ; optionnel -- toujours en dernier
```

## Sous-sections detaillees

### `[presentation]`

Modele commun a tous les objets (cf. composant-obj-texte.md et
composant-cadre.md) avec UN attribut specifique :

| Propriete | Valeur |
|-----------|--------|
| `colonnes_saisie=N` | Longueur du champ en caracteres, DERIVEE du dictionnaire (alpha 32 -> 32) ou du format d'affichage (date jj/mm/aaaa -> 10). Aucune propriete xwin ne l'expose ; elle n'est PAS recalculee si on change ensuite le format (jj/mm/aa laisse 10). Slot : entre `id` et `wstyle`. |

### `[description]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `donnee=<vue>,<champ>,<alias>[,<indice>]` | Oui | Liaison donnee (triplet identique au .dhsf). Ex. `donnee=xq,prg,xq`. Pour un champ DIMENSIONNE, une 4e composante porte l'indice : `donnee=xq,choix,xq,1` = `choix[1]` (syntaxe generale, cf. composant-case-a-cocher.md). |
| `format="<fmt>"` | Non | Propriete xwin "format" : masque numerique/alpha (`"0099"`, `"++++++9V99"`, `"0 000 000 009V99"`) ou format de date (`"jj/mm/aa"`). Peut aussi referencer une FONCTION de formatage : `"\FormatMille"` (9232 occ. corpus) ou `"\<module>.dhop,<Procedure>"` (ex. `"\gtpmcva000.dhop,Format_FullRef_Soc"`). Toujours dans `[description]`, quel que soit le type du champ. |
| `multilingue=oui\|non` | Non | Ternaire : ABSENT = "d'apres le dictionnaire" (defaut), `oui`, `non`. Rare dans le corpus (46 occ.). |
| `saisie=<X>` | Non | 3919 occurrences sur le champ (`non` 3861, `objgraph` 58), non teste dans l'editeur. |
| `minmaj=<X>` | Non | **1 seule occurrence sur le champ.** Les 3530 du pack sont portees par les autres objets (`multi_choix`, `rich_edit`, `case_a_cocher`, `bitmap_variable`, `code_barre`). |

### `[param_saisie]`

| Propriete | Valeur |
|-----------|--------|
| `type_date=<X>` | Ecrite a la creation de tout objet champ, y compris non-date. PAS une constante : corpus X13 = `jj/mm/aaaa` (32345), `jj/mm/aaaa+hh:mm:ss` (656), `hh:mm:ss` (7), `h:m:s` (12) -- la valeur reflete le type date/heure du champ du dictionnaire (datetime, heure). Aucune propriete xwin editable (verifie) : valeur DERIVEE du dico, `jj/mm/aaaa` par defaut pour les non-dates. A preserver telle quelle. NB corpus : `[param_saisie]` n'est presente que sur ~70% des champs (39850/57102) -- les fichiers anciens ne l'ont pas. |
| `esp_si_zero=oui` | "Espace si zero" (champs numeriques : imprimer blanc plutot que 0). **Persistance inversee** : seul `oui` est serialise, ABSENT = non (confirme sur le pack : 13223 occurrences sur le champ, toutes a `oui` ; 15749 avec celles du `multi_choix`). Le defaut xwin a la creation etant oui, un champ numerique fraichement pose porte la ligne. Exception a la regle generale "absent = defaut" -- meme famille de pieges que les regles de persistance `obligatoire` (multi-choix) et ancrages (rich-edit) cote dhsf. |
| `defaut=` / `obligatoire=` | Observes corpus (6 / 3 occ.), non testes. |

### Booleen : serialisation heterogene

Le writer n'utilise pas une forme unique pour les booleens :
`multi_ligne=1` mais `multilingue=oui`. Respecter la forme exacte de chaque
attribut lors d'une generation.

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois, dictionnaire `gtfdd.dhsd` instance `xq` :

| Test | Resultat |
|------|----------|
| Declaration de l'enregistrement (prealable) | Ligne `[enregistrements]`. Le `Public Record` du `[diva]` est une etape separee (`composer-champ.md`, etape 2) ; le releve d'origine notait que l'editeur ecrit aussi cette ligne d'office : non verifie ici |
| Champ alpha 32 car. (`xq.prg`) | `colonnes_saisie=32`, `taille=9,143`, `[param_saisie].type_date=jj/mm/aaaa` present d'emblee |
| Format sur l'alpha | `format="0099"` ajoute dans `[description]` apres `donnee` |
| Cadrage droite/gauche/centre | `cadrage=` dans `[presentation]`, meme slot et meme enum que obj_texte ; `gauche` est serialise (pas un defaut implicite) |
| Multi-ligne a oui | `multi_ligne=1` apres `wstyle` (commun) |
| Multilingue oui puis non | `multilingue=oui` / `non` dans `[description]` apres `format` ; defaut absent = d'apres le dictionnaire |
| Angle a 42 | `angle=42` entre `taille` et `cadrage` ; `taille` recalculee 9,143 -> 99,143 (commun) |
| Champ date (`xq.datd`) | `colonnes_saisie=10` (= longueur jj/mm/aaaa) ; pas de `format=` a la creation ; `type_date=jj/mm/aaaa` identique a l'alpha |
| Format de date change (jj/mm/aa) | `[description].format="jj/mm/aa"` -- `type_date` INCHANGE, `colonnes_saisie` NON recalcule (reste 10) |
| Champ numerique (`xq.htmt`) | `colonnes_saisie=13` ; `[param_saisie]` = `type_date` (constante) + `esp_si_zero=oui` |
| Espace si zero passe a non | Ligne `esp_si_zero` SUPPRIMEE (persistance inversee : absent = non) |
| Creation + suppression d'un champ intermediaire | id saute (4 -> 6, puis 6 -> 8) : les ids ne sont jamais reutilises |
| `noms`, `assist_*`, `[commentaires]` | Identiques aux autres objets |

---

## Points ouverts

- Semantique de `saisie=`, `minmaj=`, `sequence=` dans `[description]` et
  `defaut=`/`obligatoire=` dans `[param_saisie]` (observes corpus).
- Ordre canonique : resolu dans structure-dhsi.md -- `noms` avant `cadrage` confirme
  par le pack, `angle` avant `noms` releve dans l'editeur sur le `multi_choix`.
- Champs a sous-champs (champs composes), champs de tableau : a couvrir avec
  le bloc tableau.
- Suppression du dernier champ d'un enreg : la ligne `[enregistrements]` est-elle
  purgee automatiquement ?
