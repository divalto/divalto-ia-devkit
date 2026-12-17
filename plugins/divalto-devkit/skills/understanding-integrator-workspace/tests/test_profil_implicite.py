#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Confrontation profil <-> implicite, et lignes d'implicite a variable (#972, #1019).

  * #972 -- l'audit, lance avec un autre implicite que celui des profils (le leur introuvable,
    l'implicite du pack choisi par le collaborateur), confrontait TOUS les profils a cet
    implicite : un avertissement par couple (profil, champ), 55 sur le workspace du partenaire,
    qui noyaient les 2 vraies erreurs `coherence-versioncible`. Et une variable `%NOM%` sortait
    un constat par ligne.
  * #1019 -- le script lisait `implicites=` des profils sans jamais la comparer a `--implicit`.
  * Regles : un audit qui n'a pas confronte des profils reste « a
    presenter » (un avertissement, pas une information) ; une variable dans un implicite est une
    ERREUR -- aucun mecanisme standard ne la remplace, c'est un implicite gabarit.

Hors poste : workspaces fabriques (ISO-8859-1 + CRLF), racine Divalto fabriquee avec les deux
`.cfg`, registre neutralise.

Lancer : py understanding-integrator-workspace/tests/test_profil_implicite.py
"""
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def ecrire(chemin, texte):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    Path(chemin).write_bytes(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


def profil(nom, implicites=None, versioncible="X.48"):
    impl = 'implicites="%s"\n' % implicites if implicites is not None else ""
    return ('[profil]\nnom="%s"\n%srepobjet="/objets/zzpk"\nrepobjetsurcharge="/specifs/ws/objets"\n'
            'versioncible="%s"\n' % (nom, impl, versioncible))


def dhpt(*profils):
    return 'xwin-s-projet 2.0\n[general]\nnom="p"\n[profildefaut]\n' + "".join(profils) + '[sousprojets]\n'


def poste(tmp):
    """Racine Divalto avec les deux .cfg : les alias `specifs` et `objets` se resolvent."""
    root = tmp / "Divalto"
    for d in ("spe/ws/objets", "obj/zzpk"):
        (tmp / d).mkdir(parents=True, exist_ok=True)
    ecrire(root / "sys" / "divaltopath.cfg",
           "<NAME>specifs<PATH>%s<MULTIBASE><SHARENAME>\n<NAME>objets<PATH>%s<MULTIBASE><SHARENAME>\n"
           % (tmp / "spe", tmp / "obj"))
    ecrire(root / "sys" / "divaltoserver.cfg", "")
    return {"diva_root": str(root), "fconfig_dhfd": None, "source": "poste fabrique"}


def audit(tmp, dhpts, lignes, nom_implicite="implicites_pack.txt", env=None):
    ws = tmp / "ws"
    for nom, texte in dhpts.items():
        ecrire(ws / "projets" / nom, texte)
    impl = ws / nom_implicite
    ecrire(impl, "\n".join(lignes) + "\n")
    inf = poste(tmp)
    sys.modules.pop("check_workspace_coherence", None)
    mod = importlib.import_module("check_workspace_coherence")
    mod.discover_diva_root = lambda: inf
    vrai, tampon = sys.stdout, io.StringIO()
    sys.argv = ["check_workspace_coherence.py", "--workspace", str(ws), "--implicit", str(impl),
                "--confirmed-by-user"]
    ancien_env = dict(os.environ)
    os.environ.update(env or {})
    sys.stdout = tampon
    code = 0
    try:
        mod.main()
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdout = vrai
        os.environ.clear()
        os.environ.update(ancien_env)
    return code, json.loads(tampon.getvalue())


def regle(js, nom):
    return [f for f in js["findings"] if f["rule"] == nom]


LIGNES_PACK = ["/objets/autre/"]  # ni /objets/zzpk ni /specifs/ws/objets : rien ne correspond
tmps = []
try:
    # #972 -- la situation du partenaire : 2 .dhpt x 2 profils sur l'implicite du client, audit
    # avec celui du pack, versioncible divergents entre .dhpt.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {
        "achatu.dhpt": dhpt(profil("debug", "implicites_client.txt", "X.48"),
                            profil("release", "implicites_client.txt", "X.48")),
        "venteu.dhpt": dhpt(profil("debug", "implicites_client.txt", "X.41"),
                            profil("release", "implicites_client.txt", "X.41"))}, LIGNES_PACK)
    ne = regle(js, "coherence-profil-implicite-non-evaluee")
    cas("#972 : aucun avertissement par couple (profil, champ) pour des profils d'un autre implicite",
        not regle(js, "coherence-profil-implicite"), "%d" % len(regle(js, "coherence-profil-implicite")))
    cas("#972 : un seul constat, qui compte les 4 profils non evalues et les liste",
        len(ne) == 1 and len(ne[0]["profils"]) == 4 and "4 profil(s)" in ne[0]["message"], "%r" % ne)
    cas("#972 : les vraies erreurs restent (2 coherence-versioncible)",
        len(regle(js, "coherence-versioncible")) == 2, "%r" % regle(js, "coherence-versioncible"))
    cas("#1019 : le constat dit qu'aucun profil ne declare l'implicite audite, et ce qu'ils declarent",
        ne and "Aucun profil" in ne[0]["message"]
        and ne[0]["implicites_declares"] == ["implicites_client.txt"], "%r" % ne)
    cas("decision : non evalue = a presenter (avertissement)", ne and ne[0]["severity"] == "warning",
        "%r" % ne)

    # Garde : un profil qui declare l'implicite audite (casse differente) reste confronte.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {"achatu.dhpt": dhpt(profil("debug", "IMPLICITES_PACK.TXT"))}, LIGNES_PACK)
    cas("garde : le profil de l'implicite audite est confronte (casse ignoree)",
        len(regle(js, "coherence-profil-implicite")) == 2
        and not regle(js, "coherence-profil-implicite-non-evaluee"), "%r" % js["findings"])

    # Garde : un profil sans implicites= reste confronte.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {"achatu.dhpt": dhpt(profil("debug"))}, LIGNES_PACK)
    cas("garde : un profil sans implicites= reste confronte",
        len(regle(js, "coherence-profil-implicite")) == 2, "%r" % js["findings"])

    # Melange : un .dhpt sur l'implicite audite, un sur un autre.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {"achatu.dhpt": dhpt(profil("debug", "implicites_pack.txt")),
                           "venteu.dhpt": dhpt(profil("debug", "implicites_client.txt"))}, LIGNES_PACK)
    ne = regle(js, "coherence-profil-implicite-non-evaluee")
    cas("melange : seul le profil de l'implicite audite est confronte, l'autre est compte a part",
        len(regle(js, "coherence-profil-implicite")) == 2 and len(ne) == 1
        and [p["dhpt"] for p in ne[0]["profils"]] == ["venteu.dhpt"]
        and "Aucun profil" not in ne[0]["message"], "%r" % js["findings"])

    # Decision : un audit qui n'a pas confronte les profils ne sort pas « OK ».
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {"achatu.dhpt": dhpt(profil("debug", "implicites_client.txt"))},
                     ["/objets/zzpk/", "/specifs/ws/objets/"])
    cas("decision : seul constat = le non evalue, et l'audit sort en code 1 (a presenter)",
        code == 1 and [f["rule"] for f in js["findings"] if f["severity"] != "info"]
        == ["coherence-profil-implicite-non-evaluee"], "code %s, %r" % (code, js["findings"]))

    # Decision : une variable dans un implicite est une erreur, un constat par variable, jamais
    # remplacee -- meme si elle existe dans l'environnement.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {}, ["/%ZZVAR_972%/sources/", "/%ZZVAR_972%/fichiers/",
                               "%ZZAUTRE%\\objets", "/objets/zzpk/"],
                     env={"ZZVAR_972": str(tmp / "obj")})
    var = regle(js, "implicite-variable")
    par_nom = {f["variable"]: f for f in var}
    cas("decision : une erreur par variable, qui liste ses lignes",
        len(var) == 2 and par_nom.get("ZZVAR_972", {}).get("lignes") == [1, 2]
        and par_nom.get("ZZAUTRE", {}).get("lignes") == [3]
        and all(f["severity"] == "error" for f in var), "%r" % var)
    lv = [e for e in js["implicit_lines"] if e["type"] == "variable"]
    cas("decision : la variable n'est jamais remplacee, meme definie dans l'environnement",
        len(lv) == 3 and all(e["resolved"] is None for e in lv), "%r" % lv)
    # Un nom de variable commence par une lettre ou `_` : `%20` (espace encode) n'en est pas un ;
    # une variable a espace en est une.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    code, js = audit(tmp, {}, ["/specifs/client%20a%20b/", "/%DIVA ROOT%/sources/"])
    noms = sorted(f["variable"] for f in regle(js, "implicite-variable"))
    cas("variable : %20 n'est pas une variable, %DIVA ROOT% en est une", noms == ["DIVA ROOT"], "%r" % noms)

    # #972 (meme famille) : cheminbases et repobjet d'un .dhpt dont aucun profil ne declare
    # l'implicite audite ne sont pas confrontes a l'implicite substitue -- une erreur
    # `cheminbases-implicite` s'ajoutait au constat unique.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_pi_")); tmps.append(tmp)
    dh = dhpt(profil("debug", "implicites_client.txt")).replace(
        '[general]\n', '[general]\ncheminbases="/sources/zzpack_a/achat"\n')
    code, js = audit(tmp, {"achatu.dhpt": dh}, ["/sources/zzpack_b/", "/objets/zzpk_hf9/"])
    ne = regle(js, "coherence-profil-implicite-non-evaluee")
    cas("#972 : cheminbases d'un .dhpt non evalue n'est pas confronte a l'implicite substitue",
        not regle(js, "cheminbases-implicite") and ne and ne[0]["dhpts_non_evalues"] == ["achatu.dhpt"],
        "%r" % js["findings"])
    cas("#972 : repobjet d'un profil non evalue n'est pas confronte a l'implicite substitue",
        not [f for f in regle(js, "correctif-plus-recent-presume") if f.get("champ") == "repobjet"],
        "%r" % regle(js, "correctif-plus-recent-presume"))

    # Decision : parse_implicit (R-2/R-6), lance au protocole, refuse aussi une ligne a variable.
    import subprocess
    impl = tmp / "gabarit.txt"
    ecrire(impl, "/%divaltoREPBASEERP2%/sources/\n/specifs/ws/\n")
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, "parse_implicit.py"), "--path", str(impl),
                        "--confirmed-by-user"], capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    pj = json.loads(r.stdout.decode("utf-8"))
    cas("decision : parse_implicit classe la ligne a variable en erreur (type variable, exit 1)",
        r.returncode == 1 and pj["entries"][0]["type"] == "variable" and pj["summary_by_type"]["variable"] == 1
        and "erreur_variable" in pj, "exit %s %r" % (r.returncode, pj["entries"][:1]))

    # Une regle sans page n'est confrontee par rien : les trois constats sont documentes.
    import io as _io
    pages = {n: _io.open(os.path.join(os.path.dirname(HERE), "reference", n), encoding="utf-8").read()
             for n in ("profile.md", "implicit-file.md")}
    cas("les constats sont documentes : coherence-profil-implicite(-non-evaluee), implicite-variable",
        "`coherence-profil-implicite`" in pages["profile.md"]
        and "`coherence-profil-implicite-non-evaluee`" in pages["profile.md"]
        and "`implicite-variable`" in pages["implicit-file.md"], "")
    cas("#972 : plus un constat par ligne (alias non resolu, type non reconnu) pour ces lignes",
        not [f for f in js["findings"] if f["rule"] in ("R-3/R-4", "R-6")
             and "ZZ" in (f.get("harmony") or f.get("raw") or "")], "%r" % js["findings"])
finally:
    for t in tmps:
        shutil.rmtree(t, ignore_errors=True)

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
