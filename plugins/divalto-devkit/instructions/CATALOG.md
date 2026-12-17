# Catalog des skills DIVA

**45 skills** organises en **9 workflows**.
Genere le 2026-11-04 (resync).

Pour explorer un skill de maniere interactive, demander a Claude dans une session :
> "Que peux-tu faire ?", "Explique-moi <nom-du-skill>", "Quel skill pour <besoin> ?"

Claude invoquera le skill `discovering-skills` qui s'appuie sur ce meme catalog.

---

## Sommaire par workflow

- [Analyser une demande avant de coder](#analyser-une-demande-avant-de-coder) (7 skills)
- [Creer une entite metier](#creer-une-entite-metier) (6 skills)
- [Modifier une entite existante](#modifier-une-entite-existante) (1 skill)
- [Manipuler les fichiers DIVA texte](#manipuler-les-fichiers-diva-texte) (5 skills)
- [Lire et ecrire les fichiers ISAM](#lire-et-ecrire-les-fichiers-isam) (7 skills)
- [Valider, compiler, synchroniser](#valider-compiler-synchroniser) (3 skills)
- [Tester dans l'ERP et documenter](#tester-dans-l-erp-et-documenter) (3 skills)
- [Migrer un pack ERP / arbitrer un downgrade](#migrer-un-pack-erp-arbitrer-un-downgrade) (6 skills)
- [Reference, consultation et protocoles de session](#reference-consultation-et-protocoles-de-session) (7 skills)
- [Index alphabetique](#index-alphabetique)

---

## Analyser une demande avant de coder <a id="analyser-une-demande-avant-de-coder"></a>

_Parser une user story, interroger le graphe, verifier dans le specifique et le standard du workspace et produire un rapport pre-action._

### `parsing-diva-request`

Structure une demande DIVA en texte libre (user story + criteres d'acceptation, ou ticket myService d'anomalie) en JSON canonique : type de demande, titre, resume, acteurs, donnees manipulees, domaine ERP pressenti, keywords techniques et metier, CA detectes, message d'erreur.

- **Scripts** : `parse_request.py`

### `querying-diva-graph`

Interroge le graphe diva-mcp de la version du projet (advisory) pour explorer le standard ERP Divalto.

- **Scripts** : `query_neo4j.py`
- **Prerequis** : diva-mcp (graphe advisory de la version du projet)
- **Lies** : `searching-erp-sources`

### `searching-erp-sources`

Verifie l'existence des candidats Neo4j (candidates_x12.json) dans le code du workspace, specifique et standard lus comme un tout ({CHEMIN_SPECIFIQUE}, {CHEMIN_ERP_STANDARD}), et extrait le contexte precis (fichier:ligne, procedure englobante, snippet 10-30 lignes).

- **Scripts** : `extract_context.py`, `extract_dhop_protos.py`, `find_callers.py`, `verify_x13.py`
- **Prerequis** : diva-mcp facultatif (mode hybride ; le mode direct et `extract_dhop_protos.py` s'en passent)

### `building-preaction-report`

Assemble un rapport d'analyse pre-action a partir des 3 JSON intermediaires (request, candidates_x12, evidence_x13).

- **Scripts** : `build_facts.py`, `build_report.py`, `content_types.py`, `facts_schema.py`
- **Prerequis** : Jinja2 (templates)

### `rendering-preaction-livrable`

Rend le livrable final d'une analyse pre-action a partir d'un facts.json.

- **Scripts** : `render_livrable.py`
- **Prerequis** : Jinja2 (templates)

### `analyzing-diva-request` -- orchestrateur (6 checkpoints)

Orchestre l'analyse pre-action d'une demande DIVA (user story + criteres d'acceptation, ou ticket myService d'anomalie) en mode collaboratif.

- **Prerequis** : Jinja2 (templates), diva-mcp (graphe advisory de la version du projet)
- **Lies** : `building-preaction-report`, `parsing-diva-request`, `querying-diva-graph`, `rendering-preaction-livrable`, `searching-erp-sources`

### `assisting-functional-question`

Assiste un collaborateur qui pose une question fonctionnelle conversationnelle sur le standard ERP Divalto (formulations du type "ne comprends pas pourquoi X ne marche pas", "il manque une info pour que Y fonctionne", "quand l'option Z est activee, W n'apparait plus").

- **Scripts** : `translate_keywords.py`
- **Prerequis** : diva-mcp (graphe advisory de la version du projet)
- **Lies** : `analyzing-diva-request`, `creating-diva-entity`, `documenting-erp`

---

## Creer une entite metier <a id="creer-une-entite-metier"></a>

_Generer les 3 fichiers source d'une entite (.dhsq, objet metier, zoom SQL) et orchestrer la creation de bout en bout._

### `naming-diva-entities`

A partir du triplet (domaine, entite, table SQL), calcule l'ensemble complet des noms de fichiers, instances, variables, constantes et tokens de substitution necessaires a la generation d'une entite metier DIVA.

- **Scripts** : `compute_names.py`, `validate_names.py`

### `generating-recordsql`

Genere un fichier source RecordSql (.dhsq) complet et valide pour une entite metier DIVA, a partir d'un template Jinja2 et des tokens de nommage.

- **Scripts** : `generate_rsql.py`, `locate_rsql.py`, `validate_rsql.py`
- **Prerequis** : Jinja2 (templates)
- **Lies** : `writing-diva-files`

### `generating-objet-metier`

Genere un fichier Module Check (.dhsp) complet pour une entite metier DIVA, a partir d'un template Jinja2 et des tokens de nommage.

- **Scripts** : `generate_mchk.py`, `validate_mchk.py`
- **Prerequis** : Jinja2 (templates)
- **Lies** : `binding-zoom-to-field`, `writing-diva-files`

### `generating-zoom-sql`

Genere un fichier Zoom SQL (.dhsp) complet avec les 27 procedures du cycle de vie ecran CRUD (creation, modification, suppression, consultation).

- **Scripts** : `generate_zoom.py`, `validate_zoom.py`
- **Prerequis** : Jinja2 (templates)
- **Lies** : `linting-diva-code`, `manipulating-dhsf-screens`, `writing-diva-files`

### `creating-diva-entity` -- orchestrateur (14 checkpoints)

Orchestre la creation de bout en bout d'une entite metier custom dans un domaine STANDARD du referentiel ERP (DAV, Retail, GRM...) ; un domaine maison (prefixe/dico propre au partenaire) n'est pas gere.

- **Scripts** : `cross_validate.py`, `generate_alias.py`
- **Prerequis** : Jinja2 (templates), diva-mcp (graphe advisory de la version du projet), xwin7.exe (compilateur Divalto)
- **Lies** : `allocating-menu-enrno`, `compiling-diva-projects`, `generating-objet-metier`, `generating-recordsql`, `generating-zoom-sql` (+8)

### `binding-zoom-to-field`

Ajoute un binding "FK par zoom standard" a une entite metier DIVA existante (post-creation).

- **Scripts** : `dhsp_add_fk.py`
- **Lies** : `compiling-diva-projects`, `creating-diva-entity`, `testing-erp`

---

## Modifier une entite existante <a id="modifier-une-entite-existante"></a>

_Ajouter, modifier ou supprimer un champ d'une table existante avec propagation dictionnaire -> masque -> SQL._

### `modifying-diva-entity` -- orchestrateur (4 checkpoints)

Modifie une entite metier DIVA existante : ajout de champ(s), modification de Nature/type, suppression de champ.

- **Scripts** : `modify_dhsd_table.py`
- **Lies** : `binding-zoom-to-field`, `compiling-diva-projects`, `managing-diva-dictionaries`, `manipulating-dhsf-screens`, `syncing-diva-sql` (+1)

---

## Manipuler les fichiers DIVA texte <a id="manipuler-les-fichiers-diva-texte"></a>

_Ecrire en ISO-8859-1+CRLF, manipuler les masques ecran et d'impression, les dictionnaires et les projets._

### `writing-diva-files`

Ecrit et modifie les fichiers texte Divalto (.dhsp, .dhsq, .dhsd, .dhsf, .dhsi, .dhpt, .dhps) en garantissant l'encodage ISO-8859-1 et les fins de ligne CRLF.

- **Scripts** : `add_zoom_constant.py`, `convert_file.py`, `extract_lines.py`, `move_file.py`, `patch_file.py`, `verify_encoding.py`, `write_file.py`

### `manipulating-dhsf-screens`

Parse, genere et modifie les masques ecran Divalto (.dhsf).

- **Scripts** : `audit_champs_obligatoires.py`, `audit_filtres_sans_colonne.py`, `check_compagnons_surcharge.py`, `dhsf_add_fk.py`, `dhsf_modify.py`, `dhsf_parser.py`, `dhsf_template.py`, `find_free_arret.py`, `is_dhsf_filename.py`, `surcharge_mask.py`
- **Prerequis** : xwin7.exe (compilateur Divalto)
- **Lies** : `binding-zoom-to-field`, `creating-diva-entity`, `writing-diva-files`

### `manipulating-dhsi-screens`

Lit, compare et modifie les masques d'impression Divalto (.dhsi) : blocs, tableaux et colonnes, texte riche, grammaire des objets imprimables, XmiSetAttribut ; dit quel programme charge un masque et comment s'execute un imprime ; inventorie les masques d'un pack ; lit ou compare deux editions imprimees .dhvw (DivaltoViewer).

- **Scripts** : `compare_dhsi.py`, `compare_dhvw.py`, `dhsi_inventory.py`, `dhsi_modify.py`, `dhsi_obj_analysis.py`, `dhsi_parser.py`, `qui_charge_masque.py`
- **Lies** : `compiling-diva-projects`, `manipulating-dhsf-screens`, `reading-fstyle`, `writing-diva-files`

### `managing-diva-dictionaries`

Ajoute une table complete dans un dictionnaire Divalto (.dhsd) en generant les 5 zones obligatoires : [CHAMP] (declaration des champs), [TABLE] (structure avec positions calculees), [BASE] (fichier physique), [INDEX] (index avec positions cumulees), et [INDEXL] (mapping).

- **Scripts** : `add_index.py`, `compare_dhsd_versions.py`, `generate_dhsd_block.py`, `generate_surcharge_field.py`, `insert_dhsd_blocks.py`, `inventorier_surcharge.py`, `modify_field_nature.py`, `nature_to_size.py`, `suggest_nature.py`, `validate_dhsd.py`
- **Lies** : `binding-zoom-to-field`, `creating-diva-entity`

### `managing-diva-projects`

Cree et modifie les fichiers projet Divalto : .dhpt (projet principal) et .dhps (sous-projet).

- **Scripts** : `add_to_project.py`, `cleanup_communs_from_subproject.py`, `create_subproject.py`, `validate_project.py`
- **Prerequis** : xwin7.exe (compilateur Divalto)

---

## Lire et ecrire les fichiers ISAM <a id="lire-et-ecrire-les-fichiers-isam"></a>

_Acceder aux fichiers binaires proprietaires (.dhfi), multichoix, styles, allouer des numeros de zoom et d'EnrNo._

### `reading-isam-files`

Lit des enregistrements dans les fichiers binaires ISAM Divalto (.dhfi) via DhxIsam64.dll (ctypes).

- **Scripts** : `read_isam.py`, `validate_structure.py`
- **Prerequis** : DhxIsam64.dll (API ISAM Divalto)
- **Lies** : `allocating-menu-enrno`, `reading-multichoix`

### `writing-isam-files`

Ecrit, modifie et supprime des enregistrements dans les fichiers binaires ISAM Divalto (.dhfi) via DhxIsam64.dll (ctypes).

- **Scripts** : `validate_structure.py`, `write_isam.py`
- **Prerequis** : DhxIsam64.dll (API ISAM Divalto), xwin7.exe (compilateur Divalto)
- **Lies** : `allocating-menu-enrno`

### `reading-fstyle`

Lit les feuilles de style ISAM Divalto (`fstyle.dhfi` et 3 variantes WPF / impression / web du repertoire systeme Divalto, `sys\`).

- **Scripts** : `read_fstyle.py`
- **Prerequis** : DhxIsam64.dll (API ISAM Divalto)
- **Lies** : `documenting-erp`, `reading-multichoix`

### `reading-multichoix`

Lit les dictionnaires de multichoix Divalto (fichiers `XXfdmc.dhfi` d'un module ERP : `gtfdmc`, `ccfdmc`, ...).

- **Scripts** : `read_multichoix.py`
- **Lies** : `documenting-erp`, `reading-isam-files`

### `managing-diva-error-messages`

Lit, compare ou gere les messages d'erreur applicatifs DIVA (fichiers XXferr : gtferr/ccferr... standard, ou {prefixe}ferr specifique partenaire).

- **Scripts** : `manage_error_messages.py`
- **Prerequis** : DhxIsam64.dll (API ISAM Divalto, via reading-isam-files)
- **Lies** : `generating-objet-metier`, `migrating-erp-downgrade`, `reading-isam-files`, `understanding-integrator-workspace`, `writing-isam-files`

### `allocating-zoom-numbers`

Trouve un numero de zoom libre pour une plage donnee (ou un domaine ERP) en cross-checkant les sources enregistrees : `a5tczoom.dhsp` (constantes), `a5f.dhfi` local (zooms standard, enregistrements M4), `a5fu.dhfi` (zooms specifiques), `a5f.dhfi` de versionx9 (optionnel).

- **Scripts** : `find_free_zoom.py`

### `allocating-menu-enrno`

Trouve un EnrNo libre pour un choix de menu d'un domaine ERP, dans l'union du fichier menu livre `g3f.dhfi` et de son overlay specifique `g3fu.dhfi`, selon la plage demandee : `custom` (100000 a 999999, le choix pour une creation -- aucun EnrNo du standard X.13 n'y figure) ou `standard` (1 a 99999).

- **Scripts** : `find_free_enrno.py`
- **Lies** : `creating-diva-entity`, `modifying-diva-entity`, `reading-isam-files`

---

## Valider, compiler, synchroniser <a id="valider-compiler-synchroniser"></a>

_Linter le code, compiler avec xwin7, synchroniser la base SQL._

### `linting-diva-code`

Analyse un fichier source DIVA ou tout un repertoire (audit d'un pack client) et produit un rapport de constats a verifier classes par severite (95 regles, dont 11 controles CI : anti-patterns, syntaxe DIVA) ; liste aussi les candidats d'un audit d'optimisation (doublons, lectures SQL dans une boucle)

- **Scripts** : `audit_candidats.py`, `dhsf_info.py`, `lint_diva.py`

### `compiling-diva-projects`

Compile un projet Divalto avec xwin7.exe (buildall ou build incremental), parse le rapport de compilation, et presente les erreurs avec leur contexte (fichier source, ligne) ; compile aussi tous les projets d'un repertoire et liste les objets compiles restes sans source

- **Scripts** : `compile_project.py`, `find_orphan_objects.py`, `generate_harness.py`, `parse_compilation.py`
- **Prerequis** : xwin7.exe (compilateur Divalto)

### `syncing-diva-sql`

Synchronise la base SQL Server a partir des dictionnaires compiles, liste avant de lancer les colonnes qu'aucun dictionnaire ne declare, verifie l'effet EN BASE apres coup, exige une revue nommee du delta avant d'enchainer, et confronte la base a ses dictionnaires et a leurs surcharges (table par table ou toutes).

- **Scripts** : `parse_synchro.py`, `verify_synchro.py`
- **Prerequis** : SQL Server (base Divalto), xwin7.exe (compilateur Divalto)

---

## Tester dans l'ERP et documenter <a id="tester-dans-l-erp-et-documenter"></a>

_Verifier le resultat dans l'ERP via navigateur, generer la documentation technique et la relire._

### `testing-erp`

Teste dans l'ERP Divalto le resultat de modifications. Client web : navigateur (Playwright MCP, installe par l'utilisateur) apres un pre-controle du service web -- connexion, navigation dans le menu, ouverture de zoom, consultation du zoom des zooms, verification post-compilation, attente d'un fichier produit par l'ERP (existence et deverrouillage). Client natif : test guide du collaborateur. Dit ce qui n'a pas pu etre teste

- **Scripts** : `attendre_fichiers.py`, `verifier_service_web.py`
- **Prerequis** : Playwright MCP (navigateur, client web ; installe par l'utilisateur)
- **Lies** : `compiling-diva-projects`, `syncing-diva-sql`

### `documenting-erp`

Genere la documentation technique d'un module ou d'une entite de l'ERP Divalto sous forme de contenu structure YAML, independant de la forme du livrable final.

- **Scripts** : `assemble_model.py`, `extract_codified_values.py`, `extract_entity.py`, `extract_module.py`, `extract_narrative.py`, `extract_relations.py`, `merge_narrative.py`, `render_markdown.py`, `render_pdf.py`, `validate_model.py`
- **Prerequis** : DhxIsam64.dll (API ISAM Divalto), SQL Server (base Divalto)
- **Lies** : `reading-multichoix`

### `reviewing-erp-doc`

Relit la documentation technique produite par documenting-erp et la challenge contre les sources du standard (concu sur le standard X.13) et le referentiel DIVA.

- **Scripts** : `build_review.py`, `detect_doc_contradictions.py`, `detect_omissions.py`, `detect_unsourced.py`, `ingest_deliverable.py`, `prepare_misalign_batch.py`
- **Prerequis** : PyYAML (ingest_deliverable.py), Jinja2 (build_review.py)
- **Lies** : `documenting-erp`

---

## Migrer un pack ERP / arbitrer un downgrade <a id="migrer-un-pack-erp-arbitrer-un-downgrade"></a>

_Migrer le specifique d'un client entre versions ERP (rebase sur un SP / version X.N) : ordre de compilation, arbitrage des sources downgrade, controle de fin de migration (chaque source a son objet), conversion des fonctions de lecture (seek/Lectab -> objet metier), verification des scripts SQL de migration (champs specifiques), preparation du repertoire d'installation A5PMMAJ (surcharges de dictionnaire par version), lancement et suivi d'A5PMMAJ_SQL, adaptation des masques de zoom a l'affichage ONE._

### `checking-sql-migration-overloads`

Detecte hors-ligne les scripts SQL de migration BDD qui plantent a cause des champs specifiques (zone u) : reconstitue le chemin de migration depuis installationSql.txt, liste les INSERT standard auxquels manquent des colonnes, puis corrige des COPIES (colonnes + valeur par defaut typee).

- **Scripts** : `_preflight.py`, `build_migration_plan.py`, `check_overloads.py`, `fix_scripts.py`, `nature_to_size.py`
- **Prerequis** : installationSql.txt (dossier erpdivalto du kit d'installation), objets std de la version finale (scripts .sql), dico de surcharge du projet (fichiers/*.dhsd)
- **Lies** : `managing-diva-dictionaries`, `migrating-erp-downgrade`, `syncing-diva-sql`

### `converting-diva-lectures`

Migre les lectures historiques d'un specifique (Lectab, seek_xxx, Rewrite_xxx) vers les objets metier lors d'une montee de version, selon le contexte de chaque appel (numero d'erreur, champs lus ensuite, mise a jour en aval, cle blanche, signature cible) ; prototypes des versions source et cible lus dans diva-mcp.

- **Scripts** : `catalogue.py`, `convert.py`, `divaparse.py`, `interroger_mcp.py`, `regles.py`, `scan.py`
- **Prerequis** : sources specifiques a convertir (argument --src), versions source et cible validees par le collaborateur, diva-mcp configure (repli degrade : pack de sources livre de la version cible)
- **Lies** : `compiling-diva-projects`, `configuring-diva-mcp`, `migrating-erp-downgrade`

### `converting-zoom-to-one`

Adapte les masques de zoom (.dhsf) a l'affichage ONE lors d'une montee de version : audite les directives (noms, cadres SFK), calcule un plan de placement, applique les directives en CP1252 + CRLF avec garde-fous.

- **Scripts** : `apply_one_directive.py`, `audit_one.py`, `plan_one.py`
- **Prerequis** : masques .dhsf des zooms specifiques du projet, pack standard de la version cible (zooms de reference)
- **Lies** : `compiling-diva-projects`, `creating-diva-entity`, `manipulating-dhsf-screens`, `migrating-erp-downgrade`, `writing-diva-files`

### `migrating-erp-downgrade`

Guide la migration du specifique d'un client entre versions ERP Divalto et l'arbitrage d'un downgrade (paire surcharge / standard, dependances non declarees, arbitrage des sources, controle de fin de migration).

- **Scripts** : `check_sources_objets.py`
- **Prerequis** : xwin7.exe (compilateur Divalto), acces en lecture aux repertoires des sources et des objets du projet (controle de fin de migration)
- **Lies** : `compiling-diva-projects`, `managing-diva-dictionaries`, `managing-diva-projects`

---

### `preparing-a5pmmaj-install`

Prepare le repertoire d'installation A5PMMAJ d'une migration de base : cheminement depuis installationSql.txt, controle des surcharges de dictionnaire contre le standard de chaque version (xwin7 fusiondico), matrice et ruptures, placement par version, cannibalisations et alignement des dictionnaires specifiques ; verification et correction des scripts SQL du pack par checking-sql-migration-overloads.

- **Scripts** : `align_spe_dictionary.py`, `check_overloads_matrix.py`, `check_std_memory.py`, `compare_spe_fields.py`, `extract_install.py`, `find_cannibalisations.py`, `migration_path.py`, `patch_file.py`, `place_overloads.py`, `xwin_fusiondico.py`
- **Prerequis** : xwin7.exe et un projet .dhpt avec un profil (controle fusiondico), archive du repertoire d'installation de la version finale (installationSql.txt), surcharges de dictionnaire du projet (fichiers/*u.dhsd)
- **Lies** : `checking-sql-migration-overloads`, `managing-diva-dictionaries`, `writing-diva-files`

### `running-a5pmmaj-migration`

Lance la migration de la base avec A5PMMAJ_SQL en mode non interactif : repertoire de migration et etat de depart, controles du poste, suivi du journal, bilan, sauvegarde de la base migree, remise du FHSQL de depart apres un echec de synchro, post-migration.

- **Scripts** : `activate_implicites.py`, `backup_migrated.py`, `check_workstation.py`, `compare_fhsql.py`, `post_cleanup.py`, `post_units_check.py`, `read_isam.py`, `reset_fhsql.py`, `run_a5pmmaj.py`, `setup_migration_dir.py`, `sqlhelper.py`, `watch_a5pmmaj.py`
- **Prerequis** : repertoire d'installation prepare (preparing-a5pmmaj-install), Harmony sur le poste (Xwpf.exe, DhxIsam64.dll), PowerShell 5.1, base SQL Server accessible en authentification Windows et sa sauvegarde de depart
- **Lies** : `checking-sql-migration-overloads`, `preparing-a5pmmaj-install`, `querying-client-sql`

## Reference, consultation et protocoles de session <a id="reference-consultation-et-protocoles-de-session"></a>

_Consulter les patterns avances du langage DIVA (REST, JSON, .NET, mtab, tunnels, Harmony) et appliquer les protocoles de session integrateur (identification du workspace, resolution des chemins harmony, classification standard/specifique)._

### `coding-a5pmtab-screens`

Ecrans specifiques a tableaux A5PMTAB : callbacks `DefProcInterro_*` / `DefProcSaisie_*`,
invocation par `Creer_Parametre` + `AP_Interroger_Tableaux` / `AP_Saisir_Tableaux`, options
HMP, ecrans multi-tableaux et tableaux imbriques.

**A consulter IMPERATIVEMENT avant d'ecrire ou de modifier la signature d'une callback** :
A5PMTAB l'appelle a l'execution, et rien a la compilation ne confronte sa declaration a cet appel.

Deux faits qui coutent des heures quand on les ignore : la valeur de retour d'une callback
(**`0` = « je gere, ne fais rien »**, `1` = « laisse A5PMTAB faire »), et le fait que
**l'option `Fperso` decide** de la forme des callbacks appelees -- le suffixe se declarant
dans `Nom=`.

- **References** : `callbacks-catalogue.md`, `invocation.md`, `pieges-execution.md`, `keywords-verifies.json`
- **Lies** : `coding-diva-advanced`, `manipulating-dhsf-screens`, `generating-zoom-sql`
- **Incomplet, et le declarant** : voir `differe_declare` dans son releve

### `coding-diva-advanced`

Reference des patterns avances du langage DIVA : HTTP/REST, JSON/XML, integration .NET, surcharge (OverWrite), module table (mtab), RecordSql avance (Reader, Collate, Paging, condition qui reste posee d'un appel a l'autre, colonne d'une table jointe, colonnes et tri d'un explorateur), tunnels inter-modules (Ping/Pong), evenements Harmony, code d'un Zoom SQL (cle de masque, selection multiple, rafraichissement, hooks).

### `understanding-integrator-workspace`

Protocole de session pour un workspace integrateur : identifie le fichier implicite, resout les chemins harmony, lit les profils du .dhpt, classifie standard/specifique et publie le contrat de session (standard, specifique, version ERP, connexion SQL) que lisent les autres skills.

- **Scripts** : `check_workspace_coherence.py`, `chercher_references_serveur.py`, `find_canonical_file.py`, `parse_implicit.py`
- **Lies** : `reading-isam-files`, `writing-diva-files`

### `configuring-diva-mcp`

Configure les credentials du serveur MCP diva-mcp pour le partenaire integrateur.

- **Scripts** : `locate_mcp_json.py`, `recover_credentials.py`, `write_credentials.py`

### `pushing-retex-to-github`

Pousse automatiquement les entrees R-NNN d'un fichier RETEX-skills.md vers un depot GitHub sous forme d'issues.

- **Scripts** : `init_config.py`, `parse_retex_entries.py`, `push_entry.py`, `push_new_entries.py`

### `querying-client-sql`

Conventions d'ecriture SQL cote base client Divalto, gabarit d'ecriture de donnees (jeu de test, correction) + helper check_table_scope (portee commune/999 vs par-dossier via T000/TABTYP) + lecture du livre de bord (table M8, lecture seule).

- **Scripts** : `check_table_scope.py`, `lire_livre_de_bord.py`
- **Prerequis** : understanding-integrator-workspace (resolution de connexion), sqlcmd (optionnel, pour --execute)
- **Lies** : `querying-diva-graph`, `syncing-diva-sql`, `understanding-integrator-workspace`

### `discovering-skills`

Aide le collaborateur a decouvrir les skills DIVA disponibles et a comprendre leur portee.

- **Scripts** : `query_catalog.py`

---

## Index alphabetique <a id="index-alphabetique"></a>

| Skill | Workflow | Summary |
|-------|----------|---------|
| `allocating-menu-enrno` | Lire et ecrire les fichiers ISAM | Trouve un EnrNo libre pour un choix de menu d'un domaine ERP, dans l'union du fichier menu livre `g3f.dhfi` et de son overlay specifique `g3fu.dhfi`, selon la plage demandee : `custom` (100000 a 999999, le choix pour une creation -- aucun EnrNo du standard X.13 n'y figure) ou `standard` (1 a 99999). |
| `allocating-zoom-numbers` | Lire et ecrire les fichiers ISAM | Trouve un numero de zoom libre pour une plage donnee (ou un domaine ERP) en cross-checkant les sources enregistrees : `a5tczoom.dhsp` (constantes), `a5f.dhfi` local (zooms standard, enregistrements M4), `a5fu.dhfi` (zooms specifiques), `a5f.dhfi` de versionx9 (optionnel). |
| `analyzing-diva-request` | Analyser une demande avant de coder | Orchestre l'analyse pre-action d'une demande DIVA (user story + criteres d'acceptation, ou ticket myService d'anomalie) en mode collaboratif. |
| `assisting-functional-question` | Analyser une demande avant de coder | Assiste un collaborateur qui pose une question fonctionnelle conversationnelle sur le standard ERP Divalto (formulations du type "ne comprends pas pourquoi X ne marche pas", "il manque une info pour que Y fonctionne", "quand l'option Z est activee, W n'apparait plus"). |
| `binding-zoom-to-field` | Creer une entite metier | Ajoute un binding "FK par zoom standard" a une entite metier DIVA existante (post-creation). |
| `building-preaction-report` | Analyser une demande avant de coder | Assemble un rapport d'analyse pre-action a partir des 3 JSON intermediaires (request, candidates_x12, evidence_x13). |
| `checking-sql-migration-overloads` | Migrer un pack ERP / arbitrer un downgrade | Detecte hors-ligne les scripts SQL de migration BDD qui plantent a cause des champs specifiques (zone u) : reconstitue le chemin de migration depuis installationSql.txt, liste les INSERT standard auxquels manquent des colonnes, puis corrige des COPIES (colonnes + valeur par defaut typee). |
| `coding-a5pmtab-screens` | Reference, consultation et protocoles de session | Ecrans specifiques a tableaux A5PMTAB : callbacks, invocation, options HMP, ecrans multi-tableaux. A5PMTAB appelle la callback a l'execution, et rien a la compilation ne confronte sa declaration a cet appel. |
| `coding-diva-advanced` | Reference, consultation et protocoles de session | Reference des patterns avances du langage DIVA : HTTP/REST, JSON/XML, integration .NET, surcharge (OverWrite), module table (mtab), RecordSql avance (Reader, Collate, Paging, condition qui reste posee d'un appel a l'autre, colonne d'une table jointe, colonnes et tri d'un explorateur), tunnels inter-modules (Ping/Pong), evenements Harmony, code d'un Zoom SQL (cle de masque, selection multiple, rafraichissement, hooks). |
| `compiling-diva-projects` | Valider, compiler, synchroniser | Compile un projet Divalto avec xwin7.exe (buildall ou build incremental), parse le rapport de compilation, et presente les erreurs avec leur contexte (fichier source, ligne) ; compile aussi tous les projets d'un repertoire et liste les objets compiles restes sans source |
| `configuring-diva-mcp` | Reference, consultation et protocoles de session | Configure les credentials du serveur MCP diva-mcp pour le partenaire integrateur. |
| `converting-diva-lectures` | Migrer un pack ERP / arbitrer un downgrade | Migre les lectures historiques d'un specifique (Lectab, seek_xxx, Rewrite_xxx) vers les objets metier lors d'une montee de version, selon le contexte de chaque appel (numero d'erreur, champs lus ensuite, mise a jour en aval, cle blanche, signature cible) ; prototypes des versions source et cible lus dans diva-mcp. |
| `converting-zoom-to-one` | Migrer un pack ERP / arbitrer un downgrade | Adapte les masques de zoom (.dhsf) a l'affichage ONE lors d'une montee de version : audite les directives (noms, cadres SFK), calcule un plan de placement, applique les directives en CP1252 + CRLF avec garde-fous. |
| `creating-diva-entity` | Creer une entite metier | Orchestre la creation de bout en bout d'une entite metier custom dans un domaine STANDARD du referentiel ERP (DAV, Retail, GRM...) ; un domaine maison (prefixe/dico propre au partenaire) n'est pas gere. |
| `discovering-skills` | Reference, consultation et protocoles de session | Aide le collaborateur a decouvrir les skills DIVA disponibles et a comprendre leur portee. |
| `documenting-erp` | Tester dans l'ERP et documenter | Genere la documentation technique d'un module ou d'une entite de l'ERP Divalto sous forme de contenu structure YAML, independant de la forme du livrable final. |
| `generating-objet-metier` | Creer une entite metier | Genere un fichier Module Check (.dhsp) complet pour une entite metier DIVA, a partir d'un template Jinja2 et des tokens de nommage. |
| `generating-recordsql` | Creer une entite metier | Genere un fichier source RecordSql (.dhsq) complet et valide pour une entite metier DIVA, a partir d'un template Jinja2 et des tokens de nommage. |
| `generating-zoom-sql` | Creer une entite metier | Genere un fichier Zoom SQL (.dhsp) complet avec les 27 procedures du cycle de vie ecran CRUD (creation, modification, suppression, consultation). |
| `linting-diva-code` | Valider, compiler, synchroniser | Analyse un fichier source DIVA ou tout un repertoire (audit d'un pack client) et produit un rapport de constats a verifier classes par severite (95 regles, dont 11 controles CI : anti-patterns, syntaxe DIVA) ; liste aussi les candidats d'un audit d'optimisation (doublons, lectures SQL dans une boucle) |
| `managing-diva-dictionaries` | Manipuler les fichiers DIVA texte | Ajoute une table complete dans un dictionnaire Divalto (.dhsd) en generant les 5 zones obligatoires : [CHAMP] (declaration des champs), [TABLE] (structure avec positions calculees), [BASE] (fichier physique), [INDEX] (index avec positions cumulees), et [INDEXL] (mapping). |
| `managing-diva-error-messages` | Lire et ecrire les fichiers ISAM | Lit, compare ou gere les messages d'erreur applicatifs DIVA (fichiers XXferr : gtferr/ccferr... standard, ou {prefixe}ferr specifique partenaire). |
| `managing-diva-projects` | Manipuler les fichiers DIVA texte | Cree et modifie les fichiers projet Divalto : .dhpt (projet principal) et .dhps (sous-projet). |
| `manipulating-dhsf-screens` | Manipuler les fichiers DIVA texte | Parse, genere et modifie les masques ecran Divalto (.dhsf). |
| `manipulating-dhsi-screens` | Manipuler les fichiers DIVA texte | Lit, compare et modifie les masques d'impression Divalto (.dhsi) : blocs, tableaux et colonnes, texte riche, grammaire des objets imprimables, XmiSetAttribut ; dit quel programme charge un masque et comment s'execute un imprime ; inventorie les masques d'un pack ; lit ou compare deux editions imprimees .dhvw (DivaltoViewer). |
| `migrating-erp-downgrade` | Migrer un pack ERP / arbitrer un downgrade | Guide la migration du specifique d'un client entre versions ERP Divalto et l'arbitrage d'un downgrade (paire surcharge / standard, dependances non declarees, arbitrage des sources, controle de fin de migration). |
| `modifying-diva-entity` | Modifier une entite existante | Modifie une entite metier DIVA existante : ajout de champ(s), modification de Nature/type, suppression de champ. |
| `naming-diva-entities` | Creer une entite metier | A partir du triplet (domaine, entite, table SQL), calcule l'ensemble complet des noms de fichiers, instances, variables, constantes et tokens de substitution necessaires a la generation d'une entite metier DIVA. |
| `parsing-diva-request` | Analyser une demande avant de coder | Structure une demande DIVA en texte libre (user story + criteres d'acceptation, ou ticket myService d'anomalie) en JSON canonique : type de demande, titre, resume, acteurs, donnees manipulees, domaine ERP pressenti, keywords techniques et metier, CA detectes, message d'erreur. |
| `preparing-a5pmmaj-install` | Migrer un pack ERP / arbitrer un downgrade | Prepare le repertoire d'installation A5PMMAJ d'une migration de base : cheminement depuis installationSql.txt, controle des surcharges de dictionnaire contre le standard de chaque version (xwin7 fusiondico), matrice et ruptures, placement par version, cannibalisations et alignement des dictionnaires specifiques ; verification et correction des scripts SQL du pack par checking-sql-migration-overloads. |
| `pushing-retex-to-github` | Reference, consultation et protocoles de session | Pousse automatiquement les entrees R-NNN d'un fichier RETEX-skills.md vers un depot GitHub sous forme d'issues. |
| `querying-client-sql` | Reference, consultation et protocoles de session | Conventions d'ecriture SQL cote base client Divalto, gabarit d'ecriture de donnees (jeu de test, correction) + helper check_table_scope (portee commune/999 vs par-dossier via T000/TABTYP) + lecture du livre de bord (table M8, lecture seule). |
| `querying-diva-graph` | Analyser une demande avant de coder | Interroge le graphe diva-mcp de la version du projet (advisory) pour explorer le standard ERP Divalto. |
| `reading-fstyle` | Lire et ecrire les fichiers ISAM | Lit les feuilles de style ISAM Divalto (`fstyle.dhfi` et 3 variantes WPF / impression / web du repertoire systeme Divalto, `sys\`). |
| `reading-isam-files` | Lire et ecrire les fichiers ISAM | Lit des enregistrements dans les fichiers binaires ISAM Divalto (.dhfi) via DhxIsam64.dll (ctypes). |
| `reading-multichoix` | Lire et ecrire les fichiers ISAM | Lit les dictionnaires de multichoix Divalto (fichiers `XXfdmc.dhfi` d'un module ERP : `gtfdmc`, `ccfdmc`, ...). |
| `rendering-preaction-livrable` | Analyser une demande avant de coder | Rend le livrable final d'une analyse pre-action a partir d'un facts.json. |
| `reviewing-erp-doc` | Tester dans l'ERP et documenter | Relit la documentation technique produite par documenting-erp et la challenge contre les sources du standard (concu sur le standard X.13) et le referentiel DIVA. |
| `running-a5pmmaj-migration` | Migrer un pack ERP / arbitrer un downgrade | Lance la migration de la base avec A5PMMAJ_SQL en mode non interactif : repertoire de migration et etat de depart, controles du poste, suivi du journal, bilan, sauvegarde de la base migree, remise du FHSQL de depart apres un echec de synchro, post-migration. |
| `searching-erp-sources` | Analyser une demande avant de coder | Verifie l'existence des candidats Neo4j (candidates_x12.json) dans le code du workspace, specifique et standard lus comme un tout ({CHEMIN_SPECIFIQUE}, {CHEMIN_ERP_STANDARD}), et extrait le contexte precis (fichier:ligne, procedure englobante, snippet 10-30 lignes). |
| `syncing-diva-sql` | Valider, compiler, synchroniser | Synchronise la base SQL Server a partir des dictionnaires compiles, liste avant de lancer les colonnes qu'aucun dictionnaire ne declare, verifie l'effet EN BASE apres coup, exige une revue nommee du delta avant d'enchainer, et confronte la base a ses dictionnaires et a leurs surcharges (table par table ou toutes). |
| `testing-erp` | Tester dans l'ERP et documenter | Teste dans l'ERP Divalto le resultat de modifications. Client web : navigateur (Playwright MCP, installe par l'utilisateur) apres un pre-controle du service web -- connexion, navigation dans le menu, ouverture de zoom, consultation du zoom des zooms, verification post-compilation, attente d'un fichier produit par l'ERP (existence et deverrouillage). Client natif : test guide du collaborateur. Dit ce qui n'a pas pu etre teste |
| `understanding-integrator-workspace` | Reference, consultation et protocoles de session | Protocole de session pour un workspace integrateur : identifie le fichier implicite, resout les chemins harmony, lit les profils du .dhpt, classifie standard/specifique et publie le contrat de session (standard, specifique, version ERP, connexion SQL) que lisent les autres skills. |
| `writing-diva-files` | Manipuler les fichiers DIVA texte | Ecrit et modifie les fichiers texte Divalto (.dhsp, .dhsq, .dhsd, .dhsf, .dhsi, .dhpt, .dhps) en garantissant l'encodage ISO-8859-1 et les fins de ligne CRLF. |
| `writing-isam-files` | Lire et ecrire les fichiers ISAM | Ecrit, modifie et supprime des enregistrements dans les fichiers binaires ISAM Divalto (.dhfi) via DhxIsam64.dll (ctypes). |
