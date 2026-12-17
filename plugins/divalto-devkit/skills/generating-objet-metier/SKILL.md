---
name: generating-objet-metier
description: >
  Genere un fichier Module Check (.dhsp) complet pour une entite metier DIVA,
  a partir d'un template Jinja2 et des tokens de nommage. Contient l'en-tete,
  les includes/modules, Init_Module, les ~52 fonctions du pattern standard
  (proprietes, champs, recherche, controle, init, pre/post, autorisations, reservation).
  Ecrit le fichier en ISO-8859-1+CRLF. A utiliser pour creer la couche objet
  metier d'une entite (deuxieme fichier du pattern 3 fichiers).
---

# Generating Objet Metier

## Contenu

- Utilisation rapide
- Workflow complet
- Validation
- Scripts disponibles
- References

---

## Utilisation rapide

```
py generating-objet-metier/scripts/generate_mchk.py \
    --params --domaine Retail --entite FamRglt --table RtlFamRglt \
    --champ-cle RgltFam --description "Famille de reglement" \
    --dhsd "{dictionnaire}.dhsd" --msg-non-trouve <N> \
    --output "output/rttmchkrtlfamrglt.dhsp"
```

Deux valeurs ne se devinent pas et sont **obligatoires** : le code enregistrement de la table,
lu dans la ligne `CE=` du dictionnaire (`--dhsd`), sinon donne par `--ce <champ>,<valeur>` ; et le
numero du message « non trouve » de votre fichier de messages (`--msg-non-trouve`). Le gabarit
portait `Ce1 = '5'` et le message 30002 (« Famille de reglement $1 inexistante ») de l'entite qui
lui avait servi d'original.

---

## Workflow complet

### 1. Generer le fichier .dhsp

Mode autonome (calcul des tokens integre) :

```
py generating-objet-metier/scripts/generate_mchk.py \
    --params --domaine {DOMAINE} --entite {ENTITE} --table {TABLE_SQL} \
    --champ-cle {CHAMP_CLE} --description "{DESCRIPTION}" \
    --dhsd "{dictionnaire}.dhsd" --msg-non-trouve {MSG_NON_TROUVE} \
    --output "{fichier_mchk}"
```

Mode tokens JSON (si les tokens sont deja calcules) :

```
py generating-objet-metier/scripts/generate_mchk.py \
    --file tokens.json --ce {CE_CHAMP},{CE_VALEUR} --msg-non-trouve {MSG_NON_TROUVE} \
    --output "{fichier_mchk}"
```

Mode avec foreign keys (parametre `--fk`, repetable) :

```
py generating-objet-metier/scripts/generate_mchk.py \
    --params --domaine Dav --entite RacChien --table RaceChien \
    --champ-cle RacCod --description "Race de chien" --champ-libelle Lib \
    --fk RacPays:T013:9053 --fk RacDev:T007 --search-dir "<sources du standard>" \
    --dhsd "{dictionnaire}.dhsd" --msg-non-trouve {MSG_NON_TROUVE} \
    --output "gttmchkracechien.dhsp"
```

Format `--fk CHAMP:TARGET[:ZOOM]` :
- `CHAMP` : nom du champ source (ex `RacPays`)
- `TARGET` : entite cible (ex `T013`, `CLI`, `ART`), mise en majuscules. Le module de controle et les fonctions `Find_<target>` et `Get_<target>_Lib` se lisent dans les sources (`--search-dir`)
- `ZOOM` (optionnel) : numero zoom a5tczoom.dhsp (advisory, pas utilise dans le .dhsp mais transmis au `.dhsf`)

`--search-dir REP` (repetable) est **obligatoire avec `--fk`** : les sources du standard du client -- un par ligne de `{CHEMIN_ERP_STANDARD}` -- plus celles du specifique si la cible est une entite du partenaire (contrat de session du skill `understanding-integrator-workspace`). Sans lui, refus (code 2) : un module ecrit sans etre lu peut ne pas exister (`Erreur fatale 8` a la compilation). Le module de controle d'une cible est le fichier `<ff>tmchk<target>.dhsp` qui definit `Find_<target>` en public -- `gttmchk<target>.dhop` le plus souvent, mais `cctmchk<cible>.dhop` (comptabilite), `pvtmchkpar.dhop` (caisse), `rctmchk<cible>.dhop`... Un meme nom dans deux dossiers : seule la copie du premier est lue (ordre de l'implicite). L'appel de `Find_<target>` ne passe `context=true` que si sa signature porte ce parametre. Des FK passees dans les jetons JSON sans `--fk` ne sont pas resolues : une FK sans `module_dhop` n'a ni Module ni appel, et la sortie le signale.

Genere :
- L'import du `Module` de controle de la cible dans la section modules
- Les procedures `Check_<SRC>_Field_<CHAMP>` (validation + Find_<target>, ou existence non controlee si le module n'en a pas) et `Check_<SRC>_Field_<CHAMP>_Lib` (validation + Get_<target>_Lib, ou libelle a blanc si le module de la cible n'en a pas) en fin de fichier

La sortie signale (`avertissements`) ce que le module ne porte pas, sans jamais ecrire d'appel inexistant : une cible sans `Get_<target>_Lib`, un `Find_<target>` qui attend plus d'un parametre (l'appel genere n'en passe qu'un : il ne compile pas tant qu'il n'est pas complete). Si aucun module ne porte la cible dans les dossiers lus (`C6`, `C7`, `C9` au pack X.13 p223a, ou une faute de frappe) : ni import Module ni appel (`Check_` rend 0, libelle a blanc), et un avertissement qui nomme la cible et les dossiers lus.

Cf. le skill [`binding-zoom-to-field`](../binding-zoom-to-field/SKILL.md) et son `reference/fk-pattern.md` (pattern 3 couches + mapping cible -> module) ; la taxonomie des suffixes est celle du skill `managing-diva-dictionaries` (`suggest_nature.py`).

### 2. Valider le fichier genere

```
py generating-objet-metier/scripts/validate_mchk.py \
    --path "{fichier_mchk}" --tokens tokens.json
```

Pour confronter la signature des fonctions d'acces par cle au dictionnaire (MCHK08),
ajouter le `.dhsd` qui declare la table et l'index qui porte la cle primaire :
`--dhsd "{dictionnaire}.dhsd" --table <Table> --index <NomIndex>`. La cle ne se devine pas :
sans ces options, MCHK08 n'est pas verifie et la sortie le dit dans `non_verifie`. Le meme
`--dhsd` / `--table` fait confronter le code enregistrement pose au `CE=` de la table (MCHK10).
Les numeros d'erreur appeles sont confrontes au fichier de messages (MCHK11, MCHK12) : il se
deduit du prefixe (`GT_GererErreurCheck` -> `gtferr.dhfi`), cherche a cote du fichier puis dans
`--search-dir` ; s'il n'existe pas, le donner par `--messages <fichier.dhfi>`.

### 3. Corriger si erreurs

- **MCHK01 (Init_Module absent)** : erreur critique, le template l'inclut automatiquement — si absent, le template est corrompu
- **MCHK02 (INIT non initialise)** : le template l'inclut automatiquement
- **MCHK03 (Stack/UnStack OutputMode)** : le template l'inclut dans PostFetch
- **MCHK04 (OverWrittenBy)** : le template l'inclut automatiquement
- **MCHK05 (encodage)** : le script ecrit en ISO-8859-1+CRLF — si erreur, utiliser le skill `writing-diva-files` pour convertir le fichier
- **MCHK09 (parametre jamais utilise)** : le template n'en produit pas ; sur un mchk ecrit a la main, retirer le parametre de la signature et des appels, ou l'employer
- **MCHK08 (parametre hors cle primaire)** : un champ hors cle ne doit pas voyager comme une cle -- le retirer des fonctions d'acces, et de toute cle de cache
- **MCHK10 (code enregistrement)** : poser le code que declare le `CE=` de la table -- le code est stocke tel que le programme l'a pose
- **MCHK11 / MCHK12 (fichier de messages)** : creer le message, ou regenerer l'index du fichier de messages (xtools) ; livrer toujours les deux fichiers de la paire
- **MCHK13 (PreDelete absente)** : le standard X.13 livre cette variante (18 objets metier, sans traitement avant suppression) ; ajouter la procedure si l'objet a un traitement a faire avant suppression

### 4. Verifier l'encodage

Le generateur **relit** le fichier qu'il vient d'ecrire, avec les controles du verificateur
de `writing-diva-files` (encodage, mojibake, BOM, CRLF, CRLF final, ligne physique de plus
de 251 caracteres), et compare le fichier relu a ce qu'il voulait ecrire. Un ecart donne
`conforme: false` et exit 2 : ne pas enchainer sur la compilation.

> **La description est recopiee telle quelle dans 9 lignes du template.**
> Mesure sur l'entite d'exemple (`FamRglt`) : jusqu'a **189 caracteres**, aucune ligne ne
> depasse 251 ; a 190, une ligne en fait 252 et XWin refuse d'**ouvrir** le fichier (le
> compilateur, lui, l'accepte). La borne exacte depend aussi des noms recopies sur les
> memes lignes. En cas d'ecart « ligne > 251 » : raccourcir la description et regenerer.

Pour un fichier modifie ensuite a la main, `writing-diva-files/scripts/verify_encoding.py`
reste le verificateur.

---

## Validation

Le script `validate_mchk.py` verifie 13 categories de regles :

| Regle | Severite | Quoi |
|-------|----------|------|
| MCHK01 | error | `Init_Module` avec `Get_CheckObject_Data` |
| MCHK02 | error | Record `_INIT` initialise |
| MCHK03 | warning | `Stack/UnStack_OutputMode` dans PostFetch |
| MCHK04 | warning | `OverWrittenBy` present et coherent |
| MCHK05 | error | Encodage ISO-8859-1 + CRLF |
| MCHK06 | error | 21 fonctions obligatoires presentes (les six pre/post lues a leur declaration, pour l'entite qui en declare le plus ; `Get_{TABLE}_Lib` n'en est pas : une entite sans libelle n'en a pas) |
| MCHK07 | warning | Nommage coherent avec les tokens |
| MCHK08 | warning | Parametre d'acces par cle hors cle primaire (avec `--dhsd` et `--index`) |
| MCHK09 | warning | Parametre de signature jamais utilise dans le corps |
| MCHK10 | warning | Code enregistrement pose different du `CE=` de la table (avec `--dhsd` et `--table`) |
| MCHK11 | warning | Numero d'erreur appele absent du fichier de messages |
| MCHK12 | warning | Fichier de messages : numero dans les donnees, absent de l'index |
| MCHK13 | warning | Bloc pre/post a 5/6 : PreDelete absente |

Avec `--tokens`, des verifications croisees supplementaires sont effectuees (MCHK04, MCHK07).
MCHK08 et MCHK09 portent sur `Seek_*`, `SeekAndLoad_*`, `Load_*` et `Res_*` (fonctions et
procedures) : detail, formes reconnues et mesures sur le standard, et
lecture de la cle primaire dans [reference/mchk-anti-patterns.md](reference/mchk-anti-patterns.md).

### Valider vos propres modeles

Un modele d'objet metier que vous derivez vous-meme (copie retouchee, noms a remplacer) se
recopie dans chaque objet genere depuis lui : un defaut qu'il porte -- par exemple un appel
deforme par un rechercher-remplacer global -- se retrouve partout, et rien ne le voit avant la
compilation. Passez-lui `validate_mchk.py` comme a un objet metier :

```
py generating-objet-metier/scripts/validate_mchk.py --path "{modele}.dhsp"
```

Il accepte un modele dont les noms a remplacer sont eux-memes des noms valides (par exemple
`XXXX` pour l'entite, la table et le champ cle). Un controle automatique lit le code de retour :
`0` si le modele est valide (avertissements compris), `1` des qu'une erreur, et un code non nul
aussi quand la commande est mal formee ou le fichier introuvable : tester « different de 0 ».
Une declaration de fonction cassee dont le nom reste en commentaire est vue (MCHK06). Les 21
fonctions de MCHK06 sont celles d'un objet metier d'entite complet : un modele derive d'un module
commun (`<domaine>tmchk000.dhsp`) ou d'un objet metier plus leger y sera signale.

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `scripts/generate_mchk.py` | Genere le fichier .dhsp, puis le **relit** ; n'ecrase pas un fichier existant (refus, rien ecrit) sauf `--ecraser` ; refuse un libelle qui porte le nom du champ cle ou de `Dos` (deux `case` de meme valeur dans le `SwitchString`, refuses a la compilation -- refus, rien ecrit) ; un champ cle `Dos` est accepte, et `Dos` n'est alors ecrit qu'une fois dans le `SwitchString`, la cle et la chaine de reservation | `--params` (autonome) ou JSON tokens (stdin/fichier) + `--dhsd` ou `--ce` + `--msg-non-trouve` + --output [+ `--fk` et `--search-dir`] | JSON `{path, encoding, line_endings, bytes, tokens_used, code_enregistrement, msg_non_trouve, conforme, ecarts}` + fichier .dhsp. `encoding`, `line_endings` et `bytes` sont **mesures sur le fichier** (`us-ascii` si aucun accent : sous-ensemble valide de l'ISO-8859-1). `conforme: false`, la liste `ecarts` et exit 2 des que la relecture trouve un ecart |
| `scripts/validate_mchk.py` | Valide un .dhsp existant | --path fichier [+ --tokens JSON] [+ --dhsd dictionnaire --table T --index I] [+ --search-dir REP, repetable] [+ --messages XXferr.dhfi] | JSON rapport (errors/warnings, `non_verifie` : ce qui n'a pas pu etre confronte) ; exit 0 si valide (avertissements compris), 1 des qu'une erreur ; 2 sans verdict (erreur d'utilisation, fichier introuvable ou illisible) |
| `scripts/templates/mchk.dhsp.j2` | Template Jinja2 | (utilise par generate_mchk.py) | — |
| `scripts/_naming.py` | Calcul des tokens de nommage (vendored) | (utilise par generate_mchk.py en mode --params) | — |

---

## References

### Interne au skill

- **Structure complete d'un Module Check** : [reference/mchk-structure.md](reference/mchk-structure.md)
- **Regles MCHK01-MCHK13 avec exemples** : [reference/mchk-anti-patterns.md](reference/mchk-anti-patterns.md)
- **Patterns observes dans le corpus (advisory, snapshot de fraicheur inconnue)** : [reference/corpus-patterns.md](reference/corpus-patterns.md) — taux de presence des 23 fonctions mesurees (les 21 de MCHK06, `Init_Module` et `Get_*_Lib`), distribution nb_fn par mchk, confirmation alignement template. **Croiser avec le filesystem X.13 avant decision.**

