# Syntaxe xwin7.exe

## Emplacement

```
C:\divalto\sys\xwin7.exe
```

---

## Commandes de compilation

### Compilation complete (buildall)

```powershell
xwin7 -action buildall -project "chemin\projet.dhpt" -profile "<PROFIL>" -output "chemin\log.txt" -outputall
```

« Complete » veut dire : toutes les sources declarees, sans regarder les dates. Ce n'est pas
une reconstruction a blanc : elle supprime les objets des sources du sous-projet, pas ceux
dont la source a quitte le projet (#618) -- cf.
[compilation-multi-projets.md](compilation-multi-projets.md).

### Compilation incrementale (build)

```powershell
xwin7 -action build -project "chemin\projet.dhpt" -profile "<PROFIL>" -output "chemin\log.txt" -outputall
```

Ne recompile que les fichiers modifies depuis la derniere compilation. A privilegier en developpement iteratif.

### Parametres

| Parametre | Description | Obligatoire | Exemple |
|-----------|-------------|-------------|---------|
| `-action buildall` | Compilation complete du projet | Oui (ou `build`) | `buildall` |
| `-action build` | Compilation incrementale (fichiers modifies uniquement) | Oui (ou `buildall`) | `build` |
| `-user` | Code utilisateur. Chaine de fallback (`compile_project.py`) : (1) `--user XX`, (2) **`util=` du `.dhpt`** (#235), (3) `X_USER` env, (4) omis = `USERNAME` Windows. **Toujours entre guillemets** : xwin7 coupe au premier tiret une valeur sans guillemets (mesure : `-user root-x` lu `root`, compilation sous le mauvais utilisateur sans message ; `-user "root-x"` lu en entier) | Recommande | `-user "<CODE>"` |
| `-project` | Chemin du fichier .dhpt | Oui | `"C:\...\divalto achat-vente.dhpt"` |
| `-sousproject` | Nom du sous-projet **avec l'extension `.dhps`** -- pas le libelle nu affiche dans l'arbre Xwin, qui ne la montre pas. Le message d'erreur `Sous projet ... inexistant` ne distingue pas « n'existe pas » de « mauvais format de nom ». Limite le scope aux fichiers du sous-projet, sans impact sur la duree (le projet complet est charge). Sur les fichiers `[communs]`, voir le SKILL.md : le comportement differe entre `build` et `buildall`. Mesure du 2026-09-29 (X.13) : une `.dhps` absente de `[sousprojets]` est refusee (`inexistant`), et une `.dhps` de **surcharge** se vise par le nom **standard** -- cf. « Perimetre de compilation » ci-dessous. | Non | `-sousproject "a5_zoom dossier.dhps"` |
| `-source` | Vise **un seul source**, dans le contexte de son projet. Le ciblage dit ce qu'on **vise**, pas ce que xwin7 **fait** : ce qu'il a compile se lit dans `compiled_files` du rapport. La taille de l'objet ecrit n'est controlee que par le plancher de `--check-outputs` (SKILL.md) : aucune borne haute. | Non | `-source "gtez000_sqlu.dhsf"` |
| `-profile` | Nom du profil de compilation, lu dans les `[profil]` du `.dhpt` (`--list-profiles`) -- jamais presume. Un nom accentue impose le `.ps1` ISO-8859-1 (ci-dessous) | Oui | `"<PROFIL>"` |
| `-output` | Chemin du fichier rapport | Oui | `"C:\...\Log\Compilation.txt"` |
| `-outputall` | Inclure tous les details dans le rapport | Recommande | _(flag sans valeur)_ |
| `-select_environment` | Met a jour des cles registre (`Courant`/`ServeurXlogf`) mais **ne fait PAS** un chargement complet d'environnement -> **non utilise par ce skill** (cf. ci-dessous) | Non utilise | — |

### Guillemets : chaque valeur, et sa forme PowerShell

**Toute valeur passee a xwin7 s'ecrit entre guillemets** -- chemin, profil, sous-projet, source,
utilisateur, environnement. xwin7 coupe au premier tiret une valeur recue sans guillemets
(`C:\specifs\client-x\x.dhpt` est lu `C:\specifs\client`) : rien n'est fait, et rien ne le dit
(mesure du 2026-11-05, action `fusiondico`, PowerShell 5.1 : ni journal ni resultat, code 0).

Sous PowerShell, des guillemets dans la source ne suffisent pas : PowerShell 5.1 n'en ajoute qu'a
une valeur qui contient un espace, et `"$Projet"` n'en envoie aucun (ligne de commande mesuree,
identique a la forme nue). Les guillemets s'ecrivent **dans la valeur** :

```powershell
xwin7 -action build -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') -output ('"' + $LogFile + '"') -outputall | Out-Null
```

Ainsi ecrite, chaque valeur arrive entouree d'une seule paire de guillemets, qu'elle porte un
tiret, un espace ou un accent (mesure). Un profil accentue reste a passer par
`scripts/compile_project.py` (section « Encodage du script PowerShell »).

**Non verifie sous PowerShell 7** : a partir de la version 7.3, PowerShell transmet autrement les
guillemets ecrits dans une valeur ; la forme ci-dessus n'y a pas ete mesuree.

### Perimetre de compilation -- ce que xwin7 compile reellement

Mesure du 2026-09-29 sur un projet de surcharge X.13 (log et objets relus apres chaque
compilation) :

| Cas | Compile ? |
|---|---|
| `.dhps` listee dans `[sousprojets]` du `.dhpt` | **oui** (`build` et `buildall` ; `-sousproject` accepte) |
| la meme `.dhps`, **non** listee | **non** (ni `build` ni `buildall`) ; `-sousproject` la refuse (« inexistant ») |
| surcharge `<nom>u.dhps` (en-tete `xwin-s-sprojet`), jamais listee | **oui**, avec son sous-projet standard ; `-sousproject` doit viser le nom standard |
| source declaree dans aucun `.dhps` ni `.dhpt` | **non** |

Le lien entre une surcharge et son sous-projet standard est decrit par `managing-diva-projects` (en-tete `xwin-s-sprojet`, cle `cheminbases` du `.dhpt` de surcharge). La mesure ne dit pas s'il passe par le **nom** des fichiers : ne pas s'appuyer sur le suffixe `u` pour predire ce qui sera compile.

**#892 et #674 ont bien vu** : leurs sources etaient declarees dans des `.dhps` absentes de `[sousprojets]` et dont le **nom se termine en `u`** (les retours ne donnent pas l'en-tete : ce sont des surcharges d'apres leur nom, en-tete non lu), et elles ont ete compilees -- c'est le troisieme cas. L'explication avancee, « xwin7 balaye le repertoire du projet » ne tient pas : la meme `.dhps` **ordinaire**, posee a cote et non listee, n'est **pas** compilee (deuxieme cas).

**Ce qui tient dans tous les cas** : ne pas conclure au perimetre sur la seule lecture du `.dhpt` -- **lire le log**, que `compiled_files` rend directement exploitable (#892). `-source` et `-sousproject` disent ce qu'on **vise**, pas ce que xwin7 **fait** : ce qu'il a compile se lit dans `compiled_files`. Pour un fichier declare dans plusieurs projets (#622), `compile_project.py --declarations` liste ceux qui le declarent.

### -select_environment (non utilise par ce skill -- #346)

`-select_environment` **ne realise pas** un chargement complet d'environnement : il se contente de mettre a jour des cles de registre (`HKCU:\Software\Divalto\divalto.ini\Environnement` -> `Courant`, `System` -> `ServeurXlogf`). Verifier ces cles fait donc **croire a tort** que la bascule a reussi (#346), alors que l'implicite/les packs/les serveurs ne sont pas charges.

Un chargement complet d'environnement (ODBC, serveurs, packs, add-on, **implicite actif**) releve de l'**outillage d'environnement du poste**, pas de ce skill. **En pratique, ce skill ne bascule pas d'environnement** : assure-toi que le bon environnement est **deja charge** avant de compiler, et valide la coherence environnement/implicite <-> `.dhpt` avec le skill `understanding-integrator-workspace` (cf. « Discipline d'environnement » du SKILL.md).

---

## Autres actions xwin7

| Action | Role |
|--------|------|
| `buildall` | Compilation complete du projet |
| `build` | Compilation incrementale (fichiers modifies uniquement) |
| `synchroauto` | Synchronisation SQL (voir syncing-diva-sql) |
| `fusionbasesurcharge` | Fusion d'une base et d'une surcharge |
| `fusionprojets` | Fusion de projets (surcharge) |
| `generationprojets` | Generation de projets derives |
| `copierfichiers` | Copie des fichiers sources |
| `copiergroupes` | Copie des groupes objets |
| `creerprojetsurcharge` | Cree la surcharge version N depuis la surcharge N-1 -- voir ci-dessous |
| `mettreAJourMasquesSurcharge` | Reporte les pages du masque d'origine dans les masques de surcharge -- voir ci-dessous |

> **Montee de version d'une surcharge : la syntaxe vit dans `migrating-erp-downgrade`.**
> Les deux dernieres actions ci-dessus appartiennent au rebase de pack (passage d'un Service
> Pack a l'autre) : parametres, pieges et lecture du journal `FUpgrade.log` sont documentes
> dans `migrating-erp-downgrade/reference/montee-version-surcharge.md`.
>
> Elles sont **listees ici** parce que c'est la page ou l'on cherche une action `xwin7`.
> **La reference reste unique** :
> cette table nomme, l'autre page explique.

---

## Encodage du script PowerShell

**Regle critique** : si le script .ps1 contient le nom de profil avec accent (`développement`), le fichier .ps1 doit etre en **ISO-8859-1**.

> **Une SECONDE cause, distincte, impose parfois le meme encodage.** PowerShell 5.1 lit un `.ps1` **sans BOM** en ANSI : un chemin accentue ecrit **en dur dans le script** est corrompu avant meme que `xwin7` soit appele. La regle ci-dessus porte sur l'**argument transmis a xwin7** ; l'autre porte sur le **script relu par PowerShell**. Corriger l'une ne dispense pas de verifier l'autre -- detail dans le skill `writing-diva-files`.

```bash
# Verification : lire le champ "encoding" -- "valid" applique aussi les regles des sources DIVA (251 caracteres, CRLF final)
py writing-diva-files/scripts/verify_encoding.py --path script.ps1
# Attendu : "encoding": "iso-8859-1" ou "us-ascii" -- JAMAIS "utf-8"
# Sur un .ps1 s'ajoute l'avertissement "Extension .ps1 non reconnue comme fichier Divalto" : attendu

# Conversion si necessaire
iconv -f UTF-8 -t ISO-8859-1 script.ps1 > script_iso.ps1
mv script_iso.ps1 script.ps1
```

Si le .ps1 est en UTF-8, l'accent `é` est encode en 2 octets (`0xC3 0xA9`) au lieu de 1 (`0xE9`). xwin7 compare le nom du profil en ISO-8859-1, donc la correspondance echoue → erreur "Profil absent du projet".

### Pourquoi le passage en argument direct echoue

PowerShell 5.1 (la version par defaut sous Windows 10/11 sans installation supplementaire) stocke les chaines en **UTF-16 LE en memoire**. Quand une session PowerShell normale lance `xwin7.exe` avec un nom de profil accentue en argument litteral (un e accent aigu, par exemple), la couche de conversion vers les arguments natifs du processus enfant ne preserve PAS l'octet `0xe9` (ISO-8859-1) attendu par xwin7 -- selon la code page console active, la chaine peut etre re-encodee en UTF-8 (`0xc3 0xa9`) ou en CP1252 selon les cas, et la comparaison echoue silencieusement cote xwin7 (qui lit les octets bruts en ISO-8859-1).

**Symptomes terrain** :
- Tentative 1 -- PowerShell + `[char]0x00e9` pour construire la chaine -> ExitCode vide, log absent.
- Tentative 2 -- PowerShell + `Start-Process` + ArgumentList contenant `'developpement'` litteral -> ExitCode=1, log absent.
- Tentative 3 (reussie) -- creer un script `.ps1` en ISO-8859-1 + CRLF contenant le profil litteral, puis l'executer (reco courante #217 : via l'operateur d'appel `& '<ps1>'`, **pas** `-ExecutionPolicy Bypass -File` -- cf. Pattern operationnel ci-dessous). xwin7 parvient enfin a matcher le nom de profil avec celui du `.dhpt`.

### Pattern operationnel -- script .ps1 ISO-8859-1

```powershell
# script.ps1 -- a ecrire en ISO-8859-1 + CRLF !
$ErrorActionPreference = 'Continue'
Set-Location '<dossier de xwin7.exe>'   # derive du chemin de xwin7, pas code en dur (#301)
$proc = Start-Process -FilePath 'C:\divalto\sys\xwin7.exe' `
    -ArgumentList '-action build -project "C:\...\projet.dhpt" -profile "<PROFIL>" -output "C:\...\log.txt" -outputall' `
    -Wait -PassThru -NoNewWindow `
    -RedirectStandardOutput 'C:\...\log\stdout.txt' `
    -RedirectStandardError 'C:\...\log\stderr.txt'
Write-Host "ExitCode: $($proc.ExitCode)"
exit $proc.ExitCode
```

L'execution : `powershell -NoProfile -Command "& 'script.ps1'; exit $LASTEXITCODE"` (operateur d'appel), **sans** `-ExecutionPolicy Bypass -File` -- **#217**. Le `.ps1` ne s'execute que si la strategie d'execution effective autorise un script local : `RemoteSigned` (un script ecrit sur le poste n'a pas a etre signe), `Unrestricted` ou `Bypass` -- pas `Restricted`, valeur par defaut d'un poste client Windows, ni `AllSigned`. Une strategie fixee par Group Policy l'emporte sur toutes les autres, `-ExecutionPolicy` en ligne de commande compris (documentation Microsoft, `about_Execution_Policies`) : sous une GPO, l'operateur d'appel ne la contourne pas plus que `-File`. `Get-ExecutionPolicy -List` donne la strategie de chaque niveau. Le contenu du `.ps1` etant stocke en bytes ISO-8859-1, PowerShell lit l'octet `0xe9` natif et le transmet a xwin7 sans re-encodage casseur (identique avec `& '<ps1>'` ou `-File`). **Le `; exit $LASTEXITCODE` est obligatoire** : sans lui, PowerShell ecrase tout code de sortie xwin7 non nul en `1` et le diagnostic du crash `-805306369` est perdu.


### Recette automatisee -- `scripts/compile_project.py`

Pour eviter de regenerer ce pattern a la main a chaque compilation, **utiliser `scripts/compile_project.py`** qui :
1. Genere le `.ps1` en ISO-8859-1 + CRLF (cf. `write_iso()`)
2. Le pose dans le meme repertoire que le log (ou `--ps1-dir` si specifie) -- sauf si son chemin y atteindrait 260 caracteres : PowerShell refuse alors de le charger, et le script le pose dans le dossier temporaire (`ps1_deplace`)
3. L'execute via l'operateur d'appel `powershell -NoProfile -Command "& '<ps1>'"` (pas `-ExecutionPolicy Bypass -File` -- #217 ; strategie d'execution requise : ci-dessus)
4. Capture stdout / stderr / exit code, et si xwin7 a demarre (`xwin7_demarre`)
5. Parse le log -- s'il a ete ecrit par CETTE compilation (`log_perime` sinon) -- pour determiner `success`
6. Retourne un JSON structure, dont `log_file` : le nom du log **relu sur le disque** (xwin7 l'ecrit en minuscules, #1021)

Equivalent fonctionnel de `generate_harness.py` mais pour des projets reels (pas des harnesses standalone). Cf. SKILL.md section "Etape 3 -- Compiler" pour le mode d'emploi.
