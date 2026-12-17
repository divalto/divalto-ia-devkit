# -*- coding: utf-8 -*-
"""Lit l'interface publique embarquee dans un objet compile DIVA (.dhop).

Quand un module standard est livre compile sans son source (.dhsp absent : un module protege,
typiquement), l'objet porte tout de meme son interface publique, sous forme de texte : les
structures publiques (`Structure ... EndStructure`, en tete le plus souvent) et une ligne
`proto ...` par fonction publique, ses commentaires, ses parametres et `endproto`, le tout termine
par `endmodule` ; la sortie suit l'ordre de l'objet. La
signature lue ici est exacte, non deduite, et l'objet fait foi face a un fichier de prototypes
livre (--compare). Mesure sur les objets du standard X.13 : 6 564 des 7 393 objets portent des
prototypes (161 492) ; 274 portent des structures publiques, dont 17 n'ont que cela ; les 812
autres ont une interface vide. 2 403 des objets a prototypes n'ont pas de source du meme nom (dont
1 197 modules xxpm* / xxpp*). Confronte a son propre source, chaque objet qui en a un donne 0 ecart
de nature ni de parametres sur 132 828 fonctions.

Ce qu'il faut savoir en lisant la sortie :
- le mot `Public` du source y devient `proto` (des blancs devant `Structure`), et un `;` est
  ajoute en fin d'en-tete (meme apres un commentaire) ;
- seules les declarations de parametres sont gardees (les locales sont retirees) ;
- les constantes et les #define sont deja remplaces par leur valeur (`=FALSE` -> `=0`) ;
- les tabulations sont developpees (taquets tous les 3 caracteres) ;
- les commentaires du developpeur sont restitues tels quels ;
- une fonction peut etre declaree dans un fichier inclus par le module, pas dans son source.

Lecture seule : l'objet est ouvert en binaire, jamais modifie ni execute.

Usage :
    py extract_dhop_protos.py <fichier.dhop> [--function <nom>] [--compare <proto_livre.dhsp>]
    py extract_dhop_protos.py <dossier des objets> --function <nom>
Code de retour : 0 interface lue (et fonction trouvee si --function) ; 1 pas d'interface lisible,
ou fonction absente ; 2 fichier introuvable ou illisible ; 3 interface lue, mais un debut
d'interface plus haut dans l'objet est abime (elle peut etre partielle : la sortie le dit) -- y
compris quand la fonction demandee n'est pas dans la partie lue : « verdict incomplet », jamais 1.

Donne le DOSSIER des objets avec --function, il nomme le ou les objets dont l'interface declare
cette fonction (#830 : une fonction appelee partout, declaree dans aucun source livre). Seul
l'en-tete `proto` fait foi : un objet qui ne fait qu'APPELER la fonction porte aussi son nom dans
son binaire (au standard X.13, `gtpmpce.dhop` et `gtpmpce000.dhop` portent `Next_Mouv` en entier,
sans la declarer ; `gtpmfic.dhop` la declare ; dix autres `gtpmpce*.dhop` ne l'ont que dans un nom
plus long, `ReaderNext_MouvCA` par exemple, non comptes). La casse est ignoree. Code de retour : 0 au moins un objet
la declare ; 1 aucun des objets lus ; 2 dossier sans aucun objet `.dhop`, ou option incompatible
(pas de verdict) ; 3 un objet qui porte le nom a une interface abimee ou illisible (nomme, comme en
mode fichier) : la liste peut etre incomplete. La sortie dit combien d'objets ont ete lus, et nomme
ceux qui sont illisibles.

Les objets qui portent le nom SANS le declarer sont nommes a part, apres le verdict : un appelant,
ou une simple mention -- l'outil ne departage pas un appel d'une mention. Mesure sur les objets du
standard X.13 : `Bb_chargement_ap` (declare par `ggtt003.dhop` et `ggtt004.dhop`) est porte par
`ggpp003.dhop` et `ggpp004.dhop`, ou le graphe d'appels place ses appelants, et par
`ggttnga001.dhop`, qui ne le porte que dans le commentaire d'un de ses prototypes. Le nom n'apparait
qu'une fois dans `ggpp003.dhop`, ou le graphe compte quatre routines appelantes : ni le nombre ni
l'ordre des occurrences ne disent un ordre d'appel. Un objet a l'interface douteuse n'est pas range
parmi eux (il est deja nomme, avec sa reserve).
"""
import argparse
import os
import re
import sys

# L'interface commence par une structure publique ou par le premier prototype. Mesure : sur les
# 7 393 objets du standard X.13, la suite d'enregistrements qui finit par ` endmodule` commence par
# `proto` (6 334), par `Structure` (247) ou n'est que ` endmodule` (812, interface vide).
_REC_DEBUT = re.compile(rb"\x00([\x05-\xff])[ \t]*(?:proto|structure)[ \t]", re.IGNORECASE)
_REC_FIN = b"\x00\x0a endmodule"
# Le nom d'une fonction dans un en-tete `proto` : apres `Procedure`, ou apres `Function <type>`
# (`Function Num(9,2) Nom` compris). Mesure : le nom est isole sur les 161 492 en-tetes du standard
# X.13, sans doublon dans un meme bloc. Chercher le nom n'importe ou dans l'en-tete retenait aussi
# les fonctions dont un PARAMETRE porte ce nom.
_DECL = (r"(?:function\s+(\S+?\(\s*\d+(?:\s*,\s*\d+)?\s*\)|\S+)|procedure)"
         r"\s+(\w+)\s*(?:\(|;|$)")
_NOM = re.compile(r"^\s*proto\s+" + _DECL, re.IGNORECASE)
# Un fichier de prototypes livre, ou un source, declare sous la forme du source : `Public Function`,
# ou `Function` / `Procedure` sans `Public` (c'est la forme du fichier de prototypes de l'ecran
# tableau, qui ecrit `Function Int DefProcInterro_Apres(...)`).
_NOM_LIVRE = re.compile(r"^\s*(?:(?:proto|public)\s+)?" + _DECL, re.IGNORECASE)
# Un parametre de type structure : `RecordDiva [<module>.]<Structure> [nom]`. Au standard, 393 lignes
# dans les prototypes : 253 citent une structure decrite dans l'objet, 69 une structure qualifiee par
# son module (toutes decrites dans l'interface de ce module), 71 une structure que l'objet ne decrit
# pas.
_RECORDDIVA = re.compile(r"^\s*recorddiva\s+(?:(\w+)\.)?(\w+)", re.IGNORECASE)


def _lire_enregistrements(data, pos):
    """Suite d'enregistrements  00 <longueur:1 octet> <texte ISO-8859-1>. Rend (lignes, abime) :
    abime quand la suite bute sur un enregistrement incoherent (longueur qui deborde, octet nul
    dans le texte) plutot que sur la fin du texte."""
    lignes = []
    while pos + 2 <= len(data) and data[pos] == 0x00:
        n = data[pos + 1]
        txt = data[pos + 2:pos + 2 + n]
        if len(txt) != n or b"\x00" in txt:
            return lignes, True
        lignes.append(txt.decode("iso-8859-1"))
        pos += 2 + n
    return lignes, False


def extraire(data):
    """(lignes, abime). `lignes` : l'interface (structures et prototypes, jusqu'a endmodule), ou []
    si l'objet n'en porte pas de lisible ; la lecture s'arrete a `endmodule`, ce qui suit n'en fait
    pas partie. `abime` : la position d'un debut de bloc anterieur qui bute sur un enregistrement
    incoherent -- l'interface rendue peut alors n'etre que la fin de la vraie --, ou None. Au
    standard, aucun debut de bloc n'echoue avant celui qui aboutit."""
    abime = None
    for m in _REC_DEBUT.finditer(data):
        lignes, casse = _lire_enregistrements(data, m.start())
        for i, ligne in enumerate(lignes):
            if ligne.strip().lower() == "endmodule":
                return lignes[:i + 1], abime
        if casse and abime is None:
            abime = m.start()
    return [], abime


def extraire_bloc(data):
    """Les lignes de l'interface, ou []."""
    return extraire(data)[0]


def _premier_mot(ligne):
    mots = ligne.split()
    return mots[0].lower() if mots else ""


def nom_de(entete):
    """Le nom declare par une ligne d'en-tete `proto ...`, ou None."""
    m = _NOM.match(entete)
    return m.group(2) if m else None


def structures(lignes):
    """{nom en minuscules: [lignes de Structure a EndStructure]} des structures publiques."""
    res, courante = {}, None
    for ligne in lignes:
        mot = _premier_mot(ligne)
        if mot == "structure" and len(ligne.split()) > 1:
            courante = [ligne]
            res[ligne.split()[1].lower()] = courante
        elif courante is not None:
            courante.append(ligne)
            if mot == "endstructure":
                courante = None
    return res


def filtrer(lignes, nom):
    """Le seul prototype qui declare `nom` (casse ignoree), precede des structures publiques de
    l'objet que ses parametres utilisent (`RecordDiva <structure>`), et suivi d'une ligne pour
    chaque structure citee que l'objet ne decrit pas."""
    proto, garde = [], False
    for ligne in lignes:
        s = ligne.strip().lower()
        if s.startswith("proto"):
            garde = (nom_de(ligne) or "").lower() == nom.lower()
        if garde:
            proto.append(ligne)
        if s == "endproto":
            garde = False
    if not proto:
        return []
    connues = structures(lignes)
    utiles, ailleurs = [], []
    for ligne in proto:
        m = _RECORDDIVA.match(ligne.split(";", 1)[0])
        if not m:
            continue
        module, struct = m.group(1), m.group(2)
        if module:
            note = ("; Structure %s.%s d'un parametre : a lire dans l'interface de %s.dhop."
                    % (module, struct, module))
        elif struct.lower() in connues:
            if struct.lower() not in utiles:
                utiles.append(struct.lower())
            continue
        else:
            note = ("; Structure %s d'un parametre : non decrite dans cet objet, qui ne dit pas ou "
                    "elle l'est." % struct)
        if note not in ailleurs:
            ailleurs.append(note)
    res = []
    for cle in sorted(utiles, key=lambda c: lignes.index(connues[c][0])):
        res += connues[cle]
    return res + proto + ailleurs


def parametres(entete, motif=_NOM):
    """La liste des parametres d'un en-tete -- les parentheses qui SUIVENT le nom, pas la taille
    d'un type `Num(9,2)` --, normalisee (casse et blancs) : ['&path', 'filter']."""
    m = motif.match(entete)
    if not m or not m.group(0).rstrip().endswith("("):
        return []
    fin = entete.find(")", m.end())
    if fin < 0:
        return []
    return [re.sub(r"\s+", "", p).lower() for p in entete[m.end():fin].split(",") if p.strip()]


def nature(entete, motif=_NOM):
    """`function <type>` ou `procedure`, normalise (casse et blancs) : 'function num(9,2)'."""
    m = motif.match(entete)
    if not m:
        return None
    return "function " + re.sub(r"\s+", "", m.group(1)).lower() if m.group(1) else "procedure"


_SUITE = re.compile(r"\\\s*(?:;.*)?$")


def entete_complet(lignes, i):
    """L'en-tete de la ligne i, avec ses lignes de continuation : une liste de parametres longue
    se poursuit apres un `\\` en fin de ligne, que suivent parfois un commentaire et le `;` que le
    compilateur ajoute."""
    texte, j = lignes[i], i
    while _SUITE.search(texte) and j + 1 < len(lignes):
        j += 1
        texte = _SUITE.sub("", texte) + " " + lignes[j].strip()
    return texte


def entetes(lignes, motif=_NOM):
    """{nom en minuscules: (nom, nature, parametres)} des en-tetes d'une liste de lignes."""
    res = {}
    for i, ligne in enumerate(lignes):
        m = motif.match(ligne)
        if m:
            complet = entete_complet(lignes, i)
            res[m.group(2).lower()] = (m.group(2), nature(complet, motif), parametres(complet, motif))
    return res


def lire_proto_livre(chemin):
    """Les en-tetes d'un fichier de prototypes livre, ou d'un source (texte, ISO-8859-1)."""
    with open(chemin, "rb") as f:
        texte = f.read().decode("iso-8859-1")
    return entetes(texte.replace("\r\n", "\n").split("\n"), _NOM_LIVRE)


def comparer(bloc, livre, nom=None):
    """Lignes de commentaire qui disent l'ecart entre le fichier livre et l'objet (qui fait foi).
    Sont confrontes la nature (function et son type de retour, ou procedure) et la liste des
    parametres avec leur passage par adresse -- pas la declaration de chaque parametre."""
    objet = entetes(bloc)
    if nom:
        livre = {k: v for k, v in livre.items() if k == nom.lower()}
        if not livre:
            return ["; %s : absente du fichier livre, rien a confronter." % nom]
    if not livre:
        return ["; Aucune declaration de fonction lue dans le fichier livre : rien a confronter."]
    ecarts = []
    for cle, (n, nat, par) in sorted(livre.items()):
        if cle in objet and objet[cle][1:] != (nat, par):
            ecarts.append(";   %s : fichier livre %s (%s) / objet compile %s (%s)"
                          % (n, nat, ", ".join(par), objet[cle][1], ", ".join(objet[cle][2])))
    absentes = sorted(n for cle, (n, _nat, _par) in livre.items() if cle not in objet)
    communes = sum(1 for cle in livre if cle in objet)
    sortie = []
    if ecarts:
        sortie.append("; Ecart avec le fichier de prototypes livre -- l'objet compile fait foi :")
        sortie += ecarts
    elif not communes:
        sortie.append("; Aucune fonction commune avec le fichier livre : l'objet n'en verifie aucune.")
    else:
        sortie.append("; Aucun ecart avec le fichier de prototypes livre sur les %d fonction(s) "
                      "commune(s)." % communes)
    if communes:
        sortie.append(";   confrontes : la nature (type de retour) et la liste des parametres avec "
                      "leur passage par adresse ; pas la declaration de chaque parametre.")
    if absentes:
        sortie.append(";   absentes de l'objet, donc non verifiables par lui (rappels a ecrire par "
                      "l'appelant, fonctions non publiques ou d'un autre module) : %s"
                      % ", ".join(absentes))
    return sortie


def sans_interface(data, chemin):
    """Le message qui dit pourquoi aucune interface n'a ete lue."""
    if _REC_DEBUT.search(data):
        return ("Interface illisible dans %s : un debut de bloc existe mais n'aboutit pas a "
                "`endmodule` (objet tronque, ou forme inconnue)." % chemin)
    if _REC_FIN in data:
        return "Interface publique vide dans %s : ni fonction ni structure publique." % chemin
    return "Aucune interface publique lisible dans %s." % chemin


def chercher_module(dossier, nom, porteurs=None):
    """(declarants, lus, illisibles, douteux) pour les objets `.dhop` du dossier (sans ses
    sous-dossiers). `declarants` : [(fichier, en-tete)] des objets dont l'INTERFACE declare `nom`,
    casse ignoree -- un objet qui ne fait qu'appeler la fonction porte aussi le nom dans son binaire,
    seul l'en-tete `proto` fait foi. `lus` : le nombre d'objets ouverts. `illisibles` :
    [(fichier, erreur)]. `douteux` : [(fichier, message)] des objets qui portent le nom mais dont
    l'interface n'est pas sure, comme en mode fichier -- abimee (code 3 : elle peut n'etre que la fin
    de la vraie) ou illisible (un debut de bloc qui n'aboutit pas a `endmodule`).
    `porteurs`, si une liste est donnee, recoit les objets qui portent le nom sans le declarer, a
    l'interface sure : un appelant ou une simple mention, que la lecture ne departage pas. Le nom se
    cherche EN ENTIER, comme un identifiant (ni precede ni suivi d'une lettre, d'un chiffre ou d'un
    `_`) : `Bb_chargement` ne designe pas l'objet qui porte `Bb_chargement_ap`."""
    cle = nom.lower().encode("iso-8859-1", "replace")
    entier = re.compile(rb"(?<![a-z0-9_])" + re.escape(cle) + rb"(?![a-z0-9_])")
    declarants, lus, illisibles, douteux = [], 0, [], []
    for fic in sorted(os.listdir(dossier)):
        if not fic.lower().endswith(".dhop"):
            continue
        try:
            with open(os.path.join(dossier, fic), "rb") as f:
                data = f.read()
        except OSError as e:
            illisibles.append((fic, e.strerror or str(e)))
            continue
        lus += 1
        if not entier.search(data.lower()):
            continue
        lignes, abime = extraire(data)
        douteuse = True
        if abime is not None:
            douteux.append((fic, "ATTENTION : un debut d'interface plus haut dans l'objet (octet %d) bute "
                                 "sur un enregistrement incoherent : ce qui suit peut n'en etre que la fin"
                                 % abime))
        elif not lignes and _REC_DEBUT.search(data):
            douteux.append((fic, sans_interface(data, fic)))
        else:
            douteuse = False
        declare = False
        for i, ligne in enumerate(lignes):
            if (nom_de(ligne) or "").lower() == nom.lower():
                declarants.append((fic, entete_complet(lignes, i).strip()))
                declare = True
        if porteurs is not None and not declare and not douteuse:
            porteurs.append(fic)
    return declarants, lus, illisibles, douteux


def dire_porteurs(nom, porteurs):
    """Les lignes qui nomment les objets portant le nom sans le declarer."""
    if not porteurs:
        return []
    return (["; %d objet(s) porte(nt) le nom %s SANS le declarer : un appel, ou une simple mention "
             "(un commentaire, par exemple) -- l'outil ne departage pas un appel d'une mention, et l'ordre "
             "des occurrences n'est pas un ordre d'appel ; la routine appelante se lit au graphe d'appels :"
             % (len(porteurs), nom)]
            + ["; porte le nom sans le declarer : %s" % fic for fic in porteurs])


def main_dossier(dossier, nom):
    """Du nom d'une fonction a l'objet qui la declare, sur le dossier des objets."""
    porteurs = []
    declarants, lus, illisibles, douteux = chercher_module(dossier, nom, porteurs)
    for fic, err in illisibles:
        print("; ILLISIBLE : %s (%s) -- non lu, ce dossier n'est donc pas entierement verifie."
              % (fic, err))
    for fic, message in douteux:
        print("; INTERFACE DOUTEUSE : %s -- %s. Il porte le nom %s : ce qu'il declare n'est pas sur."
              % (fic, message, nom))
    if not lus:
        print("Erreur : aucun objet .dhop lu dans %s -- est-ce bien le dossier des objets ? Pas de "
              "verdict." % dossier, file=sys.stderr)
        return 2
    if not declarants:
        print("; %d objet(s) .dhop lu(s) dans %s : aucun ne declare %s dans son interface publique%s. "
              "Un `define` (alias vers une autre fonction) ou une constante d'include se cherchent "
              "dans les sources ; une fonction d'une surcharge, dans le dossier des objets du "
              "specifique." % (lus, dossier, nom,
                               " lisible -- verdict incomplet, %d interface(s) douteuse(s) ci-dessus"
                               % len(douteux) if douteux else ""))
        for ligne in dire_porteurs(nom, porteurs):
            print(ligne)
        return 3 if douteux else 1
    print("; %d objet(s) .dhop lu(s) dans %s ; interface publique qui declare %s (l'en-tete "
          "`proto` fait foi ; un objet qui porte le nom sans le declarer est nomme a part, apres) :"
          % (lus, dossier, nom))
    for fic, entete in declarants:
        print("%s : %s" % (fic, entete))
    for ligne in dire_porteurs(nom, porteurs):
        print(ligne)
    return 3 if douteux else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Interface publique lue dans un objet compile .dhop "
                                             "(structures publiques et prototypes proto...endproto).")
    ap.add_argument("dhop", help="chemin de l'objet compile .dhop (lu en binaire, jamais modifie) ; "
                                 "ou le DOSSIER des objets, avec --function : nomme le ou les objets "
                                 "dont l'interface declare cette fonction")
    ap.add_argument("--function", help="n'afficher que le prototype de cette fonction, et les "
                                       "structures publiques que ses parametres utilisent")
    ap.add_argument("--compare", metavar="PROTO_LIVRE",
                    help="fichier de prototypes livre, ou source, a confronter a l'objet (qui fait "
                         "foi)")
    args = ap.parse_args(argv)
    if os.path.isdir(args.dhop):
        if not args.function or args.compare:
            print("Erreur : un dossier d'objets se lit avec --function <nom>, sans --compare.",
                  file=sys.stderr)
            return 2
        return main_dossier(args.dhop, args.function)
    try:
        with open(args.dhop, "rb") as f:
            data = f.read()
        livre = lire_proto_livre(args.compare) if args.compare else None
    except OSError as e:
        print("Erreur : %s" % e, file=sys.stderr)
        return 2
    lignes, abime = extraire(data)
    if not lignes:
        print(sans_interface(data, args.dhop))
        return 1
    bloc = lignes
    if args.function:
        lignes = filtrer(lignes, args.function)
        if not lignes and abime is not None:
            # l'interface lue peut n'etre que la fin de la vraie : « absente » n'est pas sur
            print("; ATTENTION : un debut d'interface plus haut dans l'objet (octet %d) bute sur un "
                  "enregistrement incoherent : ce qui suit peut n'en etre que la fin (objet abime ?)."
                  % abime)
            print("Fonction %s absente de l'interface lisible de %s -- verdict incomplet."
                  % (args.function, args.dhop))
            return 3
        if not lignes:
            print("Fonction %s absente des prototypes de %s." % (args.function, args.dhop))
            return 1
    print("; Signature exacte, lue dans l'objet compile %s, non deduite. Parametres seuls ; "
          "constantes deja remplacees par leur valeur." % args.dhop)
    if abime is not None:
        print("; ATTENTION : un debut d'interface plus haut dans l'objet (octet %d) bute sur un "
              "enregistrement incoherent : ce qui suit peut n'en etre que la fin (objet abime ?)."
              % abime)
    for ligne in lignes:
        print(ligne)
    if livre is not None:
        for ligne in comparer(bloc, livre, args.function):
            print(ligne)
    return 3 if abime is not None else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    sys.exit(main())
