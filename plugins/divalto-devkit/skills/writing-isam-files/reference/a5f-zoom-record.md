# Enregistrer un zoom dans A5F.dhfi

## Contenu

- Structure pre-construite
- Champs essentiels
- Plages moulinette 58 (numeros de zoom par domaine)
- Exemple complet
- Debug -- "written=1 mais enregistrement introuvable"
- Apres l'ecriture
- Ajouter au menu du domaine

---


Reference pratique pour ecrire un enregistrement zoom (table M4) dans le fichier
A5F.dhfi (zoom des zooms). La structure et les plages moulinette 58 sont decrites
ci-dessous ; le menu domaine est traite par le skill `creating-diva-entity`, page
`reference/menu-domain.md`.

---

## Structure pre-construite

Le fichier de structure est fourni : `scripts/structures/structure_a5f_m4.json`.
Il contient le mapping des 46 champs de la table M4 (1000 octets).

Validation :

```bash
py writing-isam-files/scripts/validate_structure.py \
    --path "writing-isam-files/scripts/structures/structure_a5f_m4.json"
```

---

## Champs essentiels

Pour un zoom CRUD standard, renseigner au minimum :

| Champ | Valeur | Exemple |
|-------|--------|---------|
| Ce | **toujours "4"** | "4" |
| ZoomNum | Numero unique, cadre droite (respect plages moulinette 58) | " 9490" |
| Lib | Libelle du zoom | "Livre" |
| ZoomEnr | Nom de l'enregistrement (tel que dans le RecordSQL) | "LivreRS" |
| ZoomFic | **toujours "ZOOMSQL"** (generique, pas le nom physique) | "ZOOMSQL" |
| Ap | Code application du domaine | "DAV" |
| Reg | Regroupement dans l'arborescence | "LIVRE" |
| Ordre | Ordre d'affichage, **cadre droite** | "      10" |
| MsqEcran | Masque ecran **compile** (.dhof, pas .dhsf) | "gtezlivre_sql.dhof" |
| ModTrait | Module traitement **compile** (.dhop, pas .dhsp) | "gttzlivre_sql.dhop" |
| ConfM | Confidentialite modification — code de protection | "GzA" |
| ConfC | Confidentialite creation | "GzA" |
| ConfS | Confidentialite suppression | "GzA" |
| SceAction | Action du scenario (1=Standard) | "1" |
| SceMode | Mode initial (2=Liste) | "2" |
| SceSens | Sens lecture (1=Normal) | "1" |
| SceSaisie | Saisie cle depart (2=Oui) | "2" |
| SceCleCrea | Saisie cle en creation (2=Oui) | "2" |
| ChoixIZY | Divalto iZy actif (2=Oui) | "2" |
| ProductCode | Code produit (licencing) | "10999" |

Les champs non renseignes restent paddes avec des espaces (0x20).

**Regles critiques :**
- `ZoomFic` est toujours `ZOOMSQL` (pas le nom physique du fichier .dhfi)
- `MsqEcran` et `ModTrait` referent les fichiers **compiles** (.dhof/.dhop)
- Les champs numeriques dans les cles d'index (ZoomNum, Ordre) doivent etre **cadres a droite**

### Piege `ZoomEnr` : nom du RecordSql public, pas nom de table (2026-04-22)

`ZoomEnr` **doit contenir le nom du RecordSql public** declare dans le module zoom
(`gttz<entite>_sql.dhsp`), et **pas** le nom de la table dans le dictionnaire.

Extraction depuis le module zoom :

```bash
grep "^Public RecordSql" gttz<entite>_sql.dhsp
```

**Exemple** :

```
Public RecordSql 'gtfrsracechien.dhoq' RaceChienGtf
```

-> `ZoomEnr = "RaceChienGtf"`, **PAS** `"gtfrsracechien"` (nom du .dhoq) ni
`"RaceChien"` (nom de table dans le dictionnaire).

**Erreur runtime** si incorrect : `"Le RecordSql public X n'est pas defini dans le
module gttz<entite>_sql.dhop"` -- s'affiche au **premier clic** sur l'entree menu.
Le zoom compile et s'enregistre sans erreur ; `Xzoom7` echoue uniquement a l'execution.

Caracterise empiriquement le 2026-04-20 sur entite RaceChien. Corrige via update
A5F (ZoomEnr: "RaceChien" -> "RaceChienGtf").

---

## Plages moulinette 58 (numeros de zoom par domaine)

| Domaine | Code Ap | Plage principale |
|---------|---------|-----------------|
| Commun | COMMUN | 11000-18999 |
| Comptabilite | DCPT | 19000-19999 |
| Achat-Vente | DAV | 9000-9999 |
| Paie | DPAIE | 25000-29999 |
| Relations Tiers | DRT | 30000-30999 |
| Affaires | DAFF | 31000-31999 |
| Processus | DSP | 32000-32999 |
| Qualite | DQUAL | 40000-40999 |
| Documents | DDOC | 41000-41999 |
| Controle | DCONT | 44000-44999 |
| Gestion Ressources | DGRM | 45000-45999 |
| Reglement | DREG | 49000-49999 |

Certains domaines ont des plages secondaires. Elles ne sont pas couvertes ici : releverez-les sur le fichier A5F du client avant d'allouer un numero.

---

## Exemple complet

### Fichier de donnees (data_zoom_maentite.json)

```json
{
    "Fichier": "<arborescence specifique ({CHEMIN_SPECIFIQUE})>/a5fu.dhfi",
    "Structure": "structure_a5f_m4.json",
    "Donnees": {
        "Ce": "4",
        "ZoomNum": " 9490",
        "Lib": "Livre",
        "ZoomEnr": "LivreRS",
        "ZoomFic": "ZOOMSQL",
        "Ap": "DAV",
        "Reg": "LIVRE",
        "Ordre": "      10",
        "MsqEcran": "gtezlivre_sql.dhof",
        "ModTrait": "gttzlivre_sql.dhop",
        "ConfM": "GzA",
        "ConfC": "GzA",
        "ConfS": "GzA",
        "SceAction": "1",
        "SceMode": "2",
        "SceSens": "1",
        "SceSaisie": "2",
        "SceCleCrea": "2",
        "ChoixIZY": "2",
        "ProductCode": "10999"
    }
}
```

### Commande

```bash
py writing-isam-files/scripts/write_isam.py \
    --params-file "data_zoom_maentite.json" \
    --structure-dir "writing-isam-files/scripts/structures"
```

### Sortie attendue

```json
{"success": true, "total": 1, "written": 1, "skipped": 0, "errors": []}
```

---

## Debug -- "written=1 mais enregistrement introuvable"

Si `write_isam.py` retourne `written=1` mais que l'enregistrement n'est pas visible
dans l'ERP :

1. **Verifier le chemin reellement utilise par le runtime** (piege principal) :
   lire le log `xwin7 -action synchroauto` et reperer la ligne qui charge
   `fhsqldivalto.dhfi`. Le runtime peut pointer vers `/versionx9/` et non
   `/VersionX13/`. Ecrire dans le mauvais fichier laisse la synchro reussir
   silencieusement sans creer la table SQL.
2. **Relire avec `read_isam.py --key A4`** sur le MEME fichier que celui
   utilise en ecriture : si retrouve, le write est correct, le probleme est
   de chemin/environnement, pas de format.
3. **Verifier le padding** : `ZoomNum` doit etre cadre a droite (ex: `" 9491"`
   sur 5 chars), `Ordre` idem (`"      10"` sur 8 chars). L'index ISAM trie
   octet par octet, un cadrage gauche trie mal.

Cas valide (test de reference) : zoom ecrit avec les parametres de la section
"Exemple complet" ci-dessous est retrouvable par
`read_isam.py --key A4 --max N`.

## En environnement specifique : ecrire dans `a5fu.dhfi`, pas `a5f.dhfi`

Tout ce qui precede decrit la **structure** de l'enregistrement zoom. Reste la question
du **fichier cible**, et la reponse n'est pas `a5f.dhfi` :

| Fichier | Role |
|---------|------|
| `a5f.dhfi` (pack standard) | zooms **livres par Divalto**. **Jamais modifie.** |
| **`a5fu.dhfi`** (arborescence specifique) | zooms **specifiques / surcharge**. Meme structure M4. Une entree y est **prioritaire** sur celle du standard. |

Ecrire un zoom custom dans `a5f.dhfi` l'expose a etre **ecrase** a la prochaine montee
de version ou au prochain patch ERP. Cas reel : un zoom custom enregistre dans le
`a5fu.dhfi` du partenaire, dans son arborescence specifique -- **pas** dans le
`a5f.dhfi` du pack standard.

> `write_isam.py` **avertit** si la cible est `a5f.dhfi` : voir le SKILL.md, section
> « Quel fichier viser : overlay `*u` ou fichier propre ? ».

Cote **allocation** du numero, le used-set doit etre l'**union** `a5f` + `a5fu` -- sinon un
numero deja pris dans l'overlay serait propose comme libre. C'est le role de
[allocating-zoom-numbers](../../allocating-zoom-numbers/SKILL.md) (option `--a5fu`).

---

## Apres l'ecriture

1. **Declarer la constante** dans `a5tczoom.dhsp`
2. **Recompiler** (a5tczoom.dhsp modifie)
3. **Ajouter au menu du domaine** -- ecrire un M2 dans le `g3fu.dhfi` du domaine (l'overlay, pas `g3f.dhfi` ; voir ci-dessous), apres avoir alloue un EnrNo libre sur l'**union** g3f + g3fu via [allocating-menu-enrno](../../allocating-menu-enrno/SKILL.md)
4. **Tester dans l'ERP**

---

## Ajouter au menu du domaine

Structure pre-construite : `scripts/structures/structure_xmenuf_m2.json` (table M2, base Xmenuf).

### Fichier de donnees (data_menu_maentite.json)

```json
{
    "Fichier": "<arborescence specifique ({CHEMIN_SPECIFIQUE})>/g3fu.dhfi",
    "Structure": "structure_xmenuf_m2.json",
    "Donnees": {
        "Ce": "2",
        "Reg": "FIC",
        "Ordre": "      14",
        "Lib": "Livre",
        "TypeChain": "3",
        "Enchain": "09490",
        "ChoixActif": "2",
        "ChoixVisible": "2",
        "ChoixIZY": "2",
        "ProductCode": "10999",
        "EnrNo": "100001"
    }
}
```

- **TypeChain = "3"** : chainage vers un zoom (Enchain = numero du zoom)
- **Reg** : code court du groupe parent (ex : `FIC`, pas `FICHIER`). Lire le menu existant pour trouver le bon code.
- **Ordre** : **cadre a droite** avec espaces (l'index ISAM trie octet par octet)
- **Enchain** : prefixe `0` sur 5 chars (ex : `09490`, pas `9490`)
- **ChoixActif / ChoixVisible** : `"2"` = oui (pas `"1"`)
- **EnrNo** : numero unique, a prendre libre avec `allocating-menu-enrno` (plage `custom`, a partir de 100000 : aucun EnrNo du standard X.13 ne l'atteint)

### Commande

```bash
py writing-isam-files/scripts/write_isam.py \
    --params-file "data_menu_maentite.json" \
    --structure-dir "writing-isam-files/scripts/structures"
```

Reference complete des champs (TypeChain, regroupements, index) : skill `creating-diva-entity`, page `reference/isam-fields.md`.
