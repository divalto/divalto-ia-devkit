#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`move_file.py` -- le dernier chemin de perte de source.

Les garde-fous du skill ne couvrent que les outils d'ecriture ; un `mv` shell les
contourne integralement. Ce script ferme ce chemin. Comme il est NEUF, il n'y a pas de
code d'avant a faire tomber : ce sont les cas 5 et 6 qui font la preuve, en rejouant le
geste fautif (`shutil.move` nu, ce que fait un `mv`) et en exigeant qu'il detruise la
cible la ou le script la preserve. Sans ce temoin, une suite verte ne prouverait rien.

Les cas 9 a 11b, eux, gardent le NOM du champ de sortie. Il s'appelait `verifie` ; deux
autres scripts du skill rendent `verified` et repondent a une autre question -- la validite
du fichier, pas la fidelite du transport. Le cas 10 mesure l'ecart : un `.dhsp` deja en
UTF-8 + LF est transporte fidelement et reste invalide pour `verify_encoding.py`.

Lancer :
    py writing-diva-files/tests/test_move_file.py
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOVE = os.path.abspath(os.path.join(HERE, "..", "scripts", "move_file.py"))
VERIFY = os.path.abspath(os.path.join(HERE, "..", "scripts", "verify_encoding.py"))


def ecrire(p, texte):
    io.open(p, "w", encoding="iso-8859-1", newline="").write(texte)
    return p


def empreinte(p):
    return hashlib.sha256(io.open(p, "rb").read()).hexdigest()


def lancer(*args):
    r = subprocess.run([sys.executable, MOVE] + list(args), capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    try:
        js = json.loads(out[out.index("{"):]) if "{" in out else None
    except Exception:
        js = None
    return r.returncode, js, err


def main():
    # Sortie forcee en UTF-8 : ces lignes portent des guillemets francais et la
    # console Windows est en cp1252.
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="move_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    try:
        SRC = "Public Procedure Mienne\r\n  ; du code a moi\r\nEndProcedure\r\n"
        AUTRE = "Public Procedure DUnAutre\r\n  ; 307 lignes d'un collegue\r\nEndProcedure\r\n"

        # --- 1. renommage vers une cible LIBRE : passe -----------------------------------
        a = ecrire(os.path.join(tmp, "gttz099.dhsp"), SRC)
        emp = empreinte(a)
        b = os.path.join(tmp, "gtuz099.dhsp")
        code, js, err = lancer("--source", a, "--dest", b)
        check("1. renommage vers une cible libre : accepte", code == 0, err[:120])
        check("1b. la destination existe et porte les MEMES octets",
              os.path.isfile(b) and empreinte(b) == emp)
        check("1c. la source a disparu (move, pas copy)", not os.path.isfile(a))
        check("1d. le JSON dit que les octets ont ete compares",
              js and js.get("transport_fidele") is True
              and js.get("dest_existait") is False,
              str(js))

        # --- 1e. et la verification MESURE vraiment les octets --------------------
        # Le cas 1d lit le champ ; il passerait avec `transport_fidele = True` code en dur.
        # Ici on fait mentir le transport : la destination porte d'autres octets que
        # la source, et le script doit le voir (verifie=False, code 2).
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location("move_file", MOVE)
        _mf = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(_mf)
        _vrai_move = _mf.shutil.move

        def _move_qui_altere(src, dst):
            _vrai_move(src, dst)
            with io.open(dst, "a", encoding="iso-8859-1", newline="") as fh:
                fh.write("; octet ajoute par le transport\r\n")

        src1e = ecrire(os.path.join(tmp, "gttz102.dhsp"), SRC)
        d1e = os.path.join(tmp, "gtuz102.dhsp")
        _mf.shutil.move = _move_qui_altere
        try:
            res, code = _mf.deplacer(src1e, d1e)
        finally:
            _mf.shutil.move = _vrai_move
        check("1e. un transport qui altere les octets est DETECTE",
              res is not None and res.get("transport_fidele") is False and code == 2,
              "res=%s code=%s" % (res, code))
        check("1f. et l'avertissement le dit",
              res and res.get("avertissement"), str(res))

        # --- 1g. alteration a TAILLE CONSTANTE ------------------------------------
        # Le cas 1e ajoute des octets : une verification par `getsize` le verrait aussi.
        # Ici la taille ne bouge pas -- seul un controle par empreinte peut voir.
        def _move_meme_taille(src, dst):
            _vrai_move(src, dst)
            d = io.open(dst, "rb").read()
            io.open(dst, "wb").write(d[:-3] + b"XYZ")

        src1g = ecrire(os.path.join(tmp, "gttz103.dhsp"), SRC)
        d1g = os.path.join(tmp, "gtuz103.dhsp")
        avant_taille = os.path.getsize(src1g)
        _mf.shutil.move = _move_meme_taille
        try:
            res, code = _mf.deplacer(src1g, d1g)
        finally:
            _mf.shutil.move = _vrai_move
        check("1g. une alteration a TAILLE CONSTANTE est detectee",
              res is not None and res.get("transport_fidele") is False and code == 2,
              "res=%s code=%s" % (res, code))
        check("1h. temoin : la taille n'avait effectivement pas bouge",
              os.path.getsize(d1g) == avant_taille,
              "%d vs %d" % (os.path.getsize(d1g), avant_taille))

        # --- 2. cible OCCUPEE : refus, et la cible est intacte ---------------------------
        src2 = ecrire(os.path.join(tmp, "gttz100.dhsp"), SRC)
        occ = ecrire(os.path.join(tmp, "gtuz100.dhsp"), AUTRE)
        emp_occ = empreinte(occ)
        code, js, err = lancer("--source", src2, "--dest", occ)
        check("2. cible occupee : REFUS (code 1)", code == 1, "code=%d" % code)
        check("2b. la cible est intacte, octet pour octet", empreinte(occ) == emp_occ)
        check("2c. la source est toujours la", os.path.isfile(src2))
        check("2d. le refus dit de fusionner, pas seulement « existe »",
              "FUSIONNER" in err.upper(), err[:150])
        check("2e. et il rappelle qu'une compilation verte ne prouve rien",
              "compilation verte" in err, err[:150])

        # --- 3. --force : ecrase, mais sauve d'abord --------------------------------------
        code, js, err = lancer("--source", src2, "--dest", occ, "--force")
        check("3. --force accepte l'ecrasement", code == 0, err[:120])
        check("3b. la sauvegarde .devkit.bak porte l'ancien contenu",
              os.path.isfile(occ + ".devkit.bak")
              and empreinte(occ + ".devkit.bak") == emp_occ)
        check("3c. le JSON nomme le backup", js and js.get("backup"), str(js))

        # --- 4. --copy laisse la source en place -------------------------------------------
        src4 = ecrire(os.path.join(tmp, "gttz101.dhsp"), SRC)
        d4 = os.path.join(tmp, "copie", "gtuz101.dhsp")
        code, js, err = lancer("--source", src4, "--dest", d4, "--copy")
        check("4. --copy cree le repertoire parent et copie", code == 0, err[:120])
        check("4b. la source est toujours la", os.path.isfile(src4))
        check("4c. la copie a les memes octets", empreinte(d4) == empreinte(src4))

        # --- 5. TEMOIN : le geste fautif detruit ce que le script preserve ----------------
        # `shutil.move` nu est ce que fait un `mv` : il ecrase sans rien dire. Si ce cas
        # ne detruisait pas, le cas 2 ne prouverait pas que le script apporte quelque chose.
        src5 = ecrire(os.path.join(tmp, "t_src.dhsp"), SRC)
        occ5 = ecrire(os.path.join(tmp, "t_occ.dhsp"), AUTRE)
        emp5 = empreinte(occ5)
        shutil.move(src5, occ5)
        check("5. temoin : un `mv` nu ECRASE la cible sans rien dire",
              empreinte(occ5) != emp5 and not os.path.isfile(src5))

        # --- 6. TEMOIN : et le contenu detruit est bien celui du collegue ------------------
        check("6. temoin : le contenu du collegue a disparu",
              "DUnAutre" not in io.open(occ5, encoding="iso-8859-1").read())

        # --- 7. source absente : erreur utilisateur, pas trace interne --------------------
        code, js, err = lancer("--source", os.path.join(tmp, "fantome.dhsp"),
                               "--dest", os.path.join(tmp, "x.dhsp"))
        check("7. source absente : code 1 et message clair",
              code == 1 and "introuvable" in err, err[:120])

        # --- 8. la sortie est en UTF-8 forcee ----------------------------------------------
        src8 = ecrire(os.path.join(tmp, "accent_ee.dhsp"), SRC)
        d8 = os.path.join(tmp, "accent_uu.dhsp")
        r = subprocess.run([sys.executable, MOVE, "--source", src8, "--dest", d8],
                           capture_output=True)
        try:
            r.stdout.decode("utf-8")
            ok8 = True
        except UnicodeDecodeError:
            ok8 = False
        check("8. la sortie JSON est decodable en UTF-8", ok8)

        # --- 9. UN NOM, UN SENS : le champ dit ce qu'il mesure ---------------------
        # Le champ s'appelait `verifie`. Deux autres scripts du skill rendent `verified`
        # et repondent a une AUTRE question (la validite du fichier). Deux orthographes
        # du meme mot pour deux questions : le lecteur ne pouvait pas les distinguer.
        src9 = ecrire(os.path.join(tmp, "n_gttz110.dhsp"), SRC)
        d9 = os.path.join(tmp, "n_gtuz110.dhsp")
        code, js, err = lancer("--source", src9, "--dest", d9)
        check("9. l'ancienne orthographe `verifie` a disparu de la sortie",
              js is not None and "verifie" not in js, str(js))
        check("9b. et la sortie porte `transport_fidele`",
              js is not None and js.get("transport_fidele") is True, str(js))

        # --- 10. TEMOIN : les deux questions ne sont pas la meme -------------------
        # Un source DEJA invalide (UTF-8 + LF) est transporte FIDELEMENT : le champ dit
        # vrai, et le fichier reste refuse par le verificateur du skill. C'est ce cas
        # qui rend le renommage necessaire plutot que cosmetique -- sous le nom
        # `verifie`, cette sortie se lisait « fichier verifie ».
        src10 = os.path.join(tmp, "n_invalide.dhsp")
        io.open(src10, "wb").write(
            "Public Procedure Créé\n  ; accent en UTF-8, fins de ligne LF\n"
            "EndProcedure\n".encode("utf-8"))
        d10 = os.path.join(tmp, "n_invalide_cible.dhsp")
        code, js, err = lancer("--source", src10, "--dest", d10)
        check("10. un fichier INVALIDE est transporte fidelement (code 0)",
              code == 0 and js is not None and js.get("transport_fidele") is True,
              "code=%s js=%s" % (code, js))
        rc_v = 0
        js_v = None
        try:
            rv = subprocess.run([sys.executable, VERIFY, "--path", d10],
                                capture_output=True)
            rc_v = rv.returncode
            out_v = rv.stdout.decode("utf-8", "replace")
            js_v = json.loads(out_v[out_v.index("{"):]) if "{" in out_v else None
        except Exception as exc:
            js_v = {"_erreur": str(exc)}
        check("10b. ... et le MEME fichier est declare invalide par verify_encoding",
              js_v is not None and js_v.get("valid") is False and rc_v != 0,
              "rc=%s js=%s" % (rc_v, str(js_v)[:160]))

        # --- 11. ANCRAGE : la page dit pourquoi les deux noms different ------------
        def _lit(rel):
            try:
                return io.open(os.path.join(HERE, "..", rel),
                               encoding="utf-8").read()
            except Exception:
                return ""

        skill_md = _lit("SKILL.md")
        page_enc = _lit(os.path.join("reference", "encoding-rules.md"))
        check("11. SKILL.md nomme le champ et le separe de `verified`",
              "transport_fidele" in skill_md and "verified" in skill_md,
              "SKILL.md : %d caracteres lus" % len(skill_md))
        check("11b. la page d'encodage porte la distinction transport / validite",
              "transport_fidele" in page_enc and "verify_encoding.py" in page_enc,
              "encoding-rules.md : %d caracteres lus" % len(page_enc))

        # --- 12. Le cout qu'un partenaire a mesure n'est pas ecrit ------------------
        # Ses 307 lignes detruites, vues un mois plus tard, n'ont pas ete reproduites : ni le
        # SKILL.md ni le script ne les racontent. Le mecanisme (nom canonique impose par
        # l'Erreur 105, deja pris, ecrase par un renommage) reste ecrit.
        script = _lit(os.path.join("scripts", "move_file.py"))
        for nom, texte in (("SKILL.md", skill_md), ("move_file.py", script)):
            plat = " ".join(texte.replace(">", " ").split())
            restes = [m for m in ("307 lignes", "8 procedures", "un mois plus tard", "chez un partenaire",
                                  "par chance via SVN") if m in plat]
            check("12. %s ne raconte plus le cout mesure chez un partenaire" % nom, not restes,
                  "encore ecrit : %s" % restes)
            check("12b. %s garde le mecanisme : nom canonique (Erreur 105), deja pris" % nom,
                  "Erreur 105" in plat and "canonique" in plat and "deja" in plat,
                  "%d caracteres lus" % len(texte))

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
