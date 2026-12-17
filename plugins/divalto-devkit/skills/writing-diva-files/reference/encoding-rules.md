# Regles d'encodage par type de fichier Divalto

## Regle universelle

**Tous les fichiers texte Divalto utilisent ISO-8859-1 (ANSI) + CRLF (`\r\n`).**

Verifie le 2026-04-08 sur les sources ERP X.13 standard.

---

## Par extension

| Extension | Encodage | Fins de ligne | Accents | Modifiable avec Edit/Write |
|-----------|----------|---------------|---------|---------------------------|
| `.dhsp` | ISO-8859-1 | CRLF | Oui (commentaires) | Non — utiliser scripts |
| `.dhsq` | ISO-8859-1 | CRLF | Oui (commentaires) | Non — utiliser scripts |
| `.dhsj` | ISO-8859-1 | CRLF | Oui (commentaires) | Non — utiliser scripts |
| `.dhpt` | ISO-8859-1 | CRLF | Oui (profil, libelles) | Non — utiliser scripts |
| `.dhps` | ISO-8859-1 | CRLF | Rarement | Non — utiliser scripts |
| `.dhsd` | ISO-8859-1 | CRLF | Oui (descriptions) | Non — utiliser scripts |
| `.dhsf` | ISO-8859-1 | CRLF | Oui (libelles ecran) | Non — utiliser scripts |
| `.dhsi` | ISO-8859-1 | CRLF | Oui (masque d'impression) | Non — fichier **structure**, skill `manipulating-dhsi-screens` (ce que sait `dhsi_modify.py` ; un objet a ajouter : editeur Xwin) |
| `.dhse` | ISO-8859-1 | CRLF | Oui | Non — utiliser scripts |
| `.dhop` | Binaire | — | — | INTERDIT |
| `.dhoq` | Binaire | — | — | INTERDIT |

> `.dhsd`, `.dhsf`, `.dhsi` sont des fichiers **structures** : ne pas les editer ligne-a-ligne ; passer par les skills dedies (`managing-diva-dictionaries` pour `.dhsd`, `manipulating-dhsf-screens` pour `.dhsf`, `manipulating-dhsi-screens` pour `.dhsi`, dans la limite de ce que sait `dhsi_modify.py`, le reste dans l'editeur Xwin). Seule exception : le code propre d'un masque (entre `[diva]` et le premier `[/diva]`), que `patch_file.py` modifie sans override.

---

## Caracteres ISO-8859-1 courants dans les fichiers Divalto

| Caractere | Hex ISO-8859-1 | Description |
|-----------|----------------|-------------|
| e accent aigu | `\xe9` | Tres frequent (developpement, reference, genere) |
| e accent grave | `\xe8` | Frequent (requete, modele) |
| a accent grave | `\xe0` | Courant (deja, la) |
| c cedille | `\xe7` | Courant (francais) |
| u accent grave | `\xf9` | Occasionnel |

---

## Verification

**Voie unique : `verify_encoding.py`.** C'est lui qui porte le verdict, et il controle plus
que l'encodage :

```bash
py writing-diva-files/scripts/verify_encoding.py --path fichier.dhsp
```

| Controle | Pourquoi |
|---|---|
| Encodage ISO-8859-1 (pas UTF-8) | les accents deviennent illisibles pour le compilateur |
| Fins de ligne CRLF, ni LF nu ni CR isole | XWin attend du CRLF. Le JSON en donne les comptes (`line_counts` : CRLF, LF nus, CR isoles), le message les lignes fautives |
| CRLF final present | son absence provoque l'**Erreur 135** a la compilation |
| Pas de BOM UTF-8 | 3 octets parasites en tete de fichier |
| **Aucune sequence UTF-8 residuelle** | signature d'un **mojibake** (Latin-1 double-encode) : le fichier decode en ISO-8859-1 sans erreur mais le contenu est corrompu. Le message nomme les lignes ; `convert_file.py` le repare sequence par sequence (`--apercu` d'abord) |
| **Aucune ligne physique > 251 caracteres** (sauf `.dhpt`) | XWin refuse d'**OUVRIR** le source (pas seulement de le compiler) |

`valid: false` + exit 1 des qu'un controle echoue. Les scripts d'ecriture du skill
(`write_file.py`, `patch_file.py`) appliquent les memes regles **avant** d'ecrire
(refus, cible intacte). `write_file.py`, `patch_file.py` et `convert_file.py`
re-verifient **apres** et rendent un champ `verified` qui signifie la meme chose que
ce `valid` -- regle des 251 comprise. `write_file.py` relit en outre le fichier et le
compare, octet pour octet, a ce qu'il voulait ecrire : jusqu'au 2026-09-29, il rendait
`"encoding": "iso-8859-1"` et `"line_endings": "CRLF"` ecrits en dur, vrais par
construction meme quand l'ecriture avait produit autre chose.

> **Un nom, un sens -- `transport_fidele` n'est pas `verified`.** `move_file.py` ne
> touche pas au contenu : il compare l'**empreinte SHA-256** de la destination a celle
> de la source. Il repond a la question du **transport** (les memes octets sont-ils
> arrives ?), pas a celle de la **validite** (le fichier est-il conforme aux controles
> du tableau ci-dessus ?). Les deux sont independants, et la difference se mesure : un
> `.dhsp` deja en UTF-8 + LF deplace sort en `transport_fidele: true` -- le transport
> est bien fidele, il transporte fidelement un fichier que `verify_encoding.py` refuse.
> Le champ s'est appele `verifie` jusqu'au 2026-09-28 ; sous cette orthographe, rien ne
> signalait au lecteur qu'il ne repondait pas a la meme question que `verified`.
> Apres un deplacement, la validite se demande a `verify_encoding.py --path <dest>`.

> `file --mime-encoding` (outil Unix) est **absent d'un poste Windows/PowerShell nu** et ne
> detecte ni le mojibake residuel, ni la limite des 251 caracteres, ni l'absence de CRLF
> final : il declarerait conformes des fichiers que XWin refuse. Ne pas s'en servir comme
> verdict.

### Un decodage qui echoue ne dit pas l'encodage (#852)

cp1252 decode 251 des 256 valeurs d'octet, Latin-1 les 256 : qu'un `decode('utf-8')` echoue ne
fait pas d'un fichier un fichier Latin-1, et qu'un decodage reussisse ne prouve rien. Le
`encoding` de `verify_encoding.py` vaut `iso-8859-1` des que le fichier n'est pas de l'UTF-8
valide : c'est une exclusion. Ce qui renseigne, ce sont les lignes que ses messages nomment.

Un meme fichier peut meler les deux -- le standard X.13 en livre un : `wmee476.dhsf`, lignes 391
et 396, ou un « o circonflexe » enregistre en UTF-8 voisine un « e aigu » Latin-1. Et les memes
octets se corrigent **en sens inverse selon la cible** :

| Fichier | Ce qui est faux | Correction |
|---|---|---|
| source DIVA (ISO-8859-1) | les sequences UTF-8 | chaque sequence redevient son octet : `convert_file.py`, sequence par sequence, `--apercu` pour voir les lignes d'abord |
| markdown (UTF-8 : RETEX, catalogue) | l'octet Latin-1 isole | l'octet devient sa forme UTF-8 -- pas dans ce skill : `convert_file.py` refuse tout fichier qui n'est pas un source DIVA, et ne le touche pas |

Jamais de re-encodage global : sur un fichier qui porte 7 accents UTF-8 justes et un octet
isole, il abime les 7 pour reparer le huitieme. Ne se reparent pas, et se ressaisissent : un
U+FFFD (`EF BF BD`), dont le caractere d'origine est perdu, et un caractere hors Latin-1
enregistre en UTF-8 (apostrophe typographique, « oe »), qu'aucun octet Latin-1 ne remplace --
`verify_encoding.py` les signale l'un et l'autre, avec leurs lignes. Une sequence qui reste apres
une reparation signe un texte encode deux fois : une seconde passe la defait. Limite connue : un
vrai Latin-1 rare peut former une sequence UTF-8 valide (un « a grave » suivi d'une espace
insecable et d'un guillemet « ») et etre refuse -- aucun cas dans les 10 393 sources du standard,
et rien n'est jamais modifie en silence : le fichier est signale, pas reecrit.

### Sous Git Bash, les controles shell des fins de ligne mentent (#989)

Mesure sur Git pour Windows (`file` 5.47), avec un fichier 100 % CRLF et le meme fichier suivi de
45 lignes en LF :

| Commande | Ce qu'elle repond | Pourquoi |
|---|---|---|
| `awk '!/\r$/' f \| wc -l` | **toutes** les lignes « sans CR » (1 090 sur 1 090 d'un fichier 100 % CRLF) | `awk` retire le CR a la lecture |
| `sed -n 'X,Yp' f \| cat -A` | aucun `^M`, meme sur des lignes CRLF | `sed` retire le CR (`cat -A f` seul les montre) ; c'est aussi lui qui passe un fichier en LF quand il ecrit ([safe-methods.md](safe-methods.md#pieges-windows-causes-recurrentes-de-corruption)) |
| `file f` | « with CRLF line terminators » sur un fichier mixte dont les LF sont apres le 65 536e octet | il n'examine que les 64 premiers Kio (`file --help` : « 65536 max bytes to scan for encoding ») ; 535 des 10 393 sources du standard X.13 depassent cette taille |

Aucune de ces commandes ne conclut. Le verdict est `verify_encoding.py` : il lit le fichier en
binaire, compte les CRLF, les LF nus et les CR isoles (`line_counts`) et nomme les lignes
fautives. Un CR en trop devant une fin de ligne (`CR CR LF`, ce qu'ecrit `sed -b 's/$/\r/'` sur un
fichier deja en CRLF) est un defaut : `convert_file.py` le retire, la ligne garde sa place.

> Pieges Windows recurrents (Edit/Write, pipe PowerShell -> BOM, Python mode texte -> LF, pas de CRLF final -> Erreur 135) : voir [safe-methods.md](safe-methods.md#pieges-windows-causes-recurrentes-de-corruption).

## La ligne source DIVA -- 251 caracteres, et comment on les compte

**La limite est celle de l'EDITEUR, pas du compilateur.** Mesure : une ligne portee a
**347 caracteres compile sans erreur**, et XWin refuse ensuite d'ouvrir le fichier avec
« une ligne depasse 251 caracteres ». Un source non ouvrable est plus penalisant qu'une
erreur de compilation : elle, au moins, se voit tout de suite.

> **Corollaire, et c'est le piege** : `Erreur(s)=0` ne prouve rien sur ce point. Une
> compilation verte est exactement ce qu'on obtient juste avant de ne plus pouvoir ouvrir
> le fichier.

**La limite porte sur la ligne PHYSIQUE.** Une ligne logique coupee par le caractere de
continuation compte comme plusieurs lignes physiques, chacune devant rester sous la
limite -- c'est precisement pourquoi couper repare.

**Elle ne vaut pas pour un `.dhpt`** (fichier projet) : le standard livre une ligne
`filtres="??pp*;??pc*;..."` de **282 caracteres** dans `divalto modules communs.dhpt`, et ce
fichier fonctionne. `verify_encoding.py`, `write_file.py`, `patch_file.py` et
`convert_file.py` ne l'appliquent donc pas a un `.dhpt` -- meme portee que la regle S12 du
linter. Ils l'appliquent aux autres types.

### Le comptage : caracteres bruts

| Regle | Detail |
|---|---|
| **Une tabulation = 1 caractere** | pas 4, pas 8. C'est l'octet qui compte, pas le rendu. |
| **Pas de `expandtabs`** | mesurer le rendu visuel surestime, et fait corriger des lignes qui n'ont rien. |
| **Fin de ligne exclue** | on compte `len(ligne)` apres avoir retire le `\r\n`. |

C'est ce que font les trois implementations du devkit -- `lint_diva.py` (S12),
`verify_encoding.py` et `patch_file.py`. Une mesure faite avec `expandtabs(4)` sur le
meme fichier annonce des depassements qui n'existent pas.

### Le caractere de continuation : `\`

```diva
If PingReceive('ZECHANGE', MZ) <> 0 Or \
   PingReceive('ZOOMPAR', G7.ZOOMPAR) <> 0
    ZOOM.Ok = 'N'
    PReturn
EndIf
```

**Mesure (2026-09-25) : cette forme compile sans erreur.** Le `\` fonctionne donc **aussi
dans un `If`**, qui est pourtant le cas le plus frequent de ligne longue. La documentation
Divalto (page « Presentation du source ») pose la regle sans restriction de contexte : une
instruction se continue sur la ligne suivante en terminant la ligne par `\`. Le standard
livre le confirme : plus d'un millier de `If` / `ElsIf` y sont coupes par `\`, le plus
souvent sur un `And` ou un `Or`, avec ou sans commentaire `;` apres le `\`.

Contextes attestes au standard : condition (`If`, `ElsIf`, `Case`, `Loop`), affectation et
concatenation, appel de fonction et `FReturn`, signature d'une fonction, `Const`, requete d'un
RecordSql. Aucun `Define` n'y est coupe : la forme n'est pas attestee.

> **`_` n'est pas un caractere de continuation DIVA** : la documentation ne connait que `\`.
> Sur un `If` coupe par un vrai `\` qui ne compile pas, la coupure n'est pas en cause (la
> forme compile, et le standard l'emploie) : chercher la cause dans le contenu de la
> condition.

### On ne signale que ce qu'on a introduit

Un fichier existant peut legitimement porter des lignes qu'on n'ecrirait pas soi-meme.
Appliquer un controle de forme a des lignes **non modifiees** produit du bruit sur du code
dont on n'est pas responsable, et noie le seul constat qui compte.

`patch_file.py` applique deja cette doctrine, et refuse un depassement que le patch
**introduit** : une ligne de plus de 251 caracteres qu'il ecrirait, jugee ligne a ligne sur
ce qu'il reecrit -- pas sur un compte de tout le fichier, qui laissait raccourcir une ligne
trop longue ici pour en ecrire une nouvelle la. Chaque ligne trop longue que la modification
ecrit doit correspondre a une ancienne ligne trop longue **distincte** de la meme modification :
la meme, reprise telle quelle, ou celle du meme rang -- modifiee en place, par `replace` comme
par `substitute`, sans ajouter ni retirer de ligne dans la meme modification. Une ancienne
ligne ne justifie qu'une nouvelle ligne, et l'ordre des lignes ne change pas le verdict. Ainsi
justifiee, la ligne reste signalee (`preexisting_issues`), pas refusee ; sinon, refus. Dans une
modification qui ajoute ou retire des lignes, une ligne trop longue n'est admise que reprise
telle quelle : pour la modifier, la modifier seule, puis ajouter la ligne. Le mojibake suit la
meme regle. Une « modification », ici, ce sont les lignes reecrites d'un seul tenant : une plage
visee par numero, la ligne d'une ancre, ou les lignes d'une occurrence de `substitute` (les
occurrences qui partagent une ligne n'en font qu'une) ; une entree de lot peut en compter
plusieurs.
`verify_encoding.py`, lui, signale **tous** les depassements --
c'est volontaire : c'est un outil de diagnostic sur un fichier entier, pas un controle de
patch.
