---
name: compiling-diva-projects
description: >
  Compile un projet Divalto avec xwin7.exe (buildall ou build incremental), parse le rapport de compilation, et presente les erreurs avec leur contexte (fichier source, ligne) ;
  compile aussi tous les projets d'un repertoire (surcharges et specifiques, l'un apres l'autre) et liste les objets compiles restes sans source.
  A utiliser apres avoir cree ou modifie des fichiers source DIVA pour verifier la compilation, ou pour recompiler tout un workspace, et quand le collaborateur demande "compile le projet", "compile tous les projets", "fais un buildall", "recompile tout", "lance la compilation", ou signale "il y a des erreurs de compilation".
---

# compiling-diva-projects

## Contenu

- Utilisation rapide
- Workflow complet (4 etapes)
- Compiler tous les projets d'un repertoire, objets orphelins ; Quitus (compilation de livraison)
- Parsing du rapport
- Scripts disponibles
- References

---

## Utilisation rapide

### Arbre de decision -- ou compiler un source ?

**Regle : compiler dans la structure REELLE du projet, pas dans un mini-projet fabrique.**
Le `.dhpt`, ses profils et le sous-projet d'un source sont ceux identifies par
**`understanding-integrator-workspace`** (decouverte du workspace : implicite actif +
enumeration des `.dhpt` + coherence) -- on ne les devine pas.

1. **Le source appartient deja a un `.dhpt`** (cas normal -- source du standard livre, ou
   specifique deja cable dans un `.dhps`) -> compiler via le **vrai `.dhpt`**, perimetre
   restreint (rapide, pas de buildall complet) :
   ```bash
   # chirurgical -- un seul source (~8s) : -source + -sousproject OBLIGATOIREMENT couples
   py compiling-diva-projects/scripts/compile_project.py \
       --project "<projet.dhpt>" --sousproject "<sousprojet.dhps>" \
       --source "<fichier.dhsf>" --profile "<profil>" --log-path "<log.txt>"
   # ou tout un sous-projet
   py compiling-diva-projects/scripts/compile_project.py \
       --project "<projet.dhpt>" --sousproject "<sousprojet.dhps>" \
       --profile "<profil>" --log-path "<log.txt>"
   ```
   Pour un fichier de **surcharge**, `--sousproject` vise le sous-projet **STANDARD**, pas
   la `.dhps` `u` que xwin7 refuse (cf. « Piege surcharge »).

2. **Le source est NOUVEAU** (cree, pas encore declare dans un `.dhps`) :
   - **Interactif** -> demander a l'utilisateur dans quel sous-projet le cabler, puis cas 1.
   - **Autonome / goal** (pas d'interlocuteur) -> **dernier recours** : harness standalone
     qui **emprunte** la config d'un vrai `.dhpt` (ci-dessous).

> **Le harness ne compile que des sources programme** (`.dhsp` / `.dhsq`). Un masque `.dhsf`,
> un dictionnaire `.dhsd` ou un include `.dhsi` n'a pas de sens compile hors de son contexte
> (un masque depend de son dictionnaire) : pour ceux-la, passer par le **vrai `.dhpt`** (cas 1),
> meme sur un fichier neuf -- au besoin en le cablant d'abord dans un `.dhps`. Une
> **surcharge** `.dhsp` (`OverWrite '<base>.dhop'`), elle, s'y compile : mesure du
> 2026-09-29, un harness `--from-dhpt` a compile `gtumpce.dhsp` (`OverWrite 'gttmpce.dhop'`)
> a 0 erreur -- **une seule** surcharge mesuree : une surcharge qui reference des modules du
> standard n'a pas ete essayee. **Ce succes ne prouve pas**, lui, que la surcharge est
> **prise** a l'execution (#1045).

> Le harness n'est **jamais** le premier choix : il ne compile qu'un source **isole** de son
> contexte. S'il a besoin d'un module `[communs]`, il **n'est pas isolable** -> revenir au cas 1.

### Dernier recours -- harness standalone (`--from-dhpt`)

Uniquement quand le source n'appartient a aucun `.dhps` **et** qu'on ne peut pas demander
ou le cabler. Le harness **ne code aucune valeur poste en dur** : profil, implicite (search
path), util, cheminbases sont **empruntes** a un `.dhpt` modele du workspace (celui identifie
par `understanding-integrator-workspace`). Un harness a la config inventee compile contre un
environnement fantome (implicite inexistant -> resolution des includes cassee, faux verdicts).

> **Ce que le harness prouve -- et ce qu'il ne prouve pas.** Ses objets sont ecrits dans un
> repertoire **jetable** : **l'ERP ne les charge jamais**. Un harness vert prouve que le
> source **compile**, pas qu'il **tourne** -- rien n'y a ete execute : ni appel depuis un
> menu, ni resolution de surcharge a l'execution. Pour valider le **comportement**, compiler
> dans le **vrai `.dhpt`** (les objets partent alors dans le pack reel) puis tester dans l'ERP
> (`testing-erp`). La sortie de `generate_harness.py` le rappelle (`avertissement`).

```bash
# 1. Generer le harness en EMPRUNTANT la config d'un .dhpt reel du workspace
py compiling-diva-projects/scripts/generate_harness.py \
    --from-dhpt "<projet_reel.dhpt>" --source "chemin/mon_fichier.dhsp" \
    --output-dir "{REPERTOIRE_SORTIE}"
#   -> JSON : { dhpt, borrowed_profile, next, ... }  (borrowed_profile = profil emprunte)

# 2. Compiler via le profil EMPRUNTE retourne (champ borrowed_profile)
py compiling-diva-projects/scripts/compile_project.py \
    --project "{REPERTOIRE_SORTIE}/projet/harness.dhpt" \
    --profile "<borrowed_profile>" --log-path "{REPERTOIRE_SORTIE}/log/harness.txt" \
    --action buildall

# 3. Parser le rapport (compile_project le fait deja ; utile en analyse separee)
py compiling-diva-projects/scripts/parse_compilation.py \
    --path "{log_file}"
```

Si le `.dhpt` modele declare **plusieurs** profils, preciser lequel emprunter avec
`--profile "<nom>"` (sinon `generate_harness.py` echoue en listant les profils).

> **Dependance locale non precompilee (#28).** Si le source appelle un `.dhop` **local** non
> precompile dans l'ERP (un autre `.dhsp` du meme lot, pas un objet standard), compiler le
> `.dhsp` **seul** echoue. Passer **toutes** les sources interdependantes ensemble :
> `--sources A.dhsp B.dhsp ...` -- le harness les compile en une passe.

> **Sous-projet `.dhps` orphelin (#216).** Une `.dhps` **existe sur disque** mais **aucun
> `.dhpt`** ne la liste dans `[sousprojets]` (`compile_project.py --declarations` le montre).
> Lire d'abord son **en-tete** : `xwin-s-sprojet` (surcharge) -> c'est normal, elle est
> compilee avec son sous-projet standard, viser le nom standard (cf. « Piege surcharge ») ;
> `xwin-sprojet` (ordinaire) -> elle n'est compilee **ni par `build` ni par `buildall`**, et
> `-sousproject` la refuse (« inexistant ») -- mesure du 2026-09-29. La declarer dans
> `[sousprojets]` (`managing-diva-projects`) : elle est alors compilee. A defaut, un harness
> `--sources <les .dhsp/.dhsq de son bloc [fichiers]>` (ses masques n'y sont pas compilables).

### Validation d'integration : incremental ERP (jusqu'a ~4.5 min)

Pour verifier qu'une modification ne casse pas les dependances ERP :

```powershell
C:\divalto\sys\xwin7.exe -action build `
    -project "{CHEMIN_PROJET}/divalto.dhpt" `
    -profile "<PROFIL>" `
    -output "C:\...\Log\Compilation.txt" -outputall
```

**Prerequis** : les objets compiles doivent etre a jour (compilation ERP reussie prealable). Ne jamais tuer un processus xwin7 (corruption des objets → recompilation complete >45 min).

**Demander confirmation** avant de lancer cette compilation. Duree : selon le nombre de sources a recompiler, **jusqu'a ~4.5 min** quand beaucoup de dependances le sont (cf. « La duree depend de la VOLUMETRIE »).

### Parametres obligatoires

- `-user` : **regle de fallback stricte** (verifiee 2026-04-17). (1) `-user XX` explicite = prioritaire. (2) `-user` omis + `X_USER.strip() != ''` = xwin7 lit la variable. (3) `-user` omis + `X_USER` vide/absente = **crash xwin7 ExitCode -805306369** avec corruption des objets compiles (recuperation : buildall complet >45min). `compile_project.py` resout l'utilisateur dans l'ordre `--user > util= du .dhpt > X_USER > USERNAME` (#235) et applique un fallback securisant sur `USERNAME` Windows en dernier ressort.
- Script .ps1 en **ISO-8859-1** si le nom de profil contient un accent (`développement`)
- **Aucun secret n'est requis ni ecrit dans le `.ps1` genere.** Seul `-user` (un code
  utilisateur, non secret) est transmis. A ne pas confondre avec les skills de transport,
  qui demandent un mot de passe de partage.

### Parser le rapport

```bash
py compiling-diva-projects/scripts/parse_compilation.py \
    --path "C:/chemin/Log/Compilation.txt"
```

---

## Workflow complet

### Etape 1 -- Verifier les prerequis

Avant compilation :
- `C:\divalto\sys\xwin7.exe` accessible
- Fichier .dhpt valide (voir managing-diva-projects)
- Tous les .dhps references existent
- Tous les fichiers source en ISO-8859-1 + CRLF (PROJ01, PROJ02)
- Profil lu dans les `[profil]` du `.dhpt` (`--list-profiles`), jamais presume (#355)

> **Découvrir le projet et le profil d'abord** : privilégier un `.dhpt` **existant** (le harness standalone est un dernier recours). Un `.dhpt` définit ses **propres** profils nommés — ne pas présumer « développement ». Lister/valider avant de compiler :
> ```
> py compiling-diva-projects/scripts/compile_project.py --project "<dhpt>" --list-profiles
> ```
> `compile_project.py` **valide** le profil contre le `.dhpt` et **échoue tôt** (avant xwin7) s'il est absent, en listant les profils disponibles — évite l'échec tardif « Profil X inexistant ».

> **Quel `.dhpt` viser sur un poste integrateur (#799).** `--project` doit etre le `.dhpt`
> **de surcharge du workspace** (celui du specifique, identifie par
> `understanding-integrator-workspace`), **non** celui du standard livre : le projet de
> surcharge declare les sources specifiques et ecrit dans `repobjetsurcharge`.
> `compile_project.py` refuse le `.dhpt` standard (`xwin-projet` sans aucun `repobjet`).

> **Working directory obligatoire** : tout appel xwin7 doit etre lance **depuis le dossier
> de `xwin7.exe`** (souvent `C:\divalto\sys`, mais **pas toujours** -- #301). Cette
> regle est partagee avec `syncing-diva-sql` (synchroauto). Un cwd different
> peut produire des comportements subtils (resolution de chemins relatifs,
> profils, includes). `compile_project.py` positionne automatiquement le cwd (via `Set-Location`, derive de `--xwin7-path`, #301).
>
> **Crash de fin de processus -- cosmetique (#1015)** : xwin7 peut mourir **a la
> fermeture**, le rapport deja ecrit -- forme observee : `AccessViolationException`
> (exit code 3), qui n'invalide pas la compilation. **Regle** : le verdict vient du **resume du
> rapport** -- **jamais** de l'exit code, ni pour condamner un build, ni pour l'absoudre.
> La taille des objets n'entre dans le verdict que sur un log **vide** (`--check-outputs`) ;
> sur un log non vide, aucun script du skill ne la controle.

### Etape 2 -- Choisir le perimetre et confirmer

| Approche | Mode | Duree | Usage |
|----------|------|-------|-------|
| Vrai `.dhpt` -- source / sous-projet | build | **~8-22s** | **Voie normale** : valider un source dans son projet reel |
| Vrai `.dhpt` -- incremental | build | **jusqu'a ~4.5 min** | Valider l'integration. La duree suit le nombre de sources a recompiler ; la borne est un cas ou beaucoup de dependances le sont |
| Projet de **surcharge** -- buildall | buildall | **secondes a ~1 min** | Un projet d'integrateur declare quelques dizaines de sources, pas des milliers |
| **ERP standard complet** -- buildall | buildall | **>45 min** | Premiere compilation ou corruption |
| Harness standalone (`--from-dhpt`) | buildall | **~42s** | **Dernier recours** : source neuf hors `.dhps` (cf. arbre) |

> **La duree depend de la VOLUMETRIE, pas du mode.** Estimer au **nombre de sources
> declares dans les `.dhps`**, jamais au fait qu'on ait tape `build` ou `buildall` : un
> `buildall` sur un projet de surcharge tient en secondes. Les valeurs `>45 min` et
> `~4.5 min` de ce tableau decrivent un **ERP standard complet** ; elles ne sont pas
> mesurees sur un projet d'integrateur.


**Strategie recommandee** :
1. **Vrai `.dhpt` + `-sousproject`/`-source`** pour la boucle de dev rapide (chirurgical, dans le contexte reel)
2. **Incremental complet** pour valider l'integration avant commit (demander confirmation)
3. **Buildall d'un ERP standard complet** uniquement si necessaire (demander confirmation + indiquer >45 min). Sur un **projet de surcharge**, un buildall tient en secondes : la confirmation n'a pas lieu d'etre
4. **Harness** seulement si le source n'appartient a aucun `.dhps` **et** qu'on ne peut pas demander (cf. arbre de decision en tete)

### Etape 3 -- Compiler

> **Regle critique pour profils accentues** : si le nom du profil contient un accent (typique : `développement` avec `e` accent aigu), passer l'argument litteralement depuis une session PowerShell echoue silencieusement (encodage perdu lors du passage a xwin7). **Obligation** : passer par `scripts/compile_project.py` (recommande) ou ecrire manuellement un `.ps1` en ISO-8859-1 + CRLF. Cf. `reference/xwin7-syntax.md` section "Encodage du script PowerShell" pour le detail.
>
> Recette express avec `compile_project.py` :
> ```bash
> py compiling-diva-projects/scripts/compile_project.py \
>     --project "<chemin .dhpt>" \
>     --profile "<PROFIL>" \
>     --log-path "<chemin log.txt>"
> ```
> Le script genere le `.ps1` ISO-8859-1, l'execute, capture stdout/stderr, et retourne un JSON `{ps1_script, log_file, exit_code, success, summary, ...}`.

**Cas standard -- compilation complete** (projet sans environnement) :
```powershell
C:\divalto\sys\xwin7.exe -action buildall `
    -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') `
    -output ('"' + $LogFile + '"') -outputall | Out-Null
```

Chaque valeur porte **ses guillemets** : xwin7 coupe au premier tiret une valeur recue sans guillemets
(rien n'est compile, aucun message), et PowerShell 5.1 n'en ajoute qu'a une valeur qui contient un
espace -- `"$Projet"` n'en envoie aucun. Detail : `reference/xwin7-syntax.md`.

**Cas standard -- compilation incrementale** :
```powershell
C:\divalto\sys\xwin7.exe -action build `
    -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') `
    -output ('"' + $LogFile + '"') -outputall | Out-Null
```

**Note** : `-user` est recommande mais pas toujours obligatoire. `compile_project.py` le resout automatiquement (`--user > util= du .dhpt > X_USER > USERNAME`, #235) ; passer `--user` pour forcer explicitement.

**Cas avec sous-projet** (compile uniquement les fichiers du sous-projet) :

> **Piege [communs]** : avec `-action build`, `-sousproject` ne recompile **pas** les
> fichiers des groupes `[communs]` du `.dhpt` parent (ex: `gtpmficsql.dhsp`,
> `gttcficsql.dhsp`). Si ces fichiers ont ete modifies, lancer un `build` sur le projet
> principal ou les ajouter temporairement dans `[fichiers]` du sous-projet.
>
> **Avec `-action buildall`, un fichier non demande peut etre repris** : le log le nomme
> par la trace `[INFO] ... sera automatiquement recompile`.
> **La reciproque n'a ete mesuree par personne** -- ni que `build` ignore toujours un
> commun, ni que `buildall` le reprenne toujours. **Lire le log** plutot que se
> fier a cet encadre : c'est la seule reponse sure, et elle coute moins cher qu'un build
> complet defensif. La trace est remontee dans `info_auto_recompiled` (observee sur un
> `buildall` du projet et sur un `buildall -sousproject`).

> **Piege surcharge -- viser le nom STANDARD, pas le nom `u` (#224/#308).** Mesure du
> 2026-09-29 sur un projet de surcharge X.13 : `-sousproject "<nom>u.dhps"` repond
> `Sous projet <nom>u.dhps inexistant dans le projet` (0 fichier compile) ;
> `-sousproject "<nom>.dhps"` -- le nom **standard** -- donne 0 erreur et compile le masque de
> surcharge `<...>u.dhsi` (declare dans la seule `<nom>u.dhps`) et les sources specifiques,
> **sans** recompiler les sources standard que la `.dhps` `u` liste. Le lien entre surcharge
> et standard est decrit par `managing-diva-projects` (en-tete `xwin-s-sprojet`,
> `cheminbases`).
>
> Sur un refus (« inexistant », 0 fichier compile), lire `[sousprojets]` du `.dhpt` vise,
> essayer l'autre nom, et laisser le log trancher.
>
> **Corollaire #308** : s'il n'existe **aucun** sous-projet standard a cibler (surcharge sans
> contrepartie standard dans `[sousprojets]`), `-sousproject` est **inoperant pour les deux
> noms** -> se rabattre sur `buildall` global (le cout cache de PROJ17), ou sur un harness
> `--from-dhpt` si `buildall` est lui-meme bloque (cf. #200) -- sources programme seulement.

> **Piege changement dictionnaire -> buildall obligatoire** : apres
> toute modification de structure dans un `.dhsd` (taille d'une table, ajout/
> suppression de champ, changement de positions), un `-action build` sur
> sous-projet NE recompile PAS le masque `.dhsf` si celui-ci n'a pas change.
> Le masque garde l'ancienne taille en cache et le runtime echoue avec
> `"enregistrement deja alloue avec la taille X par le module Y"`. Solution :
> utiliser `-action buildall -sousproject "<dhps>"` pour forcer la
> recompilation complete du sous-projet.

> **RecordSql renomme dans un `.dhsq`** (mesure du 2026-10-11, sous-projet reel, `build`) : le
> `build` recompile les consommateurs du **meme** sous-projet, qui tombent en `Erreur fatale 9 :
> Erreur dictionnaire : RecordSql absent. <x>.dhoq : <NOM>` -- avec la ligne pour un module, **sans
> ligne pour un ecran** ; en `buildall`, un module qui en importe un autre tombe a une ligne de
> l'**objet** `.dhop` importe. Un consommateur d'un autre sous-projet n'a pas ete teste. **La
> compilation qui echoue ecrase l'objet de l'ecran** (61 486 -> 1 024 octets) : l'ecran reste casse
> jusqu'a la correction. Avant de compiler : `linting-diva-code`, regle R09 (le consommateur, a sa
> ligne) ; avant de renommer : `generating-recordsql`, `locate_rsql.py --recordsql` (la liste des
> consommateurs).
```powershell
C:\divalto\sys\xwin7.exe -action build `
    -project ('"' + $Projet + '"') -sousproject ('"' + $SousProjet + '"') `
    -profile ('"' + $Profil + '"') -output ('"' + $LogFile + '"') -outputall | Out-Null
```

**Cas avec un seul source** (validation chirurgicale d'un fichier modifie) :

> **Couplage obligatoire `-source` + `-sousproject`** : sur un projet parent
> multi-sous-projets, `-source` seul echoue avec
> `"Nom du sous-projet non renseigne"`. Toujours passer **les deux**.
>
> **Basename uniquement** : pour `-source`, passer le **nom du fichier
> sans chemin** (ex `gtezracechien_sql.dhsf`). Un chemin absolu echoue avec
> `"Source ... inexistant dans le sous projet"`. Le fichier doit etre declare
> dans `[fichiers]` ou `[includes]` du `.dhps` cible.
>
> Iteration de masque : ~8s vs ~22s pour `-action buildall -sousproject`.
>
> **Build global bloque par des fichiers tiers casses (#200).** Si un `buildall` du `.dhpt`
> parent echoue sur des fichiers **hors de ta modif** (source standard absente, erreur de
> syntaxe dans un module tiers...), il n'invalide **pas** ta modif. Valider **uniquement**
> ton fichier en chirurgical `-sousproject <dhps> -source <basename>` (surcharge :
> `-sousproject` = le sous-projet standard ; `-source` d'un fichier de surcharge : non
> mesure) ; si le sous-projet lui-meme est inatteignable
> (surcharge sans cible standard, cf. #308), passer par un harness `--from-dhpt` -- une
> surcharge `.dhsp` y compile (mesure), un masque non. Ne pas conclure « ma modif casse le
> build » sur un echec tiers.
>
> **`-source` dit ce qu'on vise, pas ce que xwin7 fait.** Ne pas deduire d'un ciblage etroit
> ce qui a ete compile -- lire `compiled_files` (cf. « Perimetre reellement compile »).

```powershell
C:\divalto\sys\xwin7.exe -action build `
    -project ('"' + $Projet + '"') -sousproject ('"' + $SousProjet + '"') -source ('"' + $FichierSourceBasename + '"') `
    -profile ('"' + $Profil + '"') -output ('"' + $LogFile + '"') -outputall | Out-Null
```

**Utilisateur** : `compile_project.py` résout l'utilisateur dans l'ordre **`--user` > `util=` du `.dhpt` > `X_USER` > `USERNAME`** (#235) — il lit désormais le champ `util="..."` déclaré dans le `.dhpt` (avant de tomber sur le `USERNAME` Windows, qui n'est pas forcément l'utilisateur Harmony du projet), et **avertit** si `--user` contredit ce `util=`. Sans user résolu, xwin7 peut crasher (ExitCode -805306369).

> **Discipline d'environnement (crucial — #161/#345/#196).** La compilation résout les **sources** via l'**environnement / implicite actif** du poste, **pas** via `--project` seul : Harmony cherche un fichier dont le chemin n'est pas précisé « en suivant le premier chemin implicite puis, si nécessaire, en suivant le second, le troisième et ainsi de suite jusqu'à trouver le fichier » (documentation Harmony, « Chemins implicites »). Un implicite qui ne correspond pas au projet fait donc chercher ses fichiers ailleurs que dans le workspace. **Avant de compiler**, valider que l'environnement/implicite actif correspond au workspace du `.dhpt` : c'est le rôle du skill **`understanding-integrator-workspace`** (identification du fichier implicite + contrôle de cohérence implicite ↔ `.dhpt`, de façon générique). Ce skill **ne charge pas** l'environnement (c'est l'outillage du poste) — xwin7 doit tourner **dans l'environnement déjà chargé** (#196). Un fichier que la compilation n'a pas pu ouvrir bloque le verdict (cf. « Erreurs HORS compilation »).

### Etape 4 -- Analyser le rapport

```bash
py compiling-diva-projects/scripts/parse_compilation.py \
    --path "chemin/rapport.txt"
```

Si `success: true` → compilation reussie, possibilite de lancer la synchro SQL.
Si `success: false` → lire `errors` et `summary.message` avant de corriger : un echec **hors
compilation** n'est pas toujours dans le code (cf. « Parsing du rapport »).

> **Avant de conclure « compile » (#622)** : un source peut etre declare dans **plusieurs**
> projets, compiles avec des implicites differents -- une compilation verte ne couvre que
> celui qu'elle vise. `compile_project.py --project <dhpt> --declarations <fichier>` liste
> les `.dhpt`/`.dhps` du repertoire qui le declarent, et les projets a compiler
> (`a_compiler`, avec leurs implicites) : les compiler tous. Pour une **surcharge**, la liste
> peut **sur-inclure** : tout projet de surcharge du repertoire est retenu, la mesure ne dit
> pas lequel la compile -- un projet de trop, jamais un de moins. Seul le repertoire du
> `.dhpt` est examine.

> **`Erreur(s)=0` ne prouve pas que les objets ont ete REGENERES (#954).** Un `build`
> etablit la liste des fichiers a compiler « en fonction des dates de modification des
> fichiers » (documentation Xwin, « Pour construire un projet ») : un source plus **ancien**
> que son objet peut n'y pas figurer -- le rapport dit `Erreur(s)=0`, et l'objet garde
> l'**ancienne** structure. Ce cas ne vient pas d'une extraction git : un `git checkout`
> ecrit les fichiers a l'heure du checkout (mesure : le source devient plus **recent**). Correctif :
> [reference/compilation-errors.md](reference/compilation-errors.md).

---

## Compiler tous les projets d'un repertoire, objets orphelins

`compile_project.py --all-projects` : surcharges et projets specifiques, **jamais en parallele**, projets standard ecartes ;
un profil de **production** exige la confirmation du collaborateur (`--confirm-production`). `buildall` laisse les objets dont
la source a quitte le projet : `find_orphan_objects.py` les signale, sans rien supprimer -- [reference/compilation-multi-projets.md](reference/compilation-multi-projets.md).

---

## Quitus (compilation de livraison)

Passe de **livraison / pre-prod**, distincte de la boucle de dev : `quitus.bat` recompile
tous les `.dhpt` puis controle la coherence objets <-> sources. C'est un outil des
**PowerTools**, **pas** du package de base : un partenaire peut ne pas l'avoir. Detail,
caracteristiques et piege du `.bat` interactif : [reference/compilation-errors.md](reference/compilation-errors.md) (« Quitus »).

---

## Parsing du rapport

La ligne de resume (`Erreur(s)=`, `Warning(s)=`, `Diva=`, `Masques=`...) et ses champs sont
decrits dans [reference/compilation-errors.md](reference/compilation-errors.md) (« Format du rapport »).

> **Deux formats réels** : le `buildall` complet produit ce résumé français `Erreur(s)=…`. Le **`build` incrémental** ne le produit **pas** — il n'a que l'en-tête **`[TOTAL_ERRORS]N`** (+ lignes `[INFO]`/`[WARNING]`/`[ERROR]`). `parse_compilation.py` traite `[TOTAL_ERRORS]` comme résumé de **1re classe**.

> **Verdict = succès SEULEMENT si TOUT** : un résumé dit **0 erreur** (`[TOTAL_ERRORS]0` ou `Erreur(s)=0`), **ET** aucune ligne `[ERROR]`, **ET** aucune erreur **hors compilation** (`N ERREUR(S) autre(s)` / `absent ou inaccessible. Code=`, #310 -- cause ci-dessous), **ET** **pas d'interruption/abandon** (`Compilation interrompue` / `Construction du projet arrêtée` / `Fin anormale` → `build_incomplet:true`, #236). Un build **interrompu** affiche `Erreur(s) 0` mais les objets **ne sont pas à jour** → **jamais un succès**.

> **Erreurs HORS compilation : la cause, quand le rapport la nomme.**
> `info_other_errors_causes` les range (consultatif -- toutes bloquent le verdict).
> `chemins_implicites` : le fichier des chemins implicites du profil n'a pas ete ouvert. Ce
> n'est pas une erreur du code, mais la compilation n'a pas eu lieu dans l'environnement du
> projet, **meme a `Erreur(s)=0`** (#561) : verifier `implicites=` du profil (sur un harness,
> celui du `.dhpt` modele), puis recompiler -- ou compiler dans le vrai `.dhpt`.
> `objet_absent` : un fichier du projet manque et le rapport ne dit pas pourquoi -- verifier
> d'abord l'implicite actif (#310, #161). `autre` : forme non reconnue, lire la ligne.

> **« Le projet est à jour, aucune compilation à effectuer »** : ce **n'est pas un échec** en soi (build incrémental sans rien à recompiler). **MAIS** s'il s'accompagne de `N ERREUR(S) autre(s)` / `absent … Code=0x14` (fichiers absents), c'est un **faux positif** que `parse_compilation.py` bloque (`success:false`, cf. #310). Un « à jour » **propre** reste `success:true, up_to_date:true`.

### Perimetre reellement compile (`compiled_files`)

`compiled_files` (+ `compiled_files_count`) : les fichiers que le rapport nomme sur une ligne
`<chemin>  version :` -- compilation **tentee**, reussie ou non --, avec ou **sans** prefixe
`[INFO]` (le log de l'IDE n'en porte aucun). Pour conclure au perimetre, **lire le log**, pas
le `.dhpt` : les quatre cas mesures (`.dhps` listee ou non, surcharge, source declaree nulle
part) sont dans [reference/xwin7-syntax.md](reference/xwin7-syntax.md) (« Perimetre de compilation »).

> **L'ecart avec le resume est une INFORMATION, pas un verdict.** Quand `Diva=` +
> `Masques=` + `Sql=` + `Dictionnaires=` ne totalisent pas le nombre de fichiers nommes, le
> parser emet **`info_compiled_files_ecart`** -- prefixe `info_` = **consultatif, jamais
> bloquant**. Un ecart n'a ete observe que sur une fixture anonymisee ; les deux captures
> completes (2026-09-28, 2026-09-29) concordent ; sa cause n'est pas etablie. `success` n'en
> depend pas, et ne doit pas en dependre.

### Erreurs avec contexte

`parse_compilation.py` rend chaque erreur avec son message, son contexte et son fichier
source (cherche sur la ligne d'erreur, sa continuation `Fichier:`, puis la ligne precedente).

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `generate_harness.py` | Genere un harness standalone (dernier recours) qui **emprunte** sa config a un `.dhpt` reel | --from-dhpt --source\|--sources --output-dir [--profile] [--with-zdiva] | JSON (dhpt, dhps, **borrowed_profile**, next, avertissement, ...) |
| `compile_project.py` | Compile un projet reel (.dhpt) via xwin7 (gere le piege d'encodage du profil accentue). **Valide le profil** contre le .dhpt, **delegue le verdict** a `parse_compilation.py` (regle unique : `[TOTAL_ERRORS]` en 1re classe, refus du succes sur `[ERROR]` / erreurs hors-compilation / interruption). | --project [--profile --log-path] \| --all-projects --profile --log-dir [--order]  ; [--list-profiles] [--declarations] [--action build\|buildall] [--user] [--sousproject] [--source] [--xwin7-path] [--ps1-dir] [--confirm-production] [--no-execute] | JSON (ps1_script, log_file, exit_code, xwin7_demarre, log_perime, success, summary, + les cles du parseur) ; avec --all-projects : ordre, ecartes, projets[], non_lances |
| `find_orphan_objects.py` | Objets compiles sans source declaree dans les projets du repertoire (lecture seule, ne supprime rien) | --projects-dir --profile | JSON (repertoires[].sans_source, ecartes, non_resolus) ; exit 0 / 1 / 2 |
| `parse_compilation.py` | Parse rapport build/buildall | --path fichier.txt [--check-outputs] [--errors-only] [--dhsf-base-dir] | JSON (success, summary, errors, warnings, **compiled_files**, info_*) |

**generate_harness.py** (dernier recours -- cf. arbre de decision) :
- `--from-dhpt` **(obligatoire)** : `.dhpt` reel du workspace dont on **emprunte** la config (profil, implicite, util, progexec, cheminbases). Aucune valeur poste en dur. Typiquement celui identifie par `understanding-integrator-workspace`.
- `--profile` : nom du profil a emprunter si `--from-dhpt` en declare **plusieurs** (sinon echec listant les profils). Un seul profil -> emprunte d'office.
- `--source` / `--sources` : un ou plusieurs fichiers .dhsp/.dhsq a compiler isolement.
- `--with-zdiva` : inclure zdiva.dhsp dans les includes.
- **Ne compile pas** : retourne `borrowed_profile` (a repasser a `compile_project.py --profile`) et `next` (commande prete). Pas de `[communs]` (source isole ; un source qui en a besoin n'est pas isolable -> vrai `.dhpt`).
- Une surcharge (`OverWrite`) est acceptee : **une** surcharge mesuree compilable dans un harness `--from-dhpt` (#733), pas toutes.
- Exit codes : 0 = succes, 1 = erreur utilisateur (source/`.dhpt` introuvable, profil ambigu/absent, implicite manquant), 2 = erreur interne

**compile_project.py** :
- Cas d'usage : compiler un projet **reel** (.dhpt) -- typiquement un projet de surcharge integrateur. Pas pour les harnesses standalone (utiliser `generate_harness.py` pour ca).
- **Critique** : adresse le piege d'encodage -- passer un nom de profil accentue directement depuis PowerShell echoue. Ce script genere automatiquement un `.ps1` en ISO-8859-1 + CRLF qui contient le profil litteral, puis l'execute via l'operateur d'appel `powershell -NoProfile -Command "& '<ps1>'"` (**pas** `-ExecutionPolicy Bypass -File` -- **#217** ; le `.ps1` ne s'execute que si la strategie d'execution effective autorise un script local, et une strategie fixee par GPO l'emporte sur tout lancement : `reference/xwin7-syntax.md`, « Pattern operationnel »). xwin7 recoit alors l'octet `0xe9` natif et matche correctement.
- `--project` : chemin absolu du `.dhpt`
- `--profile` : nom du profil (peut contenir accent)
- `--log-path` : chemin du log que xwin7 doit produire
- `--action` : `build` (defaut, incremental) ou `buildall` (complet)
- `--sousproject`, `--source` : couplage `-sousproject`/`-source` pour compilation chirurgicale
- `--user` : resolution `--user XX > util= du .dhpt > X_USER > USERNAME` (#235)
- `--list-profiles` : liste les profils declares dans le `.dhpt` (lecture seule) puis sort — a faire avant de choisir `--profile`
- `--declarations <fichier>` : liste les `.dhpt`/`.dhps` du repertoire de `--project` qui declarent le fichier, et les projets a compiler (`a_compiler`, avec leurs implicites ; `non_compile`) -- lecture seule, #622
- `--no-execute` : genere uniquement le .ps1 (debug, exit 3)
- **Chemin du `.ps1` : 259 caracteres, pas 260.** PowerShell refuse de charger un `.ps1` dont le chemin (developpe : un alias 8.3 y reprend son nom long) fait 260 caracteres ou plus, avec le message trompeur « n'est pas signe numeriquement » (mesure du 2026-09-30 : 259 caracteres se charge, 260 est refuse). Le `.ps1` etant pose par defaut a cote du log, un dossier de logs profond suffisait a le faire refuser : le script le pose alors dans le dossier temporaire et le dit (`ps1_deplace`) ; un `--ps1-dir` trop long est refuse (exit 1, rien n'est lance).
- **Verdict délégué à `parse_compilation.py`** (source UNIQUE) : après attente du log (race #16), applique la même règle de verdict que le parser — `[TOTAL_ERRORS]` en 1re classe, **refus du succès** sur `[ERROR]` / erreurs hors-compilation (#310) / interruption-abandon (#236 → `build_incomplet`). **Toutes** les cles du parseur remontent (sauf `file` et `warnings`). Sortie forcée UTF-8.
- **Le rapport doit etre celui de CETTE compilation, ecrit par xwin7.** Un fichier laisse a l'emplacement du log par une passe precedente, et que la compilation n'a pas reecrit, n'est pas lu : `log_perime: true`, `success: false`. Un succes exige aussi `xwin7_demarre: true` ; `false` (Start-Process a echoue) ou `null` (le `.ps1` n'a rien rapporte : cause MESUREE, un chemin de `.ps1` de 260 caracteres ou plus, que le script evite ; strategie d'execution et antivirus : non mesures) donnent un echec, meme avec un rapport frais. `exit_code` est le code de xwin7, `null` quand il n'a pas demarre ; celui du `.ps1` est dans `powershell_exit_code`. Limite **non mesuree** : un xwin7 qui n'ecrirait que l'en-tete `[TOTAL_ERRORS]0` puis mourrait donnerait un succes (forme jamais observee).
- **`log_file` : le nom relu sur le disque apres la compilation** (#1021). xwin7 ecrit le nom du log en minuscules (mesure du 2026-09-29 : `Casse_Test.txt` demande, `casse_test.txt` ecrit) ; le chemin demande est rendu a cote (`log_file_demande`) s'il differe. xwin7 recoit en `-output` le chemin **resolu** (noms longs, comme `-project`), comme depuis la premiere version du script.
- **Log non parsable : les causes sont distinguees** (#355) -- `log_present`, `log_perime`, `xwin7_demarre`, et `parser_error` porte le message **reel** du parseur.
- Exit codes : 0 = compilation reussie, 1 = erreurs ou input invalide, 2 = erreur interne, 3 = no-execute

**parse_compilation.py** :
- `--errors-only` : ne retourne que les erreurs (pas les warnings)
- `--check-outputs` : liste de fichiers compiles attendus (.dhop, .dhoq). **N'a aucun effet tant que le log n'est pas vide** -- c'est un rattrapage de verdict, pas un controle de sortie. Quand il s'applique, il verifie existence ET taille >= 2048B (1024B = stub echec). **Aucune borne haute** : un objet plus gros que le precedent n'est jamais signale.
- **Verdict robuste** : `[TOTAL_ERRORS]` en résumé de **1re classe** (format `build` incrémental) ; refuse le succès si `[ERROR]`, erreurs hors-compilation (`N ERREUR(S) autre(s)` / `absent … Code=`, **#310**) ou interruption/abandon (`Compilation interrompue` / `Construction du projet arrêtée` / `Fin anormale`, **#236** → `build_incomplet:true`). Champs de sortie additionnels : `build_incomplet`, `other_errors`, `up_to_date`, `log_vide` (log vraiment vide -- **seul** etat ou `--check-outputs` peut rattraper le verdict), `summary_absent` (aucun resume reconnu ; `summary.errors` vaut alors `-1` = compteur **inconnu**, a ne jamais interpreter comme un etat).
- `--dhsf-base-dir <dir>` : sur une erreur **« Objet en dehors de la clip grille »** (masque),
  parse le `.dhsf` cible et **tranche la cause** que le message xwin7 ne dit pas : saturation
  **X** (`max_X > nb_col*4`) ou **Y** (`max_Y > nb_lig*9`), avec la page et un conseil.
  Comme le validateur de `manipulating-dhsf-screens` : ce qui est sous un `[tableau]` (dans son
  repere) et un axe de taille 65530 (taille automatique) ne comptent pas.
  Sans l'option, l'erreur est signalee mais la cause reste `unknown`.
- **`compiled_files` / `compiled_files_count`** : les fichiers que le rapport nomme sur une ligne `version :` (compilation tentee, reussie **ou non**), lus sur le log **complet** et dans les **deux** formes, avec et **sans** prefixe `[INFO]`. Cf. « Perimetre reellement compile ». Consultatifs : `info_compiled_files_ecart`, `info_other_errors_causes` (cause des erreurs hors compilation), `info_auto_recompiled` (fichiers annonces « sera automatiquement recompile »).
- Log vide = echec (xwin7 ecrit toujours un resume quand il termine normalement).
- Sortie **UTF-8** (les accents des messages `[ERROR]`/`[WARNING]` ne cassent plus un `json.loads(utf-8)` appelant)
- Exit codes : 0 = compilation reussie, 1 = erreurs / build incomplet, 2 = rapport illisible

---

## Tests

Chaque script a ses tests **executables**, sans xwin7 ni poste Divalto
(fixtures de logs reels, `.dhpt` modeles fabriques en temporaire, faux xwin7 lance par le
vrai `.ps1`), et d'autres suites confrontent les pages au code :

```
py compiling-diva-projects/tests/run_all.py
```

A lancer apres toute modification d'un script du skill. Detail des suites et des
fixtures : [tests/README.md](tests/README.md).

---

## References

- [Syntaxe xwin7.exe](reference/xwin7-syntax.md) -- parametres, actions, perimetre de compilation, encodage PS1
- [Erreurs courantes](reference/compilation-errors.md) -- format rapport, erreurs/solutions, prerequis, quitus
- [Compiler tous les projets](reference/compilation-multi-projets.md) -- types de projet, ordre, production, objets orphelins
