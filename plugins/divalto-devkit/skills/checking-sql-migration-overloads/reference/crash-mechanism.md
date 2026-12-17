# Mecanisme du plantage et valeurs par defaut

## Pourquoi un INSERT standard plante

`a5pmmaj_sql.dhop` execute les scripts SQL d'une version **apres la synchro des
dictionnaires**. Or la synchro a deja cree, dans chaque table surchargee, les
colonnes correspondant aux champs de la zone u. Ces colonnes sont `NOT NULL` et
**sans valeur par defaut** (le moteur Divalto n'utilise pas NULL).

Un script standard insere sans connaitre ces colonnes :

```sql
insert into T020 (CEBIN, DOS, ..., SSMVSTKFL) values (..., 1);
```

SQL Server doit alors inserer NULL dans les colonnes specifiques absentes
(`BpBasCod`, `Avoir`, ...) -> erreur `Cannot insert the value NULL into column`.
Le script de migration echoue.

## Formes d'INSERT

| Forme | Detection | Correction |
|-------|-----------|------------|
| `insert into T (cols) values (...)` | colonnes manquantes vs zone u | automatique : ajout colonnes + defauts |
| `insert into T (cols) select ... from ...` | idem | automatique : colonnes a la liste ET defauts a la fin du SELECT (revue manuelle si `union`, `*` ou nombre d'expressions different) |
| `insert into T values (...)` (sans cols) | valeurs positionnelles -> nombre de colonnes faux | manuelle |

La detection repere les colonnes specifiques **absentes de la liste de colonnes**
de l'INSERT. La correction automatique ne s'applique qu'aux `insert ... values`
avec liste de colonnes (deterministe et sur).

## Valeur par defaut par type

Derivee du `Nature=` du champ (via `nature_to_size.py`) :

| Type | Exemple Nature | Defaut | Confiance |
|------|----------------|--------|-----------|
| Alphanumerique | `20`, `50` | `''` | sure |
| Numerique | `10,2` | `0` | sure |
| Numerique signe | `13,D0`, `12,D2` | `0` | sure |
| Date | `D8` | `0` | sure |
| Heure | `H6` | `0` | sure |
| Date+Heure | `DH` | `''` | **a verifier** (char(14) ou datetime ?) |
| Indecodable (pas de `[CHAMP]`) | -- | `''` | **a verifier** |

Les defauts incertains sont marques `⚠` dans le rapport et listes dans
`defauts_incertains` du recap de correction : les faire relire avant application.

## Hypothese assumee (mode hors-ligne)

On considere que **toute colonne specifique absente de l'INSERT fait planter**
(colonne `NOT NULL` sans defaut). Aucune connexion SQL Server n'est faite. Si une
colonne specifique etait en realite nullable ou dotee d'un defaut, ce serait un
faux positif benin (la correction ajoute une valeur valide de toute facon).
