# Tests du skill querying-client-sql

```
py querying-client-sql/tests/run_all.py
```

Aucun poste Divalto ni aucune base requis : les cas lisent les pages livrees, et le script de
lecture du livre de bord tourne sur un `sqlcmd` simule. Seule `test_livre_de_bord_base.py` lit une
vraie base, et elle se saute sans `DIVA_SQL_SERVER` et `DIVA_SQL_DATABASE`.

---

## test_livre_de_bord.py

Le livre de bord est la table SQL `M8` de la base. Aucune page n'y menait et aucun outil ne la
lisait : a chaque diagnostic, la table, la casse des colonnes et la requete etaient redecouvertes, et
un filtre de niveau conseille ailleurs cachait les traces du developpeur (une trace
`G3_Log_Ano(9999, ...)` arrive au niveau 2 : essai). Le script `scripts/lire_livre_de_bord.py`
tourne ici sur un `sqlcmd` simule -- la fonction `_sqlcmd` du module est remplacee -- qui enregistre
chaque commande et rend une sortie fabriquee.

| Cas | Ce qui est verifie |
|-----|--------------------|
| 1 | la commande `sqlcmd` exacte : `-S`, `-d`, `-E`, `-l` entre 1 et 15, `-b`, `-h -1`, `-W`, `-s \|`, `-Q` ; chaque requete est un seul `SELECT`, sans mot-cle d'ecriture |
| 1 bis | `executer()` passe chaque requete par la garde : une ecriture rend 2 et `sqlcmd` n'est jamais lance |
| 2 | la lecture suit l'ordre du standard `LOGDH DESC, M8_ID DESC`, limite par defaut 50 ; aucune requete ne porte de filtre de niveau (definition partagee, cas 9) ni de `HAVING` ; le compte par niveau a sa forme exacte |
| 3 | le prefixe est compare en hexadecimal UTF-16 (`LEFT(LOGTXT, n)`), jamais en clair ni en `LIKE` ; la date est reecrite ; l'application est validee ; neuf saisies invalides rendent 2 (dates impossibles, `;` ou `'` ou plus de 8 caracteres dans `--applic`, `--limite` 0 ou 10001, `--prefixe` vide ou de 201 caracteres) et quatre bornes passent |
| 3 bis | un horodatage tel que la sortie l'affiche (7 decimales) se recopie dans `--depuis`, avec `T` ou espace, et la requete le garde entier ; 8 decimales ou 60 secondes rendent 2 |
| 4 | un `LOGTXT` de 200 caracteres finissant par un accent, et un utilisateur accentue, sortent entiers et justes ; `--json` est ASCII ; trois lignes fabriquees, chacune pour une seule garde : un octet non ASCII dans 10 champs justes, 9 champs ASCII, un hexadecimal illisible -- chacune rend 2 ; la page montre l'echappement que rend le script |
| 5 | table `M8` absente : code 2, le message dit de verifier `--database`, aucune autre requete |
| 6 | le compte par niveau montre toujours 3, 2 et 1, nommes (erreur, avertissement, information) et du plus critique au moins critique, puis 4 question et toute autre valeur rencontree |
| 6 bis | la sortie texte (mode par defaut) : chaque ligne porte l'identifiant, l'horodatage, l'application, le niveau nomme et sa valeur, l'utilisateur, le programme, le dossier, le numero et le texte, accents justes |
| 6 ter | la limite atteinte se dit (`tronque`, et « limite N atteinte » en sortie texte) ; tout rendu, elle ne se dit pas |
| 7 | aucune option d'ecriture ni de purge : liste fermee des options lue dans le parser (une option cachee de l'aide y figure) ; sans `-E`, `--server` ou `--database`, code 2 ; la garde refuse `DELETE`, une seconde instruction, `SELECT ... INTO`, un commentaire |
| 8 | la page relie `A5FLOG` (le code) a `M8` en deux lectures de `a5dd.dhsd` (`[BASE]` puis `[TABLES]`) |
| 9 | la page fait lire tous les niveaux, nommes (table 3 erreur, 2 avertissement, 1 information, puis 4 question sans rang) ; « du plus critique au moins critique » ne porte que sur 3, 2, 1 ; la source est un extrait de code DIVA (`Switch2 nivalerte`), cite sans attribution, dit absent des sources livrees -- jamais « le code du standard », ni dans la page ni dans le script ; le script nomme pareil ; le compte de la page suit cet ordre, cite l'essai, separe les appels prefixes et l'alias `Log_Ano` (le `define` cite, les comptes qui tombent juste) ; ni la page ni le script ne portent de filtre de niveau -- definition partagee avec `assisting-functional-question` (`IN (`, `BETWEEN`, comparaison a un nombre ou a une variable, sur deux lignes), eprouvee sur ses formes |
| 10 | la requete de la page suit l'ordre du standard, avec `RTRIM` et les filtres par prefixe et par date ; le script suit le meme ordre |
| 11 | la colonne de l'utilisateur est `USERX` : page, conventions (exception mesuree, sa verification, sans generaliser) et convention 1 du `SKILL.md` ; aucun SQL des pages n'ecrit `USER` comme colonne |
| 12 | la purge est decrite par le gabarit `DELETE`, pas outillee ; ni repli ISAM, ni nombre de lignes, ni trace de poste dans la page et le script |
| 13 | la description (au plus 1024 caracteres, sans « : ») declenche sur la relecture du livre de bord ; le sommaire mene a la page ; un eval la couvre |

Tous tombent sur l'etat d'avant (page et script absents, description, conventions et sommaire sans
le livre de bord).

## test_livre_de_bord_base.py

Le script contre une vraie base, en lecture seule ; aucun nom de base n'est code en dur. Cible :
`DIVA_SQL_SERVER` et `DIVA_SQL_DATABASE` (une base de dossier ERP, qui porte `dbo.M8`). Verifie :
toutes les lignes lues, le compte par niveau qui les couvre (3 erreur, 2 avertissement, 1 information en
tete, dans cet ordre), le nom du niveau sur chaque ligne, l'ordre
du standard, chaque `LOGTXT` rendu egal aux octets de la colonne decodes dans la page de code de sa
collation, les filtres `--applic` et `--prefixe` (et sa sensibilite a la casse) confrontes a des
`SELECT` de reference, l'aller-retour de `--depuis` avec un horodatage a decimales lu dans la base, et
toutes les requetes emises par le script, capturees : un `SELECT` chacune. Une base sans ligne non
ASCII, sans horodatage a decimales ou sans ligne est dite non concluante sur ce point, pas comptee.

---

## test_ecriture_sql.py

Le skill ne parlait que de lecture. Deux partenaires ont ecrit dans la base d'un client
sans guide : un `UPDATE` lance par `sqlcmd` est tombe sur le message 1934 (#869), et un
`INSERT` de jeu de test a ete bloque par Claude Code (#868). La page
`reference/sql-client-ecriture.md` donne desormais le deroule, le gabarit, la commande et
le retour arriere.

Les cas extraient les scripts SQL de la page et verifient chaque garde **a sa place** :
avant la transaction, avant l'ecriture. Une garde presente mais mal placee ne protege rien.

| Cas | Ce qui est verifie |
|-----|--------------------|
| 869 | chaque script pose `SET QUOTED_IDENTIFIER ON` avant sa premiere ecriture et `SET XACT_ABORT ON` avant la transaction, et relit la table sur le critere de la garde avant la fin |
| 869b | la commande d'ecriture porte `-I`, `-b`, `-i`, sans `-Q` ; la premiere passe `-v MODE_ECRITURE=ANNULER` ; aucune commande ne porte `-P` (meme colle), et ni la page ni SKILL.md ne citent `SQLCMDPASSWORD` ; aucun `GO` dans les scripts |
| 869c | SKILL.md nomme le piege (`QUOTED_IDENTIFIER OFF`, 1934, `-I -b`) ; la description nomme le message 1934 |
| 868 | la description parle d'ecrire des donnees (`INSERT`, jeu de test) : le skill est invoque |
| 868b | le retour arriere supprime les lignes reperees par le critere de la garde et verifie leur nombre juste apres, avec les gardes du gabarit ; pour un `UPDATE`, il s'ecrit apres la validation ; la page dit qu'un refus n'annule rien, meme dans le lot en cours |
| 868c | devant un refus de Claude Code, Claude ne contourne pas et donne la commande au collaborateur |
| D1 | le collaborateur lance ; Claude seulement sur autorisation expresse, pour un seul script, sur la base confirmee ; la consigne durable ne leve que la question -- dans la page et dans SKILL.md |
| D2 | toute base : le script affiche serveur et base, puis refuse une autre cible (serveur et base, tels que la requete d'identification les rend), avant la transaction ; aucun `USE` |
| D3 | le script finit par le choix VALIDER/ANNULER, sans `COMMIT` ailleurs ; la garde sur `MODE_ECRITURE` precede la transaction, et la transaction precede l'ecriture ; aucun `:setvar` |
| D5 | aucune page du skill ne parle des reglages de Claude Code (`autoMode`, `/permissions`, `settings.json`) |
| D6 | en authentification SQL, Claude ne lance que la lecture d'identification, apres avoir averti que le mot de passe passera dans sa commande ; une ecriture reste lancee par le collaborateur, meme avec une autorisation expresse |
| D7 | un `DELETE` n'a pas de retour arriere generique : l'etat avant montre les lignes, la validation attend l'accord ; SKILL.md n'en annonce pas |
| M1 | aucun script n'utilise `OUTPUT` : sur une table a triggers, SQL Server le refuse (message 334) |
| M2 | la ligne neuve recopie une ligne modele (aucune colonne n'a de valeur par defaut), apres la garde anti-doublon ; un `DELETE` n'a pas cette garde |
| M3 | la requete qui liste `<COLONNES>` exclut la colonne horodateur (`<TABLE>_ROWVERSION`, message 273) et l'identifiant auto-incremente |

La decision sur le bloc depose dans le `CLAUDE.md` (D4) est gardee dans
`instructions/tests/test_bloc_sql_lecture.py`.

**Mesure, hors de ces tests** : le gabarit de la page, extrait tel quel, a ete lance sur
une base X.13 de test et sur une copie d'une table du standard qui porte sa colonne
horodateur. Il passe sans `-I` (le `SET` suffit) et tombe sur le message 1934 quand on
retire son `SET`. Il est refuse avec le code 1 sur une autre base du meme serveur, avec le
nom du serveur ecrit sous son alias, ou sans `MODE_ECRITURE`. Le lancement en annulation ne
laisse rien, la validation ecrit, et un second passage est arrete par la garde. Le retour
arriere refuse un nombre de lignes inattendu et remet la table dans son etat de depart, y
compris ce qu'ajoutent les triggers.
