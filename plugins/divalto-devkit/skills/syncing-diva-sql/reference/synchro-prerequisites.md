# Prerequis synchronisation SQL

## Contenu

- Ce que `synchroauto` lance reellement
- Le code de retour ne vaut pas verdict
- Preconditions techniques
- Preconditions fonctionnelles
- Erreur code 3 -- Working directory incorrect
- Enchainement buildall → select_environment → synchroauto

Cette page est le **pre-check** : ce qu'il faut avoir verifie avant d'annoncer au
collaborateur qu'une synchro est lancable en ligne de commande.

---

## Ce que `synchroauto` lance reellement

`xwin7 -action synchroauto` ne synchronise pas lui-meme. Il lance
**`xpsqlautosynchro.dhop`** (repertoire systeme Divalto, `C:\divalto\sys`), qui
**ping `xpsqlsynchro.dhop`**. Les deux doivent etre presents et demarrables.

Savoir cela est ce qui rend le diagnostic possible : quand la synchro « ne fait
rien », la question n'est pas « pourquoi le dictionnaire n'est pas passe » mais
« est-ce que `xpsqlautosynchro.dhop` a demarre ».

> **Piege de graphie.** Le rapport `-output` ecrit le nom du programme autrement
> que le fichier sur disque : la ligne `[INFO]` porte `XpslAutoSynchro.dhop`
> (`psl`) alors que le fichier s'appelle `xpsqlautosynchro.dhop` (`psql`).
> Chercher le fichier sur la graphie du rapport ne donne rien -- ce n'est pas un
> programme manquant.

---

## Le code de retour ne vaut pas verdict

- **TOUJOURS parser le log.** Le code de retour de `xwin7` ne vaut pas verdict : seul
  `[TOTAL_ERRORS]N` du log fait foi.
- Ne jamais enchainer sur « la synchro a reussi » au vu du seul code de retour,
  ni dans un script PowerShell, ni dans un raisonnement.

Si un symptome renvoie a la configuration du poste (installation Divalto declaree,
chemins systeme), le **decrire comme symptome** et laisser le collaborateur le
verifier avec ses outils : ce skill ne lit aucune configuration systeme du poste.

---

## Preconditions techniques

### 1. Compilation buildall avec 0 erreur

La synchronisation SQL opere sur les **objets compiles** par buildall. Si la
compilation contient des erreurs, les objets sont incoherents et la synchronisation
produirait des resultats invalides (tables manquantes, colonnes incorrectes).

**Verification** :
```bash
py compiling-diva-projects/scripts/parse_compilation.py \
    --path "chemin/rapport_buildall.txt"
```
→ `"success": true` et `"errors": 0` requis.

### 2. Working directory = C:\divalto\sys

xwin7 synchroauto **exige** que le repertoire courant soit `C:\divalto\sys`. Sans
cela, erreur code 3.

```powershell
$SavedDir = Get-Location
Set-Location "C:\divalto\sys"
# ... synchroauto ...
Set-Location $SavedDir
```

**Important** : toujours sauvegarder et restaurer le repertoire courant.

### 3. Meme projet et profil que buildall

Le fichier `.dhpt` doit etre **valide** (voir managing-diva-projects). Les parametres
`-project` et `-profile` doivent etre **identiques** a ceux du buildall precedent. Synchroauto opere sur les objets compiles dans le repertoire de
sortie lie au profil.

### 4. xwin7.exe accessible

`C:\divalto\sys\xwin7.exe` doit exister et etre executable.

### 5. Script .ps1 en ISO-8859-1

Si le profil contient un accent (`développement`), le script PowerShell
doit etre encode en ISO-8859-1 (pas UTF-8). Sinon xwin7 ne reconnait pas le profil.

### 6. Les deux programmes de synchro presents

`xpsqlautosynchro.dhop` et `xpsqlsynchro.dhop` dans le repertoire systeme Divalto.

### `fhsqldivalto.dhfi` : ce n'est PAS une precondition (refute par la mesure)

La documentation Divalto le fait deposer par l'installateur dans le repertoire systeme.
**Mesure du 2026-09-29** :
sur un poste ou ce fichier est **absent** du repertoire systeme Divalto, des synchros
lancees **en ligne de commande** (`synchroauto`) ont reussi. Son absence n'empeche donc
pas la synchro en CLI.

Le rapport d'une synchro reussie porte bien une etape « Chargement du fichier
fhsqldivalto » : ce qu'elle charge, et d'ou, n'est pas etabli ici.

---

## Preconditions fonctionnelles

Elles sont dans le **parametrage de l'ERP**, et ce skill n'en verifie aucune
automatiquement. La documentation Divalto les donne (Xlan SQL, « Synchronisation du schema
de la base », pages « Description » et « Mise en oeuvre ») ; les deux messages cites plus bas
sont releves dans `xpsqlautosynchro.dhop`, l'objet installe d'un poste.

### 1. La connexion a la base est configuree, la base est dans la table des serveurs

La documentation demande d'« avoir correctement configuré la connexion à la base dans XPSQL
(base de données, type de base) ». La table des serveurs vit dans `divaltoserver.cfg` -- ou dans
`fconfig.dhfd` sur un poste qui n'a ni `divaltoserver.cfg` ni `divaltopath.cfg` : la
documentation Harmony dit que, ces fichiers presents, fconfig n'est plus utilise (detail dans
`understanding-integrator-workspace`). `xpsqlautosynchro.dhop` porte ce message ; s'il sort sur
lui, chercher la base visee dans cette table :

```
Aucune base de trouvee dans la table des serveurs
```

### 2. Seuls les fichiers dont la fiche FHSQL est valide sont synchronises

**Seuls les fichiers dont la fiche FHSQL est valide** et dont le **numero de version
est renseigne** sont synchronises. Les autres **ne sont pas synchronises** : « La
synchronisation concerne tous les fichiers dont la fiche paramètre est « valide » et dont le
numéro de version est renseigné » (page « Description ») ; la fiche est celle du fichier
paramètre `FHSQL.dhfi`.

### 3. Les utilisateurs sont deconnectes

La synchro ouvre les fichiers en **mode reserve** : les utilisateurs doivent etre
deconnectes (page « Mise en oeuvre » : « le traitement ouvre les fichiers concernés par la
synchronisation en mode « réservé » »).

### 4. Une sauvegarde complete de la base, avant toute synchro

La page « Mise en oeuvre » demande d'« avoir fait une sauvegarde complète de la base de
données » avant de lancer la synchronisation, quelle qu'elle soit : « s'il se produit une
erreur ou une interruption au cours de la synchronisation, il y a un risque d'incohérence
entre le dictionnaire de données et le schéma de la base ». Apres une erreur fatale du
serveur SQL, la meme page demande de restaurer la base avant de relancer.

### La question que porte le programme

`xpsqlautosynchro.dhop` porte aussi la question « Voulez-vous lancer la synchronisation ? ».
Ce skill ne lit ni ne modifie lui-meme **aucune cle de registre** ; `-select_environment`,
lui, en met a jour (voir SKILL.md).

---

## Erreur code 3 -- Working directory incorrect

**Symptome** : synchroauto retourne une erreur code 3, rapport vide ou incomplet.

**Cause** : le working directory n'est pas `C:\divalto\sys` au moment de l'appel.

**Solution** : `Set-Location "C:\divalto\sys"` avant d'appeler xwin7 synchroauto.

---

## Enchainement buildall → select_environment → synchroauto

Pattern type. `-select_environment` fait partie de la forme **nominale** : sans lui,
la synchro porte sur un environnement arbitraire et le rapport rend quand meme
`[TOTAL_ERRORS]0`.

```powershell
# 1. Compiler
xwin7 -action buildall -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') -output ('"' + $LogBuild + '"') -outputall | Out-Null

# 2. Verifier 0 erreur
$content = Get-Content $LogBuild
if ($content -match 'Erreur\(s\)=0') {
    $SavedDir = Get-Location
    Set-Location "C:\divalto\sys"

    # 3. Repartir d'un rapport vierge, et fixer l'environnement actif
    Remove-Item $LogSynchro -ErrorAction SilentlyContinue
    xwin7 -select_environment ('"' + $Environnement + '"') -outputall | Out-Null

    # 4. Synchroniser -- guillemets ECRITS dans chaque valeur (voir SKILL.md)
    $Sortie = '"' + $LogSynchro + '"'
    xwin7 -action synchroauto -project ('"' + $Projet + '"') -profile ('"' + $Profil + '"') -output $Sortie -outputall | Out-Null

    Set-Location $SavedDir

    # 5. Parser le log -- le code de retour de xwin7 ne vaut PAS verdict
    py syncing-diva-sql/scripts/parse_synchro.py --path $LogSynchro
} else {
    Write-Host "Compilation en erreur, synchro annulee"
}
```
