"""Genere le rapport en LaTeX a partir du meme contenu que la version PDF directe.

Le contenu (textes, chiffres, tableaux, figures) vient de scripts/make_report.py:
ce script rejoue sa construction et convertit chaque element en LaTeX. Il n'y a
donc pas deux sources de verite, seulement deux moteurs de mise en page.

    python3 scripts/make_report_tex.py            # ecrit docs/rapport/rapport.tex
    cd docs/rapport && tectonic -X compile rapport.tex   # ou pdflatex deux fois

Les numeros de section sont ecrits a la main dans les titres, comme dans la
version PDF directe: les renvois du texte ("section 10.5") restent donc justes.
"""

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import make_report as mr  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
)

OUT_DIR = ROOT / "docs" / "rapport"
OUT = OUT_DIR / "rapport.tex"
FIG_DIR = ".."  # docs/rapport -> docs

SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


ACCENTS = {
    "abime": "abîmé",
    "acces": "accès",
    "accepte": "accepté",
    "acceptes": "acceptés",
    "accompagne": "accompagné",
    "agregateur": "agrégateur",
    "ajoute": "ajouté",
    "allume": "allumé",
    "amelioration": "amélioration",
    "annote": "annoté",
    "annotees": "annotées",
    "annoncee": "annoncée",
    "anterieur": "antérieur",
    "apres": "après",
    "apparaitre": "apparaître",
    "applique": "appliqué",
    "arret": "arrêt",
    "arreter": "arrêter",
    "arriere": "arrière",
    "attachees": "attachées",
    "automatises": "automatisés",
    "avance": "avancé",
    "bibliotheque": "bibliothèque",
    "bruite": "bruité",
    "calibrees": "calibrées",
    "capturees": "capturées",
    "chaine": "chaîne",
    "charge": "chargé",
    "chiffree": "chiffrée",
    "circularite": "circularité",
    "cle": "clé",
    "cles": "clés",
    "coeur": "cœur",
    "coherence": "cohérence",
    "coherente": "cohérente",
    "combinees": "combinées",
    "commites": "commités",
    "complete": "complète",
    "conformite": "conformité",
    "consequence": "conséquence",
    "consignee": "consignée",
    "consignees": "consignées",
    "consomme": "consommé",
    "constatees": "constatées",
    "conteste": "contesté",
    "controle": "contrôle",
    "controles": "contrôles",
    "cote": "côté",
    "cout": "coût",
    "coutent": "coûtent",
    "couterait": "coûterait",
    "couteuses": "coûteuses",
    "couteux": "coûteux",
    "decembre": "décembre",
    "decide": "décide",
    "decisif": "décisif",
    "decision": "décision",
    "decisions": "décisions",
    "declaration": "déclaration",
    "declare": "déclaré",
    "declaree": "déclarée",
    "declenchent": "déclenchent",
    "declencheur": "déclencheur",
    "decomposable": "décomposable",
    "decrit": "décrit",
    "deduit": "déduit",
    "defaut": "défaut",
    "defendable": "défendable",
    "degrade": "dégradé",
    "degradee": "dégradée",
    "degrades": "dégradés",
    "deja": "déjà",
    "delibere": "délibéré",
    "demandee": "demandée",
    "demonstration": "démonstration",
    "depart": "départ",
    "dependance": "dépendance",
    "depot": "dépôt",
    "derriere": "derrière",
    "desaccord": "désaccord",
    "detaille": "détaillé",
    "detectee": "détectée",
    "detecteur": "détecteur",
    "detection": "détection",
    "deterministe": "déterministe",
    "deuxieme": "deuxième",
    "developpement": "développement",
    "differente": "différente",
    "discute": "discuté",
    "distribue": "distribué",
    "donnee": "donnée",
    "donnees": "données",
    "difficulte": "difficulté",
    "difficultes": "difficultés",
    "evaluation": "évaluation",
    "evaluations": "évaluations",
    "evaluer": "évaluer",
    "evaluee": "évaluée",
    "evalues": "évalués",
    "pre": "pré",
    "resume": "résumé",
    "apportees": "apportées",
    "frontiere": "frontière",
    "payes": "payés",
    "ecart": "écart",
    "ecartee": "écartée",
    "ecarts": "écarts",
    "echantillon": "échantillon",
    "echantillonnage": "échantillonnage",
    "echec": "échec",
    "echoue": "échoue",
    "echouer": "échouer",
    "economique": "économique",
    "ecrire": "écrire",
    "ecrit": "écrit",
    "ecrites": "écrites",
    "ecrits": "écrits",
    "ecrivent": "écrivent",
    "effectue": "effectué",
    "egale": "égale",
    "elements": "éléments",
    "eleve": "élevé",
    "elevee": "élevée",
    "eleves": "élevés",
    "eligible": "éligible",
    "emission": "émission",
    "empeche": "empêche",
    "empechent": "empêchent",
    "emprunte": "emprunté",
    "enfonce": "enfoncé",
    "enregistre": "enregistré",
    "enregistree": "enregistrée",
    "entierement": "entièrement",
    "entraine": "entraîné",
    "entrainement": "entraînement",
    "entrainer": "entraîner",
    "entree": "entrée",
    "envisagee": "envisagée",
    "envoyees": "envoyées",
    "envoyes": "envoyés",
    "equipe": "équipe",
    "erronee": "erronée",
    "etape": "étape",
    "etapes": "étapes",
    "etat": "état",
    "etats": "états",
    "ete": "été",
    "eteint": "éteint",
    "etiquetees": "étiquetées",
    "etiquette": "étiquette",
    "etiquettes": "étiquettes",
    "etre": "être",
    "evite": "évite",
    "evidence": "évidence",
    "execute": "exécute",
    "executer": "exécuter",
    "execution": "exécution",
    "executions": "exécutions",
    "experience": "expérience",
    "experiences": "expériences",
    "experimental": "expérimental",
    "generalisation": "généralisation",
    "generateur": "générateur",
    "genere": "généré",
    "generes": "générés",
    "gerees": "gérées",
    "gonfle": "gonflé",
    "gravite": "gravité",
    "hypothese": "hypothèse",
    "hypothetique": "hypothétique",
    "ignoree": "ignorée",
    "importee": "importée",
    "inchange": "inchangé",
    "incoherence": "incohérence",
    "incoherent": "incohérent",
    "indeterminee": "indéterminée",
    "inferieur": "inférieur",
    "injectee": "injectée",
    "integrer": "intégrer",
    "intermediaire": "intermédiaire",
    "interroge": "interrogé",
    "inventee": "inventée",
    "isole": "isolé",
    "justifie": "justifié",
    "lateral": "latéral",
    "laterale": "latérale",
    "legerement": "légèrement",
    "legitime": "légitime",
    "leve": "levé",
    "libelles": "libellés",
    "livree": "livrée",
    "livrees": "livrées",
    "marque": "marqué",
    "marquee": "marquée",
    "materiel": "matériel",
    "materielle": "matérielle",
    "materiels": "matériels",
    "mecanique": "mécanique",
    "mediane": "médiane",
    "meme": "même",
    "memes": "mêmes",
    "mesuree": "mesurée",
    "metier": "métier",
    "metriques": "métriques",
    "modalite": "modalité",
    "modalites": "modalités",
    "modele": "modèle",
    "modeles": "modèles",
    "modifiees": "modifiées",
    "modifies": "modifiés",
    "naive": "naïve",
    "necessaire": "nécessaire",
    "negatif": "négatif",
    "negatifs": "négatifs",
    "negligeable": "négligeable",
    "nettete": "netteté",
    "normalises": "normalisés",
    "numerique": "numérique",
    "numeros": "numéros",
    "observee": "observée",
    "observees": "observées",
    "oeil": "œil",
    "paraphrasee": "paraphrasée",
    "paraphrasees": "paraphrasées",
    "perimetre": "périmètre",
    "periode": "période",
    "pesent": "pèsent",
    "piece": "pièce",
    "pieces": "pièces",
    "plafonnee": "plafonnée",
    "plutot": "plutôt",
    "ponderee": "pondérée",
    "ponderes": "pondérés",
    "portiere": "portière",
    "precis": "précis",
    "precision": "précision",
    "predictions": "prédictions",
    "prefere": "préfère",
    "presence": "présence",
    "presente": "présente",
    "presentent": "présentent",
    "presentes": "présentes",
    "presentons": "présentons",
    "prevoit": "prévoit",
    "prevu": "prévu",
    "prevue": "prévue",
    "probabilites": "probabilités",
    "problematiques": "problématiques",
    "probleme": "problème",
    "propriete": "propriété",
    "qualite": "qualité",
    "rattache": "rattaché",
    "reception": "réception",
    "recoit": "reçoit",
    "reel": "réel",
    "reelle": "réelle",
    "reellement": "réellement",
    "reelles": "réelles",
    "reels": "réels",
    "reference": "référence",
    "references": "références",
    "regardees": "regardées",
    "regle": "règle",
    "regler": "régler",
    "regles": "règles",
    "regression": "régression",
    "regulieres": "régulières",
    "rejetee": "rejetée",
    "rencontrees": "rencontrées",
    "reparation": "réparation",
    "repartition": "répartition",
    "repond": "répond",
    "reponse": "réponse",
    "reseau": "réseau",
    "resolution": "résolution",
    "resoumission": "résoumission",
    "resultat": "résultat",
    "resultats": "résultats",
    "retiree": "retirée",
    "retroviseur": "rétroviseur",
    "reunies": "réunies",
    "reveler": "révéler",
    "role": "rôle",
    "scenario": "scénario",
    "scenarios": "scénarios",
    "schema": "schéma",
    "sensibilite": "sensibilité",
    "separee": "séparée",
    "signalee": "signalée",
    "specialiste": "spécialiste",
    "specialistes": "spécialistes",
    "specification": "spécification",
    "specificite": "spécificité",
    "stabilite": "stabilité",
    "structurees": "structurées",
    "superieure": "supérieure",
    "supporte": "supporté",
    "suppose": "supposé",
    "synthetique": "synthétique",
    "synthetiques": "synthétiques",
    "systeme": "système",
    "tache": "tâche",
    "telecharge": "téléchargé",
    "telechargement": "téléchargement",
    "tete": "tête",
    "tracabilite": "traçabilité",
    "traite": "traité",
    "traitee": "traitée",
    "tranchee": "tranchée",
    "troisieme": "troisième",
    "trouves": "trouvés",
    "utilise": "utilisé",
    "utilisee": "utilisée",
    "utilises": "utilisés",
    "validees": "validées",
    "vehicule": "véhicule",
    "verifiable": "vérifiable",
    "verifiables": "vérifiables",
    "verification": "vérification",
    "verifie": "vérifie",
    "verifiee": "vérifiée",
    "verifiees": "vérifiées",
    "verifier": "vérifier",
    "video": "vidéo",
    "zero": "zéro",
    "zeros": "zéros",
}

PHRASES = [
    ("c'est-a-dire", "c'est-à-dire"),
    ("s'ecarte", "s'écarte"),
    ("est date du", "est daté du"),
    ("devis date du", "devis daté du"),
    ("de revue affiches", "de revue affichés"),
    ("ce qui est mesure", "ce qui est mesuré"),
    ("echec observe", "échec observé"),
    ("avons prefere", "avons préféré"),
    ("systeme prefere", "système préfère"),
    ("n'est calcule que", "n'est calculé que"),
    ("montant calcule", "montant calculé"),
    ("interroge et cite", "interrogé et cité"),
    ("et applique", "et appliqué"),
    ("verifie le 10", "vérifié le 10"),
    ("capot annonce enfonce", "capot annoncé enfoncé"),
    ("detecte a 0,81", "détecté à 0,81"),
    ("sous licence Apache", "sous licence Apache"),
]

THOUSANDS = {"120660": "120\x00660", "1850": "1\x00850", "9800": "9\x00800", "4600": "4\x00600", "1550": "1\x00550"}
THIN_SPACE = r"\,"

WHOLE_CHUNK = {"detecte": "détecté"}

PROTECTED = {
    "section 10.3": "\x00S103\x00",
    "accepte automatiquement 20": "\x00V1\x00",
    "n'en accepte aucun": "\x00V2\x00",
}


def _match_case(model: str, replacement: str) -> str:
    if model.isupper() and len(model) > 1:
        return replacement.upper()
    if model[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _fix_a(text: str) -> str:
    def repl(match):
        start, end = match.span()
        before = text[:start].rstrip().lower()
        after = text[end:].lstrip().lower()
        nxt = re.match(r"[a-zà-ÿ']+", after)
        nxt = nxt.group(0) if nxt else ""
        if nxt == "ete" or before.endswith("n'y") or before.endswith("'y"):
            return match.group(0)
        return "à"

    return re.sub(r"(?<![\w'-])a(?![\w-])", repl, text)


def french(text: str, decimals: bool = True) -> str:
    """Restaure les accents, les virgules decimales et les espaces des milliers."""
    if text.strip() in WHOLE_CHUNK:
        return _match_case(text.strip(), WHOLE_CHUNK[text.strip()])
    for token, marker in PROTECTED.items():
        text = text.replace(token, marker)
    for old, new in PHRASES:
        text = text.replace(old, new)
    text = re.sub(
        r"(?<![A-Za-zÀ-ÿ])[A-Za-z]+(?![A-Za-zÀ-ÿ])",
        lambda m: _match_case(m.group(0), ACCENTS[m.group(0).lower()])
        if m.group(0).lower() in ACCENTS
        else m.group(0),
        text,
    )
    text = _fix_a(text)
    if decimals:
        text = re.sub(r"(?<![\w.,])0\.(\d+)(?![\w.])", r"0,\1", text)
        for old, new in ((" 1.0,", " 1,0,"), ("1.00", "1,00"), ("1.45", "1,45"), ("1.06", "1,06"), ("30.81", "30,81")):
            text = text.replace(old, new)
    for old, new in THOUSANDS.items():
        text = re.sub(r"(?<![\d.,])" + old + r"(?![\d])", new, text)
    for token, marker in PROTECTED.items():
        text = text.replace(marker, token)
    return text


def esc(text: str, decimals: bool = True) -> str:
    escaped = "".join(SPECIALS.get(char, char) for char in french(text, decimals))
    return escaped.replace("\x00", THIN_SPACE)


TAG_RE = re.compile(r"(<b>|</b>|<i>|</i>|<br\s*/?>|<font[^>]*>|</font>|<sup>|</sup>|<sub>|</sub>)")


def inline(markup: str, decimals: bool = True) -> str:
    """Convertit le balisage reportlab en LaTeX, en echangeant les caracteres speciaux."""
    out = []
    for chunk in TAG_RE.split(str(markup)):
        if chunk == "<b>":
            out.append(r"\textbf{")
        elif chunk == "</b>":
            out.append("}")
        elif chunk == "<i>":
            out.append(r"\emph{")
        elif chunk == "</i>":
            out.append("}")
        elif chunk.startswith("<font"):
            out.append("")
        elif chunk == "</font>":
            out.append("")
        elif re.match(r"<br\s*/?>", chunk):
            out.append(r"\\ ")
        elif chunk in ("<sup>", "</sup>", "<sub>", "</sub>"):
            out.append("")
        else:
            out.append(esc(chunk, decimals))
    text = "".join(out)
    text = text.replace("&amp;", r"\&").replace("&lt;", "<").replace("&gt;", ">")
    return text.strip()


def cell_text(markup: str) -> str:
    """Comme inline(), avec des points de coupure dans les identifiants longs."""
    text = inline(markup)
    for token in ("\\_", "/", "."):
        text = text.replace(token, token + r"\allowbreak{}")
    return text


def table_tex(flow: Table) -> str:
    widths = list(flow._colWidths)
    total = sum(widths) or 1.0
    fracs = [0.90 * width / total for width in widths]
    spec = "".join(r">{\raggedright\arraybackslash}p{" + f"{frac:.3f}" + r"\linewidth}" for frac in fracs)
    rows = flow._cellvalues
    body = []
    for index, row in enumerate(rows):
        cells = []
        for cell in row:
            raw = str(getattr(cell, "text", cell)).strip()
            if raw in EMAIL_MAP:
                cells.append(EMAIL_MAP[raw])
                continue
            text = cell_text(raw)
            style = getattr(getattr(cell, "style", None), "name", "")
            if style == "cellb" or (index == 0 and getattr(row[0], "style", None) is not None and row[0].style.name == "cellb"):
                text = r"\textbf{" + text + "}" if text else text
            cells.append(text)
        body.append(" & ".join(cells) + r" \\")
        if index == 0:
            body.append(r"\midrule")
    size = r"\footnotesize" if len(widths) >= 4 else r"\small"
    lines = [
        r"\begin{table}[H]",
        r"\centering",
        size,
        r"\begin{tabular}{" + spec + "}",
        r"\toprule",
    ]
    lines += body
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(lines)


def figure_tex(image: Image, caption: str) -> str:
    name = Path(image.filename).name
    width = 0.9 if image.drawWidth > 400 else 0.75
    return "\n".join(
        [
            r"\begin{figure}[htbp]",
            r"\centering",
            rf"\includegraphics[width={width}\textwidth]{{{FIG_DIR}/figures/{name}}}",
            rf"\caption{{{inline(caption)}}}",
            r"\end{figure}",
            "",
        ]
    )


def listing_tex(flow: Preformatted) -> str:
    text = "\n".join(flow.lines) if getattr(flow, "lines", None) else str(flow.text)
    text = text.replace("\t", "    ")
    return "\n".join([r"\begin{lstlisting}", text.rstrip(), r"\end{lstlisting}", ""])


def section_tex(text: str, level: int) -> str:
    title = inline(text, decimals=False)
    cmd = "section" if level == 1 else "subsection"
    return "\n".join(
        [
            rf"\{cmd}*{{{title}}}",
            rf"\addcontentsline{{toc}}{{{cmd}}}{{{title}}}",
            "",
        ]
    )


def flatten(flow, out: list) -> None:
    """Deplie un KeepTogether: les images deviennent des figures avec leur legende."""
    content = list(getattr(flow, "_content", []))
    index = 0
    while index < len(content):
        item = content[index]
        if isinstance(item, Image):
            caption = ""
            if index + 1 < len(content) and isinstance(content[index + 1], Paragraph):
                caption = content[index + 1].text
                index += 1
            out.append(figure_tex(item, caption))
        elif isinstance(item, Spacer):
            pass
        else:
            out.append(convert(item))
        index += 1


def convert(flow) -> str:
    if isinstance(flow, Paragraph):
        style = getattr(getattr(flow, "style", None), "name", "body")
        text = inline(flow.text)
        if style == "h1":
            return section_tex(flow.text, 1)
        if style == "h2":
            return section_tex(flow.text, 2)
        if style == "small":
            return "{\\small " + text + "}\n"
        if style == "bullet":
            return "\\item " + text + "\n"
        return text + "\n"
    if isinstance(flow, Preformatted):
        return listing_tex(flow)
    if isinstance(flow, Table):
        return table_tex(flow)
    if isinstance(flow, KeepTogether):
        parts: list[str] = []
        flatten(flow, parts)
        return "".join(parts)
    return ""


PREAMBLE = r"""% Rapport VeriClaim, equipe Super-i (HackShield Graduate Hackathon 2026).
% Compilation: cd docs/rapport && tectonic -X compile rapport.tex
% Les adresses des membres vivent dans equipe.tex, non versionne.
\documentclass[11pt,a4paper]{article}
\usepackage{fontspec}
\setmainfont{TeX Gyre Pagella}
\setsansfont{TeX Gyre Heros}
\setmonofont{Latin Modern Mono}[Scale=0.9]
\usepackage[french]{babel}
\usepackage{geometry}
\geometry{margin=2.4cm, top=2.6cm, bottom=2.4cm}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{float}
\usepackage{needspace}
\usepackage{array}
\usepackage{listings}
\usepackage{xcolor}
\usepackage{fancyhdr}
\usepackage{caption}
\usepackage{microtype}
\usepackage[hidelinks]{hyperref}

\captionsetup{font=small, labelfont=bf, skip=4pt}
\DeclareCaptionLabelFormat{frfigure}{Figure~#2}
\DeclareCaptionLabelFormat{frtable}{Tableau~#2}
\captionsetup[figure]{labelformat=frfigure, labelsep=colon}
\captionsetup[table]{labelformat=frtable, labelsep=colon}
\lstset{
  basicstyle=\ttfamily\footnotesize,
  breaklines=true,
  columns=fullflexible,
  keepspaces=true,
  showstringspaces=false,
  frame=single,
  rulecolor=\color{black!25},
  backgroundcolor=\color{black!3},
  xleftmargin=6pt,
  xrightmargin=6pt,
  aboveskip=8pt,
  belowskip=8pt,
}
\renewcommand{\arraystretch}{1.12}
\setlength{\tabcolsep}{4pt}
\setlength{\emergencystretch}{3em}
\usepackage{ragged2e}
\setlength{\parskip}{0.35em}
\setlength{\parindent}{0pt}

\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\small VeriClaim, équipe Super-i}
\fancyhead[R]{\small\thepage}
\fancyfoot[C]{\small HackShield Graduate Hackathon 2026, track Data \& IA}
\renewcommand{\headrulewidth}{0.4pt}

\hypersetup{
  pdftitle={VeriClaim, prototype de tri et d'arbitrage de sinistres automobiles},
  pdfauthor={Équipe Super-i},
}

% Les adresses des membres ne figurent pas dans ce fichier: elles vivent dans
% equipe.tex, non versionne, ecrit par scripts/make_report_tex.py a partir de
% vericlaim-team.json. Sans ce fichier, le tableau affiche un texte de renvoi.
\providecommand{\emailI}{à compléter}
\providecommand{\emailII}{à compléter}
\newcommand{\email}[1]{\csname email#1\endcsname}
\IfFileExists{equipe.tex}{\input{equipe.tex}}{}

\begin{document}
"""


ROMANS = {0: 'I', 1: 'II', 2: 'III'}
EMAIL_MAP: dict[str, str] = {}


def title_page(team: list[dict], date_line: str) -> str:
    rows = [
        r"\textbf{Équipe} & Super-i \\",
        r"\textbf{Hackathon} & HackShield Graduate Hackathon 2026, track Data \& IA \\",
        r"\textbf{Périmètre} & Sinistres automobiles, chaîne multimodale, arbitre aveugle \\",
        r"\textbf{Dépôt} & branche BRANCH\_Super-i, fork du dépôt de départ \\",
        rf"\textbf{{Date}} & {date_line} \\",
    ]
    members = " \\\\\n".join(
        f"{esc(member['name'])} & \\texttt{{\\email{ROMANS[index]}}} & {esc(member['role'])}"
        for index, member in enumerate(team)
    )
    return "\n".join(
        [
            r"\begin{titlepage}",
            r"\hypersetup{pageanchor=false}",
            r"\centering",
            r"\vspace*{2.2cm}",
            r"{\Huge\bfseries VeriClaim\par}",
            r"\vspace{0.4cm}",
            r"{\Large Prototype de tri et d'arbitrage de sinistres automobiles\par}",
            r"\vspace{1.6cm}",
            r"\begin{tabular}{@{}>{\raggedright\arraybackslash}p{2.6cm}>{\raggedright\arraybackslash}p{12.4cm}@{}}",
            r"\toprule",
            *rows,
            r"\bottomrule",
            r"\end{tabular}",
            r"\vspace{1.4cm}",
            "",
            r"\begin{tabular}{@{}>{\raggedright\arraybackslash}p{2.6cm}>{\raggedright\arraybackslash}p{4.9cm}>{\raggedright\arraybackslash}p{7.5cm}@{}}",
            r"\toprule",
            r"\textbf{Nom} & \textbf{Email} & \textbf{Rôle} \\",
            r"\midrule",
            members + r" \\",
            r"\bottomrule",
            r"\end{tabular}",
            r"\vspace{0.4cm}",
            "",
            r"{\small Nom d'équipe utilisé pour l'inscription : Super-i.\par}",
            r"\vfill",
            r"{\small Ce rapport décrit le prototype, les choix techniques, le protocole "
            r"d'évaluation et les résultats mesurés. Les chiffres sont produits par "
            r"scripts/evaluate.py et repris automatiquement dans ce document à partir de "
            r"results/metrics.json.\par}",
            r"\vspace{1cm}",
            r"\end{titlepage}",
            r"\hypersetup{pageanchor=true}",
            "",
            r"\tableofcontents",
            r"\clearpage",
            "",
        ]
    )


def load_team() -> list[dict]:
    import json

    team_file = Path(os.environ.get("VERICLAIM_TEAM_FILE", ROOT / "vericlaim-team.json"))
    return json.loads(team_file.read_text(encoding="utf-8")) if team_file.exists() else []



def keep_tables_with_heading(tex: str) -> str:
    """Fait commencer le sous-titre sur la page ou son tableau tient.

    Un tableau place en [H] juste apres son sous-titre peut se retrouver seul en
    haut de la page suivante, sous-titre reste en bas de la precedente. On demande
    donc, avant le sous-titre, la place necessaire au tableau: s'il ne reste pas
    assez de lignes, la page tourne avant le sous-titre et le bloc reste entier.
    """
    parts = re.split(r"(?=\\subsection\*\{)", tex)
    out = []
    for part in parts:
        if not part.startswith("\\subsection*{") or "\\begin{table}[H]" not in part:
            out.append(part)
            continue
        rows = part.count("\\\\")
        if rows > 40:
            out.append(part)
            continue
        out.append("\\needspace{" + str(rows + 10) + "\\baselineskip}\n" + part)
    return "".join(out)


def build_tex() -> str:
    metrics = mr.load_metrics()
    story = mr.build(metrics)
    team = load_team()

    EMAIL_MAP.clear()
    for index, member in enumerate(team):
        if member.get("email") and "@" in member["email"]:
            EMAIL_MAP[member["email"]] = "\\email{" + ROMANS[index] + "}"

    chunks = [PREAMBLE, title_page(team, "10 décembre 2026")]
    in_list = False
    skip_title = True

    for flow in story:
        if skip_title:
            if isinstance(flow, PageBreak):
                skip_title = False
            continue
        if isinstance(flow, Paragraph) and getattr(getattr(flow, "style", None), "name", "") == "bullet":
            if not in_list:
                chunks.append(r"\begin{itemize}")
                in_list = True
            chunks.append(convert(flow))
            continue
        if in_list:
            chunks.append(r"\end{itemize}")
            in_list = False
        if isinstance(flow, PageBreak):
            chunks.append(r"\clearpage")
        elif isinstance(flow, Spacer):
            continue
        else:
            chunks.append(convert(flow))
    if in_list:
        chunks.append(r"\end{itemize}")

    chunks.append("\n\\end{document}\n")
    tex = "\n".join(part for part in chunks if part is not None)
    tex = keep_tables_with_heading(tex)

    # Les adresses ne doivent pas entrer dans le source versionne: on les
    # remplace partout (page de titre et tableau de la section 2) par les
    # macros definies dans equipe.tex.
    for index, member in enumerate(team):
        if member.get("email") and "@" in member["email"]:
            tex = tex.replace(member["email"], "\\email{" + ROMANS[index] + "}")
    return tex


def write_team_file(team: list[dict]) -> None:
    """Ecrit equipe.tex (non versionne) avec les adresses reelles."""
    lines = ["% Fichier local, non versionne: adresses des membres pour la compilation."]
    for index, member in enumerate(team):
        email = member["email"]
        for token in ("@", ".", "_"):
            email = email.replace(token, token + r"\allowbreak{}")
        lines.append(rf"\renewcommand{{\email{ROMANS[index]}}}{{\texttt{{{email}}}}}")
    (OUT_DIR / "equipe.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"ecrit: {OUT_DIR / 'equipe.tex'} (non versionne)")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    team = load_team()
    if team and os.environ.get("VERICLAIM_TEAM_FILE"):
        write_team_file(team)
    tex = build_tex()
    OUT.write_text(tex, encoding="utf-8")
    print(f"ecrit: {OUT} ({len(tex)} octets)")
    print("compiler: cd docs/rapport && tectonic -X compile rapport.tex")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
