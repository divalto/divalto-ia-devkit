# Ecrire sur une base client Divalto (jeu de test, correction ponctuelle)

Ce skill est d'abord un skill de lecture. Cette page couvre l'ecriture (`INSERT`, `UPDATE`,
`DELETE`) demandee par le collaborateur : constituer un jeu de test, corriger une ligne. Elle
vaut pour **toute** base, de test comme de production.

## 1. Le deroule

1. **La base est choisie par le collaborateur.** Claude ne la deduit pas : un meme serveur
   peut porter une base de test et une base de production.
2. **Identifier la cible, puis la faire confirmer.** Cette lecture, lancee avec les memes `-S`
   et `-d` que l'ecriture, rend les noms exacts du serveur et de la base :

   ```
   sqlcmd -S "<serveur>" -d "<base>" -E -b -l 5 -s"|" -W -Q "SELECT @@SERVERNAME AS serveur, DB_NAME() AS base"
   ```

   Elle se lance comme toute lecture : par le collaborateur, ou par Claude avec son accord
   explicite (regle `R-12` du skill `understanding-integrator-workspace`). En
   authentification SQL, `-U "<login>"` remplace `-E` : lancee par le collaborateur, sans
   `-P` (`sqlcmd` demande le mot de passe) ; lancee par Claude, seulement apres avoir averti
   que le mot de passe passera dans sa commande, donc dans la conversation. Le collaborateur
   confirme que c'est la bonne base ; rien ne se lance avant.
   Claude recopie ces deux valeurs, **telles que la requete les rend**, dans la garde des
   scripts : la comparaison est sensible a la casse, et `-S` peut etre un alias
   (`localhost\...` est rendu sous le nom de la machine).
3. **Deux scripts** : l'ecriture et son retour arriere (section 6), montres au collaborateur
   avec la commande. Pour un `UPDATE`, le retour arriere s'ecrit apres la premiere
   validation, d'apres l'etat avant qu'elle affiche ; un `DELETE` n'en a pas (section 4).
4. **Premier lancement en annulation** (`MODE_ECRITURE=ANNULER`) : le script ecrit, affiche
   le controle, puis annule tout.
5. **Validation** (`MODE_ECRITURE=VALIDER`) seulement apres l'accord du collaborateur sur ce
   controle. C'est le meme fichier : seule la commande change.
6. Le retour arriere suit le meme deroule : annulation, puis validation apres accord.

## 2. Qui lance la commande

- **Par defaut, le collaborateur.** Claude prepare les fichiers et donne la commande. Le
  collaborateur la lance dans son terminal, ou dans Claude Code avec le prefixe `!` : la
  commande part alors sans passer par Claude, et sa sortie entre dans la conversation, ou
  Claude relit le controle.
- **Claude lance lui-meme seulement si le collaborateur l'y autorise expressement.** Une
  demande d'ecriture (« ajoute ce contact ») n'est pas une autorisation de lancer.
  L'autorisation vaut pour **un seul script, sur la base confirmee** : elle couvre ses deux
  lancements (l'annulation, puis la validation, qui attend toujours l'accord sur le controle)
  et ne passe pas au script suivant.
- **Consigne durable.** Le collaborateur peut demander de ne plus lui poser la question
  « puis-je lancer ? ». Cette consigne ne leve que cette question : le script affiche toujours
  le serveur et la base, une base que la consigne ne nomme pas se confirme toujours, et le
  lancement en annulation reste, sauf si la consigne dit le contraire.
- **Si Claude Code refuse la commande** (mode automatique, permissions), Claude ne contourne
  pas : ni autre outil, ni commande reformulee. Il donne la commande au collaborateur. Ce
  blocage releve de Claude Code et des reglages du collaborateur ; le devkit ne les modifie pas.
- **Authentification SQL** (`-U`) : une ecriture se lance toujours dans le terminal du
  collaborateur, meme avec une autorisation expresse, sans `-P`. `sqlcmd` demande alors le mot
  de passe. Le collaborateur colle ensuite la sortie dans la conversation, pour que Claude
  relise le controle. Jamais de mot de passe dans une commande d'ecriture lancee par Claude
  ni dans une commande `!` : il entrerait dans la conversation.

## 3. Pourquoi le gabarit : `sqlcmd` ouvre la session en `QUOTED_IDENTIFIER OFF`

- `sqlcmd.exe` ouvre la session avec `QUOTED_IDENTIFIER` a OFF ; l'option `-I` le passe a ON.
  `Invoke-Sqlcmd` (PowerShell) l'ouvre a ON. Verifiable sans rien ecrire :
  `SELECT SESSIONPROPERTY('QUOTED_IDENTIFIER')` rend `0` sous `sqlcmd` sans `-I`.
- Beaucoup de tables metier Divalto portent des **index filtres** (un filtre sur une colonne,
  par exemple `[CE4]='1'`) : 243 index filtres sur 62 tables d'une base X.13 mesuree, dont
  `ENT` (15), `T2`, `ART`, `MOUV`. Liste sans rien ecrire :
  `SELECT OBJECT_NAME(object_id), name, filter_definition FROM sys.indexes WHERE has_filter = 1;`
- En OFF, SQL Server refuse **toute** ecriture sur ces tables : `INSERT`, `UPDATE`, `DELETE`,
  quelle que soit la colonne modifiee, meme sur 0 ligne -- message 1934, « options SET ...
  incorrectes : 'QUOTED_IDENTIFIER' ». Le refus tombe a la compilation : rien du lot ne
  s'execute. Les `SELECT` passent : le piege ne se voit pas pendant le diagnostic.
- Sans `-b`, `sqlcmd` rend le code 0 apres ce refus : l'echec passe pour un succes.

Le gabarit vaut pour **toute** ecriture : ne pas chercher a savoir si la table visee porte un
index filtre.

## 4. Le gabarit d'ecriture

```sql
-- <fichier>.sql -- <objet du script>
-- Cible confirmee par le collaborateur : <SERVEUR> / <BASE>
SET QUOTED_IDENTIFIER ON;  -- sqlcmd ouvre la session a OFF (section 3)
SET XACT_ABORT ON;         -- une erreur annule toute la transaction
SET NOCOUNT ON;

-- 0. Cible : afficher le serveur et la base, refuser toute autre cible que celle confirmee
SELECT @@SERVERNAME AS serveur, DB_NAME() AS base, '$(MODE_ECRITURE)' AS mode;
IF ISNULL(@@SERVERNAME, N'') <> N'<SERVEUR>' OR DB_NAME() <> N'<BASE>'
    THROW 50001, N'Ce n''est pas la cible confirmee : rien n''est ecrit.', 1;
IF '$(MODE_ECRITURE)' NOT IN ('ANNULER', 'VALIDER')
    THROW 50002, N'MODE_ECRITURE vaut ANNULER ou VALIDER : rien n''est ecrit.', 1;

BEGIN TRANSACTION;

-- 1. Garde : la base n'empeche pas un doublon (section 7)
IF EXISTS (SELECT 1 FROM dbo.<TABLE> WHERE <CRITERE>)
    THROW 50003, N'Ligne deja presente : script deja joue ? Rien n''est ecrit.', 1;

-- 2. Ecriture : recopie d'une ligne modele, en changeant ce qui identifie la nouvelle ligne
INSERT INTO dbo.<TABLE> (<COLONNES>)
SELECT <COLONNES_MODIFIEES> FROM dbo.<TABLE> WHERE <TABLE>_ID = <ID_MODELE>;

-- 3. Controle : relire ce qui vient d'etre ecrit
SELECT <TABLE>_ID, <COLONNES_UTILES> FROM dbo.<TABLE> WHERE <CRITERE>;

-- 4. Fin : ANNULER au premier lancement, VALIDER apres l'accord du collaborateur
IF '$(MODE_ECRITURE)' = 'VALIDER' COMMIT TRANSACTION; ELSE ROLLBACK TRANSACTION;
```

- **Une ligne neuve se recopie d'une ligne modele.** Les colonnes des tables Divalto n'ont
  aucune valeur par defaut, et 9 sur 10 refusent `NULL` (mesure sur une base X.13) : un
  `INSERT ... VALUES` devrait toutes les donner. `<COLONNES_MODIFIEES>` reprend la liste
  `<COLONNES>` en remplacant les colonnes qui identifient la ligne (code, nom) par leur
  nouvelle valeur ; `<CRITERE>` repere la nouvelle ligne par ces memes colonnes.
- **`<COLONNES>` exclut ce que SQL Server remplit seul** : l'identifiant auto-incremente, et
  la colonne horodateur (`<TABLE>_ROWVERSION`, de type `timestamp`, presente sur 1 261 tables
  d'une base X.13 mesuree), ou toute ecriture est refusee (message 273). La liste :

  ```sql
  SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
  WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = '<TABLE>' AND DATA_TYPE <> 'timestamp'
    AND COLUMNPROPERTY(OBJECT_ID('dbo.<TABLE>'), COLUMN_NAME, 'IsIdentity') = 0
  ORDER BY ORDINAL_POSITION;
  ```

- `<TABLE>_ID` est le nom de l'identifiant auto-incremente sur presque toutes les tables
  (1 261 sur 1 275) ; le verifier par la recette de decouverte. Pas de clause `OUTPUT` : sur
  une table a triggers, SQL Server la refuse (message 334) et rien du script ne s'execute.
- `THROW` respecte `XACT_ABORT` (`RAISERROR` non) : une garde qui tombe annule la transaction.
- **Pour un `UPDATE`**, la garde 1 disparait (le controle et l'annulation montrent les lignes
  touchees) et l'ecriture est precedee de l'etat avant, qui sert au retour arriere :

  ```sql
  SELECT <TABLE>_ID, <COLONNE> AS avant FROM dbo.<TABLE> WHERE <CRITERE>;
  UPDATE dbo.<TABLE> SET <COLONNE> = <VALEUR> WHERE <CRITERE>;
  ```

- **Pour un `DELETE`**, la garde 1 disparait aussi, et l'etat avant affiche les lignes visees
  en entier (`SELECT * FROM dbo.<TABLE> WHERE <CRITERE>`). Le devkit ne fournit pas de
  retour arriere pour un `DELETE` : la protection est le lancement en annulation, et la
  validation attend l'accord du collaborateur sur ces lignes.
- **Triggers.** 13 tables portent des triggers qui ecrivent dans d'autres tables (par trois :
  insertion, modification, suppression). En annulation, `ROLLBACK` annule aussi leurs
  ecritures ; le retour arriere par `DELETE` declenche le trigger de suppression, qui retire
  ce que l'insertion avait ajoute (mesure sur `CLI`).

## 5. La commande

```
sqlcmd -S "<serveur>" -d "<base>" -E -I -b -l 5 -s"|" -W -v MODE_ECRITURE=ANNULER -i "<fichier>.sql"
```

Puis, apres l'accord du collaborateur sur le controle, la meme commande avec
`-v MODE_ECRITURE=VALIDER`.

- `-I` : `QUOTED_IDENTIFIER` a ON pour la session. Il double le `SET` du gabarit : l'un
  protege un script dont l'autre aurait ete retire.
- `-b` : **obligatoire**. Sans lui, `sqlcmd` rend 0 meme quand l'ecriture est refusee, et
  passe au lot suivant.
- `-v MODE_ECRITURE=...` : le meme fichier sert aux deux lancements. Sans `-v` (et sans
  variable d'environnement du meme nom, que `sqlcmd` lit aussi), `sqlcmd` refuse de lancer le
  script ; si `-b` manque aussi, la garde `50002` l'arrete.
- **Jamais de `:setvar` dans le script** : il l'emporte sur `-v`, et un lancement demande en
  annulation validerait (mesure).
- `-i` : le script passe par un fichier, relu avant le lancement. Jamais `-Q` pour une ecriture.
- `-l 5` : delai de connexion (15 pour un serveur distant). `-s"|" -W` : sortie lisible par Claude.
- **Pas de `GO` dans le script** : il reste un seul lot. Une garde n'arrete que le lot en cours.
- Le script se lance avec `sqlcmd`. Ouvert dans SQL Server Management Studio sans le mode
  SQLCMD, `$(MODE_ECRITURE)` reste tel quel et la garde `50002` arrete le script.

## 6. Le retour arriere

Il annule ce que le script d'ecriture a valide. Pour un `INSERT`, il repere les lignes creees
par le critere de la garde 1, qui n'en trouvait aucune avant l'ecriture, et verifie leur
nombre : il s'ecrit donc avant tout lancement. Les identifiants ne conviennent pas : ceux du
lancement en annulation ne sont pas ceux de la validation, car un identifiant consomme par
une transaction annulee n'est jamais rendu (mesure).

```sql
-- <fichier>_retour.sql -- annule <fichier>.sql
-- Cible confirmee par le collaborateur : <SERVEUR> / <BASE>
SET QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;
SET NOCOUNT ON;

SELECT @@SERVERNAME AS serveur, DB_NAME() AS base, '$(MODE_ECRITURE)' AS mode;
IF ISNULL(@@SERVERNAME, N'') <> N'<SERVEUR>' OR DB_NAME() <> N'<BASE>'
    THROW 50001, N'Ce n''est pas la cible confirmee : rien n''est ecrit.', 1;
IF '$(MODE_ECRITURE)' NOT IN ('ANNULER', 'VALIDER')
    THROW 50002, N'MODE_ECRITURE vaut ANNULER ou VALIDER : rien n''est ecrit.', 1;

BEGIN TRANSACTION;

-- Supprimer les lignes creees : le critere de la garde 1, et leur nombre exact
DELETE FROM dbo.<TABLE> WHERE <CRITERE>;
IF @@ROWCOUNT <> <NOMBRE>
    THROW 50004, N'Nombre de lignes inattendu : rien n''est supprime.', 1;

-- Controle : plus aucune des lignes creees
SELECT COUNT(*) AS restant FROM dbo.<TABLE> WHERE <CRITERE>;

IF '$(MODE_ECRITURE)' = 'VALIDER' COMMIT TRANSACTION; ELSE ROLLBACK TRANSACTION;
```

Pour un `UPDATE`, le retour arriere s'ecrit apres la premiere validation : il remet, ligne
par ligne (par `<TABLE>_ID`), l'ancienne valeur affichee par l'etat avant de ce lancement.
Une validation rejouee afficherait les nouvelles valeurs comme etat avant.

## 7. Un refus n'annule rien : verifier l'etat avant de rejouer

- Une commande refusee par Claude Code n'a pas ete lancee. Une commande refusee par la base a
  pu ecrire tout ce qui precede l'erreur, dans le meme lot comme dans les precedents, si elle
  ne tournait pas dans une transaction sous `XACT_ABORT` (mesure) ; le gabarit, lui, annule
  tout. Et ce qui a tourne avant reste en base : un premier script passe, par exemple.
- La base ne protege pas d'un second passage : sur une base X.13 mesuree, 1 274 tables `dbo`
  sur 1 275 n'ont aucun index unique en dehors de `<TABLE>_ID`. Un `INSERT` rejoue y cree un
  **doublon, sans erreur**. La garde 1 du gabarit arrete un second passage du meme script.
- Donc, avant de rejouer : lancer la requete de controle, constater l'etat, puis seulement
  rejouer.
