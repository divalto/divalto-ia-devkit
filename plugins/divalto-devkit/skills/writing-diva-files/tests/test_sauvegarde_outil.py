#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La sauvegarde du devkit a un nom a elle : `<fichier>.devkit.bak`.

Les cinq scripts du skill qui sauvegardent avant d'ecrire (patch_file, write_file,
convert_file, move_file --force, add_zoom_constant) posaient leur copie sous
`<fichier>.bak`, en remplacant sans un mot celle qui s'y trouvait -- y compris la copie
faite a la main par un collaborateur avant d'intervenir (#995). Leur sortie etait la meme
qu'il y ait eu une sauvegarde avant ou non.

Le cas 1 rejoue la commande exacte de l'issue. Les cas 2 font la meme chose avec les quatre
autres scripts. Le cas 3 exige que la sortie dise si une sauvegarde du devkit existait deja,
le cas 4 qu'une operation sans effet ne touche a aucune sauvegarde.

Lancer :
    py writing-diva-files/tests/test_sauvegarde_outil.py
"""
import ctypes
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
SUFFIXE = ".devkit.bak"
MANUELLE = b"COPIE FAITE A LA MAIN AVANT L'INTERVENTION\r\n"


def lancer(script, args):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args,
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    js = None
    for blob in (out, err):
        try:
            js = json.loads(blob)
            break
        except Exception:
            continue
    return r.returncode, js, out + err


def empreinte(octets):
    return hashlib.sha256(octets).hexdigest()


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="sauvegarde_outil_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    def poser(nom, octets):
        p = os.path.join(tmp, nom)
        with open(p, "wb") as f:
            f.write(octets)
        return p

    def lire(p):
        return open(p, "rb").read() if os.path.isfile(p) else None

    try:
        # --- 1. La situation de #995, commande exacte de l'issue --------------------------
        avant = b"L1\r\nL2\r\n"
        x = poser("x.dhsp", avant)
        manuelle = poser("x.dhsp.bak", MANUELLE)
        code, js, txt = lancer("patch_file.py", ["--path", x, "--op", "insert", "--line", "1",
                                                 "--expect-content", "L1",
                                                 "--position", "after", "--content", "; test"])
        check("1. [#995] la copie x.dhsp.bak du collaborateur est intacte apres le patch",
              code == 0 and lire(manuelle) == MANUELLE,
              "code=%s, .bak=%r" % (code, lire(manuelle)))
        check("1b. la sauvegarde du devkit est x.dhsp.devkit.bak et porte l'etat d'avant",
              lire(x + SUFFIXE) == avant, "devkit.bak=%r" % lire(x + SUFFIXE))
        check("1c. le JSON nomme cette sauvegarde-la",
              js is not None and str(js.get("backup") or "").endswith("x.dhsp" + SUFFIXE),
              str(js)[:200])
        if os.name == "nt":
            attrs = ctypes.windll.kernel32.GetFileAttributesW(x + SUFFIXE)
            check("1d. la sauvegarde du devkit est cachee sous Windows, comme l'ancienne",
                  attrs != -1 and bool(attrs & 0x2), "attrs=%s" % attrs)

        # --- 2. Les quatre autres scripts : meme situation, meme exigence -----------------
        # write_file : la reecriture d'un fichier existant donne l'empreinte de sa lecture.
        w = poser("w.dhsp", b"ANCIEN\r\n")
        wm = poser("w.dhsp.bak", MANUELLE)
        code, js, txt = lancer("write_file.py", ["--path", w, "--content", "NOUVEAU",
                                                 "--expect-sha256", empreinte(b"ANCIEN\r\n")])
        check("2a. write_file : copie manuelle intacte, sauvegarde du devkit = ancien contenu",
              code == 0 and lire(wm) == MANUELLE and lire(w + SUFFIXE) == b"ANCIEN\r\n",
              "code=%s %s" % (code, txt[:200]))
        if os.name == "nt":
            attrs = ctypes.windll.kernel32.GetFileAttributesW(w + SUFFIXE)
            check("2e. la sauvegarde de write_file est cachee sous Windows, comme l'ancienne",
                  attrs != -1 and bool(attrs & 0x2), "attrs=%s" % attrs)

        # convert_file : un fichier en LF, a convertir.
        c = poser("c.dhsp", b"; ligne\n")
        cm = poser("c.dhsp.bak", MANUELLE)
        code, js, txt = lancer("convert_file.py", ["--path", c])
        check("2b. convert_file : copie manuelle intacte, sauvegarde du devkit = avant conversion",
              code == 0 and lire(cm) == MANUELLE and lire(c + SUFFIXE) == b"; ligne\n",
              "code=%s %s" % (code, txt[:200]))

        # move_file --force : la destination occupee est sauvee avant d'etre ecrasee.
        src = poser("source.dhsp", b"; source\r\n")
        dest = poser("dest.dhsp", b"; destination\r\n")
        dm = poser("dest.dhsp.bak", MANUELLE)
        code, js, txt = lancer("move_file.py", ["--source", src, "--dest", dest, "--force"])
        check("2c. move_file --force : copie manuelle intacte, sauvegarde du devkit = ancienne cible",
              code == 0 and lire(dm) == MANUELLE and lire(dest + SUFFIXE) == b"; destination\r\n",
              "code=%s %s" % (code, txt[:200]))

        # add_zoom_constant : la constante est inseree avant le bloc de regles.
        base = (b"; Constantes de zoom\r\n;REGLE ECRITURE: une ligne par zoom\r\n")
        z = poser("zooms.dhsp", base)
        zm = poser("zooms.dhsp.bak", MANUELLE)
        code, js, txt = lancer("add_zoom_constant.py", ["--file", z, "--instance", "MonEntite",
                                                        "--num", "9400", "--comment", "essai"])
        check("2d. add_zoom_constant : copie manuelle intacte, sauvegarde du devkit = avant ajout",
              code == 0 and lire(zm) == MANUELLE and lire(z + SUFFIXE) == base,
              "code=%s %s" % (code, txt[:200]))

        # --- 3. La sortie dit si une sauvegarde du devkit existait deja --------------------
        # Glissante : la seconde ecriture remplace la premiere sauvegarde, et le dit.
        p = poser("glisse.dhsp", b"V1\r\n")
        c1, j1, _ = lancer("patch_file.py", ["--path", p, "--op", "append", "--content", "V2"])
        c2, j2, _ = lancer("patch_file.py", ["--path", p, "--op", "append", "--content", "V3"])
        check("3a. patch_file : backup_replaced faux puis vrai, sauvegarde = etat d'avant la 2e",
              j1 is not None and j1.get("backup_replaced") is False
              and j2 is not None and j2.get("backup_replaced") is True
              and lire(p + SUFFIXE) == b"V1\r\nV2\r\n",
              "%s / %s" % (str(j1)[:120], str(j2)[:120]))

        p = poser("glisse_w.dhsp", b"V1\r\n")
        c1, j1, _ = lancer("write_file.py", ["--path", p, "--content", "V2",
                                             "--expect-sha256", empreinte(b"V1\r\n")])
        suite = (j1 or {}).get("sha256") or "0" * 64
        c2, j2, _ = lancer("write_file.py", ["--path", p, "--content", "V3",
                                             "--expect-sha256", suite])
        check("3b. write_file : backup_replaced faux puis vrai",
              j1 is not None and j1.get("backup_replaced") is False
              and j2 is not None and j2.get("backup_replaced") is True
              and lire(p + SUFFIXE) == b"V2\r\n",
              "%s / %s" % (str(j1)[:120], str(j2)[:120]))

        p = poser("glisse_c.dhsp", b"; a\n")
        c1, j1, _ = lancer("convert_file.py", ["--path", p])
        poser("glisse_c.dhsp", b"; b\n")
        c2, j2, _ = lancer("convert_file.py", ["--path", p])
        check("3c. convert_file : backup_replaced faux puis vrai",
              j1 is not None and j1.get("backup_replaced") is False
              and j2 is not None and j2.get("backup_replaced") is True,
              "%s / %s" % (str(j1)[:120], str(j2)[:120]))

        d = poser("glisse_d.dhsp", b"; d1\r\n")
        s1 = poser("glisse_s1.dhsp", b"; s1\r\n")
        s2 = poser("glisse_s2.dhsp", b"; s2\r\n")
        c1, j1, _ = lancer("move_file.py", ["--source", s1, "--dest", d, "--force"])
        c2, j2, _ = lancer("move_file.py", ["--source", s2, "--dest", d, "--force"])
        check("3d. move_file --force : backup_replaced faux puis vrai",
              j1 is not None and j1.get("backup_replaced") is False
              and j2 is not None and j2.get("backup_replaced") is True,
              "%s / %s" % (str(j1)[:120], str(j2)[:120]))

        z = poser("glisse_z.dhsp", base)
        c1, j1, _ = lancer("add_zoom_constant.py", ["--file", z, "--instance", "Un",
                                                    "--num", "9401", "--comment", "un"])
        c2, j2, _ = lancer("add_zoom_constant.py", ["--file", z, "--instance", "Deux",
                                                    "--num", "9402", "--comment", "deux"])
        check("3e. add_zoom_constant : backup_replaced faux puis vrai",
              j1 is not None and j1.get("backup_replaced") is False
              and j2 is not None and j2.get("backup_replaced") is True,
              "%s / %s" % (str(j1)[:120], str(j2)[:120]))

        # --- 4. Une operation sans effet ne touche a aucune sauvegarde -------------------
        # Un replace qui remet le meme texte detruisait la sauvegarde existante.
        p = poser("noop.dhsp", b"L1\r\nL2\r\n")
        pm = poser("noop.dhsp.bak", MANUELLE)
        code, js, txt = lancer("patch_file.py", ["--path", p, "--op", "replace", "--anchor", "L2",
                                                 "--content", "L2"])
        check("4. replace sans effet : rien ecrit, aucune sauvegarde, copie manuelle intacte",
              code == 0 and js is not None and js.get("changed") is False
              and js.get("backup") is None and not os.path.exists(p + SUFFIXE)
              and lire(p) == b"L1\r\nL2\r\n" and lire(pm) == MANUELLE,
              "code=%s %s" % (code, str(js)[:200]))
        # Meme texte, mais des octets differents (fins de ligne LF) : ce n'est pas une
        # operation sans effet -- l'ecriture a lieu comme avant, et remet les CRLF.
        p = poser("noop_lf.dhsp", b"L1\nL2\n")
        code, js, txt = lancer("patch_file.py", ["--path", p, "--op", "replace", "--anchor", "L2",
                                                 "--content", "L2"])
        check("4b. meme texte mais octets differents : l'ecriture a lieu (CRLF), sauvegardee",
              code == 0 and lire(p) == b"L1\r\nL2\r\n" and os.path.exists(p + SUFFIXE),
              "code=%s %s" % (code, str(js)[:200]))

        # --- 5. La page dit le nom et la regle ---------------------------------------------
        skill = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        sures = io.open(os.path.join(SKILL, "reference", "safe-methods.md"), encoding="utf-8").read()
        check("5. SKILL.md nomme la sauvegarde `.devkit.bak` et dit qu'un `.bak` du "
              "collaborateur n'est jamais touche",
              "`<fichier>.devkit.bak`" in skill and "jamais touch" in skill)
        check("5b. safe-methods.md dit ce que deviennent les `.bak` des versions precedentes",
              "`<fichier>.devkit.bak`" in sures and "versions precedentes" in sures)

        # --- 6. Restaurer une sauvegarde du devkit avec move_file --------------------------
        # La source EST la sauvegarde que --force poserait pour la cible : la creer detruisait
        # la source avant le transport -- bon etat perdu, exit 0, transport annonce fidele.
        # Le refus attendu est celui de la restauration, avec ses deux etapes : ni une trace
        # Python (elle sort aussi en 1), ni le refus generique qui conseille --force.
        def refus_de_restauration(txt):
            return ('REFUS' in txt and 'avant-restauration.bak" --copy' in txt
                    and '--force --no-backup' in txt)

        for cas, nom_source, options in (("6", "r1.dhsp.devkit.bak", ["--force"]),
                                         ("6b", "R2.DHSP.DEVKIT.BAK", ["--force"]),
                                         ("6c", "r3.dhsp.devkit.bak", ["--copy", "--force"]),
                                         ("6f", "r5.dhsp.devkit.bak", [])):
            cible = poser(nom_source.lower().replace(SUFFIXE, ""), b"ETAT CASSE\r\n")
            bonne = poser(nom_source.lower(), b"BON ETAT\r\n")
            code, js, txt = lancer("move_file.py", ["--source", os.path.join(tmp, nom_source),
                                                    "--dest", cible] + options)
            check("%s. restaurer %s sur son fichier (%s) : refus en deux etapes, bon etat intact"
                  % (cas, nom_source, " ".join(options) or "sans option"),
                  code == 1 and refus_de_restauration(txt)
                  and lire(bonne) == b"BON ETAT\r\n" and lire(cible) == b"ETAT CASSE\r\n",
                  "code=%s cible=%r sauvegarde=%r %s" % (code, lire(cible), lire(bonne), txt[:160]))

        # Le meme fichier sous deux ecritures du chemin : nom long pour la source, nom court
        # (8.3) pour la cible. Une comparaison de chaines les croirait distincts.
        if os.name == "nt":
            tampon = ctypes.create_unicode_buffer(32768)
            n = ctypes.windll.kernel32.GetShortPathNameW(tmp, tampon, 32768)
            court, long_ = (tampon.value if n else tmp), os.path.realpath(tmp)
            cible = poser("r6.dhsp", b"ETAT CASSE\r\n")
            bonne = poser("r6.dhsp" + SUFFIXE, b"BON ETAT\r\n")
            if court.lower() != long_.lower():
                # Sans --force, seule la comparaison des chemins peut reconnaitre la
                # restauration (la garde par l'effet n'intervient qu'a la sauvegarde) : sans
                # elle, le refus generique conseillerait --force.
                for options in ([], ["--force"]):
                    code, js, txt = lancer("move_file.py", [
                        "--source", os.path.join(long_, "r6.dhsp" + SUFFIXE),
                        "--dest", os.path.join(court, "r6.dhsp")] + options)
                    check("6g. source en nom long, cible en nom court (%s) : refus de restauration"
                          % (" ".join(options) or "sans option"),
                          code == 1 and refus_de_restauration(txt)
                          and lire(bonne) == b"BON ETAT\r\n", "code=%s %s" % (code, txt[:160]))
            else:
                print("  --    6g. sans objet : pas de nom court distinct pour %s" % tmp)

        # Le meme fichier par un chemin reseau (partage administratif du poste) : aucune
        # comparaison de chemins ne le reconnait ; la garde par l'effet doit le rattraper.
        if os.name == "nt":
            local = os.path.realpath(tmp)
            unc = "\\\\localhost\\%s$%s" % (local[0], local[2:])
            cible = poser("r7.dhsp", b"ETAT CASSE\r\n")
            bonne = poser("r7.dhsp" + SUFFIXE, b"BON ETAT\r\n")
            if os.path.isfile(os.path.join(unc, "r7.dhsp" + SUFFIXE)):
                code, js, txt = lancer("move_file.py", [
                    "--source", os.path.join(unc, "r7.dhsp" + SUFFIXE),
                    "--dest", os.path.join(local, "r7.dhsp"), "--force"])
                check("6h. source par un chemin reseau, cible en local : refus, rien perdu",
                      code == 1 and refus_de_restauration(txt) and lire(bonne) == b"BON ETAT\r\n"
                      and lire(cible) == b"ETAT CASSE\r\n",
                      "code=%s cible=%r sauvegarde=%r %s" % (code, lire(cible), lire(bonne), txt[:160]))
            else:
                print("  --    6h. sans objet : partage administratif %s inaccessible" % unc)

        # 6i. Un --force ordinaire pendant lequel l'editeur enregistre la source : la garde ne
        # doit pas reecrire les anciens octets par-dessus l'enregistrement. Un pilote rejoue
        # l'enregistrement juste apres la copie de sauvegarde, sans rien presupposer du script.
        pilote = poser("pilote_6i.py", (
            "import runpy, shutil, sys\n"
            "SCRIPT, SOURCE = sys.argv[1], sys.argv[2]\n"
            "_copie = shutil.copy2\n"
            "def copie(src, dst, *a, **k):\n"
            "    r = _copie(src, dst, *a, **k)\n"
            "    if str(dst).endswith('.devkit.bak'):\n"
            "        with open(SOURCE, 'ab') as f:\n"
            "            f.write(b'; enregistre pendant\\r\\n')\n"
            "    return r\n"
            "shutil.copy2 = copie\n"
            "sys.argv = [SCRIPT] + sys.argv[3:]\n"
            "runpy.run_path(SCRIPT, run_name='__main__')\n").encode("ascii"))
        source = poser("i_source.dhsp", b"NOUVEAU CODE\r\n")
        cible = poser("i_cible.dhsp", b"ANCIEN CODE\r\n")
        r = subprocess.run([sys.executable, pilote, os.path.join(SCRIPTS, "move_file.py"), source,
                            "--source", source, "--dest", cible, "--force"], capture_output=True)
        txt = (r.stdout + r.stderr).decode("utf-8", "replace")
        check("6i. source enregistree pendant la sauvegarde : refus, l'enregistrement est garde",
              r.returncode == 1 and "a change pendant" in txt
              and lire(source) == b"NOUVEAU CODE\r\n; enregistre pendant\r\n"
              and lire(cible) == b"ANCIEN CODE\r\n",
              "code=%s source=%r cible=%r %s" % (r.returncode, lire(source), lire(cible), txt[:160]))

        # La marche a suivre, en deux temps : l'etat actuel est garde, le bon etat restaure.
        cible = poser("r4.dhsp", b"ETAT ACTUEL\r\n")
        bonne = poser("r4.dhsp" + SUFFIXE, b"BON ETAT\r\n")
        if os.name == "nt":
            ctypes.windll.kernel32.SetFileAttributesW(bonne, 0x2)   # cachee, comme le devkit la pose
        garde = cible + ".avant-restauration.bak"
        c1, j1, t1 = lancer("move_file.py", ["--source", cible, "--dest", garde, "--copy"])
        c2, j2, t2 = lancer("move_file.py", ["--source", bonne, "--dest", cible, "--force",
                                             "--no-backup"])
        c3, j3, t3 = lancer("patch_file.py", ["--path", cible, "--op", "append",
                                              "--content", "; suite"])
        visible = True
        if os.name == "nt":
            attrs = ctypes.windll.kernel32.GetFileAttributesW(cible)
            visible = attrs != -1 and not (attrs & 0x2)
        check("6d. en deux temps : etat actuel garde, bon etat restaure, visible, reinscriptible",
              c1 == 0 and lire(garde) == b"ETAT ACTUEL\r\n" and c2 == 0 and visible and c3 == 0
              and lire(cible) == b"BON ETAT\r\n; suite\r\n",
              "copie=%s restauration=%s visible=%s patch=%s %s" % (c1, c2, visible, c3, t3[:150]))
        check("6e. safe-methods.md donne les deux commandes de la restauration",
              "--dest <fichier>.avant-restauration.bak --copy" in sures
              and "--dest <fichier> --force --no-backup" in sures)
    finally:
        for racine, _d, fichiers in os.walk(tmp):
            for f in fichiers:
                try:
                    os.chmod(os.path.join(racine, f), 0o666)
                except Exception:
                    pass
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
