# Tests de syncing-diva-sql

```bash
py syncing-diva-sql/tests/run_all.py
```

Aucun prerequis : ni xwin7, ni poste Divalto, ni SQL Server. La seule suite qui
touche une base se **saute toute seule** quand aucune base n'est fournie.

## Les cinq suites

| Suite | Ce qu'elle mesure | Base requise |
|-------|-------------------|--------------|
| `test_parse_synchro.py` | Verdict `[TOTAL_ERRORS]`, delta qualifie (`bloquant` / `incoherent`) juge bloc par bloc, drapeaux d'en-tete, erreurs SQL du journal, base cible lue dans le log, refus de ce qui n'est ni journal ni script | non |
| `test_verify_synchro.py` | Colonnes, types, index (nom, unicite, `type_desc`, **ordre**, filtre), `_oldcolumns`, nombre de lignes, `<TABLE>_old`, colonnes non declarees (`--dictionnaire`) ; le 4e drapeau (`[PROPLOC]`, casse, `Flags=` absent, `TableInsere=`), champ sans colonne, projection double (un et deux niveaux), natures avec `--full` ; passe sans `--table` (une requete, homonyme bloquant) ; `--copie-deployee` ; accord avec l'exemple de `managing-diva-dictionaries` ; barriere de lecture seule (le vrai `_run` compris), controles d'usage de `main()`, decoupage sqlcmd | non -- sortie sqlcmd **simulee** |
| `test_verify_synchro_base.py` | Une partie de ces regles contre une **vraie** base, en lecture seule | oui, sinon **sautee** |
| `test_enonces_skill.py` | Ce que les pages livrees et les evals doivent **dire**, et ne pas dire ; hygiene des fichiers | non |
| `test_description_declencheurs.py` | #620 : la description porte les phrases du collaborateur qui declenchent le skill (« synchronise la base », « fais la synchro SQL », « lance synchroauto »), exactement celles-la -- aucune ne nomme xwin7 (decision) ; 1024 caracteres au plus | non |

`run_all.py` compte une suite sautee **a part** : elle n'a rien mesure.

## Lancer la suite contre une vraie base

Aucun nom de base n'est code en dur. La cible se donne par variables
d'environnement :

| Variable | Role |
|----------|------|
| `DIVA_SQL_SERVER` | Instance SQL, ex. `MONPOSTE\MONINSTANCE` (obligatoire) |
| `DIVA_SQL_DATABASE` | Base a interroger (obligatoire) |
| `DIVA_SQL_TABLE` | Table existante (defaut : `ART`) |
| `DIVA_SQL_TABLE_PERTE` | Table portant une `<TABLE>_oldcolumns` (facultatif) |
| `DIVA_SQL_DICTIONNAIRES` | Dictionnaires `.dhsd` de `DIVA_SQL_TABLE`, separes par `;` -- standard ET surcharge (facultatif) : la liste des colonnes non declarees est imprimee pour relecture, pas assertee |

```powershell
$env:DIVA_SQL_SERVER   = "MONPOSTE\MONINSTANCE"
$env:DIVA_SQL_DATABASE = "MA_BASE"
py syncing-diva-sql/tests/test_verify_synchro_base.py
```

La suite **capture toutes les requetes emises** et les re-verifie en fin de
parcours : aucune ne doit porter un ordre d'ecriture, toutes doivent viser les vues
systeme. L'authentification est celle de Windows (`-E`) ; aucun mot de passe n'est
lu ni accepte.

## Les fixtures

Toutes en **ASCII pur** : elles sont donc valides en UTF-8 comme en ISO-8859-1, et
l'encodage du depot reste homogene. Les artefacts de synchro reels etant en
ISO-8859-1, `test_parse_synchro.py` fabrique a l'execution un fichier accentue dans
un repertoire temporaire pour eprouver ce chemin de lecture.

**Extensions : `.sql` et `.txt` seulement.** `*.log` est ignore par git et exclu de
l'export du plugin : une fixture `.log` n'existerait que sur le poste qui l'a ecrite. Les
journaux sont donc gardes en `<nom>.journal.txt`, et la suite les recopie a l'execution
sous leur nom reel, `DhOdbcConfigSql.log`. `test_enonces_skill.py` refuse toute autre
extension, et toute fixture qu'une suite nomme sans qu'elle existe.

Les captures reelles s'appellent `audit-reel-*` ; ce qui n'en est pas le dit dans son nom.

| Fixture | Ce qu'elle porte |
|---------|------------------|
| `audit-reel-creation-table.sql` | Script **reel** d'une creation de table : drapeaux seuls, aucun SQL -- lu comme table creee + index `*` |
| `audit-reel-creation-table.journal.txt` | Le journal du meme run, avec la chaine de connexion (`DATABASE=`) |
| `audit-reel-retrait-colonne.sql` | Script **reel** d'un retrait de colonne -- ne mentionne pas la sauvegarde `_oldcolumns` |
| `audit-reconstruit-ajout-colonne.sql` | Ajout d'une colonne, **reconstruit** depuis le retrait reel : seul le drapeau d'action differe |
| `audit-reel-ajout-deux-colonnes.sql` | Script **reel** : deux colonnes dans le conteneur d'une table standard, un seul `<champ>` separe par `;` |
| `audit-reel-reduction-longueur.sql` | Script **reel** d'une reduction de longueur : colonne non nommee, table reconstruite, index recrees |
| `audit-reel-ajout-index.sql` | Script **reel** : index nomme ajoute, `<ifCreateFile>1` sans creation de table |
| `audit-reel-retrait-index.sql` | Script **reel** : le meme index retire, `<ifDropFile>1` sans suppression de table |
| `audit-reel-retrait-deux-colonnes.sql` | Script **reel** : deux colonnes retirees, un seul `<champ>` separe par `;` |
| `audit-reel-troncature.sql` | Script **reel** d'une reduction qui a VIDE la table : porte le SQL de la recopie, **pas** l'erreur |
| `audit-reel-troncature.journal.txt` | Le journal du meme run -- seul a porter l'erreur 8152. Poste, base et chemin anonymises, accents retires |
| `audit-delta-destructif.sql` | Synthetique : `DROP COLUMN` + `<TABLE>_oldcolumns` + `DROP INDEX` + `ADD` + `CREATE INDEX` |
| `audit-delta-sain.sql` | Synthetique : delta purement additif -- sert de temoin contre les faux positifs |
| `synchro-ok.txt` | Rapport `[TOTAL_ERRORS]0` -- et, passe a `--changes`, le fichier que ce mode doit refuser |
| `synchro-lancement-0x1626.txt` | Echec de lancement : `[TOTAL_ERRORS]1` + le message `Code=0x1626` complet, tel qu'un partenaire l'a releve |

Les autres entrees (journaux synthetiques, dictionnaires `.dhsd`, copie UTF-16) sont
fabriquees a l'execution dans un repertoire temporaire.

## La regle d'ecriture des cas

Un cas qui survit a toutes les mutations ne mesure rien. Les cas sont donc confrontes a
une mutation de ce qu'ils pretendent garder -- code ou **enonce de page** -- et le bon
cas doit tomber. Les commentaires `# Mutation : ...` dans les suites nomment la
mutation qui tue le cas d'a cote. Ce n'est pas une garantie : des declencheurs annonces
n'etaient gardes par rien, et un cas ecrit sur un fichier qui
porte deja un autre fait destructif ne dit rien de sa regle -- d'ou les cas « isole ».

Deux pieges de l'ecriture de `test_enonces_skill.py`, tous deux corrigeables
par un helper et tous deux capables de rendre un cas **vert sans rien mesurer** :

- un `# commentaire` dans un bloc de code PowerShell est pris pour un titre de
  niveau 1 et coupe la section en plein milieu -- d'ou `_masquer_blocs_code` ;
- une phrase de page est coupee par le retour a la ligne et reprise par `> `, donc
  un motif ecrit avec `\s+` ne la retrouve pas -- d'ou `plat()`.


## Les 33 mutations qui survivaient, et ce qui les garde

**99 mutations** rejouees sur une copie du skill : 66 tombaient, **33 survivaient**. Elles se rangeaient en trois familles, toutes trois traitees :

- **Des enonces de pages et d'evals inversibles sans qu'aucun cas tombe** (« n'est PAS une
  precondition » devenu « est une precondition », la convention d'index inversee, un eval qui
  disait de relancer a l'identique...). Chacun a maintenant son ancre dans `test_enonces_skill.py`
  (sections « Enonces inversibles sans qu'aucun cas ne tombe » et « Ce que les pages doivent
  dire »), rejouee contre la mutation d'origine.
- **Des regles du code sans cas isole** : une colonne modifiee **seule** est bloquante, le
  **dernier** marqueur `[TOTAL_ERRORS]` fait foi, la ligne `[TOTAL_ERRORS]` n'est pas une erreur,
  `ifDropFile` n'est tenu que par un retrait, le point-virgule **seul** est refuse par la
  barriere de lecture, la garde de cycle des composes, la collation. Deux d'entre elles etaient
  **vraies par leur forme** : `V.COLLATE in requete` est vrai pour une collation **vide**, et un cas
  de `test_parse_synchro.py` (`or [{}]` puis `table is None`) passait aussi quand **aucune** erreur
  n'etait extraite. Le second est corrige (le code `262` est exige) ; le premier a maintenant sa
  valeur ecrite en toutes lettres, et `test_verify_synchro_base.py` cherche une table en
  minuscules -- il ne **mesure** que sur une base sensible a la casse (`Latin1_General_BIN`), et
  la suite dit la collation de la base qu'elle lit. Et un angle mort du test de coherence
  code/pages : il ne voyait que deux des trois formes dans lesquelles le script emet un code
  d'anomalie (`dict(fait, anomalie=...)` lui echappait) ; il lit maintenant le source par `ast`,
  et le detecteur est lui-meme eprouve.
- **Des cas qui protegeaient une correction fausse.** Les guillemets du chemin de `-output` avaient
  ete « corriges » en les ecrivant dans la source PowerShell : mesure, PowerShell 5.1 transmet alors **exactement** la ligne de commande du chemin nu. Le cas ne garde
  plus le texte : il **execute la ligne `$Sortie = ...` de la page** sous PowerShell et lit la
  ligne de commande recue, pour un chemin avec et sans espace.

Les **33** mutations qui survivaient tombent maintenant toutes, rejouees une a une contre
l'arbre actuel. Quatre semblaient « equivalentes » (l'en-tete `ExecuteOdbc`, la preuve
`rebuild` de `ifCreateFile`, le filtre du schema `dbo`, la raison `table_absente` d'une
reconstruction arretee) : **mesure, chacune a un effet observable** -- un en-tete sans diagnostic
est une erreur bloquante, une reconstruction tient `ifCreateFile`, `[dbo]` n'est jamais une
colonne, et la raison est rendue. Un cas chacune.
