# Format de `installationSql.txt`

Fichier lu par `a5pmmaj_sql.dhop`, situe dans un dossier `erpdivalto`.
**Encodage : ANSI / CP1252, sans BOM.** Tout est a base de balises `<...>`.

## Sections

Le fichier est decoupe par des lignes `<COMMENTAIRE>...`. Deux types de sections
nous interessent.

### 1. Chemins de migration

Apres la ligne `<COMMENTAIRE>Chemins de migration`, chaque ligne decrit une arete
du graphe oriente des versions :

```
<DE>X.2b<VERS>X.3
<DE>X.3<VERS>X.4
<DE>X.9<VERS>x.10
```

- `<DE>a<VERS>b` : depuis la version `a` on peut migrer vers `b`.
- **Auto-boucles** `<DE>X.3<VERS>X.3` : a ignorer (option « rester sur place »).
- Le graphe est un **DAG avec branches** (ex. `7.5b -> X.2`), d'ou un parcours
  BFS pour trouver le chemin origine -> finale.
- Les versions melangent majuscules et minuscules : `X.1`..`X.9` puis `x.10`,
  `x.11`, `x.12`, `x.13`. Des versions de transition existent (`W.3`, `W.4`).

### 2. Scripts par version

Apres une ligne `<COMMENTAIRE>Version <v>` (le libelle peut comporter du texte
en plus, ex. `Version W.3 (transition entre 7.5d et X.3)`), chaque ligne decrit
un script :

```
<ORDRE>1<VERSION>x.10<SCRIPT>rc_28218.sql<COMMENTAIRE>REGLEMENT
```

- `<ORDRE>` : ordre d'execution dans la version (entier, peut avoir des trous).
- `<VERSION>` : version ou le script s'execute (= la destination du chemin).
- `<SCRIPT>` : nom du fichier `.sql`, present dans les **objets std de la version
  finale**.
- `<COMMENTAIRE>` : module ERP concerne (non pertinent ici).

### Comparaison des tokens de version

Le matching `<VERSION>` <-> section `Version <v>` se fait en **insensible a la
casse** sur le token exact (`x.10` == `X.10`), jamais en prefixe (`7.5` ne doit
pas matcher `7.5a`).

## `BASE DECISIONNEL`

Une ligne `<COMMENTAIRE>BASE DECISIONNEL` introduit des sections `Version <v>`
**dupliquees** destinees a la base decisionnelle (BI), distincte de la base ERP
principale migree par `a5pmmaj_sql`. Par defaut ces scripts sont **exclus**
(option `--include-decisionnel` pour les inclure).
