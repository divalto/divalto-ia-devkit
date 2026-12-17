---
name: running-a5pmmaj-migration
description: >
  A utiliser quand un integrateur veut lancer la migration de la base Divalto avec A5PMMAJ_SQL
  (ex. X.5 -> X.13) une fois le repertoire d'installation prepare : "lancer A5PMMAJ", "migrer la
  base avec a5pmmaj_sql", "preparer le repertoire de migration", "verifier le poste avant la
  migration", "suivre la migration", "relancer apres une erreur de synchro", "remettre le FHSQL de
  depart", MIGRATION_BASE, "Erreur code 3 lors de la synchronisation", "Vous devez migrer vers une
  version superieure". | Constitue le repertoire de migration (FHSQL de depart, scripts_std,
  implicites, empreinte de la base), controle le poste par commande (recuperation, DSN, xlib.txt,
  CONNECT, REST, reseau), lance A5PMMAJ_SQL en mode non interactif (pack cible 223 et non x.13),
  suit le journal, fait le bilan, sauvegarde la base migree, remet le FHSQL de depart apres un
  echec de synchro et guide la post-migration. Ne prepare pas le repertoire d'installation (voir
  preparing-a5pmmaj-install).
---

# running-a5pmmaj-migration

Etapes "repertoire de migration", "parametrages complementaires" et "lancement de la migration" de
la migration de base Divalto. `<skill>` = dossier de base de ce skill (indique au chargement).
Rejoue de bout en bout sur un projet reel :
base de 4,6 Go, 8 versions (X.6 a X.13), 8 synchronisations et 510 scripts en 30 minutes, apres un
premier lancement interrompu par une coupure reseau et une remise a l'etat de depart.

## Contenu

- [Le probleme](#le-probleme)
- [Prerequis](#prerequis)
- [Parametres a collecter](#parametres-a-collecter)
- [Workflow](#workflow)
- [Scripts disponibles](#scripts-disponibles)
- [Pieges](#pieges)
- [Limites connues](#limites-connues)
- [References](#references)
- [Voir aussi](#voir-aussi)

## Le probleme

A5PMMAJ_SQL migre la base version par version (synchronisation XPSQL puis scripts du pack), a
partir du repertoire d'installation. La procedure le decrit comme un ecran a renseigner et a surveiller
pendant une demi-heure a plusieurs heures. En realite le programme a un mode **non interactif**
pilote par cinq variables d'environnement (que la documentation ne decrit pas), il ecrit un journal exploitable, et
tout ce qui l'entoure (implicites, DSN, FHSQL de depart, sauvegarde) se fait par commande. Ce
skill enchaine le tout avec des checkpoints la ou une decision engage la base : lancement,
correctifs du poste, sauvegarde, remise a l'etat de depart.

Ce que l'experience reelle a appris et que la procedure ne dit pas : la version cible se donne en
**numero de pack** (`223`), le journal se tait plusieurs minutes pendant une synchro (ce n'est
pas un blocage), une boite modale peut quand meme apparaitre (le pilote la ferme), et apres un
echec de synchro on ne reprend pas au milieu : base et FHSQL de depart, puis migration complete.

## Prerequis

- Repertoire d'installation prepare et controle (`preparing-a5pmmaj-install`) : dossiers
  `Version<V>` avec surcharges et dictionnaires specifiques, `installationSql.txt`.
- Pack de la version finale installe sur le poste (`sources`, `objets`, `fichiers`) : A5PMMAJ lit
  les scripts dans `objets` du pack via les implicites.
- Base a migrer montee sur une instance SQL Server accessible en authentification Windows
  (role `sysadmin` conseille), FHSQL de la base en service sur le poste (`C:\divalto\<BASE>`).
- Harmony sur le poste (`C:\divalto\sys\Xwpf.exe`, services DhsXlanServer et DhsTerminalServer),
  Python 3 (`py`), PowerShell 5.1.
- Une **sauvegarde de la base de depart** (`.bak` ou archive des MDF/LDF) et son emplacement :
  sans elle, un echec de synchro coute une nouvelle recuperation chez le client.
- Lecture du FHSQL (versions, chaine CONNECT) par `scripts/read_isam.py`, copie embarquee de celui
  de `reading-isam-files` : elle charge `DhxIsam64.dll` de Harmony (`C:\divalto\sys`).

## Parametres a collecter

| Parametre | Exemple | Comment l'obtenir |
|-----------|---------|-------------------|
| Base et instance | `MA_BASE`, `SRV\INSTANCE` | `xlib.txt`, `connexions.xml`, implicites du projet |
| Dossier FHSQL en service | `C:\divalto\MA_BASE` | implicite `//localhost/<BASE>` ; souvent une jonction vers `<projet>\FHSQL\<BASE>` |
| Repertoire d'installation prepare | `<projet>\migration\install\erpdivalto` | sortie de `preparing-a5pmmaj-install` |
| Copie de travail | `C:\divalto\migration\MA_BASE\install` | hors du projet, sur le disque du poste |
| Chemins Harmony des implicites | `/divalto/migration/MA_BASE/install/erpdivalto/`, `/specifs/<projet>/migration/scripts_std/` | racines `/divalto` et `/specifs` du poste |
| Scripts SQL corriges (`checking-sql-migration-overloads`) | `/specifs/<projet>/out/migration/sql-corriges/` | sortie de `preparing-a5pmmaj-install` (etape 2 bis) ; absent si aucun script n'avait a etre corrige |
| Pack final et dossier `objets` | `v2026_erpX13_sp223c`, `<racine Harmony>\Objets\v2026_erpX13_sp223c` | implicites du projet cible |
| Cheminement | `X6,X7,X8,X9,X10,X11,X12,X13` | `migration_path.py` du skill de preparation |
| Pack cible (MIGRATION_VERSION) | `223` | en-tete `<VERSIONUX>x.13<PACK>223` de `installationSql.txt` ; libelle (`x.9`) avant X.10 |
| DSN attendu | `MA_BASE` ou `IMPLTMP` | pratique du poste |
| Sauvegarde de depart | `D:\Backup\<client>\MA_BASE.bak` ou `<client>_x5.7z` | fournie par l'integrateur |

> CHECKPOINT 1 -- Faire valider ces parametres et la presence de la sauvegarde de depart avant
> d'ecrire quoi que ce soit. Le pack cible en libelle (`x.13`) est refuse par le programme.

## Workflow

### Etape 1 -- Repertoire de migration et etat de depart

```
py "<skill>/scripts/setup_migration_dir.py" \
    --migration-dir "<projet>\migration" --base MA_BASE --fhsql-dir C:\divalto\MA_BASE \
    --install-dir "<projet>\migration\install\erpdivalto" --work-copy C:\divalto\migration\MA_BASE\install \
    --impl-install /divalto/migration/MA_BASE/install/erpdivalto/ --impl-scripts /specifs/<projet>/migration/scripts_std/ \
    --impl-sql-corriges /specifs/<projet>/out/migration/sql-corriges/ \
    --pack v2026_erpX13_sp223c --objets-dir "<racine>\Objets\v2026_erpX13_sp223c" \
    --versions X6,X7,X8,X9,X10,X11,X12,X13 --server SRV\INSTANCE
```

Cree `FHSQL_depart\<BASE>` (copie du FHSQL en service), `scripts_std`, `logs`, `impltmp.txt`
(7 lignes, `scripts_std` avant le pack ; 8 avec `--impl-sql-corriges` : les scripts corriges par
`checking-sql-migration-overloads`, apres `scripts_std` et avant le pack, car A5PMMAJ prend le
premier script trouve dans l'ordre des implicites), la copie de travail (`robocopy /MIR`), controle que les
scripts du cheminement existent dans `objets` du pack, et ecrit `etat_depart.json` (empreinte du
schema SQL : nombre de tables, de colonnes, sha1). Signale si le dossier FHSQL est une jonction
vers le depot. Detail : [reference/repertoire-migration.md](reference/repertoire-migration.md).

Scripts manquants = pack local different du repertoire d'installation (fix absent) : choisir
d'installer le pack ou de repartir d'un repertoire d'installation du meme niveau.

### Etape 2 -- Controles du poste

```
py "<skill>/scripts/check_workstation.py" --server SRV\INSTANCE --base MA_BASE --fhsql-dir C:\divalto\MA_BASE --dsn MA_BASE
```

Un verdict par point de controle, avec la commande corrective : recuperation SIMPLE, DSN 32 et 64 bits
pointant sur la base, base dans `xlib.txt`, chaine CONNECT du FHSQL (DSN et base), `NoRunREST=1`,
sessions SQL, espace libre. Rien n'est modifie. Detail :
[reference/poste-et-xpsql.md](reference/poste-et-xpsql.md).

> CHECKPOINT 2 -- Presenter les KO et leurs correctifs ; les appliquer seulement apres accord
> (`ALTER DATABASE`, `Add-OdbcDsn`, `reg add`, ecran Parametrage > Serveurs ou Audit XPSQL).

### Etape 3 -- Activation et prelancement

```
py "<skill>/scripts/activate_implicites.py" --migration-dir "<projet>\migration" --activate
py "<skill>/scripts/check_workstation.py" ... --prelaunch --install-dir C:\divalto\migration\MA_BASE\install\erpdivalto --migration-dir "<projet>\migration"
```

L'activation sauvegarde `C:\divalto\sys\impltmp.txt` dans `migration\impltmp_sys_avant_migration.txt`
puis le remplace. Le prelancement ajoute : secteur, carte reseau (filaire de preference), aucun
processus Xwpf/xRtDiva/xwin7, aucun `a5pmmaj_sql.txt` dans les implicites, implicites actifs,
empreinte du schema = `etat_depart.json`. Avant une relance, refaire la copie de travail
(`setup_migration_dir.py` est idempotent).

> CHECKPOINT 3 -- Go explicite avec la commande exacte, le pack cible et les resultats du
> prelancement. Rappeler le retour arriere : sauvegarde de depart + `FHSQL_depart`.

### Etape 4 -- Lancement non interactif et suivi

Depuis **PowerShell** (pas Git Bash, qui reecrit les chemins Harmony) :

```
py "<skill>/scripts/run_a5pmmaj.py" --base MA_BASE --version 223 \
    --dico /divalto/migration/MA_BASE/install/erpdivalto --close-dialogs --interval 60 \
    --copy-to "<projet>\migration\logs"
```

Pose `MIGRATION_*`, lance `Xwpf.exe -program "a5pmmaj_sql.dhop"`, affiche le journal toutes les
60 s, detecte les boites modales des processus Xwpf/xRtDiva nes du lancement (texte journalise
dans `dialogs_<horodatage>.log`, fermees par `WM_CLOSE`), attend la fin du programme, copie le
journal. Code retour 0 = "Migration terminee avec succes". Lancer en arriere-plan et surveiller
avec `watch_a5pmmaj.py --follow` ou un `tail` filtre du journal. Mode et variables :
[reference/mode-non-interactif.md](reference/mode-non-interactif.md).

Pendant une synchronisation le journal ne bouge pas (1 a 7 min) : regarder `DhOdbcConfigSql.log`,
la fenetre "Synchronisation du schema SQL" ou `sys.dm_exec_requests` avant de conclure a un
blocage. Journal, durees et signaux :
[reference/journal-a5pmmaj.md](reference/journal-a5pmmaj.md).

"Continuer apres une erreur" est force : un script en erreur n'arrete pas la migration ; une
synchro en echec si. Un script KO se corrige dans `scripts_std` (meme nom de fichier) : il sera
pris a la place de celui du pack au prochain lancement.

### Etape 5 -- Bilan, sauvegarde, remise en etat du poste

```
py "<skill>/scripts/watch_a5pmmaj.py" --file "<journal>"
py "<skill>/scripts/compare_fhsql.py" --before "<projet>\migration\FHSQL_depart\MA_BASE" --after C:\divalto\MA_BASE
py "<skill>/scripts/check_workstation.py" ... --post
```

Attendu : etat TERMINEE AVEC SUCCES, 0 script KO ; FHSQL : nouveaux DHFI standard presents, aucun
disparu, fichiers specifiques conserves avec leur version, standard au pack cible ; base : tables
`oldcolumns` / `_old` (copies XPSQL) a nettoyer en post-migration. Transmettre la vigilance
donnees du skill de preparation (colonnes specifiques reprises par le standard) a la post-migration.

> CHECKPOINT 4 -- Sauvegarde de la base migree et du FHSQL (chemin du `.bak` vu par le serveur) :

```
py "<skill>/scripts/backup_migrated.py" --server SRV\INSTANCE --base MA_BASE --backup-path D:\Backup\MA_BASE_x13.bak \
    --fhsql-dir C:\divalto\MA_BASE --migration-dir "<projet>\migration" --label x13_apres_migration
py "<skill>/scripts/activate_implicites.py" --migration-dir "<projet>\migration" --restore
```

### Etape 6 -- Echec de synchronisation : remise a l'etat de depart

Diagnostiquer d'abord ([reference/remise-etat-depart.md](reference/remise-etat-depart.md)) :
requete en echec et code ODBC dans `DhOdbcConfigSql.log`, boites dans `ferror.log`, evenements
Windows a la meme minute (alimentation, reseau). Puis :

```
py "<skill>/scripts/reset_fhsql.py" --migration-dir "<projet>\migration" --base MA_BASE --fhsql-dir C:\divalto\MA_BASE --server SRV\INSTANCE
```

Copie le FHSQL courant (analyse), remet `FHSQL_depart`, verifie par MD5, puis compare l'empreinte
de la base a `etat_depart.json`. "Base a l'etat de depart : NON" = l'integrateur restaure la base
(`.bak` : RESTORE WITH REPLACE ; archive MDF/LDF : detacher, remplacer les fichiers sur le
serveur, rattacher), le skill ne le fait pas a sa place.

> CHECKPOINT 5 -- Ne relancer (etape 3) qu'avec la base restauree confirmee par l'empreinte, la
> cause corrigee, et la copie de travail refaite.

### Etape 7 -- Post-migration

Detail et ordre dans [reference/post-migration.md](reference/post-migration.md).

```
py "<skill>/scripts/compare_fhsql.py" --before "<migration>\FHSQL_depart\MA_BASE" --after C:\divalto\MA_BASE --pack 223
py "<skill>/scripts/post_cleanup.py" --server SRV\INSTANCE --base MA_BASE --post-dir "<projet>\migration\post"
py "<skill>/scripts/post_units_check.py" --server SRV\INSTANCE --base MA_BASE --post-dir "<projet>\migration\post"
```

- `--pack` : un fichier du **specifique** qui n'est pas au pack cible n'a pas ete migre (variante
  incomplete : `[CHAMPL]`, `Versionbase`) ; corriger la variante avec `align_spe_dictionary.py`
  du skill de preparation et refaire la migration complete.
- objets metiers : programme `a5p9chk.dhop` depuis le menu de l'ERP (implicites de migration actifs, `Xwpf.exe` sans argument, pas `-program`), script
  genere a enregistrer dans `migration\post` puis a executer sur la base ; seconde passe SPE
  apres creation des objets metiers specifiques.
- nettoyage : `post_cleanup.py` ecrit `01_drop_tables_copies_xpsql.sql` et `02_reduire_journal.sql`
  puis les execute avec `--apply` (refuse sans sauvegarde complete dans `msdb`) ; nouvelle
  sauvegarde apres.
- cible X.12 et plus : `post_units_check.py` (articles geres en stock sans unite, regle de
  l'objet metier, gabarit `03_unites_reference.sql` a completer avec le client) ; opportunites
  `PRJAV` a regarder.

> CHECKPOINT 6 -- Chaque script SQL de post-migration s'execute apres relecture et accord
> (suppression de tables, mise a jour d'articles) ; l'unite par defaut par dossier est une
> decision client.

### Sorties a transmettre

- Journal(s) de migration et bilan (versions, scripts, duree), `scripts_std` corriges, scripts
  de `migration\post` (nettoyage, unites, objets metiers) et leur etat (executes ou en attente).
- Sauvegarde de la base migree (`.bak`) et FHSQL migre (`FHSQL_<label>`).
- Vigilance donnees et tables `oldcolumns` / `_old` pour la post-migration.

## Scripts disponibles

| Script | Role | Entrees | Sortie |
|--------|------|---------|--------|
| `scripts/setup_migration_dir.py` | repertoire de migration, implicites, copie de travail, scripts du cheminement, empreinte | `--migration-dir --base --fhsql-dir --install-dir --impl-install --impl-scripts --pack` [`--impl-sql-corriges --work-copy --objets-dir --versions --server --refresh-fhsql --dry-run --json`] | actions, avertissements ; code 1 si scripts manquants |
| `scripts/check_workstation.py` | controles du poste, prelancement, bilan post-migration | `--server --base --fhsql-dir` [`--dsn --sys-dir --prelaunch --post --install-dir --migration-dir --json`] | OK/KO/WARN + correctif ; code 1 si KO |
| `scripts/activate_implicites.py` | implicites de migration dans `sys` : activer / restaurer / etat | `--migration-dir` + `--activate` ou `--restore` ou `--status` [`--sys-dir --dry-run`] | etat |
| `scripts/run_a5pmmaj.py` | lancement non interactif, suivi, boites modales, copie du journal | `--base --version --dico` [`--param --surcharge --close-dialogs --interval --copy-to --sys-dir --log-dir --dry-run`] | journal resume ; code 0 si succes |
| `scripts/watch_a5pmmaj.py` | etat d'un journal, suivi `--follow` | [`--file --log-dir --follow --interval --json`] | resume / JSON ; code 0 si succes |
| `scripts/compare_fhsql.py` | declarations Afsql avant / apres (nouveaux, disparus, specifiques, versions), fichiers hors pack cible | `--before --after` [`--pack --read-isam --max --expect-identical --json`] | rapport ; code 1 si disparus |
| `scripts/post_cleanup.py` | tables de copie XPSQL et journal LDF : inventaire, scripts SQL, execution | `--server --base --post-dir` [`--log-target-mo --apply --ignore-backup`] | scripts ; code 1 si nettoyage a faire |
| `scripts/post_units_check.py` | unites de reference X.12+ : etat des lieux, gabarit SQL de reprise | `--server --base --post-dir` [`--json`] | gabarit ; code 1 si articles a traiter |
| `scripts/reset_fhsql.py` | remise du FHSQL de depart + verification de l'empreinte de la base | `--migration-dir --base --fhsql-dir` [`--server --dry-run`] | code 1 si base a restaurer |
| `scripts/backup_migrated.py` | BACKUP DATABASE (compression, checksum, verify) + copie du FHSQL | `--server --base --backup-path --fhsql-dir --migration-dir` [`--label --no-verify --dry-run`] | tailles |
| `scripts/read_isam.py` | copie embarquee de `read_isam.py` (`reading-isam-files`) : lecture du FHSQL par `DhxIsam64.dll` | (appele par `check_workstation.py` et `compare_fhsql.py`) | JSON |
| `scripts/sqlhelper.py` | requetes SQL par PowerShell + SqlClient (aucune dependance Python), empreinte du schema | `--server --base --sql` | JSON |
| `tests/test_scripts.py`, `tests/test_post.py` | 15 tests sans SQL ni Xwpf (journal, implicites et scripts SQL corriges, scripts, FHSQL, empreinte, variables, lecture du FHSQL par la copie embarquee de `read_isam.py` ; nettoyage, unites de reference, fichiers hors pack) | `py tests/<fichier>.py` | |

Une seule migration a la fois sur un poste : A5PMMAJ, XPSQL et les scripts se partagent la base
et `impltmp.txt`.

## Pieges

- **`MIGRATION_VERSION=x.13` refuse** ("version superieure a la version actuelle") : donner le
  pack (`223`) a partir de X.10.
- **Git Bash reecrit `/divalto/...`** en `C:/Users/.../Git/divalto/...` : lancer depuis PowerShell.
- **Le journal se tait pendant une synchro** : jusqu'a 7 min sur une grosse version ; verifier
  `DhOdbcConfigSql.log` avant de tuer quoi que ce soit.
- **Coupure reseau = synchro perdue** (`08S01` / `10053`, transaction annulee) : portable sur
  secteur et filaire ; un changement de source d'alimentation reinitialise le Wi-Fi.
- **Reprise depuis le FHSQL intermediaire** : A5PMMAJ le propose, on ne le fait pas ;
  restaurer base et FHSQL de depart, relancer tout.
- **`a5pmmaj_sql.txt` dans les implicites** prend le pas sur les variables.
- **FHSQL en service = jonction vers le depot** : la migration (et la remise a l'etat de depart)
  modifient des fichiers versionnes ; `FHSQL_depart` est la reference hors git.
- **Ne jamais deposer un dictionnaire modifie dans le dossier FHSQL en service** : ce dossier est
  l'image du schema SQL, c'est XPSQL qui y copie le nouveau dictionnaire a la fin d'une synchro
  reussie. Un `.dhsd` depose a la main desynchronise la base de ses dictionnaires et prive XPSQL
  de sa reference "ancien dictionnaire". Le nouveau dictionnaire (standard, surcharge, specifique
  aligne) se place dans un dossier de version ou `migration\surcharges\` et se donne a XPSQL /
  A5PMMAJ comme "nouveau dossier des dictionnaires". Seule ecriture manuelle admise :
  `reset_fhsql.py` (instantane complet `FHSQL_depart` avec la base restauree).
- **Un dictionnaire specifique place dans les dossiers de version n'est migre que s'il a
  reellement change** : Nature du champ, mais aussi sa decomposition `[CHAMPL]` (colonnes SQL)
  et `Versionbase=` des `[BASE]` touches (valeur du pack, ex. `223`). Si la preparation (skill
  `preparing-a5pmmaj-install`, etape 9, `align_spe_dictionary.py`) a oublie l'un des
  trois, A5PMMAJ ne voit rien a faire et la table du specifique reste en l'etat (constate : `FT`
  sans `ARTIND`). Le controle de fin (`compare_fhsql.py`) doit montrer les fichiers du specifique
  au pack cible ; sinon, corriger la variante et refaire la migration depuis la base de depart.
- **`read_isam.py --max`** tronque sans le dire : `compare_fhsql.py` lit avec 5000 et refuse un
  resultat qui atteint la limite.
- **`NoRunREST=1` n'empeche pas la generation des XML REST** apres chaque synchro (lignes dans
  `ferror.log`) : sans effet, ne pas s'en inquieter.
- **Processus Xwpf/xRtDiva supplementaires** pendant la migration (synchro, programmes lances) :
  ils disparaissent a la fin ; ne pas les tuer.
- **`NoRunREST` en WARN "non lisible"** : le Python du Store voit un registre HKCU virtualise ;
  verifier la cle avec `reg query` dans PowerShell (reference/poste-et-xpsql.md).

## Limites connues

- La restauration de la base de depart n'est pas scriptee (elle reste a l'integrateur,
  sous checkpoint) ; le skill verifie seulement l'empreinte du schema.
- Les correctifs du poste (DSN, recuperation, REST) sont proposes, pas appliques ; la declaration
  Harmony et l'audit XPSQL restent des ecrans.
- Le controle des scripts suppose un dossier `objets` plat (cas du pack) ; `scripts_std` n'est
  pas verifie contre `installationSql.txt`.
- Mode non interactif observe depuis le pack 212c (X.2b) ; non teste sur une base BI
  (`MAJSQL.BaseBI` reste a Non) ni avec `MIGRATION_SURCHARGE` renseigne (cas a).
- Le programme des objets metiers (`a5p9chk.dhop`) n'a pas de mode batch : marche a suivre a
  l'ecran seulement ; l'execution du script genere sur la base n'est pas encore scriptee.
- `post_units_check.py` ne decide pas l'unite (decision client) ; les articles `STCOD` autre que
  1 ou 2 sont seulement signales.
- Les lignes `===> Erreur` d'un programme DIVA lance par `installationSql.txt` sont comptees comme
  scripts KO ; les erreurs d'import de donnees (generation 7.x) ne sont pas distinguees.

## References

- [reference/mode-non-interactif.md](reference/mode-non-interactif.md) : variables, pack cible,
  transmission par Xwpf, `a5pmmaj_sql.txt`, boites modales, programmes lances.
- [reference/journal-a5pmmaj.md](reference/journal-a5pmmaj.md) : fichiers, format, silence pendant
  les synchros, durees, bilan.
- [reference/poste-et-xpsql.md](reference/poste-et-xpsql.md) : chaque point de controle avec son
  stockage, son controle et son correctif ; controles prelancement.
- [reference/repertoire-migration.md](reference/repertoire-migration.md) : arborescence, implicites,
  copie de travail, scripts du cheminement, jonction.
- [reference/remise-etat-depart.md](reference/remise-etat-depart.md) : regle, diagnostic, FHSQL,
  base (`.bak` ou MDF/LDF), relance.
- [reference/post-migration.md](reference/post-migration.md) : ordre des actions, controle des
  specifiques, programme des objets metiers, nettoyage, unites de reference, opportunites,
  vigilance donnees.
- `reference/structures/` : structures `Afsql`, `Bfsql`, `Cfsql` du FHSQL pour `reading-isam-files`.
- Doc Confluence "Outil de migration A5PMMAJ_SQL" (espace PAI, pageId 228847020).

## Voir aussi

- `preparing-a5pmmaj-install` : repertoire d'installation, cheminement, surcharges,
  cannibalisations, dictionnaires specifiques (etape precedente).
- `checking-sql-migration-overloads` : scripts du pack corriges pour la zone u, lance par
  `preparing-a5pmmaj-install` ; ses copies restent dans `out\migration\sql-corriges\` et sont prises
  par A5PMMAJ via les implicites (`--impl-sql-corriges`).
- `reading-isam-files` (devkit) : lecture du FHSQL ; `querying-client-sql` (devkit) : requetes sur
  la base migree en post-migration.
