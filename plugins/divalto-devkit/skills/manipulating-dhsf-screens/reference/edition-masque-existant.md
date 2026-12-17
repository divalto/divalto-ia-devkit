# Modifier un masque existant

Ce que font les actions de `dhsf_modify.py` sur un masque deja ecrit -- le numero d'une page,
la declaration d'une instance, l'adaptation a une autre table, les noms d'objets -- et la voie pour
corriger son code. Les chiffres viennent des 2 438 masques du standard X.13.

## 1. Le numero d'une page (`add-page`)

- **Sans `numero`**, la page prend celui qui suit la derniere page.
- **Un numero qui laisserait un trou est refuse.** Les 2 438 masques du standard sont numerotes de
  1 a N sans trou. `validate` le controle (DHSF08).
- **`dernier_id_page` ne donne pas ce numero** : il compte les `ident_unique` des pages (il depasse
  le dernier numero dans 1 722 masques du standard). L'action le met a jour avec l'`ident_unique` de
  la page creee.

### La reserve d'une surcharge

Dans une surcharge, la bonne pratique est de laisser **5 pages vides** avant la premiere page
specifique : une page que le standard ajouterait dans une version future ne prendra pas le numero
de la page specifique. On ne saute pas de numero : les pages de reserve sont **creees**, vides.

```ini
[page]
 numero=34
 fond="STD"
 efface=complet
 nb_lig=25
 nb_col=90
 offset_lig=1
 offset_col=1
 ident_unique=100001
```

Standard jusqu'a la page 33 : reserve 34 a 38 (`ident_unique` 100001 a 100005), premiere page
specifique 39 (100006), la suivante 40. L'action fait ce geste d'office sur une surcharge qui n'a
encore **aucune page propre** -- une page de surcharge se reconnait a son `ident_unique` au-dessus
de 100000, les pages du standard restent sous 100. Ensuite, chaque page va a la suite de la
derniere, sans nouvelle reserve. `sans_reserve: true` pour s'en passer ; hors surcharge, jamais de
reserve.

## 2. La ligne `[enregistrements]` (`add-record`, DHSF09)

Un objet lie a une donnee -- `donnee=<table>,<champ>,<instance>[,<indice>]` -- exige son instance
dans la liste `[enregistrements]` du masque. Les 148 965 liaisons du standard ont leur instance
declaree.

- **Le `Public Record` du code ne la remplace pas.** Il est cote programme : il sert au code qui lit
  l'instance. Il n'est pas exige pour l'objet (17 % des instances liees du standard ne sont pas
  declarees dans le `[diva]` du masque), et une declaration du code sans ligne `[enregistrements]`
  ne pose aucun probleme tant qu'aucun objet ne s'en sert.
- **La forme de la ligne** -- une espace d'indentation, en minuscules :
  `"<fichier>",,<table>,<instance>,<taille>,<drapeau>`. Le 2e terme est vide dans 10 084 lignes du
  standard sur 10 201 ; 117 lignes `.dhsd` le renseignent, sans que son sens soit etabli : les
  actions le laissent vide.

| Fichier | Taille | Drapeau |
|---------|--------|---------|
| RecordSql `.dhoq` | 1024 | 1 |
| Dictionnaire `.dhsd` | la `Taille=` de la table dans le dictionnaire | 0 |

- **La taille d'une table est lue dans son dictionnaire**, jamais recopiee d'un autre masque : elle
  y est figee au dernier enregistrement du masque, et 934 masques du standard en portent une plus
  petite que l'actuelle. `add-record` la lit dans le `.dhsd` (`dictionnaire` = son chemin, par
  defaut le fichier de ce nom a cote du masque) et refuse s'il ne le trouve pas.
- Une instance deja declaree n'est pas reecrite (rien n'est ecrit, la ligne existante est rendue).

Dans un explorateur, une colonne ajoutee se lie au record de travail du tableau
(`donnee=gtpceexp,<champ>,gtpceexp` dans l'explorateur de pieces), qu'un hook de chargement du
module de traitement alimente -- pas a l'instance RecordSql qui lit les lignes :
[recordsql-advanced.md](../../coding-diva-advanced/reference/recordsql-advanced.md) du skill
`coding-diva-advanced`, section « Explorateur ».

## 3. Adapter un masque a une autre table (`remap`)

Le cas : un masque de zoom recopie d'un voisin, a brancher sur une autre table. Le geste touche les
liaisons de l'instance principale et de son frere des filtres, leurs lignes `[enregistrements]`,
les listes de choix, et les champs que la table cible n'a pas. Le frere des filtres porte souvent
le nom `<instance>_sel`, pas toujours (`gtez024_sql.dhsf` : instance `commercial`, filtres sur
`vrp_sel`) : chaque instance a remapper se cite, et le plan liste celles qui ne le seront pas
(`instances_non_remappees`, avec un avertissement).

```json
{"instances": [{"source": "zzancien", "cible": "zznouveau", "fichier": "zzrsnouveau.dhoq", "table": "zznouveau"},
               {"source": "zzancien_sel", "cible": "zznouveau_sel", "fichier": "zzfdd.dhsd", "table": "zznouveau"}],
 "champs": {"code": "code", "etat": "statut"},
 "supprimer": ["usermo"],
 "convertir": ["etat"],
 "appliquer": false}
```

- **D'abord un plan**, en lecture seule (`appliquer` absent ou faux) : les liaisons reecrites
  (avant / apres), les lignes `[enregistrements]`, les listes de choix, les objets qui seraient
  supprimes, les lignes du `[diva]` qui citent l'ancienne instance (`code_a_revoir`), et `manque`.
  `squelette_champs` donne les champs a placer.
- **Chaque champ lie** sur ces instances figure dans `champs` (le meme nom s'il ne change pas) ou
  dans `supprimer`. Un champ supprime part avec son **libelle** -- l'objet le plus proche a sa
  gauche sur la meme ligne, quand c'est un texte (58 % des champs de zoom du standard ; si un autre
  champ s'intercale, le texte est le sien et reste) -- et avec le **cadre** qui n'abrite plus aucun
  objet lie a une donnee, ses textes compris (un bouton ou une image qu'il contiendrait reste : a
  retirer a la main). Un objet lie garde, loge dans un objet supprime, est signale dans `manque`.
  Le plan liste chaque objet qui partirait.
- **Chaque liste de choix gardee** (`multi_choix_tableau`, `multi_choix`) figure dans `convertir`
  -- elle devient une colonne ou un champ simple : l'en-tete change de type, `[param_multi]` est
  retire, le style reste (le standard porte des styles d'etat sur des colonnes simples) -- ou dans
  `garder_liste`.
- **Rien n'est converti ni supprime sans etre cite**, et l'application (`appliquer: true`) est
  refusee tant que `manque` n'est pas vide. Un champ cite qui n'a aucune liaison est refuse (faute
  de frappe), comme deux entrees de `instances` sur la meme source ou la meme cible.
- `champs`, `vues`, `supprimer`, `convertir` valent pour tout l'appel : un meme champ source se
  renomme de la meme facon sur toutes les instances remappees (sinon, deux appels).
- **Jamais touches** : les liaisons d'autres instances (`rowinfo,rowinfo,zoomselection`), les pages,
  le code. Le code se reprend a part (section 5), et le plan dit ou.
- Apres l'application, la post-validation rejoue tous les controles ; une liaison restee sur une
  ancienne instance est rendue et fait echouer l'action.

## 4. Nommer des objets existants (`set-noms`)

`XmeSetAttribut` pilote un objet par son `noms=` ; un objet sans `noms=` n'est pas pilotable.
`set-noms` pose ou complete ce nom sur des objets existants, par leur `id` sur une page. Forme du
standard (51 308 lignes `noms=`) : la ligne suit `position`, `taille` (et `angle`), avant toute
autre cle, a l'indentation de `taille=` ; plusieurs noms se separent par `;`, jamais par une
virgule. Un nom deja present (casse ignoree) ne reecrit rien ; un `id` introuvable ou ambigu refuse
tout l'appel. Un onglet ne se nomme pas par cette action : son nom vit dans la description de sa
page (`[param_onglet_page]`), et se pose a la main.

## 5. Corriger le code d'un masque

Les actions ajoutent ou adaptent des objets ; aucune ne reecrit du code. Le code propre d'un
masque -- entre `[diva]` et le premier `[/diva]` -- se corrige avec `patch_file.py` du skill
`writing-diva-files`, **sans** `--force-structured` : `substitute`, `replace`, `insert`, `delete`,
seuls ou en `--batch`, y sont admis, et refuses hors de cette zone (une insertion est admise de la
ligne qui suit `[diva]` jusqu'a celle du `[/diva]` : un `[diva]` vide se remplit ainsi).

```
py writing-diva-files/scripts/patch_file.py --path <masque.dhsf> --op replace --regex --anchor "^Procedure Page_Zz_Av\b" --end-anchor endp --content-file <procedure corrigee, UTF-8>
```

Dans une surcharge, la procedure existe aussi dans `[diva_base]` (`Public Procedure Page_Zz_Av`) :
une ancre litterale la trouverait deux fois, et l'appel serait refuse (rien ecrit). L'ancre en
expression reguliere, ancree en debut de ligne (`^Procedure`), ne designe que celle du `[diva]`.

Trois regles :

- **On ne touche jamais au standard.** `[diva_base]` -- la copie du code standard que porte une
  surcharge -- et le compagnon `<nom>_base.dhsf` sont refuses, meme avec `--force-structured`. Le
  compagnon est la reference de la surcharge : l'horodatage de sa premiere ligne est celui qu'elle
  garde dans `date_modif_base`, la date du standard, immuable dans la version.
- **Un traitement du standard se change en le surchargeant** dans le `[diva]` de la surcharge : une
  `Procedure` du meme nom, **sans** `Public` (le standard la declare `Public Procedure`), dont le
  corps appelle `Standard.<nom>` si le traitement standard doit garder son effet, ou ne l'appelle
  pas s'il doit etre remplace :

  ```
  Procedure Page_Selection_1_Av
  Beginp
  	Standard.Page_Selection_1_Av
  	G3XQ.CHOIX(20) = 2
  Endp
  ```

  Forme relevee sur des surcharges reelles (les deux procedures standard reecrites le sont ainsi) ;
  la documentation consultee ne decrit pas ce mecanisme pour un masque.
- **Garder le nom d'une procedure qu'un objet appelle** (`diva_apres`, `diva_avant`, `diva_click`,
  `diva_init`) : c'est le seul lien entre la partie declarative et le code (au standard, chaque
  renvoi designe une procedure du `[diva]`), et rien ne le verifie. Aucune valeur de la partie
  declarative ne pointe une ligne du code : une edition du `[diva]` ne decale rien d'autre, et
  `patch_file.py` ne reecrit ni l'horodatage ni `date_modification`.
