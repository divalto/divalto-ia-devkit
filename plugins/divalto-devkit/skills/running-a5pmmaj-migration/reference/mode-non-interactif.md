# Mode non interactif d'A5PMMAJ_SQL

Le programme `a5pmmaj_sql.dhop` (pack ERP, livre compile) possede un mode "ligne de commande"
que la documentation ne decrit pas, present dans tous les packs depuis X.2b (212c). Ce qui suit
a ete verifie par deux essais a blanc puis par une migration reelle.

## Declenchement

Au demarrage, le programme lit la variable d'environnement `MIGRATION_BASE` :

- vide : mode ecran habituel ;
- renseignee : mode non interactif. Aucun ecran, aucune confirmation, le programme se termine
  seul et le journal est ecrit normalement.

## Variables

| Variable | Obligatoire | Valeur | Exemple |
|----------|-------------|--------|---------|
| `MIGRATION_BASE` | oui | nom de la base SQL telle que declaree dans Harmony (`xlib.txt`) | `MA_BASE` |
| `MIGRATION_VERSION` | oui | **numero de pack** pour une cible X.10 et plus (`220`, `221`, `222`, `223`), libelle de version avant (`x.9`, `x.2b`, `7.5a`, minuscules pour `x.`) | `223` |
| `MIGRATION_DICO` | oui | dossier des nouveaux dictionnaires = repertoire d'installation (`...\erpdivalto`), chemin **Harmony**, sans slash final | `/divalto/migration/MA_BASE/install/erpdivalto` |
| `MIGRATION_PARAM` | oui | dossier contenant `installationSql.txt` (le meme) | idem |
| `MIGRATION_SURCHARGE` | non | dossier des dictionnaires de surcharge (cas a : A5PMMAJ fusionne lui-meme sous `<dossier>\_a5pmmajsql\versionxNN`) ; vide si les surcharges sont deja dans les dossiers de version (cas b) | vide |

Si l'une des quatre premieres est vide, le journal recoit "Erreur durant la recuperation des
variables d'environnement: ..." et le programme se termine sans rien faire.

En mode non interactif, "Continuer apres une erreur de script ou d'import de donnees" est **force
a Oui** : un script en erreur est journalise et la migration continue ; seule une synchronisation
en echec arrete la migration (statut "Il y a eu des erreurs lors de la migration").

## Pourquoi `223` et pas `x.13`

Le programme compare la version courante (lue dans le FHSQL, ex. `X.5`) et la cible comme des
chaines : avec deux libelles, `X.5` passe apres `x.13`, d'ou "Vous devez migrer vers une version
superieure a la version actuelle". Avec le numero de pack, la comparaison passe. A partir de X.10,
l'ecran propose d'ailleurs les cibles par leur pack.

## Transmission des variables

Xwpf lance le runtime DIVA par le service terminal du poste ; les variables posees dans le
processus qui lance `Xwpf.exe -program "a5pmmaj_sql.dhop"` arrivent bien au programme (verifie).
Lancer depuis **PowerShell** ou cmd : Git Bash (MSYS) reecrit un argument commencant par `/` en
`C:/Users/.../Git/...`.

## Fichier `a5pmmaj_sql.txt`

Apres les variables, le programme cherche un fichier `a5pmmaj_sql.txt` dans les implicites
(format HMP : `<BaseSql>...<VersionOri>...<VersionFinale>...<DicoRep>...<DicoSpeRep>...<ParamRep>...`).
S'il existe, ses valeurs **remplacent** celles des variables. Utile pour preremplir l'ecran en mode
interactif ; a bannir des implicites en mode non interactif (`check_workstation.py --prelaunch`).

## Boites modales possibles

Le programme affiche ses messages en boites de dialogue, y compris en non interactif : une boite
peut bloquer le programme :

| Situation | Boite | Suite |
|-----------|-------|-------|
| synchro abandonnee (code 2) | "Synchronisation abandonnee" | migration abandonnee |
| synchro code 4 | aucune (journal "===> Erreur lors de la synchronisation") | migration arretee |
| synchro autre code (3, ...) | "Erreur code N lors de la synchronisation vers ..." | migration arretee apres fermeture |
| fichier ou repertoire absent, "Controle Version et pack incorrecte" | boite d'erreur | programme bloque |
| erreur runtime (ex. FHSQL absent) | boite "Erreur - Tache N" de Divalto | programme bloque |
| surcharges incompatibles (seulement si `MIGRATION_SURCHARGE` renseigne) | boite + tableau d'erreurs | programme bloque |

`run_a5pmmaj.py` detecte ces boites (classe `#32770` des processus Xwpf / xRtDiva apparus apres le
lancement), journalise leur texte et les ferme avec `--close-dialogs` (`WM_CLOSE`), ce qui laisse
le programme terminer proprement (journal complet, processus fermes).

## Programmes lances par A5PMMAJ

- `xpsqlsynchro.dhop` pour chaque version : une seconde fenetre Xwpf "Synchronisation du schema SQL" s'ouvre
  et se ferme seule. Son journal : `<DivaltoLog>\DhOdbcConfigSql.log`.
- les scripts `.sql` et programmes DIVA listes dans `installationSql.txt` (cherches dans les
  implicites : `scripts_std` d'abord, puis `objets` du pack), puis la mise a niveau de la
  compatibilite SQL (depuis X.11).
- apres chaque synchro, `xpsqlsynchro` genere des XML pour le module REST (traces dans
  `ferror.log`) meme avec `NoRunREST=1` : l'option empeche l'ouverture du module, pas la
  generation ; sans effet sur la migration.
