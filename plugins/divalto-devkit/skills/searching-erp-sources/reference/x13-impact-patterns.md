# x13-impact-patterns.md

## Contenu

- Limitation de l'analyse statique DIVA
- Patterns d'appel
- Patterns de dependance structurelle
- Ordre de priorite dans le rapport
- Ajouter un pattern

---


Regex de reference pour detecter l'impact (callers, dependances) dans les sources DIVA (motifs releves sur le standard X.13).

## Limitation de l'analyse statique DIVA

DIVA est resolu a la compilation, pas dynamiquement. L'analyse statique textuelle capture la majorite des appels mais manque :
- Les appels dynamiques via `Execute "X"` dont `X` est une variable
- Les tunnels Harmony inter-modules (`Ping`/`Pong`)
- Les hooks resolus par nom par le framework

Pour le MVP, on se contente des patterns textuels. Les cas avances sont inscrits.

## Patterns d'appel

### Appel procedure directe

```regex
\bCall\s+<nom>\b
```

Exemples matches :
- `Call Construire_ConditionSelection`
- `Call Check_FamRgltRtl_Field_Libelle`
- `	Call	Update_Famille_Rglt(RtlFamRglt)`

### Execution dynamique

```regex
\bExecute\s+["']<nom>["']
```

Exemples :
- `Execute "Open_File"`
- `Execute 'Close_Zoom'`

Pour le MVP, on ne resout pas les `Execute variable` (variable Execute X_name).

### Appel methode sur instance

```regex
\b<instance>\.<nom>\b
```

Exemples (plus risque de faux positifs) :
- `FamRgltRtl.Orderby.Par_Code()`
- `MZ.Dos.Init()`

Le script `verify_x13.py` cherche les appelants sous trois formes, et dit laquelle dans la cle
`forme` de chaque appelant :

| Ce qui est cherche | `forme` |
|--------------------|---------|
| `Call` / `Execute` suivi du nom, ou le nom suivi de `(` | `appel` |
| le nom en tete d'instruction, non suivi de `=`, `:=`, `(`, `.` (procedure appelee sans parentheses : `Nom a, b`) | `appel sans parentheses` |
| le nom entre guillemets (`GetAdressFunction(" ", "Nom", adr)`, `GetAdressProcedure`, `Xmt_Call`...) | `appel par le nom` |

La ligne de declaration de la fonction n'est pas rendue, ni un appel ecrit apres un `;`. Un
**appel par le nom** est un site a lire, pas la preuve que la fonction s'execute a cet endroit :
le nom peut etre passe a une fonction qui l'appellera plus tard (fonction de comparaison d'une
liste, `ListMode`). Les faux positifs restent acceptables (le rapport final cite le `fichier:ligne`
et le developpeur juge la pertinence).
Le texte d'un appelant est rendu tronque a 200 caracteres : un appel ecrit au-dela n'y est plus
lisible, et sa `forme` vaut alors `non lue (ligne tronquee)` -- relire la ligne dans le fichier.

## Patterns de dependance structurelle

### Declaration de module

```regex
^\s*Module\s+['"]<nom>\.(dhop|dhoq)['"]
```

Exemple : `Module 'rttmchkrtlfamrglt.dhop'`. Indique une dependance directe.

### Include de fichier

```regex
^\s*Include\s+['"]<nom>\.dh\w+['"]
```

Exemple : `Include 'GTTCZ00.dhsp'`.

### Version de fichier ISAM

```regex
^\s*HFileVersion\s+\S+\s+<table>\b
```

Exemple : `HFileVersion RTLFDD.dhsd RTFTAB`. Indique que le program accede a la table `RTFTAB` via le dictionnaire `RTLFDD`.

### Surcharge declaree

```regex
^\s*OverWrittenBy\s+['"]<nom>\.(dhop|dhoq)['"]
```

Exemple : `OverWrittenBy 'RTUZFAMRGLT_SQL.dhop'`. Indique que ce fichier peut etre surcharge.

## Ordre de priorite dans le rapport

Pour la section « Etude d'impact » du rapport pre-action :

1. **Appelants directs** (`Call`, `Execute`) -- cascade probable
2. **Dependances structurelles** (`Module`, `HFileVersion`) -- cascade certaine en cas de modification d'interface
3. **Surcharges declarees** (`OverWrittenBy`) -- point d'attention major

Le script `verify_x13.py` remonte les appels dans `impact.callers` ; `Module`, `HFileVersion` et `OverWrittenBy` ne sont pas cherches par le script. Le LLM orchestrateur (phase 4) les regroupe selon ces categories dans le rapport final.

## Ajouter un pattern

Procedure :
1. Ajouter la regex dans `verify_x13.py` (fonction `verify`)
2. Documenter ici avec exemple
3. Ajouter un scenario dans `evals.json`
