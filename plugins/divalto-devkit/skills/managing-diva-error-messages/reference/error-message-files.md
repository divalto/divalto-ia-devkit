# Fichiers de messages d'erreur applicatifs (XXferr)

Reference du skill `managing-diva-error-messages`. Couvre la structure, la cle, le
format, l'emplacement et les pieges, pour les fichiers d'erreur
**standard** (`gtferr`, `ccferr`, `a5ferr`, `rcferr`...) **et specifiques** partenaire.

## Vue d'ensemble

Un message d'erreur applicatif est porte par deux fichiers solidaires :

| Fichier | Role |
|---------|------|
| `XXferr.dhfi` | Index ISAM : la cle (le code) de chaque enregistrement |
| `XXferr.dhfd` | Donnees ISAM : un enregistrement par code, **le libelle y est** |

Ils sont geres **atomiquement** par la mecanique standard de gestion des messages
applicatifs (IHM). Cote lecture, on lit le `.dhfi` par la DLL ISAM (copie locale
`scripts/_read_isam.py` du lecteur de `reading-isam-files`, lecture par la cle A), et le
script lit aussi le `.dhfd` : un message present dans les donnees et
absent de l'index n'est pas trouve par la cle, mais il existe (`--check` : `etat`
`hors index`, exit 3 ; voir le SKILL.md).

## Structure de l'enregistrement (table XErr)

Tous les `XXferr` (standard et specifiques) partagent la **meme table `XErr`**
(« Table des messages »), declaree dans le dico `a5dd.dhsd` (base `a5ferr`),
**206 octets** :

| Champ | Offset | Taille | Sens |
|-------|--------|--------|------|
| `Nivalerte` | 0 | 1 | Niveau d'alerte |
| `Errnum` | 1 | 5 | Numero du code erreur (numerique, cadre a droite) |
| `Errtxt` | 6 | 200 | Libelle du message (`$1`, `$2`... = parametres runtime) |

Structure prete a l'emploi : `scripts/structures/structure_xxferr.json`.

## Cle d'index -- cadrage a droite (piege)

La cle du code erreur est `'A'` + `Errnum` **cadre a droite sur 5 positions, padde
d'espaces** a gauche. Exemple : code `9129` -> cle octets `41 20 39 31 32 39` =
`"A 9129"` (`A` + espace + `9129`).

> **Piege (#106)** : un extracteur **texte naif** `A[0-9]{5}` (5 chiffres
> colles) **rate tous les codes < 5 chiffres** -> sous-comptage, codes **custom** compris :
> un diff fonde sur cette extraction peut conclure a tort qu'il n'y a pas de custom.
>
> **C'est pourquoi ce skill lit par la DLL ISAM** (parcours des vrais
> enregistrements sur la cle `A`), et **non** par regex sur octets. Data-proof : `--list`
> sur un `gtferr.dhfi` reel = **4699** codes (compte complet, sans sous-comptage).

Si un jour on extrait des cles a la main : motif `A[ 0-9]{5}` (espace **inclus**) +
`strip` + `isdigit`. Plus generalement, les cles ISAM numeriques DIVA sont souvent
cadrees a droite avec espaces -- tout extracteur doit accepter l'espace.

Le fichier des **donnees** (`.dhfd`), lui, se lit en binaire pour dire ce que l'index ne
voit pas : chaque enregistrement y est precede de deux octets de longueur, poids forts
d'abord (doc Divalto, « Structure des fichiers de type N »). La longueur varie : 206 (`00 CE`,
la taille de `XErr`) dans 11 des 13 fichiers du standard X.13, 200 (`00 C8`) dans tout
`ppferr`, et `gmferr` en a deux plus courts (76, 102). Sur ces 13 paires, cette lecture rend les memes numeros, le meme
nombre d'enregistrements par numero et les memes libelles que la lecture par la cle A
(13 452 numeros). Un message supprime par la DLL disparait du `.dhfd` (essai).

## Emplacement

Par **convention** dans le repertoire **`objets/`** d'un pack (un `XXferr` par prefixe
module), **mais pas une regle** -- peut etre ailleurs. Localiser via
`understanding-integrator-workspace` (chemins de recherche du workspace). Contraste : les
multichoix `XXfdmc` sont plutot cote `sources/` (cf. `reading-multichoix`).

## Norme : standard vs specifique

- `XXferr` **standard** (`gtferr`...) : **lecture seule**, jamais modifie.
- `XXferr` **specifique** (`<prefixe>ferr` du partenaire) : **modifiable** (read/write).
- Un code **custom present dans un fichier standard** = **violation de norme** : le
  custom doit vivre dans le `XXferr` propre du partenaire. Le `--diff` aide a le detecter.

## Diff / arbitrage downgrade

`--diff A B` compare les ensembles de codes (`only_in_a`, `only_in_b`, `common`). Pour un
**arbitrage downgrade/migration** (A = downgrade/courant, B = standard) : `only_in_a` =
codes **custom a preserver** -> **fusion**, jamais d'adoption aveugle du standard. Meme
logique d'arbitrage que `migrating-erp-downgrade` (dico) et `generating-recordsql`
(RecordSQL). **Aucun outil natif Divalto** de comparaison de fichiers d'erreur
(contrairement aux multichoix) -> ce `--diff` lecture-seule est le moyen outille.
`only_in_a` ne compte que l'index : `hors_index_a` / `hors_index_b` listent les messages
presents dans les donnees et absents de l'index -- ils existent, a preserver aussi.

## Gestion (ajout) -- procedure sure

0. **Avant** : `--check <code>`. N'ajouter que sur `etat` `absent` (exit 1). Sur
   `hors index` (exit 3), le message existe deja : ne pas l'ajouter (la DLL accepte un
   second enregistrement du meme numero sans erreur), regenerer les cles (Xreof).
1. **Backup** `.dhfi` + `.dhfd`.
2. **Ajout via l'IHM standard** des messages applicatifs (pilote les 2 fichiers
   atomiquement ; **interactive, non scriptable**).
3. **Verification** `--check <code>` : `etat` `dans l'index` (exit 0), le bon libelle, pas
   de `doublon` -- deux MESSAGES du meme numero ; les commentaires et bandeaux de section qui
   portent ce numero dans les `XXferr` livres ne comptent pas (voir le SKILL.md).

**Interdit** : ecrire le binaire directement (`write_isam` ou autre) -- enregistrements a
longueur variable, corruption silencieuse (cf. garde-fou `writing-isam-files`).

## Lien avec le code

Les controles metier appellent `{PREFIX_}GererErreurCheck(NNN, ...)` (genere par
`generating-objet-metier`). Si `NNN` est absent du `XXferr`, le champ est bloque mais
**aucun texte ne s'affiche** -> d'ou le besoin d'ajouter le message (volet Gestion).
