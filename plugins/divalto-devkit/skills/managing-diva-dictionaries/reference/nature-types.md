# Table Nature -> Taille en octets

Cette table documente les Natures **les plus courantes** observees dans les dictionnaires Divalto. **La taxonomie reelle est plus large** : une inspection ce 2026-05-04 du dictionnaire standard `gtfdd.dhsd` (pack v2026_erpX13_p223a, 6392 blocs `[CHAMP]`) a recense ~280 valeurs `Nature` distinctes -- la presente reference en couvre environ 40 %.

**Action en cas de Nature non documentee** : inspecter le `.dhsd` standard pour trouver un autre champ utilisant la meme Nature, en deduire la taille en octets en croisant avec son offset suivant dans `[CHAMPS]`. **Ne pas deviner** -- un offset cumule incorrect dans une surcharge corrompt les donnees silencieusement (cf. [dhsd-surcharge-pattern.md](dhsd-surcharge-pattern.md) section "Regle d'offset cumule").

Une RETEX de categorie SUGGESTION peut etre ouverte pour enrichir cette reference au fil des decouvertes terrain (Nature observee + taille validee).

---

## Natures simples

Pour les natures simples, **Nature = Taille en octets**. Toute valeur entiere est valide.

| Nature | Taille (octets) | Description | Statut |
|--------|-----------------|-------------|--------|
| `1` | 1 | Booleen / char(1) / code enregistrement | Confirme |
| `2` | 2 | Code court | [A VERIFIER] |
| `3` | 3 | Entier court | [A VERIFIER] |
| `4` | 4 | Code reference | Confirme |
| `8` | 8 | Reference longue / dossier | Confirme |
| `10` | 10 | Code alphanumerique (Ce composite) | Confirme |
| `13` | 13 | Code EAN / tiers | Confirme |
| `20` | 20 | Code long (article, tiers, user) | Confirme |
| `25` | 25 | Designation abregee | Confirme |
| `28` | 28 | UserTrace | Confirme |
| `33` | 33 | Reference complete | Confirme |
| `38` | 38 | Texte / adresse | [A VERIFIER] |
| `48` | 48 | Droits d'acces | Confirme |
| `60` | 60 | Email | [A VERIFIER] |
| `80` | 80 | Designation longue | Confirme |
| `255` | 255 | Texte long | [A VERIFIER] |
| `1000` | 1000 | Memo | [A VERIFIER] |
| N | N | Toute valeur entiere | Confirme |

---

## Natures speciales

| Nature | Taille (octets) | Description | Statut |
|--------|-----------------|-------------|--------|
| `D8` | 8 | Date (AAAAMMJJ) | Confirme |
| `H6` | 6 | Heure (HHMMSS) | Confirme |
| `DH` | 14 | Date+Heure | Confirme |

---

## Natures numeriques

Format : `N,M` ou `N,D<m>` (m de 0 a 9)

| Nature | Taille (octets) | Description | Statut |
|--------|-----------------|-------------|--------|
| `N,M` | N | Numerique : N octets total, M decimales | Confirme |
| `N,D<m>` | N | Numerique a **decimales variables** : N octets total ; `m` (de 0 a 9) designe le type de decimales variables, pas un nombre de decimales | Taille confirmee par positions (voir « Nature numerique ») ; sens : documentation Divalto |
| `11,0` | 11 | Compteur | [A VERIFIER] |
| `14,0` | 14 | Grand compteur | [A VERIFIER] |

**Exemples :**
- `6,2` = 6 octets, 2 decimales
- `13,D0` = 13 octets, decimales variables (type 0)
- `12,D2` = 12 octets, decimales variables (type 2)
- `10,2` = 10 octets, 2 decimales

---

## Regles de calcul

### Nature simple (entier seul)

```
Taille = Nature
```

### Nature speciale (D8, H6, DH)

```
D8 -> 8 octets
H6 -> 6 octets
DH -> 14 octets
```

### Nature numerique (`N,M` ou `N,D<m>`)

```
Taille = N  (la partie avant la virgule)
```

Le suffixe `D<m>` vaut pour **tout** `m` de 0 a 9, pas seulement `D0`. Le `D` dit que les
decimales sont **variables** et le `m` en designe le **type** -- pas un nombre de decimales
(Manuel de reference, page « DDInterface : Champs » : « 1 = Numerique avec decimales
variables » ; l'ODBC parametre ces decimales variables table par table, onglet « decimales
variables »). Il ne change pas la taille, qui reste `N` octets. Consequence : la partie
entiere d'un champ `N,D<m>` n'est pas connue par sa seule Nature.

**Mesure par positions** (2026-09-29, 27 dictionnaires du standard X.13). Pour chaque champ
d'une table, on mesure l'ecart entre sa position et celle de l'element qui le suit dans
`[CHAMPS]` : cet ecart ne depend que des positions ecrites par Divalto, pas d'une hypothese
de taille. Resultat :

- **1 155 champs** `N,D1` a `N,D9` suivis d'un autre champ occupent **exactement N octets**.
- Les hypotheses concurrentes, confrontees aux memes champs, ne tiennent **jamais** :
  `N+1` octets, 0 champ ; `N+m` octets, 0 champ.
- Les **23** ecarts apparents -- **18 en `D0`, 5 en `D1`-`D9`** -- sont tous sur le **dernier
  champ** d'une table : l'ecart y va jusqu'a la fin de l'enregistrement (`Taille=`), qui peut
  garder de la place libre. Il ne mesure donc pas le champ.
- **622** noms de champ declares avec des Natures differentes **d'un dictionnaire a
  l'autre** ont ete ecartes : on ne peut pas savoir laquelle vaut pour une table donnee.
- Ces comptes **regroupent** les Natures des 27 dictionnaires (casse du nom ignoree) ; aucun
  nom n'a deux Natures dans un **meme** dictionnaire. Lue dictionnaire par dictionnaire, comme
  le fait le script, la mesure donne 1 521 champs a N octets et 25 ecarts (20 en `D0`, 5 en
  `D1`-`D9`), tous sur le dernier champ : meme conclusion (recalcul du 2026-09-30).

> Un comptage d'occurrences prouve que la forme **existe**, pas qu'elle occupe N octets.
> C'est l'ecart de position qui le prouve -- la methode donnee en tete de page pour toute
> Nature non documentee.

> Ne pas traiter `D0` comme un cas special a part : un convertisseur qui ne reconnait que
> `D0` echoue sur tous les champs `D1` a `D9`.

**Formes refusees par le convertisseur** (`scripts/nature_to_size.py`) :

- celles qui produiraient une **taille fausse** sans aucune erreur -- nulle ou negative,
  elle fait chevaucher les positions de la table en aval : `N` nul ou negatif (`0,D2`,
  `-3,2`), plus d'un chiffre apres le `D` (`12,D99`), des decimales negatives (`12,-2`) ;
- celles qui ne s'**ecrivent** pas dans un dictionnaire DIVA : **chiffres non ASCII**
  (`12,D²`, mais aussi la forme simple `٢٠` en chiffres arabes ou `２０` en pleine chasse),
  **espace interne** (`12 , D2`, y compris une espace insecable), **signe** ou **separateur
  Python** (`+20`, `1_2`). Elles etaient acceptees puis ecrites telles quelles
  (`Nature=1_2`), et les non-ASCII sont de surcroit impossibles a encoder en ISO-8859-1.
  Mesure sur les 27 dictionnaires du standard X.13 : aucune Nature reelle n'emploie l'une
  de ces formes. Les espaces **autour** de la Nature entiere sont retires, eux : ils
  viennent de la ligne de commande.

### Formule de position suivante

```
Position(champ N+1) = Position(champ N) + Taille(Nature du champ N)
```

La regle s'applique **strictement** :
- Dans le `[CHAMPS]` d'une nouvelle table (cf. [dhsd-5-zones.md](dhsd-5-zones.md) Zone 2)
- Dans le `[CHAMPL]` d'une surcharge, **a partir de l'offset 1 dans le container `U<NomTable>`** (cf. [dhsd-surcharge-pattern.md](dhsd-surcharge-pattern.md))

---

## Familles de Nature observees (couverture estimative)

Inspection ce 2026-05-04 du standard `gtfdd.dhsd` :

| Famille | Doc actuelle | Constat reel | Couverture |
|---------|--------------|--------------|------------|
| Strings simples (`Nature=N`) | ~14 valeurs (1, 2, 4, 8, 10, 13, 20, 25, 28, 33, 38, 48, 60, 80, 255, 1000) | Dizaines d'autres en usage : 16, 30, 32, 35, 40, 45, 49, 50, 64, 70, 75, 79, 87, 100, 150, 200, 250, 256, 300, 400, 500, 600, 800, 1500, 2000, 8189, 8191, 32000... -- regle `taille = N` reste valide | ~40 % |
| Numeriques ASCII (`N,M`) | Regle generique documentee | Couverte | 100 % |
| Numeriques a decimales variables (`N,D<m>`) | `D0` a `D9`, taille = N (mesuree par positions, section « Nature numerique ») | `D0` a `D9` tous observes, dans les champs de table des 27 dictionnaires du standard (hors les 622 noms ecartes plus haut) : `D0` 1 149, `D2` 1 060, `D5` 70, `D1` 7, `D3`/`D4`/`D6`/`D7`/`D8`/`D9` 4 chacun. Dans `gtfdd.dhsd` seul : `D0` 232, `D2` 210, `D3` 1 | 100 % (`D0` a `D9`) |
| Dates / Heures | `D8`, `DH`, `H6` | `DM` (Date/Mois) observe en plus, taille a confirmer | ~75 % |
| Types techniques mono-lettre | 0 documentees | `L` (Long), `B` (Boolean), `X` (Variant), `OB` (Object) observes | 0 % |
| Types Temps `T7`/`T8`/`T10` | 0 documentees | Observes (`RealTps`, `TpsDureeMaxi`, `BudgetTpsP`) -- format/taille a confirmer | 0 % |
| Tableaux (`Nature=X*N` ou `*N*M`) | 0 documente | Frequent : `Nature=L*50`, `Nature=20*3*4`, `Nature=12,D2*99` -- regle probable `taille_totale = taille_unitaire * N [* M]` | 0 % |

Les sections ci-dessous documentent uniquement les Natures **confirmees**. Les autres familles ci-dessus restent a documenter au fil des decouvertes (RETEX, categorie SUGGESTION).
