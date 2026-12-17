# Format des issues GitHub generees

## Titre

```
[ws-xxxxxxxx R-NNN] <titre court de l'entree RETEX>
```

Exemples :
- `[ws-0a1b2c3d R-001] Naming RaceChien OK + parametre --nomrecordsql`
- `[ws-0a1b2c3d R-019] Pattern FK callback dhsf_add_fk.py corrige (R-005 + R-011)`

`ws-xxxxxxxx` est le **jeton du workspace** : `ws-` et 8 caracteres hexadecimaux tires au
hasard au premier envoi, ecrits dans `.retex-workspace-id` a cote du `RETEX-skills.md`, jamais
derives d'un nom ou d'un chemin. Deux workspaces qui ont chacun un `R-011` donnent deux titres
distincts ; le jeton dit « meme workspace que les autres `ws-0a1b2c3d` », pas lequel. Une issue
creee avant le jeton garde son titre `[R-NNN] ...` : ni l'envoi ni ses mises a jour ne la
retitrent. Le fichier supprime, un nouveau jeton est tire : les issues creees ensuite changent
de prefixe, celles d'avant gardent le leur.

## Labels

Trois sources de labels :

1. **labels_default** : toujours appliques (defaut `["retex"]`)
2. **labels_categorie** : derive de la valeur du champ `Categorie` de l'entree
3. **labels_severite** : derive de la valeur du champ `Severite`

Si plusieurs valeurs de categorie sont mentionnees (`SUGGESTION + BUG-SKILL`), tous les
labels correspondants sont ajoutes.

Les labels doivent **preexister** dans le repo cible. Ce que fait `gh issue create` sur un
label absent du depot n'est **pas mesure** ici : ce skill a porte les deux affirmations
contraires (echec franc « label not found », ou issue creee sans ce label). Le message
« label not found » a ete observe ; que l'issue soit alors creee ou non ne l'a pas ete.
Creer les labels avant le premier push (liste ci-dessous) evite la question.

**Droits requis** : poser un label exige le droit `triage` ou `push` sur le repo. Un compte
en lecture seule (`pull` uniquement) voit ses labels **ignores silencieusement** par GitHub
a la creation (`gh issue create --label X` sort en code 0 sans avertissement). Voir
[setup-gh-cli.md](setup-gh-cli.md) pour le detail des droits et la reserve sur `triage`.

Ce que le skill en fait, a chaque etage :

| Etage | Ce qu'il rend |
|-------|---------------|
| `init_config.py` | `viewer_permission`, `labels_applicables`, `avertissement` -- lus **a la configuration**, et a chaque relance du script ; si la lecture echoue, la raison rendue par `gh` |
| `push_entry.py` | `labels_requested` (deduits de l'entree), `labels_applied` (relus sur l'issue, `null` si la relecture n'a pas abouti), `warning`, `error`. Des labels manquent a la creation : action `pending-labels`, exit 1. Mode `--relabel --issue N` : pose les manquants, relit |
| `push_new_entries.py` | les memes champs par entree ; une issue creee sans tous ses labels dans `errors` (avec son numero et son URL) et suivie `pending-labels` ; `droit_compte` (droit `READ` / `NONE`, lu **avant le premier push du passage**, une seule fois), `warnings`, `labels_rattrapes`, `labels_en_attente`, `renumerotations`, `entetes_decollees`, `avertissements_lecture`, `perimetre_non_applique`, `workspace_non_initialise` dans la sortie, **apres** `pushed`, `skipped` et `errors` ; lignes `ERROR` / `WARN` / `OK rattrapage` dans `.retex-push.log` |
| hook `push_retex_to_github.py` | redirige la sortie du push vers `.retex-push.out.log` |

> Le champ `labels` n'existe plus dans la sortie de `push_entry.py` : le meme nom y
> designait les labels **poses** a la creation et les labels **demandes** sur les autres
> chemins. Un consommateur ne pouvait pas savoir lequel il tenait.

La categorie et la severite sont portees **en clair dans le corps** de l'issue (voir le
gabarit ci-dessous) : l'information n'est donc jamais perdue, meme sans un seul label.

A creer une fois pour toutes dans le repo cible :

```bash
gh label create retex --color "0075ca" --description "Retour d'experience partenaire"
gh label create bug-skill --color "d73a4a" --description "Bug dans un skill"
gh label create bug-doc --color "e99695" --description "Bug dans la documentation d'un skill"
gh label create suggestion --color "a2eeef" --description "Suggestion d'amelioration"
gh label create env --color "fef2c0" --description "Probleme d'environnement"
gh label create claude-tool --color "c5def5" --description "Outil Claude Code lui-meme"
gh label create severite:critique --color "b60205"
gh label create severite:haute --color "d93f0b"
gh label create severite:moyenne --color "fbca04"
gh label create severite:basse --color "0e8a16"
gh label create severite:info --color "c5def5"
```

## Ce qui part

Le depot recoit le journal du **devkit**. Une entree reste dans le journal local -- `skipped`,
raison `hors-perimetre-plugin`, jamais suivie, donc revue a chaque envoi -- quand son champ
`Skill(s)` cite au moins un nom et **qu'aucun** n'est un nom du plugin. Elle part sinon :

| Champ `Skill(s)` | Part ? |
|---|---|
| un skill du plugin, un hook, `divalto-devkit`, `diva-mcp`, `divalto-devkit-init`, ou un fichier du plugin (`install.py`, `hooks.json`, `.mcp.json`, `RETEX-skills.md`) | oui |
| un nom du plugin et d'autres noms (entree mixte) | oui, entiere |
| aucun nom (« aucun », « aucun (verification manuelle de code DIVA) ») | oui : c'est le signal d'un skill qui manque |
| uniquement des noms etrangers au plugin (skill maison, autre plugin) | non |

- **Un nom**, c'est un mot a tiret (`mot-mot`, la forme des skills) ou un nom du plugin ecrit tel
  quel. Ne sont pas des noms : un identifiant (`R-NNN`, `abc-12`), une date, `utf-8`,
  `iso-8859-1`, `e-mail`, et le gabarit `nom-du-skill`. Un nom etranger cite **entre
  parentheses** (une note) ne compte pas ; un nom du plugin y compte.
- **Les noms du plugin sont lus sur le disque a chaque envoi** : les repertoires de `skills/`
  qui portent un `SKILL.md`, les hooks livres (`hooks/*.py`, nom et radical), et les noms
  ci-dessus. Correspondance exacte, en minuscules : un nom mal ecrit reste local, et se voit
  dans `skipped` ou avec `--dry-run`. Le filtre vaut aussi pour une entree deja publiee : sa
  mise a jour reste locale tant qu'elle ne cite que des noms etrangers.
- **Si la liste ne peut pas etre lue** (plugin incomplet), le filtre n'est pas applique et la
  sortie le dit (`perimetre_non_applique`) : tout part, comme avant le filtre, plutot que rien
  en silence.

## Body

Template (markdown) :

```markdown
> RETEX pousse automatiquement via le skill `pushing-retex-to-github`.
> Source : `RETEX-skills.md`.

**Categorie** : <valeur du champ Categorie> | **Severite** : <valeur du champ Severite>

## Resultat

<contenu du champ Resultat>

## Skill(s) concerne(s)

<contenu du champ Skill(s)>

## Description

<contenu du champ Description>

## Reproduction

<contenu du champ Reproduction>

## Contournement

<contenu du champ Contournement>

## Suggestion

<contenu du champ Suggestion>

---

_Date d'origine : YYYY-MM-DD_
_ID local : R-NNN_
_Workspace : ws-xxxxxxxx_
_Hash : <sha1 complet, 40 caracteres>_
```

**Le depot cible peut etre public.** Le corps ne publie ni le chemin du `RETEX-skills.md` --
seulement son **nom** --, ni aucune identite : GitHub montre deja le compte qui a cree
l'issue. Le workspace n'est designe que par son jeton opaque (`ws-xxxxxxxx`, voir le titre).

Les champs partent tels que l'entree les porte, a une exception pres : ce qui designe le
poste ou le client. Claude l'ecrit deja sous une forme generique en redigeant l'entree
(`{workspace}/sources/...`, `le client`) ; a l'envoi, un filet remplace ce qui reste dans le
titre et dans le corps ENTIER, en dernier -- tous les champs, `Skill(s)` compris, bandeau et pied
de page compris --, sans toucher au fichier local ni au hash. Les libelles que le script
fabrique (intitules, bandeau, `_Workspace : ..._`, `_Hash : ..._`) restent tels quels : le pied
de page sert a retrouver l'issue. Ce qui part ou reste local ([Ce qui part](#ce-qui-part)) se
decide, lui, sur le texte d'origine. Les remplacements s'ecrivent entre accolades : une forme en
chevrons ressemble a une balise HTML, et l'affichage d'une issue peut la retirer.

| Dans le texte | Publie comme |
|---|---|
| un chemin sous la racine du workspace (repertoire du `RETEX-skills.md`), sous toutes ses graphies | `{workspace}` suivi du chemin relatif : ses sous-dossiers (`sources`, `objets`...) sont generiques. Seul ce chemin garde ses dossiers |
| tout autre chemin absolu, quelle que soit sa forme : lecteur (`X:\...`, `X:/...`), Git Bash (`/c/...`), `/mnt/<lecteur>/...`, partage (`\\serveur\...`, `//serveur/...`), `\\?\...`, `file://...`, `/home/<session>/...` -- profil Windows compris --, et tout chemin qui part d'une variable (`~/...`, `%NOM%\...`, `$env:NOM\...`, `$NOM/...`, `${NOM}/...`) | `{chemin du poste}` suivi du seul nom de fichier, s'il y en a un : aucun dossier, aucun nom de serveur ni de session ne part |
| une adresse e-mail | `{adresse}` |
| le nom du dossier du workspace (le plus souvent celui du client), en mot entier : un `_` le separe (dossier `Zzacme` : `Zzacme_X13` devient `{client}_X13`), une lettre, un chiffre ou un tiret le prolonge (`naming-zzacme-x` reste intact) | `{client}` ; jamais si ce nom est un mot technique : nom du plugin ou d'un skill, `diva`, `divalto`, `erp`, numero de version (`x13`, `x.13`, `v7`...), mot de moins de 4 lettres |

Un dossier suivi du separateur du chemin peut porter n'importe quel caractere, sur la meme ligne :
plusieurs mots (`OneDrive - <societe>`), une apostrophe, une virgule, des parentheses
(`L'Atelier du Bois`, `Dupont, Fils et Cie`) ; il part en entier. En fin de chemin, le dernier
dossier part avec les mots qui le suivent et commencent par une majuscule ou un chiffre
(`Clients\Societe Exemple`) ; un mot en minuscules qui le suit (`Clients\Societe exemple`), ou ce
qui suit une apostrophe, une virgule ou une parenthese, reste dans la phrase.

Ce filet ne reconnait que ces formes : un nom de serveur ecrit hors d'un chemin, ou un nom de
client qui n'est pas celui du dossier, part tel quel. N'en ecrire aucun dans une entree.

## Mise a jour d'une entree existante

Quand le contenu d'une entree change (hash different), aucune issue n'est creee. Le push lit
d'abord l'issue (`gh api repos/<depot>/issues/<n>`, lecture seule) :

| L'issue | Ce que fait le push |
|---|---|
| fermee | **rien** : ni edition ni commentaire (`skipped`, raison `issue-fermee`) ; la fiche de suivi est gardee telle quelle, l'issue relue au passage suivant. Un cas qui se represente fait une nouvelle entree, donc une nouvelle issue |
| ouverte, creee par cette version (sa fiche de suivi memorise le titre pose) | titre et corps **remplaces** par la version corrigee (`gh issue edit`), puis le commentaire ci-dessous, en trace. Le titre n'est remplace que s'il est encore celui que l'envoi avait pose (retouche depuis, il est garde) ; le corps, que s'il porte encore le hash de la version precedente et le jeton de la fiche |
| ouverte, creee avant (fiche sans titre memorise) | le commentaire seul, comme auparavant : ni titre ni corps ne sont reecrits |
| illisible (supprimee, reseau) | rien : l'erreur est dans `errors`, la fiche est gardee, la meme mise a jour est retentee au push suivant |

La sortie le dit : `resync` (`{"titre": ..., "corps": ...}`, `null` sans objet) et, quand un
remplacement n'a pas eu lieu, un `warning` qui dit pourquoi. Une edition refusee par GitHub
n'empeche pas le commentaire -- publie une seule fois par version --, mais l'entree sort en
erreur (`edition-refusee`) : la fiche de suivi n'avance pas, et la mise a jour est retentee au
push suivant. Un titre corrige seul (hash inchange) est repris sur une issue ouverte creee par
cette version, par `gh issue edit --title`, sans commentaire (refuse, il est retente aussi).
Le rattrapage des labels (`--relabel`) ne pose rien non plus sur une issue fermee : l'attente est
gardee, avec la raison `issue fermee : labels non poses`.

Le commentaire :

```markdown
**Mise a jour de l'entree RETEX (nouveau hash : `<8 chars>`)**

---

<corps complet de l'entree mise a jour, meme template que ci-dessus>
```

### La ligne de classification

```
**Categorie** : BUG-SKILL | **Severite** : HAUTE
```

Trois proprietes, et chacune a une raison :

1. **Inconditionnelle.** Une entree sans categorie porte la ligne quand meme, avec
   `_(non renseignee)_`. Une ligne qui n'apparait que parfois n'est pas un format : un
   script qui la cherche ne pourrait pas distinguer « absente » de « vide ».
2. **Avant le premier titre.** C'est la zone que GitHub montre dans l'apercu d'une liste
   d'issues -- c'est-a-dire la ou on trie.
3. **Verbatim.** La valeur du RETEX est reprise telle quelle, notes entre parentheses et
   categories multiples comprises (`SUGGESTION + BUG-SKILL (au depart SUGGESTION)`). Les
   labels, eux, decoupent et normalisent ; le corps, non.

Relecture par un script :

```python
re.search(r"^\*\*Categorie\*\* : (.+?) \| \*\*Severite\*\* : (.+?)$", corps, re.MULTILINE)
```

Cette ligne n'entre dans **aucun hash** : le hash d'une entree ne porte que ses 8 champs.
L'ajouter n'a donc declenche aucun faux « modifie » sur les issues deja poussees.

## Cas limites

| Cas | Comportement |
|-----|--------------|
| Champ `Categorie` absent | Aucun label categorie ajoute |
| Champ `Severite` absent | Aucun label severite ajoute |
| Categorie inconnue (ex `META`) | Label brut `categorie:meta` ajoute |
| Severite inconnue | Label brut `severite:<valeur>` ajoute |
| Caracteres speciaux dans titre | Echappes pour `gh issue create --title` |
| Body > 65k chars (limite GitHub) | Tronque a 59 000 caracteres, suivi de `_[Tronque -- corps original > 60k chars]_` |
| Entree `Categorie=OK` | **Non poussee** : par convention une entree OK ne devient pas une issue. `push_new_entries.py` la met dans `skipped` (reason `categorie-ok-non-poussable`) avant tout appel `gh`, y compris la forme `OK (note)` (parenthese retiree) |
| Entree qui ne cite que des noms etrangers au plugin | **Non poussee** : `skipped`, raison `hors-perimetre-plugin`, jamais suivie (revue a chaque envoi). Voir [Ce qui part](#ce-qui-part) |
| Config trouvee, aucun suivi `.retex-pushed.json` a cote du RETEX (workspace non initialise) | Rien n'est envoye : le message est dans `errors`, code 1, aucun suivi cree. `--dry-run` montre ce qui partirait et porte le meme message (`workspace_non_initialise`) ; `--backfill --yes-i-want-to-push-everything` part |
| Compte sans droit `triage`/`push` | Labels ignores silencieusement par GitHub -> action `pending-labels` : `labels_applied` porte les labels reels, `error` nomme les manquants ; `push_new_entries.py` met l'entree dans `errors` avec son issue, la suit `pending-labels`, et un push ulterieur fait avec le droit pose les manquants (`--relabel`). Categorie et severite restent dans le corps. |
| Relecture des labels impossible (`gh` injoignable, timeout) | `labels_applied: null` et un `warning` « labels non verifies » : on ne sait pas, et on le dit -- sans annoncer d'ecart, qui n'est pas mesure. `null` (non mesure) et `[]` (mesure, rien de pose) sont deux etats differents. L'entree est suivie `pending-labels` et relue au push suivant. |
| Mise a jour (`--update`) d'une issue dont les labels different de ceux que l'entree implique | `warning` qui nomme l'ecart, **sans l'imputer au droit** : ce chemin commente l'issue et ne pose aucun label. |
| Issue fermee, entree modifiee | Rien n'est envoye (`skipped`, `issue-fermee`) |
| En-tete `### R-NNN` collee a la fin de la ligne precedente | L'envoi insere le saut de ligne et la ligne vide qui manquent dans le fichier (rien s'il a change pendant l'envoi) et l'annonce (`entetes_decollees`) ; jamais en `--dry-run`, ou l'entree est lue en memoire et l'avertissement sort dans `avertissements_lecture` |
| Chemin du poste dans un champ | Remplace a l'envoi (voir « Le depot cible peut etre public ») ; le fichier local n'est pas touche |
| Accents (é è à ç) ou caractere hors cp1252 | Corps envoye via fichier UTF-8 (`gh --body-file`), captures `subprocess` en `encoding="utf-8"` -> pas de mojibake, pas de crash |
| Nom de champ accentue (`Résultat`, `Catégorie`, `Sévérité`) | Tolere par le parser -> valeur extraite, hash stable (pas de faux `update`) |
