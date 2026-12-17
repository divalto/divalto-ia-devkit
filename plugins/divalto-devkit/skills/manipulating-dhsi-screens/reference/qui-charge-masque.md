# Quel programme imprime ce masque ?

Avant de surcharger un masque d'impression, savoir quel programme le charge : une édition du
standard peut exister en **deux masques jumeaux**, chargés par deux chaînes de programmes
différentes. Surcharger l'un ne change pas l'autre.

## 1. Pourquoi ce n'est pas une recherche dans les sources

Le nom d'un masque d'impression se trouve rarement en clair : il peut être composé à l'exécution,
et des programmes du standard qui impriment sont livrés compilés, sans source (ceux de l'exemple
de la section 3). Mesure sur le standard X.13 (pack 223a) : sur 811 masques
d'impression, **52 seulement** sont nommés `<masque>.dhoi` en littéral dans un objet compile
`.dhop`, et 25 dans une source `.dhsp` ; 758 ne le sont dans aucun des deux. **Ne jamais conclure
qu'un masque est inutilisé** parce que son nom n'est trouvé nulle part.

## 2. La méthode -- `scripts/qui_charge_masque.py`

```
py manipulating-dhsi-screens/scripts/qui_charge_masque.py <masque> \
    --sources {CHEMIN_SPECIFIQUE} --sources <projets du workspace> \
    --sources {CHEMIN_ERP_STANDARD} [--objets <objets du standard>]
```

`{CHEMIN_SPECIFIQUE}` / `{CHEMIN_ERP_STANDARD}` : les répertoires de sources du contrat de session
du skill `understanding-integrator-workspace`. Chaque répertoire est lu à plat, sans ses
sous-répertoires : passer aussi le répertoire où vivent les sous-projets `.dhps` du workspace
s'il n'est pas celui des sources (dans un workspace d'essai mesuré, les 35 `.dhps` sont dans
`projets`, aucun dans `sources` ; au standard livré, ils sont avec les sources). Trois sources
d'information :

1. **le sous-projet** qui déclare le masque : une ligne `fic="<masque>.dhsi"` dans un `.dhps` --
   le masque est compilé avec ce sous-projet, ce qui ne dit pas quel programme le charge ;
2. **le nom compilé en littéral** (`<masque>.dhoi`) dans une source `.dhsp` / `.dhsf` / `.dhsi`
   ou dans un objet compilé `.dhop` (lu en octets, sans tenir compte de la casse) : ce programme
   nomme le masque ;
3. **un littéral du même préfixe** (`<prefixe><chiffres>.dhoi`) dans un `.dhop` : un **indice**
   seulement -- un programme qui construit le numéro à l'exécution ne garde souvent qu'un nom par
   défaut en littéral. Il désigne la famille, pas le masque.

La sortie JSON porte `declare_par`, `litteraux_sources`, `litteraux_objets`, `meme_prefixe` et une
`conclusion` qui ne dit jamais « inutilisé ». Lire tous les objets du standard prend du temps
(environ 2 minutes pour 7 393 `.dhop` mesurés) : `--objets` est facultatif.

Le script dit **ce qu'il a lu** (`lus`, et la même ligne sur la sortie d'erreur), parce qu'un
répertoire qui existe mais n'est pas le bon rend sinon la même réponse qu'une vraie absence :

| Cas | Sortie | Code |
|---|---|---|
| recherche faite (même sans résultat) | `lus` ; `attention` si aucun `.dhps` n'a été lu (la déclaration par un sous-projet n'a pas été cherchée), ou si `--objets` est donné et qu'aucun `.dhop` n'y a été lu (les littéraux compilés n'ont pas été cherchés) | 0 |
| répertoire introuvable | `error` | 2 |
| rien lu : aucun `.dhps`, aucun source, aucun `.dhop` | `error` « rien lu », aucune conclusion à tirer | 3 |
| un masque `.dhsi` lu n'est pas en ISO-8859-1 + CRLF | `masques_mal_encodes` ; la recherche est rendue quand même ; le réparer avec le skill `writing-diva-files` | 4 |

**Le programme effectivement lancé se lit dans le menu du client** : c'est lui qui dit quelle
entrée l'utilisateur emploie. Le script ne lit pas les menus.

## 3. Exemple mesuré : les bordereaux de remise du module Règlement (X.13, pack 223a)

- Deux familles de 28 masques aux mêmes numéros, toutes deux compilées : `rcii231` à `rcii258` et
  `rciibord231` à `rciibord258`. Les deux masques d'un même numéro ont de 86 % à 96 % de lignes
  communes.
- `rcii<n>` est déclaré par le sous-projet `rc_règlements 023 bordereau confection.dhps` ;
  `rciibord<n>` par `rc_cpt_bordereau.dhps`.
- Aucune source ne nomme ces masques, et les programmes ci-dessous sont livrés sans source ; les
  objets compilés les nomment : `rcpp023.dhop` et `rcpp024.dhop` portent `RCII258.dhoi`,
  `rcpmbordereau.dhop` porte `RCIIBord258.dhoi`. Un seul numéro (258) par objet : les autres
  numéros n'y figurent pas en littéral.
- Le fichier `r3f` livré (partie données, lue en octets) porte deux groupes d'entrées aux mêmes
  libellés -- « Confection des bordereaux », « Ré-impression de bordereaux », « Annulation de
  bordereaux » -- vers `RCPP023.dhop`, `RCPP024.dhop`, `RCPP025.dhop` d'un côté, vers
  `RCPPBORDEREAU.dhop` de l'autre.

Sortie du script sur `rciibord236` : `declare_par` = `rc_cpt_bordereau.dhps`, `litteraux_objets`
vide, `meme_prefixe` = `rcpmbordereau.dhop` (`RCIIBord258.dhoi`). Sur `rcii236` : le sous-projet
`rc_règlements 023 ...`, et `meme_prefixe` = `rcpp023.dhop`, `rcpp024.dhop`.

Les deux familles sont deux fichiers et deux objets compilés distincts : surcharger `rciibord236`
ne modifie pas `rcii236`. Quelle famille imprime ce que voit le client se lit dans **son** menu ;
si les deux chaînes y sont employées, surcharger les deux masques -- la comparaison de deux
masques ([comparer-modifier.md](comparer-modifier.md)) aide à transposer une surcharge de l'un à
l'autre.
