# Repertoire de migration

Repertoire de migration : tout ce qui sert a (re)lancer la migration est reuni au
meme endroit, pour replacer les elements aux bons endroits a chaque lancement.

```
<projet>\migration\                      (hors git : des centaines de Mo)
    install\erpdivalto\                  repertoire d'installation prepare (skill preparing-a5pmmaj-install)
    FHSQL_depart\<BASE>\                 copie du dossier FHSQL en service AVANT migration (etat de depart)
    scripts_std\                         scripts du pack corriges (vide tant qu'aucun script n'a plante)
    impltmp.txt                          implicites de migration (7 lignes, 8 avec les scripts SQL corriges)
    impltmp_sys_avant_migration.txt      sauvegarde des implicites du projet (activate_implicites.py)
    etat_depart.json                     empreinte du schema SQL de depart (setup_migration_dir.py --server)
    logs\                                copies des journaux a5pmmaj_sql_*.log, dialogs_*.log, sorties du pilote
    FHSQL_apres_<horodatage>\<BASE>\     FHSQL en service au moment d'une remise a l'etat de depart (reset_fhsql.py)
    FHSQL_<label>\<BASE>\                FHSQL de la base migree (backup_migrated.py)
C:\divalto\migration\<BASE>\install\erpdivalto\   copie de travail du repertoire d'installation (robocopy /MIR avant chaque lancement)
```

## `impltmp.txt` de migration

```
/divalto/migration/<BASE>/install/erpdivalto/     copie de travail du repertoire d'installation (selection facile dans A5PMMAJ)
/specifs/<projet>/migration/scripts_std/         scripts corriges : AVANT le pack, donc prioritaires
/specifs/<projet>/out/migration/sql-corriges/    (--impl-sql-corriges) scripts corriges par checking-sql-migration-overloads,
                                                 laisses dans leur dossier : apres scripts_std, avant le pack
//localhost/<BASE>                                la base
/Divalto/sys/
/sources/<pack final>/
/objets/<pack final>/                             scripts du pack lus par A5PMMAJ (journal : "Script /objets/<pack>/xx.sql")
/fichiers/<pack final>/
```

A5PMMAJ prend le premier script trouve dans l'ordre des implicites : un script de `scripts_std`
l'emporte sur sa correction automatique dans `sql-corriges`, qui l'emporte sur celui du pack.

Chemins au format Harmony (racines `/divalto`, `/specifs`, `/sources`, `/objets`, `/fichiers`
resolues par le poste). `activate_implicites.py --activate` sauvegarde `C:\divalto\sys\impltmp.txt`
puis le remplace ; `--restore` remet la sauvegarde. Pendant que les implicites de migration sont
actifs, le poste ne voit plus le projet : ne pas developper en parallele.

## Raccourci ou `-program`

La procedure cree un raccourci Xwpf sur un profil "A5PMMAJ". `Xwpf.exe -program "a5pmmaj_sql.dhop"`
suffit (option documentee de Xwpf) ; en mode non interactif le raccourci n'a plus d'interet.

## Copie de travail

Le repertoire d'installation de reference reste dans `<projet>\migration\install` ; A5PMMAJ travaille
sur une copie (`C:\divalto\migration\<BASE>\install`) : si la migration echoue, la reference est
intacte. `setup_migration_dir.py --work-copy` fait le `robocopy /MIR` ; le refaire avant chaque
lancement (idempotent, 2 s quand rien n'a change).

## Scripts du cheminement et pack local

A5PMMAJ cherche les scripts de `installationSql.txt` dans les implicites. Si le pack local n'est pas
exactement celui du repertoire d'installation (ex. repertoire d'un fix 4, pack sans fix), des scripts
manquent : `setup_migration_dir.py --versions ... --objets-dir ...` les liste. Choisir : installer
le pack du fix, ou repartir d'un repertoire d'installation du meme niveau que le pack local.

## FHSQL en service = jonction vers le depot ?

Sur un poste d'integration, `C:\divalto\<BASE>` est souvent une **jonction NTFS** vers
`<projet>\FHSQL\<BASE>` du depot git. La migration modifie alors des fichiers versionnes
(dictionnaires standard copies par A5PMMAJ, `fhsql.dhfi/.dhfd`). C'est voulu (le FHSQL migre fait
partie du projet), mais `FHSQL_depart` devient le seul etat de depart hors git :
`setup_migration_dir.py` le signale.
