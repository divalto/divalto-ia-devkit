# Taxonomie de suffixes typés sur les noms de champ DIVA

## Contenu

- Principe
- Matrice canonique
- Prefixes particuliers
- Noms canoniques (override direct)
- Integration avec les skills
- Sources

---


> Reference pour le script `scripts/suggest_nature.py` et pour l'orchestrateur
> `creating-diva-entity`. Sources : corpus X.13 (24 196 champs, 21 dicos), mesure
> 2026-04-17.

---

## Principe

**Le suffixe PascalCase du nom de champ annonce la Nature DIVA.** Un champ
`CdeDt` est presume etre une date D8 avec confiance 93 %. Un `AnnulFl` est un
flag booleen `1,0` a 95 %.

Cette regle est **empirique** (mesuree) et non absolue (pas 100 %). L'orchestrateur
doit donc :
1. **Proposer** la Nature deduite avec son taux de confiance.
2. **Demander confirmation** au collaborateur quand la confiance < 85 % ou
   quand le suffixe n'est pas discriminant (`Cod`, `No`, `Lib`, `Ref`, `Msk`).
3. **Toujours accepter** une Nature libre si le collaborateur la fournit.

## Matrice canonique

### Correlation forte (>= 85 %) -- proposer sans demander

| Suffixe | Nature | Taux | Exemple | Type |
|---|---|---:|---|---|
| `Dh` | `DH` | 98 % | `UserCrDh`, `CdeDh` | Timestamp 14 oct |
| `Flg` | `1,0` | 99 % | `ChangeTrackingFlg` | Flag booleen |
| `Fl` | `1,0` | 95 % | `AnnulFl`, `ActFl` | Flag booleen |
| `Dt` | `D8` | 93 % | `CdeDt`, `FinDt` | Date AAAAMMJJ |
| `He` | `H6` | 97 % | `CdeHe`, `LivHe` | Heure HHMMSS |
| `Typ` | `1,0` ou `2,0` | 85 % | `PieceTyp` | Type court |

### Correlation moderee (50-85 %) -- proposer + demander confirmation

| Suffixe | Nature | Taux | Exemple |
|---|---|---:|---|
| `Qte` | `12,D2` | 72 % | `QteCde`, `LotQte` |
| `Mt` | `16,D0` (decimales variables) | 65 % | `MtHT`, `AmoMt` |
| `Nb` | `NUM_INT(2-8)` | 50 % | `NbLig`, `NbArt` |

### Correlation faible (< 50 %) -- DEMANDER la taille

| Suffixe | Natures courantes | Exemple |
|---|---|---|
| `Cod` | BYTES(1 / 4 / 5 / 8 / 20) | `TiCod`, `DepoCod` |
| `No` | NUM_INT(2-14) ou BYTES(10-20) | `PiNo`, `EnrNo` |
| `Ref` | BYTES(25 / 33 / 49) | `ArtRef`, `FullRef` |
| `Lib` | BYTES(20 / 40 / 80 / 155) | `Lib`, `Lib80` |
| `Msk` | BYTES(8 / 20 / 25) | `TiersMsk` |
| `Cpt` | BYTES(20) | `CptFou` |
| `Dev` | BYTES(4) ou NUM_INT(16) | `ColDev`, `MtDev` |

### Tableau repete (piege)

| Suffixe | Nature | Explication |
|---|---|---|
| `Tb` | `X*N` ou `X,Y*N` | **PAS** cle vers table externe. Tableau repete : `AdresseTb=16*10` = 10 adresses de 16 car. Pour referencer une table, utiliser `Cod`. |

> **Cote CODE, un champ repete s'accede avec un indice ENTRE PARENTHESES** -- `MonChamp(4)`,
> jamais des crochets, jamais sans indice (sinon `Tableau sans parenthese` a la compilation).
> Et attention : **le meme nom de champ peut etre un tableau dans un enregistrement et un
> scalaire dans un autre** -- verifier l'enregistrement qu'on utilise, pas un autre programme.
> Detail et mesure : skill `coding-diva-advanced`, `reference/syntaxe-de-base.md`.

## Prefixes particuliers

| Prefixe | Nature | Exemple | Regle |
|---|---|---|---|
| `U<Table>` (seul) | BYTES(100-500) | `UGtfArt` | Reserve distributeur. Un seul par table metier. |
| `User` | BYTES(20) ou DH ou D8 | `UserCr`, `UserCrDh`, `UserCrDt` | Audit 4 formes : `UserCr`/`UserMo` = BYTES(20), `*Dh` = DH, `*Dt` = D8, `*Ori` = NUM_INT(2). |
| `Ce` | BYTES(1) | `Ce1`..`CeA` | Composante code enregistrement. |
| `Full` | BYTES(20 ou 33) | `FullRef`, `FullPino` | Version complete d'un code court. Le plus souvent un **groupe** sans colonne SQL -- ses sous-champs en ont (216 des 217 `Full...` des tables du standard X.13 presentes dans une base X.13) : le 4e drapeau de `Flags=` tranche, pas le prefixe ([dhsd-5-zones.md](dhsd-5-zones.md)). |
| `Pref` | BYTES(10) | `PrefPiNo` | Prefixe metier 10 octets. |
| `Sref` | BYTES(8 ou 16) | `Sref1`, `Sref2` | Sous-reference. |

## Noms canoniques (override direct)

Ces noms ont une Nature deterministe et ne doivent JAMAIS etre redeclares
(ils existent deja comme [CHAMP] global dans les dictionnaires standard) :

| Nom | Nature | Role |
|---|---|---|
| `Dos` | BYTES(8) | Dossier multi-tenant |
| `Ce1`..`Ce9`, `CeA`, `Ce` | BYTES(1) / BYTES(10) | Code enregistrement |
| `UserCr`, `UserMo` | BYTES(20) | Audit utilisateur |
| `UserCrDh`, `UserMoDh` | DH | Timestamps audit |
| `Filler` | (special) | Mot-cle special, pas de declaration |

## Integration avec les skills

- **`managing-diva-dictionaries`** -> `scripts/suggest_nature.py` consomme
  cette table.
- **`creating-diva-entity`** -> etape "definition des champs metier" demande
  a l'orchestrateur LLM d'utiliser `suggest_nature.py` pour chaque champ
  propose par le collaborateur, avec ce workflow :
  1. Collaborateur fournit un nom + une description semantique ("date de
     livraison prevue").
  2. LLM propose un nom PascalCase respectant la taxonomie
     (`PrevLivDt`).
  3. LLM appelle `suggest_nature.py --name PrevLivDt` -> `D8` avec confiance 93 %.
  4. Si confiance >= 85 % -> propose directement la Nature.
  5. Si confiance < 85 % OU suffixe non reconnu -> demande confirmation
     avec les Natures alternatives.

## Taxonomie FK (complement 2026-04-20)

Au-dela de la Nature, le suffixe peut aussi annoncer la **cible de foreign key**
(le champ est une cle etrangere vers une entite cible via un zoom standard).
Cette couche est complementaire a la Nature : un champ `RacPays` a une Nature
(heritage de la table T013 Pays, typiquement BYTES(3)) ET une cible FK (T013).

Exemples de suffixes FK fiables (fiabilite >= 90 % sur 2408 Check_*_Field_*) :

| Suffixe | Cible FK | Zoom | Module | Fiabilite |
|---------|----------|-----:|--------|----------:|
| `Pay`/`Pays` | T013 | 9053 | `Gttmchkt013.dhop` | 100 % |
| `Dev`/`Devise` | T007 | 9047 | `Gttmchkt007.dhop` | 93 % |
| `Depo` | T017 | 9057 | `Gttmchkt017.dhop` | 97 % |
| `Cpt` | C3 | -- | `cctmchkc3.dhop` | 97 % |
| `Axe` | C5 | -- | `cctmchkc5.dhop` | 100 % |

Table complete : catalogue des zooms standards (source : `a5tczoom.dhsp` constantes + empirique sur le standard ERP). Consulter le skill [`allocating-zoom-numbers`](../../allocating-zoom-numbers/SKILL.md) pour la correspondance suffixe -> zoom standard.

La table qui fait reference est `SUFFIX_FK_TARGET` de `scripts/suggest_nature.py` ; celle-ci en est
un extrait. Le zoom est vide (`--`) quand le standard en a plusieurs pour la cible -- plan comptable
(familles `C_ZOOM_Compte_*` et `C_ZOOM_CptRev_*`, par exemple `C_ZOOM_Compte_19030`) et axes (famille
`C_ZOOM_Axe_*`, par exemple `C_ZOOM_Axe_19010`), dans `a5tczoom.dhsp` : le choisir avec le
collaborateur. Le module de controle n'est pas toujours `Gttmchk<cible>` : `cctmchk<cible>`
pour la comptabilite, `pvtmchkpar` pour la caisse. Les generateurs de Module Check ne reprennent pas
cette colonne : ils lisent le module de chaque cible dans les sources du client (`--search-dir`).

Cette taxonomie ne couvre qu'une vingtaine de suffixes : ce n'est pas un annuaire des tables. Pour
savoir quelle table porte un concept (« la table des depots »), lire le dictionnaire -- les `.dhsd`
sont livres avec les fichiers de l'ERP, pas avec les sources : `Nom=<table>,<libelle>,1` puis
`NomOdbc=` ; leurs libelles sont en ISO-8859-1, une recherche en UTF-8 sur un mot accentue ne les
trouve pas --, ou la recette « tables comparables » du skill `querying-diva-graph`.

Le script `suggest_nature.py` retourne **les deux** couches simultanement :
champs `nature` + `confidence` + `rule` (Nature) et `fk_target` + `fk_note` (FK).

## Sources

- Pattern FK complet : skill `binding-zoom-to-field`, `reference/fk-pattern.md` ; table suffixe ->
  cible -> zoom -> module : `SUFFIX_FK_TARGET` de `scripts/suggest_nature.py`
- Script : `scripts/suggest_nature.py`
