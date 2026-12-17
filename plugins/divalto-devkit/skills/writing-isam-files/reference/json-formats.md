# Formats JSON -- Structure et Data ISAM

## Contenu

- 1. Fichier de structure
- 2. Fichier de donnees -- Format unitaire
- 3. Fichier de donnees -- Batch meme fichier
- 4. Fichier de donnees -- Batch multi-fichiers
- 5. Regles sur les valeurs
- 6. Resolution du chemin Structure

---


## 1. Fichier de structure

Definit la correspondance entre les champs metier et leur position dans l'enregistrement binaire.

```json
{
    "Dictionnaire": "a5dd.dhsd",
    "Table": "M4",
    "Base": "A5f",
    "TailleEnreg": 1000,
    "Structure": [
        {"Nom": "Ce", "Offset": 0, "Taille": 1, "Description": "Code enregistrement"},
        {"Nom": "ZoomNum", "Offset": 1, "Taille": 5, "Description": "Numero du zoom"}
    ]
}
```

| Cle | Type | Description |
|-----|------|-------------|
| `Dictionnaire` | string | Fichier dictionnaire source (.dhsd). **Utilise par le garde-fou anti-corruption.** |
| `Table` | string | Nom de la table dans le dictionnaire. **Verifie par le garde-fou.** |
| `Base` | string | Nom de la base physique (prefixe du .dhfi). **Verifie par le garde-fou.** |
| `Ce` | int / null | Optionnel. Code enregistrement discriminant de la table (null si table mono-table). Verifie par le garde-fou s'il est present. |
| `TailleEnreg` | int | Taille totale de l'enregistrement en octets. **Verifie par le garde-fou contre la taille reelle de la table.** |
| `Structure` | array | Liste des champs avec Nom, Offset, Taille |

> **Garde-fou taille d'enregistrement** : `Dictionnaire`, `Base`, `Table`, `Ce` et
> `TailleEnreg` ne sont pas que descriptifs -- `write_isam.py` les confronte au `.dhsd`
> reel avant toute ecriture et **refuse** une structure dont la `Table` est absente de la
> base ou dont la `TailleEnreg` ne correspond pas a la taille reelle (un `.dhfi` peut
> contenir plusieurs tables de tailles differentes). Ne pas falsifier ces champs. Detail :
> SKILL.md section "Garde-fou taille d'enregistrement". Override : `--skip-dict-check`.

### Champ dans Structure

| Cle | Type | Description |
|-----|------|-------------|
| `Nom` | string | Nom du champ (unique dans la structure) |
| `Offset` | int >= 0 | Position en octets dans l'enregistrement (0-indexed) |
| `Taille` | int > 0 | Taille du champ en octets |
| `Description` | string | Optionnel. Description lisible |
| `Justify` | `"right"` | Optionnel. Numerique cadre a droite : le script cadre lui-meme la valeur, dans l'enregistrement, la cle et la verification |
| `Type` | `"B"`, `"C"`... | Optionnel. `"B"` : octets bruts, valeur en hexadecimal (cf. champs-binaires.md) |
| `Horodatage` | `true` | Optionnel. Recoit l'heure de l'ecriture s'il n'est pas fourni (`datemc` des multi-choix) |

Au niveau de la structure : `Keys` (index declares, cf. SKILL.md) et `Redater` (nom d'un
index de `Keys` : chaque ecriture redate tous les enregistrements de meme cle -- un
multi-choix entier, cf. multichoix.md) et `Rang` (`{"Valeur": <champ>, "Libelle": <champ>,
"Definition": [<champs>]}` : ces enregistrements forment une liste ordonnee dont on retire un
element par son rang ; une `Valeur` vide vaut le rang ; les champs `Definition` sont propres au
premier enregistrement, qui les garde quand on retire le premier element).

### Contraintes

- `Offset + Taille <= TailleEnreg` pour chaque champ
- Les noms de champs doivent etre uniques ; deux champs peuvent lire la meme zone (le texte
  d'un choix de multi-choix et sa vue de Type 3) : fournies ensemble -- ce que rend
  `read_isam.py` --, elles sont acceptees si elles disent la meme chose (la plus large fait
  foi), refusees sinon
- Les offsets ne sont PAS forcement sequentiels (des zones reservees peuvent exister)

---

## 2. Fichier de donnees -- Format unitaire

Un seul enregistrement a ecrire.

```json
{
    "Fichier": "<arborescence specifique ({CHEMIN_SPECIFIQUE})>/a5fu.dhfi",
    "Structure": "structure_m4.json",
    "Donnees": {
        "Ce": "4",
        "ZoomNum": "22111",
        "Lib": "Race de chien",
        "ZoomEnr": "RaceChien",
        "ZoomFic": "ZOOMSQL"
    }
}
```

| Cle | Type | Description |
|-----|------|-------------|
| `Fichier` | string | Chemin absolu vers le fichier .dhfi cible |
| `Structure` | string | Nom du fichier de structure JSON (resolu relativement) |
| `Donnees` | object | Paires NomChamp: valeur (toutes les valeurs sont des strings) |
| `Rang` | entier | `--op delete` seulement : rang du choix a retirer d'un multi-choix (2 pour le deuxieme), cf. multichoix.md |

Un fichier du standard ne se modifie jamais : un zoom specifique s'ecrit dans le `a5fu.dhfi` de
l'arborescence specifique, pas dans le `a5f.dhfi` du standard ([cible-overlay.md](cible-overlay.md)).
`{CHEMIN_SPECIFIQUE}` : valeur du **contrat de session** de `understanding-integrator-workspace`
(sa page `reference/contrat-session.md`) -- le specifique du workspace, jamais un chemin par defaut.

---

## 3. Fichier de donnees -- Batch meme fichier

Plusieurs enregistrements dans le meme fichier .dhfi.

```json
{
    "Fichier": "C:\\...\\a5fu.dhfi",
    "Structure": "structure_m4.json",
    "Donnees": [
        {"Ce": "4", "ZoomNum": "22109", "Lib": "Consommation"},
        {"Ce": "4", "ZoomNum": "22110", "Lib": "Cave a vin - Bouteilles"}
    ]
}
```

`Donnees` est un tableau d'objets. Chaque objet suit le meme format que le format unitaire.

---

## 4. Fichier de donnees -- Batch multi-fichiers

Tableau top-level, chaque element vise un fichier/structure different.

```json
[
    {"Fichier": "C:\\...\\a5fu.dhfi", "Structure": "structure_m4.json", "Donnees": {"Ce": "4", "ZoomNum": "22111"}},
    {"Fichier": "C:\\...\\fhsql.dhfi", "Structure": "structure_afsql.json", "Donnees": {"Ce": "A", "FichierHarmony": "gtfcons.dhfi"}}
]
```

La declaration d'un fichier Harmony pour SQL (`Ce` = `A`) d'un fichier specifique se trouve dans le
`fhsql.dhfi` du repertoire de la base, pas dans le `fhsqldivalto.dhfi` du repertoire du runtime :
mesure sur trois bases X.13, le `fhsql.dhfi` de chaque base porte toutes les declarations du
`fhsqldivalto.dhfi` (255), d'autres du standard (25), et, sur une base qui a du specifique, les
fichiers specifiques de cette base -- qu'aucun `fhsqldivalto.dhfi` ne porte.

---

## 5. Regles sur les valeurs

- Toutes les valeurs sont des **strings** (meme les numeriques : `"22111"`, `"223"`)
- Encoding : **Windows-1252** (codepage 1252 / ANSI)
- Les valeurs plus courtes que `Taille` sont **paddees a droite avec des espaces** (0x20)
- Les valeurs plus longues que `Taille` sont **tronquees** silencieusement
- **Cadrage droite** : les champs numeriques (ex: Ordre, ZoomNum) sont stockes **cadres a
  droite**. Declares `"Justify": "right"`, le script les cadre lui-meme ; sinon, passer la
  valeur pre-cadree : `"Ordre": "      14"`. L'index ISAM trie octet par octet
  (espace 0x20 < chiffre 0x30+), un cadrage a gauche trie mal.
- Les champs de la structure absents de `Donnees` restent remplis d'espaces a l'**insertion**
  (sauf un champ `Horodatage`) ; en **update**, ils gardent leurs octets
- Les champs de `Donnees` absents de la structure generent un warning (ignores)

---

## 6. Resolution du chemin Structure

Le champ `Structure` est un nom de fichier (ex: `"structure_m4.json"`), resolu dans cet ordre :

1. Si `--structure-dir` est fourni : relatif a ce repertoire
2. Sinon : relatif au repertoire du fichier `--params-file`
