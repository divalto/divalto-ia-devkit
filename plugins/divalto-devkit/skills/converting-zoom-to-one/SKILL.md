---
name: converting-zoom-to-one
description: >-
  Adapte les masques de zoom Divalto (.dhsf) a l'affichage ONE lors d'une montee de version
  (migration vers X.12 / X.13). L'adaptation consiste a poser des DIRECTIVES dans l'attribut `noms`
  des objets : marqueurs `PRINCIPALE_DIV_ONE` / `Header` et cadres invisibles (`epaisseur=0`)
  `SFKPOSITIONLEFT/RIGHT`, `SFKALIGN`, `SFKMATRICE` qui pilotent la mise en page. Audite un masque
  (adapte ou non), calcule un plan de placement, applique les directives en CP1252 + CRLF.
  A utiliser quand un collaborateur veut "rendre un zoom compatible ONE", "adapter l'affichage ONE
  d'un zoom", ou traite la partie "specificites ONE" d'une migration de sources. IMPORTANT :
  l'adaptation ONE n'est PAS d'envelopper les champs dans des `[groupbox]`. Ne couvre pas la creation
  d'un zoom (voir creating-diva-entity) ni la fusion des surcharges (voir migrating-erp-downgrade).
---

# Adapter un masque de zoom a ONE

## Ce qu'est (et n'est pas) l'adaptation ONE

ONE est le moteur d'affichage web/responsive de Divalto. Il agence les objets automatiquement sur
**deux colonnes** (principale a gauche, secondaire a droite). Adapter un zoom = **poser des directives
d'affichage** qui disent au moteur quoi mettre en avant et comment repartir les objets.

> **Un zoom sans directive s'affiche quand meme en ONE**, avec l'agencement automatique. Dans le
> standard X.13, **83 % des zooms n'en portent aucune** (943 sur 1133). Poser des directives est un
> **reglage**, pas une obligation de migration : ouvrir d'abord le zoom en ONE, puis ne regler que ce
> qui ne convient pas.

Ces directives vivent **dans l'attribut `noms`** des objets, une **liste de jetons separes par `;`**
(ex. `noms="numbfa;PRINCIPALE_DIV_ONE"`), matching insensible a la casse. Deux familles :

1. **Marqueurs sur objets existants**
   - `PRINCIPALE_DIV_ONE` : sur la **colonne principale de la LISTE** (`champ_tableau`, ou
     `multi_choix_tableau`). **Jamais sur un champ de fiche** (0 sur 98 dans le standard X.13). En
     general 1 par masque (2 dans 6 masques).
   - `Header` : sur le(s) **`champ`** identifiant(s) de la fiche, pour les remonter dans l'en-tete
     (17 sur `champ`, 1 seul sur un `champ_tableau`).
2. **Cadres invisibles** (`[cadre]` avec `epaisseur=0`) qui enveloppent un bloc d'objets :
   - `SFKPOSITIONLEFT` / `SFKPOSITIONRIGHT` : colonne principale / secondaire, pour forcer un bloc du
     bon cote quand l'agencement automatique le place mal. Le standard le fait surtout sur « Informations
     generales » (36 groupes) ; les groupes **Creation** / **Derniere modification** ne sont enveloppes
     que sur 17 pages sur 993 (1,7 %).
   - `SFKALIGN` : garde sur **une meme ligne** l'intitule et ses champs -- le plus souvent un couple
     code + libelle, mais le standard aligne **toute ligne de 2 champs ou plus**, quel que soit le nom
     des champs (3 ou 4 objets, jusqu'a 13 dans le standard). Pas une ligne a un seul champ (9 %).
     Un cadre `SFKALIGN` ne doit pas englober d'autres objets que ceux de sa ligne, et **ne traverse
     jamais deux groupes** (779 cadres du standard sur 780) : deux groupes cote a cote = deux lignes.
   - `SFKMATRICE` : presentation en tableau (zone deja en grille).

> **Ne JAMAIS adapter un zoom en ajoutant des `[groupbox]` autour des champs** : c'est une erreur de
> modele. Detail, structures exactes et mesures : `reference/one-rules.md` -- **a lire avant toute
> edition**.

**Erreurs frequentes** (le plan et l'outil d'application les evitent) : `PRINCIPALE_DIV_ONE` sur un
champ de fiche (l'outil le refuse), un cadre `SFKALIGN` qui relie deux blocs cote a cote (le plan
ne le propose pas), edition d'une **surcharge** ou d'un snapshot `_base.dhsf` (voir plus bas).

## Workflow

Les commandes ci-dessous sont lancees depuis le projet ; les scripts sont dans
`converting-zoom-to-one/scripts/`, relatif au repertoire des skills.

### 1. Identifier les masques de zoom

Masques `*.dhsf` avec `type_masque=2` dans l'entete `[masque]` (`plan_one.py` et `audit_one.py` le
verifient et le disent). Pour une migration, ne regarder que les **zooms specifiques** du projet : un
zoom **surcharge** (suffixe `u`, avec son `_base.dhsf`) suit la fusion de la surcharge ; un `_base.dhsf`
est un **snapshot** de reference, qui ne se modifie jamais. Les zooms standard de la version cible
n'ont en general aucune directive (83 %) : ils n'ont rien a adapter.

### 2. Auditer

```
py converting-zoom-to-one/scripts/audit_one.py <masque.dhsf> [--json]
```

Liste les directives presentes page par page : **AUCUNE DIRECTIVE ONE** (ce n'est pas une erreur :
agencement automatique) ou inventaire. Un masque specifique herite d'une version anterieure ressort
en general sans directive. Pour une surcharge, liste aussi les « objets ajoutes » (voir plus bas).

### 3. Calculer le plan, puis appliquer

```
py converting-zoom-to-one/scripts/plan_one.py <masque.dhsf>
```

`plan_one.py` **propose** : la colonne principale de liste (`PRINCIPALE_DIV_ONE`, a valider : le
standard marque la 1re colonne dans 59 % des cas), les zones en tableau (`SFKMATRICE`, voir
ci-dessous) et les lignes de 2 champs ou plus (`SFKALIGN`). Il
**suggere en commentaire**, sans commande a lancer : les blocs Creation / Derniere modification
(`SFKPOSITION`, 1,7 % des pages du standard) et un `Header`. Il **ecarte** les lignes dont le cadre
chevaucherait d'autres objets (blocs cote a cote) ou qui portent plus de 4 objets, et le dit. Les
commandes proposees sont pretes a lancer (chemin reel du script, rien a remplacer). Le plan est
**volontairement prudent** : il s'en tient a 4 objets par ligne et ne propose une `SFKMATRICE` que
sur une grille nette. Le placement fin reste un choix humain --
s'inspirer du **zoom standard equivalent** de la version cible quand il existe.

```
# Cadre invisible SFK enveloppant des objets (par leurs id) :
py .../apply_one_directive.py --mask <m.dhsf> --page N --cadre SFKALIGN --ids 333,334,335 [--dry-run]

# Marqueur ajoute au `noms` d'un objet existant :
py .../apply_one_directive.py --mask <m.dhsf> --marker Header --target-id 424 [--dry-run]
```

Lancer d'abord en `--dry-run`. L'outil applique ses garde-fous :
- `PRINCIPALE_DIV_ONE` refuse sur autre chose qu'une colonne de liste, `Header` sur autre chose qu'un
  `champ` (`--force` pour passer outre) ;
- un cadre **deja present** (meme mot-cle, qui englobe deja les objets) n'est pas repose : rejouer
  un plan est sans danger ;
- `tableau_diva` n'est pas pose (une seule occurrence dans le standard, dans un autre bloc : copier
  l'exemple a la main) ;
- le nouvel identifiant est toujours libre (au-dela de tous les `id=` et de `dernier_id`, qui suit) ;
  un `--id` explicite deja pris est refuse, et un id present deux fois dans le masque (masque
  d'origine incoherent) fait refuser le marqueur ;
- le cadre suit les fins de ligne du fichier ; un fichier absent ou abime donne un message, pas une trace.

### 4. Verifier

Re-auditer (les directives doivent apparaitre), puis **compiler** le masque via son projet (skill
`compiling-diva-projects`), enfin ouvrir le zoom en ONE pour controler le rendu reel.

## Cas particulier : masque de surcharge (`*u.dhsf`)

Un masque de **surcharge** (suffixe `u`, ex. `gtez060_sqlu.dhsf`) herite du masque standard de base. A la
montee de version, la **fusion de la surcharge** avec la base cible (action `creerprojetsurcharge` de
`xwin7`, voir `migrating-erp-downgrade`) doit ramener les directives ONE du standard : ne pas les
reposer a la main. **A confirmer par l'audit apres la fusion** (ce skill ne l'a pas verifie). En
revanche, les **champs ajoutes specifiquement** par la surcharge ne sont couverts par aucun cadre du
standard : il faut les placer dans un cadre ONE ou les integrer a une zone SFK existante.

`audit_one.py` les detecte en comparant la surcharge a son snapshot de base (`<stem>_base.dhsf`,
voisin) : champs, textes, groupes et colonnes de tableau presents dans la surcharge, absents de la
base. Une **colonne de tableau** vit dans son tableau : elle est listee mais ne peut pas etre
enveloppee par un cadre de page. `plan_one.py` s'arrete sur une surcharge et renvoie vers cette liste ;
sans `_base.dhsf` voisin, un nom en `u` est signale (« surcharge probable ») mais le plan continue.

## REGLE DURE -- encodage

Les `.dhsf` sont en **CP1252 + CRLF**, PAS en UTF-8. N'edite **JAMAIS** un `.dhsf` avec l'outil generique
Edit/Write : il reecrit en UTF-8 et remplace les accents par U+FFFD, **perte definitive**. Edite
uniquement via `apply_one_directive.py` (ou le skill `manipulating-dhsf-screens`). Apres edition, le
nombre d'octets `0xE9` doit etre inchange et il ne doit y avoir aucun `0xC3`. Un hook `protect_encoding`
peut bloquer Edit/Write sur `.dhsf` : ne pas le contourner.

## Garde-fous

- **Le placement reste un choix humain.** L'audit dit *si* le masque est adapte ; il ne devine pas la
  bonne mise en page. Proposer, faire valider, puis appliquer.
- **S'inspirer du standard cible** : le meilleur modele est le zoom standard equivalent.
- **L'outil modifie le masque en place** (il n'ecrase que la cible) : travailler sur un masque versionne
  ou en faire une copie avant.
- **Toujours auditer avant / apres + compiler** pour prouver le travail sans regression.

## Fiabilite

Regles et chiffres de `reference/one-rules.md` : mesures sur les masques du pack standard X.13 (2443
`.dhsf`), recoupees sur les packs X.7, X.9, X.11 et X.12. Tests : `tests/test_zoom_one.py` (20 cas, sur
faux masques temporaires) --
`py converting-zoom-to-one/tests/test_zoom_one.py`.
