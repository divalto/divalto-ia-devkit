---
name: writing-diva-files
description: >
  Ecrit et modifie les fichiers texte Divalto (.dhsp, .dhsq, .dhsd, .dhsf, .dhsi, .dhpt, .dhps)
  en garantissant l'encodage ISO-8859-1 et les fins de ligne CRLF. Detecte et corrige les
  fichiers corrompus (UTF-8, LF). A utiliser des qu'un fichier Divalto doit etre cree ou modifie.
---

# Writing DIVA Files

## Contenu

- Regle fondamentale
- Workflow : ecrire un fichier Divalto
- Workflow : modifier un fichier existant (patch chirurgical)
- Workflow : verifier un fichier existant
- Workflow : corriger un fichier corrompu
- Scripts disponibles
- References

---

## Regle fondamentale

**TOUS les fichiers texte Divalto sont en ISO-8859-1 + CRLF.** Les outils Edit et Write de Claude Code ecrivent en UTF-8 + LF — incompatible. Toujours utiliser les scripts de ce skill pour ecrire ou verifier — **jamais l'outil Edit/Write, ni un script Python maison** (`bytes.replace`, patch ad-hoc), **ni pour lire** : un découpage maison numérote faux (mode texte, `splitlines()` sur 0x85) -- lire avec l'outil de lecture, Grep et `extract_lines.py` : le hook `protect_encoding` bloque Edit/Write, mais **pas** les scripts du skill (voie sanctionnée, non bloquée).

Deux gestes distincts : **créer / remplacer en entier** → `write_file.py` ; **modifier en place** (préserver le reste) → `patch_file.py`. Pièges Windows fréquents (pipe PowerShell → BOM, Python mode texte → LF à la lecture, pas de CRLF final → **Erreur 135**) : voir [reference/safe-methods.md](reference/safe-methods.md).

---

## Workflow : ecrire un fichier Divalto

1. Preparer le contenu en memoire (texte brut)
2. Ecrire avec le script :
   ```
   py writing-diva-files/scripts/write_file.py --path "chemin/fichier.dhsp" --content "contenu"
   ```
   Pour un contenu de plusieurs lignes, ou qui porte `$`, un antislash, des guillemets ou des accents : l'écrire d'abord dans un fichier UTF-8 temporaire (outil Write), puis
   ```
   py writing-diva-files/scripts/write_file.py --path "chemin/fichier.dhsp" --content-file contenu.txt
   ```
   **Sous Bash comme sous PowerShell**, `--content-file` est la voie sûre. Entre guillemets doubles, le shell vide `$Id` sans erreur (or `SetModuleInfo('$Id: … $')` ouvre presque tous les sources) ; dans une commande Bash, un antislash doublé arrive simple ; sous PowerShell, les guillemets sont absorbés, le décodage console abîme les accents et `Get-Content -Raw` ajoute un saut de ligne final sur `--stdin`. `patch_file.py` accepte aussi `--content-file`. Un BOM de tête éventuel est strippé (`utf-8-sig`) ; un caractère non encodable en ISO-8859-1 (tiret cadratin, guillemet typographique…) fait **échouer proprement sans jamais tronquer la cible**.

   **Réécrire un fichier qui existe déjà** : relever son empreinte **au moment de la lecture** (`verify_encoding.py --path <f>` la rend dans `sha256`), puis la donner à l'écriture :
   ```
   py writing-diva-files/scripts/write_file.py --path "chemin/fichier.dhsp" --content-file contenu.txt --expect-sha256 <empreinte>
   ```
   Si le fichier a changé depuis (le collaborateur l'a modifié dans xwin, ou une autre écriture), **refus, rien écrit, rien sauvegardé** : relire le fichier et refaire la modification sur sa version actuelle, ou le modifier en place avec `patch_file.py`. Sans empreinte, la réécriture d'un fichier existant est refusée ; `--no-freshness-check` renonce explicitement au contrôle. Chaque écriture rend le `sha256` du fichier écrit, à donner à la suivante.
3. **Verifier immediatement** :
   ```
   py writing-diva-files/scripts/verify_encoding.py --path "chemin/fichier.dhsp"
   ```
4. Si echec : examiner les issues, corriger, re-verifier

---

## Workflow : modifier un fichier existant (patch chirurgical)

Pour **modifier** un fichier existant sans le réécrire en entier (préserver tout le reste) :

```
py writing-diva-files/scripts/patch_file.py \
    --path "chemin/fichier.dhsp" --op insert --anchor "Procedure Init" --position after --content "  ; init"
```

Opérations (`--op`) : `insert` (par `--anchor` ou `--line N` + `--position before|after`), `prepend`, `append`, `replace` (`--anchor`, ou `--line N` / `--line-range A:B`), `delete` (idem), `substitute` (ci-dessous). **Un bloc entier** (une procédure, de sa déclaration à son `endp`) : `replace`/`delete` avec `--anchor "<début>" --end-anchor endp` -- jusqu'à la première ligne suivante qui commence par ce mot, casse ignorée, sans recopier l'ancien texte ; refus si le bloc contient une autre déclaration (#778). **En `insert`, `replace` et `delete`, le ciblage par numéro (`--line`/`--line-range`) exige `--expect-content` / `--expect-content-file`** (le contenu actuel attendu aux lignes visées) : si le fichier a dérivé depuis la lecture (ma propre édition antérieure, ou le collaborateur dans xwin en parallèle), **refus, rien écrit** — garde-fou anti-numéro-périmé (#303). **Sa limite** : il compare le texte, pas la position ; si les lignes arrivées sous ce numéro portent le même texte que celles visées (un `EndIf`, une ligne vide), il laisse passer — mesuré sur le standard, 1 à 3 % des cibles d'une ligne non vide. L'ancre ou le texte cherché restent donc la voie sûre par défaut (ils se vérifient par leur texte). **Hors de cette portée** — `substitute`, ou un ciblage par `--anchor` — l'option n'aurait aucun effet : `patch_file` la **refuse** explicitement plutôt que de l'ignorer en silence (une option acceptée mais inopérante fait croire à une protection inexistante). En `insert`, le contenu attendu est celui de la seule ligne N : c'est la voie pour insérer juste après une ligne qui revient (le `endf` d'une fonction), qu'aucune ancre ne désigne (#755).

**Changer un texte** -- un mot dans une ligne, ou un bloc de plusieurs lignes -- sans réécrire la ligne entière : `--op substitute`. Le texte actuel (`--find`, ou `--find-file` pour un bloc) doit apparaître exactement `--expect N` fois (défaut 1), sinon **refus, rien écrit** ; chaque remplacement est rendu (ligne, avant, après) dans `occurrences`.
```
py writing-diva-files/scripts/patch_file.py --path "chemin/fichier.dhsp" --op substitute --find "'ISO'" --content "'UTF8'" --expect 12 --dry-run
```
Avec `--regex`, `--find` est une expression régulière (`^` et `$` bornent la ligne) et le remplacement n'admet que `\1`, `\g<nom>` et `\\`. `replace` par une ancre qui trouve des lignes **différentes** est refusé : il les remplacerait toutes par le même contenu.

**Plusieurs modifications dans un même fichier** : un seul appel `--batch <fichier JSON>`, plutôt qu'une série d'appels. Toutes les cibles sont résolues sur le fichier tel qu'il a été lu (l'ordre ne compte pas, un numéro ne se décale pas), tous les comptes sont vérifiés avant d'écrire, comme la limite de 251 caractères (aucune entrée ne peut écrire une ligne qui la dépasse, sauf à la place exacte d'une ligne qui la dépassait déjà — même rang, sans ajouter ni retirer de ligne dans la portion réécrite d'un seul tenant — ou en la reprenant telle quelle, chaque ancienne ligne ne servant qu'une fois), et l'écriture est **unique** : une erreur, et rien n'est écrit, sauvegarde intacte. Dans un lot, un numéro de ligne est admis, avec le contenu actuel de la plage (`expect_content`). Détail et exemple : [reference/safe-methods.md](reference/safe-methods.md).

**Lignes accentuées** : l'outil de lecture, Grep et `cat` affichent un accent ISO-8859-1 sous la forme U+FFFD. Un texte recopié depuis cet affichage est refusé (avec cette cause), et un accent rétabli de mémoire peut être faux. Pour une ligne accentuée qui doit changer, extraire son texte exact dans un fichier UTF-8 :
```
py writing-diva-files/scripts/extract_lines.py --path "chemin/fichier.dhsp" --line-range 40:44 --out attendu.txt
```
puis le passer en `--expect-content-file` ou `--find-file` ; une copie modifiée sert de `--content-file`.

Garde-fous : `--expect N` (l'ancre ou le texte cherché doit se trouver exactement N fois — défaut 1 — sinon **refus, rien écrit**), `--regex`, `--dry-run` (aperçu), sauvegarde `<fichier>.devkit.bak` (cachée sous Windows). CRLF final garanti + re-vérification automatique. Une opération qui ne change aucun octet n'écrit rien et ne touche à aucune sauvegarde.

> **Fichiers structurés** : `patch_file.py` **refuse** `.dhsd` (positions des champs et des index, calculées) / `.dhsf` / `.dhsi` → passer par `managing-diva-dictionaries` (.dhsd), `manipulating-dhsf-screens` (.dhsf) ou `manipulating-dhsi-screens` (.dhsi, masque d'impression : son `dhsi_modify.py` change la valeur d'un attribut d'un objet (`set-attribut`), rattache un objet à une colonne (`rattacher-colonne`), nomme le traitement d'un bloc (`set-cle-bloc`) et déclare une instance dans `[enregistrements]` (`ajouter-enregistrement`) ; ajouter, supprimer ou déplacer un objet, un bloc ou un tableau, régler une autre clé d'un bloc se fait dans l'éditeur Xwin). **Une exception** : dans un masque (`.dhsf` écran, `.dhsi` imprimante), **toutes les opérations** (seules, ou dans un `--batch`) sont admises dans la **zone de code propre au masque**, entre `[diva]` et le premier `[/diva]` -- c'est la voie pour corriger du code déjà écrit. Hors de cette zone : override explicite `--force-structured`. **Jamais**, même avec l'override : `[diva_base]` (la copie du code standard d'une surcharge) ni un compagnon `<nom>_base.dhsf` / `.dhsi`. Un traitement du standard se change en le surchargeant dans `[diva]` (masque écran : skill `manipulating-dhsf-screens`, section « Portée et limites »).

---

## Workflow : verifier un fichier existant

```
py writing-diva-files/scripts/verify_encoding.py --path "chemin/fichier.dhsp"
```

Sortie JSON : `{path, valid, encoding, line_endings, line_counts, sha256, issues[], warnings[]}`

- `line_counts` : `{CRLF, LF, CR}` comptés en binaire (LF nus, CR isolés) ; les messages nomment
  les lignes fautives, celles d'un mojibake comprises. Sous Git Bash, `awk`, `sed` et `file` ne
  sont pas des contrôles : voir [reference/encoding-rules.md](reference/encoding-rules.md)
- `valid: true` → fichier conforme
- `valid: false` → voir `issues[]` pour les problemes detectes
- `warnings[]` ne change pas `valid` : extension inconnue, ou suffixe de travail (`x.dhsp.new`,
  `x.dhsp.tmp`), alors juge sur l'extension qui precede
- `sha256` : l'empreinte des octets du fichier -- celle qu'on releve en lisant un fichier
  qu'on va reecrire (`write_file.py --expect-sha256`)

---

## Workflow : corriger un fichier corrompu

Si verify_encoding detecte des problemes (UTF-8, LF, mixte) :

```
py writing-diva-files/scripts/convert_file.py --path "chemin/fichier.dhsp"
```

Le script :
1. Detecte l'encodage actuel (UTF-8 ou ISO-8859-1)
2. Convertit en ISO-8859-1 si necessaire ; un source DIVA qui **mele** les deux (accents UTF-8 a
   cote d'accents Latin-1) est repare **sequence par sequence** -- chaque sequence UTF-8 d'un
   caractere Latin-1 redevient son octet, rien d'autre ne bouge. `--apercu` rend les lignes
   touchees (avant, apres) **sans rien ecrire** : les montrer au collaborateur avant de lancer.
   **Seuls les sources DIVA** sont convertis : tout autre fichier est refuse, intact -- un
   markdown (RETEX, catalogue) est en UTF-8 par nature, et un octet faux s'y corrige dans
   l'autre sens
3. Convertit les fins de ligne en CRLF ; un CR en trop devant une fin de ligne (`CR CR LF`) est
   retire, la ligne garde sa place
4. Cree une sauvegarde `<fichier>.devkit.bak` avant modification
5. Verifie le resultat

Sortie JSON : `{path, backup, backup_replaced, original_encoding, original_line_endings, converted, verified}`
+ `sequences_reparees`, `lignes_reparees`, `reparations[]` (`{ligne, avant, apres}`, 20 au plus) et
`cr_en_trop` quand il y a lieu (`cr_seuls_en_fin_de_ligne` quand un CR seul devient une fin de ligne).
Ne se reparent pas, et sortent en `verified: false` avec la ligne et quoi faire : un U+FFFD
(caractere deja perdu) et un caractere hors Latin-1 (apostrophe typographique, « oe ») se
ressaisissent ; une sequence restee apres reparation signe un double encodage : relancer.

---

## Scripts disponibles

### Deplacer ou renommer un source

```bash
py writing-diva-files/scripts/move_file.py --source "ancien.dhsp" --dest "nouveau.dhsp"
```

> **C'est le dernier chemin de perte de source, et il faut savoir pourquoi.** Le hook ne
> matche que `Edit|Write` : un `mv`, un `cp`, une redirection `>` ou un `Move-Item`
> **contourne integralement** les garde-fous du skill. Or le compilateur impose parfois un
> nom **canonique** pour une surcharge (`Erreur 105`) -- un nom qui peut **deja appartenir**
> a un autre developpement. Un renommage sur ce nom ecrase alors le code de l'autre, et une
> compilation verte ne prouve pas qu'aucun code tiers n'a ete detruit.
>
> `move_file.py` **refuse** si la cible existe, et dit de fusionner. `--force` sauve la
> cible en `<cible>.devkit.bak` avant de l'ecraser, et annule si la sauvegarde echoue. Avant
> d'y toucher, il refuse une cible en lecture seule ou cachee et, pour un deplacement, une
> source en lecture seule ; si le transport echoue apres avoir ecrit la cible, il lui rend ses octets
> d'avant et le dit.

| Script | Role | Entree | Sortie JSON |
|--------|------|--------|-------------|
| `scripts/write_file.py` | Crée / réécrit un fichier en ISO-8859-1+CRLF, puis le **relit**. Réécrire un fichier existant exige l'empreinte de sa lecture (`--expect-sha256`), sinon refus ; ne réécrit jamais un compagnon `<nom>_base.dhsf` / `.dhsi` (la copie du standard) ; sauvegarde `.devkit.bak` + avertissement | `--path` + `--content` / `--content-file` / `--stdin` [+ `--expect-sha256` ou `--no-freshness-check`, `--no-backup`] | `{path, encoding, line_endings, bytes, sha256, backup, backup_replaced, warning, verified, issues}` -- `encoding`, `line_endings`, `bytes`, `sha256` mesurés à la relecture ; `verified: false` + exit 1 si le fichier relu échoue un contrôle ou n'est pas celui qui devait être écrit |
| `scripts/patch_file.py` | **Modifie** un fichier existant (chirurgical : insert/prepend/append/replace/delete/substitute, ou un lot de modifications en une écriture), sauvegarde `.devkit.bak` cachée, refuse les fichiers structurés (sauf dans la zone de code d'un `.dhsf` ou d'un `.dhsi` ; jamais `[diva_base]` ni un compagnon `_base`) | `--path --op ...` [`--anchor` (`--end-anchor`)/`--line`/`--line-range` `--find`/`--find-file` `--content`/`--content-file`/`--stdin` `--expect` `--expect-content`(`-file`) `--regex` `--dry-run`] ou `--path --batch <JSON>` | `{path, op, matched, lines_before, lines_after, changed, backup, backup_replaced, verified}` + `occurrences` (substitute), `bloc` (`--end-anchor`) ou `entries` (lot) |
| `scripts/extract_lines.py` | **Extrait** des lignes d'un fichier Divalto, à l'octet près, dans un fichier UTF-8 que l'outil de lecture affiche correctement (accents compris), réutilisable par `patch_file` | `--path` + `--line N` / `--line-range A:B` + `--out <fichier.txt>` [+ `--force`] | `{status, path, lines, count, out, replaced, accented_lines}` |
| `scripts/move_file.py` | **Deplace / renomme** un source sans jamais ecraser en silence (refus par defaut, `.devkit.bak` sous `--force`, empreinte des octets comparee apres coup) | `--source --dest` [`--copy` `--force` `--no-backup`] | `{operation, source, dest, dest_existait, backup, backup_replaced, octets, transport_fidele, avertissement}` -- `octets` = taille de la **destination** relue |
| `scripts/verify_encoding.py` | Verifie encodage et fins de ligne (dont BOM, CRLF final manquant et ligne physique > 251 caractères que XWin refuse d'ouvrir -- limite sans objet pour un `.dhpt`), et rend l'empreinte du fichier | `--path` | `{path, valid, encoding, line_endings, line_counts, sha256, issues[], warnings[]}` |
| `scripts/convert_file.py` | Convertit un **source DIVA** vers ISO-8859-1+CRLF (mojibake **franc**) ; répare un mojibake **mêlé** séquence par séquence ; retire un CR en trop devant une fin de ligne ; refuse tout autre fichier | `--path` [+ `--apercu`, `--no-backup`] | `{path, backup, backup_replaced, converted, verified}` + `reparations[]`, `cr_en_trop`, `apercu`, `issues[]`, `hint` selon le cas |
| `scripts/add_zoom_constant.py` | Ajoute une constante de zoom dans a5tczoom.dhsp (sauvegarde `.devkit.bak` avant écriture, CRLF final garanti) | `--file` `--instance` `--num` `--comment` [+ `--dry-run`] | `{success, constant_name, constant_line, line_number, already_exists, backup, backup_replaced}` |

Tous les scripts : `py writing-diva-files/scripts/<script>.py --help`

**Tests** — les garde-fous de ce skill (anti-perte, anti-corruption) ont une suite
exécutable, sans poste Divalto :

```
py writing-diva-files/tests/run_all.py
```

À lancer après toute modification d'un script. Détail : [tests/README.md](tests/README.md).

> **`verified` = `valid`.** Le champ `verified` de `write_file` / `patch_file` / `convert_file`
> applique **les mêmes** contrôles que le `valid` de `verify_encoding.py` (ISO-8859-1, CRLF,
> CRLF final, BOM, mojibake résiduel, ligne > 251). Il ne peut plus certifier un fichier que
> le vérificateur du skill déclare corrompu — et le **code de sortie suit le verdict**.

> **`transport_fidele` n'est PAS `verified` — et c'est pour ça qu'il porte un autre nom.**
> `move_file.py` ne touche pas au contenu : il compare l'empreinte SHA-256 de la destination
> à celle de la source, et répond donc à la question du **transport**, pas à celle de la
> **validité**. Un `.dhsp` déjà en UTF-8 + LF déplacé sort en `transport_fidele: true` tout
> en restant invalide pour DIVA. Pour la validité, enchaîner `verify_encoding.py --path <dest>`.

> **Le contenu à écrire est validé AVANT de toucher la cible.** Un caractère hors Latin-1 ou
> une séquence de mojibake dans le contenu injecté ⇒ **refus, fichier intact** (jamais une
> cible tronquée à 0 octet). `patch_file` contrôle aussi, **avant la sauvegarde et dès
> l'aperçu `--dry-run`**, ce que l'écriture introduirait -- une ligne de plus de 251 caractères
> ou du mojibake qu'elle écrirait, jugés ligne à ligne sur ce qu'elle réécrit : un refus ne
> touche ni au fichier ni à la sauvegarde. Une ligne déjà trop longue avant le patch, même
> modifiée en place (sans ajouter ni retirer de ligne dans la même modification), est signalée
> (`preexisting_issues`), pas refusée — détail dans
> [reference/encoding-rules.md](reference/encoding-rules.md). Et si la sauvegarde ne peut
> pas être créée, `write_file` et `patch_file` **refusent d'écrire** plutôt que d'écraser sans
> filet — sauf `--no-backup`, qui assume le risque explicitement.

> **Les sauvegardes du devkit s'appellent `<fichier>.devkit.bak`.** Une copie
> `<fichier>.bak` faite à la main avant d'intervenir n'est **jamais touchée** par les scripts
> du skill. La sauvegarde du devkit est glissante -- une seule par fichier, chaque écriture
> remplace la précédente, et `backup_replaced` le dit. Un patch qui ne change aucun octet
> (`patch_file`, un `replace` qui remet le même texte) n'écrit rien et ne touche à aucune
> sauvegarde. Revenir à la sauvegarde du devkit se fait en deux temps, en sauvant d'abord
> l'état actuel : voir [reference/safe-methods.md](reference/safe-methods.md), qui détaille
> aussi la réécriture d'un fichier existant.

---

## Workflow : ajouter une constante de zoom

Apres avoir enregistre un zoom dans l'overlay specifique `a5fu.dhfi` (via writing-isam-files), declarer la constante. Le fichier du standard ne se modifie jamais : la constante s'ajoute a la copie specifique de `a5tczoom.dhsp`, dans les sources specifiques (`{CHEMIN_SPECIFIQUE}`). **Si cette copie existe deja** (un zoom specifique precedent l'a creee), y ajouter la constante, sans la recopier : une nouvelle copie depuis le standard effacerait les constantes deja ajoutees, et le controle de doublons du script ne les verrait plus. **Seulement si elle n'existe pas encore**, copier `a5tczoom.dhsp` du standard dans les sources specifiques, puis y ajouter la constante :

```
py writing-diva-files/scripts/add_zoom_constant.py \
    --file "<sources specifiques ({CHEMIN_SPECIFIQUE})>/a5tczoom.dhsp" \
    --instance "MaEntite" --num "9400" --comment "Ma nouvelle entite"
```

> `{CHEMIN_SPECIFIQUE}` : valeur du **contrat de session** de `understanding-integrator-workspace` (sa page `reference/contrat-session.md`) -- le specifique du workspace, jamais un chemin par defaut.

Le script insere la ligne `Const C_ZOOM_MaEntite_9400 = 9400 ;Ma nouvelle entite` avant le bloc de regles en fin de fichier. Verifie les doublons (nom et numero). Supporte `--dry-run`.

---

## References

- **Regles d'encodage par type** : Voir [reference/encoding-rules.md](reference/encoding-rules.md)
- **Methodes de modification safe** : Voir [reference/safe-methods.md](reference/safe-methods.md)
