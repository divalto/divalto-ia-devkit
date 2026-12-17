# Remise a l'etat de depart apres un echec

## La regle

Doc Confluence "Outil de migration A5PMMAJ_SQL" : "Toute erreur lors de la synchronisation des bases entraine
l'arret de la migration. Il est alors necessaire de recommencer depuis une copie de sauvegarde de
votre base." A5PMMAJ sait repartir du FHSQL intermediaire (il relit la version courante dans
`fhsql.dhfi`), mais une base partiellement synchronisee n'est pas un etat fiable : la transaction
XPSQL de la version en echec est annulee par le serveur, les versions precedentes sont commitees,
le FHSQL n'est actualise qu'apres une synchro reussie. On restaure donc **la base et le FHSQL de
depart**, puis on relance la migration complete.

Avant de relancer, corriger la cause : scripts en erreur dans `scripts_std`, dictionnaire, ou
environnement (secteur, filaire, sessions).

## 1. Diagnostiquer

- journal A5PMMAJ : `===> Erreur code N lors de la synchronisation vers .../versionxNN` ;
- `DhOdbcConfigSql.log` : la requete en echec (`*** Texte de la requete`), le code ODBC
  (`*** _ERREUR 08S01` / `10053` = connexion perdue cote poste ; `IMC06` = connexion irrecuperable ;
  une erreur SQL explicite = dictionnaire ou donnees) ;
- `ferror.log` : boites runtime ;
- journal Windows Systeme a la meme minute : `Kernel-Power 105` (changement d'alimentation),
  evenements reseau ;
- `check_workstation.py --post` : nombre de tables, `oldcolumns`, sessions restantes.

## Regle absolue sur le dossier FHSQL

Le dossier FHSQL en service (`C:\divalto\<BASE>`) est l'image du schema SQL : XPSQL y copie un
dictionnaire **seulement** a la fin d'une synchronisation reussie. Ne jamais y deposer ou
patcher un `.dhsd` a la main (base desynchronisee de ses dictionnaires, synchro suivante
impossible faute de reference "ancien dictionnaire"). `reset_fhsql.py` est la seule ecriture
manuelle admise, parce qu'elle remet un instantane complet coherent avec une base restauree.

## 2. FHSQL : `reset_fhsql.py`

Copie le FHSQL courant dans `FHSQL_apres_<horodatage>` (pour l'analyse), remet `FHSQL_depart`
par `robocopy /MIR`, verifie par MD5, puis compare l'empreinte du schema SQL a `etat_depart.json`.
Aucun processus Divalto ne doit tourner. Si le FHSQL en service est une jonction vers le depot,
la remise a l'etat de depart modifie aussi le depot (c'est attendu).

## 3. Base : a l'integrateur (checkpoint)

Le skill ne restaure pas la base lui-meme : il verifie qu'elle est revenue a l'etat de depart
(`reset_fhsql.py --server` ou `check_workstation.py --prelaunch --migration-dir`). Deux formes de
sauvegarde de depart rencontrees :

**Sauvegarde `.bak`** (preferable : le serveur lit le fichier localement) :

```sql
ALTER DATABASE [<BASE>] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
RESTORE DATABASE [<BASE>] FROM DISK = N'<chemin vu par le serveur>\<BASE>.bak' WITH REPLACE, RECOVERY;
ALTER DATABASE [<BASE>] SET RECOVERY SIMPLE;
ALTER DATABASE [<BASE>] SET MULTI_USER;
```

**Archive des fichiers MDF / LDF** (base attachee a l'origine) :

```sql
ALTER DATABASE [<BASE>] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
EXEC sp_detach_db @dbname = N'<BASE>', @skipchecks = 'true';
-- remplacer les fichiers sur le disque du serveur (supprimer les actuels, extraire l'archive)
CREATE DATABASE [<BASE>] ON (FILENAME = N'<disque>\<BASE>.mdf'), (FILENAME = N'<disque>\<BASE>_0.ldf') FOR ATTACH;
ALTER DATABASE [<BASE>] SET RECOVERY SIMPLE;
```

Decompresser **sur le serveur** (session sur le serveur) : extraire 4,6 Go a travers le reseau
depuis le poste a pris 11 min ; WinRM vers le serveur est souvent ferme par le pare-feu, et
activer `xp_cmdshell` est un changement de securite de l'instance a ne pas faire pour ca.

Ou trouver la sauvegarde : `msdb.dbo.restorehistory` / `backupset` (si la base a ete restauree par
SQL), le chemin de sauvegarde par defaut de l'instance (`SERVERPROPERTY('InstanceDefaultBackupPath')`),
`xp_dirtree` sur ce dossier ; sinon demander a l'integrateur.

## 4. Relancer

`setup_migration_dir.py` (copie de travail a jour) ou simple `robocopy /MIR`,
`check_workstation.py --prelaunch --migration-dir <migration>` (empreinte = depart), puis
`run_a5pmmaj.py` : la migration repart de la version de depart et rejoue tout.
