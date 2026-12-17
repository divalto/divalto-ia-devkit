---
name: modifying-diva-entity
description: >
  Modifie une entite metier DIVA existante : ajout de champ(s), modification de
  Nature/type, suppression de champ. Met a jour le dictionnaire (.dhsd) avec
  recalcul automatique des positions, le masque ecran (.dhsf), recompile et
  synchronise SQL. Orchestration LLM avec 4 checkpoints de validation humaine.
  A utiliser quand le developpeur veut faire evoluer une table existante (ajouter,
  modifier ou supprimer un champ) avec propagation du dictionnaire au masque et a SQL.
---

# Modifying DIVA Entity

## Contenu

- Operations supportees
- Workflow complet (7 etapes, 4 checkpoints)
- Scripts disponibles
- References

---

## Operations supportees

| Operation | Description | Impact masque | Impact SQL |
|-----------|-------------|---------------|------------|
| **Ajout** | Ajouter un ou plusieurs champs a une table existante | Oui (add-field) | Oui (ADD COLUMN) |
| **Modification** | Changer la Nature/type d'un champ existant | Non | Oui (ALTER COLUMN) |
| **Suppression** | Retirer un champ d'une table | Oui (remove widget) | Oui (DROP COLUMN, perte de donnees) |
| **Ajout FK** | Brancher un zoom standard sur un champ existant (FK vers T013, T007, ART, CLI, ...) | Oui (f8, callback, bouton zoom) | Non |

---

## Prerequis

Skills necessaires sur le poste :
- `managing-diva-dictionaries` (validation post-modification)
- `manipulating-dhsf-screens` (mise a jour masque)
- `compiling-diva-projects` (recompilation)
- `syncing-diva-sql` (synchronisation SQL)

---

## Workflow complet

### Parametres a obtenir du collaborateur

| Parametre | Exemple | Requis |
|-----------|---------|--------|
| Operation | add / modify / remove / **add-fk** | Oui |
| Dictionnaire (.dhsd) | gtfdd.dhsd | Selon operation (non requis pour add-fk) |
| Table | Livre | Oui |
| Champ(s) | NbPages / RacPays | Oui |
| Nature (add/modify) | 11,0 | Selon operation |
| Apres (add) | Libelle | Optionnel |
| Cible FK (add-fk) | T013 / T007 / ART / CLI | Oui pour add-fk |
| Numero zoom (add-fk) | 9053 | Optionnel (advisory, pour le masque) |
| Chemin Module Check (add-fk) | gttmchk{entite}.dhsp | Oui pour add-fk |
| Chemin masque (add-fk) | gtez{entite}_sql.dhsf | Oui pour add-fk |
| RecordSql de l'entite (add-fk, `{NOM_RSQL}`, case mixte) | RaceChienSQL | Oui pour add-fk |

---

### Etape 1 : Etat actuel de la table

```bash
py modifying-diva-entity/scripts/modify_dhsd_table.py \
    --action list-fields --dhsd "{DHSD_PATH}" --table "{TABLE}"
```

Presenter au collaborateur : champs, positions, tailles, Nature, index.

### Etape 2 : Analyse d'impact

Selon l'operation :

**Ajout** : calculer la taille du nouveau champ (`nature_to_size`), montrer quels champs seront decales, impact sur Filler/Taille. **Pour ne decaler aucun champ**, ajouter juste avant le `Filler` (`--after <champ qui le precede>`), s'il a la place : le nouveau champ prend le debut du `Filler`, qui retrecit d'autant, et `Taille=` ne change pas (mesure : 8 octets ajoutes devant un `Filler` de 20 le ramenent a 12, aucune autre position ne bouge). Ajoute plus haut, il decale les champs qui le suivent.

**Modification** : calculer le delta de taille (ancienne Nature vs nouvelle), montrer la cascade de repositionnement. Si le champ est dans un index, signaler le recalcul des positions cumulees.

**Suppression** : avertir explicitement de la **perte de donnees irreversible** apres synchro SQL. Lister les index impactes.

> **CHECKPOINT CP1 -- Intention et impact**
> Presenter :
> - L'operation demandee et le(s) champ(s) concerne(s)
> - L'etat actuel (positions, Taille)
> - L'impact prevu (champs decales, delta Taille, index impactes)
> - Pour suppression : avertissement perte de donnees
> Attendre validation avant de modifier le dictionnaire.

### Etape 3 : Modification du dictionnaire

> **Dictionnaire de SURCHARGE (`<dict>u.dhsd`)** : `modify_dhsd_table.py` ne gere que les tables standard `[TABLE]`. Sur une surcharge (table cible declaree en `[TABLEU]`), il **refuse et redirige**. Pour ajouter un champ **en surcharge** (ancrage container `U<Table>`, offset cumule, blocs `[TABLEU]`/`[BASEU]`), passer par **`managing-diva-dictionaries` / `generate_surcharge_field.py`** (regles DICT14/DICT15). Cf. [managing-diva-dictionaries/reference/dhsd-surcharge-pattern.md](../managing-diva-dictionaries/reference/dhsd-surcharge-pattern.md).

La sauvegarde `<fichier>.devkit.bak` du `.dhsd` est faite **par defaut** avant toute ecriture
(`--no-backup` pour s'en passer ; pas d'option `--backup`), remplacee a chaque ecriture -- le JSON
la nomme (`backup`, `backup_replaced`). Une copie `<fichier>.bak` faite a la main n'est jamais touchee.

**Ajout :**
```bash
py modifying-diva-entity/scripts/modify_dhsd_table.py \
    --action add-field --dhsd "{DHSD_PATH}" --table "{TABLE}" \
    --name "{CHAMP}" --nature "{NATURE}" --after "{APRES}"
```

**Modification :**
```bash
py modifying-diva-entity/scripts/modify_dhsd_table.py \
    --action modify-field --dhsd "{DHSD_PATH}" --table "{TABLE}" \
    --name "{CHAMP}" --new-nature "{NATURE}"
```

**Suppression :**
```bash
py modifying-diva-entity/scripts/modify_dhsd_table.py \
    --action remove-field --dhsd "{DHSD_PATH}" --table "{TABLE}" \
    --name "{CHAMP}"
```

**Refus explicites, fichier intact (exit 1)** -- le script ne produit pas un dictionnaire
incoherent pour obeir a la commande :
- un champ **deja declare** avec une autre Nature (une declaration `[CHAMP]` vaut pour
  toutes les tables qui emploient le champ, et `add-field` ne la reecrit pas) ;
- `modify-field` sur un champ **employe par une autre table**, quand la nouvelle taille la
  rendrait incoherente : la Nature change dans la declaration globale, et le script ne
  recalcule que `--table`. Dans l'autre table, une taille differente de la place reservee
  suffit -- agrandir comme retrecir, ses positions ne bougent pas ; en **dernier** champ,
  rien ne le suit, et seule une taille qui depasse la fin de l'enregistrement (`Taille=`)
  est refusee. Le message nomme chaque table et la place qu'elle reserve. Passer par
  `managing-diva-dictionaries` (`modify_field_nature.py`), qui recalcule chaque table et
  chaque index qui emploient le champ. **A taille egale** (`10` -> `10,0`, `12,D2` ->
  `12,D3`), rien ne bouge nulle part : le changement passe ;
- une table **embarquee** par une autre via `TableInsere=` : toute modification peut changer
  sa `Taille=` alors que la longueur de la fenetre reste figee chez l'hote, qui devient faux
  en silence (331 tables embarquees dans le standard). Le message nomme l'hote ;
- un argument portant un caractere **impossible a ecrire en ISO-8859-1** (ligature, chiffre
  non latin, espace insecable fine) : le contenu est encode **avant** toute ouverture du
  fichier, et l'ecriture est atomique. Ouvrir d'abord vidait le dictionnaire a 0 octet ;
- une Nature qui donnerait une taille nulle ou negative, ou mal formee (`0,D2`, `12,D10`) ;
- un `.dhsd` deja non conforme **avant** ecriture (UTF-8, sequences UTF-8 melees a de
  l'ISO-8859-1, CR isole) : le message dit l'etat mesure et le remede propre a chacun ;
- une table dont la zone `[CHAMPS]` porte une fenetre `TableInsere=` ou un bloc `[UNION]`,
  ou une table **sans** `[CHAMPS]` : le script reecrit `[CHAMPS]` a partir des seules lignes
  `Nom=`, et il supprimait ces blocs (ou ecrivait dans la table voisine). Ces tables se
  modifient a la main, en gardant chaque bloc a sa position.

### Etape 4 : Validation dictionnaire

```bash
py managing-diva-dictionaries/scripts/validate_dhsd.py \
    --path "{DHSD_PATH}" --table "{TABLE}"
```

Doit retourner 0 erreurs. Puis re-lister les champs pour montrer l'etat final :

```bash
py modifying-diva-entity/scripts/modify_dhsd_table.py \
    --action list-fields --dhsd "{DHSD_PATH}" --table "{TABLE}"
```

> **CHECKPOINT CP2 -- Dictionnaire modifie**
> Presenter :
> - Comparaison avant/apres (positions, Taille, Filler)
> - Resultat de validation DICT01-DICT17 (0 erreurs)
> - Sauvegarde creee (`backup` du JSON : `<fichier>.devkit.bak`)
> Attendre validation avant de modifier le masque.

### Etape 5 : Mise a jour du masque (ajout et suppression uniquement)

**Ajout de champ :**
Un champ oui/non (case a cocher) ne passe pas par `add-field`, qui pose un `[champ]` saisi : maillons 3 et 4 de
[reference/modification-checklist.md](reference/modification-checklist.md), « Les quatre maillons d'un champ a domaine de valeurs ».
```bash
py manipulating-dhsf-screens/scripts/dhsf_modify.py \
    --path "{DHSF_PATH}" --action add-field --params '{
        "page_numero": {PAGE},
        "label": "{LABEL}",
        "vue": "{VUE}",
        "champ": "{CHAMP_LOWER}",
        "alias": "{ALIAS}"
    }'
```

**Suppression de champ :** pas de script `remove-field` dans `dhsf_modify.py`. Procedure manuelle :
1. Parser le masque : `py .../dhsf_parser.py --path "{DHSF_PATH}" --summary`
2. Localiser les widgets referençant le champ (chercher `donnee=...,{champ},...`)
3. Supprimer les blocs `[champ]` et `[obj_texte]` correspondants via `writing-diva-files`

**Modification de Nature :** aucun changement de masque necessaire (le binding `donnee=` ne reference pas la Nature). Passer directement a l'etape 6.

**Ajout FK (operation `add-fk`) :** delegue au skill `binding-zoom-to-field` (FK-04). Cette operation ne touche PAS au dictionnaire (etapes 3-4 sont skippees) ; seuls le Module Check (.dhsp) et le masque (.dhsf) sont modifies.

```bash
# Couche 1 : Module Check
py binding-zoom-to-field/scripts/dhsp_add_fk.py \
    --path "{DHSP_MCHK_PATH}" \
    --src-table {TABLE_MAJUSCULE} \
    --fk {CHAMP}:{TARGET}[:{ZOOM}] \
    --search-dir "<sources du standard>"

# Couches 2 + 3 : masque (structurel + callback [diva])
py manipulating-dhsf-screens/scripts/dhsf_add_fk.py \
    --path "{DHSF_PATH}" \
    --rsql {NOM_RSQL} \
    --src-table {TABLE_MAJUSCULE} \
    --fk {CHAMP}:{TARGET}[:{ZOOM}]
```

`--search-dir` est obligatoire : le module de controle de la cible se lit dans les sources -- un `--search-dir` par ligne de `{CHEMIN_ERP_STANDARD}`, plus `{CHEMIN_SPECIFIQUE}` si la cible est une entite du partenaire (contrat de session de `understanding-integrator-workspace`).

Le champ cible doit **deja exister** dans le dictionnaire et dans le masque (sinon utiliser `add` pour l'ajouter puis `add-fk`). Cf. [binding-zoom-to-field/SKILL.md](../binding-zoom-to-field/SKILL.md) pour les regles de detection (dict, NomVue, prefix) et les limitations V1 (cardinalite 1:1).

> **CHECKPOINT CP3 -- Masque mis a jour** _(skip si modification de Nature)_
> Presenter : champ(s) ajoute(s)/supprime(s), page, IDs alloues ; pour un champ case a cocher ou a liste de valeurs, les maillons 3 et 4 de la checklist, faits ou listes.
> Pour `add-fk` : presenter les imports Module ajoutes, les procedures `Check_*_Field_*` generees, les f8/diva_apres injectes dans le masque, le nom de la procedure `Champ_*_Ap` et son `<id>` sequentiel.
> Attendre validation avant de compiler.

### Etape 6 : Compilation

Compiler via **`compiling-diva-projects`** (il porte l'arbre de decision « ou compiler un
source » et la syntaxe xwin7 a jour) -- ne PAS recopier de commande harness ici, elle derive.
Les fichiers modifies ici appartiennent **deja** a un sous-projet : les compiler dans leur
structure reelle, en cible.

```bash
py compiling-diva-projects/scripts/compile_project.py \
    --project "<.dhpt du workspace>" --sousproject "<sous-projet portant les fichiers modifies>" \
    --profile "<profil du .dhpt>" --log-path "<chemin/log.txt>"
```

Le `.dhpt` et le sous-projet sont ceux identifies par `understanding-integrator-workspace` ; pour un
fichier de **surcharge**, `--sousproject` vise le sous-projet **standard**, pas la `.dhps` `u` que xwin7
refuse (cf. `compiling-diva-projects`). Lister les profils avec `compile_project.py --project "<.dhpt>" --list-profiles`.

Retourne un JSON `{success, summary, errors, ...}` : le verdict est **deja applique** (ne pas
le re-juger sur `Erreur(s)=0`).

> **Apres une modification de structure dans un `.dhsd`** (taille, ajout/suppression de champ) :
> `--action buildall` est **obligatoire** -- un `build` ne recompile pas le masque inchange, qui
> garde l'ancienne taille en cache et fait echouer le runtime (cf. `compiling-diva-projects`).

### Etape 7 : Synchronisation SQL -- **si la table est persistee**

**Decider d'abord** : la table est-elle rattachee a une base ? C'est-a-dire son nom
figure-t-il dans le `[TABLES]` d'un bloc `[BASE]` du dictionnaire ?

| La table... | Etape 7 |
|-------------|---------|
| figure dans le `[TABLES]` d'une `[BASE]` -> **persistee** | **synchro SQL obligatoire**. Sans elle, la colonne existe au dictionnaire mais **pas** en base : erreur a la premiere ecriture, en runtime. |
| ne figure dans aucun `[TABLES]` -> structure de **travail / affichage**, en memoire | **aucune synchro**. S'arreter apres la compilation. |

Ce n'est pas un cas marginal : sur un dictionnaire specifique reel de 103 tables, **26
(25 %) ne sont rattachees a aucune base**. Et **`NomOdbc` n'est pas le critere** -- il est
facultatif et ne donne que le nom des requetes ODBC (la colonne SQL porte le `Nom=`).

Si persistee, suivre le workflow `syncing-diva-sql` pour mettre a jour la structure SQL.

> **CHECKPOINT CP4 -- Compilation + synchro SQL**
> Presenter : resultat compilation (0 erreurs ou liste), resultat synchro.
> Workflow termine. Proposer au collaborateur de tester dans l'ERP.

---

## Scripts disponibles

| Script | Role | Entree | Sortie JSON |
|--------|------|--------|-------------|
| `scripts/modify_dhsd_table.py` | Modifie les tables d'un .dhsd | `--action` `--dhsd` `--table` [+ args action] | Voir ci-dessous |
| `scripts/_nature_to_size.py` | Module interne (vendoring) | Import uniquement | - |
| `scripts/_ecriture_sure.py` | Module interne (vendoring) : encode avant d'ouvrir, ecrit atomiquement | Import uniquement | - |

### Actions de modify_dhsd_table.py

| Action | Parametres supplementaires | Sortie |
|--------|---------------------------|--------|
| `list-fields` | _(aucun)_ | `{success, fields[], taille, tables_inserees[], unions[], indexes[], incoherences[]}` |
| `add-field` | `--name` `--nature` [`--after`] [`--dry-run`] [`--no-backup`] | `{success, field, position, taille_before, taille_after, champ_created, verification}` |
| `modify-field` | `--name` `--new-nature` [`--dry-run`] [`--no-backup`] | `{success, field, old_nature, new_nature, old_size, new_size, taille_after, indexes_updated, verification}` |
| `remove-field` | `--name` [`--dry-run`] [`--no-backup`] | `{success, field, taille_before, taille_after, indexes_updated, verification}` |

> **`list-fields` ne rend jamais une taille vide en silence (#554).** Une taille inconnue
> (dernier champ d'une table sans `Taille=`) ou une disposition incoherente (taille
> negative, premier champ hors position 1) va dans `incoherences`, et l'action **echoue**
> (`success: false`, exit 1) : une seule taille fausse invalide tout calcul de position en
> aval. Le JSON est ecrit quand meme, pour que le constat soit lisible.
>
> **La disposition compte les blocs de `[CHAMPS]`, pas seulement les champs.** Une fenetre
> `TableInsere=<table>,<position>,<longueur>,...` (l'enregistrement d'une autre table
> embarque) et un bloc `[UNION]` (`TailleUnion=<position>,<longueur>`, membres en position
> **relative** a l'union) occupent leur place : l'element suivant commence a
> `position + longueur`. Ils sont rendus dans `tables_inserees` et `unions` (membres en
> position absolue, hors de `fields`). Mesure sur les 27 dictionnaires du standard X.13 : 635
> fenetres dans 634 tables (dont 598 qui commencent par une fenetre) et 10 unions, toutes
> contigues. Sans elles, `list-fields` echouait sur 598 tables legitimes (593 fenetres en
> tete, 3 unions, 2 tables sans `[CHAMPS]` qui prenaient celui de leur voisine) et donnait
> des tailles fausses sans rien dire. Avec elles, sur plus de 54 400 champs confrontables (Nature
> convertible, hors tableau, hors dernier champ, `Filler` et U-field), la taille deduite de
> la disposition vaut celle de la Nature, sans exception. Une table sans zone `[CHAMPS]` (3
> dans le standard) rend `fields: []` et `sans_champs: true`.
>
> **`old_size` se mesure sur la table** (place reservee avant modification), comme les
> autres tailles : il ne vaut plus `null` quand l'ancienne Nature est inconnue -- sauf sur
> le **dernier** champ, dont la place va jusqu'a `Taille=` et inclut la place libre de fin
> d'enregistrement : `old_size` y est la taille de l'ancienne Nature, `null` si elle est
> inconnue.

> **`success` se deduit d'une relecture du `.dhsd`, il ne s'annonce pas.** Apres ecriture,
> le script **relit** le fichier et confronte ce qu'il y trouve a ce qu'il annonce :
> presence du fichier, absence de sequences UTF-8 la ou DIVA attend de l'ISO-8859-1 (y
> compris melees a de l'ISO-8859-1), fins de ligne toutes CRLF, presence (ou disparition)
> effective du champ dans la table, `Taille=` relue egale a celle qui a ete calculee,
> Nature relue egale a celle demandee, et **place reservee** au champ dans la table
> (`taille_reservee`) egale a la taille de sa Nature relue. Le bloc `verification` porte
> ces mesures et la liste des `ecarts` ; un ecart ⇒ `success: false`, motif sur stderr et
> **exit 3**. Ce que la relecture n'a pas pu confronter (Nature inconnue du convertisseur,
> champ standard sans declaration) est ecrit dans `non_mesure`, jamais compte comme
> verifie.
>
> En `--dry-run`, rien n'est ecrit : `verification.effectuee` vaut `false` et porte la
> `raison`. Le script ne revendique jamais un controle qui n'a pas eu lieu.

**Exit codes** : 0 = succes, 1 = erreur utilisateur (Nature invalide, champ deja declare avec une autre Nature, champ employe par une autre table pour `modify-field`, champ standard protege, table en surcharge, .dhsd non conforme avant ecriture, table portant `TableInsere=` / `[UNION]` ou sans `[CHAMPS]` pour une ecriture ; pour `list-fields` : taille inconnue ou disposition incoherente), 2 = ressource introuvable (.dhsd, table ou champ) ou erreur d'usage (option inconnue, `--action` / `--dhsd` / `--table` manquant -- message d'argparse), 3 = erreur interne **ou effet non confirme par la relecture**.

---

## References

### Interne au skill

- `reference/modification-checklist.md` : checklist avant/apres chaque operation

