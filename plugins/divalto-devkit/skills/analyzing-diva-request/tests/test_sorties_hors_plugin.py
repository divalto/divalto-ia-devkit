#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les fichiers de l'analyse s'ecrivent dans le workspace du collaborateur, jamais dans le plugin.

Les commandes du skill nomment leurs scripts relativement au repertoire des skills du plugin
(`py building-preaction-report/scripts/build_facts.py`) : c'est depuis ce repertoire qu'elles se
lancent telles qu'ecrites. Une sortie relative (`--output-dir output`, `> output/request.json`)
atterrissait donc dans le plugin installe, et l'`Edit` que le skill demande ensuite sur ces fichiers
(request.json au CP1, candidates au CP3, facts.json au CP5a) etait refuse par le hook du plugin.
Rejoue sur un plugin factice : livrable ecrit sous `skills/output/`, `Edit` refuse (code 2).

Ce skill est pilote par Claude : ces cas verifient la CONSIGNE ecrite (`SKILL.md`,
`reference/workflow.md`), blocs de commandes et chemins cites entre accents graves.

Lancer :
    py analyzing-diva-request/tests/test_sorties_hors_plugin.py [<repertoire du skill>]
(sans argument : ce skill ; avec un argument : une autre copie, pour rejouer un etat d'avant)
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(HERE)
PAGES = ("SKILL.md", os.path.join("reference", "workflow.md"))
DOSSIER = "{REPERTOIRE_SORTIE}"
CAS = []

# Un chemin qui commence par le nom nu `output` : relatif au repertoire courant.
_OUTPUT_NU = re.compile(r"(?<![\w{}/\\.\-])output(?=/|[\"'\s]|$)")
_OUTPUT_DIR = re.compile(r"--output-dir\s+(\S+)")


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(page):
    return io.open(os.path.join(SKILL, page), encoding="utf-8").read().replace("\r\n", "\n")


def morceaux_de_code(texte):
    """(numero de ligne, texte) de chaque ligne de bloc de commandes et de chaque chemin entre
    accents graves hors des blocs."""
    out, dans_bloc = [], False
    for n, ligne in enumerate(texte.split("\n"), start=1):
        if ligne.lstrip().startswith("```"):
            dans_bloc = not dans_bloc
            continue
        if dans_bloc:
            out.append((n, ligne))
        else:
            out.extend((n, m) for m in re.findall(r"`([^`\n]+)`", ligne))
    return out


def sites_relatifs(page):
    return ["%s:%d  %s" % (page, n, t.strip()[:90])
            for n, t in morceaux_de_code(lire(page)) if _OUTPUT_NU.search(t)]


@cas("1. Aucune commande ni aucun chemin cite n'ecrit ou ne lit dans un `output` relatif")
def cas_aucun_relatif():
    sites = [s for p in PAGES for s in sites_relatifs(p)]
    assert not sites, "%d site(s) relatif(s) :\n           %s" % (len(sites), "\n           ".join(sites))
    return "0 site relatif sur %s" % ", ".join(PAGES)


@cas("2. Chaque `--output-dir` vise le dossier du workspace, dans les deux pages")
def cas_output_dir():
    vus = []
    for p in PAGES:
        valeurs = [m.group(1) for _, t in morceaux_de_code(lire(p)) for m in _OUTPUT_DIR.finditer(t)]
        assert len(valeurs) >= 2, "%s : %d --output-dir (build_facts et render_livrable attendus)" % (p, len(valeurs))
        autres = [v for v in valeurs if v.strip('"') != DOSSIER]
        assert not autres, "%s : --output-dir hors du dossier du workspace : %s" % (p, autres)
        vus.append("%s %d" % (p, len(valeurs)))
    return ", ".join(vus)


@cas("3. Le dossier est defini : chemin absolu, dans le workspace du collaborateur, jamais sous le plugin")
def cas_defini():
    for p in PAGES:
        lignes = lire(p).split("\n")
        debut = [i for i, l in enumerate(lignes) if DOSSIER in l and "absolu" in l]
        assert debut, "%s : aucune ligne ne definit %s comme un chemin absolu" % (p, DOSSIER)
        paragraphe = []
        for l in lignes[debut[0]:]:
            if not l.strip() or (paragraphe and l.startswith("- ")):
                break
            paragraphe.append(l)
        l = " ".join(paragraphe).lower()
        for attendu in ("workspace", "jamais", "plugin"):
            assert attendu in l, "%s : la definition ne dit pas « %s »" % (p, attendu)
    return "definition presente dans %s" % ", ".join(PAGES)


@cas("4. Aucune consigne ne fait editer les gabarits du rendu : ils sont dans le plugin, que le hook protege")
def cas_gabarits():
    # Le CP5b faisait « editer les templates Jinja2 du skill rendering-preaction-livrable » : chez le
    # partenaire, ces fichiers sont dans le plugin installe, et `render_livrable.py` n'a aucune option
    # pour lire une copie des gabarits. La forme se retouche dans le livrable rendu.
    motif = re.compile(r"\b(editer|corriger|correction|modifier)\b[^.;\n]*\b(templates?|gabarits?)\b", re.I)
    sites = ["%s:%d  %s" % (p, n, l.strip()[:110])
             for p in PAGES for n, l in enumerate(lire(p).split("\n"), start=1) if motif.search(l)]
    assert not sites, "%d consigne(s) d'edition des gabarits :\n           %s" % (
        len(sites), "\n           ".join(sites))
    retouche = [l for l in lire("SKILL.md").split("\n") if "retoucher le livrable rendu" in l]
    assert retouche and DOSSIER in retouche[0], "la retouche de forme ne vise pas le livrable dans %s" % DOSSIER
    return "0 consigne d'edition des gabarits ; la forme se retouche dans %s" % DOSSIER


@cas("5. La recherche de la phase 3 couvre le pack livre : --max-files >= 8 075, --timeout >= 300")
def cas_bornes_phase3():
    # Le pack X.13 p223a est a plat : 8 075 sources. Prescrit a 20, `--max-files` n'en lisait que les
    # 20 premiers pour chaque recherche (0 trouvaille sur « Contremarque », mot de 65 sources). Mesure
    # avec 10000 : 5 mots-cles en 62 s ; avec `--timeout 60`, le 5e n'est pas atteint.
    vus = []
    for p in PAGES:
        for n, t in morceaux_de_code(lire(p)):
            for m in re.finditer(r"--max-files\s+(\d+)", t):
                assert int(m.group(1)) >= 8075, "%s:%d --max-files %s : un echantillon du pack" % (p, n, m.group(1))
                vus.append("%s:%d" % (p, n))
            for m in re.finditer(r"--timeout\s+(\d+)", t):
                assert int(m.group(1)) >= 300, "%s:%d --timeout %s : le 5e mot-cle n'est pas atteint" % (
                    p, n, m.group(1))
    assert len(vus) >= 2, "commande de la phase 3 absente d'une page : %s" % vus
    return "--max-files couvrant le pack en %s" % ", ".join(vus)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("Skill lu : %s" % SKILL)
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:4000]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
