# Chemins harmony -- resolution

Ce document detaille **R-3**, **R-4** et **R-5** -- les regles qui resolvent un chemin "harmony" (commençant par `/`) en chemin filesystem absolu. Il presente aussi le workflow R-13 (trouver la version canonique d'un fichier) qui compose ces regles.

## Concept -- chemins harmony

Les chemins du fichier implicite (et plus generalement de tous les fichiers Divalto) qui commencent par `/` sont des **chemins harmony** -- l'equivalent d'un lien symbolique sous Linux : un alias court qui pointe vers un chemin absolu Windows. Forme : `/<alias>/<reste>` (ex: `/specifs/<workspace>/fichiers/`).

Le skill manipule exclusivement les **alias harmony** ; il ne pose aucune presomption sur la racine filesystem reelle (lettre de lecteur, nom de dossier d'integrateur, etc.) -- celle-ci varie d'un poste a l'autre.

## Quelle table des chemins (hors `/divalto/`)

Un poste a **une** table des chemins, pas deux qui se completent. Doc Harmony (« Fichiers de configuration des serveurs et des chemins Harmony ») : les fichiers texte `divaltopath.cfg` et `divaltoserver.cfg` sont la solution preconisee, fconfig est « consideree comme obsolete », et « Lorsque ces fichiers sont presents, le fichier Fconfig.dhfi n'est plus utilise. Les deux fichiers doivent alors obligatoirement exister. »

| Dans `<DIVA_ROOT>/sys/` | Table des chemins | Regle |
|-------------------------|-------------------|-------|
| `divaltopath.cfg` **et** `divaltoserver.cfg` presents | `divaltopath.cfg` seul -- un alias absent n'est **pas** cherche dans fconfig (Harmony ne le resoudra pas) | R-3 |
| les deux absents | `fconfig.dhfd` (cle E : enregistrements `Y`) seul | R-4 |
| un seul des deux present | parametrage a corriger (la doc exige les deux) ; fconfig n'est pas consulte | erreur de l'audit |

Le `.cfg` peut etre vide s'il n'y a pas de chemin specifique (doc). L'audit et les scripts appliquent cette regle (`tables_harmony` de `scripts/_resolver.py`) ; un alias introuvable dans la table du poste -> P-A : demander au collaborateur.

**Cas particulier `/divalto/...`** : exclu de cette chaine. Mecanisme distinct -- la racine d'installation Divalto se decouvre via R-5 (registre Windows).

---

## R-3 -- Resoudre un chemin harmony via `divaltopath.cfg`

- **Question** : Comment resoudre un chemin harmony `/<alias>/<reste>` ?
- **Entree** : Un chemin harmony de la forme `/<alias>/<reste>` (ex: `/specifs/<workspace>/fichiers/`).
- **Procedure** :
  1. **Localiser `divaltopath.cfg`** dans `<DIVA_ROOT>/sys/` (R-5 donne `<DIVA_ROOT>`).
  2. **Lire le fichier** -- une entree par ligne, grammaire :
     ```
     <NAME>nom_alias<PATH>chemin_absolu_windows<MULTIBASE>...<SHARENAME>...
     ```
     `<MULTIBASE>` et `<SHARENAME>` peuvent etre vides (champs utilises pour les configurations multi-base / partage reseau).
  3. **Extraire l'alias** du chemin harmony : premier segment apres le `/` initial (ex: `/specifs/<workspace>/fichiers/` -> alias = `specifs`).
  4. **Chercher l'entree** dans `divaltopath.cfg` dont `NAME` correspond a l'alias (insensible a la casse).
  5. **Substituer** : remplacer `/<alias>/` par la valeur de `<PATH>` (en preservant le separateur trailing si necessaire).
  6. Si **aucune entree** ne correspond a l'alias : NE PAS inventer (P-A), et ne pas chercher dans fconfig -- les `.cfg` presents, Harmony ne le lit plus. L'alias n'est pas resolu : le signaler au collaborateur.
- **Sortie** : Chemin absolu Windows.
- **Garde-fou** :
  - **P-A** : si l'alias n'est pas dans `divaltopath.cfg`, ne pas inventer une racine plausible.
  - **P-B** : meme si l'alias est trouve, presenter la resolution au collaborateur pour confirmation, surtout si le chemin resultant ne correspond pas a ce qui existe sur disque.
  - **`divaltopath.cfg` absent** : si `divaltoserver.cfg` l'est aussi, la table est fconfig (R-4) ; sinon le parametrage est a corriger (voir « Quelle table des chemins »). Ne JAMAIS proceder a une resolution heuristique sans table.

### Exemples d'alias

| NAME | Type de PATH |
|------|--------------|
| `specifs` | racine `Specifs/` du partenaire (contient les workspaces) |
| `sources` | racine des sources du standard livre (contient les versions `v<YEAR>_erpX<N>_<patch>`) |
| `fichiers` | racine `fichiers/` du partenaire (contient `v<version>/` du standard) |
| `objets` | racine `objets/` du partenaire (contient les `.dhof`/`.dhoq` du standard) |
| `liasses`, `point de vente` | racines standard generiques |
| `vx12`, `vx13`, `vx2`, `vx9` | chemins standard generiques `Version X.<n>` -- a ne pas confondre avec les versions partenaire-locales `v<YEAR>_erpX<N>_<patch>` qui vivent sous l'alias `sources` |

Aucun alias n'a de place attitree : `sources`, comme n'importe quel autre chemin, peut etre declare dans `divaltopath.cfg` ou dans fconfig, selon le poste -- il n'y a pas de regle. Ce qui decide, c'est la table du poste : quand les `.cfg` sont presents, un alias qui manque a `divaltopath.cfg` n'est **pas** rattrape par fconfig, Harmony ne le resout pas. Le signaler au collaborateur.
L'alias `divalto` est absent (et le sera toujours) -- mecanisme distinct via R-5.

---

## R-4 -- Resoudre un alias via `fconfig` cle E (quand les deux `.cfg` sont absents)

> **Pre-requis strict** : R-4 ne s'execute QUE si `divaltopath.cfg` **et** `divaltoserver.cfg` sont tous deux absents de `<DIVA_ROOT>/sys/`. Des qu'ils sont presents, Harmony ne lit plus fconfig : NE JAMAIS l'utiliser pour completer un `.cfg`.

- **Question** : Sur un poste sans fichiers `.cfg`, comment resoudre un alias ?
- **Entree** : L'alias a resoudre + le chemin de `fconfig.dhfd` (via R-5 `CheminFpartd` du registre, ou compose `<DIVA_ROOT>/sys/fconfig.dhfd` -- les scripts font de meme).
- **Procedure** :
  1. **Localiser `fconfig.dhfd`** dans `<DIVA_ROOT>/sys/`. Mesure : les enregistrements sont dans le `.dhfd` ; `fconfig.dhfi` est l'autre fichier de la paire ISAM.
  2. **Lire les enregistrements du `.dhfd`** : une signature, un en-tete de 1024 octets, puis des enregistrements [longueur sur 2 octets gros-boutiens][donnees] jusqu'a la fin exacte du fichier (mesure sur 14 fichiers `.dhfd` d'un poste) ; le premier octet des donnees donne le type. Les alias de chemin sont les enregistrements de type `Y` (mesure : 350 octets), l'alias de +1 a +32, le chemin a partir de +33. **Ne pas chercher les octets `^Y`** : le `^` (0x5E) est l'octet bas de la longueur (350 = 0x015E), pas un marqueur -- un enregistrement d'une autre longueur y echappe. `scripts/_resolver.py` lit ainsi.
  3. **Filtrer les enregistrements de type "alias de chemin"** : suivent le format `<alias_padde> <chemin_absolu>`. Les autres types (imprimantes `P001`-`P016`, bases SQL, serveurs xlan) doivent etre ignores pour cette regle.
  4. **Chercher** l'entree dont `NAME` correspond a l'alias.
  5. **Substituer** comme en R-3.
  6. Si **aucune entree** ne correspond : NE PAS inventer (P-A). Signaler au collaborateur que l'alias n'est pas dans `fconfig`, et demander la regle de resolution effective.
  7. Si l'alias figure **deux fois avec des chemins differents** : refus -- on ne choisit pas au hasard, comme en R-8. Demander le bon chemin. Deux fois le meme chemin n'est pas une ambiguite.
- **Sortie** : Chemin absolu Windows (comme R-3).
- **Garde-fou** :
  - **P-A** : pas d'invention si l'alias est absent de fconfig.
  - **P-B** : confirmer la resolution avec le collaborateur.
  - **Lecture** : par `scripts/_resolver.py`, enregistrement par enregistrement -- `reading-isam-files` n'a pas de structure pour `fconfig`. Un `fconfig.dhfd` absent, verrouille par un autre programme, illisible ou hors format est **refuse avec un message**, et le refus remonte jusqu'a la sortie des scripts (`find_canonical_file.py`, `check_workspace_coherence.py`) : jamais « alias non trouve » pour un fichier qui n'a pas ete lu.

### Note : un fconfig a cote des `.cfg`

Les `.cfg` remplacent fconfig : le bouton « Export dans .cfg » du zoom des chemins ou des serveurs les cree a partir d'un fconfig existant (doc Harmony). Un fconfig peut rester sur le poste ensuite ; les `.cfg` presents, il n'est plus lu, et une divergence avec eux ne change rien a la resolution.

---

## R-5 -- Decouvrir `<DIVA_ROOT>` et le chemin de `fconfig` via le registre Windows

- **Question** : Comment trouver de facon deterministe (a) la racine d'installation Divalto `<DIVA_ROOT>` -- sur n'importe quel lecteur -- et (b) le chemin exact de `fconfig.dhfd` pour s'epargner toute heuristique de localisation ?
- **Entree** : Acces a la base de registre Windows.
- **Procedure** :
  1. **Interroger la base de registre** sur l'une des deux cles (essayer dans cet ordre) :
     - `HKLM\SOFTWARE\WOW6432Node\Divalto\divalto.ini\System` (cas observe : Divalto 32-bit sur Windows 64-bit, redirection WOW6432Node)
     - `HKLM\SOFTWARE\Divalto\divalto.ini\System` (cas Divalto 64-bit natif, ou Windows 32-bit)
     
     Commande (depuis bash Windows) : `reg query "HKLM\SOFTWARE\WOW6432Node\Divalto\divalto.ini\System"`.
  2. **Lire deux valeurs cles** -- et **seulement ces deux** (cf. P-C ci-dessous) :
     - `CheminUl1` (REG_SZ) : racine d'installation Divalto = `<DIVA_ROOT>`. **ATTENTION** : c'est `Ul1` avec un `l` minuscule, pas `UI1` avec un `I` majuscule -- confusion visuelle frequente selon la fonte (l et I se confondent en sans-serif).
     - `CheminFpartd` (REG_SZ) : chemin absolu vers le `.dhfd` de `fconfig` (ex: `c:\Divalto\sys\fconfig.dhfd`). Le `.dhfi` correspondant se deduit par meme base + extension `.dhfi`.
  3. **Verifier l'existence des chemins** retournes (garde-fou "verification d'acces obligatoire" de R-2).
- **Sortie** :
  - `<DIVA_ROOT>` resolu (ex: `c:\Divalto`).
  - Chemin absolu de `fconfig.dhfd` ET `fconfig.dhfi` confirmes.
- **Garde-fou** :
  - **P-A** : si la cle de registre est introuvable sous les deux paths, NE PAS inventer. Demander au collaborateur (Divalto peut-etre installe via une procedure non-standard, ou portable / sans installation registry).
  - **P-B** : meme apres lecture, presenter au collaborateur les deux valeurs pour confirmation avant utilisation.
  - **P-C (liste blanche registre)** : seules les deux valeurs `CheminUl1` et `CheminFpartd` des cles ci-dessus sont autorisees a la lecture. **Interdit** : enumerer les sous-cles ou les autres valeurs de `HKLM\SOFTWARE\[WOW6432Node\]Divalto\divalto.ini\System`, faire un `reg query /s`, ou explorer une cle voisine "au cas ou". Si la cle est absente -> P-A (demander), pas exploration. Cf. SKILL.md section *Principes transverses -- P-C*.
  - **Acces au registre** : si l'environnement ne donne pas acces a `reg query` (sandboxing, droits, OS non-Windows), tomber en P-A.

### Exemple de retour registre

```
HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Divalto\divalto.ini\System
    CheminFpartd    REG_SZ    <chemin_vers_fconfig.dhfd>
    CheminUl1       REG_SZ    <racine_divalto>
```

### Effet de bord utile

R-5 court-circuite la dependance de R-4 a `<DIVA_ROOT>` -- le chemin de `fconfig.dhfd` peut etre lu directement du registre (`CheminFpartd`), sans avoir a composer `<DIVA_ROOT> + /sys/fconfig.dhfd`. Si jamais les deux divergent (cas exotique), le registre fait foi puisque c'est ce que xwin7 utilise au runtime.

### Fallback -- poste sans registre Divalto

Un poste peut ne porter aucune cle registre Divalto. `_resolver.py --discover` echoue alors (pas de cle) -- ce n'est **pas** une impasse :

1. **Deduire `<DIVA_ROOT>` et les alias depuis la structure physique du disque** (ex. la racine du poste qui porte `Standard/`, `Objets/`, `sys/`) -- repartir de l'**arborescence reelle**, jamais d'un chemin devine.
2. **P-B obligatoire** : presenter au collaborateur les valeurs deduites (racine, alias) et **attendre confirmation** avant usage. La structure physique **varie d'un poste a l'autre** -- ne presumer aucune racine ni convention.
3. Une fois confirmee, capturer en R-16 (`poste-conventions.md`) pour ne pas re-deduire a chaque session.

Le registre reste la source **preferee** quand il existe (deterministe) ; le fallback structure-physique est la voie **normale** quand il est absent -- pas une degradation en erreur.

### Gotcha -- certains parametres Divalto sont dans le registre, pas dans `divalto.txt`

Plusieurs parametres `[System]` documentes "a mettre dans `Divalto.ini`" sont en realite lus
par Harmony **exclusivement dans le registre** -- les ecrire dans `C:\divalto\sys\divalto.txt`
est **inerte** (aucun effet). Exemple : **`cheminLangues`** (chemin des traductions) vit sous
`HKCU\Software\Divalto\divalto.ini\System`, pas dans `divalto.txt`. Pour le poser :
`Set-ItemProperty -Path "HKCU:\Software\Divalto\divalto.ini\System" -Name "cheminLangues" -Value "<chemin>"`
ou via `xDivaltoMajIni.exe`, puis redemarrage.

> **Ne pas confondre avec la liste blanche P-C** : ce gotcha est purement informatif (comprendre
> le poste). Le skill **ne lit pas** `cheminLangues` ni n'explore `HKCU` -- ses seules lectures
> registre restent `CheminUl1` / `CheminFpartd` sous `HKLM` (R-5) et le DSN ODBC (R-10). Si tu dois
> modifier `cheminLangues`, c'est une action **utilisateur** explicite, hors du perimetre de
> resolution de chemins de ce skill.

---

## R-13 -- Trouver la version canonique d'un fichier pour ce workspace

> **Regle d'application** -- c'est la motivation premiere du skill. Toutes les autres regles sont des **briques** ; R-13 est le **cas d'usage** qui les compose pour repondre a la question concrete : "quand je dois lire / copier / referencer un fichier, lequel est LE bon pour ce workspace ?".

- **Question** : Pour un fichier donne (par exemple `gtez077_sql.dhsf` quand on cree un compagnon `_sql_base.dhsf`, ou `gtfdd.dhsd` quand on cross-checke une surcharge dictionnaire), **quelle est la version exacte que ce workspace utilise reellement** -- celle qui sera vue par xwin7 a la compilation et au runtime ?
- **Entree** : Workspace + nom du fichier (sans chemin).
- **Procedure** :
  1. **Identifier le fichier implicite** via R-1 (avec confirmation collaborateur par P-B). Voir [implicit-file.md](implicit-file.md).
  2. **Parser le fichier implicite** ligne par ligne (R-2) -> liste **ordonnee** de chemins / URL SQL.
  3. **Resoudre chaque ligne filesystem** en chemin absolu :
     - Chemins harmony (`/<alias>/<reste>`) -> R-3 puis R-4 si absent du `.cfg`.
     - Cas `/divalto/...` -> resolu via R-5 (registre).
     - Chemins Windows absolus -> tels quels.
     - Lignes URL SQL -> **ignorees** dans cette procedure (filesystem search seulement).
  4. **Parcourir la liste de chemins resolus DANS L'ORDRE** (cf. semantique d'ordre de R-6, dans [implicit-file.md](implicit-file.md)) :
     - Pour chaque chemin, chercher le fichier par nom (recursivement sous le chemin, ou directement selon le contexte attendu).
     - **Le PREMIER hit gagne** -- c'est la version canonique pour ce workspace.
     - Arret au premier hit ; les chemins suivants ne sont pas regardes.
  5. Si aucun chemin ne contient le fichier -> **P-A** : signaler au collaborateur que le fichier est introuvable dans le search path du workspace. NE PAS aller chercher dans un dossier "Standard generique" hors search path.
- **Sortie** : Chemin absolu de la version canonique du fichier pour ce workspace.
- **Garde-fou** :
  - **P-A renforce** : ne JAMAIS faire un `find` aveugle sur un tree "standard generique" hors search path. Le search path du workspace est la **seule** source de verite.
  - **P-B** : pour toute operation critique (copie de fichier comme base d'une surcharge, lecture de reference pour cross-check), presenter au collaborateur le chemin canonique trouve avant utilisation. Lui mentionner explicitement la version du standard derivee du nom du dossier resolu (ex: `v2026_erpX13_p223a` -> X.13 patch 223a).
  - **Ordre = surcharges gagnent** : la procedure traite naturellement les surcharges : si le fichier existe a la fois dans la zone surcharge du workspace et dans le standard versionne, le premier hit est la surcharge -- comportement voulu et identique a celui de xwin7 a l'execution.

### Cas d'usage typiques de R-13

| Tache | Application |
|-------|-------------|
| **Creer le compagnon `<base>_base.dhsf`** d'une surcharge masque (et autres `_base`) | Surcharge **neuve** : source = R-13 sur le nom du standard (`<base>_sql.dhsf`). Surcharge **existante** : le compagnon doit etre le standard sur lequel elle a ete construite -- celui dont l'horodatage d'en-tete vaut le `date_modif_base` de la surcharge. Si le premier hit R-13 ne le porte pas, le dire au collaborateur avant de copier : copier un autre standard, c'est rafraichir le compagnon sans rejouer le merge (cf. skill `manipulating-dhsf-screens`, [dhsf-overwrite-pattern.md](../../manipulating-dhsf-screens/reference/dhsf-overwrite-pattern.md), section « Controler un couple surcharge / compagnon »). |
| **Cross-checker une surcharge dictionnaire** (`validate_dhsd.py --dhsd-standard <std>`) | `<std>` = R-13 sur le nom du `.dhsd` standard (ex: `gtfdd.dhsd`). |
| **Lire le contenu d'un masque/source standard pour reference** (debug, comprehension de pattern) | R-13 sur le nom du fichier. |
| **Identifier la version d'ERP que le workspace cible** | R-13 produit un chemin dont le segment versionne (ex: `v<YEAR>_erpX<N>_<patch>`) donne la version sans ambiguite. |

R-13 remplace donc **tout** appel a `find` aveugle dans un dossier "Standard generique" lorsque le contexte est un workspace integrateur.

### Note de perimetre -- canal de resolution par type d'artefact

R-13 decrit la resolution via le **search path de l'implicite**. Ce canal s'applique strictement aux **sources** Divalto (`.dhsf`, `.dhsp`, `.dhsd`, `.dhsq`).

Pour les autres types d'artefacts, le canal de resolution est different et passe par le **profil du `.dhpt`** (cf. R-15, [profile.md](profile.md)) :

| Type d'artefact | Canal de resolution |
|-----------------|---------------------|
| Sources (`.dhsf`, `.dhsp`, `.dhsd`, `.dhsq`) | Search path de l'implicite (R-13) |
| Objets compiles (`.dhof`, `.dhoq`) | Champs `repobjet` / `repobjetsurcharge` du profil (R-15) |
| Fichiers de navigation / browse | Champs `repbrowse` / `repbrowsesurcharge` du profil (R-15) |

Quand je cherche un fichier, identifier d'abord son **type** pour choisir le **canal** correct.

## Depuis Git Bash, un chemin harmony n'arrive pas intact

La couche MSYS prefixe tout argument commencant par `/` par la racine d'installation de
Git. Comme **tous** les chemins harmony commencent par `/`, aucun n'arrive tel quel :

```
py _resolver.py --harmony-path "/specifs/zz/ws/sources/"
-> recu : C:/Users/<login>/AppData/Local/Programs/Git/specifs/zz/ws/sources/
```

Le resolveur le detecte et dit quel chemin vous avez tape. Trois sorties, toutes mesurees
sur un poste :

| Sortie | Effet |
|---|---|
| **PowerShell** | l'argument passe intact. Le plus simple. |
| `MSYS2_ARG_CONV_EXCL="*"` devant la commande | argument intact, chemin du script intact |
| `MSYS_NO_PATHCONV=1` | argument intact, mais un chemin de script ecrit en POSIX (`/c/...`) n'est plus converti -> « can't open file » |

Ce qui **ne marche pas**, mesure aussi : cibler l'option (`MSYS2_ARG_CONV_EXCL="--harmony-path"`).
L'exclusion porte sur l'argument qui contient le motif, pas sur le suivant.
