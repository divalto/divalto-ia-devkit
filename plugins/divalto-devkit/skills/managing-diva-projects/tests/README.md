# Tests du skill managing-diva-projects

Suites executables, **sans poste Divalto** : chaque cas fabrique un `.dhpt` ou `.dhps`
minimal en ISO-8859-1 + CRLF dans un repertoire temporaire, lance
`scripts/validate_project.py` dessus et compare le verdict et les codes de regles.

```
py managing-diva-projects/tests/run_all.py
```

A lancer apres **toute** modification de `scripts/validate_project.py`.

---

## test_entete_et_conventions.py

### 1. PROJ04 / PROJ05 etaient structurellement inatteignables

Le type du fichier etait deduit de `detect_file_type(lines)`, c'est-a-dire **de
l'en-tete que ces deux regles sont censees valider**. `validate_dhps` (qui porte PROJ04)
n'etait donc appele que si l'en-tete etait **deja** un en-tete de `.dhps`, ou son test
`header.startswith("xwin-projet")` ne peut jamais etre vrai. Idem pour PROJ05 dans
`validate_dhpt`. Un melange en-tete/extension etait **invisible par construction**.

Mesure du comportement d'avant : un `.dhps` portant `xwin-projet` repondait
`valid: true`, se declarait `type: dhpt`, et sortait en **exit 0**. Un fichier `.txt`
etait valide de la meme facon, sur la seule foi de son en-tete.

Le type vient desormais de l'**extension** (`type_attendu()`), et `detect_file_type()`
ne sert plus qu'a savoir ce que l'en-tete **annonce**, pour que PROJ04/PROJ05 puissent
comparer les deux. La sortie JSON porte les deux champs : `type` (extension) et
`type_annonce_par_entete`.

| Groupe de cas | Ce qui est verifie |
|---------------|--------------------|
| **Matrice en-tete x extension** | Les 8 croisements. **UN seul code par extension** : `PROJ04` pour le `.dhps`, `PROJ05` pour le `.dhpt` -- les deux formes de surcharge (`xwin-s-projet`, `xwin-s-sprojet`) sont acceptees a leur place et refusees ailleurs. |
| **Verdict et sortie** | Un melange n'est plus `valid: true` ; `type` suit l'extension ; le type annonce par l'en-tete est rapporte a part ; exit 1 quand le fichier est invalide. |
| **En-tete non reconnu** | Devient un constat **structure** dans le JSON (PROJ04/PROJ05 selon l'extension) au lieu d'un `exit 1` sans aucune sortie exploitable. |
| **Extension non geree** | `exit 2` (erreur interne) au lieu d'un verdict silencieux sur un fichier qui n'est ni `.dhpt` ni `.dhps`. |

### 2. PROJ09 etait une `error` « obligatoire »

`zdiva.dhsp` dans `[includes]` est une **convention**, pas une obligation : le standard
X.13 livre ne le fait **jamais** (0 / 2304 `.dhps`) alors qu'un specifique partenaire
mesure le fait a 80-98 %. En `error` et active par defaut, la regle rendait
`valid: false` sur **100 % des sous-projets du standard** -- que l'on valide couramment
comme **modele de reference**. Mesure avant/apres sur 2735 fichiers projet reels :
**2349 constats -> 0**, et ils reviennent a l'identique sous `--with-rules PROJ09`.

| Cas | Ce qui est verifie |
|-----|--------------------|
| Par defaut | PROJ09 muette, et le fichier reste **valide** (ce n'est pas un defaut) |
| `--with-rules PROJ09` | L'absence est signalee, **sans** rendre le fichier invalide (severite `info`) |
| `--with-rules PROJ09` + `zdiva.dhsp` present | Muet : la detection legitime est preservee |
| `--with-rules` **AJOUTE** | PROJ04 remonte toujours en meme temps que PROJ09 -- l'option n'est pas un filtre |
| Code deja actif passe a `--with-rules` | Ignore avec un avertissement, sans plantage |

> **`--with-rules` (ici) n'est pas `--rules` (linting-diva-code).** Le `--rules` du
> linter **filtre** : il n'execute que les regles nommees. Le `--with-rules` de ce
> validateur **ajoute** au jeu normal -- un validateur structurel prive de ses controles
> de structure n'aurait aucun sens. Deux sens differents, deux noms differents : une
> fausse symetrie sur le meme nom d'option serait pire que deux noms distincts.

### 3. PROJ01 et PROJ02 laissaient passer

PROJ01 dependait de `file --mime-encoding` : sans `file` dans le PATH (poste Windows nu),
le controle etait saute et seul un avertissement le disait ; avec lui, seuls les 64 premiers
Kio etaient lus. PROJ02 ne refusait qu'un fichier 100 % LF. Les deux se lisent desormais sur
les octets du fichier. Ces cas ecrivent volontairement des octets fautifs.

| Cas | Ce qui est verifie |
|-----|--------------------|
| 100 % CRLF | PROJ02 muet (garde) |
| 100 % LF | PROJ02 (garde : deja vu avant) |
| Un LF nu dans un fichier CRLF ; un CR isole ; un `CR CR LF` | PROJ02, exit 1 |
| UTF-8 apres le 65 536e octet | PROJ01 -- `file --mime-encoding` repondait `us-ascii` |
| Le meme fichier en ISO-8859-1 | Muet, aucun avertissement d'encodage (garde) |
| `.dhps` UTF-8, `file` absent du PATH | PROJ01, exit 1 -- il repondait `valid: true` avec un avertissement |

Joues contre la version d'avant : 5 de ces 8 cas tombent, les 3 autres sont les gardes.

---

## Verification de discrimination

Jouee contre la version anterieure de `validate_project.py`, la suite tombe sur
**16 cas** sur 22 pour les sections 1 et 2 -- les 6 autres sont les gardes de
non-regression (les croisements corrects, qui doivent rester muets dans les deux
versions) -- et sur **5 cas** sur 8 pour la section 3 (30 cas en tout).

---

## Convention

- Les fichiers de test sont ecrits en **ISO-8859-1 + CRLF** (comme de vrais fichiers
  projet), jamais en UTF-8 : le validateur controle l'encodage (PROJ01/PROJ02), un fichier de
  test mal encode ferait remonter de faux constats. Seuls les cas PROJ01/PROJ02 (section 3)
  ecrivent volontairement des octets fautifs.
- Les cas lisent la sortie **JSON** de `validate_project.py` et son **code de sortie**
  (0 valide / 1 invalide / 2 erreur interne) -- tester le verdict sans le code de sortie
  laisserait passer une regression sur l'un des deux.
- Aucun chemin absolu : tout se passe dans un `tempfile.mkdtemp()` nettoye en `finally`.

## test_decoupage_lignes.py

`str.splitlines()` coupe aussi sur l'octet 0x85 (une ellipse saisie sous Windows dans un commentaire), 0x0B, 0x0C, 0x1C a 0x1E et un CR nu ; le script decoupe desormais sur LF seulement, comme l'outil de lecture et Grep (#746). Chaque cas compare la sortie sur un fichier portant l'octet a celle de son temoin, ou l'octet est remplace par `x` : `cleanup_communs_from_subproject.py` conserve l'octet d'un libelle et la ligne entiere (il le remplacait par un saut de ligne).

## test_sauvegarde_projet.py

`cleanup_communs_from_subproject.py` posait sa sauvegarde sous `<fichier>.dhps.bak` et ecrasait sans rien dire une copie faite a la main sous ce nom. Sa sauvegarde s'appelle desormais `<fichier>.devkit.bak` (meme regle que `writing-diva-files`), cachee sous Windows et glissante (champ `backup_replaced`). Les cas gardent : la copie `.bak` du collaborateur intacte, une relance sur le meme fichier (Windows refuse de reecrire un fichier cache), et le refus d'un `.dhps` en lecture seule avant toute sauvegarde, sans trace Python. Tombe sur l'etat d'avant.

## test_surcharge_par_entete.py

Une surcharge se reconnait a son **en-tete** (`xwin-s-sprojet`), jamais au suffixe `u` de son nom (`gt_menu.dhps`, `rc_bordereau.dhps` finissent par `u` sans en etre une). `validate_project.py` ne leve pas PROJ17 sur ces noms et declare le `.dhpt` valide ; une vraie surcharge reste signalee, avec un message qui nomme l'en-tete ; une `.dhps` referencee introuvable ne fait rien dire. `add_to_project.py` accepte ces noms, refuse une vraie surcharge en invoquant l'en-tete, et accepte une `.dhps` pas encore creee en le disant dans le JSON (`warning`).

## test_codes_regles.py

Les codes de regle du skill : tout code emis par `validate_project.py` porte le prefixe `PROJ` ; codes emis et lignes de la table de `reference/project-anti-patterns.md` se recouvrent, hors deux regles gelees declarees (PROJ03, consigne appliquee par le hook d'encodage ; PROJ11, codee nulle part) ; le resume de `SKILL.md` concorde avec cette table ; aucun reste de l'ancienne numerotation courte (`P` suivi de deux chiffres) hors des lignes qui nomment le linter.

## test_pas_de_verdict.py

Sans verdict, `validate_project.py` sort en **2**, jamais en 1 (le code d'un fichier invalide) : projet a valider introuvable, `--dhpt` parent introuvable (il repondait PROJ08 « invalide »), `--path` sur un repertoire -- et sans trace Python.
