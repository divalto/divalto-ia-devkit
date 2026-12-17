#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les validateurs disent leur verdict par leur code de retour, et un modele maison abime se voit.

Un partenaire a derive ses propres modeles d'objet metier ; un rechercher-remplacer global les a
abimes (#986), et il propose de leur passer les validateurs dans un controle automatique (#1003).
Trois choses l'en empechaient :
- les validateurs repondaient 0 meme quand leur rapport portait des erreurs : un controle qui lit
  le code de retour ne voyait rien (decision : 1 des qu'une erreur, 0 sinon -- les cinq) ;
- MCHK06 cherchait les fonctions obligatoires n'importe ou : un nom casse dans sa declaration mais
  reste dans un commentaire passait pour declare (et Get_<table>_Lib n'est pas obligatoire --
  decision : une entite sans libelle n'en a pas) ;
- MCHK04 lisait la directive OverWrittenBy jusque dans un commentaire, et exigeait des guillemets
  (decision : elle reste un avertissement).

Cette suite lance aussi les validateurs de quatre autres skills (zoom, RecordSql, coherence
inter-fichiers, nommage) : le contrat du code de retour est commun.

Lancer :
    py generating-objet-metier/tests/test_codes_retour.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SKILLS = os.path.dirname(SKILL)
SCRIPTS = os.path.join(SKILL, "scripts")
VALIDATEUR = os.path.join(SCRIPTS, "validate_mchk.py")
GENERATEUR = os.path.join(SCRIPTS, "generate_mchk.py")
AUTRES = {
    "validate_zoom": os.path.join(SKILLS, "generating-zoom-sql", "scripts", "validate_zoom.py"),
    "validate_rsql": os.path.join(SKILLS, "generating-recordsql", "scripts", "validate_rsql.py"),
    "cross_validate": os.path.join(SKILLS, "creating-diva-entity", "scripts", "cross_validate.py"),
    "validate_names": os.path.join(SKILLS, "naming-diva-entities", "scripts", "validate_names.py"),
}


def lancer(script, *args):
    r = subprocess.run([sys.executable, script, *args], capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    out = r.stdout.decode("utf-8", "replace")
    return r.returncode, (json.loads(out) if out.strip() else None)


def regle(js, code):
    return [c for c in (js or {}).get("checks", []) if c.get("rule") == code]


def ecrire(rep, nom, texte):
    chemin = os.path.join(rep, nom)
    with open(chemin, "wb") as f:
        f.write(texte.encode("iso-8859-1"))
    return chemin


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    tmp = tempfile.mkdtemp(prefix="codesretour_")
    try:
        modele = os.path.join(tmp, "xxtmchkxxxx.dhsp")
        r = subprocess.run([sys.executable, GENERATEUR, "--params", "--domaine", "Retail",
                            "--entite", "XXXX", "--table", "XXXX", "--champ-cle", "XXXXCOD",
                            "--description", "Modele maison", "--ce", "Ce1,5",
                            "--msg-non-trouve", "9001", "--output", modele],
                           capture_output=True, cwd=SCRIPTS)
        cas("le modele genere (placeholders XXXX) est produit", r.returncode == 0 and os.path.isfile(modele),
            r.stderr.decode("utf-8", "replace")[:300])
        if not os.path.isfile(modele):
            raise SystemExit("BILAN : modele non genere, suite interrompue")
        texte = open(modele, "rb").read().decode("iso-8859-1")
        rc, js = lancer(VALIDATEUR, "--path", modele)
        cas("un modele a placeholders passe le validateur : valide, et code 0",
            js is not None and js.get("valid") is True and rc == 0, "rc=%s %s" % (rc, str(js)[:300]))

        # #986 : le renommage global casse une declaration, le nom survit en commentaire.
        abime = texte.replace("FieldNames_Min", "FieldNames_M6n") + "; Get_XXXX_FieldNames_Min\r\n"
        rc, js = lancer(VALIDATEUR, "--path", ecrire(tmp, "xxtmchkabime.dhsp", abime))
        m06 = regle(js, "MCHK06")
        cas("#986 -- une declaration cassee dont le nom reste en commentaire : MCHK06 la voit",
            len(m06) == 1 and "FieldNames_Min" in m06[0]["message"], str(m06))
        cas("decision -- un rapport qui porte une erreur sort en code 1 (#1003)",
            js is not None and js.get("valid") is False and rc == 1, "rc=%s valid=%s" % (rc, (js or {}).get("valid")))

        # Get_<table>_Lib : une entite sans libelle n'en a pas.
        sans_lib = texte.replace("Get_XXXX_Lib", "Get_XXXX_Autre")
        rc, js = lancer(VALIDATEUR, "--path", ecrire(tmp, "xxtmchksanslib.dhsp", sans_lib))
        cas("decision -- Get_<table>_Lib n'est pas obligatoire : le modele sans elle n'a pas de MCHK06, et sort en 0",
            "Get_XXXX_Lib" in texte and not regle(js, "MCHK06") and rc == 0,
            "rc=%s %s" % (rc, regle(js, "MCHK06")))

        # MCHK04 : la directive OverWrittenBy.
        lignes = texte.split("\r\n")
        directive = [l for l in lignes if l.lstrip().lower().startswith("overwrittenby")]
        cas("le modele genere porte une directive OverWrittenBy", len(directive) == 1, str(directive))
        commentee = texte.replace(directive[0], "; " + directive[0].strip()) if directive else texte
        rc, js = lancer(VALIDATEUR, "--path", ecrire(tmp, "xxtmchkcomm.dhsp", commentee))
        m04 = regle(js, "MCHK04")
        cas("une directive OverWrittenBy en commentaire ne surcharge rien : MCHK04",
            len(m04) == 1 and "absent" in m04[0]["message"], str(m04))
        cas("decision -- MCHK04 reste un avertissement, et un rapport sans erreur sort en code 0",
            bool(m04) and m04[0]["severity"] == "warning" and js.get("valid") is True and rc == 0,
            "rc=%s %s" % (rc, m04))
        nue = texte.replace(directive[0], "OverWrittenBy\tXXUMCHKXXXX.dhop") if directive else texte
        rc, js = lancer(VALIDATEUR, "--path", ecrire(tmp, "xxtmchknue.dhsp", nue))
        cas("la meme directive sans guillemets : pas de MCHK04", not regle(js, "MCHK04"),
            str(regle(js, "MCHK04")))

        # Le contrat est commun aux cinq validateurs.
        dhsp = ecrire(tmp, "zz.dhsp", "Procedure X\r\nbeginp\r\nendp\r\n")
        dhsq = ecrire(tmp, "zz.dhsq", "[ENTETE]\r\n")
        vide = ecrire(tmp, "vide.json", "{}")
        faux = ecrire(tmp, "faux.json", '{"fichier_rsql_compile": "zzrsabsent.dhoq"}')
        for nom, args in [("validate_zoom", ["--path", dhsp]), ("validate_rsql", ["--path", dhsq]),
                          ("cross_validate", ["--rsql", dhsq, "--mchk", dhsp, "--zoom", dhsp, "--tokens", faux]),
                          ("validate_names", ["--file", vide])]:
            rc, js = lancer(AUTRES[nom], *args)
            cas("%s : un rapport invalide sort en code 1" % nom,
                js is not None and js.get("valid") is False and rc == 1,
                "rc=%s valid=%s" % (rc, (js or {}).get("valid")))
        rc, js = lancer(AUTRES["cross_validate"], "--rsql", dhsq, "--mchk", dhsp, "--zoom", dhsp, "--tokens", vide)
        cas("cross_validate : un rapport valide sort en code 0", js is not None and js.get("valid") is True and rc == 0,
            "rc=%s valid=%s" % (rc, (js or {}).get("valid")))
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
