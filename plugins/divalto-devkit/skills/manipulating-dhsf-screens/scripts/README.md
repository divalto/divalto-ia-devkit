# scripts/ -- manipulating-dhsf-screens

## Contenu

| Script | Role | Entree | Sortie |
|--------|------|--------|--------|
| `dhsf_parser.py` | Parse un .dhsf en arbre structurel | `--path` | JSON stdout |
| `dhsf_template.py` | Genere un .dhsf depuis un template | `--template` + `--params` + `--output` | Fichier .dhsf |
| `dhsf_modify.py` | Modifications incrementales | `--path` + `--action` + `--params` | Fichier modifie + JSON stdout |
| `check_compagnons_surcharge.py` | Controle que chaque compagnon `_base` est le standard de sa surcharge, et de quel standard il est la copie | `--sources` (repetable), `--standard-source`, `--standard-cible`, `--projet`, `--addon` (repetables) | JSON stdout + resume stderr |
| `audit_champs_obligatoires.py` | Audit a la demande : un champ obligatoire dans l'objet metier, saisissable a l'ecran sans halo (`obligatoire=oui`) | `--sources` (repetable), `--format` (`json` / `texte`) | JSON stdout (ou texte) |
| `audit_filtres_sans_colonne.py` | Audit a la demande : un critere de selection d'un zoom sans colonne dans la liste | `--sources` (repetable), `--format` (`json` / `texte`) | JSON stdout (ou texte) |
| `dhsf_add_fk.py` | Ajoute a un masque les bindings FK par zoom standard (`table_associee`, `f8=`, `diva_apres`, bouton zoom, procedure de rappel dans `[diva]`) | `--path` + `--rsql` + `--src-table` + `--fk CHAMP:TARGET[:ZOOM]` (repetable) | Fichier modifie + JSON stdout |
| `find_free_arret.py` | Premier numero d'arret libre d'une plage pour un masque et ses sources | `--masque` / `--source` (repetables), `--plage`, `--count` | JSON stdout |
| `is_dhsf_filename.py` | Verifie qu'un nom de fichier suit la convention d'un masque (`e` en 3e position) | `--filename` | JSON stdout |
| `surcharge_mask.py` | Scaffolde une surcharge `<base>u.dhsf` et son compagnon `<base>_base.dhsf` depuis le masque standard | `--standard` + `--output-dir` (+ `--niveau`, `--force`) | Fichiers .dhsf + JSON stdout |

## Dependances

- `dhsf_modify.py` importe `dhsf_parser.py` (meme repertoire)
- `check_compagnons_surcharge.py` importe `dhsf_parser.py` (meme repertoire)
- `audit_filtres_sans_colonne.py` importe `dhsf_parser.py` (meme repertoire)
- `dhsf_add_fk.py` et `surcharge_mask.py` importent `dhsf_modify.py` (meme repertoire)
- `audit_champs_obligatoires.py`, `find_free_arret.py` et `is_dhsf_filename.py` : aucune dependance
- Templates : `../templates/` (zoom, crud, simple), choisis par `--template` de `dhsf_template.py`

## Usage

Toujours passer par le skill via l'outil `Skill("manipulating-dhsf-screens")`.
