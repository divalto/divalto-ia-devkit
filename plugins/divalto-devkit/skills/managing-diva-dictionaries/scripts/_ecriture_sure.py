#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ecrire un fichier DIVA sans jamais pouvoir le perdre.

POURQUOI CE MODULE EXISTE
-------------------------
`open(path, "w")` **tronque le fichier a 0 octet des l'ouverture**, avant que la moindre
donnee ne soit ecrite. Les scripts qui ecrivaient un `.dhsd` ouvraient le fichier PUIS
encodaient leur contenu : un seul caractere hors ISO-8859-1 dans un argument (la ligature
de `Coeur`, des chiffres arabes, une espace insecable fine) faisait lever l'encodage APRES
la troncature. Mesure du 2026-09-29 : un dictionnaire de 312 octets tombait a **0 octet**,
avec pour seul message « Erreur interne » ; avec `--no-backup`, la perte etait totale.

CE QUE CE MODULE GARANTIT
-------------------------
1. **Encoder d'abord, ouvrir ensuite.** Si l'encodage echoue, rien n'est ouvert, donc rien
   n'est tronque, et le message nomme le caractere fautif.
2. **Ecriture atomique.** Le contenu part dans un fichier temporaire du MEME repertoire
   (donc du meme volume), puis `os.replace` le met en place en une seule operation. Une
   panne pendant l'ecriture laisse l'ancien fichier entier : il n'existe aucun instant ou
   le fichier de destination est a moitie ecrit.
3. **Aucun temporaire abandonne** : il est retire si quoi que ce soit echoue.
4. **Une sauvegarde avant d'ecrire** (`sauvegarder`) : `<fichier>.devkit.bak`, cachee sous
   Windows, une seule par fichier -- chaque ecriture remplace la precedente, et l'appelant
   le dit. Une copie `<fichier>.bak` faite a la main n'est **jamais** touchee. Si la copie
   echoue, `SauvegardeImpossible` est levee AVANT toute ecriture : on n'ecrase pas un
   fichier apres avoir perdu son filet.

Ce module est PRIVE (prefixe `_`) et vendore a l'identique dans les skills qui ecrivent des
fichiers DIVA. La regle d'autonomie interdit qu'un skill appelle le script d'un autre : les
copies doivent donc rester identiques octet pour octet (le controle de symetrie du workspace
les compare).
"""

import os
import shutil
import tempfile

SUFFIXE_SAUVEGARDE = ".devkit.bak"


class EncodageImpossible(Exception):
    """Le contenu ne s'ecrit pas dans l'encodage attendu -- rien n'a ete touche."""


class SauvegardeImpossible(Exception):
    """La sauvegarde n'a pas pu etre faite -- rien n'a ete ecrit."""


def _cacher(path):
    """Attribut « cache » Windows sur la sauvegarde (sans effet ailleurs, jamais bloquant)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def _est_cache(path):
    """Le fichier porte-t-il l'attribut « cache » Windows ? (faux ailleurs, ou s'il n'existe pas)"""
    if os.name != "nt" or not os.path.exists(str(path)):
        return False
    try:
        import ctypes
        attributs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        return attributs != -1 and bool(attributs & 0x02)
    except Exception:
        return False


def sauvegarder(path):
    """Copie `path` en `<path>.devkit.bak` avant une ecriture. Rend (chemin, remplacee).

    `remplacee` dit qu'une sauvegarde precedente du devkit a ete ecrasee : la sauvegarde est
    glissante, elle porte l'etat d'avant la DERNIERE ecriture. L'ancienne est retiree avant la
    copie, parce que Windows refuse de copier par-dessus un fichier cache.
    """
    backup = str(path) + SUFFIXE_SAUVEGARDE
    if not os.access(str(path), os.W_OK):
        # Sauvegarder un fichier qu'on ne pourra pas ecrire remplacerait la sauvegarde
        # precedente pour rien.
        raise SauvegardeImpossible(
            "Ecriture refusee, %s est INTACT : il est en lecture seule. Lever l'attribut "
            "lecture seule, puis relancer." % os.path.basename(str(path)))
    try:
        remplacee = os.path.lexists(backup)
        if remplacee:
            os.remove(backup)
        shutil.copy2(str(path), backup)
    except OSError as e:
        raise SauvegardeImpossible(
            "Ecriture refusee, %s est INTACT : sa sauvegarde %s n'a pas pu etre faite (%s). "
            "Liberer ou reparer le dossier, ou assumer le risque explicitement avec "
            "--no-backup." % (os.path.basename(str(path)), os.path.basename(backup), e)) from None
    _cacher(backup)
    return backup, remplacee


def _situer(texte, position):
    """La ligne (1-based) et un extrait autour du caractere fautif."""
    ligne = texte.count("\n", 0, position) + 1
    debut = max(0, position - 30)
    return ligne, texte[debut:position + 30].replace("\r", " ").replace("\n", " ")


def encoder_ou_refuser(texte, encodage, quoi="le fichier"):
    """Encode `texte`, ou leve EncodageImpossible avec un message exploitable.

    Le message nomme le caractere, son nom Unicode, sa ligne, et dit que le fichier est
    INTACT : « Erreur interne » n'apprend rien a qui vient de perdre son dictionnaire.
    """
    try:
        return texte.encode(encodage)
    except UnicodeEncodeError as e:
        import unicodedata
        fautif = texte[e.start:e.end]
        nom = ", ".join(unicodedata.name(c, "caractere sans nom Unicode") for c in fautif)
        ligne, extrait = _situer(texte, e.start)
        raise EncodageImpossible(
            "Ecriture refusee, %s est INTACT : le caractere %r (%s, U+%04X) ne peut pas "
            "s'ecrire en %s, l'encodage qu'attend DIVA. Il apparait ligne %d du contenu a "
            "ecrire : ...%s... Corriger la valeur passee en argument (un caractere absent "
            "de l'ISO-8859-1 : ligature, chiffre non latin, espace insecable fine, guillemet "
            "typographique), puis relancer."
            % (quoi, fautif, nom, ord(fautif[0]) if fautif else 0, encodage.upper(),
               ligne, extrait)) from None


def ecrire_octets(path, data):
    """Remplace `path` par `data`, atomiquement. Le fichier existant n'est jamais tronque.

    Le temporaire est cree dans le repertoire de destination : `os.replace` n'est atomique
    que sur un meme volume, et un `%TEMP%` sur un autre disque casserait cette garantie.
    """
    dossier = os.path.dirname(os.path.abspath(path)) or "."
    etait_cache = _est_cache(path)
    fd, provisoire = tempfile.mkstemp(dir=dossier, prefix=".tmp_", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(provisoire, path)
    except BaseException:
        try:
            os.unlink(provisoire)
        except OSError:
            pass
        raise
    if etait_cache:           # le fichier mis en place est neuf : il n'a pas l'attribut « cache »
        _cacher(path)


def ecrire_texte(path, texte, encodage, quoi=None):
    """Encode PUIS ecrit atomiquement. Leve EncodageImpossible sans toucher au fichier."""
    data = encoder_ou_refuser(texte, encodage, quoi or os.path.basename(path))
    ecrire_octets(path, data)
    return len(data)
