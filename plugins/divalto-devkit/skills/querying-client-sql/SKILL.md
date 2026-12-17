---
name: querying-client-sql
description: >-
  A utiliser des que Claude doit ecrire, debugger ou faire executer une requete SQL sur la
  base d'un CLIENT Divalto (interroger une table, comprendre un resultat vide, verifier un
  schema), y ecrire des donnees (jeu de test, correction -- INSERT, UPDATE, DELETE), ou relire
  le livre de bord (table M8 -- relis le livre de bord, les traces de mon test, ce que mon
  Log_Ano a ecrit) | Donne les conventions SQL cote client -- MAJUSCULES (= nom du
  dictionnaire, pas le NomOdbc ; le champ User a pour colonne USERX), collation binaire,
  schema dbo, decouverte via INFORMATION_SCHEMA -- le gabarit d'ecriture (QUOTED_IDENTIFIER,
  dont l'oubli fait echouer un UPDATE lance par sqlcmd avec le message 1934 ; base confirmee ;
  annulation d'abord ; retour arriere pour INSERT et UPDATE), le script lire_livre_de_bord
  (lecture seule, tous niveaux, filtre par prefixe et date) et le helper check_table_scope
  (T000/TABTYP, table commune au dossier 999 ou propre a un dossier). La connexion se resout
  par understanding-integrator-workspace.
---

# querying-client-sql -- interroger la base SQL d'un client Divalto

Ecrire, debugger ou faire executer une requete SQL contre la base de donnees d'un client Divalto **sans se tromper de nom, de casse ou de portee**.

## Quand l'utiliser

- Ecrire une requete SQL sur une table du client (lecture, controle, diagnostic).
- **Ecrire des donnees** dans la base du client (jeu de test, correction ponctuelle) -> [reference/sql-client-ecriture.md](reference/sql-client-ecriture.md).
- **Relire le livre de bord** (table `M8` : les traces d'un test, ce qu'un `<XX>_Log_Ano` a ecrit) -> [reference/livre-de-bord.md](reference/livre-de-bord.md) et le script `lire_livre_de_bord` (section « Relire le livre de bord »).
- Comprendre un resultat **vide** ou un « Nom d'objet non valide » -- souvent un piege de **casse** ou de **portee**, pas une vraie absence.
- Verifier le **schema reel** d'une table (colonnes, types, casse).

**Ne pas utiliser** pour :
- **Resoudre la connexion** (quelle base, quel serveur, quelles credentials, joignabilite) -> c'est `understanding-integrator-workspace` (`sql-resolution.md`, R-7 a R-12). Ce skill suppose la connexion **deja resolue**.
- Interroger le **graphe diva-mcp** (structure du standard) -> `querying-diva-graph`.
- Ecrire du RecordSql / SQL *genere* dans le code DIVA -> `generating-recordsql` / `linting-diva-code`.

## Prerequis : connexion resolue

La resolution de la connexion (serveur, base, authentification, joignabilite) est **hors perimetre** : voir `understanding-integrator-workspace`, dont l'audit publie le **contrat de session** (`contrat.connexions`). Pour une requete ou un RecordSql, prendre `connexions.ado_net` : son `serveur_instance` est l'argument de `-S` / `--server` -- **jamais** l'hote de la ligne `//<hote>/<base>` de l'implicite, qui ne porte pas l'instance (#1007). En reprendre les parametres **et la posture de delegation R-12** : on ne lance pas `sqlcmd` a l'aveugle contre une base client -- privilegier une verification indirecte, fournir la requete au collaborateur, ou n'executer qu'avec son **accord explicite** (lecture seule). Une **ecriture** suit sa propre regle : section « Ecrire sur la base client ».

## Les 4 conventions d'or (base client Divalto)

1. **MAJUSCULES.** Les noms de tables et de colonnes s'ecrivent en **MAJUSCULES** -- c'est le **nom du DICTIONNAIRE**, pas forcement le `NomOdbc` local ni le libelle affiche. Ex. une entite « Article » se requete `ARTICLE`, pas `Article`. **Regle transverse** (rappelee dans la note globale du README partenaire). **Exception mesuree** : le champ `User` a pour colonne `USERX`, pas `USER` -- `USER` est une fonction SQL Server (l'utilisateur de la session) : `WHERE USER = ...` ne leve aucune erreur et ne lit pas la colonne. Verifier par `INFORMATION_SCHEMA.COLUMNS` ([sql-client-conventions.md](reference/sql-client-conventions.md), section 1).
2. **Collation sensible.** La base est generalement en collation **binaire** (ex. `Latin1_General_BIN`) -> **sensible a la casse ET aux accents**. `FROM article` ou `LIKE '%Mvt%'` echouent la ou `ARTICLE` / `LIKE '%MVT%'` passent. Ne jamais compter sur une comparaison insensible.
3. **Table = nom du dictionnaire, != NomOdbc.** Le nom SQL physique est celui du dictionnaire (MAJUSCULES), qui **differe** du `NomOdbc` local que le poste peut afficher. En cas de doute -> decouverte (ci-dessous), jamais deviner.
4. **Schema `dbo`.** Le metier Divalto vit sous le schema **`dbo`**.

> **La regle MAJUSCULES n'est pas absolue.** Quelques objets techniques/systeme ou vues peuvent deroger. Elle vaut pour le metier sous `dbo` -> **en cas de doute, decouvrir** plutot qu'affirmer.

## Recette de decouverte (avant d'ecrire la requete finale)

Retrouver le **nom et la casse reels** via `INFORMATION_SCHEMA` avant de figer la requete metier :

```sql
-- Nom/casse reels d'une table (recherche large)
SELECT TABLE_SCHEMA, TABLE_NAME
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME LIKE '%ART%';

-- Colonnes reelles d'une table
SELECT COLUMN_NAME, DATA_TYPE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = 'ARTICLE'
ORDER BY ORDINAL_POSITION;
```

Detail (collation, `dbo`, pieges de casse, exceptions) : [reference/sql-client-conventions.md](reference/sql-client-conventions.md).

## Helper : portee d'une table de parametrage (`check_table_scope`)

Une table de parametrage `Tnnn` du standard peut etre **commune a tous les dossiers** ou **propre a un dossier** -- l'info est portee par `T000` / `TABTYP` (mecanisme detaille dans `understanding-integrator-workspace/sql-resolution.md`). **Avant de conclure qu'une table `T*` est "vide" pour un dossier**, verifier sa portee :

```
py querying-client-sql/scripts/check_table_scope.py --table T021 [--tabtyp 2] [--dossier 998] \
    [--server <srv> --database <db> -E --execute]
```

- **Sans `--execute`** : le script **construit la requete** `SELECT TABTYP_0021 FROM T000` a faire executer (delegation -- regle `R-12` du skill `understanding-integrator-workspace`) ; si `--tabtyp` est fourni, il l'**interprete** directement.
- **Avec `--execute`** (+ `--server --database -E`) : il lit `T000` en **lecture seule**, en **auth Windows uniquement**, et interprete. Une base en **auth SQL** passe par le mode delegation -- aucun mot de passe en clair sur la ligne de commande.

Sortie JSON : `{table, colonne, tabtyp, scope, dossier_a_requeter, requete}`. `TABTYP=2` -> **commune** (dossier `999`) ; `=1` -> **par-dossier**.

## Relire le livre de bord (`lire_livre_de_bord`)

Le livre de bord est la table SQL `M8` de la base : c'est la que `<XX>_Log_Ano` ecrit. Detail (du nom `A5FLOG` du code a la table, colonnes, niveaux, pieges `sqlcmd`, purge) : [reference/livre-de-bord.md](reference/livre-de-bord.md).

```
py querying-client-sql/scripts/lire_livre_de_bord.py --server <srv> --database <db> -E \
    [--prefixe ZZTEST] [--depuis "2026-11-03 09:00"] [--applic DAV] [--limite 50] [--json]
```

- **Lecture seule**, authentification Windows seule, `--server --database -E` obligatoires ; lance par Claude seulement avec l'accord explicite du collaborateur (delegation -- regle `R-12` du skill `understanding-integrator-workspace`).
- **Tous les niveaux** : aucun filtre sur `NIVALERTE` (une trace `G3_Log_Ano(9999, ...)` arrive au niveau 2, avertissement) ; le script compte les lignes par niveau, du plus critique au moins critique : 3 erreur, 2 avertissement, 1 information (puis 4 question si la valeur apparait).
- Ordre du standard `LOGDH DESC, M8_ID DESC` ; textes decodes depuis l'hexadecimal (la sortie console de `sqlcmd` change d'encodage d'un lancement a l'autre). Code 2 si `M8` est absente : ce n'est pas la base d'un dossier ERP.

## Ecrire sur la base client (jeu de test, correction)

Toute ecriture (`INSERT`, `UPDATE`, `DELETE`), sur toute base, de test ou de production, suit [reference/sql-client-ecriture.md](reference/sql-client-ecriture.md) :

- **La base est choisie et confirmee par le collaborateur** avant tout lancement ; le script refuse toute autre cible (serveur et base, recopies de `SELECT @@SERVERNAME, DB_NAME()`).
- **Annulation d'abord** : premier lancement en `MODE_ECRITURE=ANNULER` (le controle s'affiche, rien ne reste), validation en `MODE_ECRITURE=VALIDER` apres son accord. Le retour arriere est fourni : avec le script pour un `INSERT`, apres la premiere validation pour un `UPDATE`.
- **Le collaborateur lance**, sauf s'il autorise expressement Claude a le faire : l'autorisation vaut pour un seul script, sur la base confirmee.
- **Piege** : `sqlcmd` ouvre la session en `QUOTED_IDENTIFIER OFF`. Toute ecriture sur une table a index filtre (`ENT`, `T2`, `ART`...) echoue alors (message 1934), alors que les `SELECT` passent. Le gabarit pose `SET QUOTED_IDENTIFIER ON`, et la commande porte `-I -b`.

## Hygiene

- **Lecture seule par defaut.** Une ecriture n'a lieu qu'a la demande du collaborateur, et suit [reference/sql-client-ecriture.md](reference/sql-client-ecriture.md).
- **Delegation** (regle `R-12` du skill `understanding-integrator-workspace`). Ne pas attaquer une base client a l'aveugle.
- **Credentials jamais en clair** dans un skill, un log ou une trace (voir la regle `R-11` du skill `understanding-integrator-workspace`).

## Voir aussi

- `understanding-integrator-workspace` -- resolution de connexion (R-7 a R-12) et mecanisme `T000` / `TABTYP` (`sql-resolution.md`).
- `querying-diva-graph` -- interroger la structure du **standard** (graphe diva-mcp), pas la base client.
- `syncing-diva-sql` -- synchronisation du schema SQL depuis le dictionnaire (offline).
