---
name: configuring-diva-mcp
description: >
  Configure les credentials du serveur MCP diva-mcp pour le partenaire integrateur. Le
  plugin marketplace livre un `.mcp.json` template (URL declaree, sans en-tete
  d'authentification). Ce skill demande interactivement les 3 elements de la cle API
  (site, env, ApiKey) au partenaire, construit le header `X-Api-Key` au format
  `{site}-{env}@{apikey}`, et patche le `.mcp.json` du plugin pour persister la config
  pour toutes les sessions Claude Code futures. A invoquer la premiere fois apres
  l'installation du plugin, ou en cas de cle expiree / 401 sur les outils
  `mcp__plugin_divalto-devkit_diva-mcp__*`, ou apres une mise a jour du plugin qui aurait restaure le
  template d'origine (perte des credentials). Triggers : "configure diva-mcp",
  "ma cle API diva", "diva-mcp 401 / unauthorized", "diva-mcp ne marche pas",
  "premier demarrage diva-mcp", "renouveler ma cle diva-mcp".
---

# configuring-diva-mcp

## Contenu

- [Quand utiliser ce skill](#quand-utiliser-ce-skill)
- [Workflow interactif](#workflow-interactif)
- [Scripts disponibles](#scripts-disponibles)
- [Apres ecriture : redemarrage obligatoire](#apres-ecriture--redemarrage-obligatoire)
- [Verification post-installation](#verification-post-installation)
- [References](#references)

---

## Quand utiliser ce skill

| Situation | Action attendue |
|-----------|-----------------|
| Premiere installation du plugin par un partenaire | Le `.mcp.json` est livre sans headers. Lancer ce skill pour les saisir. |
| `mcp__plugin_divalto-devkit_diva-mcp__*` retourne 401 / Unauthorized | La cle est probablement expiree ou rotated. Lancer ce skill pour saisir la nouvelle. |
| Mise a jour du plugin via marketplace | Le `.mcp.json` est restaure a son template, mais le hook `sync_mcp_key.py` reprend la cle au demarrage suivant. **Rien a faire** -- sauf si le MCP ne repond toujours pas apres un redemarrage. |
| Le partenaire change de site / d'environnement | Lancer ce skill pour mettre a jour les valeurs. |

---

## Workflow interactif

Etape 1 -- Localiser le `.mcp.json` du plugin
```
py configuring-diva-mcp/scripts/locate_mcp_json.py
```
Renvoie sur stdout un JSON `{path, exists, found_via}` : `path` est le chemin absolu du
`.mcp.json` chez le partenaire (`path: null` et la liste `tried[]` si rien n'est trouve,
exit 1). Utilise dans l'ordre :
1. `${CLAUDE_PLUGIN_ROOT}/.mcp.json` si la variable d'env est definie (cas du runtime
   plugin)
2. **Install marketplace** : `~/.claude/plugins/cache/<owner>/divalto-devkit/<version>/.mcp.json`
   (emplacement reellement charge par Claude Code) et
   `~/.claude/plugins/marketplaces/.../divalto-devkit/.mcp.json` -- version la plus recente d'abord
3. Recherche en remontant depuis le repertoire courant
4. Chemins par defaut Claude Code (`~/.claude/plugins/.../divalto-devkit/.mcp.json`)

> **CHECKPOINT 1** -- Verifier que le chemin renvoye est bien celui attendu (au sein
> du repertoire d'install du plugin). Si la detection echoue, demander au partenaire
> de fournir le chemin manuellement.

Etape 1 bis -- Chercher une cle deja saisie AVANT d'en redemander une
```
py configuring-diva-mcp/scripts/recover_credentials.py
```
Une mise a jour du plugin restaure le `.mcp.json` au modele livre : le bloc `headers`
disparait et le MCP cesse de repondre **sans aucun message**. Le reflexe -- relancer la
configuration -- fait ressaisir une cle que le partenaire n'a pas forcement sous la main.

L'install marketplace est **versionnee**
(`~/.claude/plugins/cache/<owner>/divalto-devkit/<version>/.mcp.json`) : la version
precedente peut encore porter la cle. Le script liste tous les emplacements, dit lesquels
en portent une, et n'affiche jamais la cle en clair -- seulement un masque et le couple
`site-env`, de quoi la reconnaitre.

> **Depuis le hook `sync_mcp_key.py`, cette etape ne devrait plus rien trouver a
> faire** : la reprise est automatique au demarrage de session. Elle reste utile pour un
> poste venant d'une version anterieure au hook, et comme verification quand le MCP ne
> repond pas.

> **CHECKPOINT 1 bis** -- Si une cle est retrouvee, la proposer au partenaire en citant
> le `site-env` et le masque : c'est a lui de confirmer que c'est la bonne. Ne jamais la
> reutiliser sans son accord.

Etape 2 -- Demander les 3 valeurs au partenaire via conversation

Claude doit poser les 3 questions en langage naturel (pas via AskUserQuestion : les
valeurs sont libres) :

1. **Site** : "Quel est le code site de votre installation Divalto ? (exemple :
   `699170`, `607123`, `599654`)"
2. **Environnement** : "Quel environnement ciblez-vous ? (`PROD`, `TEST`, `DEV`)"
3. **API Key** : "Collez votre cle API diva-mcp (fournie par Divalto, format :
   chaine alphanumerique). Elle sera ecrite en clair dans la configuration du plugin,
   chez vous, et nulle part ailleurs. Vous n'aurez rien d'autre a faire, y compris a la
   prochaine mise a jour. Si l'ecriture en clair vous derange, dites-le
   avant de la coller."

> **CHECKPOINT 2** -- Verifier que les 3 valeurs sont non vides et plausibles
> (site / env en majuscules sans espaces, apikey > 8 caracteres). Si une valeur
> semble incorrecte, redemander.

Etape 3 -- Ecrire les credentials dans le `.mcp.json`

Le script ecrit l'en-tete dans le `.mcp.json` de la version courante, et **nulle part
ailleurs** : ni registre, ni variable d'environnement, ni copie dans un autre
repertoire. Apres une mise a jour, le hook la recopie dans le `.mcp.json` de la nouvelle
version -- elle figure alors dans les deux, c'est le principe meme du montage.

**Ce qui se passe a la mise a jour.** Une mise a jour cree un NOUVEAU repertoire de
version, portant le `.mcp.json` du modele livre -- la cle n'y est pas. Mais Claude Code
**conserve l'ancien repertoire a cote du nouveau**, avec son fichier intact : le hook
`sync_mcp_key.py` (SessionStart) y reprend la cle au demarrage suivant.

**Le partenaire n'a rien a faire.** Aucune variable d'environnement a poser, aucune cle de
registre, aucune copie du secret ailleurs sur le disque.

> **PIEGE CLE `$$`** : sous bash, une cle contenant
> `$`, `$$` ou `!` passee en argument (`--apikey "..."`) est **interpretee par le shell
> AVANT Python** (`$$` -> PID du shell) et la cle est ecrite **tronquee/corrompue**.
> Toujours passer la cle **hors argv** : par stdin (recommande) ou par fichier.

Methode recommandee -- stdin (aucune interpretation shell) :
```
printf '%s' '<apikey>' | py configuring-diva-mcp/scripts/write_credentials.py \
    --mcp-path "<chemin>" --site "<site>" --env "<env>" --apikey-stdin
```

Ou par fichier temporaire (puis supprimer le fichier) :
```
py configuring-diva-mcp/scripts/write_credentials.py --mcp-path "<chemin>" \
    --site "<site>" --env "<env>" --apikey-file "<fichier>"
```

(`--apikey "<apikey>"` reste accepte mais **deconseille** sous bash ; si vraiment
utilise, entourer la cle de **guillemets simples**.)

Le script :
- Cree une copie `.mcp.json.bak` du fichier tel qu'il est, **seulement si elle n'existe pas
  encore** : un `.bak` deja present (celui d'une configuration precedente, ou une copie faite a
  la main) n'est jamais touche
- Lit le JSON existant
- Ajoute (ou remplace) le bloc `headers` dans la config de `diva-mcp` :
  ```json
  "headers": {
    "X-Api-Key": "<site>-<env>@<apikey>"
  }
  ```
- Ecrit atomiquement (write to `.tmp` puis rename)
- Sortie JSON sur stdout : `{"status": "ok", "mcp_path": "...", "backup": "...", "backup_preexistant": null, "header": "X-Api-Key: <site>-<env>@<cle masquee : 10 premiers...4 derniers>"}`

> **CHECKPOINT 3** -- Confirmer au partenaire que l'ecriture a eu lieu :
> - **Verifier la terminaison de la cle** : comparer les **4 derniers caracteres**
>   affiches dans le champ `header` de la sortie a la fin de la cle fournie par le
>   partenaire. S'ils **different**, la cle a probablement ete corrompue au transport
>   (expansion shell de `$` / `$$` / `!` via `--apikey`) -> relancer via `--apikey-stdin`.
>   C'est la **seule** verification fiable : aucune detection automatique n'est possible
>   une fois la cle recue par le script (un `$` peut aussi etre du **contenu legitime**
>   de la cle -- on ne peut donc ni la refuser ni deviner qu'elle a ete alteree).
> - Retour arriere : si `backup` est renseigne, ce fichier, cree par cet appel, porte le
>   `.mcp.json` d'avant l'ecriture -- le citer. Si c'est `backup_preexistant` qui l'est, ce
>   `.bak` existait deja et n'a pas ete touche : il porte un etat plus ancien (configuration
>   precedente, ou copie faite a la main), pas celui d'avant cet appel, qui n'est sauvegarde
>   nulle part -- le dire au partenaire.
> - Rappeler qu'il faut **redemarrer Claude Code** pour que le `.mcp.json` soit pris en compte.

---

## Scripts disponibles

| Script | Role |
|--------|------|
| `locate_mcp_json.py` | Trouve le `.mcp.json` du plugin, **install marketplace comprise** (`cache/.../<version>/` et `marketplaces/...`). Sortie : JSON `{path, exists, found_via}` sur stdout (`path: null` et `tried[]` si rien n'est trouve, exit 1). `--dry-run-show-candidates` liste les chemins testes. |
| `recover_credentials.py` | Liste tous les `.mcp.json` du poste (**versions du cache comprises**) et dit lesquels portent deja une cle -- masquee, jamais en clair. A lancer **avant** de redemander une cle. Exit 0 si une cle est retrouvee, 1 sinon. |
| `write_credentials.py` | Patche le `.mcp.json` avec le bloc `headers`. La cle n'est recopiee nulle part ailleurs : c'est le hook `sync_mcp_key.py` qui la reprend apres une mise a jour. Cle via `--apikey-stdin` / `--apikey-file` (recommande : evite l'expansion shell de `$$`) ou `--apikey`. Atomic write + backup `.bak` cree seulement s'il n'existe pas (jamais ecrase ; `backup_preexistant` nomme celui qui existait deja). |

Tous les scripts : `argparse` + sortie JSON sur stdout + exit codes (`0` succes, `1`
erreur applicative, `2` erreur d'usage).

---

## Apres ecriture : redemarrage obligatoire

Le `.mcp.json` est lu **uniquement au demarrage de Claude Code**. Aucun rechargement
runtime. Apres ecriture par ce skill :

1. Le partenaire ferme **tous** les processus Claude (via le gestionnaire des taches si
   besoin, pas seulement la fenetre -- cf. piege « shadowing » ci-dessous)
2. Relance Claude Code
3. Au demarrage, `.mcp.json` est parse, le bloc `headers` est present, diva-mcp se
   connecte avec authentification
4. Test : appeler `mcp__plugin_divalto-devkit_diva-mcp__get_schema(version="X.13")` (toute version couverte,
   X.7 a X.13 : ce test ne demande pas de confirmation) -- doit repondre sans 401. Ne pas tester par un
   autre outil : une erreur « Type with name ... not found » vient du serveur, pas de la cle

Si le 401 persiste apres redemarrage :
- Le format `<site>-<env>@<apikey>` est-il accepte par le serveur ? Verifier avec
  Divalto (cf. `reference/credentials-format.md`)
- La cle est-elle active ? (peut etre revoque cote serveur)
- L'URL `https://mcp-diva.divaltocloud.com` est-elle joignable depuis le poste ?

---

## Verification post-installation

Si, apres redemarrage, les outils `mcp__...diva-mcp__*` **n'apparaissent pas** (ou
restent indisponibles) alors que les credentials sont corrects, le serveur a peut-etre
ete **neutralise au chargement** (« shadowing with no-ops ») ou `settings.json` est
corrompu (BOM UTF-8).

> **CHECKPOINT 4** -- Diagnostic rapide : chercher `shadowing` ou `remote: 0` dans le
> `main.log` de Claude Code. Si present, diva-mcp n'est pas charge -> appliquer
> [reference/post-install-checks.md](reference/post-install-checks.md) (diagnostic
> main.log, piege BOM `settings.json`, redemarrage complet).
> **Le shadowing depend de la version de Claude Code** : aucun contournement n'est
> documente ; la procedure officielle est a confirmer avec l'equipe IA Divalto.

---


---

## Ce qui se passe a la mise a jour du plugin -- rien a faire

Le hook `sync_mcp_key.py`, declare sur `SessionStart` dans `hooks/hooks.json`, travaille
dans les deux sens a chaque demarrage de session :

| Situation | Ce qu'il fait |
|---|---|
| le `.mcp.json` porte deja une cle | rien, et il se tait |
| le `.mcp.json` a ete restaure au modele (mise a jour) | il reprend la cle dans le repertoire de la version precedente -- la plus recente qui en porte une -- et l'ecrit |
| aucune version precedente n'a de cle | il ne touche a rien : c'est a ce skill de prendre le relais |

**Il reprend l'en-tete, pas le fichier.** Recopier l'ancien `.mcp.json` en entier
ecraserait ce que la nouvelle version apporte -- une URL changee, un serveur ajoute.

Il n'affiche jamais la cle, et il ne fait **jamais** echouer une session : toute erreur
interne est avalee. Garde par `hooks/tests/test_sync_mcp_key.py` (14 cas).

> **Mesure qui fonde ce montage**, faite sur ce plugin et non par analogie. Une vraie mise
> a jour (`claude plugin update divalto-devkit@divalto`, 0.0.2 -> 0.1.1) donne :
>
> ```
> cache/divalto/divalto-devkit/0.0.2/   conserve, avec son en-tete X-Api-Key intact
> cache/divalto/divalto-devkit/0.1.1/   cree, .mcp.json du modele livre, sans en-tete
> ```
>
> Le defaut est donc exactement reproduit -- et la cle est encore la, a cote. Le hook
> lance depuis `0.1.1` la reprend et le dit. Si Claude Code venait un jour a supprimer
> l'ancien repertoire avant la premiere session suivant la mise a jour, la cle serait a
> ressaisir **une fois** : le comportement d'aujourd'hui, jamais pire.

## References

- [reference/credentials-format.md](reference/credentials-format.md) -- Format du
  header `X-Api-Key`, comment obtenir une cle, qui contacter chez Divalto en cas de
  probleme.
- [reference/post-install-checks.md](reference/post-install-checks.md) -- Diagnostic
  shadowing / BOM, redemarrage complet, et garde-fou
  de version ERP (AskUserQuestion).
