# Journal d'A5PMMAJ_SQL et suivi d'une migration

## Fichiers

| Fichier | Contenu |
|---------|---------|
| `C:\divalto\DivaltoLog\a5pmmaj_sql_AAAAMMJJhhmmss.log` | journal de la migration (un par lancement, meme sans migration) |
| `C:\divalto\DivaltoLog\DhOdbcConfigSql.log` | journal XPSQL : chaque requete DDL, `*** Fichier <table>`, erreurs ODBC (`*** _ERREUR`) |
| `C:\divalto\DivaltoLog\ferror.log` | erreurs runtime (boites "Erreur - Tache N"), traces REST et rechargement FHSQL de `xpsqlsynchro` |
| journal des evenements Windows (Systeme) | causes environnementales : alimentation (Kernel-Power 105), reseau |

## Format du journal

Lignes `JJ/MM/AAAA hh:mm:ss <message>` (cp1252). Sequence d'une migration reussie :

```
*** Debut du programme de migration ***
Initialisations
*** Nouvelle migration ***
Migration d'une version X.5  vers une version 223
Chemin du dossier des dictionnaires actuels : /divalto/MA_BASE/
Chemin du dossier des nouveaux dictionnaires : /divalto/migration/MA_BASE/install/erpdivalto
Chemin du dossier contenant le fichier parametre pour les scripts (InstallationSql.txt) : ...
Base BI : Non
Chargement du fichier parametre .../installationSql.txt
Synchronisation reussie vers .../versionx6
Script /objets/<pack>/xx.sql execute avec succes        (ligne doublee, une fois par script)
...
mise a niveau de la compatibilite SQL execute avec succes   (depuis X.11, chaque version)
Synchronisation reussie vers .../versionx7
...
Migration terminee avec succes
*** Fin du programme de migration ***
```

Lignes d'echec : `===> Erreur code N lors de la synchronisation vers ...`, `===> Il y a eu des
erreurs lors de la migration`, `===> Erreur lors de l'execution du programme ...`, `Absence du
repertoire de dictionnaires : ...`, `Migration terminee avec des erreurs de scripts`.

Un journal de 3 lignes (Debut, Initialisations, Fin) = programme ouvert puis ferme sans migrer,
ou variables `MIGRATION_*` incompletes (une ligne d'erreur en plus).

## Ce que `watch_a5pmmaj.py` en tire

`de`, `vers`, chemins, `synchros_ok` (dans l'ordre), `synchros_ko`, `scripts_ok` (ligne doublee
comptee une fois), `scripts_ko`, `compatibilite_ok`, `termine`, `succes`, derniere ligne, etat :
`EN COURS`, `TERMINEE AVEC SUCCES`, `TERMINEE AVEC ERREURS`, `PROGRAMME FERME SANS LANCER DE MIGRATION`.

## Le journal se tait pendant une synchro : normal

Le journal n'est ecrit qu'aux evenements. Pendant une synchronisation (analyse des dictionnaires
puis DDL), il ne bouge pas : 1 a 2 min pour une petite version, 4 a 7 min pour X.7, X.9, X.12
sur une base de 5 Go. Pour savoir si ca avance sans rien toucher :

- `DhOdbcConfigSql.log` : sa date de modification avance et les lignes `*** Fichier <table>`
  defilent ; une ligne `*** _ERREUR` signale le probleme ;
- `sys.dm_exec_requests` sur la base : une requete DDL en cours (pas toujours : les requetes sont
  courtes) ;
- la fenetre "Synchronisation du schema SQL - Serveur : <base> - Chemin dicos : .../versionxNN"
  (titre = version en cours) ;
- `run_a5pmmaj.py` : aucune ligne `BOITE` = aucune boite modale.

## Ordres de grandeur observes (base 4,6 Go, 1193 tables, 8 versions X.6 a X.13)

| Etape | Duree |
|-------|-------|
| synchro X.6, X.8, X.10, X.11, X.13 | 1 a 3 min chacune |
| synchro X.7, X.9 | 3 a 5 min |
| synchro X.12 | 7 min |
| scripts d'une version (40 a 80) | 1 a 2 min |
| migration complete | 30 min |

## Bilan de fin

`watch_a5pmmaj.py` (etat, compteurs) ; `compare_fhsql.py` (declarations avant / apres : nouveaux
DHFI standard, aucun disparu, specifiques conserves, versions au pack cible) ;
`check_workstation.py --post` (tables, `oldcolumns` et `_old` a nettoyer, sessions). Les
copies `oldcolumns` sont faites par XPSQL a chaque changement de colonne : elles se nettoient en
post-migration (doc "scripts de nettoyage"), pas avant la sauvegarde.
