#!/usr/bin/env python3
"""Attend qu'un ou plusieurs fichiers produits par l'ERP soient PRETS a etre lus.

Pret = le fichier EXISTE **et** il est DEVERROUILLE : une ouverture en lecture, suivie de
la lecture d'un octet, reussit. Un programme DIVA qui ecrit un fichier par
`WinCreateFile(..., GENERIC_WRITE, 0, ...)` l'ouvre en mode de partage 0 : tant qu'il ne
l'a pas ferme, aucun autre processus ne peut le lire (`PermissionError: [Errno 13]`).
Compter les fichiers ne suffit donc pas -- le dernier existe deja alors qu'il est encore
verrouille.

Un fichier deja la n'est pas forcement le BON : sans instant de reference, ceux d'un
traitement PRECEDENT sont declares prets aussitot (exit 0 en 0 s). `--depuis` donne cet
instant : un fichier ne compte que s'il a ete ecrit apres (`mtime >=`). Sans `--depuis`,
rien n'est faux -- mais la sortie DIT que la fraicheur n'est pas verifiee.

Usage :
    py testing-erp/scripts/attendre_fichiers.py --fichier <chemin> [--fichier <chemin> ...]
    py testing-erp/scripts/attendre_fichiers.py --dossier <dossier> --motif "liste_*.csv" \
        --nombre 3
    [--depuis maintenant | AAAA-MM-JJTHH:MM[:SS]]
    [--delai <secondes, defaut 900>] [--intervalle <secondes, defaut 2>]

Sortie JSON : {success, attente_s, delai_s, fraicheur, fichiers: [{chemin, existe,
deverrouille, octets, mtime, frais, erreur}], manquants, verrouilles, perimes
[, trouves, attendus]}
`perimes` = presents mais ECRITS AVANT l'instant de reference. En mode `--fichier` ils
bloquent ; en mode `--dossier` ils ne comptent pas dans `trouves`. Sans `--depuis`,
`perimes` est vide et `fraicheur.exigee` vaut false.
Exit : 0 = tous prets ; 1 = delai depasse (manquants, verrouilles ou perimes, listes) ;
       2 = erreur d'usage.

Le script ne produit aucun effet : il MESURE. Un fichier vide mais deverrouille est pret
(`octets: 0`) -- le verrou est le signal, pas la taille.

Limites, non mesurees ici : l'horodatage vient de l'horloge qui a ecrit le fichier (un
partage reseau peut etre desynchronise du poste qui attend) ; un programme qui ouvrirait
son fichier en partage lecture serait lisible en cours d'ecriture ; un programme qui le
fermerait puis le rouvrirait paraitrait libre entre deux ecritures (`--depuis` ne le voit
pas non plus : le fichier est frais ET libre a cet instant).
"""
import argparse
import datetime
import glob
import json
import os
import sys
import time


def instant_de_reference(valeur):
    """Epoch au-dela duquel le fichier doit avoir ete ecrit, ou None si non exige.

    `maintenant` = l'instant du lancement ; sinon un horodatage local ISO
    (`AAAA-MM-JJTHH:MM[:SS]`). Leve ValueError si la valeur n'est ni l'un ni l'autre.
    """
    if valeur is None:
        return None
    texte = valeur.strip()
    if texte.lower() == "maintenant":
        return time.time()
    return datetime.datetime.fromisoformat(texte).timestamp()


def etat_fichier(chemin, depuis=None):
    """{chemin, existe, deverrouille, octets, mtime, frais, erreur} -- mesure a l'instant.

    `frais` : None si aucun instant de reference n'est donne -- l'age n'est alors pas
    juge, il n'est pas suppose bon.
    """
    etat = {"chemin": chemin, "existe": os.path.isfile(chemin), "deverrouille": False,
            "octets": None, "mtime": None, "frais": None, "erreur": None}
    if not etat["existe"]:
        return etat
    try:
        mtime = os.path.getmtime(chemin)
        etat["mtime"] = datetime.datetime.fromtimestamp(mtime).isoformat(timespec="seconds")
        if depuis is not None:
            etat["frais"] = mtime >= depuis
    except OSError as e:
        etat["erreur"] = "date illisible (%s)" % e
    try:
        with open(chemin, "rb") as f:
            f.read(1)
        etat["deverrouille"] = True
        etat["octets"] = os.path.getsize(chemin)
    except PermissionError as e:
        etat["erreur"] = "verrouille par un autre processus (%s)" % e
    except OSError as e:
        etat["erreur"] = "illisible (%s)" % e
    return etat


def mesurer(args, depuis=None):
    """Une mesure complete : (etats, manquants, verrouilles, perimes, trouves)."""
    if args.dossier:
        # Un sous-dossier dont le nom correspond au motif n'est pas un fichier produit.
        chemins = sorted(c for c in glob.glob(os.path.join(args.dossier, args.motif))
                         if not os.path.isdir(c))
        etats = [etat_fichier(c, depuis) for c in chemins]
        # Un fichier d'un traitement precedent ne compte pas : il n'est pas attendu. Un
        # fichier disparu entre la liste et la mesure non plus.
        retenus = [e for e in etats if e["existe"] and e["frais"] is not False]
        manquants = [] if len(retenus) >= args.nombre else [
            "%d fichier(s) attendu(s) sur %d" % (args.nombre - len(retenus), args.nombre)]
        trouves = len(retenus)
    else:
        etats = [etat_fichier(c, depuis) for c in args.fichier]
        retenus = etats
        manquants = [e["chemin"] for e in etats if not e["existe"]]
        trouves = None
    verrouilles = [e["chemin"] for e in retenus if e["existe"] and not e["deverrouille"]]
    perimes = [e["chemin"] for e in etats if e["frais"] is False]
    return etats, manquants, verrouilles, perimes, trouves


def main():
    for flux in (sys.stdout, sys.stderr):
        try:
            if hasattr(flux, "reconfigure") and (flux.encoding or "").lower() != "utf-8":
                flux.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass

    p = argparse.ArgumentParser(
        description="Attend que des fichiers produits par l'ERP existent ET soient "
                    "deverrouilles (lisibles par un autre processus).")
    p.add_argument("--fichier", action="append", default=[],
                   help="Fichier attendu (repetable)")
    p.add_argument("--dossier", help="Dossier ou l'ERP ecrit ses fichiers")
    p.add_argument("--motif", default="*", help="Motif des fichiers dans --dossier")
    p.add_argument("--nombre", type=int, default=1,
                   help="Nombre de fichiers attendus dans --dossier")
    p.add_argument("--depuis", metavar="maintenant|AAAA-MM-JJTHH:MM[:SS]",
                   help="Instant au-dela duquel le fichier doit avoir ete ecrit. Sans "
                        "cette option, un fichier laisse par un traitement PRECEDENT est "
                        "declare pret aussitot.")
    p.add_argument("--delai", type=float, default=900.0,
                   help="Attente maximale en secondes (defaut 900)")
    p.add_argument("--intervalle", type=float, default=2.0,
                   help="Intervalle entre deux mesures, en secondes (defaut 2)")
    args = p.parse_args()
    if bool(args.fichier) == bool(args.dossier):
        p.error("donner --fichier (repetable) OU --dossier (avec --motif et --nombre)")
    if args.nombre < 1 or args.delai < 0 or args.intervalle <= 0:
        p.error("--nombre >= 1, --delai >= 0 et --intervalle > 0")
    try:
        depuis = instant_de_reference(args.depuis)
    except ValueError:
        p.error("--depuis attend 'maintenant' ou un horodatage AAAA-MM-JJTHH:MM[:SS] "
                "(recu : %s)" % args.depuis)

    debut = time.monotonic()
    while True:
        etats, manquants, verrouilles, perimes, trouves = mesurer(args, depuis)
        pret = not manquants and not verrouilles and bool(etats) and (
            args.dossier is not None or not perimes)
        ecoule = time.monotonic() - debut
        if pret or ecoule >= args.delai:
            break
        time.sleep(min(args.intervalle, max(0.0, args.delai - ecoule)))

    resultat = {
        "success": pret,
        "attente_s": round(ecoule, 1),
        "delai_s": args.delai,
        "fraicheur": {
            "exigee": depuis is not None,
            "depuis": (datetime.datetime.fromtimestamp(depuis).isoformat(timespec="seconds")
                       if depuis is not None else None),
            "non_verifie": None if depuis is not None else
            "sans --depuis, la date des fichiers n'est pas regardee : un fichier laisse "
            "par un traitement PRECEDENT est declare pret.",
        },
        "fichiers": etats,
        "manquants": manquants,
        "verrouilles": verrouilles,
        "perimes": perimes,
    }
    if args.dossier:
        resultat["trouves"] = trouves
        resultat["attendus"] = args.nombre
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    if not pret:
        print("Delai depasse (%.0f s) : %s" % (args.delai, "; ".join(
            (["manquant(s) : " + ", ".join(manquants)] if manquants else [])
            + (["encore verrouille(s) : " + ", ".join(verrouilles)] if verrouilles else [])
            + (["ecrit(s) avant l'instant de reference : " + ", ".join(perimes)]
               if perimes and not args.dossier else []))
            or "aucun fichier"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
