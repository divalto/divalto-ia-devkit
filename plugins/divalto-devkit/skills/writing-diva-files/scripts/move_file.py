#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deplace ou renomme un source Divalto en refusant d'ecraser la cible.

Usage:
    py writing-diva-files/scripts/move_file.py --source <a> --dest <b>
    py writing-diva-files/scripts/move_file.py --source <a> --dest <b> --copy
    py writing-diva-files/scripts/move_file.py --source <a> --dest <b> --force

POURQUOI CE SCRIPT EXISTE
-------------------------
C'est le dernier chemin par lequel une perte de source reste possible. Les garde-fous du
devkit -- avertissement d'ecrasement et sauvegarde de `write_file.py`, hook de blocage sur
`Edit`/`Write` -- ne couvrent que les outils d'ecriture. Un `mv`, un `cp`, une redirection
`>` ou un `Move-Item` les contourne **integralement** : le hook ne matche que `Edit|Write`,
jamais `Bash` ni `PowerShell`, et aucun script du skill n'est appele.

Le compilateur impose un nom **canonique** pour une surcharge (`Erreur 105`) ; ce nom peut
etre **deja pris** par un autre developpement, et un renommage l'ecrase. `Erreur(s)=0` ne dit
rien du code tiers efface.

CE QU'IL FAIT
-------------
Refuse par defaut si la cible existe, et **dit quoi faire** : lire et fusionner, jamais
ecraser. Avec `--force`, il sauvegarde la cible en `<cible>.devkit.bak` avant de l'ecraser,
et **annule si la sauvegarde echoue** -- ecraser apres avoir perdu le filet est exactement le
scenario que le filet couvre. Une copie `<cible>.bak` faite a la main n'est jamais touchee ;
`backup_replaced` dit si une sauvegarde precedente du devkit existait et vient d'etre remplacee.

Avant de toucher a la cible ou a sa sauvegarde, `--force` refuse une cible en lecture seule ou
cachee, et,
pour un deplacement, une source en lecture seule : Windows ne renomme pas sur une cible existante,
le deplacement copie donc la source sur la cible PUIS la supprime -- une source qu'on ne peut pas
supprimer laissait la cible remplacee sous un simple « Erreur », et une relance remplacait la
sauvegarde qui portait son ancien contenu. Si le transport echoue quand meme apres avoir ecrit la
cible (source tenue ouverte par un autre programme...), la cible retrouve ses octets d'avant, et
le message le dit.

Restaurer une sauvegarde du devkit (`--source x.dhsp.devkit.bak --dest x.dhsp`) : la source EST
la sauvegarde que `--force` poserait pour la cible, la creer la detruirait avant le transport.
Refus, avec la marche a suivre en deux temps -- sauver d'abord l'etat actuel de la cible
(`--copy` vers `x.dhsp.avant-restauration.bak`), puis restaurer avec `--force --no-backup`. La
destination n'est jamais laissee cachee : une sauvegarde du devkit l'est, et un source cache
n'est plus reinscriptible par les scripts du skill.

CE QU'IL NE FAIT PAS
--------------------
Il ne touche pas au contenu : ni encodage, ni fins de ligne. Un deplacement n'est pas une
reecriture. Pour modifier un fichier, c'est `patch_file.py` ou `write_file.py`.

Sortie JSON : {operation, source, dest, dest_existait, backup, backup_replaced, octets,
               transport_fidele}
Exit codes : 0 = succes, 1 = refus ou erreur utilisateur, 2 = erreur interne

CE QUE `transport_fidele` SIGNIFIE -- ET CE QU'IL NE SIGNIFIE PAS
----------------------------------------------------------------
`transport_fidele` repond a UNE question : la destination porte-t-elle les MEMES OCTETS
que la source (empreinte SHA-256 comparee apres coup) ? Il ne dit **rien** de la validite
du fichier. Le champ `verified` de `patch_file.py` / `convert_file.py` repond a l'autre
question -- encodage ISO-8859-1, CRLF, CRLF final, mojibake -- celle du `valid` de
`verify_encoding.py`.

Les deux sont independants : un `.dhsp` deja en UTF-8 + LF deplace ici rend
`transport_fidele: true` (le transport est fidele, il transporte fidelement un fichier
invalide) et reste refuse par `verify_encoding.py`. C'est pour cela que ce champ ne
s'appelle pas `verifie` : deux questions, deux noms. Pour la validite, enchainer
`verify_encoding.py --path <dest>`.
"""

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys

EXTENSIONS_DIVA = (".dhsp", ".dhsq", ".dhsd", ".dhsf", ".dhsi", ".dhse",
                   ".dhpt", ".dhps")

# Nom des sauvegardes que posent les scripts de ce skill (copie de write_file.py, vendoring
# intra-skill). Un nom a eux, pour ne jamais toucher une copie `<fichier>.bak` faite a la
# main par le collaborateur ; il finit par `.bak`, donc une regle d'ignore `*.bak` s'applique.
SUFFIXE_SAUVEGARDE = ".devkit.bak"


def empreinte(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def set_hidden_windows(path):
    """Masque le .bak sous Windows. Sans effet ailleurs, et jamais bloquant."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)
    except Exception:
        pass


def clear_hidden_windows(path):
    """Retire l'attribut cache sous Windows (copie de patch_file.py). Sans effet ailleurs,
    et jamais bloquant. Le transport recopie les attributs de la source : une sauvegarde du
    devkit, cachee, rendrait le source restaure invisible et non reinscriptible."""
    if os.name != "nt":
        return
    try:
        import ctypes
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        if attrs != -1 and (attrs & 0x02):
            ctypes.windll.kernel32.SetFileAttributesW(str(path), attrs & ~0x02)
    except Exception:
        pass


def est_cache(path):
    """Le fichier porte-t-il l'attribut cache (Windows) ? Faux ailleurs."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        return attrs != -1 and bool(attrs & 0x02)
    except Exception:
        return False


def est_lecture_seule(path):
    """Le fichier porte-t-il l'attribut lecture seule (Windows) ? Faux ailleurs : un renommage
    POSIX remplace la cible sans ecrire dedans ni supprimer la source a part."""
    if os.name != "nt":
        return False
    return not os.access(path, os.W_OK)


def remettre(path, octets, st):
    """Remet `path` dans l'etat lu avant le transport : octets, dates, lecture seule. La copie a
    pu lui donner les attributs de la source (lecture seule, cache), qui empechent d'y ecrire."""
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    clear_hidden_windows(path)
    with open(path, "wb") as f:
        f.write(octets)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.chmod(path, stat.S_IMODE(st.st_mode))


def refus_restauration(source, dest):
    """Le refus de restaurer une sauvegarde du devkit en une seule commande, avec la marche a
    suivre en deux temps (chemins entre guillemets : ils contiennent souvent une espace)."""
    garde = dest + ".avant-restauration.bak"
    print('REFUS: la source %s est la sauvegarde du devkit de %s : --force la detruirait en '
          'sauvegardant la cible a sa place.\n'
          '  Pour restaurer cette sauvegarde, en deux temps :\n'
          '    1. sauver l\'etat actuel de la cible : move_file.py --source "%s" --dest "%s" '
          '--copy\n'
          '       (si ce fichier existe deja, d\'une restauration precedente : le supprimer ou '
          'le renommer d\'abord)\n'
          '    2. restaurer : move_file.py --source "%s" --dest "%s" --force --no-backup'
          % (source, dest, dest, garde, source, dest), file=sys.stderr)


def deplacer(source, dest, copier=False, force=False, backup=True):
    if not os.path.isfile(source):
        print("Erreur: source introuvable : %s" % source, file=sys.stderr)
        return None, 1

    parent = os.path.dirname(os.path.abspath(dest))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)

    dest_existait = os.path.exists(dest)
    sauvegarde = None
    sauvegarde_remplacee = False
    octets_cible = None

    if dest_existait:
        if os.path.abspath(source) == os.path.abspath(dest):
            print("Erreur: source et destination sont le meme fichier.", file=sys.stderr)
            return None, 1
        # Restaurer une sauvegarde du devkit : la source EST la sauvegarde que --force
        # poserait pour la cible. La creer detruirait la source avant le transport -- bon etat
        # perdu, succes annonce. Detecte AVANT le refus generique, qui conseillerait --force.
        # Chemins compares une fois resolus (casse, nom court 8.3, jonction), pas par l'identite
        # du fichier : sur certains partages, deux fichiers distincts ont le meme numero (0).
        # Un chemin reseau vers le meme fichier echappe a cette comparaison : la garde par
        # l'effet, plus bas, le rattrape.
        place = dest + SUFFIXE_SAUVEGARDE
        if (backup or not force) and os.path.exists(place) and \
                os.path.normcase(os.path.realpath(source)) == \
                os.path.normcase(os.path.realpath(place)):
            refus_restauration(source, dest)
            return None, 1
        if not force:
            # Le refus est le comportement par defaut, et il porte la marche a suivre :
            # un message qui dit seulement « existe deja » laisse l'appelant inventer.
            print(
                "REFUS: la destination existe deja : %s\n"
                "  Un nom impose par le compilateur est un nom CANONIQUE : il peut "
                "appartenir a un autre developpement.\n"
                "  Lire la cible et FUSIONNER -- ne pas ecraser. Une compilation verte "
                "ne prouve pas qu'aucun code tiers n'a ete detruit.\n"
                "  Si l'ecrasement est bien voulu, le demander explicitement : --force "
                "(la cible est alors sauvee en %s)." % (dest, dest + SUFFIXE_SAUVEGARDE),
                file=sys.stderr)
            return None, 1
        # Verifier AVANT de toucher a la cible ou a sa sauvegarde. Sur une cible existante,
        # Windows ne renomme pas : le deplacement copie la source sur la cible, PUIS supprime la
        # source. Une source en lecture seule ne se supprime pas -- la cible etait deja remplacee
        # quand l'echec arrivait, et une relance remplacait la sauvegarde qui seule gardait son
        # ancien contenu. Une cible en lecture seule ne se remplace pas : sa sauvegarde serait
        # remplacee pour rien.
        if not copier and est_lecture_seule(source):
            print("REFUS: la source %s est en lecture seule : la deplacer sur une cible existante "
                  "ecrirait la cible, puis ne pourrait pas retirer la source. Rien n'a ete touche "
                  "(ni la cible, ni sa sauvegarde). Copier plutot (--copy : la source reste en "
                  "place), ou lever d'abord la lecture seule de la source." % source,
                  file=sys.stderr)
            return None, 1
        # Une cible cachee non plus : Windows refuse de la recreer (mesure).
        attribut = ("en lecture seule" if est_lecture_seule(dest) else
                    "cachee (attribut Windows)" if est_cache(dest) else None)
        if attribut:
            print("REFUS: la destination %s est %s : elle ne peut pas etre remplacee. Rien "
                  "n'a ete touche (ni la cible, ni sa sauvegarde). Si son remplacement est bien "
                  "voulu, lever d'abord cet attribut." % (dest, attribut), file=sys.stderr)
            return None, 1
        # L'etat de la cible avant le transport : de quoi la remettre si le transport echoue
        # apres l'avoir ecrite (plus bas), et la garde par l'effet de la sauvegarde.
        try:
            with open(dest, "rb") as f:
                octets_cible = f.read()
            stat_cible = os.stat(dest)
        except OSError:
            octets_cible = None              # la sauvegarde echouera aussi, et le dira
        if backup:
            sauvegarde = place
            # Garde par l'effet : la source peut etre cette sauvegarde sous un autre chemin
            # (partage reseau vers un fichier local...). On garde ses octets et ceux de la
            # cible ; si l'etape de sauvegarde a fait disparaitre la source ou y a mis les
            # octets de la cible, c'etait elle : on remet ses octets et on refuse. Si elle a
            # change autrement (enregistree ailleurs pendant ce temps), on ne reecrit rien.
            with open(source, "rb") as f:
                octets_source = f.read()
            source_cachee = est_cache(source)
            erreur = None
            try:
                sauvegarde_remplacee = os.path.exists(sauvegarde)
                if sauvegarde_remplacee:
                    os.remove(sauvegarde)
                shutil.copy2(dest, sauvegarde)
                set_hidden_windows(sauvegarde)
            except Exception as e:
                erreur = e
            lus = open(source, "rb").read() if os.path.isfile(source) else None
            if lus != octets_source:
                if lus is None or lus == octets_cible:
                    clear_hidden_windows(source)
                    with open(source, "wb") as f:
                        f.write(octets_source)
                    if source_cachee:
                        set_hidden_windows(source)
                    refus_restauration(source, dest)
                    return None, 1
                print("REFUS: la source %s a change pendant l'operation (enregistree ailleurs "
                      "pendant la sauvegarde de la cible ?) : rien n'a ete deplace, la cible est "
                      "intacte. Relancer la commande." % source, file=sys.stderr)
                return None, 1
            if erreur is not None:
                # Meme doctrine que write_file.py : pas de backup, pas d'ecrasement.
                print("Erreur: backup impossible (%s) -- operation ANNULEE, la cible est "
                      "intacte." % erreur, file=sys.stderr)
                return None, 1

    avant = empreinte(source)
    try:
        if copier:
            shutil.copy2(source, dest)
        else:
            shutil.move(source, dest)
    except Exception as e:
        print("Erreur: %s" % e, file=sys.stderr)
        # L'echec peut arriver APRES l'ecriture de la cible (copie, puis suppression de la
        # source qui echoue) : « Erreur » seul cacherait une cible remplacee. On la remet.
        if octets_cible is not None:
            try:
                with open(dest, "rb") as f:
                    remplacee = f.read() != octets_cible
            except OSError:
                remplacee = True
            if remplacee:
                try:
                    remettre(dest, octets_cible, stat_cible)
                    print("  La cible avait deja ete remplacee par la source : elle est remise "
                          "dans son etat d'avant (memes octets).%s"
                          % (" La source est restee en place." if os.path.isfile(source)
                             else ""), file=sys.stderr)
                except Exception as e2:
                    print("  ATTENTION: la cible %s est REMPLACEE par la source et n'a pas pu "
                          "etre remise (%s). Son contenu d'avant : %s. Le mettre a l'abri avant "
                          "toute relance -- une relance remplacerait cette sauvegarde."
                          % (dest, e2, (sauvegarde + " (fichier cache)") if sauvegarde else
                             "aucune sauvegarde (--no-backup)"), file=sys.stderr)
        elif not dest_existait and os.path.isfile(dest) and os.path.isfile(source):
            print("  La destination %s a ete creee (%s) ; la source est restee en place."
                  % (dest, "copie complete de la source" if empreinte(dest) == avant else
                     "copie interrompue : elle ne porte pas les octets de la source"),
                  file=sys.stderr)
        return None, 2
    clear_hidden_windows(dest)

    # Verifier plutot qu'annoncer : un deplacement qui ne transporte pas les memes octets
    # est un defaut silencieux (cf. la reecriture CRLF->LF de certains outils shell).
    # Le nom dit ce qui est mesure -- la FIDELITE DU TRANSPORT, pas la validite du
    # fichier : un source deja invalide arrive invalide, et c'est un transport fidele.
    transport_fidele = os.path.isfile(dest) and empreinte(dest) == avant
    # `octets` decrit la DESTINATION relue. Il se prenait sur la source, avant le
    # transport : identique sur un transport fidele, faux justement quand il ne l'est pas.
    taille = os.path.getsize(dest) if os.path.isfile(dest) else None

    return {
        "operation": "copy" if copier else "move",
        "source": os.path.abspath(source),
        "dest": os.path.abspath(dest),
        "dest_existait": dest_existait,
        "backup": os.path.abspath(sauvegarde) if sauvegarde else None,
        "backup_replaced": sauvegarde_remplacee,
        "octets": taille,
        "transport_fidele": transport_fidele,
        "avertissement": (None if transport_fidele else
                          "Les octets de la destination different de la source."),
    }, (0 if transport_fidele else 2)


def main():
    for _flux in (sys.stdout, sys.stderr):
        try:
            if hasattr(_flux, "reconfigure") and (_flux.encoding or "").lower() != "utf-8":
                _flux.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass

    p = argparse.ArgumentParser(
        description="Deplace ou renomme un source Divalto sans jamais ecraser en silence.")
    p.add_argument("--source", required=True, help="Fichier a deplacer")
    p.add_argument("--dest", required=True, help="Chemin de destination")
    p.add_argument("--copy", action="store_true",
                   help="Copier au lieu de deplacer (la source reste en place)")
    p.add_argument("--force", action="store_true",
                   help="Ecraser une destination existante (sauvee en <dest>.devkit.bak avant)")
    p.add_argument("--no-backup", action="store_true",
                   help="Avec --force : ne pas sauver la cible. A vos risques.")
    args = p.parse_args()

    res, code = deplacer(args.source, args.dest, copier=args.copy,
                         force=args.force, backup=not args.no_backup)
    if res is None:
        return code
    if os.path.splitext(args.dest)[1].lower() not in EXTENSIONS_DIVA:
        res["note"] = ("Extension hors des 8 extensions DIVA -- le contenu n'a pas ete "
                       "touche, mais ce script est prevu pour les sources Divalto.")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
