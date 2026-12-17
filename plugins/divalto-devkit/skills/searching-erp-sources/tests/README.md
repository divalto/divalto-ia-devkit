# Tests du skill searching-erp-sources

```
py searching-erp-sources/tests/run_all.py
```

Aucun poste Divalto requis : chaque cas fabrique une petite arborescence de sources en
ISO-8859-1 + CRLF dans un repertoire temporaire, nettoye en `finally`.

---

## test_honnetete_sortie.py

Les cinq defauts corriges sur `verify_x13.py` partagent **une seule cause** :
la sortie affirmait plus que le travail reellement accompli. Un rapport qui en dit trop
est plus dangereux qu'un rapport vide -- le developpeur conclut « ca n'existe pas dans mes
sources » alors que la recherche n'a pas eu lieu.

| Defaut | Ce que la sortie disait | Ce qui se passait |
|--------|-------------------------|-------------------|
| **#327** | « recherche effectuee » | seuls les **5 premiers** mots-cles etaient cherches, en silence. Le 6e n'apparaissait nulle part |
| **#328** | 50 correspondances | un mot de 2 lettres (`AB`) matchait **a l'interieur** d'autres mots (`MABSENT`, `TABLEAU`) et saturait son quota sur un seul fichier de dictionnaire, gaspillant 1 des 5 emplacements de recherche |
| **#329** | cadrage par domaine | le cadrage avait **echoue** (sous-repertoires absents) et la recherche portait sur **tout** `erp_root` |
| **#329 bis** | aide CLI : `auto\|all\|<prefix>` | un **prefixe** de module (`GT_`) etait traite comme un nom de repertoire litteral, donc jamais resolu : `--domain-scope GT_` retombait **toujours** sur tout l'ERP, meme la ou `GT_` est une cle valide |
| **version** | `CONFIRME X.13` | le script lit la racine qu'on lui donne : elle peut contenir **n'importe quelle version**. Le skill appelant `analyzing-diva-request` dit lui-meme que « le defaut X.13 n'est PAS forcement la cible » |

Plus un compteur qui melangeait deux unites : `files_examined` additionnait des fichiers
sondes **et** des correspondances trouvees. Il affichait `0` alors que 20 fichiers avaient
ete lus.

### Les deux decors

| Decor | Ce qu'il represente |
|-------|---------------------|
| `specifique/` **plat** | un specifique partenaire : des `<prefixe>_*.dhsp` et des surcharges `gt*u.dhsp` a la racine, **aucun** sous-repertoire de domaine -- la forme du pack des sources livre aussi (mesure sur X.13 p223a : 8 040 de ses 8 075 sources a la racine). C'est le cas ou le cadrage echoue -- et, pour le specifique, celui ou le grep est le **seul** outil, puisque le graphe `diva-mcp` ne couvre que le standard |
| `standard/` | une arborescence par module, `Achat-Vente/source/Dav/...` (celle des chemins du graphe, que decrit `MODULE_DIRS`) : le cadrage doit y fonctionner |

### Ce que les cas verifient

- **#327** : les mots cherches, les mots **ecartes** (nommes), et le drapeau
  `couverture_keywords_complete` -- vrai quand tout a ete cherche, faux sinon.
- **#328** : `AB` ne ramene plus rien sur un decor qui contient `MABSENT` et `TABLEAU`,
  **et** un mot entier legitime est toujours trouve (la correction ne casse pas la
  recherche).
- **#329** : repli signale avec sa raison sur l'arborescence plate ; **pas** de repli en
  mode `auto` sur l'arborescence par module ; `--domain-scope GT_` resout desormais le prefixe ; et si
  le prefixe est connu mais que ses repertoires manquent, la raison le dit precisement, en
  nommant le pack des sources livre parmi les racines plates.
- **version** : `--version` rapportee dans `scope.version_verifiee`, statuts **neutres**
  (`NOUVEAU`, sans numero), et `null` sans l'option -- **rien n'est affirme**.
- **compteurs** : `files_examined` et `matches_total` sont deux champs distincts ; `files_examined`
  compte aussi les sources lus par les recherches (il restait a 0 en recherche directe, a cote
  d'un `budget_fichiers_atteint` non vide), `fichiers_lus` le dit par origine, et un budget
  atteint est redit sur la sortie d'erreur comme un echantillon.

> **Pourquoi les statuts ne portent pas la version** : le consommateur aval
> (`build_facts.py`) teste `X.12` **avant** `CONFIRME` dans sa normalisation. Un statut
> `CONFIRME X.12` serait donc retrograde en simple piste advisory `X.12` et **la
> confirmation sur disque serait perdue**. Verifie par execution. Ne pas remettre la
> version dans le statut.

**Verification de discrimination** : jouee contre la version anterieure des scripts, la
suite tombe sur **15 cas** sur 18 -- les 3 gardes restants sont ceux qui doivent passer
dans les deux versions.

---

## test_extract_dhop_protos.py

**#925** : un module standard livre **compile seul** (pas de `.dhsp`), un graphe qui ne rend
rien, et un `grep` des sources qui n'a rien a lire. Les signatures exactes etaient pourtant dans
l'objet, qui porte son interface publique en texte : ses structures publiques et ses
prototypes. Les objets des cas sont fabriques a la forme mesuree sur le standard X.13 (run de
`0xFF`, enregistrements `00 <longueur> <texte>`, fin ` endmodule`), precedes d'un faux debut de
bloc que le script doit ignorer.

| Cas | Ce qu'il garde |
|-----|----------------|
| 1 | la situation du partenaire : l'interface sort en entier et dans l'ordre, la premiere ligne dit « non deduite », `--function` rend un seul prototype |
| 2 | decision : l'outil vit dans ce skill (description, section du SKILL.md) et les deux pages du repli « graphe muet » y menent |
| 3 | decision : les commentaires du developpeur sortent tels quels |
| 4 | decision : face a un fichier de prototypes livre (forme source `Function ...`), l'objet fait foi ; ecart, fonction identique, rappels absents de l'objet |
| 5 | sans interface, code 1 et un message par cause : rien de lisible, interface vide, bloc qui n'aboutit pas (objet tronque) ; des octets apres ` endmodule` ne rendent pas l'interface illisible ; un enregistrement incoherent avant l'interface lue (1re, 2e ou 13e ligne, ou faux debut) donne le code 3 et une ligne `; ATTENTION` -- jamais une interface partielle presentee comme entiere |
| 6 | code 2 pour un fichier introuvable, 1 pour une fonction absente |
| 7 | un parametre homonyme n'est pas pris pour le nom de la fonction |
| 8 | la taille d'un type `Num(9,2)` n'est pas prise pour la liste des parametres |
| 9 | un en-tete continue par `\` (suivi du `;` du compilateur, ou d'un commentaire) est lu en entier |
| 10 | les structures publiques qui ouvrent l'interface sortent ; `--function` joint celles de l'objet que ses parametres utilisent (`RecordDiva`), pas les autres, et signale une structure citee hors de l'objet (`module.structure`, ou non decrite) ; une interface faite de structures seules se lit |
| 11 | `--compare` confronte la nature (`Function` et son type de retour, ou `Procedure`), dit ce qu'il confronte, et la casse ou les blancs du type ne font pas un ecart |
| 12 | **#830** : le dossier des objets avec `--function` nomme l'objet dont l'**interface** declare la fonction, jamais celui qui ne fait que l'appeler (son nom est dans son binaire) ; dit combien d'objets il a lus et nomme l'illisible ; code 1 si aucun ne la declare, 2 sans aucun objet `.dhop` (le dossier des sources donne par erreur), sans `--function` ou avec `--compare` |
| 13 | Le mode dossier garde le signal du mode fichier : un objet qui porte le nom avec une interface abimee (« ce qui suit peut n'en etre que la fin ») ou illisible (bloc sans `endmodule`) est nomme, et le code 3 est rendu -- trouve ou non, jamais « aucun » sans le dire |
| 14 | Le mode fichier aussi : sur une interface abimee, une fonction absente de la partie lue rend 3, « verdict incomplet », avec la ligne `; ATTENTION` -- comme le mode dossier pour le meme objet ; une fonction absente d'un objet sain reste a 1 ; la puce « Codes de retour » du `SKILL.md` le dit |
| 15 | Trouver l'appelant d'un point d'accroche declare vide : le mode dossier nomme a part les objets qui portent le nom sans le declarer -- un appelant (nom hors de l'interface) et une mention (nom dans le commentaire d'un prototype) --, dit qu'il ne departage pas un appel d'une mention ; ni le declarant ni un objet a l'interface douteuse n'y figurent ; sans declarant, le code reste 1 ; la section « Module livre sans source » du `SKILL.md` donne la voie du graphe d'abord |
| 16 | Le nom se compare en entier, comme un identifiant : `Zz_Charger` ne designe ni l'objet qui declare `Zz_Charger_Ap` (code 1), ni un porteur, ni un objet douteux, ni un objet qui ne porte le nom que dans un nom plus long (`ReaderZz_Charger`, `Zz_Chargerment_Tiers`) ; temoin : le nom entier est trouve ; la puce du `SKILL.md` le dit, et son chiffre est celui de la regle (2 porteurs de `Next_Mouv` en entier, plus « 12 des 13 ») |

Les cas 7 a 9 sont trois defauts, mesures sur les objets du standard. Les
cas 10 et 11 sont deux autres defauts : 230 objets du standard ouvrent leur
interface par des structures, que l'outil perdait (253 lignes de parametres du standard en
utilisent une), et `--compare` disait « aucun ecart » sans confronter la nature.

---

## test_preuves_recherche.py

La section « Ce qu'une recherche dans les sources ne prouve pas » du `SKILL.md` : une recherche
de surface n'est pas une preuve. Un cas garde que la section ne presente pas de conclusions vecues.

| Cas | Ce qu'il garde |
|-----|----------------|
| #453 (outil) | deux procedures voisines, la premiere plus longue que la fenetre : le snippet d'`extract_context.py` reste dans sa procedure et ne montre pas le commentaire `; = K_RETURN` de la voisine |
| #453 (regle) | une ligne, un commentaire surtout, ne prouve rien hors de sa procedure ; toute citation la nomme |
| decision | la citation nomme sa procedure, la reponse courte a un collegue comprise |
| #640 | un libelle de Ping ecrit dans deux casses : `verify_x13.py` trouve l'emetteur et le recepteur ; la page dit de chercher sans la casse et de valider un resultat vide sur un temoin |
| decision | la casse ne joue pas : `Ping("GT612")` est lu par `PingReceive("gt612")` |
| #636 | un sigle se resout avant de conclure : en-tete du module, sous-projet, geometrie du masque ; `TNT` = Telnet |
| decision | un ecran Telnet n'entre dans une analyse que sur demande explicite, jamais comme piste a trancher -- **liste fermee** |
| #830 | un nom declare dans un objet compile ou un include : un grep d'appels ne prouve rien ; l'outil « du nom au module » documente avec ses codes |
| decision | pas d'includes « de socle » recommandes ; l'outil, a employer sur besoin -- **liste fermee** |
| #834 | un champ se lit dans sa declaration du dictionnaire (libelle, `Nature`, `Choix=`) ; la Nature seule ne tranche pas |
| decision | la regle « Nature `1,0`, donc pas un compteur » n'est pas ecrite -- **liste fermee** |
| defaut ancien | la description porte le declencheur « avant de conclure qu'un symbole n'existe pas, n'est jamais emis ou jamais appele » |
| coherence | l'introduction de la section n'annonce pas un nombre de conclusions que ses paragraphes dementent |

Ce que les cas lisent, et pourquoi : l'exemple de la casse (`Ping("GT612")` / `PingReceive("gt612")`)
est lu **sans normaliser la casse** -- ses deux casses sont la preuve ; la regle du temoin est lue dans
la consigne elle-meme (« tant que la meme recherche n'a pas trouve un temoin »), pas dans le mot du
titre ; un titre de paragraphe se trouve sans les accents ; l'ecran Telnet porte le meme critere que la
regle E19 du linter (« un style `TNT_` ou un enregistrement `a5tnt*` ») ; l'etape 4 de la Strategie 4
de `reference/search-strategies.md` (snippet borne a la procedure) est lue aussi.

**Les listes fermees.** Une phrase des pages du plugin que le declencheur d'une decision ramasse
(Telnet et un perimetre ; un include et « socle » / « systematiquement » ; `1,0` et ce que le champ
compte) doit etre l'une des phrases relues de la suite : toute autre est refusee, juste ou fausse,
jusqu'a sa relecture. Meme conception que `coding-diva-advanced/tests/test_contrat_condition.py`.

---

## test_appelants_et_declarations.py

Ce que `verify_x13.py` rend comme appelants et comme declarations, sur des sources `zz*` fabriquees.

| Cas | Ce qu'il garde |
|-----|----------------|
| #634 | quatre appels d'une procedure -- `Nom(a, b)`, `Nom a, b`, `Xmt_Call("Nom")`, `GetAdressProcedure(" ", "Nom", adr)` -- rendus avec leur `forme` (`appel`, `appel sans parentheses`, `appel par le nom`) ; `status` reste `CONFIRME` ; la ligne de declaration n'est pas un appelant |
| commentaire | un appel ecrit apres un `;` (ligne seule ou fin de ligne) n'est pas un appelant |
| affectation | `Nom = 1` / `Nom := 2` (une donnee du meme nom) n'est pas un appelant |
| #750 | une fonction de comparaison : un seul site, par son nom ; sa declaration `Public Function Long Nom(...)` n'en est pas un |
| #901 | 8 programmes declarent `Complement_Impression` (5 signatures) : le mot-cle `impression` les rend dans `declarations` (fichier, ligne, texte, origine) |
| #328 (garde) | `new_findings` reste en mot entier ; un terme de moins de 4 caracteres n'ouvre aucune recherche dans les declarations |
| borne | un terme de 4 caracteres (`impr`) ouvre la recherche dans les declarations (les 8), un terme de 3 (`imp`) non |
| page | `reference/x13-impact-patterns.md` nomme les trois formes et ne dit plus que `Module`, `HFileVersion`, `OverWrittenBy` sont cherches ; le renvoi de `search-strategies.md` a « Recenser avant de modifier » se resout |
| schema | le schema de sortie du `SKILL.md` : ses cles racine sont celles emises ; une entree de `declarations` porte exactement les cles emises ; un appelant porte `forme` et `status`, et exactement les cles emises (hors `masque_par`, conditionnelle) |

**Tombe sur le script d'avant** : les cas #634, #750, #901 et la garde des 4 caracteres (aucune cle `forme` ni
`declarations`, la declaration rendue comme appelant) ; la page d'avant : les deux cas de page.

---

## test_perimetre_workspace.py

Le perimetre de `verify_x13.py` : le specifique et le standard du workspace, rien d'autre, sur des decors
fabriques (specifique, add-on partage, standard, autre projet). Ce qu'il garde : `--erp-root` repete au lieu
d'un ancetre commun qui contient aussi les autres projets (#732) ; une demande qui porte sur le specifique
(#899) ; le specifique lu d'abord, et chaque trouvaille qui dit d'ou elle vient ; un add-on partage cite par
l'implicite fait partie du perimetre ; une panne partielle du graphe elargit la recherche aux mots metier
(#659) ; les noms du graphe courant (programme avec son extension, module en minuscules).

---

## test_recensement_appelants.py

Recenser les appelants d'une routine, code des masques compris, sur des sources `zz*` fabriquees. Ce qu'il
garde (#863) : `find_callers.py` lit les modules et le `[diva]` des masques ecran et imprimante, sans
plafond ; une sauvegarde `x.dhsp.bak` n'est pas un appelant ; le plafond de `verify_x13.py` (20) atteint est
dit. Et (#854) : `verify_x13.py --symbols` nomme un point d'accroche absent dans `symbols_absents` et le redit
sur la sortie d'erreur.

---

## Note sur `_structural_parser.py`

Le correctif #332 (le parseur capturait le **type de retour** au lieu du nom pour
`Public function <type> <nom>`) vit dans le module **canonique** de `linting-diva-code`,
re-vendore a l'identique ici et dans `reviewing-erp-doc`. Ses tests sont dans
`linting-diva-code/tests/`. Mesure du correctif : sur ~1200 fichiers du standard,
**18 284 noms de fonctions faux sur 18 320 -> 0**.

Le correctif #453 (le snippet, centre sur la ligne, debordait sur la procedure voisine tout en
etant presente sous le nom de la procedure englobante) vit au meme endroit :
`linting-diva-code/tests/test_snippet_borne.py` appelle `extract_snippet` du canonique et verifie
que les trois copies sont identiques a l'octet. Mesure sur le standard X.13 : **212 640 lignes sur
1 889 474 (11,3 %) -> 0**.
