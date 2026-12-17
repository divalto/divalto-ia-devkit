# Poste de migration : prerequis et controles par commande

La procedure de migration decrit des ecrans (Administrateur ODBC,
Parametrage > Serveurs, Audit XPSQL, Options REST). Chaque point a un equivalent verifiable ou
pilotable par commande ; `check_workstation.py` les enchaine et ne modifie rien.

| Point de controle | Ou c'est stocke | Controle | Correctif (sous checkpoint) |
|-----------------|-----------------|----------|------------------------------|
| Mode de recuperation Simple | `sys.databases.recovery_model_desc` | SqlClient (`sqlhelper.py`) | `ALTER DATABASE [<BASE>] SET RECOVERY SIMPLE` |
| DSN ODBC 32 et 64 bits | registre `HKCU` ou `HKLM\Software\ODBC\ODBC.INI\<DSN>` (vue 64 bits et `WOW6432Node` pour 32 bits) | `read_dsn` : serveur, base, pilote | `Add-OdbcDsn -Name <DSN> -DsnType System -Platform 32-bit/64-bit -DriverName "ODBC Driver 17 for SQL Server" -SetPropertyValue @("Server=<SERVEUR>", "Database=<BASE>", "Trusted_Connection=Yes")` |
| Base declaree dans Harmony (Parametrage > Serveurs) | `C:\divalto\sys\xlib.txt` (une ligne par base) | ligne contenant le nom de la base | ecran Parametrage > Serveurs (pas de pilotage connu) |
| Audit XPSQL (chaine de connexion) | enregistrement `CONNECT` (table `Bfsql`, cle `C`) de `fhsql.dhfi` du FHSQL en service | `reading-isam-files` (devkit) + `structures/structure_fhsql_bfsql.json` ; on ne lit que `DSN=` et `DATABASE=` | XPSQL > Audit par fichier, case "appeler la boite de dialogue SQL pour changer de source" |
| Option "ne pas lancer le module REST" | `HKCU\Software\Divalto\divalto.ini\xpsqlsynchro\NoRunREST` = `1` (chaine) | `read_norunrest` | `reg add "HKCU\Software\Divalto\divalto.ini\xpsqlsynchro" /v NoRunREST /t REG_SZ /d 1 /f` |

Notes :

- Le pilote "SQL Server Native Client 11.0" cite par la procedure n'existe plus sur un poste recent ;
  "ODBC Driver 17 for SQL Server" convient (constate en migration reelle).
- Un DSN **utilisateur** generique (meme nom que la connexion ADO.NET de `connexions.xml`)
  rebascule a chaque base fonctionne aussi bien qu'un DSN systeme nomme comme la base : le skill
  verifie qu'un DSN (`--dsn`) pointe sur la bonne base, il n'impose pas le nom.
- `sqlcmd` peut ne pas resoudre une instance nommee depuis le poste ; `System.Data.SqlClient`
  (authentification Windows) y arrive : c'est ce qu'utilise `sqlhelper.py`.
- Erreur signalee par la procedure "Impossible de se connecter a la base" : l'utilisateur du service XLAN
  (`DhsXlanServer`) doit exister dans l'instance SQL avec le role `sysadmin`.
- **Registre virtualise** : un Python installe par le gestionnaire du Microsoft Store (`py` ->
  `AppData\Local\Python\pythoncore-*`) voit une vue HKCU qui peut ignorer une cle creee ensuite
  depuis PowerShell (`reg add`) ; `reg query` lance depuis ce Python echoue aussi. Le controle
  `NoRunREST` passe alors en WARN : verifier la cle dans PowerShell (`reg query ...`). Les cles
  ODBC existantes de longue date se lisent normalement.

## Controles prelancement (`--prelaunch`)

Ajoutes parce qu'ils ont fait echouer une migration reelle ou l'auraient fait :

- **secteur** (`Win32_Battery.BatteryStatus = 2`) et **reseau filaire** : un changement de source
  d'alimentation du portable a reinitialise le Wi-Fi en pleine synchro X.12 (ODBC `08S01` /
  `10053`, transaction annulee, migration arretee, base a restaurer) ;
- **aucun processus Xwpf / xRtDiva / xwin7** : A5PMMAJ et XPSQL veulent la base pour eux ;
- **aucune session SQL** sur la base (`sys.dm_exec_sessions`) ;
- **aucun `a5pmmaj_sql.txt`** dans `sys`, le FHSQL en service ou le repertoire d'installation :
  il prendrait le pas sur les variables `MIGRATION_*` ;
- **implicites de migration actifs** (`activate_implicites.py --status`) ;
- **espace libre** sur le volume des fichiers de la base (3 fois la taille des donnees est un
  minimum confortable : copies `oldcolumns`, journal de transactions des synchros) ;
- avec `--migration-dir` : **empreinte du schema = `etat_depart.json`** (base pas deja modifiee
  par un essai precedent).
