# -*- coding: utf-8 -*-
"""Cas de test de protect_encoding.py : le refus mene au geste d'edition, pas a la reecriture.

Le refus ne proposait que write_file.py, qui reecrit le fichier entier, a qui voulait MODIFIER un
source ; il ne nommait pas patch_file.py et ne disait pas pourquoi ne pas ecrire son propre script.
Cinq RETEX decrivent la suite : un aller-retour Python fait main (#740, #746, #755, #758, #778),
dont deux pieges mesures -- une lecture en mode texte qui fait passer les CRLF pour des LF (#740),
et splitlines() qui coupe aussi sur l'octet 0x85 (#746).

Le hook est lance comme Claude Code le lance (`py protect_encoding.py`, JSON sur stdin), avec une
console forcee en cp1252. Aucun poste configure n'est requis.

HOOK_SOUS_TEST (variable d'environnement, facultative) : chemin d'un autre protect_encoding.py a
eprouver -- sert a rejouer ces cas contre le code d'avant.

Lancer :
    py hooks/tests/test_protect_encoding.py
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
HOOK = Path(os.environ.get("HOOK_SOUS_TEST") or ICI.parent / "protect_encoding.py")
DECLARATION = ICI.parent / "hooks.json"


def lancer(tool, file_path="C:/clients/zz/zzpmexemple.dhsp", contenu=None):
    """Lance le hook. Rend (code, stderr decode). `contenu` : un Write qui porte ce texte, envoye
    en UTF-8 brut (non echappe), comme Claude Code l'envoie."""
    entree_outil = {"file_path": file_path}
    if contenu is not None:
        entree_outil["content"] = contenu
    entree = json.dumps({"session_id": "s", "hook_event_name": "PreToolUse", "tool_name": tool,
                         "tool_input": entree_outil}, ensure_ascii=False).encode("utf-8")
    env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, "-B", str(HOOK)], input=entree, capture_output=True,
                       env=env, timeout=30)
    return r.returncode, r.stderr.decode("cp1252", "replace")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def cas(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + detail[:300]))
        if not ok:
            echecs.append(nom)

    # 1. #740, #755, #758 : Edit sur un source -> le geste d'edition, pas la reecriture.
    code, msg = lancer("Edit")
    cas("1. #740/#755/#758 : Edit refuse, et le refus mene a patch_file.py (insert, substitute, lot)",
        code == 2 and "patch_file.py" in msg and "--op insert" in msg and "substitute" in msg
        and "--batch" in msg, msg)
    cas("1b. Edit : write_file.py n'est pas propose pour modifier (seulement ecarte)",
        "CREER" not in msg and "Ne pas reecrire le fichier entier (write_file.py)" in msg, msg)

    # 2. #778 : un bloc entier se remplace sans recopier l'ancien texte.
    cas("2. #778 : le refus nomme le remplacement d'un bloc borne par deux reperes (--end-anchor)",
        "--end-anchor" in msg, msg)

    # 3. #740 et #746 : pas de script maison, avec ses deux pieges mesures.
    cas("3. #740/#746 : pas de script maison, ni en ecriture ni en lecture, avec la raison",
        "maison" in msg and "lire" in msg and "mode texte" in msg and "splitlines()" in msg
        and "0x85" in msg, msg)

    # 4. Decision : si aucune operation ne fait le geste, le collaborateur le fait dans xwin.
    cas("4. Decision : geste non couvert -> modification exacte au collaborateur (xwin), relue, RETEX",
        "modification exacte a faire dans xwin" in " ".join(msg.split()) and "relire" in msg
        and "RETEX" in msg, msg)

    # 5. Write : creer avec write_file.py, modifier avec patch_file.py.
    code, msg = lancer("Write")
    cas("5. Write : creer -> write_file.py, modifier -> patch_file.py",
        code == 2 and "CREER" in msg and "write_file.py" in msg and "patch_file.py" in msg, msg)

    # 5b. Write sur un fichier qui existe : une reecriture complete, donc une modification.
    existant = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zz_existant_%d.dhsp" % os.getpid())
    open(existant, "wb").close()
    try:
        code, msg = lancer("Write", existant)
    finally:
        os.remove(existant)
    cas("5b. Write sur un source qui existe : traite comme une modification (patch_file, pas de reecriture)",
        code == 2 and "CREER" not in msg and "Ne pas reecrire le fichier entier" in msg, msg)

    # 5c. Defaut ancien : l'entree arrive en UTF-8 brut ; lue avec la page de codes de la console
    # (cp1252), un contenu portant un guillemet typographique faisait planter le hook (code 1), et
    # l'ecriture passait.
    code, msg = lancer("Write", contenu="  ; texte ”cite”")
    cas("5c. Defaut ancien : un Write dont le contenu porte un guillemet typographique est bien refuse "
        "(console cp1252)", code == 2 and "write_file.py" in msg, "code %s %r" % (code, msg[-200:]))

    # 6. MultiEdit : declare dans le declencheur, et traite comme une modification.
    decl = json.load(open(DECLARATION, encoding="utf-8"))
    entree = [h for h in decl["hooks"]["PreToolUse"]
              if any("protect_encoding.py" in " ".join(x.get("args", [])) for x in h["hooks"])]
    motif = entree[0]["matcher"] if entree else ""
    code, msg = lancer("MultiEdit")
    cas("6. MultiEdit : nomme dans le declencheur du hook, et mene a patch_file.py",
        "MultiEdit" in motif.split("|") and code == 2 and "patch_file.py" in msg and "CREER" not in msg,
        "declencheur %r" % motif)

    # 6b. Decision : le masque imprimante (.dhsi) est protege comme le masque ecran (.dhsf).
    code, msg = lancer("Edit", "C:/clients/zz/zzmasque.dhsi")
    cas("6b. Decision : Edit sur un masque imprimante .dhsi est refuse, comme sur un .dhsf",
        code == 2 and "patch_file.py" in msg, "code %s" % code)

    # 7. Temoins : un fichier qui n'est pas un source DIVA passe ; le message reste en ASCII.
    code, msg_txt = lancer("Edit", "C:/clients/zz/notes.txt")
    code_maj, _ = lancer("Edit", "C:/clients/zz/ZZPM.DHSP")
    cas("7. Temoin : un .txt passe (exit 0, rien sur stderr) ; un .DHSP majuscule est bloque",
        code == 0 and msg_txt == "" and code_maj == 2, "%s %r %s" % (code, msg_txt, code_maj))
    _, brut = lancer("Write")
    cas("7b. Temoin : le message est en ASCII (stderr decode par la console)",
        all(ord(c) < 128 for c in brut), repr([c for c in brut if ord(c) >= 128][:5]))

    print("")
    if echecs:
        print("BILAN : %d cas en ECHEC" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
