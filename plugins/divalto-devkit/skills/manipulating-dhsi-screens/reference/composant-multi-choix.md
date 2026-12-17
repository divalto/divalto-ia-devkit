# Composant `multi_choix` (impression) -- code multichoix imprime

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 2660 `[multi_choix]` dans 453 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `multi_choix` du .dhsf (skill
`manipulating-dhsf-screens`) : meme
liaison a une table multichoix (`choix="<XX>fdmc.dhfi","<CODE>"`), mais pas
de liste deroulante -- a l'impression, l'objet imprime la valeur du champ
lie ; code brut ou libelle resolu par la table multichoix : non etabli (Points ouverts).

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- Releves dans l'editeur
- Confrontation au pack X.13
- Points ouverts

---

## Quand utiliser

`multi_choix` imprime un champ de donnee lie a une **table multichoix**
(fichier `<XX>fdmc.dhfi` du domaine + code de la table). Usage typique :
imprimer un code a choix ferme (type de tiers, statut, mode...) sur un etat.

Comme pour le `champ`, l'enregistrement (dictionnaire + vue) doit etre
declare AVANT de poser l'objet (cf. composant-champ.md, section
"Prerequis : l'enregistrement").

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[multi_choix]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire -- recalculee par xwin si angle
  angle=N                   ; optionnel -- 0 occurrence corpus (jamais utilise en standard) mais accepte
  noms="<nom>"              ; optionnel -- nom logique
  id=N                      ; obligatoire -- compteur [masque].dernier_id
  wstyle="STD"              ; obligatoire -- PAS de colonnes_saisie (difference vs champ)
  multi_ligne=1             ; optionnel -- defaut non (absent)
  assist_noms="<nom>"       ; optionnel -- nom pour la personnalisation
  assist_masquable=0        ; optionnel -- defaut oui (absent)
 [description]
  donnee=<vue>,<champ>,<alias>  ; obligatoire -- liaison donnee (triplet champ)
  format="<fmt>"            ; optionnel -- rare en standard (11 occ. corpus)
  minmaj=majuscules         ; 74% du corpus, seule valeur observee -- PAS ecrit a la creation (voir points ouverts)
 [param_saisie]
  esp_si_zero=oui           ; ecrit a la creation -- persistance inversee (absent = non), SEUL contenu de param_saisie (jamais de type_date)
 [param_multi]
  choix="<XX>fdmc.dhfi","<CODE>"  ; obligatoire -- fichier multichoix du domaine + code table, toujours 2 composants
  ouverture=oui             ; 72% du corpus, seule valeur observee -- absent a la creation (persistance inversee probable)
 [commentaires]             ; optionnel -- toujours en dernier
```

## Sous-sections detaillees

### `[presentation]`

Modele commun a tous les objets (cf. composant-obj-texte.md). Differences
avec le `champ` :

- **Pas de `colonnes_saisie`** (0 occurrence corpus sur 2674 objets).
- `angle` / `cadrage` : jamais utilises par le standard (0 occurrence corpus),
  mais `angle` est accepte et serialise normalement (teste, avec recalcul
  auto de `taille`).

### `[description]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `donnee=<vue>,<champ>,<alias>` | Oui | Liaison donnee, identique au champ. Ex. `donnee=xq,ticod,xq`. |
| `format="<fmt>"` | Non | Meme mecanique que le champ, mais rare en standard (11/2674). |
| `minmaj=majuscules` | Non | Present sur 74% du corpus, seule valeur `majuscules`. NON ecrit a la creation d'un objet neuf (teste sur ticod) -- origine a elucider (propriete xwin ? writer historique ?). |
| `saisie=` | Non | Residuel (40 occ. corpus), sans objet en impression. |

### `[param_saisie]`

Contenu unique : `esp_si_zero=oui` (2526 occ. corpus, toutes a `oui`).
Ecrit des la creation de l'objet. Persistance inversee : absent = non.
**Jamais de `type_date`** (0 occurrence corpus) -- difference notable avec
le `champ`, dont `[param_saisie]` contient toujours `type_date`.

### `[param_multi]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `choix="<fichier>","<code>"` | Oui | Table multichoix : fichier `<XX>fdmc.dhfi` du domaine (corpus : cc 1237, gt 964, rc 235, qu 55, pp 46...) + code de la table (ex. `"TICOD_6"`). Toujours exactement 2 composants (2674/2674). Meme convention que le multi_choix .dhsf. |
| `ouverture=oui` | Non | 1906 occ. corpus, toutes a `oui` ; absent sur un objet neuf. Persistance inversee probable (absent = non). Propriete xwin correspondante a identifier (non testee). |
| `obligatoire=` | Non | 1 occurrence corpus -- residu sans objet en impression. |

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois, objet sur `xq.ticod` (dictionnaire `gtfdd.dhsd`) :

| Test | Resultat |
|------|----------|
| Creation | 4 sous-sections d'emblee : presentation (position, taille, id, wstyle), description (donnee seule), param_saisie (`esp_si_zero=oui`), param_multi (`choix="gtfdmc.dhfi","TICOD_6"`) ; PAS de colonnes_saisie, PAS de type_date, PAS de minmaj, PAS d'ouverture |
| Style STD -> PETIT | `wstyle="PETIT"` |
| Multi-ligne a oui | `multi_ligne=1` apres `wstyle` (commun) |
| Format ajoute | `format="0009"` dans `[description]` apres `donnee` (meme slot que champ) |
| Angle a 42 | `angle=42` entre `taille` et `id` ; `taille` recalculee 8,68 -> 45,68 |
| Nom de l'objet | `noms="nom_objet"` insere ENTRE `angle` et `id` -- resout l'ordre canonique complet : position, taille, angle, noms, cadrage, id, ... |
| Nom pour la personnalisation | `assist_noms="nom perso"` apres `multi_ligne` (espace conserve dans la valeur) |

---

## Confrontation au pack X.13

2660 multi_choix dans 453 des 811 masques (pack 223a) :

- Sous-sections : presentation/description/param_multi 100%, param_saisie 95%
  (absents = fichiers anciens, comme pour le champ).
- `[presentation]` : noms 262, assist_noms 178, lien_fige 71 ;
  `id_tableau_parent_xmi`/`id_colonne_xmi` 174 (multi_choix places dans un
  `[tableau_imp]` : la premiere cle designe le tableau, la seconde sa colonne --
  `structure-dhsi.md`, section 4) ; cosmetiques rares (wfonte 8, wnom_police 2) ;
  `style=` legacy 529 (fichiers anciens).
- Aucun angle, aucun cadrage, aucun colonnes_saisie.

---

## Points ouverts

- Propriete xwin correspondant a `ouverture=` : a identifier et tester
  (oui/non -- verifier la persistance inversee).
- Origine de `minmaj=majuscules` (74% corpus mais pas a la creation) :
  propriete xwin explicite ? valeur heritee du dico par d'anciens writers ?
- Changement de table/code multichoix dans xwin : verifier la reecriture
  de `choix=`.
- Rendu a l'impression : code brut ou libelle resolu (table multichoix) ?
  et via quel style ?
