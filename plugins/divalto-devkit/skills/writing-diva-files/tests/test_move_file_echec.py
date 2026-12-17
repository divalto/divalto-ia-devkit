#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`move_file.py --force` quand le transport ne peut pas aller au bout.

Sur une cible existante, Windows ne renomme pas : `shutil.move` copie la source sur la cible,
PUIS supprime la source. Mesure sur l'ancien script : une source en lecture seule faisait
ecraser la cible (passee en lecture seule), puis sortir « Erreur » en exit 2 sans dire que la
cible etait remplacee ; l'ancien contenu ne survivait que dans la sauvegarde cachee. La relance
de la meme commande remplacait cette sauvegarde par la cible : le contenu tiers n'existait plus
nulle part. Une cible en lecture seule faisait remplacer sa sauvegarde, puis echouait.

Ce que la suite exige : refus AVANT de toucher a la cible ou a sa sauvegarde (cas A a C), une
relance qui ne detruit rien (A6), et, quand l'echec arrive quand meme apres l'ecriture de la
cible -- source tenue ouverte par un autre programme, cas D --, une cible remise dans son etat
d'avant et un message qui le dit ; si la remise echoue (D5), le message dit la cible remplacee et
nomme la sauvegarde ; vers un nom libre (G), il dit que la destination a ete creee. Les cas E et
F gardent ce que le refus ne doit pas couvrir.

Lancer :
    py writing-diva-files/tests/test_move_file_echec.py
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOVE = os.path.abspath(os.path.join(HERE, "..", "scripts", "move_file.py"))

SOURCE = b"Public Procedure Mienne\r\n  ; du code a moi\r\nEndProcedure\r\n"
TIERS = b"Public Procedure DUnAutre\r\n  ; le code d'un collegue\r\nEndProcedure\r\n"
ANCIENNE = b"; ANCIENNE SAUVEGARDE DU DEVKIT\r\n"


def ecrire(p, octets):
    with open(p, "wb") as f:
        f.write(octets)
    return p


def lire(p):
    try:
        with open(p, "rb") as f:
            return f.read()
    except OSError:
        return None


def lecture_seule(p):
    return not os.access(p, os.W_OK)


def lancer(*args):
    r = subprocess.run([sys.executable, "-B", MOVE] + list(args), capture_output=True)
    return r.returncode, r.stderr.decode("utf-8", "replace")


def tiers_quelque_part(d):
    """Le contenu tiers existe-t-il encore dans un fichier du dossier ?"""
    for nom in os.listdir(d):
        if lire(os.path.join(d, nom)) == TIERS:
            return True
    return False


def liberer(racine):
    """Leve la lecture seule partout, pour que le menage n'echoue pas en silence."""
    for r, _, fs in os.walk(racine):
        for f in fs:
            try:
                os.chmod(os.path.join(r, f), stat.S_IREAD | stat.S_IWRITE)
            except OSError:
                pass


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="move_echec_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def dossier(nom):
        d = os.path.join(tmp, nom)
        os.makedirs(d)
        return d

    try:
        windows = os.name == "nt"

        # --- A. source en lecture seule, cible tierce, --force -------------------------------
        d = dossier("a")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        os.chmod(src, stat.S_IREAD)
        cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
        bak = ecrire(cible + ".devkit.bak", ANCIENNE)
        code, err = lancer("--source", src, "--dest", cible, "--force")
        if windows:
            check("A1. source en lecture seule : REFUS (exit 1)", code == 1,
                  "exit=%d %s" % (code, err[:200]))
            check("A2. la cible est intacte, et pas passee en lecture seule",
                  lire(cible) == TIERS and not lecture_seule(cible),
                  "cible=%r ro=%s" % (lire(cible)[:40], lecture_seule(cible)))
            check("A3. l'ancienne sauvegarde du devkit n'est pas remplacee",
                  lire(bak) == ANCIENNE, "bak=%r" % (lire(bak) or b"")[:40])
            check("A4. la source est intacte", lire(src) == SOURCE)
            check("A5. le refus nomme la cause (lecture seule) et dit que rien n'est touche",
                  "lecture seule" in err and "Rien n'a ete touche" in err, err[:300])
            # La relance : le geste naturel apres une erreur.
            code2, err2 = lancer("--source", src, "--dest", cible, "--force")
            check("A6. la relance ne detruit rien : meme refus, contenu tiers toujours la",
                  code2 == 1 and lire(cible) == TIERS and lire(bak) == ANCIENNE
                  and tiers_quelque_part(d),
                  "exit=%d cible=%r bak=%r" % (code2, (lire(cible) or b"")[:40],
                                                (lire(bak) or b"")[:40]))
        else:
            print("  SAUTE A (attribut lecture seule de Windows)")

        # --- B. le pire cas : la meme chose sans sauvegarde -----------------------------------
        d = dossier("b")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        os.chmod(src, stat.S_IREAD)
        cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
        code, err = lancer("--source", src, "--dest", cible, "--force", "--no-backup")
        if windows:
            check("B. --force --no-backup, source en lecture seule : refus, cible intacte",
                  code == 1 and lire(cible) == TIERS and tiers_quelque_part(d),
                  "exit=%d cible=%r" % (code, (lire(cible) or b"")[:40]))
        else:
            print("  SAUTE B (attribut lecture seule de Windows)")

        # --- C. cible en lecture seule : sa sauvegarde n'est pas remplacee pour rien ----------
        d = dossier("c")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
        os.chmod(cible, stat.S_IREAD)
        bak = ecrire(cible + ".devkit.bak", ANCIENNE)
        code, err = lancer("--source", src, "--dest", cible, "--force")
        if windows:
            check("C1. cible en lecture seule : REFUS (exit 1), rien ecrit",
                  code == 1 and lire(cible) == TIERS and lire(src) == SOURCE,
                  "exit=%d %s" % (code, err[:200]))
            check("C2. l'ancienne sauvegarde du devkit n'est pas remplacee",
                  lire(bak) == ANCIENNE, "bak=%r" % (lire(bak) or b"")[:40])
        else:
            print("  SAUTE C (attribut lecture seule de Windows)")

        # --- C3. cible cachee : meme refus (Windows refuse de recreer un fichier cache) -------
        if windows:
            import ctypes
            d = dossier("c3")
            src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
            cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
            bak = ecrire(cible + ".devkit.bak", ANCIENNE)
            ctypes.windll.kernel32.SetFileAttributesW(cible, 0x02)
            code, err = lancer("--source", src, "--dest", cible, "--force")
            ctypes.windll.kernel32.SetFileAttributesW(cible, 0x80)
            check("C3. cible cachee : REFUS (exit 1), cible et ancienne sauvegarde intactes",
                  code == 1 and lire(cible) == TIERS and lire(bak) == ANCIENNE
                  and lire(src) == SOURCE and "cachee" in err,
                  "exit=%d bak=%r %s" % (code, (lire(bak) or b"")[:40], err[:200]))
        else:
            print("  SAUTE C3 (attribut cache de Windows)")

        # --- D. echec APRES l'ecriture de la cible : source tenue ouverte ---------------------
        # Sous Windows, un fichier ouvert par Python ne partage pas la suppression : la copie sur
        # la cible passe, la suppression de la source echoue. Pas de lecture seule ici : c'est le
        # filet du transport qui est mesure, pas le refus prealable.
        d = dossier("d")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
        if windows:
            tenue = open(src, "rb")
            try:
                code, err = lancer("--source", src, "--dest", cible, "--force")
                code2, err2 = lancer("--source", src, "--dest", cible, "--force")
            finally:
                tenue.close()
            check("D1. echec du transport : code d'erreur, cible remise dans son etat d'avant",
                  code == 2 and lire(cible) == TIERS,
                  "exit=%d cible=%r %s" % (code, (lire(cible) or b"")[:40], err[:200]))
            check("D2. le message dit que la cible a ete remise",
                  "remise dans son etat d'avant" in err, err[:300])
            check("D3. la source est en place", lire(src) == SOURCE)
            check("D4. la relance ne detruit rien : contenu tiers dans la cible",
                  code2 == 2 and lire(cible) == TIERS and tiers_quelque_part(d),
                  "exit=%d cible=%r" % (code2, (lire(cible) or b"")[:40]))
        else:
            print("  SAUTE D (verrou de suppression de Windows)")

        # --- D5. la cible ne peut pas etre remise : le message dit ou est son contenu ---------
        # Rejoue en processus : le transport ecrit la cible puis echoue, et la remise echoue aussi.
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location("move_file_d5", MOVE)
        _mf = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(_mf)

        def _move_qui_ecrit_puis_echoue(s, c):
            shutil.copy2(s, c)
            raise PermissionError("suppression de la source refusee (simulee)")

        def _remise_impossible(*_a):
            raise PermissionError("remise refusee (simulee)")

        d = dossier("d5")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
        _vrai_move, _vrai_err = _mf.shutil.move, sys.stderr
        import io as _io
        capture = _io.StringIO()
        # Un script sans remise n'a pas d'attribut `remettre` : le poser quand meme, le cas
        # doit echouer proprement sur lui, pas planter.
        _mf.shutil.move, _mf.remettre, sys.stderr = _move_qui_ecrit_puis_echoue, \
            _remise_impossible, capture
        try:
            res, code = _mf.deplacer(src, cible, force=True)
        finally:
            _mf.shutil.move, sys.stderr = _vrai_move, _vrai_err
        msg = capture.getvalue()
        check("D5. remise impossible : le message dit la cible REMPLACEE et nomme la sauvegarde",
              res is None and code == 2 and "REMPLACEE" in msg
              and (cible + ".devkit.bak") in msg and lire(cible + ".devkit.bak") == TIERS,
              "code=%s %s" % (code, msg[:300]))

        # --- G. destination LIBRE, source tenue ouverte : l'etat est dit ---------------------
        d = dossier("g")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        libre = os.path.join(d, "libre.dhsp")
        if windows:
            tenue = open(src, "rb")
            try:
                code, err = lancer("--source", src, "--dest", libre)
            finally:
                tenue.close()
            check("G. nom libre, source tenue ouverte : l'echec dit que la destination est creee",
                  code == 2 and lire(libre) == SOURCE and lire(src) == SOURCE
                  and "a ete creee (copie complete de la source)" in err,
                  "exit=%d libre=%r %s" % (code, (lire(libre) or b"")[:30], err[:300]))
        else:
            print("  SAUTE G (verrou de suppression de Windows)")

        # --- E. TEMOIN : une source en lecture seule se renomme vers un nom LIBRE -------------
        # Le refus ne vaut que sur une cible existante : vers un nom libre, Windows renomme le
        # fichier sans le supprimer a part (mesure). Refuser ici serait une regression.
        d = dossier("e")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        os.chmod(src, stat.S_IREAD)
        libre = os.path.join(d, "libre.dhsp")
        code, err = lancer("--source", src, "--dest", libre)
        check("E. source en lecture seule vers un nom libre : deplacee (exit 0)",
              code == 0 and lire(libre) == SOURCE and not os.path.exists(src),
              "exit=%d %s" % (code, err[:200]))

        # --- F. TEMOIN : --copy n'a pas a supprimer la source ---------------------------------
        d = dossier("f")
        src = ecrire(os.path.join(d, "source.dhsp"), SOURCE)
        os.chmod(src, stat.S_IREAD)
        cible = ecrire(os.path.join(d, "cible.dhsp"), TIERS)
        code, err = lancer("--source", src, "--dest", cible, "--force", "--copy")
        check("F. --copy --force, source en lecture seule : accepte, la cible est sauvee",
              code == 0 and lire(cible) == SOURCE and lire(cible + ".devkit.bak") == TIERS
              and lire(src) == SOURCE,
              "exit=%d %s" % (code, err[:200]))
    finally:
        liberer(tmp)
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
