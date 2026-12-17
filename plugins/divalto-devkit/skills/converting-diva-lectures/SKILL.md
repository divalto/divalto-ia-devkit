---
name: converting-diva-lectures
description: >-
  A utiliser quand un integrateur veut migrer les lectures historiques d'un specifique DIVA
  (Lectab, seek_xxx, Rewrite_xxx) vers les objets metier lors d'une montee de version : "convertir
  les Lectab", "passer les seek en Give_", "remplacer les lectures ISAM par les objets metier",
  "passer un specifique aux objets metier". | Convertit chaque lecture selon son CONTEXTE (numero
  d'erreur passe ou non, champs lus ensuite, mise a jour en aval, cle blanche, signature cible) en
  Find_ / Give_ / Get_xxx_Lib / Get_xxx_Record / Seek_<RecordSql> / Load_xxx_Record /
  UpDate_<RecordSql> / Load_Gtfdos. Prototypes de la version cible lus dans diva-mcp (repli
  degrade : pack de sources livre). Ecrit en miroir dans un dossier de sortie, ligne d'origine en
  commentaire, marqueurs ;@OMMIG / ;@OMTODO, rapport de conversion. Ne modifie que le bloc [diva]
  des masques de surcharge.
---

# Conversion des lectures DIVA vers les objets metier

Regles validees une par une avec l'expert, puis confrontees a la migration reelle du standard
(X.3 -> X.10). Detail et preuves : [reference/regles.md](reference/regles.md).

## Entrees a demander

1. **Dossier des sources specifiques** (`--src`) : `.dhsp`, masques `.dhsf` / `.dhsi`.
2. **Dossier de sortie** (`--out`) : seuls les fichiers modifies y sont ecrits, en miroir. Originaux intacts.
3. **Version source** des sources (`--version-source`, ex. `X.5`, `X.9`, `7.5f`, ou `inconnue`). Sert a
   detecter les changements de signature des `seek_` conserves (parametre `artind` insere, `deactivateJoin`
   retire...). A partir de X.7, ces signatures sont lues dans diva-mcp sur la version source. Avant X.7
   (absentes de diva-mcp), elles sont figees dans le skill : `reference/signatures/` (7.3, 7.3a, 7.5c,
   7.5f, X.2 a X.5 ; une sous-version comme X.2b prend X.2). Une version anterieure a 7 est traitee
   comme `inconnue`.
4. **Version cible** (ex. `X.13`). La faire VALIDER par l'utilisateur via AskUserQuestion avant tout
   appel diva-mcp, avec la version source si elle est interrogee aussi. Obligatoire : `interroger_mcp.py`
   appelle diva-mcp directement, le hook `check_mcp_version` du devkit ne le voit pas.

## Deroulement

Dossier de travail `<travail>` (hors sources). `<skill>` = dossier de base de ce skill (indique au
chargement) ; les scripts sont dans `<skill>/scripts`.

```
py "<skill>/scripts/scan.py" --src "<src>" --out "<travail>" --version-source <source>
```
Produit `besoins.json` et `requetes_mcp.json` (requetes Cypher par lots de 150 noms). Les constantes
de table (`Lectab(C_TABLE_DEPOT, ...)`) sont resolues par les sources du lot, puis la version source.
diva-mcp ne rend pas la valeur d'une constante declaree seulement dans un programme protege (base
partenaire masquee : `C_TABLE_DEPOT`, de `ggppstr110`, revient sans valeur) : elle ne se resout que par
les sources du lot, sinon la lecture passe en `;@OMTODO`.

**Resolution des prototypes (diva-mcp).** Le script envoie les requetes a diva-mcp et ecrit les reponses ;
il prend l'URL et la cle dans le `.mcp.json` du plugin (renseigne par `configuring-diva-mcp`) :

```
py "<skill>/scripts/interroger_mcp.py" --requetes "<travail>/requetes_mcp.json" --version <cible> --out "<travail>/mcp"
py "<skill>/scripts/catalogue.py" --mcp-dir "<travail>/mcp" --version <cible> --out "<travail>/catalogue.json" --besoins "<travail>/besoins.json"
```
Si la sortie annonce `requetes_phase2` (RecordSql des entites mises a jour), relancer `interroger_mcp.py`
avec `--requetes "<travail>/mcp/requetes_phase2.json"` (meme `--out`), puis la meme commande `catalogue.py`.
Si `interroger_mcp.py` echoue (cle refusee : `configuring-diva-mcp` ; reseau), repli : appeler
`mcp__plugin_divalto-devkit_diva-mcp__query_cypher` pour chaque entree (`query` = `cypher`, `version`) et
enregistrer la reponse JSON brute dans `<out>/<fichier>`. `phase2_introuvables` liste ce qui n'existe pas
dans la cible (deja demande) : ne pas relancer, les conversions concernees passent en `;@OMTODO`.

**Version source (a partir de X.7).** Si `scan.py` a produit `<travail>/requetes_mcp_source.json`
(`"version_source": "diva-mcp"`), meme chose avec la version SOURCE :
```
py "<skill>/scripts/interroger_mcp.py" --requetes "<travail>/requetes_mcp_source.json" --version <source> --out "<travail>/mcp_source"
py "<skill>/scripts/catalogue.py" --mcp-dir "<travail>/mcp_source" --version <source> --out "<travail>/catalogue_source.json"
```

**Sans diva-mcp (mode degrade).** Le catalogue se construit sur le pack de sources livre de la version
cible :
```
py "<skill>/scripts/catalogue.py" --from-sources "<pack de sources livre de la version cible>" --version <cible> --out "<travail>/catalogue.json"
```
Le dire a l'utilisateur AVANT de lancer, chiffres a l'appui. Sans diva-mcp, une version source a
partir de X.7 n'a pas de signatures : le rapport le signale en tete. Les programmes livres seulement compiles
(`gtpmfic`, `gtpmfdos`, `gtpmficsql`...) ne sont pas dans le pack de sources : `Load_Gtfdos`, les
`UpDate_<RecordSql>` et les `seek_` encore publics de `gtpmfic` y sont inconnus. Mesure sur la
migration du standard X.3 -> X.10 : tous les `Rewrite_` passent en `;@OMTODO`, et environ 16 % des
`seek_` sont convertis en `Give_` alors que la fonction existe toujours dans la cible (conversion
inutile, a relire).

**Conversion** (commencer par `--dry-run` pour estimer, puis sans) :
```
py "<skill>/scripts/convert.py" --src "<src>" --out "<out>" --catalogue "<travail>/catalogue.json" --version-source <source> [--catalogue-source "<travail>/catalogue_source.json"]
```
`--catalogue-source` des que le catalogue source a ete construit (version source a partir de X.7) ;
avant X.7, les signatures figees sont prises seules. Produit dans `<out>` : fichiers convertis,
`rapport_conversion.md`, `decisions.json`.

## Regles (resume)

| Regle | Situation d'origine | Resultat |
|---|---|---|
| R1 | `Lectab(nn, cle, 11nn)` (numero d'erreur `1100 + nn`) | `Find_Tnnn(cle)` : meme message, meme traitement de la cle blanche ; autre numero -> `;@OMTODO` (Find_ emettrait `11nn`) |
| R1bis | `Lectab(nn, cle)` silencieux | `Give_Tnnn(Tnnn, cle)` + garde de cle blanche (Lectab renvoyait 0 sur cle blanche), sauf si la condition la porte deja ; cle lue dans `Tnnn` lui-meme -> `;@OMTODO` |
| R2 | champs de `Tnnn` lus apres un `Find_`, sur les chemins qu'il alimente (branches et boucles suivies) | `allcolumns = true` + `Tnnn = Get_Tnnn_Record()` juste apres ; seul le libelle lu -> `Get_Tnnn_Lib()` |
| R3 | `seek_E` puis `Rewrite_E` dans la meme procedure, wrappers disparus de la cible | instance locale `Declaration_<RS> wOM_<RS>`, `Seek_<RS>`, copie, `UpDate_<RS>` (sans reservation ajoutee) ; si la lecture n'a pas pu etre convertie en `Seek_<RS>`, le `Rewrite_E` suit R5 |
| R3bis | `seek_E` seul | conserve si public dans la cible (arguments remis en correspondance si la signature a change), sinon remplacement observe dans le standard (`Load_Gtfdos`, `Give_Cli`...) |
| R3ter | nouveau parametre `artind` | ajoute automatiquement si `ref` (et `sref1` / `sref2` s'ils sont passes) sont des champs du MEME enregistrement : `X.Ref` -> `X.ArtInd`, `BB.REFCO` -> `BB.ARTINDCO` ; sinon `;@OMTODO` avec la proposition |
| R4 | toute fonction d'objet metier introduite | `Module "<om>.dhop"` (et `Include "gttcficsql.dhsp"` pour `Declaration_`), dans le bloc `[diva]` pour un masque |
| R5 | `Rewrite_E` sans lecture dans la procedure, wrapper disparu | `Load_E_Record(wOM_<RS>, E)`, reaffectation, `UpDate_<RS>` |
| R6 | fonction cible absente | jamais d'objet metier cree ni surcharge : ligne intacte + `;@OMTODO` |
| R7 | `Lectab(64, cle, err, date)` | lecture + controle de validite `HsDt` deplie (modele du standard) ; date ignoree hors table 64 |
| R8 | `Recherche_RFO`, `Recherche_ReapproFour`, `Recherche_RCL` | appel intact + `;@OMTODO` qui nomme le remplacant (`Find_ReapproFour`, `Find_RefClient`) et son objet metier : autres parametres, jamais reecrit |

Garde-fous : seul le bloc `[diva]` des masques est modifie (masque ignore si structure inattendue) ;
helpers locaux (`seek_xxx` / `Lectab` definis dans les sources, procedures `Public` ou `Private`)
jamais touches ; instruction continuee (`\`) convertie d'un bloc ; ISO-8859-1 et fins
de ligne preserves ; formes generees independantes de l'evaluation de `and` / `or` (l'appel d'objet
metier est toujours le premier operande) ; code retour garde dans une variable (`ret = Lectab(...)`
puis `if ret = 2`, ou `(ret := Lectab(...))`) signale par `;@OMTODO`.

## Marqueurs

- `;@OMMIG <regle> <detail>` : ligne convertie ; la ligne d'origine suit, en commentaire.
- `;@OMTODO <raison>` : a reprendre a la main ; la ligne d'origine est intacte juste dessous.

## Apres conversion

1. Lire `rapport_conversion.md` avec l'utilisateur : synthese par regle, `@OMTODO` par fichier, surcharges
   qui ne seront plus appelees : `<E>_Rewrite_Av` (a reporter dans `<RecordSql>_UpDate_Av`) et
   `<E>_Seek_Av` / `_Ap` que declenchaient les `seek_` convertis (a reporter apres la lecture). Le rapport
   compte aussi ce qui n'est pas du specifique : appels laisses dans `[diva_base]` et les variantes
   `[diva_xxx]` des masques, fichiers ecartes par `--exclude`.
2. Traiter les `@OMTODO`.
3. Compiler (skill `compiling-diva-projects`).

## Validation

`tests/test_corrections.py` : 19 cas. 4 tires d'un projet reel (instance recordSQL jamais lue, procedures
`Private`, instruction continuee, numero d'erreur different de `1100 + nn`) ; 5 d'une relecture du
moteur (caractere `…`, `if Lectab(64, ...)` sans comparaison, code retour garde dans une variable,
garde de cle blanche, branches et boucles de R2) ; 3 sur l'integration (origine des signatures de la
version source, surcharges `<E>_Seek_Av` / `_Ap` signalees, masque de surcharge limite au bloc `[diva]`) ;
2 du test en mode diva-mcp (seek_ deplace ou reste dans un programme d'ecran, phase 2 sans fin) ;
1 pour `interroger_mcp.py`, sur un faux serveur diva-mcp local (reponses JSON et SSE, cle refusee) ;
4 sur des formes du standard X.13 (`Module` / `Include` sans guillemets ou entre apostrophes, chaine entre
apostrophes inversees, anciennes fonctions de recherche R8, appels laisses dans `[diva_base]` comptes au
rapport).
