#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""S14, E22, S16 -- ce que le compilateur refuse autour des modules et des sections d'un masque.

- S14 (#908) : un module qui inclut un fichier commun dont la liste le declare (`Module "<lui>.dhop"`)
  se declare lui-meme -- erreur de compilation. Le conseil : retirer l'Include du module.
- E22 (#992) : dans un masque de surcharge, un Module declare seulement dans [diva_base] ne vaut pas
  pour [diva] -- une routine de ce module appelee dans [diva] ne compile pas.
- S16 (#992) : `Return` dans une procedure sans `Gosub` -- on sort par PReturn (FReturn en fonction).

Fixtures fabriquees (noms neutres), ISO-8859-1 + CRLF ; le linter est lance par son CLI.

Lancer :
    py linting-diva-code/tests/test_modules_et_sections.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))


def ecrire(rep, nom, lignes):
    os.makedirs(rep, exist_ok=True)
    chemin = os.path.join(rep, nom)
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return chemin


def lancer(chemin, *options):
    r = subprocess.run([sys.executable, LINT, "--path", chemin, *options], capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    js = json.loads(r.stdout.decode("utf-8", "replace"))
    constats = [f for k in ("errors", "warnings", "infos") for f in js.get(k, [])]
    return constats, js.get("non_verifie", [])


def de(constats, regle):
    return [f for f in constats if f["rule"] == regle]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="modsec_")
    try:
        # --- S14 : un module liste dans un commun qu'il inclut -----------------------------
        rep = os.path.join(tmp, "s14")
        ecrire(rep, "xxtc000.dhsp", ['Module "xxmt01.dhop"', 'Module "xxmt02.dhop"'])
        ecrire(rep, "xxtc001.dhsp", ['Include "xxtc000.dhsp"'])
        faute = ecrire(rep, "xxmt01.dhsp", ["; module 1", 'Include "xxtc000.dhsp"', "",
                                            "Public Procedure Calcul", "beginp", "endp"])
        c, _ = lancer(faute)
        s14 = de(c, "S14")
        cas("#908 -- le module inclut le commun qui le declare : S14, sur la ligne Include",
            len(s14) == 1 and s14[0]["line"] == 2 and "xxtc000.dhsp" in s14[0]["message"], str(s14))
        cas("decision -- S14 est une erreur (erreur de compilation), et conseille de retirer l'Include",
            bool(s14) and s14[0]["severity"] == "error" and "Retirer cet Include" in s14[0]["message"],
            str(s14))
        transitif = ecrire(rep, "xxmt02.dhsp", ['Include "xxtc001.dhsp"', "Public Procedure P2",
                                                "beginp", "endp"])
        c, _ = lancer(transitif)
        s14 = de(c, "S14")
        cas("par un inclus d'inclus : S14, qui nomme le fichier qui porte la ligne Module",
            len(s14) == 1 and s14[0]["message"].startswith("xxtc000.dhsp") and "xxtc001.dhsp" in s14[0]["message"],
            str(s14))
        direct = ecrire(os.path.join(tmp, "s14b"), "xxmt03.dhsp", ['Module "xxmt03.dhop"',
                                                                   "Public Procedure P3", "beginp", "endp"])
        c, _ = lancer(direct)
        cas("le fichier se declare lui-meme en direct : S14", len(de(c, "S14")) == 1, str(de(c, "S14")))
        commente = ecrire(os.path.join(tmp, "s14c"), "xxmt01.dhsp", ['; Include "xxtc000.dhsp"'])
        ecrire(os.path.join(tmp, "s14c"), "xxtc000.dhsp", ['Module "xxmt01.dhop"'])
        c, _ = lancer(commente)
        cas("un Include commente : muet", not de(c, "S14"), str(de(c, "S14")))
        rep = os.path.join(tmp, "s14g")
        ecrire(rep, "xxtc000.dhsp", ['; Module "xxmt01.dhop"', ';* Module "xxmt01.dhop"', 'Module "xxmt02.dhop"'])
        contourne = ecrire(rep, "xxmt01.dhsp", ['Include "xxtc000.dhsp"'])
        c, _ = lancer(contourne)
        cas("le contournement du partenaire -- la ligne Module commentee dans le commun : muet",
            not de(c, "S14"), str(de(c, "S14")))
        prefixe = ecrire(os.path.join(tmp, "s14d"), "xxmt01b.dhsp", ['Include "xxtc000.dhsp"'])
        ecrire(os.path.join(tmp, "s14d"), "xxtc000.dhsp", ['Module "xxmt01.dhop"'])
        c, _ = lancer(prefixe)
        cas("un nom qui n'est que le prefixe (xxmt01b face a xxmt01) : muet", not de(c, "S14"),
            str(de(c, "S14")))
        absent = ecrire(os.path.join(tmp, "s14e"), "xxmt01.dhsp", ['Include "inconnu.dhsp"'])
        c, nv = lancer(absent)
        cas("un inclus introuvable : non verifie, pas de constat",
            not de(c, "S14") and any(n["rule"] == "S14" for n in nv), str(nv))

        # --- E22 : un Module de [diva_base] appele dans [diva] -------------------------------
        rep = os.path.join(tmp, "e22")
        ecrire(rep, "xxtmchkcli.dhsp", ["Public Function int Give_Cli(Code)", "beginf", "freturn(0)",
                                        "endf"])
        masque = ["xwin-masque 2.0", "[masque]", "[diva]",
                  "Public Procedure Controle_Client",          # ligne 4
                  "beginp",
                  "\tif Give_Cli(Fiche.Code) <> 0",            # ligne 6
                  "\tendif",
                  "endp",
                  "[/diva]",
                  "[diva_base]",
                  'Module "xxtmchkcli.dhop"',
                  "[/diva_base]"]
        faute = ecrire(rep, "xxez001_sqlu.dhsf", masque)
        c, _ = lancer(faute)
        e22 = de(c, "E22")
        cas("#992 -- Give_Cli appele dans [diva], son Module declare seulement dans [diva_base] : E22",
            len(e22) == 1 and e22[0]["line"] == 6 and "xxtmchkcli.dhop" in e22[0]["message"], str(e22))
        cas("decision -- E22 est une erreur : les Module ne s'heritent pas du [diva_base]",
            bool(e22) and e22[0]["severity"] == "error", str(e22))
        c, _ = lancer(ecrire(rep, "xxei001_sqlu.dhsi", masque))
        cas("un masque d'impression (.dhsi) porte les memes blocs : E22 aussi",
            [f["line"] for f in de(c, "E22")] == [6], str(de(c, "E22")))
        redeclare = list(masque)
        redeclare.insert(3, 'Module "xxtmchkcli.dhop"')
        c, _ = lancer(ecrire(rep, "xxez002_sqlu.dhsf", redeclare))
        cas("le meme Module redeclare dans [diva] : muet", not de(c, "E22"), str(de(c, "E22")))
        champ = [l.replace("Give_Cli(Fiche.Code)", "Fiche.Give_Cli") for l in masque]
        c, _ = lancer(ecrire(rep, "xxez003_sqlu.dhsf", champ))
        cas("un champ qui porte le nom de la routine (Fiche.Give_Cli) : muet", not de(c, "E22"),
            str(de(c, "E22")))
        sans_source = [l.replace("xxtmchkcli", "xxtmchkabsent") for l in masque]
        c, nv = lancer(ecrire(rep, "xxez004_sqlu.dhsf", sans_source))
        cas("le source du module introuvable : non verifie, pas de constat",
            not de(c, "E22") and any(n["rule"] == "E22" for n in nv), str(nv))
        redeclare_absent = list(sans_source)
        redeclare_absent.insert(3, 'Module "xxtmchkabsent.dhop"')
        c, nv = lancer(ecrire(rep, "xxez005_sqlu.dhsf", redeclare_absent))
        cas("un Module redeclare dans [diva], meme sans source : rien a verifier, ni constat ni non verifie",
            not de(c, "E22") and not [n for n in nv if n["rule"] == "E22"], str(nv))
        variable = list(masque)
        variable[5] = "\tif Give_Cli + 1 <> 0"
        variable.insert(3, "1 Give_Cli 10,0")
        c, _ = lancer(ecrire(rep, "xxez006_sqlu.dhsf", variable))
        cas("une variable declaree dans [diva], homonyme de la routine : muet", not de(c, "E22"),
            str(de(c, "E22")))
        publique = list(masque)
        publique[5] = "\tif Give_Cli + 1 <> 0"
        publique.insert(3, "Public 1 Give_Cli 10,0")
        c, _ = lancer(ecrire(rep, "xxez009_sqlu.dhsf", publique))
        cas("une variable declaree Public dans [diva], homonyme de la routine : muet", not de(c, "E22"),
            str(de(c, "E22")))
        instance = list(masque)
        instance[5] = "\tif Give_Cli.Code <> 0"
        instance.insert(3, 'Record "xxfdd.dhsd" CLI Give_Cli')
        c, _ = lancer(ecrire(rep, "xxez011_sqlu.dhsf", instance))
        cas("une instance de Record declaree dans [diva], homonyme de la routine (Give_Cli.Code) : muet",
            not de(c, "E22"), str(de(c, "E22")))
        nomme = list(masque)
        nomme[5] = "\tAutre(Give_Cli = 1)"
        c, _ = lancer(ecrire(rep, "xxez008_sqlu.dhsf", nomme))
        cas("un parametre nomme homonyme de la routine (Autre(Give_Cli = 1)) : muet", not de(c, "E22"),
            str(de(c, "E22")))
        autre_module = list(masque)
        autre_module.insert(3, 'Module "xxtmchkinconnu.dhop"')
        c, nv = lancer(ecrire(rep, "xxez007_sqlu.dhsf", autre_module))
        cas("un Module de [diva] dont le source est introuvable peut fournir la routine : non verifie, pas "
            "de constat", not de(c, "E22") and any(n["rule"] == "E22" for n in nv), str(nv))

        # --- S16 : Return sans Gosub ---------------------------------------------------------
        rep = os.path.join(tmp, "s16")
        source = ["Public Procedure Sortie_Anticipee",       # 1
                  "beginp",
                  "\tif X = 0",
                  "\t\tReturn",                                # 4
                  "\tendif",
                  "endp",
                  "Function int Calcul",                     # 7
                  "beginf",
                  "\tReturn",                                  # 9
                  "endf",
                  "Public Procedure Avec_Sous_Programme",    # 11
                  "beginp",
                  "\tGosub Traiter",
                  "\tPReturn",
                  "Label Traiter",
                  "\tReturn",                                  # 16
                  "endp"]
        c, _ = lancer(ecrire(rep, "xxtt001.dhsp", source))
        s16 = de(c, "S16")
        cas("#992 -- Return dans une procedure sans Gosub : S16, qui dit PReturn",
            any(f["line"] == 4 and "PReturn" in f["message"] for f in s16), str(s16))
        cas("dans une fonction : S16, qui dit FReturn",
            any(f["line"] == 9 and "FReturn" in f["message"] for f in s16), str(s16))
        cas("decision -- S16 est une erreur", bool(s16) and all(f["severity"] == "error" for f in s16),
            str(s16))
        cas("le Return d'un sous-programme appele par Gosub : muet", 16 not in [f["line"] for f in s16],
            str(s16))
        masque_return = ["xwin-masque 2.0", "[masque]", "[diva]", "Public Procedure P", "beginp",
                         "\tReturn", "endp", "[/diva]", "[diva_base]", "[/diva_base]"]
        c, _ = lancer(ecrire(rep, "xxez010_sqlu.dhsf", masque_return))
        cas("le bloc [diva] d'un masque : S16 aussi", [f["line"] for f in de(c, "S16")] == [6],
            str(de(c, "S16")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en ECHEC" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
