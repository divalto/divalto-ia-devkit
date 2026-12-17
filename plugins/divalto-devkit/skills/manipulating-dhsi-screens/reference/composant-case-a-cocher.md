# Composant `case_a_cocher` (impression) -- case imprimee cochee/decochee

> Grammaire relevee dans l'editeur xwin 6.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les 811 masques d'impression du
> pack standard X.13 223a : 835 `[case_a_cocher]` dans 124 masques. Les chiffres de detail (repartition
> des valeurs, pourcentages) restent ceux du pack sp223c (814 masques, mesure du 2026-10-15).
> Releve date dans [mesures-corpus.json](mesures-corpus.json).

Pendant impression du composant `case_a_cocher` du .dhsf (skill
`manipulating-dhsf-screens`) :
meme liaison donnee autonome et meme couple `valeur=`, mais parametrage
reduit (pas de saisie).

## Contenu

- Quand utiliser
- Grammaire
- Sous-sections detaillees
- donnee= a 4 composants : champs dimensionnes
- Releves dans l'editeur
- Confrontation au pack X.13
- Points ouverts

---

## Quand utiliser

`case_a_cocher` imprime l'etat coche/decoche d'un champ de donnee, avec un
libelle accole. La case est cochee quand la valeur du champ vaut la
premiere composante de `valeur=`, decochee quand elle vaut la seconde.

Comme pour le `champ`, l'enregistrement (dictionnaire + vue) doit etre
declare AVANT de poser l'objet (cf. composant-champ.md).

---

## Grammaire

Ordre canonique des attributs tel qu'ecrit par le writer xwin :

```ini
[case_a_cocher]
 [presentation]
  position=Y,X              ; obligatoire -- unites fines
  taille=H,L                ; obligatoire
  noms="<nom>"              ; optionnel -- nom logique
  id=N                      ; obligatoire
  wstyle="STD"              ; obligatoire -- pas de colonnes_saisie
  assist_noms="<nom>"       ; optionnel -- nom pour la personnalisation
  assist_masquable=0        ; optionnel -- defaut oui (absent)
 [description]
  donnee=<vue>,<champ>,<alias>[,<indice>]  ; obligatoire -- indice si champ dimensionne
 [param_case]
  texte="<libelle>"         ; optionnel (59% corpus) -- libelle accole a la case
  cadrage=droite            ; ABSENT = texte a gauche de la case ; droite = texte a droite (defaut creation)
  valeur="<coche>","<decoche>"  ; obligatoire -- convention standard "2","1" (92% corpus)
  choix="<XX>fdmc.dhfi","<code>"  ; liaison multichoix -- ecrite MEME VIDE ("<XX>fdmc.dhfi","")
 [commentaires]             ; optionnel -- toujours en dernier
```

## Sous-sections detaillees

### `[presentation]`

Modele commun a tous les objets (cf. composant-obj-texte.md). Comme le
multi_choix : pas de `colonnes_saisie`. `angle`/`cadrage`/`multi_ligne` :
non observes au corpus sur ce composant.

### `[description]`

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `donnee=<vue>,<champ>,<alias>[,<indice>]` | Oui | Liaison donnee. QUATRIEME composante = indice pour un champ DIMENSIONNE (ex. `donnee=xq,choix,xq,1` = `choix[1]`). Cf. section dediee. |
| `minmaj=` | Non | 337 occ. corpus (40%), non ecrit a la creation -- meme mystere que sur multi_choix. |

Pas de `format=` ni de `[param_saisie]` sur ce composant (0 occurrence
corpus) -- difference avec champ et multi_choix.

### `[param_case]`

Seules 4 cles existent dans tout le corpus :

| Propriete | Obligatoire | Valeur |
|-----------|-------------|--------|
| `texte="<X>"` | Non (59% corpus) | Libelle accole a la case. Ecrit a la creation. |
| `cadrage=droite` | Non (89% corpus) | Position du TEXTE par rapport a la case. Propriete xwin "texte a gauche de la case" : NON (defaut creation) -> `cadrage=droite` ecrit ; OUI -> attribut ABSENT. Persistance inversee du meme type que `esp_si_zero` : le defaut fichier (absent = texte a gauche) n'est pas le defaut de creation xwin (droite). `droite` est la SEULE valeur observee au corpus. |
| `valeur="<coche>","<decoche>"` | Oui (100% corpus) | Couple de valeurs du champ. Convention standard `"2","1"` (769/835) ; variantes `"1","0"`, `"2","2"`, `"1"," "`... Valeurs libres. |
| `choix="<XX>fdmc.dhfi","<code>"` | Oui a la creation | Liaison a une table multichoix, MEME SYNTAXE que le composant multi_choix. Ecrite des la creation avec un code VIDE (`"gtfdmc.dhfi",""`) ; renseigner le dictionnaire multichoix remplit la 2e composante (ex. `"ACVE"`). Corpus : 211 vides / 238 renseignes / 386 absents (fichiers anciens ?). |

Ordre canonique : `texte`, `cadrage`, `valeur`, `choix`.

---

## donnee= a 4 composants : champs dimensionnes

Syntaxe GENERALE de `donnee=` (pas specifique a la case a cocher) : pour un
champ dimensionne (tableau), une 4e composante porte l'INDICE :

```ini
donnee=xq,choix,a5xq,11    ; champ choix, indice 11
```

Corpus case_a_cocher : 488 quadruplets / 347 triplets -- le champ `choix`
du dossier (tableau de flags) est le cas d'usage dominant de ce composant.

---

## Releves dans l'editeur

xwin 6.0, une propriete a la fois, objet sur `xq.choix[1]` (dictionnaire `gtfdd.dhsd`) :

| Test | Resultat |
|------|----------|
| Creation (case basique) | `[param_case]` complet d'emblee : `texte="ma case a cocher"`, `cadrage=droite`, `valeur="2","1"`, `choix="gtfdmc.dhfi",""` ; donnee en QUADRUPLET `xq,choix,xq,1` (indice de dimension) |
| Texte a gauche de la case -> oui | Ligne `cadrage=droite` SUPPRIMEE (absent = texte a gauche) |
| Valeurs coche/decoche | `valeur="4","3"` -- valeurs libres, couple quote |
| Dictionnaire multichoix renseigne | `choix="gtfdmc.dhfi","ACVE"` -- 2e composante remplie |
| Style | `wstyle="PETIT_GRIS"` |
| Nom de l'objet | `noms=` entre `taille` et `id` (slot canonique) |
| Masquable utilisateur a non | `assist_masquable=0` en fin de section |
| Nom pour la personnalisation | `assist_noms=` inseree AVANT `assist_masquable` (ordre assist_* revalide, observes ensemble) |
| Commentaire | `[commentaires]` en derniere position, contenu brut colonne 0 |

---

## Confrontation au pack X.13

835 case_a_cocher dans 124 des 811 masques (pack 223a) :

- Sous-sections : presentation/description/param_case 100%, commentaires 3.
  JAMAIS de param_saisie ni de format.
- `[presentation]` : noms 84, assist_noms 6, id_tableau_parent_xmi/
  id_colonne_xmi 12 (cases dans un tableau), lien_fige 3. Pas de style
  legacy notable.
- `valeur=` : `"2","1"` a 92%.
- `cadrage=` : uniquement `droite` (746/835).

---

## Points ouverts

- `minmaj=` : 40% du corpus, pas ecrit a la creation (meme point ouvert que
  multi_choix).
- Rendu du couple `valeur=` quand le champ ne vaut ni coche ni decoche.
- `choix=` : role exact de la liaison multichoix sur une case a cocher a
  l'impression (controle ? resolution ?).
