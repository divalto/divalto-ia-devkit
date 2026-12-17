---
name: searching-erp-sources
description: >
  Verifie l'existence des candidats Neo4j (candidates_x12.json) dans le code du workspace,
  son specifique et son standard lus comme un tout ({CHEMIN_SPECIFIQUE}, {CHEMIN_ERP_STANDARD})
  et extrait le contexte precis (fichier:ligne, procedure englobante, snippet 10-30 lignes).
  Source de verite : promouvoit les candidats en [CONFIRME], [DISPARU] ou ajoute des
  decouvertes [NOUVEAU], chacune avec son origine (specifique ou standard). Bornes strictes
  (--max-matches, --max-files, --timeout) sur les 8 075 sources du pack X.13. A utiliser apres
  querying-diva-graph (mode hybride), en mode direct si diva-mcp indispo, et avant de conclure
  qu'un symbole n'existe pas, n'est jamais emis ou jamais appele. Lit aussi l'interface d'un
  module livre compile sans source (module protege, .dhsp absent) dans son objet .dhop --
  structures publiques et prototypes, parametres exacts, commentaires du developpeur compris --
  quand le graphe ne rend rien, et nomme l'objet .dhop qui declare une fonction.
---

# Searching ERP Sources

## Contenu

- Utilisation rapide
- Workflow verify + extract
- Parametres d'entree
- Sortie : evidence_x13.json
- Strategies de recherche et bornes
- Mode direct (Neo4j indispo)
- Ce qu'une recherche dans les sources ne prouve pas
- Appelants d'une routine avant de la renommer, deplacer ou supprimer
- Module livre sans source (objet `.dhop`)
- Scripts disponibles
- References

---

## Utilisation rapide

Workflow type (apres querying-diva-graph) :

```
py searching-erp-sources/scripts/verify_x13.py \
    --candidates "{REPERTOIRE_SORTIE}/candidates_x12.json" \
    --request "{REPERTOIRE_SORTIE}/request.json" \
    --spec-root "{CHEMIN_SPECIFIQUE}" \
    --erp-root "{CHEMIN_ERP_STANDARD}" --version "<version ERP du contrat>" \
    --domain-scope auto \
    --max-matches 50 --max-files 10000 --timeout 300
```

Les racines et la version viennent du **contrat de session** de `understanding-integrator-workspace`
(sa page `reference/contrat-session.md`) : une option par ligne de l'implicite, specifique
puis standard, jamais un ancetre commun. `{REPERTOIRE_SORTIE}` est le dossier ou l'orchestrateur a ecrit
ces JSON : un chemin absolu du workspace du collaborateur (`analyzing-diva-request`, « Prerequis »).

Sortie : `evidence_x13.json` (format decrit dans [reference/search-strategies.md](reference/search-strategies.md)).

Pour extraire le contexte d'un fichier precis a une ligne donnee :

```
py searching-erp-sources/scripts/extract_context.py \
    --file "<path>" --line 42 --window 30
```

---

## Workflow verify + extract

```
candidates_x12.json  -->  verify_x13.py  -->  evidence_x13.json
                                |
                                | Pour chaque program candidat :
                                |   1. Glob dans le specifique puis le standard
                                |   2. Si trouve  -> status = "CONFIRME" (+ origine)
                                |   3. Si absent  -> status = "DISPARU"
                                |
                                | Pour chaque keyword technique :
                                |   4. Grep dans le specifique et le standard
                                |   5. Si match hors candidates  -> status = "NOUVEAU" (+ origine)
                                |
                                | Pour chaque program retenu :
                                |   6. extract_context.py (snippet + fonction englobante)
                                |
                                | Impact analysis :
                                |   7. Grep des patterns "Call X" / "Execute X"
                                |      pour les fonctions candidates
```

---

## Parametres d'entree

| Parametre | Format | Obligatoire | Defaut |
|-----------|--------|-------------|--------|
| `--candidates` | Chemin `candidates_x12.json` | Oui (sauf mode direct) | -- |
| `--request` | Chemin `request.json` | Oui | -- |
| `--erp-root` | Racine du **standard**, repetable (sources et fichiers, correctifs compris) | **Oui** | -- (pas de defaut) |
| `--spec-root` | Racine du **specifique**, repetable, cherchee avant le standard | Non | aucune |
| `--version` | Version ERP du standard lu (rapportee dans `scope.version_verifiee`) | Non | non precisee : rien n'est affirme |
| `--domain-scope` | `auto` / `<prefix>` / `all` | Non | `auto` (suit `request.domaine_pressenti`) |
| `--max-matches` | Plafond matches par keyword, **par origine** (specifique, standard) | Non | `50` |
| `--max-files` | Plafond fichiers examines, **par origine** : un gros specifique n'aveugle pas le standard. Le defaut ne lit qu'un echantillon du pack livre, a plat : passer `10000` (voir « Strategies de recherche et bornes ») | Non | `20` |
| `--timeout` | Timeout global en secondes. Avec `--max-files 10000` sur le pack : passer `300` | Non | `60` |

**Portabilite** : les racines sont passees en parametre -- pas de chemin en dur dans le script. `{CHEMIN_SPECIFIQUE}` et `{CHEMIN_ERP_STANDARD}` sont les valeurs du contrat de session de `understanding-integrator-workspace` (lignes de l'implicite classees et validees) ; sans workspace, le collaborateur les donne une fois par session. Aucune racine par defaut.

---

## Sortie : evidence_x13.json

```json
{
  "scope": {
    "erp_root": "{CHEMIN_ERP_STANDARD}",
    "spec_roots": ["{CHEMIN_SPECIFIQUE}"],
    "racines": [{"chemin": "{CHEMIN_SPECIFIQUE}", "origine": "specifique"},
                {"chemin": "{CHEMIN_ERP_STANDARD}", "origine": "standard"}],
    "version_verifiee": "X.13",
    "domains_searched": ["{CHEMIN_SPECIFIQUE}", "{CHEMIN_ERP_STANDARD}"],
    "domain_scope_mode": "auto",
    "cadrage": {
      "mode_demande": "auto",
      "cadrage_effectif": "all (repli)",
      "repli_sur_erp_root": true,
      "raison_repli": "aucun sous-repertoire de domaine trouve sous erp_root -- arborescence plate (pack des sources livre, specifique partenaire) ou racine inattendue. La recherche a porte sur TOUT erp_root, comme --domain-scope all.",
      "sous_repertoires_absents": ["Achat-Vente/source/Retail"],
      "racine": "{CHEMIN_ERP_STANDARD}"
    },
    "keywords_recherches": ["Kunde", "WEEE", "DACH"],
    "keywords_ecartes": [],
    "keywords_non_atteints": [],
    "budget_fichiers_atteint": [],
    "plafond_trouvailles_atteint": [],
    "fonctions_appelants_ecartees": [],
    "couverture_keywords_complete": true,
    "files_examined": 42,
    "fichiers_lus": {"specifique": 12, "standard": 30},
    "matches_total": 17,
    "matches_truncated": false,
    "duration_seconds": 4.2
  },
  "confirmed": [
    {
      "from_x12": "rttzfamrglt_sql",
      "file_path": "C:\\...\\Retail\\rttzfamrglt_sql.dhsp",
      "line_range": [1, 303],
      "status": "CONFIRME",
      "origine": "standard",
      "context_sample": {
        "line": 37,
        "enclosing_block": {"kind": "procedure", "name": "Construire_ConditionSelection"},
        "snippet": "Public Procedure Construire_ConditionSelection(...)\n..."
      }
    }
  ],
  "disappeared": [
    {"from_x12": "rttzoldlegacy_sql", "status": "DISPARU",
     "reason_hypothesis": "non_trouve_via_glob"}
  ],
  "symbols_absents": ["G1T1_Suppression_Ap"],
  "symbols_non_concluants": [],
  "new_findings": [
    {"file_path": "...", "line_range": [...], "pattern": "...",
     "status": "NOUVEAU", "origine": "specifique"},
    {"file_path": "...", "status": "NOUVEAU", "origine": "standard",
     "masque_par": "{CHEMIN_SPECIFIQUE}\\...\\meme_nom.dhsp"}
  ],
  "declarations": [
    {"file_path": "...", "line": 12, "text": "Public Procedure Complement_Impression(...)",
     "terme": "impression", "origine": "specifique"}
  ],
  "impact": {
    "callers": [
      {"file_path": "...", "line": 42, "text": "...", "callee": "Construire_ConditionSelection",
       "forme": "appel", "status": "CONFIRME", "origine": "standard"}
    ]
  }
}
```

- `masque_par` : copie **standard** d'un fichier que le specifique porte sous le meme nom. Le specifique passe avant (ordre de l'implicite) : ce code-la ne s'execute pas chez le client. La trouvaille reste, pour comparer ; ne pas la presenter comme une piste.
- `scope.budget_fichiers_atteint` : origines ou `--max-files` a arrete la lecture avant la fin (`["specifique"]`...). Non vide = la recherche n'est **pas** exhaustive : le dire, ou relancer avec un plafond plus haut. `scope.files_examined` compte les fichiers distincts ouverts (programmes candidats et recherches), `scope.fichiers_lus` le meme compte par origine : pour une origine de `budget_fichiers_atteint`, c'est un echantillon -- chaque recherche relit les memes `--max-files` premiers fichiers de son arborescence --, et le script le redit sur la sortie d'erreur. Mesure sur le pack X.13 p223a a plat, `--max-files 20` : 20 sources lus sur 8 075. `scope.plafond_trouvailles_atteint` dit la meme chose pour `--max-matches`, et pour les appelants (`impact.callers`, 20 par fonction et par origine). Les appelants ne sont cherches que pour les 5 premieres fonctions candidates : `scope.fonctions_appelants_ecartees` nomme les suivantes (non cherchees), et le script le redit sur la sortie d'erreur.
- `symbols_absents` : les symboles passes par `--symbols` qu'aucun programme confirme ne declare (vide sans `--symbols`). Un programme reste `CONFIRME` meme quand le point d'accroche vise n'y existe pas : un nom de cette liste n'existe pas dans les programmes lus, et ne se presente pas comme une piste. Exemple mesure au standard X.13 : `gtttpce000.dhsp` declare `G1T1_Suppression_Av` (ligne 5772) et aucun source ne porte `G1T1_Suppression_Ap`. Le script le redit sur la sortie d'erreur. Si `scope.matches_truncated` est vrai, le temps imparti (`--timeout`) a coupe la verification : aucun symbole n'est alors annonce absent, ni dans le JSON ni sur la sortie d'erreur ; les symboles non trouves vont dans `symbols_non_concluants` (« non concluant »), et la sortie d'erreur le dit.

Format canonique : detail dans [reference/search-strategies.md](reference/search-strategies.md).

---

## Strategies de recherche et bornes

Voir `reference/search-strategies.md` pour le detail. En bref :

1. **Cadrage par domaine** (auto) : si `domaine_pressenti = RT_`, le script cherche dans `Achat-Vente/source/Retail/` et dans les sous-repertoires des domaines des candidats du graphe, quand la racine les porte (arborescence des chemins du graphe), sans elargir ensuite. Une racine sans sous-repertoire de module -- le pack des sources livre est a plat (mesure sur X.13 p223a) -- est lue en entier, et `scope.cadrage.repli_sur_erp_root` le dit.
2. **Glob** pour l'existence de programs (rapide).
3. **Grep** regex pour les keywords techniques et les callers.
4. **Bornes** `--max-matches 50 --max-files 10000 --timeout 300` -- les deux plafonds valent par origine (specifique, standard). `--max-files 10000` couvre le pack des sources livre, a plat (8 075 sources sur X.13 p223a) : aucune recherche n'y est arretee par ce plafond (seul `--max-matches` peut l'arreter, et `plafond_trouvailles_atteint` le dit). Mesure sur ce pack, recherche directe, 5 mots-cles : 62 s, 8 075 sources lus, couverture complete ; avec `--timeout 60`, le 5e mot n'est pas atteint (`keywords_non_atteints`). Avec le defaut `--max-files 20`, chaque recherche relit les 20 memes premiers fichiers : 0 trouvaille sur `Contremarque`, mot que portent 65 sources du pack (avec 10000 : 50 trouvailles, le plafond `--max-matches`).
5. **Extract contextuel** via `_structural_parser.py` (vendore) : pour chaque ligne cible, recuperer la procedure englobante + snippet. Le snippet ne deborde jamais de la procedure qu'il annonce.

---

## Mode direct (Neo4j indispo)

Si `candidates_x12.json` a `neo4j_status: "unavailable"`, le script bascule en mode "recherche directe" :

- Ignore la liste de candidats (vide)
- Utilise uniquement `request.keywords_techniques` et `request.keywords_metier` pour la recherche
- Marque tous les findings comme `[NOUVEAU]` (puisqu'il n'y a pas de reference du graphe), chacun avec son origine
- Ajoute un disclaimer : "Recherche directe dans le code du workspace, sans orientation Neo4j"

Le rapport final (phase 4) indique alors "Couverture Neo4j : absente".

Si `neo4j_status: "partial"` (une partie des requetes du graphe a echoue), les candidats qui ont repondu sont verifies comme d'habitude, et la recherche par mots s'elargit aux `keywords_metier` **comme en mode direct** : les requetes en echec ont laisse un trou.

---

## Ce qu'une recherche dans les sources ne prouve pas

Vaut pour `verify_x13.py` comme pour toute recherche faite a la main (Grep, `grep`, `findstr`) :
une recherche de surface n'est pas une preuve.

**La casse, et le temoin d'une recherche vide.** DIVA ne distingue pas les majuscules des
minuscules, ni dans ses identifiants (le standard X.13 ecrit `Zoom.Ok` sous neuf casses), ni dans
le libelle d'un tunnel : `gttq612.dhsp` (procedure `HQLFinListe`) emet `Ping("GT612", ...)` avant
`ProgramGoto "GTTQ613.dhop"`, et `gttq613.dhsp` (son `Main`) le lit par `PingReceive("gt612", ...)`. Toute recherche d'un
symbole ou d'un libelle se fait donc **sans la casse** (`grep -i`, option `-i` de l'outil Grep ;
`verify_x13.py` cherche deja sans la casse). Et zero resultat ne prouve pas une absence tant que
la meme recherche n'a pas trouve un **temoin**, un cas ou l'on sait que la reponse existe (le
recepteur lui-meme, une occurrence deja lue) : temoin introuvable, c'est la recherche qui est
fausse (casse, racine, extension, motif). Dire la recherche faite avec son temoin, ou dire
"non verifie" (#640).

**Une ligne ne prouve rien hors de sa procedure.** Toute citation de code -- dans un rapport comme
dans une reponse courte a un collegue -- nomme sa procedure ou fonction englobante, pas seulement
`fichier:ligne` : c'est l'ecart entre les deux qui rend l'erreur visible. Avant d'appliquer une
ligne au comportement etudie -- surtout un **commentaire**, que le compilateur ne verifie pas --,
verifier qu'elle est dans la **meme procedure** que ce comportement. Exemple :
`case K_F10 ; = K_RETURN` dans une boucle de selection ne dit rien du `case K_F10` d'une procedure
de saisie du meme fichier ; une touche peut y suivre un autre chemin (#453). Le snippet d'`extract_context.py`
et de `verify_x13.py` s'arrete aux bornes de la procedure qu'il annonce.

**Un sigle se resout avant de conclure.** Un sigle lu dans un nom de fichier, un style ou un
commentaire ne fonde aucune conclusion tant qu'il n'est pas resolu. Trois lectures du standard :
la ligne `;*` d'en-tete du module de la meme famille, le nom du sous-projet `.dhps` qui livre le
fichier et, pour un masque, sa geometrie (`nb_lig` / `nb_col` de la page 1) et ses styles. Exemple
mesure au standard X.13 : `TNT` vaut **Telnet** -- l'en-tete de `gttmtnt.dhsp` dit "Module
fonctions et procedures externes pour le Telnet DAV", le service qui relie un programme Diva a des
terminaux (douchettes, ecrans passifs ; documentation, "Service dhsTelnet"). Les 52 masques
`17x40` du standard portent tous des styles `TNT_` et sont livres par un sous-projet `*_rf *.dhps`
(`gteerf006.dhsf`, par `gt_rf reception.dhps` : la reception fournisseur sur un terminal Telnet).
Un sigle que ces lectures ne resolvent pas s'ecrit "non resolu" (#636).

**Un ecran Telnet n'entre pas dans une analyse par defaut.** Une fonction s'utilise sans
douchette : un ecran Telnet (un style `TNT_` ou un enregistrement `a5tnt*` ; terminal `17x40` ou
`22x40`) n'entre dans une analyse que si le collaborateur le demande explicitement, et il ne se
presente pas comme une piste a trancher. Ce qui l'ecarte est Telnet, le sigle une fois resolu -- jamais le sigle seul.

**Un symbole peut vivre dans un objet compile ou dans un include.** Une fonction appelee partout
peut n'etre declaree dans aucun source livre : son module est livre compile seul (`Next_Mouv`,
declaree par `gtpmfic.dhop`). Un nom peut aussi n'etre qu'un alias : `gttc000.dhsp` porte
`define Mes_Alert = G3_Mes_Alert`, et `G3_Mes_Alert` est declaree par `gtpm000.dhop`. Un grep qui
ne trouve que des appels ne prouve donc ni l'absence d'un nom, ni qu'il est specifique (#830).
Sur besoin -- un `Mot inconnu` a la compilation, une fonction dont on cherche le module --,
`extract_dhop_protos.py <dossier des objets> --function <nom>` nomme l'objet qui la declare
(section suivante).

**Un champ se lit dans sa declaration.** Un champ que la recherche remonte -- ou le `Define` qui
l'aliase (`Define d_Xxx = TABLE.Champ`) -- se lit dans **sa declaration du dictionnaire** avant
toute conclusion sur ce qu'il veut dire, jamais d'apres son nom ni d'apres le commentaire du
`Define`. Le bloc `[CHAMP]` du `.dhsd` donne son libelle, sa `Nature` et, quand un objet a choix
le saisit (multi-choix, groupe radio, case a cocher), sa liste de choix (`Choix=`). La Nature
seule ne tranche pas : dans la table `GtPce` de `gtfdd.dhsd` (X.13), `EditEx` et `NbEx` sont tous
deux `1,0`. `EditEx` ("Type d'exemplaire", `Choix=`, la case a cocher "Exemplaire unique" de
`gtempce000.dhsf`) est un Oui/Non ; `NbEx` ("Nombre exemplaire", sans `Choix=`) est le nombre.
Le `Define` qui aliase `EditEx` s'appelle pourtant `d_ImpressionNbExemplaires` (#834). `Choix=`
present : le domaine est une liste ; absent, rien n'est prouve. Confronter a l'objet qui saisit le
champ dans un masque (`donnee=<table>,<champ>` du `.dhsf`). Le `.dhsd` fait foi :
`get_table_schema` de `querying-diva-graph` ne rend pas toujours la liste de choix (`EditEx` en
X.13).

---

## Appelants d'une routine avant de la renommer, deplacer ou supprimer

`verify_x13.py` est un maillon du pipeline d'analyse : ses appelants sont bornes (20 par fonction et
par origine, 5 fonctions). Un recensement avant de renommer, deplacer ou supprimer une routine
doit etre **exhaustif** -- le point d'entree est le nom de la routine :

```
py searching-erp-sources/scripts/find_callers.py --symbol <nom> --root "{CHEMIN_SPECIFIQUE}" --root "{CHEMIN_ERP_STANDARD}" [--format text]
```

- **Ce qui est lu** : les modules `.dhsp`, les RecordSql `.dhsq`, les `.dhse`, et dans chaque masque
  ecran `.dhsf` ou imprimante `.dhsi` sa zone de code propre, entre `[diva]` et le premier `[/diva]`.
  Sans plafond. Le code des masques compte : au standard X.13, `Ephemere_Reference_Substitution`
  (declaree dans `gttm000.dhsp`) a 50 appels, dont 46 dans le `[diva]` de masques d'impression et 4
  dans `gttmpce.dhsp` -- une recherche limitee aux `.dhsp` en trouve 4. Les attributs d'un masque qui
  nomment une procedure (`diva_avant=`, `diva_apres=`, `diva_avantgestion=`...) visent, au standard
  X.13, une procedure du code du masque lui-meme (49 259 sur 49 259) : lire le `[diva]` les couvre la.
- **Ce qui sort** (JSON, ou texte avec `--format text`) : `appels` (le nom en mot entier, casse
  ignoree, hors commentaire et hors chaine : un appel, ou un homonyme a lire) ; `par_le_nom` (le nom
  entre guillemets, comme `GetAdressFunction` ou `Xmt_Call` le recoivent : un site a lire, pas un appel
  ecrit) ; `diva_base` (le meme nom dans la copie du code standard d'une surcharge) ; `declarations`
  (lignes `Procedure`, `Function`, `proto` qui declarent le nom) ; `fichiers_lus`.
- **Ce qui est ecarte, et nomme** : les sauvegardes (`x.dhsp.bak` : tout nom qui ne finit pas par
  `.dhs<lettre>`) dans `sauvegardes_ecartees`, les repertoires `_back` (sauvegardes de xwin) dans
  `repertoires_back`, non lus.
- **Codes de retour** : 0 recherche faite, avec ou sans appel ; 2 usage, ou racine introuvable.

Chaque source de la liste `appels` se corrige, puis se recompile : la page `overwrite-pattern.md` du
skill `coding-diva-advanced` (section « Avant de renommer, deplacer ou supprimer une `Public`,
recenser ses appelants ») dit ce que la compilation montre et ne montre pas.

---

## Module livre sans source (objet `.dhop`)

Un module standard peut etre livre **compile seul** : pas de `.dhsp` (un module protege, par
exemple). Le `grep` des sources n'a alors rien a lire, et le graphe `diva-mcp` peut ne rien
rendre -- ni sa reponse vide ni une erreur (index absent) ne prouvent l'absence. L'objet porte
pourtant son **interface publique**, en texte : ses structures publiques et le prototype de chaque
fonction publique :

```
py searching-erp-sources/scripts/extract_dhop_protos.py <objets>/<module>.dhop [--function <nom>] [--compare <proto_livre.dhsp>]
py searching-erp-sources/scripts/extract_dhop_protos.py <objets> --function <nom>
```

- **Ce qui sort** : l'interface telle qu'elle est dans l'objet, dans son ordre -- les structures
  publiques (`Structure ... EndStructure`, en tete le plus souvent) et, pour chaque fonction
  publique, son en-tete (`proto ...`), les commentaires du developpeur, ses parametres et leur
  declaration, jusqu'a `endproto`. La premiere ligne le dit : **signature exacte, lue dans
  l'objet, non deduite**.
- **Ce qui differe du source** : seuls les parametres restent (les variables locales sont
  retirees) ; les constantes et les `#define` sont remplaces par leur valeur (`=FALSE` y devient
  `=0`) ; `Public` devient `proto`. Une fonction peut venir d'un fichier inclus par le module.
- **`--function <nom>`** : le seul prototype de cette fonction (le nom declare, pas un parametre
  homonyme), precede des structures publiques de l'objet que ses parametres utilisent
  (`RecordDiva <structure>`) -- souvent decrites nulle part ailleurs. Une structure citee que
  l'objet ne decrit pas est signalee : `module.structure` se lit dans l'interface de `module.dhop`
  (69 sur 69 au standard) ; pour une autre (71 au standard), l'objet ne dit pas ou elle est
  decrite.
- **`--compare <fichier de prototypes livre>`** : quand un fichier de prototypes livre et l'objet
  divergent, **l'objet compile fait foi** ; l'ecart s'affiche fonction par fonction. Sont
  confrontes la nature (`Function` et son type de retour, ou `Procedure`) et la liste des
  parametres avec leur passage par adresse -- **pas** la declaration de chaque parametre, ou les
  constantes sont resolues. Le fichier peut aussi etre un source : les declarations
  `Public Function`, `Function`, `Procedure` et `proto` sont lues. Une fonction du fichier absente
  de l'objet n'est pas verifiable par lui : un rappel que l'appelant ecrit, une fonction non
  publique ou d'un autre module. Mesure : chaque objet du standard X.13 confronte a son propre
  source, 0 ecart sur 132 828 fonctions communes. Un fichier de prototypes livre est une
  exception : le standard n'en livre qu'un, `proto_a5pmtab.dhsp` (dans le dossier des objets), et
  ses 180 fonctions sont les rappels de l'ecran-tableau, qu'`a5pmtab.dhop` appelle sans les
  porter -- l'objet n'en verifie aucune.
- **Codes de retour** : 0 interface lue (et fonction trouvee) ; 1 pas d'interface lisible -- le
  message dit si elle est vide ou si le bloc n'aboutit pas -- ou fonction absente ; 2 fichier
  introuvable ou illisible ; 3 interface lue, mais un debut d'interface plus haut dans l'objet
  bute sur un enregistrement incoherent : elle peut etre partielle, une ligne `; ATTENTION` le
  dit (aucun cas au standard) -- une fonction absente de cette partie lue rend aussi 3, « verdict
  incomplet », jamais 1. Lecture binaire seule : l'objet n'est jamais modifie.
- **Du nom au module -- le dossier des objets avec `--function <nom>`** : l'outil nomme le ou les
  objets dont l'interface declare cette fonction (casse ignoree, nom entier : `Bb_chargement` ne
  designe pas `Bb_chargement_ap`), avec son en-tete. L'interface
  fait foi, pas le binaire : un objet qui ne fait qu'appeler la fonction porte aussi son nom (au
  standard X.13, `gtpmpce.dhop` et `gtpmpce000.dhop` portent `Next_Mouv` en entier sans la
  declarer, et le graphe les donne pour appelants ; seul `gtpmfic.dhop` la declare ; dix autres
  `gtpmpce*.dhop` n'ont `next_mouv` que dans un nom plus long, `ReaderNext_MouvCA` ou
  `Next_Mouvement_Tiers`, que l'outil ne compte pas). Ces
  objets qui portent le nom sans le declarer sont nommes a part, apres le verdict
  (`; porte le nom sans le declarer : <objet>`) : un appelant ou une simple mention, l'outil ne
  departage pas un appel d'une mention (section suivante). C'est le module declarant qui manque a
  un `Module` (ou l'include qui le declare). Le lancer sur
  chaque dossier d'objets de l'implicite, specifique compris : une fonction d'une surcharge n'est
  declaree que la. A employer sur besoin, pas a chaque recherche. Codes de retour : 0 un objet au
  moins la declare ; 1 aucun des objets lus -- le message renvoie aux sources (un `define`, une
  constante d'include) ; 2 aucun objet `.dhop` lu dans le dossier, ou `--compare` donne avec un
  dossier : pas de verdict ; 3 un objet qui porte le nom a une interface abimee ou illisible,
  comme en mode fichier : il est nomme, et la liste peut etre incomplete -- jamais « aucun » sans
  le dire. La sortie dit combien d'objets ont ete lus et nomme les illisibles.
  Mesure : les 7 393 objets du standard X.13 lus en 5 a 20 s.

### Qui appelle un point d'accroche que le standard declare vide

Quand aucun source livre n'appelle un point d'accroche d'une ouverture (`xxtt*`), son appelant peut
etre un module protege, par un appel transactionnel (`xmt_call`...). Mesure au standard X.13 :
`Bb_chargement_ap`, declare vide dans `ggtt003.dhsp`, n'a aucun appel dans les sources livrees ; le
graphe lui donne six routines appelantes, dans les modules proteges `ggpp003` (quatre) et `ggpp004`
(deux).

1. **Le graphe d'abord** (skill `querying-diva-graph`) : `get_call_graph(<ouverture>, direction
   incoming)` rend `incoming_xmt_calls` -- la routine appelante, son fichier, la fonction de
   transaction et la `resolution` ; ou la recette `xmt_callers_of` sur le nom du point. Puis les
   champs que la routine appelante ecrit : `ACCESSES_FIELD` dont `access_type` contient `write`
   (`Remplir_G6T1sql`, appelante de `Bb_chargement_ap`, en ecrit 15, dont `Des` de `gtfdd`). Le
   graphe ne dit pas l'ordre des instructions dans la routine (un champ ecrit avant ou apres
   l'appel), ni ce que transmet un `PingLocal`. Et il ne departage pas les homonymes : les six
   appels sont rattaches a la declaration de `ggtt003.dhsp`, en `resolution: fallback` (par le nom
   seul), alors que `ggtt004.dhsp` declare le meme nom.
2. **Sans graphe, l'outil** : `extract_dhop_protos.py <objets> --function <nom>` nomme, a part du
   declarant, les objets qui portent le nom sans le declarer. Pour `Bb_chargement_ap` :
   `ggpp003.dhop` et `ggpp004.dhop` (les appelants du graphe), et `ggttnga001.dhop`, qui ne le porte
   que dans le commentaire d'un de ses prototypes -- une mention, que l'outil ne distingue pas d'un
   appel.
3. **Jamais un ordre d'appel tire des chaines d'un objet** : le nom n'apparait qu'une fois dans
   `ggpp003.dhop`, ou le graphe compte quatre routines appelantes. Ni le nombre ni l'ordre des
   occurrences ne disent quand le point est appele.

Les objets sont ceux de la version installee chez le client (le dossier des objets, `/objets/`
dans les chemins harmony) : l'interface correspond exactement a cette version, la ou le graphe est
l'instantane d'une version donnee. Mesure sur le standard X.13 : 6 564 des 7 393 objets portent
des prototypes (161 492 fonctions) et 274 des structures publiques ; les 812 autres ont une
interface vide. 2 403 objets a prototypes n'ont pas de source du meme nom.

---

## Scripts disponibles

```
scripts/verify_x13.py            # Verification + impact + extraction
scripts/find_callers.py          # Appelants d'une routine, code des masques compris, sans plafond
scripts/extract_context.py       # Wrapper de _structural_parser.py (snippet autour d'une ligne)
scripts/_structural_parser.py    # Vendored from linting-diva-code (parse structurel DIVA)
scripts/extract_dhop_protos.py   # Signatures publiques d'un module livre compile sans source (.dhop)
```

**Vendoring** : `_structural_parser.py` est une copie de `linting-diva-code/scripts/_structural_parser.py`. Procedure de mise a jour : modifier le canonique, copier dans ce skill, verifier `md5sum` identique.

---

---

## Tests

```
py searching-erp-sources/tests/run_all.py
```

A lancer apres toute modification de `scripts/`. Les cas gardent une propriete unique :
**la sortie ne doit pas affirmer plus que le travail accompli**. Ils verifient que les
mots-cles ecartes sont nommes, que le repli de cadrage est signale avec sa raison, que
la version est declaree et jamais affirmee, et qu'un mot court ne ramene plus de bruit.
Detail : [tests/README.md](tests/README.md).

## References

- `reference/search-strategies.md` -- strategies de recherche, cadrage, bornes, cascade, format des JSON intermediaires
- `reference/x13-impact-patterns.md` -- regex pour detecter les callers (Call, Execute, Module, HFileVersion)
