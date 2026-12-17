"""
Hook PreToolUse : empeche la corruption d'encodage des fichiers DIVA.

Bloque les appels Edit/MultiEdit/Write ciblant les fichiers texte Divalto
(.dhsp, .dhsq, .dhsd, .dhsf, .dhsi, .dhpt, .dhps) car les outils de Claude
ecrivent en UTF-8, corrompant les accents ISO-8859-1. Le masque imprimante
(.dhsi) est un masque comme le .dhsf : les 811 du standard sont en ISO-8859-1.

Le refus aiguille selon le geste : Write sur un fichier neuf -> creer avec
write_file.py ; toute modification (Edit, MultiEdit, Write sur un fichier qui
existe) -> patch_file.py, qui ne touche que les lignes visees. Il ecarte le script Python maison, avec sa raison, et dit quoi
faire si aucun outil du skill ne fait le geste.

Usage (automatique via hooks Claude Code) :
    Recoit le JSON du tool call sur stdin, exit 2 pour bloquer.
"""

import json
import os
import sys

DIVA_EXTENSIONS = (".dhsp", ".dhsq", ".dhsd", ".dhsf", ".dhsi", ".dhpt", ".dhps")

# Texte ASCII seul : il part sur stderr, que la console decode avec sa propre page de codes.
MODIFIER = (
    "MODIFIER le fichier : scripts/patch_file.py -- seules les lignes visees changent :\n"
    "  --op substitute --find \"ancien\" --content \"nouveau\"     changer un texte\n"
    "  --op insert|replace|delete --anchor \"texte d'une ligne\"   une ligne reperee par son texte\n"
    "  --op replace --anchor \"<debut>\" --end-anchor \"endp\"      un bloc entier, sans recopier l'ancien\n"
    "  --batch <lot.json>                                        plusieurs modifications, une ecriture\n"
    "  Texte exact d'une ligne accentuee : scripts/extract_lines.py.\n"
)

COMMUN = (
    "Pas de script Python maison, ni pour ecrire ni pour lire : une lecture en mode texte fait\n"
    "passer les CRLF pour des LF, et splitlines() coupe aussi sur l'octet 0x85 -- numeros de\n"
    "ligne faux, fichier reecrit en LF. Si aucune operation de patch_file ne fait le geste :\n"
    "donner au collaborateur la modification exacte a faire dans xwin, relire le fichier\n"
    "ensuite, et signaler le geste manquant (RETEX).\n"
    "Detail : skill writing-diva-files, reference/safe-methods.md."
)


def message(tool, ext, file_path):
    entete = (
        f"BLOQUE : les fichiers Divalto ({ext}) s'ecrivent avec le skill writing-diva-files\n"
        f"(ISO-8859-1 + CRLF) : Skill(\"writing-diva-files\").\n"
        f"\n"
        f"  Fichier : {file_path}\n"
        f"  Outil   : {tool}\n"
        f"\n"
        f"Pourquoi : l'outil {tool} de Claude ecrit en UTF-8 et corrompt les accents\n"
        f"(e accent -> FFFD) ; xwin7 refuse ensuite le fichier.\n"
        f"\n"
    )
    # Write sur un fichier qui existe deja est une reecriture complete : c'est une modification.
    if tool == "Write" and not os.path.exists(file_path):
        geste = (
            "CREER le fichier : scripts/write_file.py --path ... --content-file <fichier UTF-8>\n"
            + MODIFIER
        )
    else:
        geste = MODIFIER + "  Ne pas reecrire le fichier entier (write_file.py) pour le modifier.\n"
    return entete + geste + "\n" + COMMUN


def main():
    # Octets bruts, decodes en UTF-8 (ce qu'envoie Claude Code) : lu comme texte, stdin prend la
    # page de codes de la console (cp1252), et un contenu portant un caractere hors de cette page
    # (guillemet typographique, octets E2 80 9D) levait une erreur -- code 1, qui ne bloque pas :
    # l'ecriture passait.
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    except ValueError:
        sys.exit(0)

    file_path = data.get("tool_input", {}).get("file_path", "")
    if not file_path:
        sys.exit(0)

    # Normaliser et verifier l'extension
    normalized = file_path.replace("\\", "/").lower()

    if normalized.endswith(DIVA_EXTENSIONS):
        tool = data.get("tool_name", "?")
        ext = "." + normalized.rsplit(".", 1)[-1]
        print(message(tool, ext, file_path), file=sys.stderr)
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
