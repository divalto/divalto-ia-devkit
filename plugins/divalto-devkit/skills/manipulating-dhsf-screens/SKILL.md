---
name: manipulating-dhsf-screens
description: >-
  Parse, genere, modifie et surcharge les masques ecran Divalto (.dhsf). Parse un .dhsf en
  arbre structurel JSON, genere un .dhsf depuis un template (zoom SQL, ecran CRUD, simple),
  modifie un masque existant (ajout champ, colonne, page au bon numero, declaration d'une
  instance dans [enregistrements], noms= sur des objets pour XmeSetAttribut, adaptation d'un
  masque a une autre table), dit comment corriger le code [diva] d'un masque, scaffolde des
  surcharges masque (xxx_sqlu.dhsf) et controle leurs compagnons _base pour une
  montee de version (standard d'origine intact, et ou en est la mise a niveau de
  chaque couple). A utiliser quand il faut creer, modifier,
  adapter ou surcharger un masque ecran DIVA (zoom SQL, ecran de saisie, affichage d'une
  entite), ou corriger une erreur de compilation de masque (page non definie, enregistrement
  inconnu).
---

# manipulating-dhsf-screens

Manipulation complete des fichiers masque ecran Divalto (.dhsf) : parsing structurel, generation par template, modifications incrementales, et **surcharge** d'un masque standard.

## References documentaires

### Structure et surcharge

- **Structure d'un .dhsf** : [reference/dhsf-structure.md](reference/dhsf-structure.md) -- les 8 sections d'un masque, convention de nommage universelle (`e` en position 3), section `[diva]` qui contient du code DIVA executable.
- **Mesures du corpus** : [reference/mesures-corpus.json](reference/mesures-corpus.json) -- le releve **date** des chiffres cites par les pages (composants -- dont groupe radio, case a cocher, liste multichoix et bouton --, `esp_si_zero`, `param_case`, `col_depl`, chaine des pages), avec ce qui est mesure et ce qui reste **non etabli**.
- **Modifier un masque existant** : [reference/edition-masque-existant.md](reference/edition-masque-existant.md) -- numero d'une page et reserve d'une surcharge, ligne `[enregistrements]` (taille lue dans le dictionnaire), adaptation a une autre table, `noms=` d'objets existants, et la voie pour corriger le code `[diva]` (surcharger une procedure du standard).
- **Surcharge masque** : [reference/dhsf-overwrite-pattern.md](reference/dhsf-overwrite-pattern.md) -- pattern `<base>u.dhsf`, 3 proprietes a ajouter + 2 a modifier dans `[masque]`, compagnon `_base.dhsf`, mecanique `[diva]`/`[diva_base]`, edition en place vs ajout, integration avec `.dhps` de surcharge.

### Composants graphiques (1 fichier par composant)

- **Libelle statique** : [reference/composant-obj-texte.md](reference/composant-obj-texte.md) -- grammaire complete, datapoints valides empiriquement
- **Saisie / affichage de donnee** : [reference/composant-champ.md](reference/composant-champ.md) -- wstyle vs saisie, distinction `[presentation].cadrage` vs `[description].cadrage`, triplet bouton zoom F8, cas `saisie=objgraph`, templates
- **Groupe de radio boutons** : [reference/composant-groupe-radio.md](reference/composant-groupe-radio.md) -- liaison donnee portee par le groupe, blocs enfants `[radio_bouton]` (coordonnees absolues, `valeur=` quotee), pieges touches `f9w`/`f10w`, `attache_*=non` jamais persistes, `[commentaires]` verbatim colonne 0
- **Case a cocher** : [reference/composant-case-a-cocher.md](reference/composant-case-a-cocher.md) -- liaison donnee autonome, couple `valeur="<coche>","<non coche>"` (convention `"2","1"`, 96,5 % du standard), liaison multichoix `choix=`, `[info_bulle]` en fin de composant (asymetrie avec groupe_radio)
- **Liste multichoix** : [reference/composant-multi-choix.md](reference/composant-multi-choix.md) -- liste deroulante liee a une table multichoix (`choix="<XX>fdmc.dhfi","<CODE>"`, code jamais vide), regle de persistance `obligatoire` (defaut oui : seul `obligatoire=non` s'ecrit), `noms=` multiples separes par `;`
- **Bouton poussoir** : [reference/composant-bouton-graphique.md](reference/composant-bouton-graphique.md) -- attributs prefixes `w`, traitement discrimine par `wetype_trait` seul (absent = generation de caracteres ; un bouton sur cinq porte des attributs residuels), `wid_ressource` genere, squelette `Btn_<Texte>_Clic` dans `[diva]`
- **Cadre decoratif avec en-tete** : [reference/composant-groupbox.md](reference/composant-groupbox.md) -- 3 couleurs canoniques, imbrication + marges visuelles, comportement runtime au focus, regle z-order
- **Element graphique pur** : [reference/composant-cadre.md](reference/composant-cadre.md) -- 19 valeurs `nature=`, `nature=vide` defaut implicite, `epaisseur=0` invisible, couleurs canoniques (piege `TRAIT_SIMPLE`=blanc), tri auto par surface
- **Image fixe** : [reference/composant-bitmap-constante.md](reference/composant-bitmap-constante.md) -- 2 niveaux de referencement, 8 valeurs `actionbitmap=`, surcharges non exposees AGL
- **Image dynamique** : [reference/composant-bitmap-variable.md](reference/composant-bitmap-variable.md) -- le champ DIVA contient un nom de fichier, un bitmap de la feuille de styles ou un nom interne `#`, pattern multi-dimensions, contraintes `saisie=non`
- **Texte multiligne** : [reference/composant-rich-edit.md](reference/composant-rich-edit.md) -- 7e type de composant : grammaire de `[rich_edit]`/`[param_rich_edit]`, les 4 cles et leur sens (`largeur` toujours ecrite, `format=en_croix` = texte brut, `mode_ecriture=2` = texte dans la donnee), les 7 `wstyle` avec leur frequence reelle (`RTF_NOTE` n'est que le 4e). Le standard fait le multiligne en `[rich_edit]`, pas en `[champ]`.
- **Pages cote a cote** : [reference/composant-grille-wpf.md](reference/composant-grille-wpf.md) -- grille et panels : `grille_parent` + `[param_panel] page` (810/810), l'unite de ligne vaut **8**, et pourquoi la regle "somme des nb_lig = hauteur de grille" **ne se verifie pas** (23 % au mieux).

### Regles transverses

- **DIVA case-sensitivity** : [reference/diva-case-sensitivity.md](reference/diva-case-sensitivity.md) -- DIVA insensible / SQL Divalto sensible / convention AGL lowercase
- **Feuilles de style** : [reference/surcharge-feuilles-style.md](reference/surcharge-feuilles-style.md) -- mecanisme `fstylewpfu.dhfi`, taxonomie complete des surcharges Divalto
- **Pilotage dynamique** : [reference/xmesetattribut-dynamique.md](reference/xmesetattribut-dynamique.md) -- `noms=` + `XmeSetAttribut`, masquer/griser/restaurer des composants au runtime, liste des attributs `AN_*` et valeurs `AV_*` ; numero de colonne par nom (`XmeListGetColumnNumberByName`, 0 a tester), colonnes masquees et tri
- **Bouton de toolbar et point d'arret** : [reference/bouton-toolbar-arret.md](reference/bouton-toolbar-arret.md) -- un bouton leve un point d'arret (`wetype_trait=arret` + `warret`) que le zoom recoit dans `ZoomArret` ; bouton identifie (`wid_ressource`, forme du standard) ; numero dans la plage du specifique `1000..1999`, premier libre propose par `scripts/find_free_arret.py` ; page popup ouverte par `Saisie_Page` (bloquant : tester la touche de sortie)
- **Volets Ywpf** : [reference/volets-ywpf.md](reference/volets-ywpf.md) -- panneau lateral et page affichee : **trois mecanismes distincts** (`Gerer_Volet` pilote le panneau, `EcrirePageCouranteVolet` la page memorisee, `Reafficher_Volet_Spe` le reaffichage seulement). Aucun des trois, seul, ne fait apparaitre une page donnee **a l'ouverture** -- il faut la bascule active complete dans un hook post-premier-affichage, avec garde one-shot
- **Tableaux A5PMTAB** : ce n'est pas un composant de masque -- voir le skill [`coding-a5pmtab-screens`](../coding-a5pmtab-screens/SKILL.md) (callbacks, `Creer_Parametre`, `AP_*_Tableaux`, ecrans multi-tableaux)
- **Masques d'impression (.dhsi)** : meme famille de format, autre skill -- [`manipulating-dhsi-screens`](../manipulating-dhsi-screens/SKILL.md) (lire, comparer, modifier un masque ; fiches par composant : blocs au lieu de pages, objets imprimables, feuille de style `fstyleimp.dhfi`)

### Ergonomie (UX)

- **Normes graphiques** : [reference/normes-graphiques.md](reference/normes-graphiques.md) -- espacements canoniques (X=5, Y=8/26), tailles autorisees, styles WPF, ordre onglet Identifiants, formules de placement.
- **Criteres de selection d'un zoom** (recommandation, pas une regle) : un champ sur lequel l'utilisateur filtre devrait aussi se voir en colonne de la liste -- la meme information sous un autre nom de colonne suffit -- et le libelle d'une reference filtree aide a la lire. Pour une case a cocher ou un bouton radio, c'est un choix metier. Audit a la demande : `scripts/audit_filtres_sans_colonne.py` (section 9). Une regle, elle : un critere vit dans un enregistrement de selection dedie (`<vue>_sel` d'un zoom, `gtsel_debut` de l'explorateur de pieces), jamais sur l'instance des colonnes de la liste (#935, [recordsql-advanced.md](../coding-diva-advanced/reference/recordsql-advanced.md) du skill `coding-diva-advanced`, section « Explorateur »).

Lors de la generation ou de la modification d'un masque, appliquer systematiquement les regles de `reference/normes-graphiques.md` :
- Toute page FICHE commence a X=5 (bord gauche), premier objet a Y=8 sans onglet ou Y=26 avec onglet.
- Les groupes se terminent a 5 du bord droit.
- Les libelles accoles suivent `Pos X(libelle) = 1 + Pos X(champ) + Taille(champ)`.
- Si le masque est associe a un dictionnaire contenant `Ce1`/`Note`/`Joint`/`UserCr`/`UserCrDh`/`UserMo`/`UserMoDh`, l'onglet Identifiants doit les exposer dans l'ordre canonique (Codes enregistrements -> [Protection/Derniere operation] -> Creation + Derniere modification).

## Convention de nommage

Tout masque `.dhsf` a `e` en **position 3** (regle universelle). Verification rapide d'un nom :

```
py manipulating-dhsf-screens/scripts/is_dhsf_filename.py --filename gtez000_sql.dhsf
```

Decompose le nom en `{domain, type, id, is_surcharge}`. Voir [reference/dhsf-structure.md](reference/dhsf-structure.md) section "Convention de nommage". **`is_surcharge` est une PRESOMPTION** deduite du seul suffixe `u` : ce script ne voit qu'un nom, jamais le fichier, ou se lit le signe : `surcharge=oui` dans `[masque]` (ecrit par `surcharge_mask.py` ; aucun des 2 438 masques du standard X.13 ne porte la cle `surcharge=`), ou a defaut le compagnon `<nom>_base.dhsf` a cote. Tout nom finissant par la lettre `u` est donc flague -- les 5 masques du standard X.13 dans ce cas (`a5eepersmenu`, `rceebordereau`, `rcembordereau`, `rceztreressimu`, `speewebscru`) n'en sont aucun.

## Quand utiliser ce skill

- Creer un nouveau masque ecran (.dhsf) a partir d'un template
- Ajouter un champ, une colonne de tableau, ou une page a un masque existant
- Declarer une instance dans `[enregistrements]`, nommer des objets existants (`noms=`)
- Adapter un masque existant a une autre table (zoom recopie d'un voisin)
- Corriger du code deja ecrit dans le `[diva]` d'un masque (section « Portee et limites »)
- Analyser la structure d'un masque (pages, elements, widgets, enregistrements)
- Inspecter les liaisons donnees (vue, champ, alias) d'un masque
- **Surcharger un masque standard** : creer un `<base>u.dhsf` qui ajoute / modifie des comportements sans toucher au standard

## Scripts

### 1. dhsf_parser.py -- Parseur structurel

Entree : chemin vers un .dhsf
Sortie : arbre JSON complet (masque, pages, elements, ressources, diva) avec line ranges

```
py manipulating-dhsf-screens/scripts/dhsf_parser.py --path <fichier.dhsf>
py manipulating-dhsf-screens/scripts/dhsf_parser.py --path <fichier.dhsf> --summary
```

Mode `--summary` : metriques et squelette (pages avec compteurs d'elements).
Mode complet : arbre avec chaque element detaille (position, taille, id, wstyle, donnee, children).

Les line ranges (`line_start`, `line_end`) permettent le round-tripping pour les modifications.

Metriques compatibles avec `linting-diva-code/scripts/dhsf_info.py`.

### 2. dhsf_template.py -- Generation par template

Entree : type de template + parametres JSON + chemin de sortie
Sortie : fichier .dhsf pret (ISO-8859-1 + CRLF)

```
py manipulating-dhsf-screens/scripts/dhsf_template.py --template zoom --output <fichier.dhsf> --params '<json>'
```

Templates disponibles :
- `zoom` : zoom SQL standard (12 pages, FICHE + LISTE, toolbars)
- `crud` : ecran CRUD (ENTETE + LIGNE + PIED, menu + toolbar)
- `simple` : dialogue minimal (1 page, 2 widgets)

Parametres JSON (zoom) :
| Parametre | Description | Exemple |
|-----------|-------------|---------|
| `rsql_file` | RecordSql sans .dhoq | `"rtlrsfamrglt"` |
| `vue_lower` | Nom de vue minuscule | `"famrglt"` |
| `vue_camel` | Nom de vue CamelCase | `"FamRglt"` |
| `champ_cle` | Champ cle minuscule | `"rgltfam"` |
| `champ_cle_label` | Libelle du champ cle | `"Code"` |
| `libelle_masque` | Description du masque | `"familles de reglement"` |
| `fichier_aide` | Fichier aide sans extension | `"rtfaide"` |
| `masque_file` | Nom du fichier sans .dhsf | `"rtez099_sql"` |
| `titre_creation` | Titre popup creation | `"Famille a creer"` |
| `no_libelle` | Si true, supprime les widgets Lib du masque | `true` (optionnel) |

### 3. dhsf_modify.py -- Modifications incrementales

Entree : chemin .dhsf + action + parametres JSON
Sortie : fichier modifie en place, JSON de resultat sur stdout

```
py manipulating-dhsf-screens/scripts/dhsf_modify.py --path <fichier.dhsf> --action <action> --params '<json>'
```

Actions :
| Action | Description | Parametres obligatoires |
|--------|-------------|------------------------|
| `add-field` | Ajoute obj_texte + champ a une page | `page_numero`, `label`, `vue`, `champ`, `alias` |
| `add-column` | Ajoute champ_tableau a un tableau | `page_numero`, `titre`, `vue`, `champ`, `alias` |
| `add-page` | Ajoute une page avec onglet_page, au numero qui suit la derniere | `libelle`, `onglet_nom`, `onglet_libelle` (`numero`, `sans_reserve` facultatifs) |
| `add-groupbox` | Englobe des champs existants dans un `[groupbox]` (MVP wrapper-only) | `page_numero`, `texte`, `champs` (liste d'ids) |
| `add-record` | Declare une instance dans `[enregistrements]`, taille lue dans le dictionnaire | `fichier` (`.dhsd`/`.dhoq`), `table`, `alias` (`dictionnaire` facultatif) |
| `set-noms` | Pose ou complete le `noms=` d'objets existants (pilotage `XmeSetAttribut`) ; des objets, pas un onglet -- un onglet se nomme a la main | `page_numero`, `ids`, `noms` (un nom) |
| `remap` | Adapte les liaisons a une autre table : plan, puis application | `instances`, `champs` (voir ci-dessous) |
| `validate` | Lecture seule : rejoue tous les controles (DHSF01 a DHSF09) | `{}` (pas de parametre) |

Chaque action creatrice met a jour `dernier_id` ; toute action qui ecrit met a jour l'horodatage de
la ligne 1 et `date_modification` -- jamais `date_modif_base` d'une surcharge, la date du standard,
immuable dans la version. Sauvegarde avant ecriture : `<fichier>.devkit.bak` (cachee, glissante ;
une copie `.bak` du collaborateur n'est jamais touchee). Un compagnon `<nom>_base.dhsf` (la copie du
standard) n'est jamais modifie : toute action qui ecrit le refuse.

**Modifier un masque existant** -- detail et exemples : [reference/edition-masque-existant.md](reference/edition-masque-existant.md).
- `add-page` : sans `numero`, la page qui suit la derniere ; un numero qui laisse un trou est refuse
  (le standard numerote ses pages sans trou) -- `dernier_id_page` compte les `ident_unique`, pas les
  numeros. Dans une surcharge sans page propre, **5 pages vides de reserve** d'abord, puis la page.
- `add-record` : la ligne `[enregistrements]` qu'exige un objet lie ; taille 1024 pour un `.dhoq`, `Taille=` **lue dans le dictionnaire**
  pour un `.dhsd`. Le `Public Record` du code ne la remplace pas et n'est pas exige pour l'objet.
- `remap` : un **plan** en lecture seule, puis `appliquer: true`, refuse tant qu'un champ (a mettre
  dans `champs` ou `supprimer`) ou une liste de choix (`convertir` ou `garder_liste`) n'a pas sa
  decision. Rien n'est converti ni supprime sans etre cite ; les pages et le code ne sont pas touches.

Sur un masque qui declare `surcharge=oui`, les id sont alloues au-dessus de 1000000 (les
`ident_unique` de page au-dessus de 100000), meme si le compteur du fichier est plus bas. Dans
ce cas la sortie porte `avertissements` : la numerotation du masque avait ete perdue, et les
elements deja numerotes dans la plage du standard sont a renumeroter a la main, au-dessus du
compteur -- le dire au collaborateur.

**`add-column` -- parametre optionnel `fl_aff`** : controle l'etat
d'affichage de la colonne dans `[param_colonne]`. Trois valeurs :

| `fl_aff` (param) | Comportement | Ligne generee dans `[param_colonne]` |
|------------------|--------------|----------------------------------------|
| `toujours` | Colonne **toujours** affichee (non masquable) | **aucune** ligne `fl_aff` |
| `oui` | Affichee **par defaut** mais masquable par l'utilisateur | `fl_aff=oui` |
| `non` | **Non affichee** par defaut (masquee, activable par l'utilisateur) | `fl_aff=non` |

Piege : dans le `.dhsf`, `fl_aff` **absent** n'est PAS "non par defaut" -- c'est
"toujours affichee". C'est pourquoi l'etat "toujours" se code par l'**omission**
de la ligne (valeur de param `toujours`), et non par une valeur litterale.
Pour une colonne masquee par defaut, passer `fl_aff=non` -- jamais pour une colonne qui sert de
critere de tri ou qu'un programme retrouve par son nom ([reference/xmesetattribut-dynamique.md](reference/xmesetattribut-dynamique.md)).
**Defaut du script : `toujours`**, comme une colonne creee dans Xwin (une valeur de param inconnue est ramenee a `toujours`).

**`add-groupbox` (mode wrapper-only)** : calcule la bounding box des
champs cibles + marges (`margin_top=16` pour la reserve titre, `margin_x=5`,
`margin_bottom=6`) puis insere le bloc `[groupbox]` avant le 1er champ cible.
Les champs ne sont **pas** repositionnes (restent comme freres dans la page,
visuellement a l'interieur du groupbox). Le repositionnement des champs
(qui deviendraient enfants du groupbox, espacement 14 / offset 16 des normes
graphiques) n'est pas gere.

**Validation automatique post-modification** : apres chaque action qui ecrit, le script re-parse le fichier et execute **toutes** les familles de controles, comme `--action validate` (une seule liste, `validations()`). Le resultat est inclus dans le JSON de retour sous la cle `post_validation`. Idem pour `dhsf_add_fk.py`.

**9 regles, quatre familles**, que `--action validate` comme la post-validation apres modification cumulent dans une seule liste `violations`.

- **Layout des groupbox** (`DHSF01`-`DHSF05`) -- formules de `reference/normes-graphiques.md` section 5.
- **Chaine des pages** (`DHSF06`-`DHSF07`) -- un `suiv=`/`prec=` qui designe une page absente du masque.
- **Numerotation des pages** (`DHSF08`) -- une page manque entre 1 et la derniere.
- **Instances declarees** (`DHSF09`) -- un objet lie a une instance absente de `[enregistrements]`.

| Regle | Severite | Formule ou condition | Regle linter |
|-------|----------|----------------------|--------------|
| DHSF01 | error | `taille_groupbox >= NbLignes * espacement + 18` (borne min : espacement=10). **`NbLignes` = positions Y distinctes**, pas nombre d'enfants : une grille 2x2 porte 4 enfants sur 2 lignes. **Inerte sur un masque reel** : les enfants d'un groupbox y sont ses **freres**, pas des imbriques, et `parse_dhsf` ne declare comme conteneurs que `tableau` et `groupe_radio` (5 groupbox sur les 3 masques livres, **0 enfant vu**) | E20 (meme formule, meme inertie) |
| DHSF02 | warning | `Y(premier enfant) - Y(groupbox) >= 15` (reserve titre) | -- |
| DHSF03 | warning | Entre deux groupbox consecutives sur meme X : gap >= 8 | E21 |
| DHSF04 | warning | `max_X(obj) <= nb_col * 4` (saturation largeur, cause "clip grille") -- objets du repere de la page (cf. ci-dessous) | -- |
| DHSF05 | warning | `max_Y(obj) <= nb_lig * 9`, borne incluse (saturation hauteur) -- objets du repere de la page | -- |
| DHSF06 | error | `suiv=N` designe une page N absente du masque | -- |
| DHSF07 | error | `prec=N` designe une page N absente du masque | -- |
| DHSF08 | error | une page manque entre 1 et la derniere ; 2 438 masques du standard sur 2 438 sont numerotes sans trou | -- |
| DHSF09 | error | un objet `donnee=<table>,<champ>,<instance>` dont l'instance n'est pas dans `[enregistrements]` (les 148 965 liaisons du standard ont la leur) ; corriger par `add-record` | -- (E13 dit l'inverse : declaree, non referencee) |

> **DHSF04/DHSF05, ce qui est juge** : les objets dans le repere de la PAGE. Le `[tableau]`
> lui-meme est controle, comme un `panel_wpf` ; tout ce que le parseur range sous lui (colonnes, `arbre`, quel que
> soit le type) est dans le repere du tableau, qui defile, et n'est pas juge -- une colonne ou un
> `arbre` que le parseur detache de son tableau non plus. Un axe de taille 65530 (-6,
> taille automatique) n'est pas controle. Ce
> sont des **avertissements**, comme pour xwin7 : une compilation qui porte « Objet en dehors
> de la clip grille » reussit. Mesure sur les 2 438 masques du standard X.13 : 0 constat (273
> faux constats sur les colonnes avant). Cf. `reference/normes-graphiques.md`.

> **La colonne « Regle linter ».** Un producteur et `lint_diva.py` verifient
> parfois la meme chose et le disent avec deux codes ; cette colonne fait le lien.
> Deux controles ont leur double : E20 (cadre sous-dimensionne, la formule de DHSF01) et
> E21 (ecart entre deux cadres, celle de DHSF03). Les sept autres n'existent que dans ce
> skill ; E13 regarde le sens inverse de DHSF09 (une instance declaree, non referencee).

Format du `post_validation` :

```json
{
  "valid": true,
  "masque_valide": true,
  "violations": [{"rule": "DHSF04", "severity": "warning", "page": 1, "id": 7, "type": "groupbox", "detail": "..."}],
  "nouvelles": [{"rule": "DHSF04", "severity": "warning", "page": 1, "id": 7, "type": "groupbox", "detail": "..."}],
  "preexistantes": 0,
  "stats": {"total": 1, "errors": 0, "warnings": 1}
}
```

L'orchestrateur (humain ou `creating-diva-entity`) DOIT lire ce `post_validation` apres chaque modification. `violations` liste tout, ce que la modification a **ajoute** en tete (`nouvelles`) ; `preexistantes` compte ce que le masque portait deja (une violation se reconnait a sa regle, sa page, son `id` et son type). Deux verdicts, pour deux questions : `valid` est celui de la **modification**, vrai si elle n'ajoute **aucune erreur** -- un masque qui en portait deja reste modifiable, et ses anciens constats ne noient plus les nouveaux ; `masque_valide` est celui du **masque**, vrai s'il ne porte aucune erreur -- le verdict que rend `--action validate` (`valid` = aucune erreur). Les erreurs (DHSF01, DHSF06 a DHSF09) indiquent un masque casse ; les avertissements (DHSF02-DHSF05) un ecart a la charte ou a la clip grille, que xwin7 signale sans refuser la compilation.

### 4. dhsf_add_fk.py -- Binding "FK par zoom standard"

Entree : un `.dhsf` existant + une ou plusieurs FK a declarer.
Sortie : le `.dhsf` est modifie en place (ISO-8859-1 + CRLF) pour ajouter
les 3 couches du binding FK (cf. skill [`binding-zoom-to-field`](../binding-zoom-to-field/SKILL.md) et son `reference/fk-pattern.md`).

```
py manipulating-dhsf-screens/scripts/dhsf_add_fk.py --path <fichier.dhsf> --rsql RaceChienSQL \
    --src-table RACECHIEN \
    --fk RacPays:T013:9053 --fk RacDev:T007:9047
```

Pour chaque FK, le script :
1. Localise le bloc `[champ]` dont `donnee=...,<champ>,...` match (case-insensitive)
2. Enrichit les sous-sections du bloc :
   - `[param_saisie]` : `table_associee=oui`
   - `[touches]` : `f8=<zoom>`
   - `[traitements]` : `diva_apres="Champ_<CHAMP>_<id>_Ap"`
   - `[boutons]` : entry `"zoom"`
3. Injecte la procedure callback `Champ_<CHAMP>_<id>_Ap` dans la section `[diva]`
   avant `[/diva]`, appelant `Check_<SRC_TABLE>_Field_<CHAMP>_Lib`

Le `<id>` est un **compteur sequentiel global** alloue parmi les procedures
`Champ_*_Ap` du fichier (pas l'id widget DOM). Si le bloc `[champ]` pour un
champ FK n'est pas trouve, un warning est emis et le callback est quand meme
genere dans `[diva]` (pour que l'utilisateur complete manuellement le
bloc `[champ]` apres).

Ce script fonctionne avec `generating-objet-metier --fk` (FK-01) pour livrer
les 3 couches solidaires : Module Check (dhsp) + masque structurel (dhsf [champ])
+ callback applicatif (dhsf [diva]).

> **Variante legere -- controle d'existence seul (sans zoom de saisie)** : si l'on
> veut uniquement **valider** qu'un code saisi existe dans une table standard `T0xx`
> (sans FK dans l'objet metier ni bouton zoom F8), le pattern est plus simple :
> importer `Module 'GTTMCHKT0xx.dhop'` dans le `[diva]` de la surcharge, et appeler
> **`Find_T0xx(<champ>)` directement dans le `diva_apres`** du champ (auto-erreur, pas
> de check du retour). Edition du `[diva]` par `patch_file.py` (section « Portee et
> limites ») -- non automatisee par `dhsf_add_fk.py` (qui, lui, pose le binding zoom complet). Pattern et ancrage corpus
> documentes dans [`binding-zoom-to-field/reference/fk-pattern.md`](../binding-zoom-to-field/reference/fk-pattern.md)
> (section *Pattern B*).

### Contrainte sur add-field : attributs de page obligatoires

L'action `add-field` exige que la page cible possede les 5 attributs
obligatoires : `numero`, `nb_lig`, `nb_col`, `offset_lig`, `offset_col`.
Si un attribut manque, l'action est refusee avec un message explicite
(ne cree pas un bloc invalide).

Dans un **masque zoom** (template `zoom`) :
- **Page 1** : page principale zoom (generalement liste) -- attributs en place
- **Page 11** : **page fiche** -- c'est la page a cibler pour ajouter des champs metier (detail d'un enregistrement)
- Autres pages (2-10, 12+) : popup, saisie cle, etc. -- usage specifique

Regle generale : pour ajouter un champ de donnee dans un zoom, utiliser
`page_numero=11`.

### 5. surcharge_mask.py -- Scaffolder de surcharge masque

Cree une surcharge `<base>u.dhsf` + son compagnon `<base>_base.dhsf` a partir du masque standard.

```
py manipulating-dhsf-screens/scripts/surcharge_mask.py --standard <chemin_standard.dhsf> --output-dir <dest>
```

Actions :
1. Lit le timestamp du standard depuis l'en-tete `;>xwin4obj 7.0 <TS>`
2. Cree le compagnon `<base>_base.dhsf` (copie exacte du standard, gere par l'outillage -- ne pas editer)
3. Cree le masque user `<base>u.dhsf` avec les 5 proprietes `[masque]` modifiees pour declarer la surcharge :
   - AJOUTE   `surcharge=oui`
   - AJOUTE   `date_modif_base="<TS_STANDARD>"`
   - AJOUTE   `niveau_surcharge=1`
   - REMPLACE `dernier_id` par `1000000`
   - REMPLACE `dernier_id_page` par `100000`
4. Preserve ISO-8859-1 + CRLF sur les deux fichiers

Options :
- `--niveau` : seul `1` est produit. Une surcharge de surcharge est **refusee**, exit 1 et rien d'ecrit : `--niveau 2`, ou un masque donne qui est deja une surcharge (`surcharge=`, `date_modif_base=` ou `niveau_surcharge=` dans `[masque]`, ou un `[diva_base]` non vide -- aucun des 2 438 masques du standard X.13 n'en porte). Sa structure n'est pas etablie, et le script y produisait deux `[diva_base]` et un `dernier_id` ramene a 1000000
- `--force` pour ecraser les fichiers cibles existants -- **sans sauvegarde**, la surcharge ET son compagnon. Jamais sur une surcharge en service : son specifique serait perdu, et son compagnon rafraichi sans rejouer le merge

Sortie JSON : `{success, standard, user_mask, base_mask, date_modif_base, niveau_surcharge, proprietes_modifiees, rappels, relecture: {base, user}}` -- exit 1 si l'une des deux relectures est en ecart, ou sur un refus (ci-dessus).

Apres la generation, referencer le masque user dans `[fichiers]` d'un `.dhps` de surcharge (cf. skill `managing-diva-projects`). **Ne pas** lister dans `[sousprojets]` du `.dhpt` parent (PROJ17). Voir [reference/dhsf-overwrite-pattern.md](reference/dhsf-overwrite-pattern.md) pour le workflow complet.

### 6. is_dhsf_filename.py -- Verification de nom

Verifie qu'un nom de fichier respecte la convention masque (`e` en position 3).

```
py manipulating-dhsf-screens/scripts/is_dhsf_filename.py --filename gtez000_sql.dhsf
```

Sortie JSON : `{is_mask, domain, type, id, is_surcharge, is_surcharge_base, is_surcharge_avertissement, reason}`. Exit 0 si masque valide, 1 sinon. Utile en garde-fou avant operation sur un fichier inconnu.

> **`is_surcharge` ne fait pas foi.** Elle est deduite du seul suffixe `u` du nom :
> ce script ne recoit qu'un nom -- il n'ouvre aucun fichier, et ne voit donc pas le
> signe que porte le fichier. Le champ
> `is_surcharge_base` annonce cette base, et `is_surcharge_avertissement` (present
> uniquement quand la presomption est positive) nomme les contre-exemples mesures du
> standard et **comment confirmer** : dans le fichier, `surcharge=oui` dans `[masque]`
> (aucun des 2 438 masques du standard X.13 ne porte la cle), ou le compagnon
> `<nom>_base.dhsf` a cote -- les deux signes que lit `check_compagnons_surcharge.py` ;
> a defaut, l'emplacement du fichier en zone specifique ou l'en-tete du `.dhps`.

### 7. check_compagnons_surcharge.py -- Controle des compagnons `_base`

Verifie que chaque compagnon `<nom>_base.dhsf` est le standard sur lequel sa surcharge a ete
construite : son horodatage d'en-tete doit valoir le `date_modif_base` du masque de surcharge.

```
py manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py --sources <repertoire des sources du projet>
```

Un ecart dit que le compagnon a ete reecrit apres coup -- remplace par une autre version du
standard sans rejouer le merge, ou modifie dans l'editeur -- et que la comparaison au nouveau
standard n'est plus fiable : a passer **avant** elle. Un compagnon sans sa surcharge `<nom>u.dhsf`
a cote sort `compagnon_sans_surcharge`.

**Ou en est une montee de version ?** Avec les standards, chaque compagnon est aussi compare
octet pour octet au masque du meme nom du standard d'origine et du standard cible :

```
py manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py --sources <sources du projet> \
    --standard-source <standard d'origine> [--standard-cible <standard cible> | --projet <projet>.dhpt] \
    [--addon <sources d'un AddOn de l'implicite>]
```

`--projet` lit la cible dans le `cheminbases` du `.dhpt` ; la source se demande au collaborateur.
Chaque couple porte `empreinte.etat` (`identique_source`, `identique_cible`, `desynchronise`,
`sans_antecedent`...) et `empreinte.standard` (`modifie` / `inchange`, `non_mesure` sans l'un des
deux standards) ; totaux dans `bilan_empreinte` et `bilan_standard`. Exit 1 si un couple n'est
pas coherent, est `desynchronise` ou `sans_antecedent` (sauf copie exacte d'un masque d'AddOn
passe a `--addon`), si un compagnon est sans surcharge, ou si aucune surcharge n'est trouvee. Seuls les masques ecran `.dhsf` sont examines. Detail, sortie
JSON et limites :
[reference/dhsf-overwrite-pattern.md](reference/dhsf-overwrite-pattern.md) sections « Controler
un couple surcharge / compagnon » et « Empreinte ».

### 8. audit_champs_obligatoires.py -- Champ obligatoire de l'objet metier, sans halo a l'ecran

Audit **a la demande**, en lecture seule : un champ declare obligatoire dans l'objet metier
(`FieldIsMandatory = true` dans `Get_<E>_FieldProperties`), saisissable a l'ecran sans
`obligatoire=oui`. Si le zoom appelle le controle global (`Check_<E>`), l'ecran refuse le champ vide :
il ne manque que le halo ; sinon le controle n'est pas lance et le vide passe (`appel_controle`).
Un obligatoire **sous condition** (sous un `if` du `case`) est signale a part, a verifier, sans
recommander `obligatoire=oui`. L'inverse (obligatoire a l'ecran seulement) n'est pas signale.

```
py manipulating-dhsf-screens/scripts/audit_champs_obligatoires.py --sources <repertoire des sources> [--sources <autre>] [--format texte]
```

Appariement : l'objet metier, le zoom qui le declare en `Module` (`<xx>tz<nom>.dhsp`), le
masque du meme nom (`<xx>ez<nom>.dhsf`) et les `RecordSql` du zoom -- `Module` et `RecordSql`
lus avec ou sans guillemets, le nom d'instance facultatif. Ne sont compares que les
objets `champ` et `champ_tableau` (une case a cocher, un multi-choix ou un bouton radio porte
toujours une valeur) ; un champ absent du masque n'est pas signale (une entite peut avoir
plusieurs masques). Sortie JSON : `{constats, non_compares, resume}` ; `--format texte` rend
le tableau entite / champ / cle / masque / page / constat. Exit 0 (un audit informe, il ne bloque pas).
Mesure au standard : 180 constats sur 806 couples objet metier / masque compares, dont 39 sans appel direct a `Check_<E>` dans le zoom ; aucun obligatoire sous condition signale : le standard en porte 23 (6 objets metier), tous hors de la comparaison -- 17 en case a cocher, multi-choix ou groupe radio, 4 sans masque apparie, 2 absents des masques apparies.

Le gabarit de zoom du skill (`templates/template_zoom_sql.dhsf`) marque la cle **et le
libelle** `obligatoire=oui`, comme l'objet metier que genere `generating-objet-metier`.

### 9. audit_filtres_sans_colonne.py -- Critere de selection d'un zoom sans colonne dans la liste

Audit **a la demande**, en lecture seule. Recommandation d'ergonomie, pas une regle : un champ
sur lequel l'utilisateur filtre devrait aussi se voir en colonne de la liste ; sinon il ne peut
ni verifier le filtre, ni comprendre pourquoi une ligne remonte.

```
py manipulating-dhsf-screens/scripts/audit_filtres_sans_colonne.py --sources <repertoire des masques ou masque.dhsf> [--sources <autre>] [--format texte]
```

Est signale un objet de la zone de selection (alias `*_sel`), saisissable (pas de `saisie=non`),
dont le champ n'apparait dans aucune colonne d'un tableau du masque. Le rapprochement se fait
sur le **nom du champ** : la vue ecrite dans la zone de selection differe parfois de celle de la
liste pour la meme donnee. Ne sont pas signales : les cases a cocher et les boutons radio (qu'une
option ait sa colonne est un choix metier), ni un masque sans tableau (pas de liste ou appliquer
la recommandation). La meme information sous un autre nom de colonne suffit (`user` montre en
`userx`, `brno` en `entetebr_brno`) : le constat est alors a ignorer, l'audit ne sait pas le
reconnaitre. `aucune_colonne_lue` (et la remarque « a verifier » en texte) : le masque a un tableau
mais aucune de ses colonnes n'a ete lue -- un constat a confirmer au texte du masque. Dans un
repertoire, les compagnons de surcharge `<masque>_base.dhsf` (copies du standard, rien a y
corriger) et les repertoires `_back` (sauvegardes Xwin d'une mise a niveau) ne sont pas lus : ils
sont comptes et nommes ; un masque nomme dans `--sources` est toujours lu. Un repertoire illisible
est dit dans `illisibles` ; un lien ou une jonction n'est pas suivi, il est compte. Sortie JSON :
`{constats, illisibles, compagnons_ecartes, repertoires_back_non_lus, liens_non_suivis, resume}` ; `--format texte` rend le tableau masque / ligne / page / objet /
donnee / remarque. Exit 0 quels que soient les constats (un audit informe, il ne bloque pas) ; 1
si une source est introuvable ou n'est pas un masque `.dhsf` ; 2 si la commande est mal formee.
Mesure au standard : 225 constats dans 125 masques, sur 2 438 -- dont 38 dans 9 masques qui ne sont
pas des zooms SQL ; aucun dans un masque dont aucune colonne n'est lue (les 2 de `rcezebc0d8_sql.dhsf`
venaient d'une colonne que le parseur perdait apres un `[commentaires]`). Le gabarit de zoom du skill
suit la recommandation (0 constat).

### Portee et limites -- corriger le code d'un masque

Aucune action de `dhsf_modify.py` ne reecrit du code. Le code propre d'un masque -- entre `[diva]` et
le premier `[/diva]` -- se corrige avec `patch_file.py` (skill `writing-diva-files`), **sans**
`--force-structured` : toutes ses operations y sont admises, et refusees hors de cette zone.
- **On ne touche jamais au standard** : `[diva_base]` et le compagnon `<nom>_base.dhsf` sont refuses,
  meme avec `--force-structured`. Un traitement du standard se change en le **surchargeant** dans le
  `[diva]` : une `Procedure` du meme nom, **sans** `Public`, qui appelle `Standard.<nom>` si le
  traitement standard doit garder son effet.
- **Garder le nom** d'une procedure qu'un objet appelle (`diva_apres`, `diva_avant`...) : rien ne
  verifie ce lien.

Commande, exemple et regles : [reference/edition-masque-existant.md](reference/edition-masque-existant.md) section 5.

### Le verdict des ecrivains vient d'une relecture

`dhsf_template.py`, `dhsf_modify.py` (ses actions qui ecrivent), `dhsf_add_fk.py` et
`surcharge_mask.py` **relisent** le fichier qu'ils viennent d'ecrire et le comparent, octet
pour octet, a ce qu'ils voulaient ecrire. `success` se deduit de cette relecture, rendue sous
la cle `relecture` (`{octets, conforme, ecarts, sauvegarde}`) ; un ecart donne
`success: false` et exit 1. Ils posaient auparavant `success: true` -- ou sortaient en 0 --
juste apres l'ecriture : un verdict qui decrivait l'intention, pas le fichier.

---

## Tests

```
py manipulating-dhsf-screens/tests/run_all.py
```

A lancer apres toute modification de `scripts/`. La suite garde l'aveu ci-dessus :
elle echoue si quelqu'un retire l'avertissement ou la mention de la base de
deduction. Detail : [tests/README.md](tests/README.md).

## Workflow typique

### Creation / modification standard

1. **Generer** le masque depuis un template : `dhsf_template.py --template zoom`
2. **Valider** la structure : `dhsf_parser.py --summary`
3. **Modifier** incrementalement : `dhsf_modify.py --action add-field`
4. **Re-valider** : `dhsf_parser.py --summary`
5. **Verifier l'encodage** : `writing-diva-files` skill (verify_encoding.py)

### Surcharge d'un masque standard

1. **Identifier** le masque standard dans le pack livre (`<base>_sql.dhsf` : premiere copie trouvee dans les lignes de `{CHEMIN_ERP_STANDARD}`, R-13 de `understanding-integrator-workspace`)
   `{CHEMIN_ERP_STANDARD}` / `{CHEMIN_SPECIFIQUE}` : valeurs du **contrat de session** de `understanding-integrator-workspace` (sa page `reference/contrat-session.md`) -- le standard et le specifique du workspace, jamais un chemin par defaut. Ce sont des **lignes de l'implicite**, a plat : un fichier precis du standard est la premiere copie trouvee dans leur ordre (`find_canonical_file.py`, regle R-13 de `understanding-integrator-workspace`), jamais un sous-chemin ajoute a `{CHEMIN_ERP_STANDARD}`.
2. **Scaffolder** la surcharge : `surcharge_mask.py --standard <chemin_standard> --output-dir <projet_surcharge>/sources`
3. **Referencer** le masque user dans `[fichiers]` d'un `.dhps` de surcharge (`xwin-s-sprojet`, suffixe `u`, **PAS dans [sousprojets]**)
4. **Editer** la surcharge (ajout de composants avec `dhsf_modify.py`, code dans `[diva]` avec `patch_file.py` -- section « Portee et limites ») -- les IDs sont alloues au-dessus de 1000000, les `ident_unique` de page au-dessus de 100000, et la premiere page propre vient apres 5 pages vides de reserve
5. **Compiler** (`buildall`) et **verifier au runtime** que la surcharge est detectee

Voir [reference/dhsf-overwrite-pattern.md](reference/dhsf-overwrite-pattern.md) pour le pattern complet et les anti-patterns.
