#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`install.py` -- le message final rapporte un resultat mesure, pas une intention.

Le bootstrap injectait un bloc de regles dans le `CLAUDE.md` du collaborateur, copiait
trois fichiers, puis affichait « Bootstrap termine. » **sans condition**. Rien n'etait
relu. Le message sortait a l'identique si le bloc n'avait pas ete injecte, si une copie
n'etait pas arrivee, ou si un fichier etait arrive vide -- et le collaborateur enchainait
en croyant son workspace prepare.

COMMENT CES CAS FONT LEUR PREUVE
--------------------------------
Sur le chemin nominal, un message inconditionnel et un message mesure disent la meme
chose. Les cas 3 a 6 font donc mentir une etape -- une injection annoncee et non faite,
une injection reduite a ses marqueurs, une copie annoncee et non faite, une copie arrivee
vide -- et exigent que le script le VOIE : exit 1, motif nomme sur stderr.

ET LA CONTRAINTE INVERSE, QUI COMPTE AUTANT
-------------------------------------------
C'est le bootstrap : il ne doit pas devenir plus fragile. Les cas 2b, 7, 8 et 10 gardent
cette frontiere -- un fichier deja present (meme vide), un paquet Python manquant, une
source absente ne sont PAS des effets manquants, et le bootstrap sort en 0. Les cas 7 et 8
passent dans les deux etats du code : c'est leur role (8b non : le decompte relu est neuf).

ET QUAND IL ECHOUE, IL DIT QUOI FAIRE
-------------------------------------
Les cas 11 a 13 : un `CLAUDE.md` qu'il ne sait pas traiter (bloc en double, UTF-16 depose
par PowerShell, marqueur ouvrant orphelin) le fait echouer PROPREMENT -- sans trace
Python, sans toucher au fichier, avec un remede qui corrige vraiment la cause.

Les cas 9 et 9b sont des PIN : ils cherchent une MENTION dans le source, pas un usage.
Ce sont les cas 3 a 6 qui mesurent l'usage ; 9 et 9b ne font que figer le nom.

Lancer :
    py instructions/tests/test_relecture_effet.py
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
INSTRUCTIONS = os.path.abspath(os.path.join(HERE, ".."))
INSTALL = os.path.join(INSTRUCTIONS, "install.py")

# Pilote de detournement : il charge le bootstrap, remplace UNE etape par une version
# qui annonce sans faire, puis lance main().
DETOURNEMENT = '''
import importlib.util, os, sys

INSTRUCTIONS, MODE = sys.argv[1], sys.argv[2]
ARGS = sys.argv[3:]
_spec = importlib.util.spec_from_file_location(
    "install", os.path.join(INSTRUCTIONS, "install.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

if MODE == "sans_injection":
    def _annonce_sans_faire(claude_md):
        print("Regles ajoutees dans %s" % claude_md)
    _mod.patch_claude_md = _annonce_sans_faire

elif MODE == "injection_partielle":
    def _marqueurs_seuls(claude_md):
        with open(str(claude_md), "a", encoding="utf-8") as fh:
            fh.write(os.linesep + _mod.MARKER_START + os.linesep
                     + _mod.MARKER_END + os.linesep)
        print("Regles ajoutees dans %s" % claude_md)
    _mod.patch_claude_md = _marqueurs_seuls

elif MODE == "copie_absente":
    def _copie_annoncee_non_faite(target):
        chemin = target / "CATALOG.md"
        print("CATALOG.md installe : %s" % chemin)
        return chemin
    _mod.copy_catalog_md = _copie_annoncee_non_faite

elif MODE == "copie_vide":
    def _copie_vide(target):
        chemin = target / "CATALOG.md"
        open(str(chemin), "wb").close()
        print("CATALOG.md installe : %s" % chemin)
        return chemin
    _mod.copy_catalog_md = _copie_vide

elif MODE == "retex_vide":
    def _retex_vide(target):
        chemin = target / "RETEX-skills.md"
        open(str(chemin), "wb").close()
        print("RETEX-skills.md installe : %s" % chemin)
        return chemin
    _mod.copy_retex = _retex_vide

elif MODE == "paquets_absents":
    _mod.check_dependances = lambda: ["PyYAML", "Jinja2", "Markdown"]

sys.argv = ["install.py"] + ARGS
_mod.main()
'''


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="boot_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def atelier(nom):
        """Un workspace vierge par cas : un nom partage ferait passer un cas qui
        affirme une existence grace au fichier du voisin."""
        chemin = os.path.join(tmp, nom)
        os.makedirs(chemin, exist_ok=True)
        return chemin

    def lancer(cible, *extra):
        r = subprocess.run([sys.executable, INSTALL, "--oui", "--path", cible,
                            "--create-claude-md"] + list(extra), capture_output=True)
        return (r.returncode, r.stdout.decode("utf-8", "replace"),
                r.stderr.decode("utf-8", "replace"))

    def detourner(mode, cible, instructions=INSTRUCTIONS):
        pilote = os.path.join(tmp, "detournement_%s.py" % mode)
        io.open(pilote, "w", encoding="utf-8", newline="").write(DETOURNEMENT)
        r = subprocess.run([sys.executable, pilote, instructions, mode, "--oui",
                            "--path", cible, "--create-claude-md"],
                           capture_output=True, cwd=tmp)
        return (r.returncode, r.stdout.decode("utf-8", "replace"),
                r.stderr.decode("utf-8", "replace"))

    def lire(chemin):
        try:
            return io.open(chemin, encoding="utf-8").read()
        except OSError:
            return ""

    try:
        # --- 1. bootstrap nominal ---------------------------------------------------
        w1 = atelier("w_nominal")
        code, out, err = lancer(w1)
        check("1. bootstrap nominal : exit 0", code == 0, err[:200])
        check("1b. le message final dit que les effets ont ete RELUS",
              "effets relus" in out, out[-260:])
        contenu1 = lire(os.path.join(w1, "CLAUDE.md"))
        check("1c. temoin : le bloc de regles est bien dans le CLAUDE.md, une seule fois",
              contenu1.count("<!-- diva-skills:rules -->") == 1
              and "Regles DIVA Skills" in contenu1,
              "%d caracteres lus" % len(contenu1))
        check("1d. temoin : les trois fichiers sont a la racine et non vides",
              all(os.path.isfile(os.path.join(w1, n))
                  and os.path.getsize(os.path.join(w1, n)) > 0
                  for n in ("4PRINCIPLES.md", "CATALOG.md", "RETEX-skills.md")))

        # --- 2. deuxieme passage : idempotent, et « deja present » n'est pas un echec -
        code2, out2, err2 = lancer(w1)
        check("2. relance sur un workspace deja prepare : exit 0", code2 == 0, err2[:200])
        check("2b. et les fichiers deja presents ne comptent pas comme manquants",
              "effets relus" in out2 and "deja present" in out2, out2[-300:])
        check("2c. temoin : toujours UN seul bloc de regles",
              lire(os.path.join(w1, "CLAUDE.md")).count("<!-- diva-skills:rules -->") == 1)

        # --- 3. injection annoncee et NON FAITE --------------------------------------
        w3 = atelier("w_sans_injection")
        code3, out3, err3 = detourner("sans_injection", w3)
        check("3. un bloc annonce mais jamais ecrit fait ECHOUER le bootstrap",
              code3 == 1, "code=%s" % code3)
        check("3b. et le motif nomme le bloc introuvable, sur stderr",
              "ECHEC" in err3 and "bloc de regles est introuvable" in err3, err3[:260])
        # L'echec doit ARRETER la sequence : un bootstrap qui enchaine sur « Pour
        # commencer » apres avoir rate son injection invite a travailler sur un
        # workspace qui n'est pas prepare.
        check("3c. ni le message de succes ni l'invitation a demarrer ne sortent",
              "effets relus" not in out3 and "Pour commencer" not in out3,
              out3[-220:])

        # --- 4. injection reduite a ses marqueurs ------------------------------------
        # Les marqueurs sont la : un controle qui ne cherche que les marqueurs se
        # declarerait satisfait. C'est le contenu injecte qui doit se relire.
        w4 = atelier("w_injection_partielle")
        code4, out4, err4 = detourner("injection_partielle", w4)
        check("4. une injection reduite a ses marqueurs est detectee", code4 == 1,
              "code=%s" % code4)
        check("4b. et le motif dit `injection partielle`",
              "injection partielle" in err4, err4[:260])

        # --- 5. copie annoncee et non faite ------------------------------------------
        w5 = atelier("w_copie_absente")
        code5, out5, err5 = detourner("copie_absente", w5)
        check("5. un fichier annonce installe mais absent fait ECHOUER", code5 == 1,
              "code=%s" % code5)
        check("5b. et le motif nomme le fichier absent a la relecture",
              "absent a la relecture" in err5 and "CATALOG.md" in err5, err5[:260])

        # --- 6. copie arrivee VIDE ----------------------------------------------------
        # Le fichier existe : un controle d'existence seul passerait.
        w6 = atelier("w_copie_vide")
        code6, out6, err6 = detourner("copie_vide", w6)
        check("6. un fichier arrive VIDE est detecte", code6 == 1, "code=%s" % code6)
        check("6b. et le motif dit `vide`", "vide a la relecture" in err6, err6[:260])

        # --- 7. NON-FRAGILITE : un paquet Python manquant ne bloque pas ---------------
        # Ce cas doit passer dans les deux etats du code : c'est la contrainte inverse.
        w7 = atelier("w_paquets")
        code7, out7, err7 = detourner("paquets_absents", w7)
        check("7. des paquets Python manquants ne font PAS echouer le bootstrap",
              code7 == 0, "code=%s err=%s" % (code7, err7[:200]))

        # --- 8. NON-FRAGILITE : une source absente n'est pas un effet manquant --------
        # install.py copie depuis SON repertoire. Seul, il n'a rien a copier : il le dit
        # et va au bout. Il n'y avait rien a faire -- ce n'est pas un echec.
        solitaire = atelier("w_source_solitaire")
        shutil.copy2(INSTALL, os.path.join(solitaire, "install.py"))
        w8 = atelier("w_sans_sources")
        proc8 = subprocess.run(
            [sys.executable, os.path.join(solitaire, "install.py"), "--oui",
             "--path", w8, "--create-claude-md"], capture_output=True)
        out8 = proc8.stdout.decode("utf-8", "replace")
        err8 = proc8.stderr.decode("utf-8", "replace")
        check("8. sources absentes : le bootstrap le signale et sort en 0",
              proc8.returncode == 0 and "ATTENTION" in err8,
              "code=%s err=%s" % (proc8.returncode, err8[:200]))
        check("8b. et le decompte relu vaut 0 fichier, sans inventer d'echec",
              "0 fichier" in out8, out8[-240:])

        # --- 10. un fichier DEJA PRESENT, meme vide, n'est pas un effet manquant --------
        # Il n'est pas ecrase (c'est la regle) : l'exiger non vide faisait echouer le
        # bootstrap a CHAQUE passage, avec un remede qui ne corrigeait rien.
        w10 = atelier("w_deja_vide")
        for nom in ("RETEX-skills.md", "4PRINCIPLES.md"):
            open(os.path.join(w10, nom), "wb").close()
        code10, out10, err10 = lancer(w10)
        check("10. un RETEX-skills.md ou 4PRINCIPLES.md deja present et vide : exit 0",
              code10 == 0, "code=%s err=%s" % (code10, err10[:240]))
        check("10b. et il n'est pas ecrase",
              os.path.getsize(os.path.join(w10, "RETEX-skills.md")) == 0)

        # --- 11. un CLAUDE.md a DEUX blocs : echec, et le remede qui va avec ------------
        w11 = atelier("w_deux_blocs")
        bloc = "<!-- diva-skills:rules -->\nancien\n<!-- /diva-skills:rules -->\n"
        io.open(os.path.join(w11, "CLAUDE.md"), "w", encoding="utf-8").write(
            "# Projet\n\n" + bloc + "\nmilieu\n\n" + bloc)
        code11, out11, err11 = lancer(w11)
        check("11. deux blocs de regles dans CLAUDE.md : le bootstrap echoue",
              code11 == 1, "code=%s" % code11)
        check("11b. et il dit de n'en garder qu'un (pas « verifier les droits »)",
              "n'en garder qu'un" in err11, err11[:400])

        # --- 12. un CLAUDE.md en UTF-16 : refus propre, fichier intact ----------------
        # `Out-File` de PowerShell 5.1 ecrit en UTF-16 par defaut.
        w12 = atelier("w_utf16")
        chemin12 = os.path.join(w12, "CLAUDE.md")
        brut12 = "# Projet\r\n".encode("utf-16")
        open(chemin12, "wb").write(brut12)
        code12, out12, err12 = lancer(w12)
        check("12. CLAUDE.md en UTF-16 : echec propre, sans trace Python",
              code12 == 1 and "Traceback" not in err12, "code=%s err=%s" % (code12, err12[-300:]))
        check("12b. le message nomme l'encodage et le fichier n'est pas touche",
              "UTF-16" in err12 and open(chemin12, "rb").read() == brut12, err12[:300])
        # Le refus doit arriver AVANT les copies : un workspace qui garde un RETEX-skills.md
        # sans bloc de regles ne remonte rien, ET le hook de demarrage se tait pour toujours
        # (il ne regarde que la presence du fichier). Le bootstrap ne doit rien laisser.
        check("12c. et RIEN n'a ete copie dans le workspace",
              not any(os.path.exists(os.path.join(w12, n)) for n in
                      ("RETEX-skills.md", "4PRINCIPLES.md", "CATALOG.md")),
              str(sorted(os.listdir(w12))))

        # Les deux BOM UTF-16 : `Out-File -Encoding Unicode` ecrit le petit-boutien,
        # `-Encoding BigEndianUnicode` le gros-boutien. Reconnaitre l'un et pas l'autre
        # ferait retomber le second sur un message d'encodage vague.
        w12b = atelier("w_utf16_be")
        chemin12b = os.path.join(w12b, "CLAUDE.md")
        open(chemin12b, "wb").write(b"\xfe\xff" + "# Projet\r\n".encode("utf-16-be"))
        code12b, _, err12b = lancer(w12b)
        check("12d. UTF-16 big-endian aussi", code12b == 1 and "UTF-16" in err12b,
              "code=%s err=%s" % (code12b, err12b[-200:]))

        # --- 13. un marqueur ouvrant orphelin : refus propre, fichier intact -----------
        w13 = atelier("w_orphelin")
        chemin13 = os.path.join(w13, "CLAUDE.md")
        texte13 = "# Projet\n\n<!-- diva-skills:rules -->\nbloc coupe\n"
        io.open(chemin13, "w", encoding="utf-8", newline="").write(texte13)
        code13, out13, err13 = lancer(w13)
        check("13. marqueur ouvrant sans marqueur fermant : echec propre, sans trace",
              code13 == 1 and "Traceback" not in err13, "code=%s err=%s" % (code13, err13[-300:]))
        check("13b. le message le dit et le fichier n'est pas touche",
              "fermant" in err13 and io.open(chemin13, encoding="utf-8", newline="").read()
              == texte13, err13[:300])
        check("13c. et rien n'a ete copie",
              not os.path.exists(os.path.join(w13, "RETEX-skills.md")),
              str(sorted(os.listdir(w13))))

        # --- 14. un fichier ARRIVE vide reste un echec ---------------------------------
        # Frontiere du cas 10 : « deja present » se mesure AVANT les copies. Calcule apres,
        # un fichier copie vide passerait pour preexistant, donc pour un succes.
        w14 = atelier("w_retex_copie_vide")
        code14, out14, err14 = detourner("retex_vide", w14)
        check("14. un RETEX-skills.md arrive VIDE est detecte", code14 == 1, "code=%s" % code14)
        check("14b. et le motif dit `vide`, en nommant ce fichier",
              "vide a la relecture" in err14 and "RETEX-skills.md" in err14, err14[:300])

        # --- 9. le message inconditionnel a disparu du source -------------------------
        # PIN : mention dans le source (les cas 3 a 6 mesurent l'usage).
        source = lire(INSTALL)
        check("9. plus aucun `print(\"Bootstrap termine.\")` inconditionnel",
              'print("Bootstrap termine.")' not in source,
              "%d caracteres lus" % len(source))
        check("9b. et le script porte bien une fonction de relecture",
              "def verifier_effets(" in source and "verifier_effets(claude_md" in source)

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
