# Mapping version / token de pack

La version d'origine n'est pas ecrite explicitement : elle est encodee dans le
**token de pack** des chemins standard de l'implicite du projet.

## Ou la lire

Dans `implicites<projet>.txt`, les chemins du standard :

```
/sources/v2019_erpX2b_sp212c/
/objets/v2019_erpX2b_sp212c/
/fichiers/v2019_erpX2b_sp212c/
```

Le token utile est `erpX2b` (motif `erp[Xx]<chiffres><suffixe>`).

## Regle de conversion token -> version installationSql

```
erp X <minor> <suffixe>
        |
        v
minor < 10  ->  X.<minor><suffixe>      (ex: erpX2b  -> X.2b ; erpX9 -> X.9)
minor >= 10 ->  x.<minor><suffixe>      (ex: erpX13  -> x.13 ; erpX11 -> x.11)
```

Le standard passe le `X` en **minuscule** pour les mineurs a deux chiffres
(`x.10` .. `x.13`), d'ou la bascule de casse.

## Pourquoi confirmer

Cette conversion est **heuristique** : casse, suffixes (`a`/`b`/`c`), service packs
et versions de transition (`W.3`, `W.4`) peuvent surprendre. Le script
`build_migration_plan.py` renvoie `origin`, `origin_pack_token` et un `warnings`
explicite. **Toujours faire confirmer la version d'origine au collaborateur** avant
de batir le plan ; en cas de doute, passer `--from <version>` a la main.

## Dossier des objets std

Le meme schema de token nomme les dossiers d'objets std :
`<racine>\Objets\v<annee>_erp<version>_<pack>\`. Les scripts
`.sql` a verifier sont ceux de la **version finale** (ex.
`v2026_erpX13_sp223c` pour une cible `x.13` SP223C).
