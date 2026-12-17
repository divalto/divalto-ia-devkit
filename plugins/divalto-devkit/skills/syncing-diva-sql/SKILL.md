---
name: syncing-diva-sql
description: >
  Synchronise la base SQL Server a partir des dictionnaires compiles via xwin7 synchroauto.
  Verifie les preconditions AVANT d'annoncer qu'une synchro est faisable en ligne de commande,
  parse le rapport et le log d'audit, qualifie le delta de schema APRES application (un
  DROP COLUMN exige alors une revue nommee, avant d'enchainer quoi que ce soit), et prouve
  EN BASE que la synchro a porte ce qu'on attendait
  (colonnes, index, perte de colonnes) ; confronte la base a ses dictionnaires et a leurs
  surcharges, table par table ou toutes d'un coup (colonnes non declarees, champs sans colonne).
  A utiliser apres une compilation buildall reussie (0 erreur) pour mettre a jour la base SQL,
  quand le collaborateur demande "synchronise la base", "fais la synchro SQL" ou "lance synchroauto",
  et quand il demande si la base est coherente avec ses dictionnaires ou ses surcharges.
---

# syncing-diva-sql

## Contenu

- Le pre-check -- avant d'annoncer qu'une synchro est faisable en CLI
- Utilisation rapide
- Workflow complet (pre-check + pre-vol + 3 etapes + preuve en base)
- Parsing du rapport
- Le delta de schema et son checkpoint
- La preuve en base, apres coup
- Scripts disponibles
- References

---

## Le pre-check -- avant d'annoncer qu'une synchro est faisable en CLI

**Ne jamais annoncer au collaborateur que la synchro est lancable en CLI avant
d'avoir passe cette liste.** Le cout de l'erreur est asymetrique, et le code de retour
de `xwin7` ne vaut pas verdict.

### Ce que `synchroauto` lance reellement

`xwin7 -action synchroauto` ne synchronise pas lui-meme : il lance
**`xpsqlautosynchro.dhop`** (repertoire systeme Divalto, `C:\divalto\sys`), qui
ping **`xpsqlsynchro.dhop`**. Si l'un des deux est absent ou ne demarre pas, la
synchro n'a pas lieu.

> Le rapport `-output` ecrit le nom du programme **avec une autre graphie** que le
> fichier sur disque (`XpslAutoSynchro.dhop` dans la ligne `[INFO]`, pour
> `xpsqlautosynchro.dhop` sur disque). Chercher le fichier sur la graphie du
> rapport ne donne rien : c'est un piege de diagnostic, pas un programme manquant.

> **Regle : TOUJOURS parser le log.** Le code de retour de `xwin7` ne vaut pas
> verdict. Seul `[TOTAL_ERRORS]N` du log fait foi -- et il ne fait foi que sur le
> deroulement (voir « Parsing du rapport »). Detail :
> [Prerequis synchronisation](reference/synchro-prerequisites.md).

### Preconditions techniques

1. **Compilation buildall reussie** : `Erreur(s)=0` dans le rapport buildall
   (voir compiling-diva-projects)
2. **Working directory** : `C:\divalto\sys` (sinon erreur code 3)
3. **Meme projet et profil** que le buildall precedent
4. Fichier `.dhpt` valide (voir managing-diva-projects) et `C:\divalto\sys\xwin7.exe`
   present
5. Script `.ps1` en ISO-8859-1 si le profil porte un accent
6. **`xpsqlautosynchro.dhop` et `xpsqlsynchro.dhop`** presents dans le repertoire
   systeme Divalto

> **`fhsqldivalto.dhfi` n'est PAS une precondition.** La documentation Divalto le fait
> deposer par l'installateur. Mesure du 2026-09-29 : sur un poste ou ce fichier est
> absent du repertoire systeme Divalto, des synchros lancees en ligne de commande
> (`synchroauto`) ont reussi.

### Preconditions fonctionnelles

Elles sont dans le **parametrage de l'ERP**. La documentation Divalto les donne (Xlan SQL,
« Synchronisation du schema de la base », pages « Description » et « Mise en oeuvre ») :

1. la **connexion a la base est configuree dans XPSQL** (base de donnees, type de base).
   `xpsqlautosynchro.dhop` porte le message « Aucune base de trouvee dans la table des
   serveurs » (releve dans l'objet) : s'il sort sur lui, chercher la base visee dans la
   table des serveurs ;
2. **seuls les fichiers dont la fiche FHSQL est valide** et dont le **numero de version
   est renseigne** sont synchronises -- les autres **ne sont pas synchronises** ;
3. les **utilisateurs doivent etre deconnectes** : la synchro ouvre les fichiers en mode
   reserve ;
4. une **sauvegarde complete de la base** avant toute synchro : sur une erreur ou une
   interruption, le dictionnaire et le schema de la base risquent d'etre incoherents.

> **CHECKPOINT** -- Presenter cette liste au collaborateur et attendre sa
> confirmation avant d'annoncer la synchro faisable en CLI. Si une precondition
> n'est pas verifiable depuis la session (parametrage ERP, utilisateurs connectes),
> le DIRE plutot que la supposer remplie.

---

## Utilisation rapide

### Lancer une synchronisation -- forme nominale

**Le `.dhpt` ne porte aucune information de base.** La base synchronisee est celle
de l'**environnement Harmony actif au moment de l'appel**. C'est pourquoi
`-select_environment` fait partie de la forme **nominale**, pas d'une variante :

```powershell
# IMPORTANT : le working directory doit etre C:\divalto\sys
$SavedDir = Get-Location
Set-Location "C:\divalto\sys"

# 1. Repartir d'un rapport vierge (un rapport reste d'une synchro precedente
#    se lirait comme celui de celle-ci si -output n'ecrit rien)
Remove-Item $LogSynchro -ErrorAction SilentlyContinue

# 2. Fixer l'environnement actif -- ce qui designe la base
xwin7 -select_environment ('"' + $Environnement + '"') -outputall | Out-Null

# 3. Synchroniser -- guillemets ECRITS dans chaque valeur
$Sortie = '"' + $LogSynchro + '"'
xwin7 -action synchroauto `
    -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') `
    -output $Sortie -outputall | Out-Null

Set-Location $SavedDir
```

**Ce que fait `-select_environment`, et ce qu'il ne prouve pas.** Il met a jour des cles de
registre : l'environnement **actif du poste**, donc celui de tous les outils Divalto, pas
seulement de cette commande. Ce n'est pas un chargement complet d'environnement (voir
`-select_environment` dans `compiling-diva-projects`). Il ne dit pas a lui seul que la
synchro a porte sur la bonne base (#1039) : le rapport rend `[TOTAL_ERRORS]0` dans les deux cas. La preuve est la base que le
journal nomme, comparee a la base visee (`--base-attendue`, etape 3).

**Deux precautions sur le rapport `-output` (#630).** `-output` peut ne rien ecrire ; si le
rapport d'une synchro **precedente** est reste au meme chemin, `parse_synchro.py` le lit
comme celui-ci et rend `success: true` -- d'ou le `Remove-Item` en tete. Les guillemets
de chaque valeur sont **ecrits dans la valeur** -- xwin7 coupe au premier tiret une valeur recue
sans guillemets (mesure du 2026-11-05 : ni journal ni resultat, aucun message) : entre guillemets dans la source
PowerShell, l'argument arrive a xwin7 **sans** guillemets quand le chemin n'a pas d'espace
(mesure sous PowerShell 5.1 : ligne de commande identique a celle du chemin nu). Un essai
avec le chemin nu n'a rien ecrit, un essai avec de vrais guillemets a ecrit le rapport
(voir « Format du rapport »).

**Prerequis critique** : compilation buildall avec **0 erreur** sur le meme
projet/profil. Sans cela, les objets compiles sont incoherents → synchro invalide.

### Cas particulier -- appel sans environnement

```powershell
Remove-Item $LogSynchro -ErrorAction SilentlyContinue
$Sortie = '"' + $LogSynchro + '"'
xwin7 -action synchroauto -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') -output $Sortie -outputall
```

**Le risque, et il est silencieux** : sans `-select_environment`, la synchro porte
sur un environnement **arbitraire**. Le rapport rend `[TOTAL_ERRORS]0`, tout parait
reussi, et le seul symptome est que la colonne attendue **manque**. Le diagnostic
part alors vers le dictionnaire -- fausse piste : le dictionnaire etait bon, c'est
la base qui n'etait pas la bonne.

N'utiliser cette forme que si l'environnement actif est **connu et verifie**.

### Parser le rapport

```bash
py syncing-diva-sql/scripts/parse_synchro.py --path "chemin/Log/Synchro.txt"
```

### Prouver en base

```bash
py syncing-diva-sql/scripts/verify_synchro.py \
    --server "<instance>" --database "<base>" -E \
    --table ART --expect "REF,DES" --index "INDEX_A=DOS,REF,ARTIND"
```

---

## Workflow complet

### Etape 0 -- Pre-check

Voir « Le pre-check » ci-dessus. **CHECKPOINT** avant d'annoncer la faisabilite.

### Etape 1 -- Verifier les prerequis

Detail : [Prerequis synchronisation](reference/synchro-prerequisites.md).

### Etape 1bis -- Pre-vol : ce qu'on peut savoir AVANT d'appliquer

`synchroauto` en CLI **applique directement** le schema : pas d'etape de validation,
pas de dry-run natif. **Le delta de la synchro qu'on lance n'est connu qu'apres
application.** Pour un cas sensible -- un champ retire ou raccourci, une montee de
version --, **synchroniser depuis l'atelier** (*Projet > Synchroniser la BDD*,
`xpsqlautosynchro.dhop`) : il affiche la liste des modifications a valider avant de
les appliquer, c'est le **seul vrai apercu avant application**.

Pre-vol, **sur toute base**, pas seulement sur une base sensible :

1. **Les colonnes que la base porte et qu'aucun dictionnaire ne declare** -- le fait mesure :
   la colonne est en base, et aucun dictionnaire fourni ne la declare. Mesure par un essai de
   synchro : un champ qu'un dictionnaire declarait et ne declare plus est retire par la synchro
   suivante (`ALTER TABLE ... DROP COLUMN`, donnees archivees dans `<TABLE>_oldcolumns`).
   Une table (`--table <T>`), ou **toutes les tables
   d'un coup** (sans `--table`) : `verify_synchro.py ... --dictionnaire <standard>.dhsd
   --dictionnaire <surcharge>u.dhsd` -- le standard qui declare la table, et sa surcharge. La
   meme passe **informe**, sans bloquer, d'un champ que son 4e drapeau projette en colonne et
   que la base n'a pas, et d'un groupe qui a sa colonne en plus de celles de ses sous-champs.
   Mesure **dans cette configuration**, sur la base du standard X.13 (27 dictionnaires) et sur la base d'un
   projet X.13 (les memes, la surcharge et le specifique) : aucune colonne signalee a tort ;
   une table homonyme ou absente des dictionnaires fournis rend « non concluant » (detail :
   [Verifier en base](reference/verify-in-base.md)).
2. **Le delta de la synchro PRECEDENTE** (`parse_synchro.py --changes` sur le journal
   tel qu'il est avant de lancer) : il montre ce qui a ete **applique la derniere
   fois**, il **n'annonce pas la prochaine** synchro. Il sert a voir un degat reste en
   plan -- erreur SQL sautee puis validee, `<TABLE>_old` restee d'une reconstruction : ne
   rien relancer avant de l'avoir repare.
3. **Relever le nombre de lignes** des tables dont un champ change de longueur ou de
   type (`verify_synchro.py` lance avant, ou un `COUNT(*)`) : c'est la valeur de
   `--lignes-avant` a l'etape 4.

> **CHECKPOINT (bloquant)** -- Presenter ces trois constats au collaborateur avant de
> lancer `synchroauto` en CLI. Une colonne non declaree, un degat reste en plan, ou une
> synchro qui peut detruire : **s'arreter**, exiger une validation explicite, nommement,
> et proposer l'atelier. Ni la note de version (ce que l'editeur a prevu) ni le delta
> precedent (ce qui a ete applique la derniere fois) ne disent ce que cette synchro fera
> a cette base. Il n'y a **pas de rollback automatique** une fois applique.

### Etape 2 -- Synchroniser

Forme nominale ci-dessus (`-select_environment` puis `synchroauto`).

### Etape 3 -- Analyser le rapport, puis le delta de CETTE synchro

```bash
py syncing-diva-sql/scripts/parse_synchro.py --path "chemin/rapport.txt"
```

| Sortie | Ce que ca dit | Quoi faire |
|--------|---------------|------------|
| exit 0, `success: true` | la synchro **s'est deroulee** -- pas encore une preuve | lire le delta ci-dessous, puis etape 4 |
| exit 1 | la synchro a signale une erreur | lire le delta **avant** toute relance |
| exit 2 | rapport **absent ou vide** -- mesure : `-output` peut ne rien ecrire (2026-09-29) | **ne rien conclure** : lire le delta, puis etape 4 |

Le delta de cette synchro se lit dans le journal, **apres** application :

```bash
py syncing-diva-sql/scripts/parse_synchro.py \
    --path "C:/divalto/DivaltoLog/DhOdbcConfigSql.log" --changes \
    --base-attendue "<base visee>"
```

`<base visee>` : la base du dossier sur lequel on travaille -- voir la resolution SQL de
`understanding-integrator-workspace`, ou la demander au collaborateur. Sans elle, le delta
se lit mais rien ne dit qu'il vient de la bonne base.

> **CHECKPOINT (bloquant)** -- Si le delta de cette synchro fait sortir `--changes`
> en **1**, **ne rien enchainer** -- ni autre synchro, ni recompilation. Presenter au
> collaborateur, nommement, ce qu'il a detruit (`destructif` : `DROP COLUMN`,
> `DROP INDEX`, table supprimee, renommee `_old` ou reconstruite, sauvegarde
> `<TABLE>_oldcolumns`, colonne modifiee, erreur SQL du journal) et chaque drapeau que
> rien ne porte (`coherence.avertissements`, qui nomme sa table), puis prouver en base
> (etape 4). Ce point d'arret porte sur le delta, pas sur la note de version : la note
> dit ce que l'editeur a prevu, le delta de cette synchro ce qui a ete applique a cette
> base. Une recopie echouee (erreur SQL validee, table vide) : ne relancer **aucune**
> synchro avant d'avoir remis les lignes.

### Etape 4 -- Prouver en base

Le rapport ne dit pas ce qui existe apres coup. **Lire la base est une action sur la
ressource du collaborateur** : lui demander son accord avant de lancer
`verify_synchro.py` (regle de joignabilite SQL de `understanding-integrator-workspace`),
sinon lui donner la commande et attendre son resultat. Le script ne fait que des `SELECT`
sur les vues systeme, en authentification Windows : cela ne remplace pas cet accord.
`verify_synchro.py` va lire dans le catalogue SQL Server : colonnes, types, index (nom, unicite, `type_desc`, ordre
des colonnes), **perte de colonnes**, nombre de lignes (`--lignes-avant`, releve au
pre-vol) et `<TABLE>_old` restee d'une reconstruction. Voir « La preuve en base ».

---

## Parsing du rapport

### Marqueur de resultat

Le rapport de synchronisation utilise le marqueur `[TOTAL_ERRORS]N` :

| Valeur | Signification |
|--------|---------------|
| `[TOTAL_ERRORS]0` | La synchronisation s'est deroulee sans erreur |
| `[TOTAL_ERRORS]N` (N > 0) | N erreurs de synchronisation |

**Attention** : ce format est different de buildall qui utilise `Erreur(s)=N`.

### Ce que `[TOTAL_ERRORS]0` n'atteste PAS

> **`[TOTAL_ERRORS]0` atteste que la synchro s'est DEROULEE, PAS qu'elle a porte
> sur la base voulue.** Le `.dhpt` ne porte aucune information de base : c'est
> l'environnement Harmony actif au moment de l'appel qui la designe. Une synchro
> partie sur le mauvais environnement rend `[TOTAL_ERRORS]0` exactement comme une
> bonne.

Deux facons de lever le doute :

1. **Lire la base cible dans le log d'audit.** Elle est ecrite **en clair, ligne 1**
   de `DhOdbcConfigSql.log` : `*** Serveur DSN=...;DATABASE=<NOM>;`.
   `parse_synchro.py --changes` la remonte dans le champ `database`. Ni le rapport
   `-output`, ni le script `.sql` d'audit ne la portent. **Si `DATABASE=` differe de la
   base visee**, la synchro est allee ailleurs : relancer avec `-select_environment`.
   `parse_synchro.py --changes --base-attendue <base visee>` fait cette comparaison
   pour vous : un ecart sort `bloquant` (exit 1), et un journal qui ne nomme aucune base
   sort `incoherent` -- une cible qu'on ne peut pas lire n'est jamais un accord.
2. **Confronter a la base qu'on visait** : `verify_synchro.py --database <base visee>`,
   celle du dossier sur lequel on travaille -- pas celle que designe le journal, dont la
   verification ne ferait que confirmer l'erreur.

### Piege -- le nom de la colonne SQL

**La colonne SQL porte le nom du CHAMP du dictionnaire, pas son `NomOdbc`.**
Mesure : chercher `ARTCODE` dans la table `ART` la donne absente ; la colonne
s'appelle `REF`. Un post-check naif conclut a tort a un echec de synchro, alors que
la synchro a parfaitement fonctionne.

Avant de conclure a une colonne manquante : relire la zone `[CHAMP]` du `.dhsd`
(voir managing-diva-dictionaries) et chercher le **nom de champ**.

---

## Le delta de schema et son checkpoint

**Il n'existe pas de dry-run natif** via `xwin7 -action synchroauto` (pas d'action
`synchroscript`, pas d'option `-noexec`). Le seul apercu avant application est l'atelier
(voir l'etape 1bis). Un apercu **serait** aussi possible par programmation (mecanisme
`ModeAudit` de la synchro-par-programme, doc Divalto **« Synchronisation du schema de la
base par programmation »**) : **non mesure ici**.

A defaut, le delta se lit **a posteriori** dans le journal d'audit :

```bash
py syncing-diva-sql/scripts/parse_synchro.py \
    --path "C:/divalto/DivaltoLog/DhOdbcConfigSql.log" --changes
```

Le **journal** porte les memes drapeaux que le script `DhOdbcConfigSqlScript.sql`, plus
la base visee et les **erreurs SQL** : c'est lui qu'il faut lire. Mesure : une erreur
SQL n'est jamais ecrite dans le script. Un fichier qui n'est ni l'un ni l'autre -- le
rapport `-output`, un fichier vide -- est **refuse** (exit 2) : le lire comme « rien n'a
change » etait un zero muet.

### Le mode `--changes` qualifie ce qu'il trouve

| `severite` | Ce que ca veut dire | Exit |
|------------|---------------------|------|
| `ok` | Delta non destructif, chaque drapeau porte par un fait lisible de son bloc (table, colonne, index) | 0 |
| `bloquant` | `DROP COLUMN`, `DROP INDEX`, table supprimee, renommee `_old` ou table reconstruite, sauvegarde `<TABLE>_oldcolumns`, colonne modifiee, erreur SQL du journal → **revue nommee exigee avant d'enchainer** | 1 |
| `incoherent` | Un drapeau declare du travail que rien dans son bloc ne porte (ni table ni objet nomme, ni SQL) | 1 |

**`<TABLE>_oldcolumns` n'est pas du bruit.** La synchro cree cette table juste avant
un `ALTER TABLE DROP COLUMN`, pour y recopier les donnees des colonnes supprimees.
C'est donc le **signal meme de la perte**. Le script d'audit reel ne la mentionne
pas : elle se voit en base, ou `verify_synchro.py` la trouve et rend les colonnes
qu'elle porte.

**Une colonne modifiee est bloquante : elle peut vider la table.** Mesure sur une
reduction de longueur : la synchro **reconstruit la table** -- renommee `<TABLE>_old`,
creee a nouveau, lignes recopiees par `INSERT ... SELECT`, index recrees -- et aucun bloc
du script ne nomme la colonne. La recopie ne coupe pas les valeurs : si une seule depasse
la nouvelle taille, SQL Server la refuse (erreur 8152), et la synchro **valide quand
meme** la transaction. La table sort **vide**, ses lignes restent dans `<TABLE>_old`, et
l'erreur n'est ecrite que dans le **journal**.

Si cela arrive, **ne relancer aucune synchro** avant d'avoir remis les lignes de
`<TABLE>_old` dans `<TABLE>` : c'est leur seule copie. Apres toute colonne modifiee,
confronter la base avec `verify_synchro.py --expect "<COLONNE>:char(<n>)"
--lignes-avant <n> --since <heure de lancement>` : il rend le nombre de lignes, et une
`<TABLE>_old` datee de cette synchro, ou a cote d'une table videe, y est l'anomalie
bloquante `reconstruction_inachevee` (une copie faite a la main n'est qu'une
information). Dans ce cas-la seulement, la copie des dictionnaires que
garde la synchro n'est pas mise a jour alors que la base l'a ete : la synchro suivante
raisonne sur l'ancienne structure. Detail dans [synchro-report.md](reference/synchro-report.md).

**`incoherent` garde ce qu'aucun fait ne porte.** Le script d'audit xwin7 ne contient
aucun SQL : le mode lit ses drapeaux (table, colonnes, index). Un drapeau qui declare du
travail sans que rien **dans son bloc** ne le porte est nomme, avec sa table, et le mode
sort en 1 -- un fait lu sur une autre table ne le tient pas. Deux drapeaux ne
disent pas ce que leur nom suggere, mesure : `<ifCreateFile>1` et `<ifDropFile>1`
accompagnent une simple creation ou suppression d'index, table intacte.

Sortie : `{database, changes:{tables_modified, tables[...]}, destructif{...},
coherence{...}, severite}`. Les procedures `ERASE_*` (truncate) sont regenerees a
chaque synchro -- listees a part, ce ne sont pas des changements de schema.

---

## La preuve en base, apres coup

```bash
py syncing-diva-sql/scripts/verify_synchro.py \
    --server "<instance>" --database "<base>" -E --table ART \
    --expect "REF:char(25),DES" \
    --index "INDEX_A=DOS,REF,ARTIND" \
    --since "2026-01-15T09:30:00" --lignes-avant 1520
```

- **authentification Windows uniquement** (`-E`) ; aucun mot de passe n'est accepte
  en ligne de commande ;
- **connexion bornee** : `sqlcmd -l 15` (15 s pour se connecter), et chaque requete est
  bornee a 60 s -- jamais d'attente indefinie sur un hote injoignable ;
- **lecture seule par construction** : le script ne fabrique que des `SELECT` sur
  les vues systeme, et relit chaque requete avant de l'envoyer ;
- `--server` et `--database` sont **obligatoires et sans valeur par defaut** : ceux de
  `contrat.connexions.harmony` du contrat de session de `understanding-integrator-workspace`
  (la synchro passe par la porte Harmony), jamais l'hote de `//<hote>/<base>` de l'implicite (#1007) ;
- `--since` = heure de lancement de la synchro : une table `<TABLE>_oldcolumns`
  creee **a partir** de cet instant vient de **cette** synchro, donc la perte
  devient bloquante ;
- `--dictionnaire` (repetable : le standard et sa surcharge) rend les colonnes que la
  base porte et qu'aucun de ces dictionnaires ne declare -- a lancer au pre-vol ; sans
  `--table`, sur toutes les tables que les dictionnaires declarent ;
- `--copie-deployee <repertoire de la base>` (celui qui porte `fhsql.dhfi`) confronte chaque
  `--dictionnaire` a sa copie, le dernier etat que la synchro a recopie pour ce dictionnaire : une
  source qui en differe n'est pas celle de la derniere synchro qui l'a modifie.

**Convention d'index verifiee** (observee et confirmee sur deux bases differentes) :
nom SQL = **nom du dictionnaire en MAJUSCULES**, `NONCLUSTERED`, colonnes de la cle
puis **`<TABLE>_ID` en DERNIERE position**. `--index "INDEX_A=DOS,REF,ARTIND"`
ajoute donc `ART_ID` d'office en fin de liste.

Detail : [Verifier en base](reference/verify-in-base.md).

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `parse_synchro.py` | Verdict de deroulement du rapport synchroauto | `--path fichier.txt` | JSON (success, total_errors, errors, note) |
| `parse_synchro.py --changes` | Delta de schema qualifie + base cible | `--path DhOdbcConfigSql.log\|DhOdbcConfigSqlScript.sql` [`--base-attendue <base>`] | JSON (database, changes, destructif, coherence, severite, base_attendue) |
| `verify_synchro.py` | Preuve EN BASE : colonnes, types, index, perte de colonnes, lignes, `<TABLE>_old` restee ; colonnes non declarees et champs sans colonne (`--dictionnaire`), sur une table ou sur toutes ; copie deployee (`--copie-deployee`) | `--server --database -E --table`, ou `--dictionnaire` sans `--table` | JSON (colonnes, index, sauvegarde_oldcolumns, lignes, tables_old, colonnes_non_declarees, anomalies, informations) ; sans `--table` : serveur, base, resume, tables |

**Exit codes**

| Script | 0 | 1 | 2 |
|--------|---|---|---|
| `parse_synchro.py` | 0 erreur | erreurs trouvees | rapport absent, vide ou illisible -- ne rien conclure |
| `parse_synchro.py --changes` | delta sain | delta destructif, drapeaux contredits, ou base autre que celle visee / non lisible (`--base-attendue`) | fichier illisible, ou qui n'est ni un journal ni un script d'audit (le rapport `-output`, un fichier vide) ; `--base-attendue` sans `--changes` |
| `verify_synchro.py` | aucune anomalie | anomalies trouvees | verification impossible (arguments, dictionnaire, sqlcmd, connexion) |

**Changement de sens** : `parse_synchro.py --changes` sortait toujours en 0. Il sort
maintenant en 1 sur un delta destructif, contredit ou une base autre que celle visee, et en 2
sur un fichier illisible : un script qui testait ce code doit lire `severite`, ou traiter 1 et 2.

Les tests du skill se lancent par `py syncing-diva-sql/tests/run_all.py`.

---

## References

- [Prerequis synchronisation](reference/synchro-prerequisites.md) -- pre-check complet, erreur code 3, preconditions fonctionnelles
- [Format du rapport](reference/synchro-report.md) -- marqueur `[TOTAL_ERRORS]`, ce qu'il n'atteste pas, delta et `--changes`
- [Verifier en base](reference/verify-in-base.md) -- `verify_synchro.py`, convention d'index, pieges de lecture du catalogue
