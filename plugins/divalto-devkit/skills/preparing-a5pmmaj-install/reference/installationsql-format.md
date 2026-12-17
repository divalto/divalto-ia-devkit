# Format de `installationSql.txt` et calcul du cheminement

Fichier a la racine du repertoire d'installation (`install\erpdivalto\installationSql.txt`),
lu par `A5PMMAJ_SQL.dhop`. Encodage cp1252, une balise par champ, en debut de ligne.

## Contenu

- [Trois blocs](#trois-blocs)
- [Regles de cheminement](#regles-de-cheminement)
- [Nom des dossiers de version](#nom-des-dossiers-de-version)
- [Exemple reel](#exemple-reel)

## Trois blocs

| Bloc | Ligne type | Sens |
|------|-----------|------|
| Version UX / pack | `<VERSIONUX>X.5<PACK>215d` | pack de reference de chaque version ; a partir de x.11 s'ajoutent `<COMPSQLMANDATORY>130<COMPSQLADVICE>160` (niveau de compatibilite SQL Server) |
| Chemins de migration | `<DE>X.5<VERS>X.6` | une transition ; chaque version porte aussi une ligne identite `<DE>X.5<VERS>X.5` a ignorer |
| Scripts par version | `<ORDRE>1<VERSION>X.6<SCRIPT>gtp9gtfart_x5_x6.sql<COMMENTAIRE>COMMERCE&LOGISTIQUE` | scripts SQL joues par A5PMMAJ apres la synchro de cette version (hors perimetre de ce skill, voir `checking-sql-migration-overloads`) |

Les versions sont ecrites tantot `X.9`, tantot `x.10` : comparer sans tenir compte de la casse,
mais conserver l'ecriture d'origine dans les sorties.

## Regles de cheminement

- Partir de la version initiale et suivre les transitions `<DE>a<VERS>b` (a != b) jusqu'a la
  version finale. Une version n'a qu'une transition sortante (le script avertit si ce n'est pas le
  cas et garde la premiere).
- La version initiale ne se prepare pas : elle est incarnee par le FHSQL de la base client. Le
  cheminement renvoye commence a la premiere version intermediaire et finit a la version finale.
- Certaines versions ne sont traversees que si elles sont la version de depart : `7.5e -> W.4 ->
  X.4`, `X.1 -> X.1a -> X.2`, `7.5c -> 7.5d -> W.3 -> X.3`. Aucune ligne n'y mene depuis une autre
  branche, le suivi des transitions le reflete sans regle speciale.
- Une version finale non atteignable (pas de transition sortante avant d'y arriver) est une erreur
  d'entree : verifier les versions, pas le fichier.

## Nom des dossiers de version

`Version` + version sans point, en majuscules : `X.6` -> `VersionX6`, `x.10` -> `VersionX10`,
`7.5e` -> `Version75E`. Le script verifie l'existence de chaque dossier dans le repertoire
d'installation.

## Exemple reel

Repertoire `install_p223c_f4` (pack 223c fix 4 = x.13), depart X.5 :
`X.6 (216c) > X.7 (217c) > X.8 (218a) > X.9 (219a) > x.10 (220) > x.11 (221) > x.12 (222) > x.13 (223)`,
soit 8 dossiers `VersionX6` a `VersionX13`.

Le pack de reference d'une version dans ce fichier (X.5 = 215d) peut differer du pack reel du
client (215c) : sans incidence sur le cheminement.
