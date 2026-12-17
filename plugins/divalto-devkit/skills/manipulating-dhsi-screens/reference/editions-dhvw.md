# Éditions `.dhvw` : lire et comparer

Un fichier `.dhvw` est une édition imprimée : la sortie, quand le masque d'impression `.dhsi`
est l'entrée. `compare_dhvw.py` en lit une, ou en compare deux, en lecture seule et sans
DivaltoViewer.

## 1. Obtenir une édition

Dans la documentation Divalto : le chapitre « Aperçus avant impression par DivaltoViewer », et
les pages « Sauvegarde de l'état affiché sur fichier », « Description de la fenêtre d'infos »
(Programme, Utilisateur -- « Code de l'utilisateur qui a lancé ce programme » --, Date, Masque
imprimante) et « Fusion de plusieurs fichiers dhvw ».

Pour comparer deux environnements : la même pièce, imprimée par le même masque, une fois dans
chacun.

## 2. Ce que le script lit : le format constaté

Mesuré sur les **176** éditions livrées avec le standard X.13 (fichiers du pack, en-têtes datés
de 2000 à 2023) et sur **une édition produite par le moteur actuel** (une commande client
imprimée par le masque `gtii210a.dhsi`, en 2026).

**L'en-tête** : 200 octets. Le script en rend quatre champs, tels qu'ils sont écrits (espaces
et octets nuls de fin retirés) :

| Octets | Champ | Valeurs mesurées |
|---|---|---|
| 40 à 69 | `signature` | `DivaltoViewer-Edition Divalto` : 175 éditions du pack et l'édition 2026 ; `Harmony Imp Ecran en MetaFiles` : 1 (en-tête daté de 2000). Toute autre valeur : refus |
| 20 à 27 | `version` | `20211.5` ×8, `20221.5` ×134, `20231.5` ×33, `4.3 1.2` ×1 ; `20261.5` pour l'édition 2026 |
| 98 à 111 | `programme` | 14 octets : `GTPPPCE000.DHO` pour l'édition 2026, dont l'objet au pack est `gtpppce000.dhop` -- un nom plus long y est coupé |
| 116 à 133 | `date` | `JJ/MM/AAAA HH:MM` dans les 177 |

De l'en-tête, le script ne lit que ces quatre champs : il n'en extrait rien d'autre, en
particulier pas l'utilisateur.

**Les pages** : après l'en-tête, chaque page est un flux qui commence par les octets `1f 9d 90`
(compression LZW au format `compress` : `gzip -dc` en rend les mêmes octets que le script sur
les 412 flux mesurés) et se décompresse en un métafichier EMF. Les textes de la
page sont ses enregistrements `EMR_EXTTEXTOUTW`, en UTF-16, avec le point `x`, `y` que chacun
porte. Après une page, le flux suivant est cherché après les données lues ; ce qui sépare deux
flux n'est pas lu. Après un flux `$$`, il est cherché dès l'octet qui suit ses trois premiers
octets : si les octets compressés du flux `$$` portent eux-mêmes `1f 9d 90`, le script y lit un
flux, et refuse l'édition s'il ne se décompresse pas ou n'est ni un EMF ni un flux `$$`.

| Mesure | 176 éditions du pack | Édition 2026 |
|---|---|---|
| Éditions lues / refusées | 176 / 0 | 1 / 0 |
| Pages (EMF complets) | 409 | 3 |
| Textes | 81 621 | 378 |
| Enregistrements de texte autres que `EMR_EXTTEXTOUTW` (types 83, 96, 97, 108), commentaires EMF+ | 0 | 0 |
| `EMR_EXTTEXTOUTW` en index de glyphes (`ETO_GLYPH_INDEX`), sans caractère / avec | 451 / 0 | 4 / 0 |

Ces enregistrements, le script ne les lit pas : il les compte page par page et, s'il en trouve,
refuse l'édition (code `2`, « lecture non concluante » ou « comparaison non concluante ») plutôt
que de rendre des textes incomplets. Il en va de même d'un `EMR_EXTTEXTOUTW` dont les options
portent `ETO_GLYPH_INDEX` (0x10) et qui porte au moins un caractère : ses codes sont des index de
glyphes d'une police, pas des caractères (spécification « [MS-EMF]: Enhanced Metafile Format »,
page « ExtTextOutOptions Enumeration »). Sans caractère, il est lu comme un texte vide.

Pour l'édition 2026, la lecture a été confrontée à son masque et à la base : 35 des 66 libellés
fixes du masque se retrouvent mot pour mot dans les textes, et les données de la pièce
(numéro, date, client, article, désignation accentuée) s'y retrouvent ; aucun texte ne porte de
caractère de remplacement.

**Un flux dont les octets décompressés commencent par `$$`** n'est pas lu : il est compté
(`flux_non_lus`). Mesure : 178 dans 175 éditions du pack (deux dans 3 éditions, où d'autres pages
suivent le premier), 1 dans l'édition 2026.

## 3. Ce que le script ne lit pas

- **Le rendu** : la police, la position à l'écran ou dans un PDF. Le script voit ce que le
  moteur a écrit dans l'édition, pas ce que le viewer en affiche : deux éditions aux textes
  identiques peuvent s'afficher différemment.
- Les enregistrements EMF autres que les textes : traits, cadres, images. Les enregistrements de
  texte autres que `EMR_EXTTEXTOUTW`, les commentaires EMF+ et un `EMR_EXTTEXTOUTW` en index de
  glyphes qui porte au moins un caractère : une édition qui en porte est refusée (§ 2).
- Le flux `$$` ; de l'en-tête, tout ce qui n'est pas l'un des quatre champs.

## 4. Lire, comparer

```
py manipulating-dhsi-screens/scripts/compare_dhvw.py <edition.dhvw> [--textes] [--json]
py manipulating-dhsi-screens/scripts/compare_dhvw.py <a.dhvw> <b.dhvw> [--positions] [--json]
```

- **Une édition** : l'en-tête, le nombre de pages, de textes par page, de flux non lus ; avec
  `--textes`, chaque texte avec sa page et son point `x`, `y`.
- **Deux éditions** : trois choses sont confrontées.
  - L'en-tête : `entete` liste ceux des quatre champs qui diffèrent.
  - Le nombre de pages et, page par page, le nombre de textes : `pages_differentes` donne chaque
    page où ils diffèrent (`null` pour une page absente d'un côté), `pages_identiques` dit s'il y
    en a une. Une page en plus ou en moins, même vide, est une différence, avec ou sans
    `--positions`.
  - Les textes par contenu, comme un multiensemble (l'ordre et la page ne comptent pas) :
    `seulement_a` et `seulement_b` donnent chaque texte d'un seul côté, combien de fois en plus
    (`en_plus`) et les pages où il est en plus ; `textes_identiques` dit si les textes diffèrent.
    `--positions` : la page et le point `x`, `y` comptent aussi dans le multiensemble.
- `--textes` ne vaut que pour une édition, `--positions` que pour deux : `--textes` avec deux
  éditions ou `--positions` avec une seule est un usage incorrect (code `2`), jamais ignoré.

Codes de retour : `0` édition lue, ou deux éditions sans différence ; `1` au moins un champ
d'en-tête, le nombre de pages, le nombre de textes d'une page ou un texte diffère ; `2` refus ou
usage incorrect (l'erreur en JSON sur la sortie standard, avec ou sans `--json`). Deux éditions
imprimées à des minutes différentes diffèrent au moins par la `date`, écrite à la minute : le
code `1` seul ne dit pas que les textes diffèrent, `pages_identiques` et `textes_identiques` le
disent.

Refus (code `2`, jamais un résultat vide) : fichier introuvable ou illisible ; en-tête de moins
de 200 octets ou signature inconnue ; aucun flux après l'en-tête ; flux qui ne se décompresse
pas ; flux qui n'est ni un EMF ni un flux `$$` ; aucune page EMF ; EMF qui s'annonce plus court
que son en-tête, tronqué, ou dont les enregistrements ne s'enchaînent pas jusqu'à sa fin et au
nombre qu'il annonce ; texte qui n'est pas de l'UTF-16 ; enregistrement de texte que le script ne
lit pas (§ 2) ; toute autre erreur de décodage.

Une édition coupée entre deux pages, dans ce qui sépare deux flux, se lit sans refus, avec moins
de pages : le script ne confronte le nombre de pages lu à aucun nombre annoncé. Comparée à
l'édition entière, elle en diffère par le nombre de pages.

## 5. Deux impressions du même document, deux environnements

Une impression correcte dans un environnement, fautive dans l'autre : comparer les deux
éditions. Si seuls des champs d'en-tête diffèrent (`version`, `date`) et que `pages_identiques`
et `textes_identiques` valent `true`, les textes que le moteur a écrits par `EMR_EXTTEXTOUTW`
sont les mêmes, et répartis sur autant de pages ; ce qui diffère est hors des textes de
l'édition -- le rendu, les traits et les images restent à regarder (§ 3). Si des pages diffèrent,
`pages_differentes` dit lesquelles ; si des textes diffèrent, `seulement_a` / `seulement_b`
donnent lesquels et sur quelle page.
