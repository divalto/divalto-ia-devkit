---
name: manipulating-dhsi-screens
description: >-
  A utiliser des qu'il s'agit d'un masque d'impression Divalto (.dhsi) -- une edition (facture,
  bordereau, bon) : lire sa structure (blocs et leur agencement, tableau d'impression, colonnes,
  texte riche, objets nommes) ou la grammaire d'un objet imprimable (texte, champ, cadre,
  multichoix, case a cocher, image, code-barres), ajouter un texte ou un champ dans un bloc, changer
  un attribut d'un objet (largeur d'un texte riche, rattachement a une colonne), nommer le
  traitement d'un bloc (diva_avant, diva_apres), declarer une instance dans [enregistrements],
  composer un champ imprime, comparer deux versions d'un masque ou une surcharge et son compagnon
  _base au standard, savoir quel programme imprime ce masque, comprendre l'execution d'un imprime
  (debordement, chainage) ou l'API XmiSetAttribut, inventorier les masques d'un pack, lire ou
  comparer deux editions .dhvw (DivaltoViewer) | Parse, compare (constats en delta), modifie avec
  validation et annulation ; le code [diva] reste au skill writing-diva-files.
---

# manipulating-dhsi-screens -- masques d'impression `.dhsi`

Lire, comparer et modifier un masque d'impression Divalto (`.dhsi` : facture, bordereau, bon de
livraison...), et comprendre comment il s'imprime. Un masque d'impression n'a pas de page : il est
fait de **blocs** que Ymig, l'exécuteur de masques d'imprimante, imprime à la demande du
programme. Le skill écran `manipulating-dhsf-screens` ne le lit pas. Le skill porte aussi la
grammaire des objets imprimables et l'inventaire des masques d'un pack, et il lit l'autre bout de
la chaîne : l'édition imprimée `.dhvw`, qu'il lit ou compare à une autre.

## Quand l'utiliser

- Lire la structure d'un imprimé : blocs, objets, tableau d'impression et colonnes, texte riche,
  noms d'objets, procédures du `[diva]`, appels `XmiSetAttribut`.
- Changer la valeur d'un attribut d'un objet existant (la `largeur` d'un texte riche), rattacher un
  objet à la bonne colonne d'un tableau, nommer le traitement Avant, Après ou Avant gestion d'un
  bloc, déclarer une instance dans `[enregistrements]`.
- Comparer deux versions d'un masque d'impression (montée de version d'une surcharge) ; comparer
  une surcharge, ou son compagnon `_base`, au standard.
- Savoir quel programme imprime un masque avant de le surcharger.
- Comprendre un comportement d'impression : ordre des points de traitement d'un bloc,
  débordement, chaînage, texte riche qui dépasse sa boîte, traitement répété à chaque page.
- Composer un champ imprimé à partir de plusieurs données (prénom + nom).
- Lire ou vérifier la grammaire d'un objet imprimable (ses clés, l'ordre où l'éditeur les écrit,
  le sens d'une clé absente) ; inventorier les masques d'un pack pour vérifier une règle sur le
  standard avant de s'y fier.
- Lire une édition imprimée `.dhvw` (en-tête, textes de chaque page), ou comparer deux éditions
  du même document -- deux environnements, deux versions : champs d'en-tête et textes qui
  diffèrent, avec leur page.

**Ne pas utiliser** pour :
- un masque écran `.dhsf` : skill `manipulating-dhsf-screens` ;
- modifier le code `[diva]` d'un masque : `patch_file.py` du skill `writing-diva-files` (zone
  `[diva]`, sans `--force-structured`) ;
- créer un masque d'impression, restaurer un compagnon, ajouter, supprimer ou déplacer un objet
  (un `[champ]`), un bloc ou un tableau, régler une clé d'un bloc autre que son traitement : non
  couvert, le faire dans l'éditeur Xwin.

## Pages de référence

| Page | Contenu |
|---|---|
| [reference/structure-dhsi.md](reference/structure-dhsi.md) | sections, blocs (`ident_unique`, pas `numero`), objets et `id`, tableaux d'impression et colonnes (rattachement, intervalle, largeurs), texte riche et `largeur`, code du masque ; mesures du standard X.13 |
| [reference/execution-imprime.md](reference/execution-imprime.md) | qui imprime quoi (programme / Ymig), ordre des étapes d'un bloc, points de traitement Avant gestion / Avant / Après et `XMINEXT_*`, bloc de fond, débordement, texte riche répété, formes du standard pour ne faire agir un traitement qu'à la première page |
| [reference/api-xmi.md](reference/api-xmi.md) | `XmiSetAttribut` / `XmiResetAttribut` : noms d'objets, aucune erreur sur un nom absent, liste valable pour tout le programme, usage au standard, différence avec `XmeSetAttribut` |
| [reference/composer-champ.md](reference/composer-champ.md) | composer un champ imprimé à partir de plusieurs données : instance dédiée, traitement Avant du bloc, un seul `[champ]`, `&&`, qui fait quoi (script ou éditeur Xwin) |
| [reference/qui-charge-masque.md](reference/qui-charge-masque.md) | quel programme charge un masque : sous-projet, littéral dans les objets compilés, limites ; l'exemple des bordereaux du module Règlement |
| [reference/comparer-modifier.md](reference/comparer-modifier.md) | le comparateur (appariement, écarts, constats en delta et informations, codes `DHSI01`-`DHSI14`) et la modification (actions, délimiteurs, contrôles, annulation, octets inchangés, ce qui reste à Xwin) |
| [reference/editions-dhvw.md](reference/editions-dhvw.md) | les éditions `.dhvw` : les obtenir (pages de la documentation de l'aperçu), le format constaté (en-tête, un flux compressé par page, textes) et ses mesures, ce qui n'est pas lu (le rendu du viewer), comparer deux impressions d'un même document |
| [reference/mesures-corpus.json](reference/mesures-corpus.json) | le relevé daté des chiffres cités par les fiches de composants et par `structure-dhsi.md` |

### Grammaire des objets imprimables

Une fiche par type d'objet : ses sous-sections, ses clés dans l'ordre où l'éditeur les écrit, leurs
valeurs et le sens d'une clé absente. La grammaire a été relevée dans l'éditeur Xwin 6.0 et n'est
pas revérifiée ici ; les comptes sont mesurés sur le pack standard X.13 223a, les chiffres de
détail sur le pack sp223c. **Les fiches servent à lire et à vérifier un masque, pas à l'écrire à
la main** : créer, ajouter, supprimer ou déplacer un objet se fait dans l'éditeur Xwin, une valeur
se change avec `dhsi_modify.py`.

| Fiche | Objet |
|---|---|
| [reference/composant-champ.md](reference/composant-champ.md) | `champ` : donnée liée, prérequis `[enregistrements]`, `format`, `esp_si_zero` |
| [reference/composant-obj-texte.md](reference/composant-obj-texte.md) | `obj_texte` : libellé statique, angle, cadrage, multi-ligne |
| [reference/composant-cadre.md](reference/composant-cadre.md) | `cadre` : `[param_cadre]`, épaisseur, arrondi, couleurs |
| [reference/composant-multi-choix.md](reference/composant-multi-choix.md) | `multi_choix` : `choix="<XX>fdmc.dhfi","<CODE>"` |
| [reference/composant-rich-edit.md](reference/composant-rich-edit.md) | `rich_edit` : `largeur`, `mode_ecriture`, `format` |
| [reference/composant-case-a-cocher.md](reference/composant-case-a-cocher.md) | `case_a_cocher` : `valeur="<coché>","<décoché>"`, `cadrage` |
| [reference/composant-bitmap-constante.md](reference/composant-bitmap-constante.md) | `bitmap_constante` : image fixe, `actionbitmap` |
| [reference/composant-bitmap-variable.md](reference/composant-bitmap-variable.md) | `bitmap_variable` : image dont le chemin est une donnée |
| [reference/composant-code-barre.md](reference/composant-code-barre.md) | `code_barre` : `wtype`, booléens, `larg_elem` |

`colonne` et `tableau_imp` sont décrits dans `structure-dhsi.md`, section 4 ; `graphe` n'a pas de
fiche.

## Scripts

Tous en lecture seule, sauf `dhsi_modify.py` quand il écrit. Sortie JSON (ou texte pour les
comparateurs sans `--json`). Les chemins de scripts sont relatifs au répertoire des skills.

### 1. `dhsi_parser.py` -- lire un masque

```
py manipulating-dhsi-screens/scripts/dhsi_parser.py <masque.dhsi> [--summary]
```

Arbre JSON : `masque` (en-tête), `enregistrements`, `blocs` (numéro, `ident_unique`, type,
taille / début / fin, libellé, `traitements`, ids des objets), `objets` (type, `id`, bloc,
`position`, `taille`, `donnee` ou `texte`, `noms`, `id_tableau_parent_xmi`, `id_colonne_xmi`,
`parametres`), `tableaux` (colonnes avec leur intervalle, somme des largeurs), `noms` (nom ->
objets), `code` (procédures, appels `XmiSetAttribut` / `XmiResetAttribut` avec le nom visé, ou
`null` si le nom est construit à l'exécution). `--summary` : les compteurs.

Refuse (code 2) un fichier qui n'est pas un masque d'impression : en-tête autre que
`;>xwin4obj imprimante`, ou présence d'une `[page]`.

### 2. `compare_dhsi.py` -- comparer deux versions

```
py manipulating-dhsi-screens/scripts/compare_dhsi.py <avant.dhsi> <apres.dhsi> [--json]
```

Pour comparer une surcharge ou son compagnon au standard : **le standard en « avant »**.
Appariement par `id`, complément pour un objet recréé, blocs par `ident_unique`, ordre ignoré ;
un `id` ou un `ident_unique` en double n'apparie rien. Code 1 sur un **constat en delta**
(`DHSI01` nom perdu encore visé, `DHSI02` rattachement à une colonne disparue, `DHSI03` objet
sorti de sa colonne, `DHSI09` `id` en double créé, `DHSI13` `ident_unique` de bloc en double
créé) ; les écarts et les informations (`DHSI04` à `DHSI06`, `DHSI10`, `DHSI14`) ne bloquent
pas. Détail : [reference/comparer-modifier.md](reference/comparer-modifier.md).

### 3. `dhsi_modify.py` -- contrôler, changer une valeur

```
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action validate
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action set-attribut --id <N> --cle <K> --valeur <V> [--section <S>] [--dry-run]
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action rattacher-colonne --id <N> --colonne <C> [--dry-run]
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action set-cle-bloc --bloc <ident_unique> --cle <diva_avant|diva_apres|diva_avantgestion> --valeur <V> [--dry-run]
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action ajouter-enregistrement --fichier <x.dhsd|x.dhoq> --enregistrement <E> [--instance <I>] [--dictionnaire <chemin>] [--dry-run]
```

Mêmes règles que pour un masque écran : des actions structurées par ce script, une validation
après chaque modification, jamais de patch texte brut avec `--force-structured`. Une action
change une valeur ou insère une ligne, et rien d'autre (les autres octets restent identiques,
horodatage compris) ; elle garde les délimiteurs d'une valeur (`wstyle="STD"` reste entre
guillemets). `set-cle-bloc` ne nomme que le traitement d'un bloc, et ne le pose que si chaque
clé du bloc a été vue avec lui dans un même bloc du standard (sinon : éditeur Xwin).
`ajouter-enregistrement` écrit une ligne `[enregistrements]` dans la forme de celles du masque
(5 ou 6 champs) ; pour un `.dhsd`, il écrit la `Taille=` de la table lue dans le dictionnaire
passé par `--dictionnaire`, jamais recopiée d'un autre masque. Une action
écrit d'abord un temporaire, le valide et le compare au masque d'avant : une erreur de structure
nouvelle (`DHSI07`, `DHSI08`, `DHSI12`), un écart neuf à la forme du standard (`DHSI11`) ou un
constat en delta (`DHSI01` à `DHSI03`, `DHSI09`, `DHSI13`) **annule l'écriture**. Sauvegarde
`<masque>.devkit.bak`, relecture octet pour octet. Jamais un compagnon `_base.dhsi`, jamais le
code, jamais un masque qui n'est pas en ISO-8859-1 + CRLF (le réparer avec
`writing-diva-files`). Ajouter, supprimer ou déplacer un objet, un bloc ou un tableau : dans
l'éditeur Xwin. Après une modification : ouvrir le masque dans Xwin et compiler (skill
`compiling-diva-projects`) -- ce que l'éditeur recalcule n'est pas connu.

### 4. `qui_charge_masque.py` -- quel programme charge ce masque

```
py manipulating-dhsi-screens/scripts/qui_charge_masque.py <masque> --sources <rep> [--sources <rep>] [--objets <rep>]
```

Sous-projets `.dhps` qui déclarent le masque, sources et objets compilés `.dhop` qui portent son
nom compilé `<masque>.dhoi`, et en indice les littéraux d'un masque du même préfixe. Chaque
répertoire est lu à plat : passer aussi celui des `.dhps` du workspace (par exemple `projets`). Il
dit toujours combien de fichiers il a lus, et le signale quand aucun `.dhps` n'a été lu, ou aucun
`.dhop` dans les répertoires `--objets` ; rien lu
du tout : code 3 ; un masque `.dhsi` lu hors ISO-8859-1 + CRLF : code 4 (à réparer avec
`writing-diva-files`). Ne conclut
jamais qu'un masque est inutilisé (52 masques d'impression sur 811 seulement sont nommés en
littéral dans un objet compilé du standard X.13). Le programme lancé se lit dans le menu du
client. Détail : [reference/qui-charge-masque.md](reference/qui-charge-masque.md).

### 5. `compare_dhvw.py` -- lire ou comparer des éditions `.dhvw`

```
py manipulating-dhsi-screens/scripts/compare_dhvw.py <edition.dhvw> [--textes] [--json]
py manipulating-dhsi-screens/scripts/compare_dhvw.py <a.dhvw> <b.dhvw> [--positions] [--json]
```

Une édition : les champs `signature`, `version` (rendue telle quelle), `programme`, `date` de
l'en-tête, les pages et leurs textes (`--textes` : chacun avec sa page et son point `x`, `y`).
Deux éditions : les champs d'en-tête qui diffèrent, le nombre de pages et, page par page, le
nombre de textes (une page en plus, même vide, est une différence), et les textes comparés par
contenu, ce qui n'est que d'un côté avec sa page (`--positions` : la page et le point comptent
aussi). `--textes` avec deux éditions, `--positions` avec une seule : usage incorrect, code 2,
jamais ignoré. Code 0 lue ou sans différence, 1 une différence (la `date` en est une : lire
`pages_identiques` et `textes_identiques`), 2 refus -- fichier non reconnu, flux qui ne se
décompresse pas ou sans EMF, erreur de décodage, enregistrement de texte que le script ne lit
pas (lecture ou comparaison non concluante), jamais un résultat vide. De l'en-tête, seuls ces
quatre champs sont lus ; rien d'autre n'en est extrait, en particulier pas l'utilisateur. Le
script voit ce que le moteur a écrit, pas le rendu du viewer. Détail :
[reference/editions-dhvw.md](reference/editions-dhvw.md).

### 6. `dhsi_inventory.py` -- inventorier les masques d'un pack

```
py manipulating-dhsi-screens/scripts/dhsi_inventory.py --corpus <dossier des sources> > inventaire.json
```

Lit tous les `.dhsi` d'un dossier (le pack livré de la version, ou un dossier de spécifique) : types
de blocs et leurs clés, types d'objets, clés des sous-sections, valeurs des énumérations, inversions
de l'ordre de `[presentation]` (`structure-dhsi.md`, section 3). Sert à vérifier une règle sur le
standard avant de s'y fier. Sortie JSON ; `--corpus` absent ou dossier introuvable : code 2.

### 7. `dhsi_obj_analysis.py` -- analyser un type d'objet

```
py manipulating-dhsi-screens/scripts/dhsi_obj_analysis.py --corpus <dossier des sources> --objet <type> [--max-valeurs <N>]
```

Pour un type d'objet (`champ`, `cadre`, `code_barre`...) : instances, masques porteurs,
sous-sections, clés et leurs valeurs (les `N` plus fréquentes, 12 par défaut). Sortie texte.

## Workflow typique -- porter ou corriger une surcharge d'imprimé

1. **Qui charge** le masque : `qui_charge_masque.py` (un masque jumeau peut exister).
2. **Lire** le masque : `dhsi_parser.py --summary`, puis l'arbre complet pour les objets visés.
3. **Comparer** au standard (standard en « avant ») : `compare_dhsi.py` ; lire les constats en
   delta d'abord, puis les écarts fonctionnels.
4. **Modifier** une valeur : `dhsi_modify.py --dry-run`, puis sans ; le code `[diva]` avec
   `patch_file.py` (skill `writing-diva-files`).
5. **Contrôler** : `compare_dhsi.py` entre la version d'avant et celle d'après (aucun constat en
   delta attendu), puis ouvrir dans Xwin et compiler.

## Tests

```
py manipulating-dhsi-screens/tests/run_all.py
```

Masques (ISO-8859-1 + CRLF) et éditions `.dhvw` fabriqués seulement ; aucun poste Divalto
requis. Les chiffres des fiches et de `structure-dhsi.md` sont confrontés au relevé, hors ligne.
