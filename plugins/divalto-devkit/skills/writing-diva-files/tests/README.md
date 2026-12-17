# Tests — `writing-diva-files`

Tests **exécutables** des scripts du skill. **Aucun poste Divalto requis** : tout se joue
sur des fichiers temporaires, hors du dépôt.

Ce skill garde l'écriture des sources DIVA : ses garde-fous protègent contre la **perte** et
la **corruption** de données. Ils avaient jusqu'ici zéro couverture exécutable — chacun des
défauts ci-dessous a réellement été livré avant d'être corrigé.

## Lancer

```
py writing-diva-files/tests/run_all.py
```

…ou une suite à la fois :

```
py writing-diva-files/tests/test_encoding_guards.py
py writing-diva-files/tests/test_patch_file.py
py writing-diva-files/tests/test_add_zoom_constant.py
```

Exit `0` = tous les comportements attendus ; exit `1` = au moins un écart.

| Suite | Couvre |
|---|---|
| `test_encoding_guards.py` | La chaîne `write_file` / `verify_encoding` / `convert_file` : décodage stdin, refus du mojibake, BOM, extensions reconnues, règle des 251, CRLF final, réparation d'un mojibake franc **et** d'un mojibake mêlé (séquence par séquence, le Latin-1 juste ne bouge pas) |
| `test_diagnostic_encodage.py` | Diagnostiquer par la mesure (#852, #989) : le vérificateur nomme les lignes d'un mojibake, compte les fins de ligne (`line_counts`) et nomme les LF nus, refuse le CR en trop (`CR CR LF`) ; la page dit que `awk`, `sed` et `file` mentent sous Git Bash ; `convert_file` répare un source mêlé avec `--apercu` d'abord, ne répare pas un caractère déjà perdu (U+FFFD), ne convertit ni ne répare un fichier qui n'est pas un source DIVA (un RETEX en UTF-8 reste intact), retire le CR en trop (et `write_file` aussi) ; `patch_file` refuse d'ajouter un CR isolé ; le JSON d'un fichier vide a la forme des autres |
| `test_patch_file.py` | Les garde-fous d'édition : `--expect-content` et sa **portée**, ancre unique, refus du contenu non encodable, `verified` = `valid`, restauration depuis la sauvegarde (déclenchée par un pilote : voir plus bas), fichiers structurés |
| `test_add_zoom_constant.py` | Le data-loss : cible intacte sur contenu non encodable, `--dry-run` qui valide, backup, CRLF final ; deuxieme zoom : la copie specifique gardee porte les deux constantes et refuse le numero deja pris, une recopie depuis le standard perd la premiere et l'accepte une seconde fois -- d'ou la consigne du `SKILL.md` (ne creer la copie que si elle n'existe pas encore), verifiee |
| `test_relecture_ecriture.py` | Les ecrivains relisent leur effet : `write_file` (champs mesures, `verified`), `add_zoom_constant` (`success` deduit du fichier relu), `convert_file` (regle des 251 dans `verified`), `move_file` (`octets` de la destination) ; et les copies intra-skill de la detection sont les memes |
| `test_sauvegarde_outil.py` | La sauvegarde du devkit a un nom a elle (`<fichier>.devkit.bak`) : une copie `.bak` faite a la main n'est jamais touchee, par aucun des cinq scripts qui sauvegardent ; `backup_replaced` ; un patch sans effet ne touche a aucune sauvegarde ; restaurer une sauvegarde ne la detruit plus |
| `test_controle_fraicheur.py` | Reecrire un fichier existant exige l'empreinte de sa lecture (`--expect-sha256`) : refus si le fichier a change depuis, refus sans empreinte, renoncement explicite ; `verify_encoding` rend l'empreinte |
| `test_substitution_lot.py` | Changer un texte (`--op substitute`) et plusieurs modifications en une ecriture (`--batch`) ; `replace` par ancre refuse sur des lignes differentes ; refus de U+FFFD avec sa vraie cause ; `extract_lines.py` ; substitution dans le code propre d'un masque `.dhsf` ; ce que l'ecriture introduirait, controle avant la sauvegarde et des l'apercu |
| `test_move_file_echec.py` | `move_file --force` quand le transport ne peut pas aller au bout : source ou cible en lecture seule refusees avant de toucher a la cible ou a sa sauvegarde, relance sans perte ; source tenue ouverte (la cible ecrite, puis la suppression de la source echoue) : cible remise dans son etat d'avant, et le message le dit ; temoins : une source en lecture seule se renomme vers un nom libre, et se copie (`--copy`) |
| `test_ecriture_cible_protegee.py` | `write_file` et `convert_file` sur un fichier en lecture seule ou cache : refus avant la sauvegarde (exit 1, message, pas de trace Python ; `convert_file` en JSON), fichier et ancienne sauvegarde intacts ; temoin : l'apercu de `convert_file` reste permis |
| `test_geste_edition.py` | Inserer juste apres une ligne qui revient (`insert --line N --expect-content`, obligatoire) ; remplacer ou supprimer un bloc entre deux reperes (`--end-anchor`, fin manquee refusee) ; numerotation sur LF (0x85 et CR nu restent dans leur ligne, `extract_lines.py` compris) ; la regle « pas de script maison », lecture comprise, et le recours au collaborateur dans xwin ; le masque imprimante `.dhsi` traite comme le `.dhsf` (le code `[diva]` s'edite, `[diva_base]` jamais et son refus dit comment surcharger, le reste dans xwin), et la place prevue pour `manipulating-dhsi-screens` |

---

## Ce que chaque garde protège

| Défaut réellement livré | Garde |
|---|---|
| `write_file --stdin` décodait stdin avec l'encodage console → **mojibake silencieux**, et rapportait `iso-8859-1` à tort | `[#287/#305/#309]` |
| `patch_file --stdin` : idem sur un `.dhsp` Latin-1 | `[#312]` |
| Un BOM UTF-8 se collait en tête du contenu pipé depuis PowerShell | `[#262]` |
| Les guillemets d'un `--content` étaient absorbés par PowerShell → syntaxe DIVA invalide | `[#314]` |
| `verify_encoding` rejetait `.dhsi` (faux positif) | `[#285]` |
| `verify_encoding` invalidait un fichier sain pour son extension (`.txt`) ou un suffixe de travail (`.new`, `.tmp`) ; le suffixe est juge sur l'extension qui precede, que l'avertissement nomme (un `.dhop.new` reste un binaire) | `[#826]` |
| Une ligne > 251 caractères empêche XWin d'**ouvrir** le source | `[#277]` |
| Des numéros de ligne périmés écrasaient le mauvais bloc, sans erreur | `[#303]` `[#263]` |
| `--op delete` refusait `--line` alors que l'usage l'annonçait | `[#313]` |
| Une ancre présente 2 fois patchait au hasard | `[#288]` |
| `patch_file` **tronquait** la cible avant d'encoder → fichier vidé sur un caractère hors Latin-1 | `P1` |
| `add_zoom_constant` faisait de même, **sans backup**, et son `--dry-run` ne validait rien | — |
| `patch_file` écrivait du mojibake en rapportant `verified: true` | — |
| `verified` ignorait la règle des 251 et le mojibake → certifiait des fichiers invalides | — |
| `--expect-content` était **accepté puis ignoré** hors de sa portée (`insert`, `--anchor`) | — |
| La restauration depuis le `.bak` rendait le source **caché** et non réinscriptible | — |
| Le message annonçait « fichier restauré » même avec `--no-backup`, où rien n'est restauré | — |
| `write_file` écrasait quand le `.bak` échouait (filet perdu, exit 0) | — |
| `convert_file` répondait `verified: true` sur un mojibake mêlé qu'il ne réparait pas -- il le répare désormais | — |
| `verify_encoding` disait un compte de séquences sans aucune ligne (son `encoding` reste une exclusion -- « pas de l'UTF-8 valide » --, désormais écrite comme telle) | `[#852]` |
| `verify_encoding` déclarait valide un source portant, en UTF-8, un caractère hors Latin-1 (apostrophe typographique, « œ ») ; `convert_file` le certifiait | — |
| `convert_file` sortait en trace Python, sans JSON, sur un fichier UTF-8 portant un caractère hors Latin-1 (un U+FFFD) | — |
| `verify_encoding` disait « fins de ligne mixtes » sans compte ni ligne, et déclarait valide un `CR CR LF` | `[#989]` |
| `write_file` et `convert_file` changeaient le CR en trop d'un `CR CR LF` en ligne vide, décalant toutes les lignes suivantes | — |
| Les cinq scripts qui sauvegardent détruisaient la copie `.bak` faite à la main par le collaborateur, avec la même sortie que s'il n'y en avait pas | `[#995]` |
| `write_file` réécrivait un fichier par-dessus un ajout fait dans l'éditeur depuis la lecture, exit 0 | `[#816]` |
| Restaurer une sauvegarde avec `move_file --force` la détruisait : la source était la sauvegarde que le script posait pour la cible -- bon état perdu, exit 0, transport annoncé fidèle | — |
| `move_file --force` sur une source en lecture seule écrasait la cible, puis sortait « Erreur » sans le dire ; la relance remplaçait la sauvegarde qui seule portait l'ancien contenu (même chose avec une source tenue ouverte) | — |
| `write_file`, `convert_file` et `move_file --force` sur un fichier en lecture seule ou caché remplaçaient la sauvegarde, puis échouaient (trace Python ou « Erreur ») | — |
| `replace --anchor --expect 12` remplaçait 12 lignes **différentes** par la même, avec un succès vérifié | `[#912]` |
| Sans geste pour changer un texte ni pour plusieurs modifications, le partenaire sortait du skill (script maison, `sed`) et les fichiers passaient en LF | `[#560]` `[#743]` `[#985]` |
| Une série d'appels laissait le fichier à moitié modifié au premier refus, et la sauvegarde n'était plus l'original | `[#964]` `[#1030]` |
| Un texte recopié depuis l'affichage (U+FFFD) était refusé pour « numéros périmés », et l'aperçu annonçait un succès | `[#1029]` |
| Un patch refusé pour une ligne > 251 remplaçait d'abord la sauvegarde précédente ; l'aperçu ne contrôlait ni cette limite ni l'encodage | — |
| Une ancre regex invalide sortait en trace Python ; une cible en lecture seule aussi, après avoir remplacé la sauvegarde ; une cible cachée était impatchable | — |
| Un patch qui raccourcissait une ligne > 251 pouvait en écrire une autre, annoncée « préexistante » ; une opération sans effet vidait un fichier d'une seule ligne vide ; `--expect` et `--position` donnés là où ils n'agissent pas étaient ignorés | — |

## Un principe

Un test qui ne tomberait pas en panne sur le code d'avant ne garde rien. Les cas ci-dessus
ont tous été construits **à partir du défaut observé**, puis vérifiés contre le comportement
corrigé — et pour les plus graves, rejoués contre la version précédente.

## Une nuance de conception

`patch_file` ne répond que de ce qu'il **écrit** : un défaut **préexistant** ailleurs dans le
fichier n'empêche pas le patch (sinon réparer un fichier corrompu deviendrait impossible —
or c'est justement la voie que recommande `convert_file`). Il est alors signalé dans
`preexisting_issues`, et `verified` reste `false` tant que le fichier n'est pas propre.

## `test_move_file.py` -- le dernier chemin de perte de source

| Cas | Ce qu'il rejoue |
|---|---|
| 1 a 1d | Renommage vers une cible libre : accepte, memes octets, source disparue, comparaison d'empreinte rapportee dans `transport_fidele`. |
| 2 a 2e | **Cible occupee : REFUS.** La cible est intacte octet pour octet, la source est toujours la, et le message dit de **fusionner** -- pas seulement « existe deja ». |
| 3 a 3c | `--force` ecrase, mais sauve d'abord en `.devkit.bak`. |
| 4 a 4c | `--copy` cree le repertoire parent et laisse la source en place. |
| **5, 6** | **Temoins.** Le script etant NEUF, il n'y a pas de code d'avant a faire tomber : ces deux cas rejouent le geste fautif (`shutil.move` nu, ce que fait un `mv`) et exigent qu'il **detruise** la cible -- et que le contenu du collegue ait bien disparu. Sans eux, une suite verte ne prouverait pas que le script apporte quoi que ce soit. |
| 7 | Source absente : code 1 et message clair, pas de trace interne. |
| 8 | La sortie JSON est decodable en UTF-8 sur un poste en cp1252. |
| **9 a 11b** | **Un nom, un sens.** Le champ s'appelait `verifie` ; deux autres scripts du skill rendent `verified` et repondent a une **autre** question. Les cas 9/9b exigent que l'ancienne orthographe ait disparu de la sortie et que `transport_fidele` la remplace ; 11/11b ancrent la distinction dans `SKILL.md` et `reference/encoding-rules.md`. |
| **10, 10b** | **Le temoin qui separe les deux questions.** Un `.dhsp` en UTF-8 + LF -- deja invalide -- est transporte **fidelement** (`transport_fidele: true`, exit 0), et le **meme** fichier est declare `valid: false` par `verify_encoding.py`. C'est cette mesure qui rend le renommage necessaire plutot que cosmetique : sous le nom `verifie`, cette sortie se lisait « fichier verifie ». Le cas 10b **doit survivre** aux deux etats -- il interroge `verify_encoding.py`, qui n'a pas change ; c'est sa stabilite qui fait de lui un temoin. |
| 12, 12b | **Rien de non reproduit.** Ni `SKILL.md` ni `move_file.py` ne racontent plus le cout qu'un partenaire a mesure (lignes et procedures detruites, defaut vu un mois plus tard), que rien ici ne reproduit ; le mecanisme reste ecrit : le nom canonique qu'impose l'`Erreur 105`, deja pris, ecrase par un renommage. Le cas 12 tombe sur les versions d'avant des deux fichiers. |

> **Tombe sur le code d'avant** : 8 cas sur 29 (1d, 1e, 1g, 9, 9b, 10, 11, 11b), verifie par
> restauration des versions `HEAD` de `move_file.py`, `SKILL.md` et `reference/encoding-rules.md`,
> puis restauration du code neuf prouvee par empreinte SHA-256. Les 21 autres decrivent des
> comportements que le renommage ne touche pas (refus, `.bak`, `--copy`, temoins du `mv` nu) :
> ils gardent l'acquis, pas le changement.

## `test_ligne_251.py` -- comptage brut et enonce unique

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 | Une ligne de 260 caracteres est bien signalee par `verify_encoding.py`. | comportement |
| **2, 3** | 250 caracteres **bruts** avec 60 tabulations ne sont pas signales, et le **temoin** verifie que ce meme fixture depasse 251 en rendu `expandtabs(4)`. C'est la mesure qui distingue les deux lectures. | comportement |
| 4 a 7b | La page porte la section unique, dit `tabulation = 1`, interdit `expandtabs`, attribue la limite a l'**editeur** avec la mesure a 347 caracteres, nomme `\`, ecarte `_`, et enonce la doctrine d'imputation. | ancrage |
| **6d, 6e** | La page cite la documentation (« Presentation du source ») et les contextes ou le standard coupe une ligne par `\` ; sur un `If` coupe par un vrai `\`, chercher dans la condition, et les messages d'`Erreur 37` rapportes par des partenaires, non reproduits, ne s'ecrivent plus. | ancrage |
| **8 a 8e** | `write_file.py` **refuse** une ligne trop longue : exit 1, rien d'ecrit, ligne fautive nommee. La borne est exacte (251 passe, 252 non), le refus tombe **avant le backup** (fichier existant intact, pas de sauvegarde), et le comptage reste brut a l'ecriture aussi. | comportement |
| **9 a 9e** | **La limite ne vaut pas pour un `.dhpt`** : le standard en livre un avec une ligne `filtres=` de 282 caracteres, qui fonctionne. `verify_encoding` le declare valide, `write_file` l'ecrit, `patch_file` y ajoute une ligne longue, `convert_file` le convertit -- tous sans reserve ; ils le declaraient invalide ou le refusaient. La meme ligne dans un `.dhsp` reste refusee. | comportement ; 9e garde |

> **Le trou que ces cas ferment.** Les cas 1 a 7b regardaient `verify_encoding.py`, qui **diagnostique** un fichier existant, et la page. Aucun ne regardait le script qui **ecrit** : mesure du 2026-09-28, `write_file.py` acceptait **308 caracteres, exit 0, sans un mot**, et produisait donc un source que XWin refuse d'ouvrir. La page allait plus loin qu'elle ne pouvait : elle lui attribuait les memes controles qu'a `patch_file.py` **et** un champ `verified` qu'il ne rendait pas (il le rend depuis le 2026-09-29, par relecture : voir `test_relecture_ecriture.py`). Le critere est **absolu** ici -- `write_file` ecrit le fichier entier, chaque ligne est de son fait -- la ou `patch_file.py` le traite en cumulatif, n'imputant que ce que le patch introduit.

> **Tombe sur le code d'avant** : 4 cas sur 6 (8, 8b, 8c/252, 8d), verifie par restauration de la version `HEAD` de `write_file.py` et comparaison d'empreinte SHA-256. Les deux autres affirment une **acceptation** (251 et la ligne riche en tabulations), que les deux versions rendent -- ils gardent la borne, pas le refus. Les cas 9 a 9d tombent
> sur la version precedente du skill (les quatre scripts appliquaient la limite au `.dhpt`) ; 9e
> passe dans les deux etats : la limite reste due aux sources.

> **Et une collision de fixtures rencontree en les ecrivant** : les nouveaux cas reutilisaient `long.dhsp` et `tabs.dhsp`, deja crees par les cas 1 et 2 dans le meme repertoire temporaire. Le cas 8e **affirmait une existence** et passait donc grace au fichier du voisin. Prefixes en `w_`.

> **Un piege rencontre en ecrivant ces cas, et qui vaut d'etre garde** : le cas 2 filtrait
> d'abord la chaine `"251"` dans la sortie brute du script. Le repertoire temporaire
> s'appelait `ligne251_...` : le filtre se declenchait sur le **chemin**. Un test qui
> cherche un nombre dans une sortie entiere trouve le nombre partout. Il lit maintenant le
> champ `issues`.

## `test_relecture_ecriture.py` -- les ecrivains relisent leur effet

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| W1 a W2 | `write_file` nominal : `verified: true`, et `encoding` **mesure** -- `us-ascii` sans accent, `iso-8859-1` avec. Le litteral `iso-8859-1` repondait la meme chose dans les deux cas. | comportement |
| W3 a W5 | L'ecriture est faite **mentir** (UTF-8, troncature sur une fin de ligne, LF) : `verified: false`, exit 1, l'ecart est nomme -- sur stderr aussi. | comportement |
| W6 a W8 | Les controles qui ne peuvent echouer qu'a la relecture (le contenu est valide avant l'ecriture) : ligne physique > 251, BOM, mojibake mele. Chacun cherche **son** ecart : la fidelite a l'intention est rompue aussi, et suffirait seule a rendre le verdict faux. | comportement |
| W9, W9b | Le CRLF final retire a la relecture : l'**Erreur 135** est dite POUR ELLE-MEME. La fidelite a l'intention la couvrait deja -- retirer ce controle laissait donc la suite verte, alors que le partenaire perdait la phrase qui nomme l'erreur du compilateur. | comportement |
| A1, A2, A2b | `add_zoom_constant` : `success` se deduit du fichier relu. Une ecriture alteree rendait `success: true`, exit 0, sans la constante sur le disque. | comportement |
| K1, K1b, K2, K3 | `convert_file` : une ligne > 251 caracteres rend `verified: false` (avec ou sans conversion), comme le `valid` de `verify_encoding.py` ; un fichier propre reste `verified: true`. | comportement |
| M1, M1b | `move_file` : sur un transport infidele, `octets` decrit la **destination** relue. Il valait la taille de la source, prise avant le transport. | comportement |
| X1, X2 | Les copies intra-skill de la detection (`detect_encoding`, `detect_line_endings`, compte du mojibake) ont le **meme arbre syntaxique** que `verify_encoding.py`, variables locales renommees (les copies de `patch_file` et `convert_file` ecrivent `total` la ou l'original ecrit `L`). | miroir |
| D1, D2 | La page nomme `verified` et `issues` dans la sortie de `write_file`, et ne dit plus qu'il n'en rend pas. | ancrage |

**Comment on fait mentir l'ecriture sans rien presupposer du script** : un pilote remplace
`open` (ou `shutil.copy2` / `shutil.move`) pendant l'execution, par `runpy`. Le meme pilote
tourne donc contre le code d'avant et contre le code corrige -- un detournement qui visait une
fonction interne n'aurait existe que dans la version corrigee, et le cas serait tombe sur
l'ancienne pour une mauvaise raison.

**Tombe sur le code d'avant** : 18 cas (W1, W1b, W2, W3, W4, W4b, W5, W6, W7, W8, A2, K1, K2,
M1b, X1 x2, D1, D2), verifie par une copie de l'etat de depart. Les 10 gardes (W1c, W3b, A1,
A2b, K1b, K3, M1, X2 x3) passent dans les deux etats : elles verifient que le pilote fabrique
bien le defaut qu'il annonce, et que le chemin nominal n'a pas bouge.

**W9/W9b, ajoutes apres coup** : ils tombent sur le code d'avant pour la meme raison que les
autres (le script ne relisait rien), et ils tombent aussi sur la version corrigee des que le
controle du CRLF final sort de la relecture -- ce que la fidelite seule ne montrait pas.

## `test_sauvegarde_outil.py` -- la copie du collaborateur n'est jamais touchee

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 a 1d | **#995, commande exacte de l'issue** : `x.dhsp` et une copie `x.dhsp.bak` faite a la main ; `patch_file --op insert --line 1`. La copie est intacte, la sauvegarde du devkit est `x.dhsp.devkit.bak` (etat d'avant, cachee sous Windows) et le JSON la nomme. | comportement ; 1d garde |
| 2a a 2e | La meme situation avec les quatre autres scripts qui sauvegardent : `write_file` (avec l'empreinte de sa lecture), `convert_file`, `move_file --force`, `add_zoom_constant` ; la sauvegarde de `write_file` reste cachee. | comportement ; 2e garde |
| 3a a 3e | La sortie dit si une sauvegarde du devkit existait : `backup_replaced` faux a la premiere ecriture, vrai a la seconde, pour chacun des cinq scripts ; la sauvegarde est glissante. | comportement |
| 4, 4b | Un `replace` qui remet le meme texte n'ecrit rien et ne touche a aucune sauvegarde ; le meme texte en fins de ligne LF, lui, est reecrit en CRLF (des octets changent). | comportement ; 4b garde |
| 5, 5b | `SKILL.md` nomme `<fichier>.devkit.bak` et dit que la copie du collaborateur n'est jamais touchee ; `safe-methods.md` dit ce que deviennent les `.bak` des versions precedentes. | ancrage |
| 6 a 6h | **Restaurer une sauvegarde du devkit** avec `move_file` : la source etait la sauvegarde que le script posait pour la cible, `--force` la detruisait avant le transport (bon etat perdu, exit 0). Refus en deux etapes -- avec `--force`, en casse differente, en `--copy`, sans `--force` (le refus generique conseillait `--force`), source en nom long et cible en nom court (avec et sans `--force`), et source par un chemin reseau vers le meme fichier (la garde par l'effet remet ses octets) ; le refus attendu est celui-la, pas une trace Python. Cas 6i : un `--force` ordinaire pendant lequel l'editeur enregistre la source (rejoue par un pilote) -- la garde ne reecrit pas les anciens octets, elle refuse et l'enregistrement est garde. La marche a suivre en deux temps garde l'etat actuel et restaure le bon etat, visible et reinscriptible ; la page donne les deux commandes. | comportement, ancrage |

**Tombe sur le code d'avant** : les 28 cas. Trois sont des gardes -- 1d, 2e, 4b : rejoues contre
la version precedente avec le seul nom de sauvegarde ramene a `.bak`, 1d et 4b passent (elle
cachait deja ses sauvegardes et reecrivait deja les fins de ligne LF), et 2e n'y tombe que faute
de l'option d'empreinte. Les cas 6g et 6h sont sans objet sur un poste sans nom court (8.3) ou
sans partage administratif accessible : ils le disent.

## `test_controle_fraicheur.py` -- reecrire exige l'empreinte de la lecture

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1, 1b | **#816** : lecture, ajout dans l'editeur, puis reecriture. La commande de l'issue, inchangee, ne reecrit plus par-dessus l'ajout ; avec l'empreinte de la lecture, le changement est vu et dit. Rien ecrit, aucune sauvegarde. | comportement |
| 2 a 2c | **Le controle est obligatoire** : sans empreinte, meme un fichier inchange n'est pas reecrit (exit 1), et le refus dit comment faire ; `--no-backup` n'en dispense pas. | comportement |
| 3 a 3e | L'empreinte juste : la reecriture passe, la sortie rend le `sha256` du fichier ecrit, qui enchaine l'ecriture suivante ; la forme majuscule de `Get-FileHash` et une empreinte copiee avec des espaces sont acceptees. | comportement |
| 4, 4b | `--no-freshness-check` reecrit sciemment, avec sauvegarde ; avec `--expect-sha256` en meme temps : erreur d'usage. | comportement, garde |
| 5 a 5d | Les refus ne touchent a rien : empreinte perimee (la sauvegarde precedente du devkit reste intacte), empreinte mal formee, fichier supprime depuis sa lecture ; creer un fichier ne demande aucune empreinte. | comportement, gardes |
| 6 | `verify_encoding` rend le `sha256` des octets : source, objet binaire, fichier vide. | comportement |
| 7 | `patch_file` n'est pas concerne : il relit le fichier au moment d'ecrire, et garde l'ajout fait dans l'editeur. | garde |
| 8, 8b | La ligne de `write_file` dans `SKILL.md` nomme `--expect-sha256` et `sha256`, et la page dit de relever l'empreinte au moment de la lecture. | ancrage |

**Tombe sur le code d'avant** : 18 cas sur 22. Les 4 gardes (4b, 5b, 5d, 7) passent dans les
deux etats : erreurs d'usage, creation d'un fichier, `patch_file` -- ce que le controle ne doit
pas changer.

## `test_substitution_lot.py` -- changer un texte, plusieurs modifications en une ecriture

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1, 1b | **#560** : un bloc de deux lignes accentuees, repere par son texte (`--find-file`), remplace sans toucher au reste ; present 4 fois au lieu d'une : refus, et les 4 lignes sont listees. | comportement |
| 2 a 2d | **#912** : `replace --anchor "'ISO'" --expect 4` sur quatre lignes differentes est refuse (il les remplacait par la meme), seul ou en lot ; `substitute` change le texte dans chacune ; sur des lignes identiques, `replace` par ancre reste admis. | comportement ; 2c garde |
| 3 a 3c | **#964** : quatre insertions par numero, en ordre croissant, dans un lot -- chacune a sa place ; une quatrieme entree fausse et rien n'est ecrit, la sauvegarde precedente reste ; la page conseille `--content-file` sous Bash comme sous PowerShell. | comportement, ancrage |
| 4 a 4d | **#985** : regex sur un mot entier (deux commentaires corriges, l'identifiant qui le contient intact) ; un antislash que la regex interpreterait en silence est refuse, octaux compris (`\0`, `\015`, `\012`, `\111` ecrivaient un NUL, un CR isole, une ligne coupee, un `I`) ; la table des pieges nomme `sed`. | comportement, ancrage |
| 5 a 5h | **#1029** : un texte recopie depuis l'affichage (U+FFFD) -- contenu attendu, contenu, texte cherche, ancre, entree de lot, `write_file` -- est refuse avec sa vraie cause, apercu compris ; un texte cherche hors Latin-1 (guillemet typographique, tiret long) aussi, au lieu d'un « trouve 0 fois » -- sauf un motif `--regex`, dont une alternative peut trouver (`l[’']article`). | comportement |
| 6, 6b | **#1030** : deux insertions, un bloc remplace et trois mises en commentaire, par numero, en une ecriture ; la sauvegarde est l'original. La page dit la limite de `--expect-content`. | comportement, ancrage |
| 7, 7b | **#743** : le geste qui remplace `sed` garde le fichier en CRLF ; la page des anti-patterns de `managing-diva-projects` ne renvoie plus aux recettes `iconv` + `sed`. | comportement, ancrage |
| D1 | Choix de l'outil plutot que d'un modele de script : une condition (« seulement les lignes d'ecriture ») s'exprime par regex. | comportement |
| D2 a D2e | Le numero de ligne est admis dans un lot, avec le contenu actuel de la plage : sans lui, refus ; les numeros visent le fichier lu (une insertion en tete ne decale pas la suite) ; deux entrees sur une meme ligne, ou deux insertions au meme endroit : refus ; un compte faux refuse tout le lot, l'entree juste comprise. | comportement |
| D3 a D3c | `extract_lines.py` : la ligne exacte en UTF-8 (sortie JSON en ASCII, nom de fichier accentue compris), reutilisee comme texte cherche pour changer un accent a l'octet pres ; refus d'un `--out` existant, d'un fichier DIVA, du fichier lu. | comportement |
| D4 a D4f | Masque `.dhsf` : `substitute` admis dans `[diva]`, refuse si une occurrence tombe dans `[diva_base]` ou avant `[diva]`, seul ou en lot ; les autres operations aussi admises dans `[diva]`, seules ou en lot, et refusees hors de la zone (regle qui elargit celle de la substitution) ; `--force-structured` reste l'override hors de la zone. | comportement ; D4e garde |
| D5 | `sed` : la documentation, sans hook -- « Ce qu'il ne faut JAMAIS faire » le nomme. | ancrage |
| E1 a E2 | Ce que l'ecriture introduirait est refuse **avant la sauvegarde** -- la sauvegarde precedente reste -- et des l'apercu `--dry-run` : des octets invalides (un faux BOM, le seul defaut que le controle des octets a ecrire est seul a voir), un caractere hors Latin-1, et un mojibake duplique par une reference arriere, meme quand une autre occurrence disparait (E1b) ou quand la ligne d'origine est aussi reprise telle quelle (E1c). | comportement |
| E3 a E5 | Une ancre regex invalide : code 2 et JSON (en lot : l'entree est refusee) ; une cible en lecture seule : refus en JSON avant de toucher a la sauvegarde ; une cible cachee : le patch s'applique. Les trois sortaient en trace Python. | comportement |
| E6 a E6m | La limite de 251, jugee ligne a ligne sur ce que le patch reecrit (un compte sur tout le fichier acceptait un echange et disait « preexistante » la ligne neuve) : une ligne trop longue ecrite a la place d'une ligne courte est refusee -- echange de deux lignes, entrees d'un lot, substitution a deux occurrences, occurrence a cheval sur deux lignes, apercu compris -- et une ancienne ligne ne justifie qu'une nouvelle (reprise telle quelle ET modifiee, elle en devenait deux : E6i, E6j). Une ligne deja trop longue d'un source modifiee en place (`replace` comme `substitute`), deplacee telle quelle dans la meme modification, ou laissee ailleurs, est signalee, pas refusee ; l'appariement ne depend pas de l'ordre des lignes (E6l, E6m) ; la modifier en ajoutant une ligne dans la meme modification est refuse, en deux temps admis (E6k). | comportement ; E6e, E6l, E6m gardes |
| E7 | Un fichier d'une seule ligne vide perdait son CRLF : une operation sans effet le vidait et remplacait la sauvegarde. | comportement |
| E8, E8b | `--expect`, `--position`, `--regex`, un contenu donne a `delete`, une ancre avec un numero, deux numeros : sans effet la ou ils sont donnes, ils sont refuses (code 2) au lieu d'etre ignores ; la ou ils agissent, admis. | comportement ; E8b garde |

**Tombe sur le code d'avant** : 59 cas sur 65, rejoues contre la version precedente du skill. Les
6 gardes (2c, D4e, E6e, E6l, E6m, E8b) passent dans les deux etats : ce que le changement ne doit
pas toucher -- E6l et E6m sont deux usages legitimes que le compte global d'avant admettait et
que deux versions intermediaires du correctif refusaient. Dix-huit cas tombent chacun sur au moins une
des quatre versions intermediaires du correctif : les dix-sept des defauts de ces versions (4d,
5g, 5h, E1b, E1c, E6, E6b, E6c, E6d, E6g, E6h, E6i, E6j, E6l, E6m, E7, E8), et E6k ; E6e et E6f
decrivent ce qui doit rester admis.

**La restauration de `test_patch_file.py` a change de declencheur.** Elle se declenchait par une
ligne de plus de 251 caracteres ; ce cas est maintenant refuse **avant** d'ecrire (cas [#277] :
`written: false`, il tombe sur le code d'avant). Pour exercer la restauration, un pilote fait
mentir la premiere ecriture de la cible (fins de ligne LF) en detournant `open` : il rejoue donc
les memes cas contre la version precedente, ou ils passent aussi -- ce sont des gardes.

## `test_ps1_encodage.py` -- le piege d'encodage des `.ps1` (#266)

Un `.ps1` ecrit en UTF-8 sans BOM est relu en ANSI par PowerShell 5.1 : un chemin accentue en dur
y est corrompu. Les cas 1 et 2 fabriquent le fichier fautif et **mesurent** la corruption, puis
les deux parades (ISO-8859-1, ou pas d'accent dans le litteral) ; les cas 3 a 9 gardent la regle
dans la page du skill et dans le bloc installe dans le `CLAUDE.md` du partenaire (portee,
declencheur, procedure de mise a jour) ; le cas 10, qu'aucun dossier temporaire ne reste.
