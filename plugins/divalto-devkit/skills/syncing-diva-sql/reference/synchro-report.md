# Format du rapport synchroauto

## Contenu

- Marqueur de resultat
- Ce que `[TOTAL_ERRORS]0` n'atteste PAS
- Piege -- le nom de la colonne SQL
- Structure du rapport
- Delta de schema (ce qui change reellement)
- `--changes` : le delta, qualifie
- Apercu avant application (dry-run)
- Erreurs courantes
- Parsing PowerShell
- Parsing Python

## Marqueur de resultat

Le rapport de synchronisation SQL utilise le marqueur `[TOTAL_ERRORS]N` :

```
[TOTAL_ERRORS]0
```

| Valeur | Signification |
|--------|---------------|
| `[TOTAL_ERRORS]0` | La synchronisation s'est deroulee sans erreur |
| `[TOTAL_ERRORS]N` (N > 0) | N erreurs de synchronisation |

**Attention** : ce format est **different** de buildall :
- buildall : `Erreur(s)=N`
- synchroauto : `[TOTAL_ERRORS]N`

Ne pas confondre les deux parsers.

**Et le marqueur du log prime sur le code de retour du processus** : le code de retour
de `xwin7` ne vaut pas verdict (voir [Prerequis synchronisation](synchro-prerequisites.md)).

---

## Ce que `[TOTAL_ERRORS]0` n'atteste PAS

> **`[TOTAL_ERRORS]0` atteste que la synchro s'est DEROULEE, PAS qu'elle a porte sur
> la base voulue.**

Le `.dhpt` **ne porte aucune information de base**. La base synchronisee est celle
de l'**environnement Harmony actif au moment de l'appel**. Sans
`-select_environment`, la synchro part donc sur un environnement **arbitraire** --
et cela ne produit **aucun symptome visible** :

- le rapport rend `[TOTAL_ERRORS]0` ;
- la synchro s'est bien deroulee ;
- le seul effet observable est que, plus tard, la colonne attendue **manque**.

Le diagnostic part alors vers le dictionnaire. **Fausse piste** : le dictionnaire
etait bon, c'est la base qui n'etait pas la bonne.

### Lever le doute -- la base cible est ecrite en clair

Ligne 1 de `C:\divalto\DivaltoLog\DhOdbcConfigSql.log` :

```
*** Serveur DSN=<dsn>;Trusted_Connection=Yes;APP=Divalto Infinity;WSID=<poste>;DATABASE=<NOM>;
```

C'est la **seule trace ecrite** de la base sur laquelle la synchro a porte. Ni le
rapport `-output`, ni le script `.sql` d'audit ne la portent.

```bash
py parse_synchro.py --path "C:/divalto/DivaltoLog/DhOdbcConfigSql.log" --changes
```
→ champ `database : {nom, source}`.

Deuxieme facon de lever le doute : confronter a la base avec `verify_synchro.py`
(voir [Verifier en base](verify-in-base.md)).

---

## Piege -- le nom de la colonne SQL

**La colonne SQL porte le nom du CHAMP du dictionnaire, pas son `NomOdbc`.**

Mesure : `COL_LENGTH('ART','ARTCODE')` rend la colonne **absente** ; la colonne
s'appelle `REF`. Un post-check ecrit sur les `NomOdbc` conclut a un echec de synchro
qui n'a pas eu lieu.

Avant de conclure a une colonne manquante : relire la zone `[CHAMP]` du `.dhsd`
(voir managing-diva-dictionaries) et chercher le **nom de champ**.

---

## Structure du rapport

Le rapport `-output` / `-outputall` de `synchroauto` contient **uniquement** :
1. Les **logs d'etapes** (chargement `fhsqldivalto`, recherche des dictionnaires, copie, lancement, « Programme termine sans erreur »)
2. Les messages d'erreur eventuels
3. La ligne `[TOTAL_ERRORS]N` -- en tete du rapport sur ceux qu'on a vus ; `parse_synchro.py` la cherche partout

> **Il ne contient PAS les DDL appliquees** (`CREATE TABLE` / `ALTER TABLE` / `CREATE INDEX`...). Ne jamais se fier au rapport `-output` pour savoir *ce qui a ete applique* sur la base : sur un vrai run (ex. changement de version), il ne remonte que les etapes + `[TOTAL_ERRORS]N`, aucune ligne DDL. Ce qui a ete applique se lit dans le **journal** **`C:\divalto\DivaltoLog\DhOdbcConfigSql.log`** avec `parse_synchro.py --changes` : il porte les drapeaux de chaque bloc, la base visee et les erreurs SQL. Le script `DhOdbcConfigSqlScript.sql` porte les memes drapeaux, mais ni la base ni les erreurs -- et, sur les scripts reels mesures, aucun SQL (voir « Delta de schema » ci-dessous).

> **Le rapport peut aussi ne rien ecrire du tout.** Mesure : un essai avec le chemin de `-output` nu n'a ecrit aucun fichier (ci-dessous), et le rapport est reste vide quand le processus n'a pas rendu la main apres une erreur SQL (recopie echouee, plus bas). Un rapport absent ou vide ne dit **rien** de la synchro : `parse_synchro.py` sort en 2, et il faut lire le journal puis verifier en base. Un rapport **reste d'une synchro precedente** au meme chemin n'est, lui, ni absent ni vide : `parse_synchro.py` le lit et peut rendre `success: true` pour une synchro qui n'a rien ecrit -- le bloc du skill supprime donc le rapport avant de lancer.
> **Une piste sur le rapport absent, mesuree une seule fois.** Sur un poste de test (2026-09-29), lance depuis un programme qui transmettait le chemin (sans espace) tel quel, un essai de `synchroauto` avec le chemin de `-output` **nu** n'a ecrit aucun fichier ; tous les essais dont la ligne de commande portait le chemin **entre de vrais guillemets** en ont ecrit un. La cause n'est pas isolee (un seul essai avec le chemin nu). **Sous PowerShell, `-output "$LogSynchro"` n'envoie aucun guillemet a xwin7 quand le chemin n'a pas d'espace** (mesure du 2026-09-30, PowerShell 5.1 : ligne de commande identique a celle du chemin nu) : les commandes du skill ecrivent donc les guillemets **dans la valeur** (`'"' + $LogSynchro + '"'`). Cela ne coute rien, et ne remplace ni la lecture du journal ni la verification en base.

---

## Delta de schema (ce qui change reellement)

La synchro produit un **vrai delta**, pas un DROP+CREATE en bloc -- sauf **table
neuve** (`DROP TABLE` conditionnel + `CREATE TABLE`), et sauf **colonne modifiee** :
mesure sur une reduction de longueur, la table est **reconstruite** (creee a nouveau,
donnees recopiees, index recrees). Sur une table existante :

```sql
ALTER TABLE [dbo].[ART] DROP COLUMN [MIMARQUE],[MIMISESERVICEDT],[MIMODELE]
ALTER TABLE [dbo].[ART] ADD [TESTRAJOUT] numeric(1,0) default 0 NOT NULL
DROP INDEX [MI_ARTMODELE] ON [dbo].[ART]
```

### `<TABLE>_oldcolumns` -- le signal de la perte, pas du bruit

Avant un `DROP COLUMN`, la synchro cree une table `<TABLE>_oldcolumns` qui porte les
colonnes supprimees, pour en preserver les donnees. Mesure sur une synchro reelle : la
table a ete creee dans la meme seconde que le retrait de la colonne, avec l'identifiant
`<TABLE>_ID` et la colonne supprimee.

**Ce n'est pas un artefact a ignorer : c'est le signal meme de la perte.** Cette
table **porte la liste** des colonnes disparues, et elle est le seul endroit ou
cette liste survit une fois la synchro passee.

**Elle ne se voit qu'en base.** Mesure : le script d'audit d'un vrai retrait de
colonne **ne la mentionne pas**. `--changes` ne peut donc pas la rapporter depuis le
script -- c'est `verify_synchro.py` qui la trouve en base et rend les colonnes qu'elle
porte. Avec `--since <heure de lancement>`, sa creation posterieure au lancement devient
une anomalie **bloquante** (sortie 1).

> Corpus reel mesure : une base de travail portait **24** tables `*_oldcolumns`.
> `ART_oldcolumns` y conservait 5 colonnes, toutes confirmees supprimees de `ART`.

### En-tetes machine-readable (drapeaux)

Chaque bloc tient sur une ligne de drapeaux, ex. :

```
/* <ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>1<champ>MIMARQUE,3,20,0 */
```

**Sur les artefacts reels, ces drapeaux sont la SEULE source.** Mesure sur 8 scripts reels
(ceux que garde la suite de tests du skill) : 7 ne portent aucune instruction SQL, et
seul celui d'une recopie echouee porte le SQL de la recopie. Le detail y est pourtant,
bloc par bloc, et `--changes` le lit :

| Geste | Bloc(s) du script | Lu comme |
|-------|-------------------|----------|
| Ajout de colonnes | `<ifAlterTable>1<ifTableName>T<ifAlterTableAddColumn>1<champ>A,3,20,0;B,3,10,0` | `add_columns` |
| Retrait de colonnes | `<ifAlterTable>1<ifTableName>T<ifAlterTableDropColumn>1<champ>A,3,20,0` | `drop_columns` -- **bloquant** |
| Colonne modifiee (reduction de longueur) | `<ifAlterTable>1<ifTableName>T<ifAlterColumn>1`, puis `<ifGarnissage>1<ifTableName>T`, puis `<ifCreateIndex>1<ifTableName>T<ifInsertIndexTable>1` | `alter_column`, `rebuilt`, index `*` -- **bloquant** |
| Index nomme ajoute | `<ifCreateIndex>1<ifTableName>T<ifIndexName>NOM` | `create_index` |
| Index nomme retire | `<ifDropIndex>1<ifTableName>T<ifIndexName>NOM` | `drop_index` -- **bloquant** |
| Table creee | `<ifCreateTable>1<ifTableName>T` ... `<ifCreateIndex>1<ifIndexName>*` | `created`, index `*` |

Quatre pieges de lecture, tous mesures :

- **un seul** `<champ>` porte toutes les colonnes de l'action, separees par `;`
  (`NOM,type,longueur,decimales` pour chacune) ;
- `<ifCreateFile>1` et `<ifDropFile>1` ne veulent **pas** dire CREATE / DROP TABLE : ils
  accompagnent une simple creation ou suppression d'index, table intacte ;
- un drapeau peut **preceder** `<ifTableName>` sur sa ligne (`<ifGarnissage>1<ifTableName>T`) :
  il se rattache a la table de sa ligne ;
- une colonne modifiee n'est **pas nommee**, ni le sens du changement. La confronter a la
  base (`verify_synchro.py --expect`) -- et lire la section suivante : elle peut vider la
  table.

Un drapeau **nu** -- une action sans table ni colonne -- n'apporte aucune preuve : il
reste signale `incoherent`. Et quand un fichier porte aussi des instructions DDL, elles
sont lues en plus des drapeaux.

### Une erreur SQL n'arrete pas la synchro

**Mesure** sur une reduction de longueur (`char(20)` -> `char(10)`) d'une colonne qui
portait des valeurs de 20 caracteres :

1. la table est renommee `<TABLE>_old`, puis recreee avec la nouvelle structure ;
2. les lignes y sont recopiees par `INSERT INTO [dbo].[T] (...) SELECT ... FROM
   [dbo].[T_old]`, **sans couper** les valeurs ;
3. SQL Server refuse la recopie (erreur 8152, donnees tronquees) ;
4. le gestionnaire d'erreur de la synchro remet `IDENTITY_INSERT` a `OFF` et
   **continue** : index recrees, puis `Validation transaction`.

Resultat : la table est **vide**, ses lignes sont dans `<TABLE>_old`. Le script d'audit
de ce run portait le SQL de la recopie -- celui d'une reconstruction sans erreur n'en
portait pas -- mais **pas l'erreur**. Elle n'est ecrite que dans le **journal**
`DhOdbcConfigSql.log`, sous cette forme :

```
*** ExecuteOdbc _ERREUR SQLExecDirect
*** _ERREUR 22001
*** _ERREUR [Microsoft][ODBC Driver 17 for SQL Server][SQL Server]<message>
*** _ERREUR 8152
```

`--changes` sur le journal la rend dans `changes.erreurs_sql` (table, SQLSTATE, code,
message, `transaction_validee`) et la compte comme **bloquante**. Mesure une fois : le
processus `synchroauto` n'a pas rendu la main apres cette erreur, et le rapport
`-output` est reste vide.

**Remede** : ne relancer aucune synchro avant d'avoir remis les lignes de
`<TABLE>_old` dans `<TABLE>` -- c'est leur seule copie. `verify_synchro.py` le voit :
une `<TABLE>_old` datee de cette synchro (`--since`), ou a cote d'une table videe ou qui
a perdu des lignes, y est l'anomalie bloquante `reconstruction_inachevee`, avec le nombre
de lignes des deux tables ; `--lignes-avant` compare le nombre de lignes a celui d'avant
la synchro. Une `<TABLE>_old` que rien ne rattache a la synchro -- une copie faite a la
main, par exemple -- n'y est qu'une information.

**Dans ce cas-la, la copie des dictionnaires reste en arriere.** La synchro compare les
dictionnaires a sa **copie des dictionnaires deja synchronises**, rangee dans le chemin
de la base declaree dans Harmony -- un parametre de la base, jamais un chemin fixe : le
resoudre avec le skill `understanding-integrator-workspace` (vide, il vaut
`<DIVA_ROOT>/<base>/`). Elle ne recopie les dictionnaires qu'une fois la synchro
aboutie. D'ordinaire, une synchro qui echoue ne touche donc ni la copie ni la base, et
les deux restent d'accord. **Pas quand une erreur SQL est sautee puis validee** : la base
est modifiee, la copie ne l'est pas, et la synchro suivante raisonne sur l'ancienne
structure. Mesure : la synchro de retour a decrit la colonne supprimee avec la longueur
de la copie (`char(20)`) alors que la base l'avait en `char(10)`, et a cree
`<TABLE>_oldcolumns` avec cette longueur.

### Un champ que le dictionnaire ne declare plus disparait

**Mesure par un essai de synchro** sur la base d'un projet X.13 : un champ qu'un
dictionnaire declarait et **ne declare plus** est retire par la synchro suivante --
`ALTER TABLE ... DROP COLUMN`, sans reconstruire la table -- et ses donnees sont archivees
dans `<TABLE>_oldcolumns`, que cette synchro cree.

- **Prevenir** : au pre-vol, `verify_synchro.py --dictionnaire <standard>.dhsd
  --dictionnaire <surcharge>u.dhsd` (avec `--table <T>`, ou sans pour toutes les tables)
  liste les colonnes que la base porte et qu'aucun de ces dictionnaires ne declare. Une
  colonne qui doit rester se declare dans le **conteneur** `U<Table>` de la surcharge, avant
  de synchroniser.

### Procedures `ERASE_*`

Truncate par module, regenerees (DROP+CREATE) a chaque synchro → boilerplate, pas un
changement de schema. Listees a part.

---

## `--changes` : le delta, qualifie

```bash
py parse_synchro.py --path <DhOdbcConfigSql.log|DhOdbcConfigSqlScript.sql> --changes
```

Extrait le delta groupe par table (`add_columns` / `drop_columns` / `create_index` /
`drop_index` / `created` / `dropped` / `renamed_old` / `oldcolumns` / `alter_column` /
`rebuilt`) + `procedures` + `functions` + `erreurs_sql` (lues dans le journal), et rend
un **verdict de severite**. Un fichier qui n'est ni un journal ni un script d'audit --
aucun drapeau `<if...>`, aucune ligne `*** Serveur`, aucune instruction DDL : le rapport
`-output`, un fichier vide -- est refuse, exit 2. Le rapport `-output` l'est aussi quand il
**cite du DDL** dans un message d'erreur : il porte `[TOTAL_ERRORS]N` et ni drapeau ni
connexion. Un fichier recopie en UTF-16 (BOM) est lu comme tel.

Sur du SQL, un `DROP TABLE` est lu comme une suppression **meme quand un `CREATE TABLE` de la
meme table le suit** (table neuve) : le verdict est `bloquant`, a lever en lisant le SQL. Les
scripts d'audit mesures sont en drapeaux et ne portent pas ce SQL.

| `severite` | Declencheur | Exit |
|------------|-------------|------|
| `ok` | Delta non destructif, chaque drapeau porte par un fait lisible de son bloc (table, colonne, index) | 0 |
| `bloquant` | `DROP COLUMN`, `DROP INDEX`, table supprimee, renommee `_old` ou table reconstruite, sauvegarde `<TABLE>_oldcolumns`, colonne modifiee, erreur SQL du journal | 1 |
| `incoherent` | Un drapeau declare du travail que rien dans son bloc ne porte (ni table ni objet nomme, ni SQL) | 1 |

Le detail est dans `destructif` (ce qui detruit, par categorie) et `coherence`
(drapeaux actifs, tables declarees, preuves trouvees -- drapeaux lus ou SQL --,
avertissements).

### `bloquant` -- ce qui exige une revue nommee

Il n'y a **pas de rollback automatique**, et ce delta se lit APRES application : rien
n'est a « valider », tout est deja fait. Un seul element destructif suffit a lever le
drapeau : le mode sort en 1, et le CHECKPOINT du SKILL.md exige de **ne rien enchainer**
avant d'avoir presente ces elements **nommement** et repare ce qui doit l'etre.

### `incoherent` -- un drapeau que rien ne porte

**Defaut mesure a l'origine** : sur l'artefact reel d'une creation de table,
`--changes` rendait `tables_modified: 0` **en silence, exit 0** -- il ne lisait que le
SQL, et le script n'en porte pas. Il lit desormais les drapeaux, et ce fichier rend la
table creee.

`incoherent` garde ce qui reste : un drapeau qui declare du travail de schema sans que
rien dans son bloc ne le porte -- ni table ni objet nomme, ni instruction SQL. La preuve
se cherche **bloc par bloc** (la ligne de drapeaux, et le SQL qui la suit jusqu'au bloc
suivant) : jugee sur tout le fichier, elle laissait un retrait nu sur `CLI` « tenu » par
le retrait lisible d'`ART` (mesure). Le mode **nomme** le drapeau, l'avertissement
**nomme sa table**, et il sort en 1. Quand le fichier est aussi `bloquant`, ces
avertissements s'ajoutent au delta a presenter.

**Ce qu'il faut en faire** : le delta n'est pas lisible dans ce fichier. Verifier
directement en base avec `verify_synchro.py` -- c'est le seul endroit qui reponde.

### La base cible

`--changes` remonte aussi `database : {nom, source}`, lu dans la chaine de
connexion du log d'audit. Sur un fichier qui n'en porte pas (le `.sql`, le rapport
`-output`), le champ vaut `null` et porte une `note` qui dit ou la trouver.

---

## Apercu avant application (dry-run)

Pas de dry-run **natif** dans `xwin7 synchroauto`. Le **seul vrai apercu avant
application** est l'atelier (*Projet > Synchroniser la BDD*), qui affiche la liste des
modifications a valider avant de les appliquer : c'est la voie d'un cas sensible. Un
apercu serait aussi possible **par programmation** via le mecanisme `ModeAudit` (cf. doc
Divalto « Synchronisation du schema de la base par programmation ») -- non mesure ici.

Le mode `--changes` ci-dessus donne le delta **a posteriori**, apres execution. Lance
avant une synchro, sur le journal d'alors, il lit le delta de la synchro precedente :
ce qui a ete applique la derniere fois. Il **n'annonce pas la prochaine** synchro -- il
sert a voir un degat reste en plan avant de relancer.

---

## Erreurs courantes

### Erreur de connexion SQL Server

**Symptome** : echec connexion, message contenant "connection" ou "login"
**Cause** : SQL Server inaccessible ou credentials incorrects
**Solution** : verifier la connexion SQL Server dans la configuration Divalto

### Table deja existante avec structure incompatible

**Symptome** : erreur ALTER TABLE
**Cause** : la table SQL existe deja avec une structure differente (colonne supprimee, type modifie)
**Solution** : verifier la coherence entre le dictionnaire .dhsd et la table SQL existante

### Droits insuffisants

**Symptome** : erreur "permission denied" ou equivalent
**Cause** : le compte SQL utilise n'a pas les droits CREATE/ALTER sur la base
**Solution** : verifier les permissions du compte SQL configure dans Divalto

### Colonne utilisee par une vue ou contrainte

**Symptome** : erreur lors d'un ALTER TABLE DROP COLUMN
**Cause** : la colonne a supprimer est referencee par une vue, un index, ou une contrainte
**Solution** : supprimer la dependance manuellement avant de relancer la synchro

### La colonne attendue manque, sans aucune erreur

**Symptome** : `[TOTAL_ERRORS]0`, aucune erreur, mais la colonne n'est pas la
**Premiere cause a ecarter** : la synchro a porte sur un **autre environnement** (pas
de `-select_environment`)
**Deuxieme cause** : on cherche la colonne sous son `NomOdbc` au lieu du **nom de
champ**
**Troisieme cause** : la fiche FHSQL du fichier n'est pas valide ou n'a pas de numero de
version -- la synchronisation ne concerne que les fichiers dont la fiche est valide et le numero
de version renseigne (documentation Divalto, voir
[Prerequis synchronisation](synchro-prerequisites.md)) : ce fichier n'est alors pas synchronise
**Solution** : lire `DATABASE=` en tete de `DhOdbcConfigSql.log` ; si `DATABASE=` differe
de la base visee, la synchro est allee ailleurs -- relancer avec `-select_environment`.
Puis `verify_synchro.py --database <base visee> --table <T> --expect <colonnes>`.

---

## Parsing PowerShell

```powershell
$synchroErrors = Get-Content $LogSynchro | Select-String '\[TOTAL_ERRORS\]'
if ($synchroErrors.Line -match '\[TOTAL_ERRORS\]0') {
    Write-Host "Synchronisation deroulee sans erreur" -ForegroundColor Green
} else {
    Write-Host "Erreurs de synchronisation detectees" -ForegroundColor Red
    Get-Content $LogSynchro
}
```

> Ce fragment ne dit rien de la **base** sur laquelle la synchro a porte. Pour cela,
> passer par `parse_synchro.py --changes` sur le log d'audit, ou par
> `verify_synchro.py`.

---

## Parsing Python

```bash
py syncing-diva-sql/scripts/parse_synchro.py --path rapport.txt
```

Sortie JSON :
```json
{
    "file": "rapport.txt",
    "success": true,
    "total_errors": 0,
    "errors": [],
    "note": "`[TOTAL_ERRORS]0` atteste que la synchro s'est DEROULEE, PAS qu'elle a porte sur la base voulue..."
}
```
