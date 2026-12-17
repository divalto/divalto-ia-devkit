# Methodes de modification safe pour fichiers Divalto

## Principe

Les outils Edit et Write de Claude Code ecrivent en UTF-8 + LF ; un pipe PowerShell ajoute un BOM ; Python en mode texte convertit les CRLF en LF a la lecture. Les fichiers Divalto, eux, sont en **ISO-8859-1 + CRLF**. Il faut donc TOUJOURS passer par les scripts de ce skill.

---

## La voie sanctionnee -- jamais de script maison

Le hook `protect_encoding.py` bloque Edit/Write sur les fichiers DIVA, **mais il ne bloque PAS les scripts de ce skill**. Le reflexe « le hook m'empeche d'ecrire -> je fais mon propre script Python » est donc FAUX : `patch_file.py` / `write_file.py` sont la voie sanctionnee, non bloquee.

- **Jamais de script ad-hoc** (`bytes.replace`, patch inline, `.new` + `os.replace`) pour editer du DIVA. `patch_file` re-implemente deja, teste, tout ce qu'un script maison refait a la main : ISO-8859-1, CRLF final, backup, controle U+FFFD/verify, ancre, `--expect-content`. Le re-ecrire chaque session = gaspillage + bugs.
- **Jamais Edit/Write**, meme pour une seule ligne ASCII : Edit re-ecrit le fichier ENTIER en UTF-8 -> tous les accents existants ailleurs (commentaires, libelles) passent en U+FFFD.
- **Ni pour lire.** Un script maison lit faux avant meme d'ecrire : en mode texte, Python fait passer les CRLF pour des LF (#740) ; `splitlines()` coupe aussi sur l'octet 0x85 -- une ellipse saisie sous Windows dans un commentaire -- et sur quelques octets de controle, ce qui decale tous les numeros de ligne qui suivent (#746). Pour lire : l'outil de lecture et Grep, qui numerotent comme `patch_file` ; pour le texte exact d'une ligne accentuee, `extract_lines.py`.
- **Inserer N lignes a la ligne X** = `patch_file --op insert --line X --position after --expect-content "<texte de la ligne X>"` (ou `--anchor`). Le contenu de la ligne X est obligatoire : il verifie que le numero n'est pas perime. C'est la voie pour inserer juste apres une ligne qui revient, comme le `endf` d'une fonction, qu'aucune ancre ne designe. Pas besoin d'un `insert_lines.py` maison.
- **Remplacer une routine entiere** = `patch_file --op replace --anchor "<ligne de debut>" --end-anchor endp --content-file <nouveau.txt>` : le bloc va jusqu'a la premiere ligne suivante qui commence par `endp` (casse ignoree), sans recopier l'ancien texte (#778).
- **Changer un texte** (un mot dans une ligne, ou un bloc) = `patch_file --op substitute`, et **plusieurs modifications** d'un fichier = `patch_file --batch` (une seule ecriture). Ce sont les deux gestes pour lesquels on ecrivait un script maison : ils existent, avec leurs garde-fous (comptes verifies avant d'ecrire, limite de 251, sauvegarde).

---

## Les gestes et les scripts

| Geste | Script | Note |
|-------|--------|------|
| **CREER** un fichier (ou le remplacer en entier) | `write_file.py` | si le fichier existe deja : l'empreinte de sa lecture est exigee (`--expect-sha256`), puis sauvegarde `.devkit.bak` (cachee) + avertissement |
| **MODIFIER** un fichier existant (preserver le reste) | `patch_file.py` | edition chirurgicale : `insert` / `prepend` / `append` / `replace` / `delete` / `substitute`, ou un lot (`--batch`) ; sauvegarde `.devkit.bak` |
| **LIRE** le texte exact de lignes accentuees | `extract_lines.py` | ecrit les lignes, a l'octet pres, dans un fichier UTF-8 ; l'outil de lecture, Grep et `cat` affichent U+FFFD a la place des accents |
| **VERIFIER** apres ecriture | `verify_encoding.py` | encodage + fins de ligne (dont BOM et CRLF final manquant) ; rend aussi l'empreinte `sha256` |
| **CORRIGER** un fichier corrompu (UTF-8 / LF / BOM / pas de CRLF final) | `convert_file.py` | sauvegarde `.devkit.bak` |

---

## Sauvegarde et fraicheur

**La sauvegarde du devkit s'appelle `<fichier>.devkit.bak`.** Les scripts du skill qui modifient
un fichier (`write_file`, `patch_file`, `convert_file`, `move_file --force`, `add_zoom_constant`)
en posent une copie sous ce nom avant d'ecrire. Une copie `<fichier>.bak` faite a la main avant
d'intervenir n'est **jamais touchee**. Le nom finit par `.bak` : une regle d'ignore `*.bak` (SVN,
Git) s'y applique. La sauvegarde est **glissante** -- une seule par fichier, chaque ecriture
remplace la precedente, et le champ `backup_replaced` le dit -- : elle ne contient qu'un etat,
celui du fichier au moment ou elle a ete posee. Apres une ecriture reussie, c'est l'etat d'avant
la **derniere** ecriture. Une operation qui echoue apres l'avoir posee l'a deja remplacee par
l'etat du moment, et la version precedente n'y est plus -- cas mesure : `move_file --force` dont
la source est reenregistree pendant l'operation. Un fichier en lecture seule ou cache, lui, est
refuse AVANT la sauvegarde par `write_file`, `convert_file` et `move_file --force` (rien ecrit,
sauvegarde precedente intacte) ; `patch_file` refuse un fichier en lecture seule, et ecrit un
fichier cache en place. Un patch qui ne change aucun octet (`patch_file`, un `replace`
qui remet le meme texte) n'ecrit rien et ne touche a aucune sauvegarde.

**Revenir a la sauvegarde du devkit**, en deux temps -- sauver d'abord l'etat actuel, que le
collaborateur a pu modifier depuis :

```
py writing-diva-files/scripts/move_file.py --source <fichier> --dest <fichier>.avant-restauration.bak --copy
py writing-diva-files/scripts/move_file.py --source <fichier>.devkit.bak --dest <fichier> --force --no-backup
```

Si `<fichier>.avant-restauration.bak` existe deja (une restauration precedente), le supprimer ou
le renommer d'abord : `move_file` refuse d'ecraser une destination. Le fichier restaure n'est
pas laisse cache. En une seule commande, `move_file` refuse et donne ces deux etapes : la
sauvegarde qu'il poserait pour la cible est la source elle-meme, et la creer la detruirait --
y compris quand les deux chemins different (partage reseau vers le meme fichier).

> Les versions precedentes du devkit posaient leur sauvegarde sous `<fichier>.bak`, cachee. Ces
> fichiers ne sont plus touches par les scripts : les supprimer quand vous n'en avez plus besoin.

**Reecrire un fichier existant : l'empreinte de la lecture.** `write_file.py` reecrit le fichier
en entier : tout ce qui y a ete fait depuis sa lecture -- un ajout du collaborateur dans xwin, une
autre ecriture -- serait efface. Il exige donc `--expect-sha256`, l'empreinte du fichier relevee
**au moment de la lecture** (champ `sha256` de `verify_encoding.py`, ou `Get-FileHash`) : si le
fichier a change depuis, **refus, rien ecrit, rien sauvegarde**. La relever au moment d'ecrire ne
protege de rien : elle decrirait le fichier deja modifie. Chaque ecriture rend le `sha256` du
fichier ecrit, pour enchainer. `--no-freshness-check` renonce explicitement au controle.

- `patch_file.py` n'en a pas besoin : il relit le fichier au moment d'ecrire et garde ce qui a ete
  fait ailleurs.
- Limite : quelques millisecondes separent le controle de l'ecriture.
- Dans l'autre sens, xwin previent lui-meme quand le source ouvert a change sur le disque, au moment
  ou l'on tente de le modifier, et propose de charger la derniere version : l'accepter avant de
  continuer.

> **Fichiers structures** (`.dhsd`, `.dhsf`, `.dhsi`) : NE PAS les editer ligne-a-ligne avec `patch_file.py` (un `.dhsd` porte des positions de champs et d'index calculees) — utiliser les skills dedies : `managing-diva-dictionaries` (.dhsd), `manipulating-dhsf-screens` (.dhsf) et `manipulating-dhsi-screens` (.dhsi, masque d'impression, dans la limite de ce que sait `dhsi_modify.py` ; le reste dans l'editeur Xwin). `patch_file.py` les refuse par defaut. **Une exception** : dans un masque (`.dhsf` ecran, `.dhsi` imprimante), toutes les operations (seules ou en lot) sont admises dans la **zone de code propre au masque**, entre `[diva]` et le premier `[/diva]` ; une ligne visee ailleurs fait refuser l'appel, rien ecrit (hors de la zone, l'override `--force-structured` reste possible). `[diva_base]` -- la copie du code standard d'une surcharge -- et un compagnon `<nom>_base.dhsf` / `.dhsi` sont refuses **meme avec l'override** : un traitement du standard se change en le surchargeant dans `[diva]`.

---

## `patch_file.py` — modification chirurgicale (methode recommandee)

```
# Inserer apres une ligne reperee par une ancre
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op insert --anchor "Procedure Init" --position after --content "  ; init"

# Inserer en tete de fichier
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op prepend --content ";>xwinobj      programme"

# Remplacer la ligne contenant une ancre
py writing-diva-files/scripts/patch_file.py --path f.dhsq --op replace --anchor "Const C_MAX" --content "Const C_MAX = 999"

# Inserer juste apres la ligne 42 (un endf) -- --expect-content OBLIGATOIRE (contenu actuel de la ligne)
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op insert --line 42 --position after --expect-content "endf" --content-file nouvelle_fonction.txt

# Remplacer une procedure entiere, de sa declaration a son endp (Endp, EndP...) : apercu d'abord
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op replace --anchor "Public Procedure Valider_Selection(" --end-anchor endp --content-file nouvelle.txt --dry-run

# Supprimer une ligne unique par numero -- --expect-content OBLIGATOIRE (contenu actuel attendu)
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op delete --line 18 --expect-content "  ; ligne a supprimer"

# Supprimer/remplacer une plage (1-based, inclusif) -- --expect-content = le bloc ENTIER attendu
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op delete --line-range 10:12 --expect-content-file bloc_attendu.txt

# Changer un texte dans une ligne (ici 12 fois, compte verifie avant d'ecrire)
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op substitute --find "'ISO'" --content "'UTF8'" --expect 12

# Remplacer un bloc repere par son texte (fichiers UTF-8 : ni quoting, ni accents abimes)
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op substitute --find-file ancien.txt --content-file nouveau.txt

# Regex : seulement sur les lignes d'ecriture (\1 = le groupe capture)
py writing-diva-files/scripts/patch_file.py --path f.dhsp --op substitute --regex --find "^(\s*Ecrire.*)'ISO'" --content "\1'UTF8'" --expect 12
```

Garde-fous : `--expect N` (l'ancre doit matcher exactement N lignes, le texte cherche apparaitre exactement N fois — defaut 1 — sinon refus, rien ecrit), `--expect-content` / `--expect-content-file` (**OBLIGATOIRE** pour le ciblage par numero `--line`/`--line-range` en replace/delete : le contenu actuel attendu aux lignes visees — s'il a derive depuis la lecture, refus, rien ecrit ; cf. #303), `--regex` (ancre ou texte cherche = regex), `--dry-run` (apercu sans ecrire, qui verifie aussi `--expect-content`, les comptes et ce que l'ecriture introduirait), sauvegarde `.devkit.bak` (`--no-backup` pour s'en passer). CRLF final garanti, re-verification automatique apres ecriture.

**`substitute`** opere sur le texte du fichier, lignes jointes : `--find` peut etre une partie de ligne ou un bloc de plusieurs lignes. Chaque remplacement est rendu dans `occurrences` (ligne, avant, apres) : relire avec `--dry-run` avant d'ecrire. Avec `--regex`, `^` et `$` bornent la ligne, et le remplacement n'admet que `\1`..`\99`, `\g<nom>` et `\\` (antislash litteral) : un autre antislash (`\t`, `\r`, un octal comme `\0` ou `\015`, un chemin `C:\temp`) serait interprete en silence, il est refuse. Un groupe suivi d'un chiffre s'ecrit `\g<1>0`.

**`replace` par ancre ne sert qu'a des lignes identiques.** Une ancre qui trouve des lignes **differentes** est refusee : `replace` les remplacerait toutes par le meme contenu (12 lignes d'ecriture devenaient 12 copies d'une seule). Pour changer un texte dans chacune : `substitute`.

### Plusieurs modifications : un lot, une ecriture

Une serie d'appels n'est pas sure : si le quatrieme echoue, le fichier reste a moitie modifie et la sauvegarde glissante n'est plus l'original ; et un numero calcule avant le premier appel est decale par lui. Plusieurs modifications d'**un** fichier se font en **un** appel :

```
py writing-diva-files/scripts/patch_file.py --path f.dhsp --batch modifs.json --dry-run
```

`modifs.json` (UTF-8, ecrit avec l'outil Write) est une liste d'entrees :

```json
[
  {"op": "substitute", "find": "'ISO'", "content": "'UTF8'", "expect": 12},
  {"op": "replace", "anchor": "Const C_MAX", "content": "Const C_MAX = 999"},
  {"op": "replace", "line_range": "40:44", "expect_content": "  If a\n    b = 1\n  EndIf\n  c = 2\n  d = 3", "content": "  ; bloc retire"},
  {"op": "insert", "anchor": "Procedure Init", "position": "after", "content": "  ; init"}
]
```

- Cles admises : `op` (`substitute`, `replace`, `delete`, `insert`), `find`, `regex`, `expect`, `anchor`, `line`, `line_range`, `expect_content`, `position`, `content`. Une cle sans effet pour son entree est refusee.
- Toutes les cibles sont resolues sur le fichier **tel qu'il a ete lu** : l'ordre des entrees ne compte pas, un numero ne se decale pas. Un numero de ligne est donc admis dans un lot, avec le contenu actuel de la plage (`expect_content`, obligatoire).
- Deux entrees qui visent une meme ligne, ou inserent au meme endroit : refus.
- Tous les comptes sont verifies **avant** d'ecrire, comme la limite de 251 caracteres : une entree qui ecrirait une ligne de plus de 251 est refusee, sauf a la place exacte d'une ligne qui la depassait deja -- meme rang, sans ajouter ni retirer de ligne dans la portion reecrite d'un seul tenant -- ou en la reprenant telle quelle dans cette meme portion, chaque ancienne ligne ne servant qu'une fois (signalee preexistante, pas refusee ; regle detaillee dans [encoding-rules.md](encoding-rules.md)). Toutes les erreurs sont rendues d'un coup (`erreurs`) ; une seule ecriture et une seule sauvegarde. Le detail de chaque entree est dans `entries`.
- Un lot porte sur un seul fichier : quatre fichiers, quatre lots.

### Lignes accentuees : lire le texte exact

L'outil de lecture de Claude, Grep et `cat` affichent un accent ISO-8859-1 sous la forme U+FFFD. Un texte recopie depuis cet affichage (contenu, contenu attendu, texte cherche, ancre) est **refuse**, avec cette cause : les numeros de ligne ne sont pas en cause. Et un accent retabli de memoire peut etre faux sans que rien ne le signale. Pour une ligne accentuee qui doit changer :

```
py writing-diva-files/scripts/extract_lines.py --path f.dhsp --line-range 40:44 --out attendu.txt
```

`attendu.txt` porte les lignes a l'octet pres, en UTF-8 : l'outil de lecture l'affiche correctement. Le passer en `--expect-content-file` ou en `--find-file` ; une copie modifiee (outil Write ou Edit, c'est un `.txt`) sert de `--content-file`. Les lignes accentuees qui ne changent pas, on les laisse hors de la cible. `extract_lines.py` refuse d'ecraser un `--out` existant (sauf `--force`) et d'ecrire dans un fichier DIVA.

> **Ancre > numero.** Le ciblage par numero de ligne est fragile : un numero calcule sur une lecture anterieure peut etre perime (le fichier a change entre-temps -- mon edition precedente, ou le collaborateur dans xwin) et viser la MAUVAISE ligne. `--expect-content` transforme ce risque en refus explicite **quand le texte a change** ; il laisse passer un numero perime si les lignes arrivees sous ce numero portent le meme texte que celles visees (un `EndIf`, une ligne vide) -- mesure sur le standard : 1 a 3 % des cibles d'une ligne non vide. L'**ancre** (`--anchor`) ou le texte cherche (`substitute`) restent la voie a preferer : ils se reperent par le contenu, pas par une position. Pour plusieurs plages numerotees, le lot (ci-dessus) : les numeros y sont tous resolus sur une seule lecture.

---

## Pieges Windows (causes recurrentes de corruption)

| Piege | Symptome | Parade |
|-------|----------|--------|
| **Edit / Write** de Claude Code | re-ecrit le fichier **entier** en UTF-8+LF -> corrompt tous les accents (meme pour 1 ligne ASCII) | ne jamais les utiliser sur du DIVA ; le hook `protect_encoding.py` les bloque -- mais **PAS** les scripts du skill (= la voie sanctionnee) |
| **Pipe PowerShell** (`Get-Content ... \| py`) | un **BOM** se colle en tete du contenu | preferer **`--content-file`** (lu en utf-8-sig, BOM strippe) ; sinon `verify`/`convert` detectent/retirent le BOM |
| **Python en mode texte** (`open(p)` sans `'b'`) | CRLF convertis en LF a la **lecture** -> remplacements silencieusement rates | toujours lire/ecrire en **binaire** (les scripts du skill le font) |
| **Pas de CRLF final** | **Erreur 135** a la compilation | `write_file`/`patch_file` garantissent le CRLF final ; `convert_file` le rajoute ; `verify` le signale |
| **`sed`** (Git Bash), en `-i` comme en `-e ... >` | **tout le fichier passe en LF** : `sed` retire le CR a la lecture, meme avec un motif ASCII ; les accents restent intacts, ce qui masque le defaut | `patch_file.py --op substitute` (ou `--batch`) ; deja passe : `convert_file.py` remet les CRLF |
| **Contenu dans la ligne de commande** (`--content "..."`) | entre guillemets doubles, le shell vide `$Id` sans erreur ; dans une commande Bash, un antislash double arrive simple | `--content-file` (fichier UTF-8 ecrit avec l'outil Write), sous Bash comme sous PowerShell |
| **Affichage des accents** (outil de lecture, Grep, `cat`) | U+FFFD a la place d'un accent ISO-8859-1 : un texte recopie est refuse, un accent retabli de memoire peut etre faux | `extract_lines.py` (texte exact dans un fichier UTF-8) |
| **`.ps1` genere en UTF-8** | PowerShell 5.1 le lit en **ANSI** : un chemin accentue en dur devient introuvable | voir ci-dessous |

---

## Le piege des `.ps1` : ecrits en UTF-8, lus en ANSI

**PowerShell 5.1** -- la version installee par defaut sous Windows -- lit un `.ps1` **sans
BOM** en **ANSI/CP1252**, pas en UTF-8. Or un `.ps1` genere depuis une session Claude est en
UTF-8 sans BOM.

Consequence : un **chemin accentue ecrit en dur** dans le script est corrompu a l'execution.

```powershell
# ecrit en UTF-8 :          $outPath = 'C:\Répertoire accentué\sortie.txt'
# lu par PowerShell 5.1 :   $outPath = 'C:\RÃ©pertoire accentuÃ©\sortie.txt'
```

Le repertoire devient introuvable. **Le reste du script s'execute normalement** : seule
l'operation qui touche au chemin echoue, ce qui rend le diagnostic trompeur -- on cherche
l'erreur dans la logique alors qu'elle est dans l'encodage.

### Les deux parades

| Parade | Quand |
|---|---|
| **Passer le chemin en parametre** depuis l'appelant (`param([string]$OutPath)`) | par defaut : aucun accent ne subsiste dans le fichier |
| **Ecrire le `.ps1` en ISO-8859-1** | quand le litteral accentue est indispensable dans le script |

> **Ce piege n'est pas propre aux fichiers DIVA ni au devkit** : c'est une propriete de
> PowerShell 5.1. Il vaut pour **tout** `.ps1` genere depuis une session -- y compris ceux
> qui n'ont rien a voir avec Divalto. Il a ete observe sur un script SQL genere
> **sans aucun skill charge**.

### A ne pas confondre avec le piege du profil xwin7

`compiling-diva-projects` documente une regle **voisine mais de cause distincte** : le `.ps1`
lance par `xwin7` doit etre en ISO-8859-1 parce que **xwin7 compare le nom de profil en
ISO-8859-1**. La c'est l'**argument transmis** qui casse ; ici c'est **le script relu par
PowerShell** qui casse, meme sans xwin7. Les deux causes sont differentes, le remede se
recoupe -- corriger l'une ne dispense pas de verifier l'autre.

---

## Il n'y a pas de voie de secours

Aucune recette `head`/`tail`/`sed`/`tr` n'est sanctionnee, et cette page n'en donne plus :
elle contredisait la regle « jamais de script maison » ci-dessous, et elle offrait
precisement l'echappatoire qui a produit les corruptions a l'origine de ce skill.

Si aucune operation de `patch_file` ne fait le geste, on ne le contourne pas : on donne au
collaborateur la modification exacte -- fichier, lignes, texte avant et apres -- a faire dans
xwin ; puis on relit le fichier et on verifie le changement ; et on signale le geste manquant
(RETEX). La reecriture complete (`write_file.py`) n'est pas une voie de contournement : elle
recopie tout le fichier par l'outil d'ecriture de Claude, qui retire les blancs de fin de ligne
et perd les caracteres invisibles (mesure), et rien ne compare le resultat a l'ancien contenu.

Si un script du skill semble inutilisable, le reflexe n'est **pas** de le contourner :

| Symptome | Voie sanctionnee |
|---|---|
| Le hook bloque mon edition | c'est **Edit/Write** qui est bloque, **pas** les scripts du skill -- les invoquer |
| Mon contenu contient des guillemets / des accents | `--content-file <fichier UTF-8>` (evite le quoting **et** le decodage console) |
| Je dois inserer a un endroit precis | `patch_file.py --op insert --anchor "..."` (ou `--line N --position after --expect-content "<texte de la ligne N>"`) |
| Je dois inserer juste apres une ligne qui revient (`endf`, `endp`) | `--line N --expect-content "endf"` : l'ancre trouverait toutes les fins |
| Je dois remplacer une routine entiere, ou un gros bloc | `patch_file.py --op replace --anchor "<debut>" --end-anchor endp` : rien de l'ancien texte a recopier |
| Je veux savoir a quelle ligne est quoi | l'outil de lecture ou Grep, pas un script : un decoupage maison numerote faux (0x85) |
| Je dois changer un mot dans une ligne, ou un bloc | `patch_file.py --op substitute --find "..." --content "..." --expect N` |
| Je dois remplacer plusieurs points | **un** appel `patch_file.py --batch` : tout est verifie avant d'ecrire, une seule ecriture -- pas une serie d'appels, pas un script qui fait tout |
| Je dois recopier une ligne accentuee | `extract_lines.py` : le texte exact dans un fichier UTF-8 |
| Le fichier est structure (`.dhsd`/`.dhsf`/`.dhsi`) | passer par le skill dedie (le refus de `patch_file` nomme lequel : `manipulating-dhsi-screens` pour un `.dhsi`, dont `dhsi_modify.py` sait `set-attribut`, `rattacher-colonne`, `set-cle-bloc` (le traitement d'un bloc) et `ajouter-enregistrement` (une instance dans `[enregistrements]`) -- ajouter, supprimer ou deplacer un objet, un bloc ou un tableau d'un masque d'impression se fait dans l'editeur Xwin) ; dans le code propre d'un masque `.dhsf` ou `.dhsi` (`[diva]`), toutes les operations sont admises ; jamais `[diva_base]` ni un compagnon `_base` |
| Le fichier est corrompu | `verify_encoding.py` pour le diagnostic (il nomme les lignes), `convert_file.py` pour la correction : UTF-8, mojibake mele (repare sequence par sequence, `--apercu` d'abord), LF, CR en trop ; jamais `awk`, `sed` ni `file` pour verifier ([encoding-rules.md](encoding-rules.md#sous-git-bash-les-controles-shell-des-fins-de-ligne-mentent-989)) |

---

## Ce qu'il ne faut JAMAIS faire

- Edit/Write sur `.dhsp`, `.dhsq`, `.dhsd`, `.dhsf`, `.dhsi`, `.dhpt`, `.dhps` (accents + CRLF)
- **Ecrire un script Python ad-hoc** (`bytes.replace`, `.new` + `os.replace`) pour editer du DIVA -- `patch_file`/`write_file` le font deja, avec garde-fous (le hook bloque Edit/Write, PAS ces scripts)
- Pipe PowerShell direct (BOM) ; ouvrir un fichier ISO-8859-1 comme UTF-8 ; lire/ecrire en mode texte Python
- Reecrire un fichier en entier (`write_file`) quand une modif ciblee (`patch_file`) suffit
- **Restaurer/ecraser un fichier a l'aveugle** sans sauver l'etat courant d'abord : le collaborateur a pu editer en parallele dans xwin. Et la sauvegarde `.devkit.bak` est **glissante** -- chaque ecriture la remplace, donc elle ne contient qu'un seul etat -- celui d'avant la **DERNIERE** edition, ou celui d'une operation qui a echoue apres l'avoir posee (voir « Sauvegarde et fraicheur ») --, jamais celui d'avant la premiere : restaurer apres plusieurs patches ne revient pas au point de depart
- **Reecrire un fichier existant avec une empreinte relevee au moment d'ecrire** (elle decrit le fichier deja modifie), ou avec `--no-freshness-check` sans raison : c'est effacer ce qui a ete fait depuis la lecture
- **Deplacer ou renommer un source DIVA par le shell** (`mv`, `cp`, `>`, `Move-Item`, `Copy-Item`) **sans tester l'existence de la cible**. C'est aujourd'hui le seul chemin par lequel une perte de source reste possible : le hook ne matche que `Edit|Write`, jamais `Bash` ni `PowerShell`, et aucun script du devkit n'est appele. Passer par `move_file.py`, qui refuse d'ecraser par defaut. Si la cible existe, la **lire et fusionner** -- jamais ecraser. Et ne pas conclure d'une compilation verte que rien n'a ete detruit : `Erreur(s)=0` ne dit rien du code tiers efface.
- **Reutiliser des numeros de ligne** d'une lecture anterieure sans les relire juste avant un `--line`/`--line-range` -- sauf dans un `--batch`, ou tous les numeros sont resolus sur une seule lecture : c'est la voie pour plusieurs plages
- **`sed`** sur un source DIVA, meme `-i` et meme pour un motif ASCII : il passe le fichier en LF
- Oublier de verifier apres modification
