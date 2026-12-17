# Modules ERP Divalto -- resume (releve sur X.13)

Fragment local au skill (autonome, distribuable). Utilise au CP1 par Claude
pour cadrer le module cible avec le collaborateur (prefixe, dictionnaire).
Aucun chemin de module ici : le pack des sources livre est a plat (mesure sur
le pack X.13 p223a : 8 040 sources a la racine, aucun sous-repertoire de
module). Un fichier du standard se retrouve par son nom, premiere copie dans
l'ordre des lignes de `{CHEMIN_ERP_STANDARD}` (regle R-13 de
`understanding-integrator-workspace`).

## Modules standards

| Module              | Dictionnaire              | Prefixe code |
|---------------------|---------------------------|--------------|
| Achat-Vente         | `gtfdd.dhsd` / `rtlfdd.dhsd` / `ggfdd.dhsd` / `wmsfdd.dhsd` | GT_ / RT_ / GG_ / WMS_ |
| Framework A5        | `a5dd.dhsd`               | A5 |
| Comptabilite        | `ccfdd.dhsd`              | CC_ |
| Reglements          | `rcfdd.dhsd`              | RC_ |
| Paie                | `ppfdd.dhsd`              | PP_ |
| Affaires            | `gafdd.dhsd`              | GA_ |
| Controle de gestion | `cofdd.dhsd`              | CO_ |
| GRM                 | `gmfdd.dhsd`              | GM_ |
| Point de vente      | `pvfdd.dhsd`              | PV_ |
| Qualite             | `qufdd.dhsd`              | QU_ |
| Relation-Tiers      | `grfdd.dhsd`              | GR_ |
| Documentation       | `dofdd.dhsd`              | DO_ |
| Processus           | `spfdd.dhsd`              | SP_ |
| Mobilite            | `mofdd.dhsd`              | MO_ |

## Sous-modules Achat-Vente

Achat-Vente est subdivise en 5 sous-modules qui partagent plusieurs
dictionnaires :

| Sous-module | Dictionnaire       | Prefixe | Domaine fonctionnel    |
|-------------|--------------------|---------|------------------------|
| Dav         | `gtfdd.dhsd`       | GT_     | Gestion commerciale    |
| Retail      | `rtlfdd.dhsd`      | RT_     | Retail / Point de vente|
| Prod        | `ggfdd.dhsd`       | GG_     | Production             |
| Atelier     | `ggfdd.dhsd`       | GG_     | Atelier / Fabrication  |
| Wms         | `wmsfdd.dhsd`      | WMS_    | Gestion de stock       |

## Prefixes de base par dictionnaire

| Dictionnaire    | Prefixe base SQL | Tables principales (exemples)              |
|-----------------|------------------|--------------------------------------------|
| `a5dd.dhsd`     | `a5f`            | MZ, XQ, XT, MUSER, A5ChkData               |
| `ccfdd.dhsd`    | `ccf`            | C3, C4, C5                                 |
| `gtfdd.dhsd`    | `gtf`            | SOC, CLI, ART, ETS, T006, FOU, VRP, PRO    |
| `rtlfdd.dhsd`   | `rtl`            | RtlTypRglt, RtlFamRglt, RtlMagasin         |
| `grfdd.dhsd`    | `grf`            | GR1 (tiers mere)                           |

## Usage au CP1

Quand le collaborateur donne un nom de module (ex: `DAV`), le skill peut
consulter ce fragment pour :
- Retrouver le nom du dictionnaire `.dhsd` a parser
- Retrouver le prefixe de code (GT_, CC_...) utilise dans la convention
  de nommage des programmes (cf. `generating-zoom-sql/reference/` pour
  la convention canonique de nommage)
