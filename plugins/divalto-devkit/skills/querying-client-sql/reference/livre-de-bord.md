# Relire le livre de bord -- table `M8`

Le livre de bord est la table SQL `M8` de la base, comme les autres tables de la base : il se lit
par un `SELECT`, ou par le script `scripts/lire_livre_de_bord.py` de ce skill. C'est la que le code
ecrit ses traces par `<XX>_Log_Ano` -- ou poser une trace, et comment l'ecrire pour la retrouver :
skill `coding-diva-advanced`, page `reference/log-anomalies.md`.

Comme toute lecture sur la base d'un client : la connexion est resolue par
`understanding-integrator-workspace`, et Claude ne lance `sqlcmd` qu'avec l'accord explicite du
collaborateur (regle `R-12` du skill `understanding-integrator-workspace`).

## 1. Du nom que porte le code a la table

Le code nomme le livre de bord par sa base : `Public HFile A5DD.dhsd A5FLOG A5FLOG` (« Fichier livre
de bord », standard X.13, `ggqc000.dhsp`). Le dictionnaire `a5dd.dhsd` relie ce nom a la table, en
deux lectures :

1. la section `[BASE]` dont la ligne `Nom=` porte ce nom : `Nom=A5flog,Livre de bord,1` ;
2. la section `[TABLES]` de cette base, qui ne porte qu'une table : `Nom=M8,0`.

La table est `M8` (`Nom=M8,livre de bord,1` dans le meme dictionnaire), et c'est son nom SQL :
`dbo.M8`. Le RecordSql du standard qui la lit est `LivreDeBord` (`a5rslog.dhsq`).

## 2. Les colonnes

Mesure par `INFORMATION_SCHEMA.COLUMNS` sur la base du standard X.13 et sur la base d'un projet X.13 :
memes colonnes, memes types. Le libelle est celui du champ dans `a5dd.dhsd`.

| Colonne | Type | Libelle du champ |
|---|---|---|
| `M8_ID` | `int`, identite | -- |
| `APPLIC` | `char(8)` | Code application |
| `NIVALERTE` | `numeric` | Niveau d'alerte |
| `LOGDH` | `datetime2` | Log Date et Heure |
| `USERX` | `char(20)` | Utilisateur (champ `User` : section 5) |
| `TACHE` | `char(3)` | Numéro de tâche |
| `PRG` | `char(32)` | Programme |
| `DOS` | `char(8)` | Dossier |
| `ERRNUM` | `numeric` | Numéro d'erreur |
| `LOGTXT` | `char(200)` | Texte du log |
| `NOTE` | `numeric` | Numéro de la note |
| `CENOTE` | `numeric` | Indicateur de note |
| `DOSCPT` | `char(8)` | Dossier comptable |

La base du standard porte en plus `M8_ROWVERSION` (`timestamp`), que la base du projet n'a pas.
`LOGDH` est la seule colonne qui admet `NULL`. Index, dans les deux bases : `INDEX_A`
(`APPLIC, LOGDH, M8_ID`), `INDEX_B` (`LOGDH, APPLIC, M8_ID`), `INDEX_C` (`PRG, LOGDH, M8_ID`) et la cle
primaire en cluster sur `M8_ID` ; aucun index filtre. Collation des deux bases : `Latin1_General_BIN`.

## 3. Les niveaux : les lire tous

La colonne `NIVALERTE` porte le niveau d'alerte de la ligne. Les niveaux 3, 2 et 1, du plus critique
au moins critique, puis 4 :

| `NIVALERTE` | Niveau |
|---|---|
| `3` | erreur -- le plus critique |
| `2` | avertissement |
| `1` | information -- le moins critique des trois |
| `4` | question, sans rang dans cette echelle, si la valeur apparait |

Echelle : d'apres un extrait de code DIVA
-- `Switch2 nivalerte` : `Case 1` `MB_ICONINFORMATION`, `Case 2` `MB_ICONEXCLAMATION`, `Case 3`
`MB_ICONSTOP`, `Case 4` `MB_YESNO+MB_ICONQUESTION`. Cet extrait n'est pas dans les sources livrees du
standard : on ne l'y retrouvera pas.

Une trace ecrite par `G3_Log_Ano(9999, '<texte>')`, sans parametre nomme, arrive avec `NIVALERTE` 2
(avertissement), `APPLIC` `DAV`, `ERRNUM` 9999, `PRG` = le programme lance, `USERX` = l'utilisateur, `DOS` = le dossier
(essai dans un projet X.13). Et aucun appel du standard X.13 ne passe de niveau : sur ses 368 appels,
154 nomment la fonction du domaine (`G3_Log_Ano`, `A5_Log_Ano`...) et 214 l'alias `Log_Ano` sans
prefixe, que l'include de chaque domaine definit (`define Log_Ano = G3_Log_Ano`, `gttc000.dhsp`) ;
aucun ne porte de parametre `nivalerte`. Un filtre qui ne garde que certains niveaux -- les niveaux 1
et 3, par exemple -- cache au moins ces traces.

**La regle** : les lignes de tous les niveaux se lisent ; aucune lecture ne filtre sur `NIVALERTE`.
Pour voir la repartition, compter les lignes de chaque niveau -- 3, 2, 1, du plus critique au moins
critique, puis 4 et toute autre valeur :

```sql
SELECT NIVALERTE, COUNT(*) AS lignes FROM dbo.M8 GROUP BY NIVALERTE
ORDER BY CASE NIVALERTE WHEN 3 THEN 1 WHEN 2 THEN 2 WHEN 1 THEN 3 ELSE 4 END, NIVALERTE DESC;
```

Le script donne ce compte avec les lignes, chaque niveau nomme : 3 erreur, 2 avertissement et
1 information toujours affiches, puis 4 question et toute autre valeur, si elles apparaissent.

## 4. Lire : l'ordre du standard, le prefixe, la date

L'ordre est celui du RecordSql du standard (`a5rslog.dhsq`, ordre « Par date ») :
`LOGDH DESC, M8_ID DESC` -- le plus recent d'abord, et `M8_ID` departage deux lignes de meme
horodatage.

```sql
SELECT TOP (50) M8_ID, LOGDH, RTRIM(APPLIC) AS APPLIC, NIVALERTE, RTRIM(USERX) AS USERX,
       RTRIM(PRG) AS PRG, RTRIM(DOS) AS DOS, ERRNUM, RTRIM(LOGTXT) AS LOGTXT
FROM dbo.M8
WHERE LOGTXT LIKE 'ZZTEST%'
  AND LOGDH >= '2026-11-03T09:00:00'
ORDER BY LOGDH DESC, M8_ID DESC;
```

- **Par prefixe** : `LOGTXT LIKE '<prefixe>%'`. La collation binaire rend la comparaison sensible a la
  casse et aux accents : `zztest` ne trouve pas `ZZTEST`. Dans un `LIKE`, un `%`, un `_` ou un `[` du
  prefixe est un joker ; le script, lui, compare le debut du texte caractere pour caractere.
- **Par date** : `LOGDH >= '<AAAA-MM-JJ>T<HH:MM:SS>'`.
- **`RTRIM`** : les colonnes `char` gardent leurs blancs de fin, meme avec `sqlcmd -W` (mesure :
  `CAST('AB' AS char(8))` sort `AB` suivi de six blancs, avec comme sans `-W`).

## 5. La colonne de l'utilisateur est `USERX`, pas `USER`

Le champ `User` du dictionnaire (`a5dd.dhsd`, `NomOdbc=Utilisateur`) a pour colonne SQL `USERX`, son
sous-champ « User pour sql ». La convention « MAJUSCULES = nom du dictionnaire » donnerait `USER`, et
`USER` ne leve aucune erreur : c'est une fonction SQL Server, qui rend l'utilisateur de la session.
`WHERE USER = 'dbo'` compare donc l'utilisateur de la session, pas la colonne : la condition vaut pour
toutes les lignes ou pour aucune, sans message (mesure : session `dbo`, toutes les lignes de `M8`
retenues). Detail et verification : [sql-client-conventions.md](sql-client-conventions.md), section 1.

## 6. Le script de lecture

```
py querying-client-sql/scripts/lire_livre_de_bord.py --server <instance> --database <base> -E \
   [--prefixe ZZTEST] [--depuis "2026-11-03 09:00"] [--applic DAV] [--limite 50] [--json]
```

- `--server`, `--database` et `-E` sont obligatoires et n'ont pas de valeur par defaut : la base se
  confirme avec le collaborateur. Authentification Windows seule : aucun mot de passe sur la ligne
  de commande. Une base en authentification SQL se relit avec les requetes de la section 4, dans la
  session `sqlcmd` du collaborateur.
- **Lecture seule** : chaque requete passe une garde avant l'envoi (un seul `SELECT`, aucun mot-cle
  d'ecriture) ; aucune option n'ecrit ni ne purge.
- **Filtres** : `--prefixe` (debut de `LOGTXT`, caractere pour caractere, sensible a la casse et aux
  accents), `--depuis` (`LOGDH >=` ; un horodatage affiche par la sortie, decimales comprises, se
  recopie tel quel), `--applic` (egalite exacte), `--limite` (les plus recentes, defaut 50). Aucun
  filtre de niveau.
- **Sortie** : le compte par niveau (nomme ; 3, 2, 1 du plus critique au moins critique, puis 4 et
  toute autre valeur), puis les lignes dans
  l'ordre du standard, chacune avec son niveau nomme, blancs de fin retires.
  `--json` : sortie ASCII, les accents en echappement (`\u00e9`).
- **Codes** : 0 = lu, meme sans ligne ; 2 = lecture impossible -- arguments, `sqlcmd`, connexion, ou
  table `M8` absente : ce n'est pas la base d'un dossier ERP, verifier `--database`.

Mesure sur la base du standard X.13 et sur la base d'un projet X.13 : chaque texte rendu par le script
est celui que donnent les octets de la colonne (`CONVERT(varbinary, LOGTXT)`), accents compris, et
cinq lancements rendent la meme sortie.

## 7. Les pieges de `sqlcmd` en lecture

Mesures sur une base X.13 :

- `-W` et `-y` s'excluent : `sqlcmd` refuse la commande (code 1). `-h -1` et `-y 0` aussi.
- `LOGTXT` (`char(200)`) sort entier avec `-W`, sans `-y`.
- **L'encodage de la sortie console n'est pas stable.** Meme commande, sur huit lancements : avec
  `-f 1252`, un lancement a rendu une autre page de code que les sept autres ; avec `-f 65001`, de
  meme. Stables sur huit lancements : la sortie en fichier, `-u -o <fichier>`, lue en UTF-16 ; et le
  texte converti en hexadecimal par SQL Server, que le script decode lui-meme.

## 8. Purger ses traces

La purge n'est pas outillee : c'est un `DELETE` sans retour arriere. Elle suit le gabarit `DELETE` de
[sql-client-ecriture.md](sql-client-ecriture.md) (section 4) : base confirmee par le collaborateur,
etat avant qui affiche les lignes visees, lancement en annulation d'abord, validation apres son
accord. Le critere est celui de la lecture -- le prefixe (`LOGTXT LIKE '<prefixe>%'`, sensible a la
casse), borne par la date -- jamais le niveau.
