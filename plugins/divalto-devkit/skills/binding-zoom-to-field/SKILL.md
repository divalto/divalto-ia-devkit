---
name: binding-zoom-to-field
description: >
  Ajoute un binding "FK par zoom standard" a une entite metier DIVA existante
  (post-creation). Pour chaque FK declaree, enrichit le Module Check (.dhsp)
  avec le `Module` de controle de la cible (lu dans les sources, `--search-dir`) + procedures `Check_{SRC}_Field_{CHAMP}(+_Lib)`,
  puis enrichit le masque (.dhsf) avec `f8={zoom}`, `table_associee`, `diva_apres`,
  bouton zoom + procedure callback dans `[diva]`. A utiliser pour ajouter apres
  coup un binding zoom (pays/devise/...) sur une entite deja creee. Pattern
  documente dans reference/fk-pattern.md.
---

# binding-zoom-to-field

Skill post-creation pour ajouter des **foreign keys par zoom standard** aux
entites metier existantes. Complete le trio de skills createurs :

- **Creation** : `creating-diva-entity` (FK-03 : son etape CP1bis + `--fk` aux etapes 3 et 5ter)
- **Generateurs** : `generating-objet-metier --fk` (FK-01) + `manipulating-dhsf-screens/dhsf_add_fk.py` (FK-02)
- **Post-creation** : **ce skill** (FK-04) -- inject les FK dans des fichiers deja existants

## Quand utiliser ce skill

- Le **cas type** : une entite est deja en production (RACECHIEN), on
  souhaite brancher un zoom standard (ex pays 9053) sur un champ existant
  (RacPays) sans regenerer tout le Module Check
- **Evolution d'entite** : ajout d'une FK oubliee lors de la creation initiale
- **Migration** : retrofit de FK sur un corpus d'entites existantes

## Ce que le skill fait

Pour chaque FK declaree (`CHAMP:TARGET[:ZOOM]`) :

### Couche 1 -- Module Check (.dhsp)

Via `scripts/dhsp_add_fk.py` :
- Detecte le `PREFIX_` (GT_/CC_/RT_/...) depuis les appels framework existants
- Detecte le `<DICT>` (GTFDD/CCFDD/...) depuis les declarations `Record` du fichier
- Detecte le `<NomVue>` depuis `Declaration_<NomVue>` ou `RS_<NomVue>`
- Insere le `Module` de controle de la cible apres le dernier `Module` existant (idempotent). Les declarations existantes sont lues sous toutes les formes du standard : `"x.dhop"`, `'x.dhop'`, sans guillemets, casse libre, commentaire en fin de ligne. Si un module de controle doit etre declare et que le fichier ne porte aucune declaration `Module`, le script refuse (code 1, fichier intact) : y declarer le module a la main, puis relancer
- Genere `Check_<SRC>_Field_<CHAMP>` + `Check_<SRC>_Field_<CHAMP>_Lib` en fin de fichier (idempotent)
- Le module de controle est **lu dans les sources**, jamais deduit du nom de la cible : `--search-dir` (obligatoire, repetable) donne les dossiers ou chercher -- les sources du standard du client, plus celles du specifique si la cible est une entite du partenaire. Le module retenu est le fichier `<ff>tmchk<cible>.dhsp` qui definit `Find_<cible>` en public : `gttmchk<cible>.dhop` le plus souvent, mais `cctmchk<cible>.dhop` (comptabilite), `pvtmchkpar.dhop` (caisse), `rctmchk<cible>.dhop`... La cible est mise en majuscules avant la recherche. Un meme nom dans deux dossiers : seule la copie du premier est lue (donner les dossiers dans l'ordre de l'implicite). L'appel ne passe `context=true` que si la signature de `Find_<cible>` porte ce parametre
- Ce que le module ne porte pas se signale (`avertissements`) sans appel inexistant : pas de `Get_<cible>_Lib`, libelle a blanc ; pas de `Find_<cible>`, `Check_` rend 0 ; une recherche a plusieurs parametres obligatoires, appel a une valeur, a completer. Aucun module ne porte la cible (C6/C7/C9 au pack X.13 p223a, ou une faute de frappe) : aucun Module ni appel (`Check_` rend 0, libelle a blanc), un avertissement qui nomme la cible et les dossiers lus -- verifier la cible

### Couche 2 + 3 -- Masque (.dhsf)

Via `manipulating-dhsf-screens/scripts/dhsf_add_fk.py` (FK-02) :
- Enrichit le bloc `[champ]` dont `donnee=...,<champ>,...`
- Injecte `[param_saisie] table_associee=oui`, `[touches] f8=<zoom>`, `[traitements] diva_apres`, `[boutons] "zoom"`
- Ajoute la procedure callback `Champ_<CHAMP>_<id>_Ap` dans `[diva]` (compteur sequentiel global)

> **Variante legere (pattern B)** -- si l'on veut seulement **valider** qu'un code
> saisi existe (sans zoom de saisie ni FK dans l'objet metier), utiliser le pattern
> « controle d'existence en surcharge de masque » : `Module 'GTTMCHKT0xx.dhop'` +
> `Find_T0xx(champ)` en `diva_apres` (auto-erreur, pas de check du retour). Documente
> dans [reference/fk-pattern.md](reference/fk-pattern.md) (section *Pattern B*).
> L'edition du masque passe par `manipulating-dhsf-screens`.

## Utilisation

### Reproduire le cas type

```
# Couche 1 : Module Check
py binding-zoom-to-field/scripts/dhsp_add_fk.py \
    --path "gttmchkracechien.dhsp" \
    --src-table RACECHIEN \
    --fk RacPays:T013:9053 \
    --search-dir "<sources du standard>"

# Couche 2 + 3 : Masque
py manipulating-dhsf-screens/scripts/dhsf_add_fk.py \
    --path "gtezracechien_sql.dhsf" --rsql RaceChienSQL \
    --src-table RACECHIEN \
    --fk RacPays:T013:9053
```

### FK multiples sur une meme entite

```
py binding-zoom-to-field/scripts/dhsp_add_fk.py \
    --path "gttmchkxyz.dhsp" \
    --src-table XYZ \
    --fk RacPays:T013:9053 \
    --fk RacDev:T007:9047 \
    --fk RacDepo:T017:9057 \
    --search-dir "<sources du standard>"

py manipulating-dhsf-screens/scripts/dhsf_add_fk.py \
    --path "gtezxyz_sql.dhsf" --rsql XyzSQL \
    --src-table XYZ \
    --fk RacPays:T013:9053 --fk RacDev:T007:9047 --fk RacDepo:T017:9057
```

`<sources du standard>` : un `--search-dir` par ligne de `{CHEMIN_ERP_STANDARD}`, et un par ligne de `{CHEMIN_SPECIFIQUE}` si une cible est une entite du partenaire (contrat de session du skill `understanding-integrator-workspace`). Les dossiers sont lus a plat, comme un pack livre. Sans `--search-dir`, le script refuse (code 2) : un module ecrit sans etre lu peut ne pas exister (`Erreur fatale 8` a la compilation).

## Workflow recommande

1. **Verifier l'entite existe** : le `.dhsp` et le `.dhsf` sont presents sur disque
2. **Backup** (manuel ou via copie de travail) avant modification in-place
3. **Appeler `dhsp_add_fk.py`** sur le Module Check
4. **Appeler `dhsf_add_fk.py`** sur le masque
5. **Verifier coherence** :
   - Lint : `linting-diva-code/scripts/lint_diva.py` -- doit retourner 0 warning Z15, et aucune entree Z15 dans `non_verifie` (la source d'un module declare ou un fichier inclus introuvable : passer `--search-dir` vers les sources du standard ; une entree qui ne cite que des modules livres sans source, `A5PM000` par exemple, ne se leve pas ainsi : verifier a la main qu'un module declare definit la fonction. Un module declare au nom de la cible dont la source est lue doit definir `Find_<cible>` en public, sinon Z15 leve un constat ; sans source lue, il est cru sur son nom)
   - Compilation : `compiling-diva-projects` -- doit etre 0 erreur
6. **Tester dans l'ERP** : via `testing-erp` (client web ou natif), verifier que le zoom
   s'ouvre bien depuis le champ avec F8

## Limitations V1

- **Cardinalite 1:1 uniquement**. Composee (N champs -> 1 cible), filtre borne (d/f),
  polymorphique (discriminant dynamique) : non supportees.
- **Pas de validation d'existence du champ dans le dictionnaire**. Si le champ
  n'existe pas dans `.dhsd`, la compilation echouera (erreur de symbole
  explicite, facile a diagnostiquer).
- **Idempotence basique**. Re-executer le script ne duplique pas les imports
  Module ni les procedures Check_*_Field_* (detection par nom). Mais le
  masque `.dhsf` : seules les procedures `[diva]` sont idempotentes (compteur
  sequentiel global), les enrichissements `[champ]` sont append-only et
  peuvent dupliquer des attributs si appeles plusieurs fois sur un meme champ
  (warnings visibles mais verification manuelle recommandee).

## Tests

### Scenario minimal (cas type)

Prerequis : une copie de `gttmchkracechien.dhsp` + `gtezracechien_sql.dhsf` dans
un repertoire de test.

Attendu apres appel :
- `.dhsp` : `Module "gttmchkt013.dhop"` present (le module qui definit `Find_T013` dans les sources lues), `Check_RACECHIEN_Field_RacPays` et `_Lib` en fin de fichier
- `.dhsf` : `[champ] donnee=...,RacPays,...` enrichi avec `f8=9053`, procedure `Champ_RacPays_<id>_Ap` dans `[diva]`
- Lint : 0 erreur, 0 warning `Z15` et aucune entree `Z15` dans `non_verifie` (regle de `linting-diva-code`)
- Compilation : 0 erreur

## References

- [reference/fk-pattern.md](reference/fk-pattern.md) : pattern A (3 couches FK structurelle) + pattern B (controle d'existence en surcharge de masque) + cardinalites + mapping cible/module + renvoi a la taxonomie des suffixes (skill `managing-diva-dictionaries`)
- [generating-objet-metier](../generating-objet-metier/SKILL.md) : version creation (FK-01)
- [manipulating-dhsf-screens](../manipulating-dhsf-screens/SKILL.md) : script `dhsf_add_fk.py` partage (FK-02)
- [linting-diva-code](../linting-diva-code/SKILL.md) : regles Z14/Z15 (FK-05) pour verifier l'absence d'orphelins
