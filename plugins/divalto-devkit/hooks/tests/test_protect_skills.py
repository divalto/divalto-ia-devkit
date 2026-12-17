# -*- coding: utf-8 -*-
"""Cas de test de protect_skills.py : proteger le plugin installe, et rien d'autre.

Le hook surveillait `.claude/skills/`, la ou l'ancienne archive copiait les skills. Installe par la
marketplace, le plugin vit dans le cache de Claude Code : le hook ne protegeait plus aucun fichier
livre, et bloquait exactement les repertoires du collaborateur -- un skill personnel neuf dans
`~/.claude/skills/<nom>/` etait refuse, sauf a le prefixer `workspace-`, une convention de l'atelier
qui fabrique le plugin (#441).

Le hook est copie dans un plugin simule (`<home>/.claude/plugins/cache/mk/plugin-x/1.0.0/hooks/`),
lance comme Claude Code le lance (`py <racine>/hooks/protect_skills.py`, JSON UTF-8 sur stdin),
avec un HOME factice passe au seul sous-processus, et une console forcee en cp1252. Aucun poste
configure n'est requis.

HOOK_SOUS_TEST (variable d'environnement, facultative) : chemin d'un autre protect_skills.py a
eprouver -- sert a rejouer ces cas contre le code d'avant.

Lancer :
    py hooks/tests/test_protect_skills.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK = Path(os.environ.get("HOOK_SOUS_TEST")
            or Path(__file__).resolve().parent.parent / "protect_skills.py")
NEUTRE = None   # repertoire d'ou le hook est lance : jamais celui que l'entree declare comme cwd


def poser(chemin, texte="---\nname: x\n---\n"):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")


def plugin(racine):
    """Un plugin installe : le hook, un skill livre, une declaration, une page, un .mcp.json."""
    (racine / "hooks").mkdir(parents=True)
    shutil.copy2(HOOK, racine / "hooks" / "protect_skills.py")
    for rel in (("skills", "skill-livre", "SKILL.md"), ("hooks", "hooks.json"),
                ("instructions", "README.md"), (".mcp.json",)):
        poser(racine.joinpath(*rel))
    return racine


def lancer(racine, file_path, cwd, tool="Edit", brut=None, **env_en_plus):
    """Lance le hook du plugin `racine`. Rend (code, stderr decode en UTF-8)."""
    entree = brut if brut is not None else json.dumps({
        "session_id": "s", "hook_event_name": "PreToolUse", "cwd": str(cwd), "tool_name": tool,
        "tool_input": {"file_path": str(file_path)}}, ensure_ascii=False).encode("utf-8")
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(racine), PYTHONIOENCODING="cp1252",
               PYTHONDONTWRITEBYTECODE="1", **env_en_plus)
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, str(racine / "hooks" / "protect_skills.py")], input=entree,
                       capture_output=True, env=env, cwd=str(NEUTRE), timeout=30)
    return r.returncode, r.stderr.decode("utf-8", "replace")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail))
        if not ok:
            echecs.append(nom)

    global NEUTRE
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        NEUTRE = t / "lancement-neutre"
        NEUTRE.mkdir()
        home = t / "home"
        racine = plugin(home / ".claude" / "plugins" / "cache" / "mk" / "plugin-x" / "1.0.0")
        perso = home / ".claude" / "skills"
        poser(perso / "perso-existant" / "SKILL.md")
        projet = t / "projet"
        projet.mkdir()
        livre = racine / "skills" / "skill-livre"

        # --- #441 : ce qui appartient au collaborateur passe, quel que soit le nom -----------
        rc = [lancer(racine, perso / "outil-maison" / f, projet, "Write")[0]
              for f in ("SKILL.md", "scripts/outil.py")]
        cas("#441 -- creer un skill personnel neuf, SKILL.md puis un script, passe (sans prefixe)",
            rc == [0, 0], "exit %s" % rc)
        rc, _ = lancer(racine, perso / "perso-existant" / "SKILL.md", projet)
        cas("#441 -- modifier un skill personnel existant passe", rc == 0, "exit %d" % rc)
        rc, _ = lancer(racine, projet / ".claude" / "skills" / "neuf" / "SKILL.md", projet, "Write")
        cas("#441 -- creer un skill de projet passe", rc == 0, "exit %d" % rc)

        # --- ce que le plugin a installe est protege ----------------------------------------
        rc, err = lancer(racine, livre / "SKILL.md", projet)
        cas("modifier un skill livre est bloque", rc == 2, "exit %d" % rc)
        cas("le message dit ou poser un skill a soi, sans prescrire de prefixe",
            "~/.claude/skills/<nom>/" in err and "workspace-" not in err, err[:200])
        rc, _ = lancer(racine, os.path.join("scripts", "neuf.py"), livre, "Write")
        cas("un chemin relatif, depuis un skill livre (le cwd de l'entree), est bloque", rc == 2,
            "exit %d" % rc)
        rc = [lancer(racine, Path(str(livre).upper()) / "neuf.txt", projet, "Write")[0],
              lancer(racine, str(livre / "SKILL.md").replace("\\", "/"), projet)[0]]
        cas("une autre casse, ou des separateurs /, ne font pas sortir du plugin", rc == [2, 2],
            "exit %s" % rc)
        # La protection compare des chemins RESOLUS : le hook se situe par son propre emplacement,
        # l'entree peut designer le meme fichier par un nom long, un nom court 8.3 ou une jonction.
        formes, lien = [], t / "raccourci-plugin"
        if sys.platform == "win32":
            import ctypes
            import _winapi

            def nom(fonction, chemin):
                tampon = ctypes.create_unicode_buffer(32768)
                return tampon.value if fonction(str(chemin), tampon, 32768) else str(chemin)
            k32 = ctypes.windll.kernel32
            court, long_ = nom(k32.GetShortPathNameW, livre), nom(k32.GetLongPathNameW, livre)
            if court != long_:
                formes += [Path(court) / "SKILL.md", Path(long_) / "SKILL.md"]
            try:
                _winapi.CreateJunction(str(racine), str(lien))
                formes.append(lien / "skills" / "skill-livre" / "SKILL.md")
            except OSError:
                pass
        if formes:
            rc = [lancer(racine, f, projet)[0] for f in formes]
            cas("un nom long, un nom court 8.3 ou une jonction ne font pas sortir du plugin "
                "(%d formes)" % len(formes), rc == [2] * len(formes), "exit %s" % rc)
        else:
            print("  SAUTE les noms courts et la jonction : indisponibles sur ce poste")
        if lien.exists():
            os.rmdir(lien)          # la jonction seule, pas sa cible
        # Les formes que realpath ne ramene pas au chemin ordinaire : prefixe \\?\, volume par son
        # GUID, partage administratif. Comparees par leur IDENTITE, pas par leur texte.
        formes = []
        if sys.platform == "win32":
            cible = str(livre / "SKILL.md")
            lecteur, reste = os.path.splitdrive(nom(k32.GetLongPathNameW, cible))
            tampon = ctypes.create_unicode_buffer(64)
            guid = tampon.value if k32.GetVolumeNameForVolumeMountPointW(lecteur + "\\", tampon,
                                                                          64) else ""
            for f in ("\\\\?\\" + lecteur + reste,
                      guid + reste.lstrip("\\") if guid else "",
                      "\\\\localhost\\" + lecteur[0] + "$" + reste,
                      "\\\\127.0.0.1\\" + lecteur[0] + "$" + reste,
                      "\\\\?\\UNC\\localhost\\" + lecteur[0] + "$" + reste):
                if f and os.path.exists(f):
                    formes.append(f)
        if formes:
            rc = [lancer(racine, f, projet)[0] for f in formes]
            cas("les formes \\\\?\\, volume GUID et partage administratif ne font pas sortir du "
                "plugin (%d formes)" % len(formes), rc == [2] * len(formes), "exit %s" % rc)
        else:
            print("  SAUTE les formes \\\\?\\ et UNC : indisponibles sur ce poste")
        rc, _ = lancer(racine, "~/" + "/".join(Path(*livre.relative_to(home).parts).parts) +
                       "/SKILL.md", projet, USERPROFILE=str(home), HOME=str(home))
        cas("un chemin en ~ vers un skill livre est bloque", rc == 2, "exit %d" % rc)
        voisin = racine.parent / (racine.name + "-ancien") / "skills" / "skill-livre"
        poser(voisin / "SKILL.md")
        rc, _ = lancer(racine, voisin / "SKILL.md", projet)
        cas("un repertoire voisin au nom proche (une ancienne version, 1.0.0-ancien) n'est pas le "
            "plugin", rc == 0, "exit %d" % rc)

        # --- decision : TOUT le plugin, pas seulement ses skills ----------------------------
        rc = [lancer(racine, racine.joinpath(*rel), projet)[0]
              for rel in (("hooks", "hooks.json"), ("hooks", "protect_skills.py"),
                          ("instructions", "README.md"), (".mcp.json",), ("skills", "neuf", "SKILL.md"))]
        cas("decision -- les autres fichiers du plugin (hooks, declaration, page, .mcp.json, un skill "
            "neuf dans skills/) sont proteges", rc == [2, 2, 2, 2, 2], "exit %s" % rc)

        # --- decision : le plugin du workspace reste modifiable, le depot aval non ----------
        ws = t / "atelier"
        poser(ws / "tools" / "skills" / "workspace-exporting-plugin" / "SKILL.md")
        r_ws = plugin(ws / "plugin")
        rc = [lancer(r_ws, r_ws.joinpath(*rel), ws)[0]
              for rel in (("skills", "skill-livre", "SKILL.md"), ("hooks", "hooks.json"))]
        cas("decision -- le plugin du workspace, charge en place, reste modifiable",
            rc == [0, 0], "exit %s" % rc)
        aval = t / "depot-aval"
        poser(aval / "plugins" / "tools" / "skills" / "un-autre-outil" / "SKILL.md")
        r_aval = plugin(aval / "plugins" / "divalto-devkit")
        rc, _ = lancer(r_aval, r_aval / "skills" / "skill-livre" / "SKILL.md", aval)
        cas("decision -- un depot sans l'outil d'export du workspace (le depot aval) est protege",
            rc == 2, "exit %d" % rc)

        # --- l'entree est lue en UTF-8 : un profil accentue reste protege -------------------
        h_acc = t / "Hélène"
        r_acc = plugin(h_acc / ".claude" / "plugins" / "cache" / "mk" / "plugin-x" / "1.0.0")
        rc, err = lancer(r_acc, r_acc / "skills" / "skill-livre" / "SKILL.md", projet)
        cas("sous un profil accentue, un skill livre reste protege, et le message reste lisible",
            rc == 2 and "Hélène" in err, "exit %d, %r" % (rc, err[:160]))

        # --- une entree inattendue laisse passer, sans trace --------------------------------
        sorties = [lancer(racine, None, projet, brut=b)
                   for b in (b"pas du json", b'{"tool_input": []}', b'{"tool_input": "x"}',
                             b'{"tool_input": {"file_path": 5}}')]
        cas("une entree illisible ou inattendue laisse passer, sans trace Python",
            all(rc == 0 and "Traceback" not in err for rc, err in sorties),
            str([(rc, err[-80:]) for rc, err in sorties]))

    print("")
    if echecs:
        print("BILAN : %d cas en ECHEC" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
