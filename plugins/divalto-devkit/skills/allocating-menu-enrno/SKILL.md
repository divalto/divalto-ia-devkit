---
name: allocating-menu-enrno
description: >
  Trouve un EnrNo libre pour un choix de menu d'un domaine ERP, dans l'union du
  fichier menu livre `g3f.dhfi` et de son overlay specifique `g3fu.dhfi`, selon la
  plage demandee : `custom` (100000 a 999999, le choix pour une creation -- aucun
  EnrNo du standard X.13 n'y figure) ou `standard` (1 a 99999). Scan des
  enregistrements M2 (Ce=2) avec filtre obligatoire (piege multi-structure M0/M2),
  puis premier numero libre de la plage. Previent les collisions d'EnrNo lors de
  l'ecriture d'un nouveau choix de menu.
  A utiliser avant d'ecrire un choix de menu M2 dans `g3fu.dhfi` pour une entite
  metier custom.
---

# Allocating Menu EnrNo

## Contenu

- Probleme resolu
- Usage rapide
- **Overlay g3fu -- le used-set est une UNION**
- Plages
- Format de sortie JSON
- Piege "multi-structure G3F"
- Scripts disponibles
- References

---

## Probleme resolu

Le fichier menu `g3f.dhfi` (base Xmenuf) stocke les choix de menu en table M2 (Ce=2) avec un champ `EnrNo` qui doit etre **unique**. Lors de l'ecriture d'un nouveau choix (ajout d'une entree menu pour un zoom custom), il faut trouver un EnrNo libre pour eviter la collision et preserver la coherence de l'index C (Ce, EnrNo).

Mesure sur les **13 menus livres** du pack X.13 (`g3f`, `c3f`, `p3f`, `r3f`, `a5mf`, `gaf`, `gmf`, `grf`, `quf`, `spf`, `tpvf`, `dof`, `cof`), 3 312 choix M2 :

- aucun EnrNo n'atteint **100000** ; le plus grand est **1562** (`g3f.dhfi`, 1 365 choix) ;
- la numerotation part de 1 et laisse des trous (1 365 numeros pris sur 1 a 1562 dans `g3f`) ;
- aucun doublon d'EnrNo dans un meme menu.

Detail par menu : [reference/plages-enrno.md](reference/plages-enrno.md).

---

## Usage rapide

### Plage custom (le choix pour une creation)

```bash
py allocating-menu-enrno/scripts/find_free_enrno.py \
    --file "<g3f.dhfi du standard>" \
    --range custom
```

> `{CHEMIN_ERP_STANDARD}` / `{CHEMIN_SPECIFIQUE}` : valeurs du **contrat de session** de `understanding-integrator-workspace` (sa page `reference/contrat-session.md`) -- le standard et le specifique du workspace, jamais un chemin par defaut. Ce sont des **lignes de l'implicite**, a plat : un fichier precis du standard est la premiere copie trouvee dans leur ordre (`find_canonical_file.py`, regle R-13 de `understanding-integrator-workspace`), jamais un sous-chemin ajoute a `{CHEMIN_ERP_STANDARD}`.

Retourne le premier EnrNo libre dans `[100000, 999999]`.

### Plusieurs numeros d'un coup

```bash
py allocating-menu-enrno/scripts/find_free_enrno.py \
    --file "<g3f.dhfi>" \
    --range custom --count 5
```

### Plage standard

```bash
py allocating-menu-enrno/scripts/find_free_enrno.py \
    --file "<g3f.dhfi>" \
    --range standard
```

Le premier libre y est un **trou** de la numerotation du standard : `68` sur le `g3f.dhfi` du pack X.13 (puis `69`, `99`), pas le numero qui suit le plus grand.

---

## Overlay `g3fu` -- le used-set est une UNION

`g3f.dhfi` est le fichier menu **livre par Divalto**. Les choix de menu **specifiques** du
partenaire vivent dans **`g3fu.dhfi`**, son overlay, dans l'arborescence specifique -- meme
structure M2, meme cle. Une entree de l'overlay est **prioritaire** sur celle du standard,
et `g3f` n'est **jamais** modifie. Meme mecanisme que `a5f`/`a5fu` pour les zooms.

**Consequence sur l'allocation** : le used-set doit etre l'**UNION** des deux fichiers.

```
py allocating-menu-enrno/scripts/find_free_enrno.py \
    --file "<g3f.dhfi du standard>" \
    --g3fu "<arborescence specifique>/g3fu.dhfi" \
    --range custom
```

> **Ne pas fournir `--g3fu` rend le resultat incomplet.** Le script ne scannait que `g3f`
> et pouvait donc proposer comme libre un EnrNo **deja pris dans l'overlay du partenaire**
> -- exactement la collision qu'il existe pour prevenir. Il **signale desormais**
> l'absence de l'overlay dans `avertissements[]`, et un overlay **illisible** n'est jamais
> traite comme un overlay vide.

> **Doublons `g3f` / `g3fu` = normaux.** Surcharger une entree de menu standard cree une
> entree de meme EnrNo dans l'overlay : c'est la signature d'une surcharge, pas une
> anomalie. Le used-set etant une union d'ensembles, le doublon se fond en une seule
> valeur et n'est pas signale comme collision.

**Ou ecrire ensuite** : dans `g3fu.dhfi`, jamais dans `g3f.dhfi`. Une ecriture dans le
standard s'expose a etre **ecrasee** a la prochaine montee de version ou au prochain patch
ERP. `writing-isam-files` emet un avertissement explicite si la cible est `g3f.dhfi`.

---

## Plages

| Plage | Bornes | Ce que rend le script |
|-------|--------|-----------------------|
| `custom` | 100000 -- 999999 | Le premier numero libre a partir de 100000. Aucun EnrNo du standard X.13 n'y figure (le plus grand : 1562) : c'est le choix pour une creation (zoom metier, nouveau choix de menu). |
| `standard` | 1 -- 99999 | Le premier numero libre a partir de 1, donc un trou de la numerotation du standard. Le skill ne la propose pas pour une creation : un numero pris la se mele a la numerotation du standard. |

Detail de la mesure : [reference/plages-enrno.md](reference/plages-enrno.md).

---

## Format de sortie JSON

Sortie reelle sur une copie du `g3f.dhfi` du pack X.13, sans `--g3fu` :

```json
{
  "file": "<copie>/g3f.dhfi",
  "range": "custom",
  "range_bounds": [100000, 999999],
  "free": [100000],
  "sources": {
    "g3f": {
      "fichier": "<copie>/g3f.dhfi",
      "m2_records": 1365,
      "enrno_parsed": 1365,
      "used_in_range": 0,
      "max_used_in_range": null
    },
    "g3fu": null
  },
  "union_used_in_range": 0,
  "max_used_in_range": null,
  "avertissements": ["overlay g3fu NON fourni : le used-set ne couvre que le standard. ..."],
  "note": "Mesure sur les 13 menus livres du pack X.13 : aucun EnrNo du standard n'atteint 100000 (le plus grand : 1562, g3f.dhfi). ..."
}
```

Champs :
- `free` : liste des EnrNo libres (ordre croissant, `--count N`)
- `sources.g3f` / `sources.g3fu` : par fichier, `m2_records` (choix M2 lus apres filtre Ce=2), `used_in_range` (EnrNo dans la plage), `max_used_in_range` (null si plage vide) ; `null` si l'overlay n'est pas fourni, `{"erreur": ...}` s'il est illisible
- `union_used_in_range` / `max_used_in_range` : sur l'union des deux fichiers
- `avertissements` : overlay absent ou illisible

**Exit codes** :
- `0` : au moins un EnrNo libre trouve
- `1` : aucun libre (plage saturee) OU aucun M2 lu (fichier vide / erreur silencieuse)
- `2` : erreur (fichier introuvable, read_isam.py inaccessible, JSON invalide)

---

## Piege "multi-structure G3F"

`g3f.dhfi` contient 2 tables distinctes :
- **M0** (`Ce=0`, 508 octets) : parametres generaux du domaine (1 enreg par fichier, header)
- **M2** (`Ce=2`, 1000 octets) : choix du menu (les "vraies" entrees)

Un scan M2 **sans filtre `Ce=2`** lit aussi l'enreg M0 avec les offsets M2 -> valeurs aberrantes qui polluent les stats. Ce skill applique **systematiquement** `--filter "Ce=2"` a sa copie locale de `read_isam.py`.

Structure M0 disponible dans `reading-isam-files/scripts/structures/structure_xmenuf_m0.json` pour decoder proprement ce header si besoin.

---

## Scripts disponibles

| Script | Role | Entree | Sortie JSON |
|--------|------|--------|-------------|
| `scripts/find_free_enrno.py` | Scan M2 + calcul EnrNo libre sur l'**union** g3f + g3fu | `--file <g3f.dhfi>` [+ `--g3fu <g3fu.dhfi>`] + `--range {standard, custom}` + [`--count N`] + [`--read-isam-script PATH`] | `{free[], sources, range_bounds, avertissements[]}` |

Le skill est autonome : `scripts/structure_xmenuf_m2.json` et `scripts/_read_isam.py` sont des copies identiques de celles de `reading-isam-files`, et `find_free_enrno.py` lance sa copie locale. `--read-isam-script` ne sert qu'a en designer une autre.

---

## Quand utiliser ce skill

- Avant toute **ecriture M2** (nouveau choix menu) dans `g3fu.dhfi` -- typiquement dans `creating-diva-entity` CP10 (Menu domaine)
- Par un outil `modifying-diva-entity` qui ajoute des choix menu a une entite existante

---

## References

- [reference/plages-enrno.md](reference/plages-enrno.md) : mesure des EnrNo par menu, plages, workflow d'allocation
- `reading-isam-files/scripts/structures/structure_xmenuf_m2.json` : structure canonique M2 (source de la copie locale)
