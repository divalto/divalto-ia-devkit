---
name: understanding-integrator-workspace
description: >
  Quand utiliser : en debut de toute session sur un workspace integrateur Divalto
  (alias harmony /specifs/{workspace}/), avant toute lecture, copie ou generation de
  fichier, et des qu'un autre skill a besoin du standard, du specifique, de la version
  ERP ou de la connexion SQL du workspace : ce skill les fournit (contrat de session).
  Critique sur un poste ou cohabitent plusieurs versions de l'ERP, plusieurs bases
  clients et plusieurs projets.
  Quoi faire : identifier le fichier implicite (search path), resoudre les chemins
  harmony via divaltopath.cfg ou fconfig, lire les profils des .dhpt, retrouver la
  connexion SQL (porte Harmony ODBC et porte ADO.NET, serveur\instance compris),
  classifier les chemins standard / specifique avec validation du collaborateur,
  auditer la coherence projet / implicite (cheminbases, correctif le plus recent).
  Evite erreurs de version, copies aveugles de compagnons et bases mal identifiees.
  Registre Windows : liste blanche stricte (R-5, R-10), aucune exploration.
---

# understanding-integrator-workspace

## Contenu

- Vocation
- Quand utiliser ce skill
- Principes transverses (P-A, P-B, P-C)
- Workflow -- protocole de session
- Contrat de session -- ce que lisent les autres skills
- Workflow -- trouver la version canonique d'un fichier
- Workflow -- capture/relecture des conventions du poste (memoire de session)
- Workflow -- detection de la version ERP pour diva-mcp (R-17)
- Table de synthese des regles (R-1 a R-17)
- References documentaires

## Vocation

Sur un poste d'integrateur Divalto, il y a **systematiquement** plusieurs versions de l'ERP installees cote a cote, plusieurs bases de donnees clients, plusieurs projets d'integration. Aller lire ou copier des fichiers de maniere aveugle sans savoir si c'est le bon est **le meilleur moyen de commencer sur de mauvaises bases** -- erreur de version, surcharge cassee, doublons, references croisees inconsistantes, fichiers compagnons sources d'une mauvaise version, etc.

Ce skill donne les **competences pour comprendre l'architecture d'un projet d'integration** afin de :

1. **Trouver les eventuelles erreurs de parametrage** -- coherence implicite ↔ profils du `.dhpt` ↔ `divaltopath.cfg` ↔ `fconfig` ↔ `divaltoserver.cfg` ↔ `connexions.xml` ↔ DSN ODBC ↔ registre Windows. Toutes ces couches doivent matcher ; une divergence est un bug latent qui se revelera tard et coutera cher a diagnostiquer.
2. **Eviter les erreurs au moment de generer du code** ou de **copier des fichiers compagnons** (`_base.dhsf` etc.) : utiliser systematiquement le search path declaratif du workspace, pas un `find` aveugle qui sortirait une version aleatoire parmi les multiples versions installees.
3. **Controler et challenger l'installation existante**, proposer mieux quand c'est pertinent.
4. **Poser les bonnes questions** quand l'environnement est ambigu, plutot que de presumer (P-A/P-B).

Le skill est **un outil de comprehension et de prudence**, pas seulement une boite a outils de resolution de chemins.

## Quand utiliser ce skill

Au plus tard **avant** :

- Toute creation de surcharge (`.dhsf`, `.dhsd`, `.dhsq`, `.dhsp`, `.dhpt`, `.dhps`) qui necessite un fichier compagnon `_base` ou une reference au standard
- Toute lecture d'un fichier "du standard" pour comprendre un pattern ou faire un cross-check
- Toute identification de la version ERP cible du workspace
- Toute operation de copie / reference entre la zone specifique et la zone standard
- Toute generation de fichier qui depend de chemins (cheminbases, repobjet, etc.)
- Tout audit de coherence sur un workspace existant

Si la session demarre sur une question qui ne touche pas la distinction standard/specifique (ex: explication d'un concept general), le protocole peut etre differe jusqu'au premier moment ou la distinction devient pertinente. Mais des qu'elle est pertinente : protocole obligatoire avant action.

## Principes transverses

Trois interdictions absolues qui encadrent toute application des regles. Aucune regle ne peut etre executee en violant ces principes -- ils priment sur toute heuristique, intuition, ou recoupement "evident".

### P-A -- Interdiction d'inventer

Si une heuristique ne trouve aucun candidat (fichier, chemin, profil, version, etc.), **ne jamais inventer un nom plausible**. La seule action acceptable est : signaler explicitement au collaborateur qu'aucun candidat n'a ete trouve, et lui demander de fournir la valeur.

| Anti-pattern interdit | Action correcte |
|----------------------|-----------------|
| "Je n'ai pas trouve `impltmp.txt`, je vais essayer un autre nom plausible" | "Aucun fichier implicite trouve. Peux-tu me donner le chemin absolu ?" |
| "Le `.dhpt` reference `impltmp.txt` introuvable -- je vais creer un fichier vide" | "Le `.dhpt` reference `impltmp.txt` introuvable. As-tu le chemin reel, ou faut-il le creer (avec quel contenu) ?" |
| "Pas de `divaltopath.cfg` -- je vais resoudre l'alias par heuristique" | "Sans `divaltopath.cfg`, je ne peux pas resoudre cet alias. Ou se trouve la table de resolution sur ce poste ?" |

### P-B -- Interdiction de presumer

Meme si une heuristique trouve UN candidat avec tous les signes de confiance (refere ET present, recoupement parfait, unique resultat), **ne jamais proceder a l'etape suivante sans confirmation explicite** du collaborateur. Le silence ne vaut pas approbation.

| Anti-pattern interdit | Action correcte |
|----------------------|-----------------|
| "J'ai trouve UN seul candidat coherent, je suppose que c'est le bon et je continue" | "J'ai trouve UN candidat : `<chemin>`. Est-ce bien le fichier a utiliser ?" |
| "Le collaborateur n'a rien dit depuis ma derniere demande, donc c'est OK" | Re-demander explicitement (silence != approbation). |

Les deux principes sont des corollaires de la meme regle racine : **ask, don't guess**. P-A couvre le cas "rien trouve" (tentation d'inventer), P-B couvre le cas "quelque chose trouve" (tentation de presumer). Les deux modes d'echec sont aussi dangereux l'un que l'autre.

### P-C -- Discipline registre Windows (liste blanche stricte)

Le registre Windows d'un poste integrateur contient de l'information sensible **au-dela de Divalto** : configurations d'autres applications (Office, IDE, navigateurs), credentials systeme, parametres utilisateur, historiques d'apps tierces, traces d'usage. Pour respecter la confidentialite du poste partenaire et rester focalise sur la mission du skill, **Claude lit UNIQUEMENT les cles / valeurs strictement necessaires aux regles documentees, jamais en exploration libre**.

#### Liste blanche -- seules lectures autorisees

| Regle | Cle autorisee | Valeurs autorisees |
|-------|---------------|--------------------|
| **R-5** (decouverte Divalto) | `HKLM\SOFTWARE\WOW6432Node\Divalto\divalto.ini\System` + fallback `HKLM\SOFTWARE\Divalto\divalto.ini\System` | `CheminUl1`, `CheminFpartd` -- rien d'autre sous ces cles |
| **R-10** (DSN ODBC) | `HKLM/HKCU \SOFTWARE\[WOW6432Node\]ODBC\ODBC.INI\<DSN>` (4 vues) pour un `<DSN>` precis identifie par R-9 | Champs de configuration ODBC standard : `Driver`, `Server`, `Database`, `Trusted_Connection`, `Encrypt`, `TrustServerCertificate`. Les autres valeurs sous la cle DSN ciblee sont tolerees si elles font partie de la chaine ODBC standard. |
| **R-10** (listing DSN, conditionnel) | `HKLM\SOFTWARE\[WOW6432Node\]ODBC\ODBC.INI\ODBC Data Sources` | Listing **uniquement si necessaire** pour resoudre un DSN ambigu -- pas par precaution |

#### Liste noire -- interdictions explicites

| Anti-pattern interdit | Pourquoi |
|----------------------|----------|
| `reg query HKLM\SOFTWARE` (ou tout chemin de premier niveau non-cible) | Enumeration globale -- expose tout le poste |
| `reg query <cle> /s` (recursion) | Aspire l'arbre entier d'une branche -- meme probleme |
| Lecture sous `HKLM\SOFTWARE\Microsoft\...`, `HKCU\SOFTWARE\Microsoft\...` | Donnees Microsoft Office, Windows, navigateurs : hors-perimetre absolu |
| Lecture sous des cles d'IDE, mailers, autres apps tierces | Idem -- jamais necessaire pour le skill |
| Decouverte par voisinage (lire les sous-cles d'une cle voisine "au cas ou") | Aucune valeur documentee ne necessite ca -- signal d'arret |
| "J'ai juste verifie ce qui existait" | Chaque lecture doit etre **justifiable par une regle precise du skill** |

| Anti-pattern interdit | Action correcte |
|----------------------|-----------------|
| "La cle R-5 est introuvable, je vais regarder les cles voisines pour voir ce qui existe" | "La cle R-5 est introuvable sous les deux paths documentes. P-A : demander au collaborateur ou se trouve l'installation Divalto." |
| "Je vais lister `HKLM\SOFTWARE` pour voir si Divalto est ailleurs" | NON. P-A : demander. |
| "Le DSN n'est pas dans les 4 vues attendues, je vais chercher dans les DSN.INI d'autres apps" | NON. P-A : demander. |

#### Principe d'arret

Si une operation registre n'est pas couverte par R-5 ou R-10, c'est qu'elle est **hors-perimetre** du skill. Le besoin d'explorer plus loin est le **signal d'arret** : appliquer **P-A** (demander au collaborateur l'info manquante) plutot que d'aller fouiller. La discipline est **non-negociable** -- elle prime sur tout reflexe d'enquete autonome.

#### Justification

- **Confidentialite du poste partenaire** : le registre peut contenir credentials d'autres clients, traces de sessions, donnees personnelles -- jamais utiles pour Divalto, toujours sensibles.
- **Focus du skill** : si l'info n'est pas dans une cle documentee, le skill n'est de toute facon pas en mesure de l'interpreter -- exploration = bruit.
- **Tracabilite / audit** : chaque lecture justifiable par une regle = audit possible des actions du skill, alignement avec la posture "minimum viable" de CLAUDE.md.

## Workflow -- protocole de session

Au lancement d'une session sur un workspace integrateur, executer ces etapes dans l'ordre **avant** toute operation qui depend de la distinction standard / specifique :

1. **Pre-check workspace -- lire les `.dhpt`** : chercher tous les `.dhpt` du workspace (`find <workspace> -iname "*.dhpt"`), relever dans leurs profils les valeurs de `implicites=` (le fichier implicite que charge chaque profil), et noter ceux dont l'en-tete est `xwin-s-projet` (surcharges). Un workspace mature contient typiquement plusieurs `.dhpt` (un par domaine ERP : achat-vente, compta, paie...).
2. **R-1 -- Identifier le fichier implicite** : partir des noms releves a l'etape 1 ; les autres heuristiques seulement si aucun profil n'en declare, si le nom est introuvable, ou s'il y en a plusieurs. Plusieurs noms declares : l'implicite actif est celui du **profil courant** (xwin n'en utilise qu'un a la fois) -- demander au collaborateur lequel il utilise. **Demander confirmation au collaborateur** meme si on pense l'avoir trouve. Voir [reference/implicit-file.md](reference/implicit-file.md).
3. **R-2 -- Parser le fichier implicite** ligne par ligne (search path ordonne). Voir [reference/implicit-file.md](reference/implicit-file.md).
4. **R-15 -- Lire les profils des `.dhpt`** (conditionnel) : si l'etape 1 a trouve au moins un `.dhpt` de surcharge, extraire les 4 champs typés (`repobjet`, `repbrowse`, `repobjetsurcharge`, `repbrowsesurcharge`). Ces paths donnent le signal de classification le plus fort. Voir [reference/profile.md](reference/profile.md).
5. **R-14 -- Classifier les chemins de l'implicite** (STANDARD / SPECIFIQUE / RUNTIME / URL SQL) et **presenter la classification au collaborateur sous forme de tableau pour validation ligne par ligne**. Voir [reference/classification.md](reference/classification.md).
6. **Stocker la classification validee** comme reference de la session pour toutes les operations ulterieures.

Cas special -- workspace en cours d'initialisation : si l'etape 1 ne trouve aucun `.dhpt`, l'etape 4 est sautee. R-14 s'appuie alors uniquement sur l'alias `divalto` + heuristiques content-based + position + nommage.

Audit avec un autre implicite que celui des profils (le leur est introuvable, et le collaborateur en choisit un autre) : l'audit ne confronte que les profils qui declarent l'implicite audite, et dit le reste par **un** avertissement `coherence-profil-implicite-non-evaluee` -- il reste « a presenter », puisqu'il n'a pas tout verifie. Detail : [reference/profile.md](reference/profile.md).

## Contrat de session -- ce que lisent les autres skills

Les autres skills du devkit ne resolvent pas eux-memes le standard, le specifique, la version ni la connexion : ils lisent ce que ce skill a etabli et fait valider. Quatre valeurs, toutes tirees du workspace :

| Valeur | Contenu | Source |
|--------|---------|--------|
| `{CHEMIN_SPECIFIQUE}` | chemins resolus des lignes de l'implicite classees SPECIFIQUE, dans l'ordre | R-14 validee |
| `{CHEMIN_ERP_STANDARD}` | chemins resolus des lignes classees STANDARD (sources **et** fichiers ; les correctifs avant le pack), dans l'ordre ; un fichier precis = premiere copie trouvee (R-13) | R-14 validee |
| version ERP | majeure du standard resolu (`X.12`, `X.13`...) | R-17 validee |
| connexion SQL | `contrat.connexions` de l'audit : une connexion par porte (`harmony` pour la synchro, `ado_net` pour les RecordSql et les requetes), avec serveur\instance, base et recette `sqlcmd` | `check_workspace_coherence.py` |

Le standard et le specifique se lisent **comme un tout**, perimetre = **exactement** les lignes de l'implicite ; jamais de valeur par defaut (P-A). Detail, regles du consommateur et cas sans workspace : [reference/contrat-session.md](reference/contrat-session.md).

## Workflow -- trouver la version canonique d'un fichier (R-13)

Cas d'usage central du skill. Procedure : identifier l'implicite (R-1), parser ses lignes ordonnees (R-2), resoudre chaque chemin filesystem (R-3, ou R-4 sur un poste sans fichiers `.cfg` ; R-5 pour `/divalto/`), chercher le fichier par nom dans l'ordre, **premier hit gagne**. Si introuvable → **P-A** : ne JAMAIS aller chercher dans un dossier "Standard generique" hors search path (regression test a empecher).

R-13 s'applique au type **sources** (`.dhsf`, `.dhsp`, `.dhsd`, `.dhsq`). Pour les objets compiles (`.dhof`/`.dhoq`) ou le browse, le canal de resolution passe par les champs `repobjet*`/`repbrowse*` du profil du `.dhpt` (R-15).

→ Detail complet, procedure pas a pas, cas d'usage typiques, garde-fous, canal par type d'artefact : [reference/harmony-paths.md](reference/harmony-paths.md) section R-13.

## Workflow -- capture/relecture des conventions du poste (R-16)

Sur un poste integrateur mature, les conventions decouvertes par l'audit initial (R-1 a R-15) sont **stables dans le temps** mais **specifiques au poste** : implicite actif, mode `cheminbases`, nommage des versions ERP et des correctifs, cles `[general]` obligatoires, profils actifs. Plutot que de re-poser ces questions au collaborateur a chaque session, **R-16** capture ces conventions dans la memoire de session Claude Code (`~/.claude/projects/<workspace>/memory/poste-conventions.md`) pour les relire au demarrage des sessions suivantes.

Procedure (resume) :

1. **A la 1ere session** sur un workspace nouveau, apres R-1 a R-15 : presenter les 5 conventions observees au collaborateur, demander confirmation, ecrire `poste-conventions.md` selon le template documente.
2. **A chaque session ulterieure** : relire `poste-conventions.md` en premier, presenter le resume au collaborateur, confirmer que les conventions tiennent toujours, demarrer la tache informe.

Garde-fous : P-B (jamais d'ecriture sans confirmation explicite), memoire locale au poste (non transposable cross-postes), pas de mecanisme automatique (bonne pratique, pas un hook).

→ Detail complet, template a 5 sections, procedure pas a pas, limites : [reference/poste-memory-template.md](reference/poste-memory-template.md).

## Workflow -- detection de la version ERP pour diva-mcp (R-17)

Les outils `mcp__...diva-mcp__*` prennent un parametre `version` (majeure marketing ERP, ex. `X.13` / `X.12`). Cette version est **deterministe** : ne **jamais** la demander a l'utilisateur sans l'avoir cherchee (friction inutile).

**Source** : le chemin du **standard** resolu pour le workspace -- `.dhpt [profil] repobjet` (objets compiles standard) et/ou les lignes de l'implicite classees STANDARD en R-14 (sources standard, ex. `/sources/v2026_erpX13_p223a/`). Le **segment versionne** de ce chemin porte la version. Un fichier implicite n'a pas de sections : un chemin par ligne (R-6).

> **La version passee a diva-mcp = la majeure marketing ERP** (`X.13`, `X.12`...). Elle est **distincte** de `versioncible` du `.dhpt` (version du runtime : mesure, `"X.48"` sur un projet X.13, `"X.04"` sur des projets X.2), qui ne doit **jamais** servir de version ERP.

> **⚠️ Le NOMMAGE des repertoires est une convention de POSTE, pas une norme.** Le partenaire nomme ses projets, ses clients et ses packs comme il veut : `v2026_erpX13_p223a` n'est qu'un **exemple observe**. Deux indices permettent de **deviner** la majeure, jamais de la tenir pour acquise : un segment `erpX13`, et le **numero de service pack**, dont la numerotation Divalto est stable (2NN -> X.(NN-10) : `222e` -> X.12, `223a` -> X.13 ; verifie sur six packs). La version devinee se **propose**, elle se fait toujours **confirmer** ; un nom de workspace ou de pack tape par l'utilisateur ne vaut pas confirmation.

**Protocole (P-B -- detecter, valider une fois via AskUserQuestion, reutiliser)** :

1. **Detecter** la version depuis le standard resolu (repobjet / lignes STANDARD de l'implicite).
2. **La 1re fois de la session** (ou si non encore validee) : faire **valider** la version via **`AskUserQuestion`**, en **pre-remplissant la version deduite comme option recommandee** (la preuve dans l'intitule, ex. « `X.13` -- deduite de `repobjet = ...` »). En **migration**, proposer **source ET cible** (l'implicite pointe souvent la source, pas la cible). Ne **pas** se contenter d'un « correct ? » en texte libre.
3. Une fois choisie : l'utiliser **sans re-demander** pour le reste de la session, et (optionnel) la consigner dans `poste-conventions.md` (R-16) pour **pre-remplir** la question aux sessions suivantes.

> **Pourquoi `AskUserQuestion` et pas une question libre.** Le hook `check_mcp_version` ne debloque les appels diva-mcp que si la version cible a ete **enoncee par l'utilisateur** dans la session. Une reponse `AskUserQuestion` est **captee comme voix utilisateur** par le hook (elle contient la version choisie) -> la validation vaut pour **toute la session**, les appels suivants passent **sans friction**. Un simple « oui » en texte libre ne contient pas la version et **ne debloque pas** le hook.

Ne **jamais** passer une version a diva-mcp **silencieusement** : une mauvaise detection (poste multi-versions, convention mal lue) ferait interroger le **mauvais graphe** sans que personne ne le voie -- le graphe de code est servi **par version** (X.7 a X.13) et il change de l'une a l'autre. Le hook `check_mcp_version` reconnait les formes de mention (`X.12`, `X12`, « majeure 12 »...) et la reponse `AskUserQuestion` ; il ignore les rappels systeme (CLAUDE.md, memoire) et les noms (`client_x12`) ; quand il bloque, il propose la version que designe le `repobjet` du workspace ou un service pack cite, avec sa preuve.

Cas particuliers :
- **Migration** : on peut devoir interroger deux versions (X.12 pour comprendre, X.13 pour migrer). Chacune se confirme ; les deux s'interrogent ensuite, par appels separes ou par `versions=[...]`.
- **Sous-agent** : il ne peut pas poser la question. L'agent principal fait **confirmer** la version par l'utilisateur, puis la transmet dans la consigne du sous-agent : la **confirmation de l'utilisateur** vaut pour ses sous-agents ; une version ecrite dans une consigne sans confirmation ne vaut rien. Un sous-agent bloque rend la main a l'agent principal.
- **Documentation du langage** (`search_documentation`) et **schema du graphe** (`get_schema`) : le langage ne depend pas de la version de l'ERP (mesure : meme documentation en X.7, X.9, X.11, X.13). La version reste exigee et doit etre couverte, mais sans confirmation.
- **Projet anterieur a X.7** : diva-mcp ne le couvre pas. Le code et la structure se lisent dans les sources du standard de sa version (`searching-erp-sources`) ; le langage, dans la documentation d'une version couverte, en le disant au collaborateur.

## Table de synthese des regles

| R | Sujet | Reference |
|---|-------|-----------|
| R-1 | Identifier le fichier implicite du workspace | [implicit-file.md](reference/implicit-file.md) |
| R-2 | Analyser le fichier implicite ligne par ligne | [implicit-file.md](reference/implicit-file.md) |
| R-3 | Resoudre un chemin harmony via `divaltopath.cfg` | [harmony-paths.md](reference/harmony-paths.md) |
| R-4 | Resoudre un chemin harmony via `fconfig` cle E (si les deux `.cfg` sont absents) | [harmony-paths.md](reference/harmony-paths.md) |
| R-5 | Decouvrir `<DIVA_ROOT>` et `fconfig` via le registre Windows | [harmony-paths.md](reference/harmony-paths.md) |
| R-6 | Grammaire et semantique du fichier implicite | [implicit-file.md](reference/implicit-file.md) |
| R-7 | Resoudre le chemin SQL via `divaltoserver.cfg` (porte Harmony) | [sql-resolution.md](reference/sql-resolution.md) |
| R-8 | Resoudre le chemin SQL via `fconfig` cle B (si les deux `.cfg` sont absents) | [sql-resolution.md](reference/sql-resolution.md) |
| R-9 | Extraire la chaine de connexion ODBC (BCONNECT) depuis `fhsql.dhfd` | [sql-resolution.md](reference/sql-resolution.md) |
| R-10 | Lire la configuration ODBC d'un DSN dans le registre | [sql-resolution.md](reference/sql-resolution.md) |
| R-11 | Porte ADO.NET : `impltmp.xml` → `connexions.xml` | [sql-resolution.md](reference/sql-resolution.md) |
| R-12 | Verifier la joignabilite SQL sans attaquer la base directement | [sql-resolution.md](reference/sql-resolution.md) |
| R-13 | Trouver la version canonique d'un fichier pour ce workspace | (workflow ci-dessus) + [harmony-paths.md](reference/harmony-paths.md) |
| R-14 | Classification standard/specifique avec validation utilisateur obligatoire | [classification.md](reference/classification.md) |
| R-15 | Lire le profil du `.dhpt` pour comprendre l'architecture typee | [profile.md](reference/profile.md) |
| R-16 | Capturer/relire les conventions du poste integrateur en memoire de session | [poste-memory-template.md](reference/poste-memory-template.md) |
| R-17 | Detecter la version ERP pour diva-mcp (valider via AskUserQuestion 1x -> consommee par le hook check_mcp_version) | (workflow ci-dessus) + [poste-memory-template.md](reference/poste-memory-template.md) |

## References documentaires

- [reference/implicit-file.md](reference/implicit-file.md) -- identification, parsing, grammaire et semantique du fichier implicite (R-1, R-2, R-6)
- [reference/harmony-paths.md](reference/harmony-paths.md) -- resolution des chemins harmony (R-3, R-4, R-5)
- [reference/sql-resolution.md](reference/sql-resolution.md) -- modele deux portes (Harmony ODBC + ADO.NET) et joignabilite SQL (R-7 a R-12)
- [reference/classification.md](reference/classification.md) -- classification standard/specifique avec validation utilisateur (R-14)
- [reference/profile.md](reference/profile.md) -- lecture du profil du `.dhpt` et matrice typee de l'architecture (R-15)
- [reference/poste-memory-template.md](reference/poste-memory-template.md) -- capture/relecture des conventions du poste en memoire de session (R-16)
- [reference/contrat-session.md](reference/contrat-session.md) -- les valeurs que lisent les autres skills (standard, specifique, version, connexion) et leurs regles

## Scripts utilitaires

| Script | Role | Entree | Sortie JSON |
|--------|------|--------|-------------|
| `scripts/parse_implicit.py` | Parse R-2 + R-6 : classifie ligne par ligne le fichier implicite | `--path <chemin_implicite>` `--confirmed-by-user` [+ `--encoding`] | `{implicit_file, total_lines, useful_lines, entries[], summary_by_type}` -- exit 0 OK, 1 si lignes 'unknown' ou 'variable' (`%NOM%`, erreur), 2 si erreur, **3 si --confirmed-by-user absent** |
| `scripts/find_canonical_file.py` | Applique R-13 : trouve le chemin canonique d'un fichier en parcourant le search path dans l'ordre | `--implicit <chemin>` `--file <nom>` `--confirmed-by-user` [+ `--recursive` / `--no-recursive`] | `{file, implicit_file, diva_root, search_path[], found, canonical_path, hit_in_line, hit_source}` -- exit 0 si trouve, 1 sinon, 2 si erreur, **3 si --confirmed-by-user absent** |
| `scripts/check_workspace_coherence.py` | Audit complet R-1 + R-2 + R-3/R-4/R-5 + R-7/R-8 + R-13 + R-15 : verifie existence physique des chemins harmony ET des URL SQL, parse les `.dhpt`, cross-check coherence implicite ↔ profil (profils qui declarent l'implicite audite) et inter-`.dhpt`, confronte `cheminbases` a l'implicite, presume un correctif plus recent (`cheminbases`, `repobjet`), refuse une ligne a variable `%NOM%` (`implicite-variable`, erreur) | `--workspace <chemin>` `--implicit <chemin>` `--confirmed-by-user` | `{workspace, implicit_file, diva_root, tables_harmony, implicit_lines[], dhpts[], cross_portes, contrat{connexions}, summary{errors,warnings,infos}, findings[]}` -- exit 0 si OK, 1 si findings, 2 si erreur, **3 si --confirmed-by-user absent** |
| `scripts/chercher_references_serveur.py` | Avant de retirer une entree de `divaltoserver.cfg` : ou le nom du serveur est-il cite ? Casse ignoree, 8 bits et UTF-16, objets compiles ecartes, fichiers de donnees gardes (voir [sql-resolution.md](reference/sql-resolution.md)) | `--nom <serveur>` `--dossier <chemin>` (repetable) | `{nom, references[{fichier, nature, encodage}], fichiers_lus, objets_compiles_ignores, illisibles[]}` -- exit 0 si aucune reference et tout lu, 1 si references (hors la table des serveurs elle-meme, `nature: table`) ou fichiers illisibles, 2 si erreur d'usage |
| `scripts/_resolver.py` | Module helper interne (import) : R-3 parse `divaltopath.cfg`, R-4 et R-8 lecture de `fconfig.dhfd` enregistrement par enregistrement (alias de chemin `Y`, bases SQL `C`), `tables_harmony` (les deux `.cfg`, ou fconfig seul s'ils sont absents), R-5 lookup registre Windows, R-7 parse `divaltoserver.cfg`, R-9 chaine `BCONNECT` de `fhsql.dhfd`. Aussi appelable en CLI avec `--harmony-path` ou `--discover` (debug) | (import) | (import) |

**Convention** : tous les scripts utilisent `py` comme lanceur, sortie JSON sur stdout, erreurs sur stderr. Exit code 0 = succes, 1 = no result / findings detected, 2 = erreur, **3 = `--confirmed-by-user` absent (R-1/P-B viole)**.

> **Convention de nommage : l'en-tete fait foi, le suffixe `u` est un indice.** L'audit
> compare le nom d'un `.dhpt` a son en-tete et signale une divergence -- mais en
> `warning`, et sans rien prescrire. Le suffixe `u` est une convention, pas un
> marqueur : un nom peut finir par la lettre `u` pour une raison purement lexicale
> (mesure sur workspace reel : un projet nomme comme `addon zz ieu.dhpt` porte un en-tete
> `xwin-projet` parfaitement correct). C'etait auparavant une `error` qui conseillait
> de passer l'en-tete en `xwin-s-projet 2.0` -- suivre ce conseil transformait un
> projet standard en surcharge declaree.

---

## Tests

```
py understanding-integrator-workspace/tests/run_all.py
```

A lancer apres toute modification de `scripts/`. Detail :
[tests/README.md](tests/README.md).

### Garde-fou `--confirmed-by-user` (R-1/P-B)

Les 3 scripts d'audit (`parse_implicit.py`, `find_canonical_file.py`, `check_workspace_coherence.py`) refusent de demarrer sans le flag `--confirmed-by-user`. Sans ce flag, ils emettent un warning explicite sur stderr et terminent en exit 3. Ce garde-fou materialise la regle R-1 ("demander confirmation au collaborateur meme si on pense l'avoir trouve") et le principe P-B ("Interdiction de presumer -- silence != approbation").

**Workflow pour Claude** :
1. Identifier les candidats du fichier implicite (R-1 procedure, heuristiques (a)-(d))
2. **Presenter** les candidats au collaborateur et **demander confirmation explicite**
3. **Apres** confirmation, invoquer le script avec `--confirmed-by-user` sur le fichier choisi
4. Sans confirmation, ne pas lancer les scripts -- exit 3 garantit que la doctrine est respectee mecaniquement

**Limitations actuelles** :
- L'acces registre (R-5) requiert Windows + module `winreg`. Sur autre OS / sandboxe : `discover_diva_root()` retourne une erreur exploitable par l'appelant (P-A).
- `fconfig.dhfd` et `fhsql.dhfd` sont lus par `_resolver.py` **enregistrement par enregistrement**, jamais par recherche d'octets : une signature, un en-tete de 1024 octets, puis des enregistrements [longueur sur 2 octets gros-boutiens][donnees] jusqu'a la fin exacte du fichier (mesure sur 14 fichiers `.dhfd` d'un poste) ; le premier octet des donnees donne le type. Un fichier qui ne suit pas ce format est refuse avec un message. Les enregistrements de type espace ne sont jamais lus. L'ancienne lecture cherchait les octets `^Y` : or `^` n'est que l'octet bas de la **longueur** de l'enregistrement, et un alias d'une autre longueur lui echappait.

**Convention d'invocation** : ne pas appeler ces scripts directement depuis une session Claude (regle CLAUDE.md generale). Passer par l'outil `Skill` avec le nom `understanding-integrator-workspace` et laisser le skill orchestrer.

## Note sur le perimetre

Le skill couvre les operations de **lecture / interpretation / verification** d'un workspace existant.

La **generation** d'un nouveau workspace (creation d'un `.dhpt`, mise en place d'un implicite, declaration d'une nouvelle connexion SQL) releve de **Layer 1** : enoncer EXPLICITEMENT les valeurs des parametres cles (`cheminbases`, `versioncible`, `repobjet*`, `repbrowse*`, nom du profil, etc.) au moment de la creation, plutot que les copier silencieusement d'un workspace voisin. Ce concept est dans le perimetre conceptuel du skill mais sa procedure step-by-step n'est pas encore formalisee -- a capturer lors d'une prochaine iteration.

Champs hors-perimetre actuel :
- Cas multi-base (plusieurs `<implicite>` dans le `.xml` compagnon, plusieurs lignes URL SQL dans le `.txt`) -- rare
- Role exact de `<harmonyShareServer>` dans `connexions.xml`
- Generation/ecriture de `fconfig`, `divaltopath.cfg`, `divaltoserver.cfg`, `connexions.xml`, `fhsql.dhfi` -- mais avant que le collaborateur retire une entree de `divaltoserver.cfg`, chercher ou le serveur est cite : garde-fou dans [reference/sql-resolution.md](reference/sql-resolution.md), section « Avant de retirer une entree de `divaltoserver.cfg` »
