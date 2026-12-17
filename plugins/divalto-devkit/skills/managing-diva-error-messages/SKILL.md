---
name: managing-diva-error-messages
description: >-
  A utiliser pour lire, comparer ou gerer les messages d'erreur applicatifs DIVA (fichiers
  XXferr : gtferr/ccferr... standard, ou {prefixe}ferr specifique partenaire), ou quand un
  controle GererErreurCheck(NNN) necessite un message dedie | Lit codes et libelles par la
  DLL ISAM (pas de regex sur les octets de l'index) ; compare deux fichiers pour
  detecter codes ajoutes/retires/custom (arbitrage downgrade) ; documente la gestion sure
  (ajout via la mecanique standard IHM, jamais d'ecriture binaire ; verification --check).
  Norme : un XXferr standard ne se modifie jamais (lecture seule) ; le specifique partenaire
  est modifiable. Emplacement localise via understanding-integrator-workspace.
---

# managing-diva-error-messages -- Messages d'erreur applicatifs (XXferr)

## Contenu

- Quand l'utiliser
- Norme et permissions
- Emplacement
- Lecture (codes + libelles)
- Diff / arbitrage downgrade
- Gestion (ajout d'un message)
- Structure de l'enregistrement d'erreur
- Voir aussi

---

## Quand l'utiliser

- **Lire** les codes/libelles d'erreur d'un module (`--list`, `--check <code>`).
- **Comparer** deux fichiers d'erreur (`--diff`) : codes ajoutes/retires entre deux
  packs, detection d'un **custom** (arbitrage downgrade/migration).
- **Gerer** : quand un controle `GererErreurCheck(NNN, ...)` reference un numero
  **absent** des `XXferr`, l'utilisateur ne voit aucun texte -> il faut ajouter le
  message. Ce skill documente la **procedure sure** d'ajout. « Absent » se lit dans
  `--check` (`etat`) : un numero **hors index** existe deja et ne s'ajoute pas (voir Gestion).

**Ne pas utiliser pour** :
- Modifier un fichier d'erreur **standard** (interdit -- voir Norme).
- Ecrire le `.dhfi`/`.dhfd` en **binaire direct** (corruption -- voir `writing-isam-files`).

---

## Norme et permissions

| Fichier | Exemples | Permission |
|---------|----------|------------|
| `XXferr` **standard** | `gtferr`, `ccferr`, `a5ferr`, `rcferr`... | **Lecture seule** -- ne jamais modifier (comme tout source standard) |
| `XXferr` **specifique partenaire** | `<prefixe>ferr` (prefixe du partenaire) | **Lecture + ecriture** -- c'est ton fichier |

Consequence : un **code custom present dans un fichier standard = violation de norme**
(le custom doit vivre dans le `XXferr` **propre** du partenaire). C'est ce que le
`--diff` aide a detecter.

**Technique d'ecriture** (independante de la permission) : meme sur ton fichier
specifique, **ne jamais ecrire le binaire en direct**. Les enregistrements sont a
longueur variable et une ecriture mal dimensionnee corrompt le fichier (cf.
`writing-isam-files`, garde-fou taille). L'ajout passe par la **mecanique standard**
(voir Gestion).

---

## Emplacement

Les `XXferr.dhfi`/`.dhfd` sont **par convention** dans le repertoire **`objets/`** d'un
pack (un par prefixe module), **mais rien ne l'impose** -- ils peuvent etre ailleurs.
Pour les localiser de facon fiable, resoudre les chemins de recherche du workspace via
le skill **`understanding-integrator-workspace`**. *(A ne pas confondre avec les
multichoix `XXfdmc`, plutot cote `sources/` -- cf. `reading-multichoix`.)*

---

## Lecture (codes + libelles)

Un `XXferr.dhfi` est un **ISAM sequentiel indexe** (table `XErr`). On le lit **par la DLL
ISAM** (copie locale `scripts/_read_isam.py` du lecteur de `reading-isam-files`) -- pas de regex sur les octets bruts de l'index : un extracteur texte
naif sous-compte (les cles numeriques sont **cadrees a droite avec espaces**, ex.
`A 9129`), ce qui a deja fait conclure a tort « pas de custom » et faillit detruire des
messages custom. Lire les **vrais enregistrements** evite tout ce piege.

```bash
# Lister tous les codes + libelles
py managing-diva-error-messages/scripts/manage_error_messages.py \
    --file "<...objets...>/gtferr.dhfi" \
    --list

# Verifier l'existence d'un code (et lire son libelle)
py managing-diva-error-messages/scripts/manage_error_messages.py \
    --file "<...>/gtferr.dhfi" \
    --check 1183
```

`--list` -> `{total_codes, codes:[{code, message}], hors_index}`. Les `$N` dans un
libelle (`$1`, `$2`...) sont des **parametres runtime**. Les enregistrements de
`Errnum=0` sont des lignes de commentaire (`;*`), ecartees du comptage.

**L'index ne dit pas tout.** La paire porte les cles dans le `.dhfi` et les libelles dans
le `.dhfd` : un message peut etre dans les donnees sans etre dans l'index (par exemple un
`.dhfd` livre sans le `.dhfi` qui va avec). La lecture par cle ne le trouve pas, mais il
existe. Le script lit donc aussi le `.dhfd` de la paire, a cote du `.dhfi`, et `--check`
rend un `etat` :

| `etat` | `found` | exit | Sens | Que faire |
|--------|---------|------|------|-----------|
| `dans l'index` | `true` | 0 | Le code est lu par la cle ; `message` = son libelle | Rien. Si `doublon` est present : n'en garder qu'un -- plusieurs messages dans l'index (`messages` les donne tous), ou d'autres dans les donnees seulement (`donnees_hors_index`, ex. un message hors index rajoute par dessus). Les commentaires et bandeaux de section du meme numero ne comptent pas (voir sous le tableau) |
| `hors index` | `false` | 3 | Dans les donnees, pas dans l'index ; `message_donnees` = son libelle | **Ne pas l'ajouter** : il existe deja. Regenerer les cles (voir Gestion) |
| `absent` | `false` | 1 | Ni dans l'index, ni dans les donnees | Le creer (voir Gestion) |

**Commentaires et bandeaux.** Dans les `XXferr` du standard, les lignes de commentaire et
les bandeaux de section (`;*`, `;* <titre>`, `+-----`, `¦ <titre>`, `*`, ligne vide) sont des
enregistrements qui portent le numero d'un vrai code : `--check 2` sur `coferr` lit le message
et deux `;Processus de mesure ...`. Un libelle vide ou qui commence par `;` `+` `|` `¦` `*`
`-` `.` ne compte pas comme message pour `doublon`. Sur les 13 paires du standard X.13 :
424 codes portent plusieurs enregistrements, aucun deux messages -- aucun `doublon`. Ces
enregistrements font partie du fichier livre : on n'y touche pas.

Sans `.dhfd` a cote du `.dhfi`, le script refuse (exit 2) : il ne peut pas distinguer
« absent » de « hors index ». `--list` (`hors_index`) et `--diff` (`hors_index_a`,
`hors_index_b`) listent aussi les enregistrements des donnees que l'index ne porte pas (code
absent de l'index, ou enregistrement de plus d'un code qui y est).

Le `.dhfd` se lit en binaire : chaque enregistrement y est precede de deux octets de
longueur, poids forts d'abord (doc Divalto, « Structure des fichiers de type N »). Sur les
13 paires `XXferr` du standard X.13, cette lecture rend les memes numeros, le meme nombre
d'enregistrements par numero et les memes libelles que la lecture par la cle A (13 452
numeros). Elle sert a dire ce que l'index ne voit pas ; les codes et libelles de `--list`,
`--diff` et d'un code `dans l'index` viennent de la lecture par cle.

La structure d'enregistrement par defaut (`scripts/structures/structure_xxferr.json`)
couvre les `XXferr` standard **et** specifiques (meme table `XErr`).

---

## Diff / arbitrage downgrade

```bash
py managing-diva-error-messages/scripts/manage_error_messages.py \
    --file "<pack_downgrade>/gtferr.dhfi" \
    --diff "<pack_standard>/gtferr.dhfi"
```

Sortie : `count_a` / `count_b` / `common` / `only_in_a` / `only_in_b` / `hors_index_a` /
`hors_index_b`.

**Lecture pour un arbitrage downgrade/migration** (A = downgrade/courant, B = standard) :
`only_in_a` = codes **presents chez toi, absents du standard** = candidats **CUSTOM a
PRESERVER**. **Ne jamais adopter aveuglement** le standard : on **conserve** les customs
(les remettre dans le `XXferr` **propre** du partenaire). Cross-ref
`migrating-erp-downgrade` (meme logique d'arbitrage que pour le dico et le RecordSQL).
`only_in_a` ne compte que l'index : `hors_index_a` = messages presents dans les donnees de A
et absents de son index -- ils existent, a preserver aussi.

> Il n'existe **pas** d'outil natif Divalto de comparaison de fichiers d'erreur
> (contrairement aux multichoix). Ce `--diff` (lecture seule) est donc le moyen outille.

---

## Gestion (ajout d'un message)

Ajouter/editer un message dans **ton** `XXferr` specifique est **legitime** (c'est le
besoin recurrent : chaque nouveau `GererErreurCheck(NNN)` veut son texte). Procedure
**sure** :

0. **Verifier avant** avec `--check <code>`, et agir selon `etat` :
   - `absent` (exit 1) : le message est a creer -> etapes 1 a 3 ;
   - `hors index` (exit 3) : le message **existe deja** dans les donnees. **Ne pas
     l'ajouter** : la DLL accepte un second enregistrement du meme numero sans erreur
     (essai ; cf. `writing-isam-files`). Regenerer les cles du fichier : c'est le role de
     Xreof (doc Divalto : il « reconstitue les cles d'acces du fichier » a partir du fichier
     des donnees ; Xtools l'appelle par le menu Isam > Reorganiser), apres backup des deux
     fichiers ; puis livrer les deux. Sur un `XXferr` **standard**, rien ne se modifie (Norme) ;
   - `dans l'index` (exit 0) : rien a ajouter.
1. **Backup** des deux fichiers (`.dhfi` + `.dhfd`) avant toute operation.
2. **Ajouter le message via l'IHM standard** de gestion des messages applicatifs (la
   meme mecanique que pour les fichiers standard ; elle pilote `.dhfi`+`.dhfd`
   **atomiquement**). Cette gestion est **interactive (IHM), non scriptable**.
3. **Verifier apres ecriture** avec `--check <code>` : attendu `dans l'index` (exit 0),
   le bon libelle, et pas de `doublon` (un commentaire ou un bandeau du meme numero n'en
   fait pas un).

> **Ne jamais** ecrire le binaire directement (ni `write_isam`) : enregistrements a
> longueur variable -> corruption silencieuse (cf. `writing-isam-files`). On passe par
> l'IHM, qui est le canal supporte.

**Ou placer un libelle emis en plusieurs points.** Un meme libelle emis en plus d'un point
(plusieurs ecrans, plusieurs controles), recopie en litteral, derive : une correction faite a un
seul endroit laisse les autres en l'etat (#893). Conseil : si le projet a deja un fichier de
messages specifique (`<prefixe>ferr`), y placer le libelle et l'emettre par son numero -- c'est la
forme du standard, dont les 3 304 appels `Mes_Alert(...)` passent tous un numero ou une variable,
aucun un texte (ex. `Mes_Alert(1121)` -> libelle 1121 de `gtferr`, « Taux de change non
renseigne »). S'il n'en a pas, ne pas le creer en passant : creer le fichier de messages du projet
et y regrouper les messages existants est un travail a part, a signaler au developpeur. Au
standard, le fichier de messages se declare dans un groupe `[communs]` du `.dhpt`
(`nom="dav_message"`, `gtferr.dhfd` + `gtferr.dhfi`).

---

## Structure de l'enregistrement d'erreur

Table `XErr` (« Table des messages »), **206 octets** :

| Champ | Offset | Taille | Sens |
|-------|--------|--------|------|
| `Nivalerte` | 0 | 1 | Niveau d'alerte |
| `Errnum` | 1 | 5 | Numero du code (cadre a droite, espaces) |
| `Errtxt` | 6 | 200 | Libelle (`$N` = parametres runtime) |

Cle d'index : lettre `A` + `Errnum` cadre a droite sur 5 (ex. `A 9129`). Detail :
[reference/error-message-files.md](reference/error-message-files.md).

---

## Le code `9999` -- les messages libres du journal

Les fonctions d'ecriture au livre de bord (`G3_Log_Ano`, `A5_Log_Ano`, `C3_Log_Ano`,
`R3_Log_Ano`) prennent en **premier parametre un code de ce fichier**, pas une donnee metier.
Pour un texte libre, la convention est le code **`9999`** -- et le mecanisme est ici : son
libelle vaut **`$1`**, un pur passe-plat, donc le message affiche est le parametre lui-meme.

Deux points mesures le 2026-08-30 sur les **13** `XXferr` d'un pack standard recent :

| Constat | Consequence |
|---|---|
| **11** portent `9999`, dont **10** avec exactement `$1` | la convention est large, pas universelle |
| **`a5ferr`** fait exception : `Erreur $1` | `A5_Log_Ano(9999, 'texte')` ecrit **`Erreur texte`** |
| **2** ne portent pas `9999` du tout | verifier avant d'ecrire, avec `--check 9999` |

C'est exactement ce que `--check` sert a savoir : il rend `found` **et** le libelle, donc ce
que l'appel produira reellement.

> La signature de ces fonctions et leur usage cote code vivent dans `coding-diva-advanced`
> (`reference/log-anomalies.md`) -- ce skill-ci ne possede que les **codes**.

---

## Voir aussi

- `reading-isam-files` -- lecture ISAM des `XXferr` (ce skill en embarque une copie de `read_isam.py`, `scripts/_read_isam.py` ; `--read-isam-script` n'en designe une autre que si besoin)
- `understanding-integrator-workspace` -- localiser les `XXferr` (chemins de recherche)
- `writing-isam-files` -- garde-fou taille (pourquoi on n'ecrit pas le binaire)
- `generating-objet-metier` -- genere les appels `GererErreurCheck(NNN)` (consommateur des codes)
- `coding-diva-advanced` -- `reference/log-anomalies.md` : les fonctions `*_Log_Ano` qui consomment ces codes (dont `9999`, le message libre)
- `migrating-erp-downgrade` -- arbitrage downgrade (meme logique que `--diff`)
- [reference/error-message-files.md](reference/error-message-files.md) -- structure, cle, format `.dhfd`, pieges
