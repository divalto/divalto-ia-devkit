# Controler un dictionnaire avec sa surcharge : `xwin7 -action fusiondico`

La procedure de migration demande d'"ouvrir chaque dictionnaire surcharge pour verifier qu'il n'y a
aucune erreur". L'action pilotee `fusiondico` fait exactement cela en ligne de commande.

## Contenu

- [Ce que fait l'action](#ce-que-fait-laction)
- [Commande](#commande)
- [Resolution de la surcharge](#resolution-de-la-surcharge)
- [Journal `-output`](#journal--output)
- [Verdict](#verdict)
- [Boites modales](#boites-modales)
- [Messages du controle](#messages-du-controle)

## Ce que fait l'action

xwin7 ouvre le dictionnaire `-dicoOrigine` avec sa surcharge, ecrit le dictionnaire fusionne
`-dicoFusion` (standard + surcharge en un seul fichier), puis quitte. Le controle complet du
dictionnaire (le meme que celui de l'editeur de dictionnaires, qui bloque la sauvegarde en cas
d'erreur) tourne **deux fois** : a l'ouverture et avant l'ecriture de la fusion. Si le controle
echoue, la fusion n'est pas ecrite.

**Verdict fiable = presence du fichier de fusion.** Pas le nombre de lignes `[ERROR]` du journal
(voir plus bas).

## Commande

```
set X_USER=root
set SILENCE=1
C:\divalto\sys\xwin7.exe -action "fusiondico" -project "<chemin complet>.dhpt" -profile "<profil>" -user "root"
    -dicoOrigine "<dossier>\gtfdd.dhsd" -dicoFusion "<dossier>\fusion\gtfdd.dhsd"
    -output "<dossier>\xwin_gtfdd.txt" -outputall
```

- Tous les chemins **absolus** : un chemin relatif est resolu par les implicites du profil
  ("Fichier ... absent ou inaccessible" dans le journal).
- `-dicoFusion` ne doit **jamais** pointer dans un dossier `VersionXn` du repertoire
  d'installation : il ecraserait le standard.
- Une seule instance xwin7 a la fois (sequentiel).
- **Valeurs toujours entre guillemets, options nues.** xwin7 coupe au premier tiret une valeur
  passee sans guillemets (`C:\...\Temp\x-y\gtfdd.dhsd` est lu `c:/.../temp/x`) : ni journal ni
  fusion, code 0. Un chemin avec un espace est protege par hasard (Python ne met des guillemets
  qu'a celui-la) ; le scratchpad d'une session Claude Code (`...\claude\C--Developpements-...`)
  ne l'est pas. Entre guillemets, une option (`"-action"`) n'est plus reconnue : TIMEOUT.
  `xwin_fusiondico.py` construit la ligne de commande ainsi.
- `-project` : n'importe quel projet du poste dont le profil existe (ex. le projet de surcharge
  du client). Le profil fixe les implicites (`C:\divalto\sys\impltmp.txt`, recopie par
  `quitus.ps1`).

## Resolution de la surcharge

`<nom>u.dhsd` est cherche **d'abord dans le repertoire du dictionnaire principal**, sinon par
les implicites du profil. Un autre `<nom>u.dhsd` trouve a un chemin different dans les implicites
peut etre charge en plus (mecanisme multi-surcharges). Pour un controle non ambigu : copier le
standard de la version et la surcharge dans un meme dossier de travail. Pour le controle final :
pointer directement sur `VersionXn\<nom>.dhsd` une fois la surcharge placee a cote (c'est ce que
fera A5PMMAJ).

## Journal `-output`

Ecrit **a la fin** du traitement seulement (tuer xwin7 = journal perdu). Format :

```
[TOTAL_ERRORS]2
[ERROR]Dictionnaire : \...\versionx6\gtfdd.dhsd. Dans le champ UArt, les champs DLUOMois et couleti se chevauchent.
[ERROR]Dictionnaire : \...\versionx6\gtfdd.dhsd. Dans le champ UArt, les champs DLUOMois et couleti se chevauchent.
```

- Chaque erreur de controle apparait deux fois (ouverture + fusion) : dedoublonner.
- Tout est prefixe `[ERROR]`, y compris des messages informatifs qui n'empechent pas la fusion :
  "Le champ <Des> fait passer la version du dictionnaire en version 7 2024 : ... (Collation
  SQL_CI_AI)", "Le control des doublons des tables SQL fait passer la version du dictionnaire
  en version 8 2024". D'ou le verdict sur la fusion.

## Verdict

| Verdict | Quand | Que faire |
|---------|-------|-----------|
| `OK` | fusion ecrite | rien ; les messages du journal sont informatifs |
| `KO` | pas de fusion, et une erreur au journal ou la boite "il y a eu des erreurs lors du chargement" fermee | corriger (messages ci-dessous) |
| `INDETERMINE` | pas de fusion, journal absent ou sans erreur | rien n'est prouve : lire les boites fermees (`modals_closed`), relancer sur une copie placee sous le projet (`<projet>\migration\controle_dicos`) ; le champ `motif` le dit |
| `TIMEOUT` | xwin7 tue apres `--timeout` | relancer, verifier qu'aucune boite ne reste ouverte |
| `ERREUR_XWIN7` | code retour de xwin7 non nul | lire le journal s'il existe |

Le cas mesure qui a fait creer `INDETERMINE` : un dictionnaire place dans le scratchpad d'une
session Claude Code, lance sans guillemets (cf. [Commande](#commande)). Valide ou casse, il sortait
"KO" sans erreur : ni journal ni fusion ; avec le journal dirige ailleurs, `[TOTAL_ERRORS]0` et
la boite "Le fichier '.../claude/c' n'est pas au format dictionnaire !". Lance avec des
guillemets, le meme dictionnaire valide sort OK et le dictionnaire casse KO (10 erreurs, comme
sous le projet). `INDETERMINE` reste le filet de securite d'un cas non encore rencontre. Dans la
matrice, il n'est jamais une rupture, et une rupture qui le suit le signale.

## Boites modales

| Boite | Quand | Effet | Fermeture |
|-------|-------|-------|-----------|
| "Attention, il y a eu des erreurs lors du chargement et controle du dictionnaire" | controle a l'ouverture en erreur, **meme en mode pilote** | bloque xwin7, journal non ecrit | `PostMessage(hwnd, WM_CLOSE)` sur la fenetre de classe `#32770` du processus. `WM_COMMAND IDOK` et `BM_CLICK` sont ignores ; `SILENCE=1` est sans effet |
| "Le commentaire global/local n'existe plus. Champ : X" | le standard reference des commentaires (`.dhdt`) absents du repertoire d'installation : une boite **par champ** (jusqu'a 143 pour `ccfdd`) | aucun sur le controle | idem, d'ou une scrutation rapide (150 ms) |
| "le fichier surcharge des commentaires <nom>u.dhdt n'existe plus" | surcharge sans `.dhdt` | aucun | creer un `<nom>u.dhdt` vide a cote |

`xwin_fusiondico.py` fait tout cela et consigne le texte de chaque boite fermee. Si un jour
xwin7 n'affiche plus cette boite en mode pilote, le script reste valable (rien a fermer).

## Messages du controle

Les quatre cas connus, avec les messages exacts du controle :

| Cas | Message |
|---------|---------|
| chevauchement (taille d'une zone standard changee) | `Dans la table T, les champs A et B se chevauchent.` / `Dans le champ U, les champs A et B se chevauchent.` / `la position du champ A est erronee.` |
| double definition d'une zone (reprise par le standard) | `Le champ <X> existe deja dans le dictionnaire ! Cette definition du champ est ignoree.` / `La table <T> existe deja dans le dictionnaire !` / `La table <T> existe deja dans le fichier <F> ! Ce lien est ignore.` |
| double declaration dans une structure | `Le champ X est defini plusieurs fois dans la table T.` |
| depassement de taille memoire | `Table T invalide, la taille de la table (n) est plus grande que la taille memoire (m)` / `La taille des champs depasse de n caracteres la taille de la table T.` / `La taille des sous-champs depasse de n caracteres la taille du champ U.` |
| (autres) | `il y a un trou devant le champ X.`, index : champ absent de la table, position erronee, lettre cle manquante |

Le controle s'arrete au **premier ecart de position par objet** : un objet (table ou champ
structure) ne remonte qu'un chevauchement ou un trou a la fois ; les objets suivants sont
controles normalement. Apres correction, relancer : d'autres ecarts du meme objet peuvent
apparaitre.

Limite observee : un champ deplace d'une position dans une table specifique derriere un
`TableInsere=` n'a pas ete signale (des positions sont recalculees au chargement). Ne pas
prendre "0 erreur" pour une preuve de coherence des tables specifiques inserees.
