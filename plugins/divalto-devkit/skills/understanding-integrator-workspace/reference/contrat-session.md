# Contrat de session -- ce que les autres skills lisent du workspace

Ce skill est la seule source, pour toute la session, de quatre valeurs que les autres skills du devkit
utilisent : le standard, le specifique, la version ERP et la connexion SQL. Un skill consommateur ne
les devine pas et ne prend aucune valeur par defaut : il les lit ici, une fois etablies et validees.

## Les quatre valeurs

| Valeur | Contenu | Etablie par |
|--------|---------|-------------|
| `{CHEMIN_SPECIFIQUE}` | les **chemins resolus** (colonne « Chemin resolu » de R-14) des lignes de l'implicite classees **SPECIFIQUE**, dans l'ordre de l'implicite | R-14, validee ligne par ligne par le collaborateur |
| `{CHEMIN_ERP_STANDARD}` | les **chemins resolus** des lignes classees **STANDARD** -- sources **et** fichiers (un dictionnaire `.dhsd` du standard est dans `Fichiers`, pas dans `Sources`), les correctifs (hot fix, service pack) avant le pack, dans l'ordre | R-14, validee |
| version ERP | la majeure du standard resolu (`X.12`, `X.13`...) | R-17, validee une fois par session |
| connexion SQL | `contrat.connexions` de `check_workspace_coherence.py` : une connexion **par porte**, chacune avec `serveur_instance`, `base`, `usage` et une recette `sqlcmd` | audit du workspace |

Ce sont des **listes** : une ligne d'implicite est un chemin Harmony (`/sources/<pack>/`), le
consommateur prend son chemin resolu, jamais la ligne brute. Un pack livre est **a plat**
(`<pack>/a5tczoom.dhsp`, `<pack Fichiers>/gtfdd.dhsd`) : pour un fichier precis, la bonne copie est
la premiere trouvee dans cet ordre (`find_canonical_file.py`, R-13) -- jamais un sous-chemin accole a
`{CHEMIN_ERP_STANDARD}`, qui ne dit pas laquelle des lignes prefixer.

## Les regles du consommateur

1. **Le standard et le specifique se lisent comme un tout.** Une recherche couvre les deux, dans l'ordre
   de l'implicite ; chaque trouvaille dit d'ou elle vient (standard ou specifique). Le standard n'est
   jamais modifie : un correctif va dans le specifique.
2. **Le perimetre est exactement les lignes de l'implicite.** Un autre dossier `specifs/` cite par
   l'implicite (un add-on partage) en fait partie ; un dossier absent de l'implicite, meme voisin, n'en
   fait pas partie. Pas de recherche sur l'ancetre commun des racines.
3. **Pas de valeur par defaut.** Si la session n'a pas encore ces valeurs, lancer d'abord ce skill ; si
   le collaborateur ne veut pas de l'audit complet, lui demander le chemin (une seule question). Ne
   jamais supposer un standard X.13 : un client en X.11 a le pack X.11, sur son poste ou sur un serveur
   joint par un chemin Harmony -- un alias resolu vers un partage se lit comme les autres lignes. Une
   ligne `//<serveur>/<a>/<b>` (chemin reseau Xlan) est servie par le serveur Harmony : l'audit ne la
   resout pas, et un acces direct depuis le poste n'est pas garanti. Le dire, et demander au
   collaborateur un chemin lisible pour ces sources.
4. **La version ERP ne vient jamais de `versioncible`.** `versioncible` est la version du runtime
   (mesure : `"X.48"` sur un projet X.13, `"X.04"` sur des projets X.2).
5. **Une connexion par usage.** La synchronisation du schema passe par la porte Harmony
   (`connexions.harmony`) ; les RecordSql et les requetes de lecture, par la porte ADO.NET
   (`connexions.ado_net`). L'hote de la ligne `//<hote>/<base>` de l'implicite n'est **pas** le serveur
   SQL : sur un poste en instance nommee, `sqlcmd -S <hote>` echoue alors que la base repond. Quand les
   deux portes visent des instances differentes, l'audit le signale : chaque usage prend la sienne, apres
   confirmation du collaborateur.

## Sans workspace ouvert

Une question posee hors workspace (aucun implicite, aucun `.dhpt`) n'a pas de contrat. Le skill
consommateur demande alors au collaborateur la version du client et le chemin du standard de cette
version, en une seule question ; il ne se rabat pas sur un chemin connu d'avance.

## Ce que le contrat n'est pas

- Ce n'est pas un fichier : les valeurs vivent dans la session, apres validation (protocole de session,
  etape 6). Les conventions stables du poste peuvent etre consignees en memoire (R-16) pour pre-remplir la
  validation suivante -- jamais pour s'en passer.
- Ce n'est pas une autorisation d'ecrire : il dit ou lire, pas ou modifier.
