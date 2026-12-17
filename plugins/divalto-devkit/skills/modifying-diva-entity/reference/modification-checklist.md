# Checklist de modification d'entite

## Avant toute modification

- [ ] Identifier le fichier .dhsd et le nom exact de la table
- [ ] Lancer `list-fields` pour voir l'etat actuel (champs, positions, taille, index)
- [ ] Identifier le masque ecran (.dhsf) si ajout ou suppression de champ
- [ ] Verifier que le projet compile sans erreur avant de commencer (baseline)

## Ajout de champ

- [ ] Verifier que le nom de champ n'existe pas deja dans le dictionnaire avec une Nature differente (`add-field` le refuse desormais, fichier intact)
- [ ] Choisir la Nature (voir `reference/nature-types.md` dans managing-diva-dictionaries)
- [ ] Decider du placement (apres quel champ existant)
- [ ] Si le champ est cle d'un nouvel index, planifier la creation d'index separement

### Les quatre maillons d'un champ a domaine de valeurs (case a cocher, liste) (#1036)

Le dictionnaire seul ne suffit pas : sans les maillons 3 et 4, le champ compile, mais
l'objet metier ne lui connait aucune liste de valeurs, et il n'est ni visible ni saisissable
dans la fiche.

1. [ ] **Dictionnaire** : `[CHAMP]` + place dans `[CHAMPS]` (etape 3 du workflow).
2. [ ] **Proprietes** dans l'objet metier : `case "<CHAMP>"` dans `Get_<TABLE>_FieldProperties`.
3. [ ] **Domaine de valeurs** dans l'objet metier : une fonction `GetValues_<TABLE>_Field_<Champ>`
   (convention du standard : `GetOMName_Function_GetValuesField` dans `a5tcchk000.dhsp`).
   Le controle commun de champ de l'objet metier appelle cette fonction par son nom.
   Pour une case a cocher, modele du standard :
   ```
   ;*
   Public function Char GetValues_<TABLE>_Field_<Champ>
   ;case a cocher
   beginf
   	freturn(GetValues_OuiNon() && '<DEFVALUE>' & <TABLE>_INIT.<Champ>)
   endf
   ```
   `GetValues_OuiNon()` (`a5tmchk000.dhsp`) declare **1 = Non, 2 = Oui**. Pour une liste de valeurs :
   `GetValues_Combo(<entree>, dico = <dictionnaire de multichoix>)` ou `GetValues_ListValue(...)`.
4. [ ] **Masque** : un widget `[case_a_cocher]` (pas un `[champ]`, qui affiche la valeur
   numerique brute) avec `[param_case]` `valeur="2","1"` (valeur cochee, puis non cochee),
   dans la fiche du masque zoom (page 11). `dhsf_modify.py --action add-field` n'ecrit
   qu'un `[champ]` : la case se pose a la main, via `writing-diva-files`.

## Modification de Nature

- [ ] Ne JAMAIS modifier les champs standard (Ce1, Dos, UserCr, UserMo, UserTrace)
- [ ] Passer d'une petite taille a une grande : augmente la taille du record
- [ ] Passer d'une grande taille a une petite : libere de l'espace (Filler augmente)
- [ ] Si le champ est dans un index : les positions cumulees de l'index seront recalculees
- [ ] Si le champ est employe par d'AUTRES tables et que sa taille change : `modify-field` refuse (il ne recalcule que `--table`) -- passer par `managing-diva-dictionaries` (`modify_field_nature.py`). A taille egale, le changement passe
- [ ] Verifier que le code source DIVA n'assume pas une taille specifique

## Suppression de champ

- [ ] PERTE DE DONNEES : toutes les valeurs de cette colonne seront perdues apres synchro SQL
- [ ] Ne JAMAIS supprimer le U-field ni les champs standard
- [ ] Verifier que le champ n'est pas reference dans le code source (RecordSql, Module Check, Zoom)
- [ ] Verifier que le champ n'est pas dans un index critique
- [ ] Le bloc [CHAMP] global n'est PAS supprime (peut etre utilise par d'autres tables)

## Apres toute modification

- [ ] `validate_dhsd.py --path --table` doit retourner 0 erreurs
- [ ] `list-fields` pour verifier le nouvel etat
- [ ] Recompiler le projet/sous-projet concerne
- [ ] Synchro SQL si ajout ou suppression de colonne
- [ ] Tester dans l'ERP que le zoom fonctionne correctement
