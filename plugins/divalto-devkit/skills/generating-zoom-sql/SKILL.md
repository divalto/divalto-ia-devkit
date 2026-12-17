---
name: generating-zoom-sql
description: >
  Genere un fichier Zoom SQL (.dhsp) complet avec les 27 procedures
  du cycle de vie ecran CRUD (creation, modification, suppression, consultation).
  Inclut les appels framework (Select, PreInsert, PostInsert, etc.), la construction
  de conditions de selection, la gestion des reservations, et les hooks de personnalisation.
  Ecrit en ISO-8859-1+CRLF. A utiliser pour creer l'interface utilisateur d'une entite
  metier (troisieme fichier du pattern 3 fichiers).
---

# Generating Zoom SQL


> **Ce skill couvre les Zoom SQL, pas les ecrans A5PMTAB.** Pour un ecran specifique a tableaux (`AP_Interroger_Tableaux` / `AP_Saisir_Tableaux`, callbacks
> `DefProcInterro_*`), voir [`coding-a5pmtab-screens`](../coding-a5pmtab-screens/SKILL.md).

## Contenu

- Utilisation rapide
- Workflow complet
- Validation
- Scripts disponibles
- References

---

## Utilisation rapide

```
py generating-zoom-sql/scripts/generate_zoom.py \
    --params --domaine Retail --entite FamRglt --table RtlFamRglt \
    --champ-cle RgltFam --description "Famille de reglement" \
    --output "output/rttzfamrglt_sql.dhsp"
```

---

## Workflow complet

### 1. Generer le fichier .dhsp

Mode autonome (calcul des tokens integre) :

```
py generating-zoom-sql/scripts/generate_zoom.py \
    --params --domaine {DOMAINE} --entite {ENTITE} --table {TABLE_SQL} \
    --champ-cle {CHAMP_CLE} --description "{DESCRIPTION}" \
    --output "{fichier_zoom}"
```

Mode tokens JSON (si les tokens sont deja calcules) :

```
py generating-zoom-sql/scripts/generate_zoom.py \
    --file tokens.json --output "{fichier_zoom}"
```

### 2. Valider le fichier genere

```
py generating-zoom-sql/scripts/validate_zoom.py \
    --path "{fichier_zoom}" --tokens tokens.json
```

### 3. Corriger si erreurs

- **ZSQL01 (ZoomDebut ou ZoomApresCle manquante)** : le template les inclut — si absentes, le template est corrompu
- **ZSQL03 (prefixe domaine)** : verifier que le bon domaine est passe en parametre
- **ZSQL07 (majuser=true)** : le template l'inclut dans ZoomAvantRewrite
- **ZSQL09 (encodage)** : utiliser le skill `writing-diva-files` pour convertir le fichier

### 4. Verifier l'encodage

Le generateur **relit** le fichier qu'il vient d'ecrire, avec les controles du verificateur
de `writing-diva-files` (encodage, mojibake, BOM, CRLF, CRLF final, ligne physique de plus
de 251 caracteres), et compare le fichier relu a ce qu'il voulait ecrire. Un ecart donne
`conforme: false` et exit 2 : ne pas enchainer sur la compilation.

> **La description est recopiee telle quelle dans 2 lignes du template.** Mesure sur
> l'entite d'exemple (`FamRglt`) : jusqu'a **220 caracteres**, aucune ligne ne depasse 251 ;
> au-dela, XWin refuse d'**ouvrir** le fichier (le compilateur, lui, l'accepte). La borne
> exacte depend aussi des noms recopies sur les memes lignes. En cas d'ecart « ligne >
> 251 » : raccourcir la description et regenerer.

Pour un fichier modifie ensuite a la main, `writing-diva-files/scripts/verify_encoding.py`
reste le verificateur.

---

## Validation

Le script `validate_zoom.py` verifie 11 categories de regles :

| Regle | Severite | Quoi |
|-------|----------|------|
| ZSQL01 | error | Procedures obligatoires de la documentation Divalto presentes : ZoomDebut, ZoomApresCle (pas sur une surcharge) |
| ZSQL02 | warning | Avec `--tokens` : `preturn` apres `Zoom.OK = 'I'/'S'/'C'` (convention du generateur) |
| ZSQL03 | error | Pas de melange de prefixes domaine |
| ZSQL04 | error | Module `xxpmficsql.dhop` declare pour chaque prefixe de framework appele (fichiers inclus lus) |
| ZSQL05 | warning | Avec `--tokens` et `has_libelle` vrai : test du prefixe `-` de Scevaleur (convention du generateur) |
| ZSQL06 | warning | OverWrittenBy present et coherent (pas sur une surcharge) |
| ZSQL07 | error | `majuser=true` dans PreUpdate |
| ZSQL08 | warning | Avec `--tokens` : Zoom.Valretour initialise dans ZoomValidation (convention du generateur) |
| ZSQL09 | error | Encodage ISO-8859-1 + CRLF |
| ZSQL10 | warning | 4e lettre du nom = `z` (convention zoom) |
| ZSQL11 | warning | Nommage coherent avec tokens |

Avec `--tokens`, des verifications croisees supplementaires sont effectuees (ZSQL02, ZSQL03, ZSQL05, ZSQL06, ZSQL08, ZSQL11).

**ZSQL01 n'exige que ce que la documentation Divalto rend obligatoire.** Page « Module Diva du
Zoom » : ZoomDebut, ZoomApresCle, et ZoomApresCleCreation si la creation est autorisee ; toutes
les autres procedures sont facultatives. Les 27 du gabarit ne sont donc pas exigees. Le zoom seul
ne dit pas si la creation est autorisee : une ZoomApresCleCreation absente est rendue dans
`non_verifie`, sans effet sur `valid`.

**ZSQL02, ZSQL05 et ZSQL08 ne jugent que le zoom genere.** Ce sont des conventions du gabarit,
pas des regles de la documentation Divalto, et le standard X.13 ne les suit pas toujours : le
`preturn` apres `Zoom.OK` (ZSQL02), le prefixe `-` de recherche par libelle (ZSQL05, 187 des
1 212 `*_sql.dhsp` du standard le testent), `Zoom.Valretour` dans ZoomValidation (ZSQL08 ; la documentation la dit
facultative, et une valeur peut aussi revenir par `Pong`). Elles ne s'appliquent qu'avec
`--tokens` -- ZSQL05 en plus avec `has_libelle` vrai, le seul cas ou le gabarit emet la branche
`-`. Sans `--tokens`, un zoom n'est jamais juge sur ces points.

**Une surcharge n'est pas un zoom complet.** Un fichier qui porte la directive `OverWrite <module>`
(hors commentaire) est une surcharge : les procedures qu'il ne redefinit pas restent celles du
module qu'il surcharge. Le validateur n'y cherche alors ni les procedures obligatoires (ZSQL01),
ni `OverWrittenBy` (ZSQL06), ni les conventions du gabarit (ZSQL02, ZSQL05, ZSQL08). Les autres
regles jugent le code de la surcharge elle-meme -- ZSQL04 lit ses propres `Module` et `Include`,
pas ceux du module qu'elle surcharge. Le rapport nomme ce module (cle `surcharge`). Detail :
[reference/zoom-anti-patterns.md](reference/zoom-anti-patterns.md), section « Surcharge ».

---

## Scripts disponibles

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `scripts/generate_zoom.py` | Genere le fichier .dhsp, puis le **relit** ; n'ecrase pas un fichier existant (refus, rien ecrit) sauf `--ecraser` | `--params` (autonome) ou JSON tokens (stdin/fichier) + --output | JSON `{path, encoding, line_endings, bytes, tokens_used, conforme, ecarts}` + fichier .dhsp. `encoding`, `line_endings` et `bytes` sont **mesures sur le fichier** (`us-ascii` si aucun accent : sous-ensemble valide de l'ISO-8859-1). `conforme: false`, la liste `ecarts` et exit 2 des que la relecture trouve un ecart |
| `scripts/validate_zoom.py` | Valide un .dhsp existant : zoom complet ou surcharge (`OverWrite`, cf. Validation) | --path fichier [+ --tokens JSON] [+ --search-dir REP, repetable : ou chercher les fichiers inclus] | JSON rapport (errors/warnings ; `surcharge` : le module que le fichier surcharge, ou null ; `non_verifie` : ce qu'un fichier inclus introuvable, ou une ZoomApresCleCreation absente, empeche de trancher) ; exit 0 si valide (avertissements compris), 1 des qu'une erreur ; 2 sans verdict (erreur d'utilisation, fichier introuvable ou illisible) |
| `scripts/templates/zoom_sql.dhsp.j2` | Template Jinja2 | (utilise par generate_zoom.py) | — |
| `scripts/_naming.py` | Calcul des tokens de nommage (vendored) | (utilise par generate_zoom.py en mode --params) | — |

---

## References

- **Les 27 procedures du gabarit avec patterns** : Voir [reference/zoom-procedures.md](reference/zoom-procedures.md)
- **Regles ZSQL01-ZSQL11 avec exemples** : Voir [reference/zoom-anti-patterns.md](reference/zoom-anti-patterns.md)
- **Patterns observes dans le corpus (advisory, snapshot de fraicheur inconnue)** : Voir [reference/corpus-patterns.md](reference/corpus-patterns.md) — taux de presence des 27 procedures, extensions recurrentes, ecart sur le nom `Construire_Condition_Selection`. **Croiser avec le filesystem X.13 avant decision.**
- **Coherence avec le masque .dhsf (normes graphiques)** : Voir [reference/normes-graphiques.md](reference/normes-graphiques.md) -- ce skill genere le `.dhsp` du zoom ; le `.dhsf` associe (produit par `manipulating-dhsf-screens`) doit exposer les champs audit du dictionnaire dans l'onglet Identifiants selon l'ordre canonique. Les 2 fichiers doivent etre coherents (regle E16-E17 verifiee par `linting-diva-code`).
