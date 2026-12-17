# Plages EnrNo des menus -- reference allocating-menu-enrno

> Reference locale du skill `allocating-menu-enrno`. Mesure des EnrNo de la table M2 dans les menus livres, et ce que le script fait de chaque plage.

## Contenu

- Contexte
- EnrNo mesures dans les menus livres
- Plages du script
- Workflow d'allocation
- Cas particuliers

---

## Contexte

La table M2 de la base Xmenuf stocke les choix du menu domaine. Chaque enreg M2 porte un champ `EnrNo` (9 octets a l'offset 797) qui doit etre **unique** pour alimenter l'index C `(Ce, EnrNo)`.

Source canonique de la structure M2 : `reading-isam-files/scripts/structures/structure_xmenuf_m2.json`.

---

## EnrNo mesures dans les menus livres

Pack X.13 (`v2026_erpX13_p223a`), lu sur des copies avec la structure M2 et le filtre `Ce=2`. Sont retenus les 13 fichiers dont les choix se decodent en menu (premier choix « Fichiers », EnrNo numerique) :

| Menu | Choix M2 | Plus petit EnrNo | Plus grand EnrNo | EnrNo >= 100000 | Doublons |
|------|----------|------------------|------------------|-----------------|----------|
| `g3f.dhfi` | 1 365 | 1 | 1 562 | 0 | 0 |
| `r3f.dhfi` | 386 | 1 | 463 | 0 | 0 |
| `c3f.dhfi` | 242 | 1 | 292 | 0 | 0 |
| `p3f.dhfi` | 219 | 1 | 268 | 0 | 0 |
| `tpvf.dhfi` | 216 | 1 | 274 | 0 | 0 |
| `a5mf.dhfi` | 198 | 1 | 208 | 0 | 0 |
| `gaf.dhfi` | 159 | 1 | 182 | 0 | 0 |
| `gmf.dhfi` | 128 | 1 | 191 | 0 | 0 |
| `grf.dhfi` | 118 | 1 | 146 | 0 | 0 |
| `cof.dhfi` | 105 | 1 | 120 | 0 | 0 |
| `quf.dhfi` | 81 | 1 | 98 | 0 | 0 |
| `dof.dhfi` | 51 | 1 | 86 | 0 | 0 |
| `spf.dhfi` | 44 | 1 | 306 | 0 | 0 |
| **Total** | **3 312** | | **1 562** | **0** | **0** |

Chaque numerotation part de 1 et laisse des trous : `g3f` porte 1 365 numeros sur 1 a 1562, et ses premiers numeros libres sont 68, 69 et 99.

---

## Plages du script

| Plage | Bornes | Premier libre rendu |
|-------|--------|---------------------|
| `custom` | 100000 -- 999999 | 100000 sur chacun des 13 menus livres : aucun EnrNo du standard n'y figure. Le choix du skill pour une creation (zoom metier, nouveau choix de menu). |
| `standard` | 1 -- 99999 | Un trou de la numerotation du standard (68 sur `g3f`). Le skill ne la propose pas pour une creation : un numero pris la se mele a la numerotation du standard. |

---

## Workflow d'allocation

Le script `find_free_enrno.py` applique :

1. Lance sa copie locale `scripts/_read_isam.py` avec `--filter "Ce=2"` (eviter la pollution M0), sur `g3f.dhfi` puis sur `g3fu.dhfi` s'il est fourni
2. Garde les EnrNo numeriques de la plage demandee, et en fait l'**union** sur les deux fichiers
3. Calcule `max_used_in_range` (information, pas le point de depart)
4. Rend les `--count` premiers numeros libres en partant de la borne basse de la plage : un trou est donc rendu avant le numero qui suit le plus grand

Sur une copie du `g3f.dhfi` du pack X.13, `--range custom` rend `100000` (`max_used_in_range = null`).

---

## Cas particuliers

### Plage saturee

Si aucun numero n'est libre dans la plage, le script rend `free: []` et l'exit code 1.

### EnrNo vide ou non numerique

Un M2 dont l'EnrNo est vide ou non numerique est ignore (`val.isdigit()`) et ne compte pas dans le calcul. Mesure : aucun dans les 13 menus livres du pack X.13.
