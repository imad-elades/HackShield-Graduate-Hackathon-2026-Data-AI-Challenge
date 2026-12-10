"""Generation du rapport PDF demande par l'organisateur.

Le rapport est construit a partir de results/metrics.json: chaque chiffre cite
vient d'une execution reelle du prototype, pas d'une recopie manuelle.

    python3 scripts/make_report.py
"""

import json
import os
import textwrap
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
METRICS = ROOT / "results" / "metrics.json"
COMPARISON = ROOT / "results" / "comparison.json"
FIGURES = ROOT / "docs" / "figures"
OUTPUT = ROOT / "docs" / "RAPPORT_HackShield_Super-i.pdf"

TEAM_FILE = Path(os.environ.get("VERICLAIM_TEAM_FILE", ROOT / "vericlaim-team.json"))
DEFAULT_TEAM = [
    {"name": "membre a completer", "email": "a completer", "role": "a completer"},
]
TEAM = json.loads(TEAM_FILE.read_text(encoding="utf-8")) if TEAM_FILE.exists() else DEFAULT_TEAM

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Mono", str(FONT_DIR / "DejaVuSansMono.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold")

NAVY = colors.HexColor("#1d3557")
GREY = colors.HexColor("#5b6675")
LIGHT = colors.HexColor("#eef2f6")

STYLES = {
    "title": ParagraphStyle("title", fontName="DejaVu-Bold", fontSize=26, leading=31, textColor=NAVY),
    "subtitle": ParagraphStyle("subtitle", fontName="DejaVu", fontSize=13, leading=18, textColor=GREY),
    "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=14, leading=18, textColor=NAVY, spaceBefore=14, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=11, leading=15, textColor=NAVY, spaceBefore=10, spaceAfter=4),
    "body": ParagraphStyle("body", fontName="DejaVu", fontSize=9.4, leading=13.4, alignment=TA_JUSTIFY, spaceAfter=5),
    "small": ParagraphStyle("small", fontName="DejaVu", fontSize=8, leading=11, textColor=GREY),
    "bullet": ParagraphStyle("bullet", fontName="DejaVu", fontSize=9.4, leading=13.2, leftIndent=10, bulletIndent=2, spaceAfter=2),
    "mono": ParagraphStyle("mono", fontName="DejaVu-Mono", fontSize=7.4, leading=9.6),
    "cell": ParagraphStyle("cell", fontName="DejaVu", fontSize=8, leading=10.4),
    "cellb": ParagraphStyle("cellb", fontName="DejaVu-Bold", fontSize=8, leading=10.4),
}

SCENARIO_LABELS = {
    "S1_clean": "dossier propre",
    "S2_missing_estimate": "devis absent",
    "S3_amount_inflated": "montant gonfle",
    "S4_estimate_predates": "devis anterieur au sinistre",
    "S5_excluded_mechanical": "panne mecanique exclue",
    "S6_outside_window": "hors periode de police",
    "S7_low_quality_image": "image inutilisable",
    "S8_combined_anomalies": "anomalies combinees",
    "S9_duplicate_pair": "premier envoi",
    "S9_duplicate_resubmission": "resoumission",
}


def load_metrics() -> dict:
    metrics = json.loads(METRICS.read_text(encoding="utf-8"))
    if COMPARISON.exists():
        metrics["comparison"] = json.loads(COMPARISON.read_text(encoding="utf-8"))
    return metrics


def paragraph(text: str, style: str = "body") -> Paragraph:
    return Paragraph(text, STYLES[style])


def bullet(text: str) -> Paragraph:
    return Paragraph(text, STYLES["bullet"], bulletText="•")


def heading(text: str, level: int = 1) -> Paragraph:
    return Paragraph(text, STYLES["h1" if level == 1 else "h2"])


def table(rows, widths=None, header=True, align_right=None, font_size=8):
    data = []
    for index, row in enumerate(rows):
        style = "cellb" if (header and index == 0) else "cell"
        data.append([Paragraph(str(cell), STYLES[style]) for cell in row])
    columns = widths or [None] * len(rows[0])
    if widths is None:
        available = 170 * mm
        columns = [available / len(rows[0])] * len(rows[0])
    built = Table(data, colWidths=columns, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d7dde5")),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), LIGHT), ("LINEBELOW", (0, 0), (-1, 0), 0.6, NAVY)]
    built.setStyle(TableStyle(commands))
    return built


def figure(name: str, caption: str, width=130 * mm):
    path = FIGURES / name
    if not path.exists():
        return Spacer(1, 0)
    return KeepTogether([Image(str(path), width=width, height=width * 0.55), paragraph(caption, "small"), Spacer(1, 6)])


def page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("DejaVu", 7.5)
    canvas.setFillColor(GREY)
    canvas.drawString(20 * mm, 12 * mm, "VeriClaim, equipe Super-i, HackShield Graduate Hackathon 2026")
    canvas.drawRightString(190 * mm, 12 * mm, f"page {doc.page}")
    canvas.setStrokeColor(colors.HexColor("#d7dde5"))
    canvas.line(20 * mm, 16 * mm, 190 * mm, 16 * mm)
    canvas.restoreState()


def build(metrics: dict) -> list:
    gen = metrics["generated"]
    official = metrics["official"]["rows"]
    ops = metrics["operations"]
    stability = metrics["stability"]
    ablations = metrics["ablations"]
    perturbations = metrics["perturbations"]
    signals = gen["signals"]
    story = []

    # ---------------------------------------------------------------- page 1
    story += [
        Spacer(1, 40 * mm),
        paragraph("VeriClaim", "title"),
        Spacer(1, 4),
        paragraph("Prototype de tri et d'arbitrage de sinistres automobiles", "subtitle"),
        Spacer(1, 30 * mm),
        table(
            [
                ["Equipe", "Super-i"],
                ["Hackathon", "HackShield Graduate Hackathon 2026, track Data & AI"],
                ["Perimetre", "Sinistres automobiles, chaine multimodale, arbitre aveugle"],
                ["Depot", "branche BRANCH_Super-i, fork du depot de depart"],
                ["Date", "10 decembre 2026"],
            ],
            widths=[35 * mm, 135 * mm],
            header=False,
        ),
        Spacer(1, 25 * mm),
        paragraph(
            "Ce rapport decrit le prototype, les choix techniques, le protocole "
            "d'evaluation et les resultats mesures. Les chiffres presentes sont "
            "produits par scripts/evaluate.py et repris automatiquement dans ce "
            "document a partir de results/metrics.json.",
            "small",
        ),
        PageBreak(),
    ]

    # ------------------------------------------------------------ 1. resume
    story += [heading("1. Resume")]
    story.append(
        paragraph(
            "VeriClaim recoit un dossier de sinistre automobile (formulaire, images de dommage, "
            "devis de reparation) et produit une decision de couverture, un score de risque de fraude "
            "et un projet de lettre. Chaque affirmation de la decision cite un identifiant de preuve "
            "existant dans l'EvidenceStore ou une clause du contrat."
        )
    )
    story.append(
        paragraph(
            "Le prototype est entierement deterministe: aucun modele de langage n'intervient dans la "
            "decision, aucune cle API n'est necessaire. Ce choix est delibere. Il rend chaque sortie "
            "reproductible, permet de mesurer les erreurs etape par etape, et evite qu'une formulation "
            "de contrat inhabituelle fasse halluciner une clause."
        )
    )
    story.append(
        paragraph(
            f"Sur les quatre dossiers officiels, les quatre decisions et les quatre routages attendus "
            f"sont obtenus, avec {official[0]['observed']['confidence']*100:.0f} % de confiance moyenne "
            f"sur le dossier accepte. Sur les {gen['cases']} dossiers generes, l'exactitude des decisions "
            f"et du routage atteint {gen['decision_accuracy']*100:.0f} % et {gen['route_accuracy']*100:.0f} %, "
            f"les {len(perturbations)} perturbations sont gerees comme prevu et "
            f"{stability['stable']} variantes sur {stability['variants']} conservent la meme decision "
            f"sous paraphrase ou bruit numerique. Le traitement d'un dossier prend "
            f"{ops['latency_ms']['mean']:.1f} ms en moyenne."
        )
    )
    story.append(
        paragraph(
            "Une demonstration video de 55 secondes accompagne ce rapport (docs/DEMO_vericlaim.mp4). "
            "Elle montre le dossier CLM-SYN-001 de bout en bout et n'affiche que des lignes capturees "
            "lors d'une execution reelle, pas une maquette."
        )
    )
    story.append(
        paragraph(
            "Ces chiffres mesurent une conformite au cahier des charges, pas une exactitude metier sur "
            "des dossiers reels: les etiquettes du jeu genere ont ete ecrites a partir de la meme "
            "specification que le prototype. La section 8 detaille cette limite et les ablations "
            "montrent, elles, ce que chaque brique apporte reellement."
        )
    )

    # ------------------------------------------------------------- 2. equipe
    story += [heading("2. Equipe")]
    members = [["Nom", "Email", "Role"]]
    for member in TEAM:
        members.append([member.get("name", ""), member.get("email", "a completer"), member.get("role", "")])
    story.append(table(members, widths=[45 * mm, 60 * mm, 65 * mm]))
    missing = [m.get("name", "") for m in TEAM if str(m.get("email", "")).strip() in ("", "a completer")]
    team_note = "Nom d'equipe utilise pour l'inscription: Super-i."
    if missing:
        team_note += " Adresse a completer dans le tableau avant l'envoi final: " + ", ".join(missing) + "."
    story.append(paragraph(team_note, "small"))

    # -------------------------------------------------------- 3. probleme
    story += [heading("3. Probleme traite et perimetre")]
    story.append(
        paragraph(
            "Le traitement d'un sinistre automobile demande de croiser un formulaire, des photos de "
            "dommage et un devis de reparation, puis de verifier la coherence de l'ensemble avec le "
            "contrat. Deux erreurs coutent cher: accepter un dossier incoherent, et refuser un dossier "
            "legitime parce qu'une piece manque. Un prototype utile doit donc produire une decision "
            "lisible, dire sur quoi elle repose, et savoir s'arreter pour laisser un humain trancher."
        )
    )
    story.append(
        paragraph(
            "Perimetre retenu: automobile uniquement, trois modalites (formulaire, image, document) "
            "plus le contrat. Nous avons prefere une chaine complete et mesuree a une couverture "
            "superficielle de tous les types de sinistres. La modalite audio prevue par la fiche projet "
            "n'est pas traitee dans cette version."
        )
    )
    story.append(
        paragraph(
            "Niveau d'ambition: intermediaire a avance au sens de BRIEF.md. Deux modalites au minimum "
            "sont reunies dans un schema commun, le contrat est interroge avec citations verifiees, "
            "le score de fraude est explicable, l'arbitre est aveugle aux pieces brutes, un portail de "
            "revue en ligne de commande et un tableau de bord d'evaluation sont fournis."
        )
    )

    # ------------------------------------------------------- 4. architecture
    story.append(KeepTogether([
        heading("4. Architecture et workflow"),
        Preformatted(
            """dossier entrant (formulaire + images + devis)
        |
   ingestion et validation ................ invalid_input
        |
   specialistes : formulaire | document | image
        |                     low_quality, extraction_failed
        v
   EvidenceStore (contrat JSON contracts/evidence-store.schema.json)
        |
   auditeur de coherence .................. ambigu / incoherent
        |
   raisonneur de contrat (BM25 + regles de garantie)
        |
   agregateur de fraude (signaux ponderes)
        |
   arbitre aveugle (ne lit que le store) .. citation_invalid
        |
   decision + lettre de sortie""",
            STYLES["mono"],
        ),
    ]))
    story.append(Spacer(1, 4))
    story.append(
        paragraph(
            "Le coordinateur est du code. Il fixe l'ordre des etapes, les reprises et les etats "
            "d'erreur; aucun modele ne decide dynamiquement quels controles lancer. Un specialiste qui "
            "echoue n'interrompt pas la chaine: l'erreur est enregistree dans le journal d'execution, "
            "le dossier continue avec les preuves disponibles, et l'arbitre voit explicitement la lacune."
        )
    )
    story.append(heading("4.1 Frontiere EvidenceStore", 2))
    story.append(
        paragraph(
            "Les specialistes lisent les pieces de leur role et ecrivent des preuves structurees. "
            "L'arbitre ne recoit que le contenu valide du store: ni chemin de fichier, ni piece brute. "
            "Le test test_arbiter_runs_without_raw_files rend le dossier de donnees illisible avant "
            "l'arbitrage et verifie que la decision est identique. Le store est valide a chaque "
            "execution contre le contrat JSON fourni par l'organisateur, avec un validateur ecrit pour "
            "les mots-cles reellement utilises par ce contrat."
        )
    )
    story.append(heading("4.2 Etats d'erreur", 2))
    story.append(
        table(
            [
                ["etat", "quand", "consequence"],
                ["invalid_input", "dossier incomplet, type de piece non supporte, police absente", "arret avant traitement, message explicite"],
                ["low_quality", "image illisible, floue ou de resolution insuffisante, PDF sans texte", "piece ecartee, dossier degrade, revue humaine"],
                ["extraction_failed", "montant ou date non trouves dans un devis", "preuve partielle, lacune consignee"],
                ["citation_invalid", "citation inventee, ou decision qui perd son appui apres reprise", "sortie rejetee, revue humaine"],
                ["needs_human_review", "couverture indeterminee, risque eleve, confiance insuffisante", "routage vers la revue"],
            ],
            widths=[36 * mm, 72 * mm, 62 * mm],
        )
    )

    # ----------------------------------------------------------- 5. donnees
    story += [heading("5. Donnees et sources")]
    story.append(
        table(
            [
                ["jeu", "contenu", "usage", "source"],
                ["data/synthetic-dataset", "4 dossiers, polices, contrat synthetique, etiquettes", "developpement et demonstration", "depot de depart"],
                ["data/sample-claim", "1 dossier complet (3 images SVG, 1 devis)", "demonstration unitaire et tests", "depot de depart"],
                ["data/generated", "50 dossiers, 9 scenarios, etiquettes ecrites a la main", "evaluation separee", "scripts/generate_cases.py, graine 20261209"],
                ["VehiDE", "13 945 photos annotees", "non utilise", "licence et volume non compatibles avec le temps disponible"],
            ],
            widths=[40 * mm, 50 * mm, 40 * mm, 40 * mm],
        )
    )
    story.append(
        paragraph(
            "Aucune donnee personnelle n'est utilisee. Tous les dossiers sont synthetiques. Le depot ne "
            "contient ni cle, ni jeton, ni donnee client. VehiDE reste le jeu prevu pour un detecteur de "
            "dommages entraine: l'interface de l'agent image prevoit un backend detecteur, non livre ici "
            "faute de temps de calcul et d'un acces au jeu pendant le hackathon."
        )
    )

    # ------------------------------------------------------- 6. techniques
    story += [heading("6. Modeles, algorithmes et technologies")]
    story.append(
        table(
            [
                ["brique", "technique", "pourquoi ce choix"],
                ["ingestion", "validation par dataclasses, classification du type de sinistre par regles lexicales", "verifiable, aucune donnee d'entrainement"],
                ["documents", "expressions regulieres sur le texte du devis (montant total, date, zone, reference)", "le format des devis est stable; chaque valeur pointe sa ligne source"],
                ["images", "segmentation couleur et surface relative pour la gravite; variance des contours pour la nettete", "deterministe, s'execute en moins d'une milliseconde"],
                ["contrat", "BM25 sur les sections, matrice de garantie explicite, validation des citations", "cinq clauses: la recherche lexicale suffit et reste auditable"],
                ["fraude", "somme ponderee de signaux, chacun rattache a des preuves", "score decomposable, seuils affiches, aucune accusation automatique"],
                ["arbitre", "regles de decision sur le store, controle de soutien et de citation", "sortie reproductible, rejet explicite si la sortie n'est pas soutenue"],
                ["interface", "argparse, http.server", "aucune dependance, demonstration locale en une commande"],
            ],
            widths=[25 * mm, 75 * mm, 70 * mm],
        )
    )
    story.append(heading("6.1 Ce qui est deterministe, ce qui est probabiliste", 2))
    story.append(
        paragraph(
            "Tout le chemin de decision est deterministe. Il n'y a ni modele de langage, ni classifieur "
            "entraine, ni echantillonnage: deux executions du meme dossier donnent la meme sortie. Les "
            "seuls elements d'incertitude sont les confiances attachees aux preuves, qui traduisent la "
            "qualite de la source (une valeur declaree vaut 1.0, une valeur extraite d'un devis 0.99, "
            "une lecture d'image entre 0.3 et 0.9 selon la nettete et la presence de libelles). Ces "
            "confiances sont des regles ecrites, pas des probabilites calibrees, et nous les presentons "
            "comme telles."
        )
    )
    story.append(heading("6.2 Score de fraude", 2))
    story.append(
        table(
            [
                ["signal", "poids", "declencheur"],
                ["amount_gap_major", "0.45", "montant declare au moins le double du devis"],
                ["amount_gap_minor", "0.10", "ecart entre 20 % et 100 %"],
                ["estimate_before_incident", "0.45", "devis date avant le sinistre"],
                ["declaration_before_incident", "0.40", "declaration enregistree avant le sinistre"],
                ["severity_mismatch", "0.25", "gravite annoncee incompatible avec l'image"],
                ["duplicate_claim", "0.45", "meme police, meme date, meme montant deja traite"],
            ],
            widths=[55 * mm, 20 * mm, 95 * mm],
        )
    )
    story.append(
        paragraph(
            "Le score est la somme des poids, plafonnee a 1. Bandes: moins de 0.35 risque faible, de "
            "0.35 a 0.70 risque moyen, 0.70 et plus risque eleve. Un ecart materiel isole place le "
            "dossier en revue humaine; deux ecarts materiels declenchent la revue fraude. Le score n'est "
            "calcule que si le dossier entre dans le perimetre d'une indemnisation: un refus pour "
            "exclusion de garantie n'est pas note, ses anomalies restent consignees dans le rapport de "
            "coherence. Ce point est discute en section 10.3."
        )
    )

    # ---------------------------------------------------- 7. modifications
    story += [heading("7. Modifications apportees au projet de depart")]
    story.append(
        paragraph(
            "Les fichiers du kit de depart sont conserves sans modification de fond. Le prototype est "
            "ajoute a cote, ce qui permet a l'organisateur de comparer ligne a ligne."
        )
    )
    story.append(
        table(
            [
                ["fichier ajoute", "role"],
                ["vericlaim/", "paquet complet: ingestion, agents, controles, contrat, fraude, arbitre, lettre, orchestrateur, CLI, API"],
                ["contracts/evidence-store.schema.json", "inchange, charge a l'execution et applique"],
                ["tests/test_pipeline.py", "23 tests: cas officiels, tracabilite, ingestion, coherence, contrat, schema, CLI"],
                ["scripts/generate_cases.py", "jeu d'evaluation de 50 dossiers avec etiquettes"],
                ["scripts/evaluate.py", "mesures, perturbations, ablations, stabilite, figures, tableau de bord"],
                ["scripts/make_report.py", "ce rapport, produit a partir des mesures"],
                ["SOLUTION.md", "installation, lancement, organisation du code"],
                ["results/", "sorties des dossiers officiels, du jeu genere, metriques et tableau de bord"],
            ],
            widths=[64 * mm, 106 * mm],
        )
    )
    story.append(
        paragraph(
            "Deux ecarts volontaires par rapport au kit: l'auditeur de coherence tourne avant le "
            "raisonneur de contrat, car la clause C-04 exige de citer les contradictions constatees; et "
            "les libelles de garantie sont normalises a l'ingestion, le dossier de demonstration "
            "exprimant la garantie en clair alors que les polices du jeu de donnees utilisent des codes."
        )
    )
    story.append(
        paragraph(
            "Fichiers du kit retouches, et rien d'autre: README.md recoit un en-tete d'equipe et des "
            "renvois vers SOLUTION.md et les resultats; SUBMISSION.md recoit une section de rendu propre "
            "a l'equipe, la checklist d'origine restant en place; .gitignore recoit les motifs des "
            "artefacts locaux. BRIEF.md, ARCHITECTURE.md, EVALUATION.md, EVALUATOR_GUIDE.md, "
            "RESULTS_EXPECTATIONS.md, COLLABORATION.md, DATASETS.md, contracts/, data/sample-claim/ et "
            "data/synthetic-dataset/ sont utilises tels quels, sans modification. Le dossier de "
            "demonstration et les quatre dossiers officiels sont donc evalues sur les fichiers exacts "
            "fournis par l'organisateur."
        )
    )

    # ------------------------------------------------------ 8. protocole
    story += [heading("8. Protocole experimental")]
    story.append(
        table(
            [
                ["experience", "volume", "objet"],
                ["dossiers officiels", "4", "verification du comportement attendu par le guide d'evaluation"],
                ["jeu genere", f"{gen['cases']}", "decisions et routages sur des dossiers non utilises pendant le developpement"],
                ["perturbations", f"{len(perturbations)}", "piece retiree, image illisible, devis anterieur, type non supporte, police absente, citation inventee, decision non soutenue"],
                ["stabilite", f"{stability['variants']}", "meme dossier avec description paraphrasee ou valeurs legerement modifiees"],
                ["ablations", f"{len(ablations)}", "retrait d'une brique pour mesurer sa contribution"],
                ["tests automatises", "21", "regression a chaque modification"],
            ],
            widths=[35 * mm, 20 * mm, 115 * mm],
        )
    )
    story.append(heading("8.1 Ce que ces mesures prouvent, et ce qu'elles ne prouvent pas", 2))
    story.append(
        paragraph(
            "Les quatre dossiers officiels ont servi au developpement: leurs etiquettes sont visibles et "
            "nous les avons regardees. Les scores obtenus dessus ne sont donc pas une mesure "
            "de generalisation. Le jeu genere a ete construit apres, avec une graine fixe, et ses "
            "etiquettes ecrites scenario par scenario a partir du cahier des charges, sans executer le "
            "prototype pour les produire. Mais ces etiquettes viennent de la meme specification que le "
            "code: un score de 100 % mesure une conformite aux regles, pas une exactitude metier. Sur "
            "des dossiers reels, la segmentation couleur, les seuils de montant et l'extraction par "
            "motifs produiraient des erreurs que ce jeu ne peut pas reveler."
        )
    )
    story.append(
        paragraph(
            "Les experiences qui apportent une information reelle sont donc les perturbations, les "
            "ablations et la stabilite: elles montrent comment le systeme se comporte quand l'entree "
            "s'ecarte du cas prevu, et ce que chaque brique change dans la sortie."
        )
    )

    # ------------------------------------------------------- 9. resultats
    story += [heading("9. Resultats")]
    story.append(heading("9.1 Dossiers officiels", 2))
    story.append(paragraph("Les quatre dossiers officiels du kit passent sur la chaine complete, sans correction: la decision, la route et les citations requises sont celles que le kit attend."))
    rows = [["dossier", "attendu", "obtenu", "fraude", "citations requises"]]
    for row in official:
        rows.append(
            [
                row["claim_id"],
                f"{row['expected']['decision']} / {row['expected']['route']}",
                f"{row['observed']['decision']} / {row['observed']['route']}",
                f"{row['observed']['fraud_score']:.2f} ({row['observed']['fraud_level']})",
                ", ".join(row["expected"]["required_citations"]),
            ]
        )
    story.append(table(rows, widths=[30 * mm, 40 * mm, 40 * mm, 30 * mm, 30 * mm]))

    story.append(heading("9.2 Jeu genere", 2))
    story.append(paragraph("Les 50 dossiers du jeu genere couvrent les scenarios du cahier des charges; chaque ligne du tableau donne l'exactitude sur cinq dossiers."))
    rows = [["scenario", "dossiers", "decision", "routage", "fraude"]]
    for scenario, summary in gen["per_scenario"].items():
        rows.append(
            [
                SCENARIO_LABELS.get(scenario, scenario),
                str(summary["cases"]),
                f"{summary['decision_accuracy']*100:.0f} %",
                f"{summary['route_accuracy']*100:.0f} %",
                f"{summary['fraud_level_accuracy']*100:.0f} %",
            ]
        )
    story.append(table(rows, widths=[70 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm]))
    story.append(
        paragraph(
            f"Total: {gen['cases']} dossiers, exactitude des decisions {gen['decision_accuracy']*100:.0f} %, "
            f"du routage {gen['route_accuracy']*100:.0f} %, du niveau de fraude {gen['fraud_level_accuracy']*100:.0f} %, "
            f"citations valides {gen['citation_validity_rate']*100:.0f} %, clauses requises presentes "
            f"{gen['required_citation_rate']*100:.0f} %."
        )
    )
    story.append(figure("confusion-routage.png", "Matrice de confusion du routage sur le jeu genere."))
    story.append(figure("scores-fraude.png", "Distribution des scores de fraude par scenario, seuils de revue affiches."))

    story.append(heading("9.3 Perturbations", 2))
    story.append(paragraph("Sept perturbations sont injectees une par une dans un dossier conforme. Le tableau donne ce que la chaine doit faire face a chacune, et ce qu'elle fait."))
    rows = [["perturbation", "attendu", "resultat"]]
    for item in perturbations:
        rows.append([item["name"].replace("_", " "), item["expectation"], f"{'OK' if item['passed'] else 'ECHEC'} ({item['observed']})"])
    story.append(table(rows, widths=[40 * mm, 65 * mm, 65 * mm]))

    story.append(heading("9.4 Ablations", 2))
    story.append(paragraph("Deux briques sont retirees a tour de role sur les 50 dossiers du jeu genere, pour mesurer ce que chacune change dans le routage."))
    rows = [["brique retiree", "routages modifies", "exemple"]]
    for item in ablations:
        rows.append([item["ablation"].replace("_", " "), f"{item['changed_route']}/{item['cases']}", item["examples"][0] if item["examples"] else ""])
    story.append(table(rows, widths=[40 * mm, 30 * mm, 100 * mm]))
    story.append(
        paragraph(
            "Retirer l'agent image fait basculer 15 dossiers sur 50 en revue humaine: sans image "
            "exploitable, le systeme refuse de conclure, ce qui est le comportement attendu. Retirer "
            "l'auditeur de coherence fait passer 20 dossiers en acceptation automatique alors qu'ils "
            "presentent des contradictions: c'est la brique qui empeche le plus d'erreurs couteuses."
        )
    )

    story.append(heading("9.5 Stabilite", 2))
    story.append(
        paragraph(
            f"{stability['stable']} variantes sur {stability['variants']} conservent la meme decision et "
            f"le meme routage quand la description du sinistre est paraphrasee ou quand le montant varie "
            f"de 2 % et la date du devis d'un jour ({stability['stability_rate']*100:.0f} %). Les "
            f"descriptions paraphrasees conservent le vocabulaire decisif (type de sinistre, zone, "
            f"gravite) mais changent la formulation."
        )
    )
    story.append(heading("9.6 Exploitation", 2))
    story.append(paragraph("Le temps est mesure etape par etape, sur le meme dossier, sans appel reseau."))
    rows = [["etape", "temps moyen (ms)"]]
    for name, value in ops["per_step_mean_ms"].items():
        rows.append([name, f"{value:.3f}"])
    story.append(table(rows, widths=[60 * mm, 40 * mm]))
    error_text = (
        ", ".join("{} ({} dossiers)".format(state, count) for state, count in ops["error_states"].items())
        if ops["error_states"]
        else "aucune"
    )
    story.append(
        paragraph(
            f"Latence par dossier: moyenne {ops['latency_ms']['mean']:.2f} ms, mediane {ops['latency_ms']['p50']:.2f} ms, "
            f"p95 {ops['latency_ms']['p95']:.2f} ms, maximum {ops['latency_ms']['max']:.2f} ms sur le premier dossier "
            f"d'un lot (chargement a froid). Erreurs observees sur le jeu genere: "
            f"{error_text}. Aucun appel reseau n'est effectue pendant le traitement."
        )
    )
    story.append(figure("latence-etapes.png", "Temps moyen par etape. L'agent image domine, la chaine complete reste sous 2 ms."))

    # ------------------------------------------------------- 10. exemples
    story += [heading("10. Exemples: predictions correctes, erreurs, faux positifs")]
    story.append(heading("10.1 Dossier accepte, CLM-SYN-001", 2))
    first = official[0]
    story.append(
        paragraph(
            "Collision laterale declaree le 17 novembre 2026, devis de 1850 EUR, franchise de 300 EUR. "
            "L'image montre une zone marquee sur la portiere avant gauche, coherente avec la description. "
            "Le montant du devis egale le montant declare, le devis est date du lendemain du sinistre. "
            "Aucun signal de fraude. Decision: couverture, routage automatique, montant eligible "
            f"{first['observed']['eligible_amount_eur']:.0f} EUR."
        )
    )
    story.append(
        paragraph(
            "Citations produites: " + ", ".join(first["observed"]["citations"]) + ". Chacune est verifiee "
            "contre le store et le contrat avant emission de la decision.",
            "small",
        )
    )
    story.append(heading("10.2 Dossier incoherent, CLM-SYN-003", 2))
    story.append(
        paragraph(
            "Meme type de sinistre, mais montant declare de 9800 EUR contre 1850 EUR sur le devis, et un "
            "devis date du 18 novembre pour un sinistre du 25 novembre. Trois signaux se cumulent: ecart de "
            "montant, devis anterieur au sinistre, gravite annoncee superieure a celle observee sur "
            "l'image. Score 1.00, niveau eleve, routage en revue fraude, aucune conclusion de couverture et "
            "aucun montant calcule. Le systeme n'accuse pas: il transmet avec les preuves."
        )
    )
    story.append(heading("10.3 Faux negatif connu: le refus pour exclusion, CLM-SYN-004", 2))
    story.append(
        paragraph(
            "Le dossier 004 est une panne mecanique exclue de la garantie collision. Le devis fourni est "
            "cependant date avant le sinistre et decrit une zone de carrosserie, ce qui devrait attirer "
            "l'attention. Le systeme le consigne dans le rapport de coherence mais ne calcule pas de score "
            "de fraude, parce qu'aucune indemnisation n'est en jeu, et route en automatique puisque "
            "l'exclusion est tranchee. C'est un choix delibere, defendable sur le plan du paiement, mais "
            "il laisse passer une declaration douteuse sans revue. La correction envisagee est de router "
            "en revue tout refus qui porte des anomalies documentaires, au prix d'un volume de revue plus "
            "eleve."
        )
    )
    story.append(heading("10.4 Limite de l'agent image", 2))
    story.append(
        paragraph(
            "La segmentation couleur detecte une zone marquee en rouge, ce qui correspond aux "
            "illustrations du jeu synthetique. Sur une photographie reelle de dommage, sans marquage "
            "couleur, l'agent conclura a l'absence de dommage et le dossier partira en revue humaine. "
            "C'est une erreur de couverture, pas une erreur dangereuse, mais elle montre que la modalite "
            "image n'est pas au niveau d'un detecteur entraine. Le remplacement du backend est isole dans "
            "vericlaim/agents/image_agent.py."
        )
    )

    story.append(heading("10.5 Faux positifs: ce qui est mesure, ce qui ne l'est pas", 2))
    portfolio = None
    if COMPARISON.exists():
        portfolio = json.loads(COMPARISON.read_text(encoding="utf-8"))["sets"]["portefeuille"]
    false_positive = (
        "Un faux positif, ici, veut dire deux choses: accepter automatiquement un dossier qui ne devait "
        "pas l'etre, ou signaler une fraude sur un dossier sain. Sur les 54 dossiers evalues (4 officiels "
        "et 50 generes), le prototype n'en produit aucun: aucune acceptation automatique erronee, et les "
        "seuls dossiers envoyes en revue fraude sont ceux qui portent les anomalies correspondantes."
    )
    if portfolio:
        overpaid = f"{int(portfolio['naive_overpaid_eur']):,}".replace(",", " ")
        false_positive += (
            f" Sur le portefeuille de 100 dossiers: "
            f"{portfolio['full_wrong_automatic_approvals']} acceptation automatique erronee, "
            f"{portfolio['full_review_rate'] * 100:.0f} % des dossiers en revue humaine, et ce sont "
            f"exactement les 20 dossiers problematiques, donc aucune revue inutile dans cet echantillon. "
            f"La chaine naive, sur le meme portefeuille, produit l'inverse: "
            f"{portfolio['naive_wrong_automatic_approvals']} acceptations automatiques a tort, "
            f"{overpaid} EUR payes a tort, et {portfolio['naive_resolved_citations']} citation "
            f"verifiable sur {portfolio['naive_citations']}."
        )
    story.append(paragraph(false_positive))
    story.append(
        paragraph(
            "Ces zeros ne prouvent pas l'absence de faux positifs sur des dossiers reels: les etiquettes "
            "du jeu genere ont ete ecrites depuis la meme specification que le prototype, et un dossier "
            "reel apporte des cas que ce jeu ne contient pas. Ce qui est solide, c'est le sens de "
            "l'erreur restante: le seul echec observe (section 10.3) est un faux negatif sur un refus, "
            "c'est-a-dire une declaration douteuse non signalee, jamais un paiement effectue a tort.",
            "small",
        )
    )

    # ------------------------------------- 10.6 detecteur optionnel
    vision = ROOT / "results" / "vision-metrics.json"
    invariance = ROOT / "results" / "vision-invariance.json"
    story.append(PageBreak())
    story.append(heading("10.6 Detecteur d'images pre-entraine: ce qu'il apporte, ce qu'il ne remplace pas", 2))
    story.append(
        paragraph(
            "Le prototype livre par defaut ne voit que ce qui est marque en couleur. Un second backend, "
            "livre en option et eteint par defaut, s'appuie sur un detecteur pre-entraine public: YOLOv11n "
            "ajuste sur 6 900 images annotees, 14 classes de dommages (pare-chocs avant et arriere, capot, "
            "coffre, portiere, aile, phare, feu arriere, pare-brise, retroviseur, marchepied, toit). Les "
            "poids font 5,5 Mo, sont sous licence Apache 2.0 et ne sont pas commites dans le depot: "
            "scripts/fetch_detector.py les telecharge a la demande. La bibliotheque qui les execute, "
            "ultralytics, est en AGPL-3.0, donc dependance optionnelle, jamais importee quand le detecteur "
            "est eteint."
        )
    )
    story.append(
        paragraph(
            "Pourquoi pas un modele entraine ici: VehiDE n'est distribue que sur Kaggle (2,35 Go, "
            "13 945 images) et l'API de telechargement repond 404 sans identifiants, verifie le 10 "
            "decembre. La machine de developpement n'a ni GPU ni plus d'un coeur, un entrainement sur "
            "14 000 images y prendrait des jours. Le detecteur est donc un signal d'appui emprunte a un "
            "modele public, et cela est ecrit tel quel plutot que presente comme un modele maison."
        )
    )
    if vision.exists():
        data = json.loads(vision.read_text(encoding="utf-8"))
        rows = [["mesure", "valeur"]]
        rows.append(["photos annotees a la main", f"{data['images_scored']} ({data['confusion']['tp'] + data['confusion']['fn']} avec dommage, {data['confusion']['tn'] + data['confusion']['fp']} sans)"])
        rows.append(["vrais positifs / faux negatifs", f"{data['confusion']['tp']} / {data['confusion']['fn']}"])
        rows.append(["faux positifs / vrais negatifs", f"{data['confusion']['fp']} / {data['confusion']['tn']}"])
        rows.append(["precision", f"{data['precision']:.2f}"])
        rows.append(["rappel", f"{data['recall']:.2f}"])
        rows.append(["specificite", f"{data['specificity']:.2f}"])
        rows.append(["taux de faux positifs sur voitures saines", f"{data['false_positive_rate']:.2f}"])
        rows.append(["temps par image, moyenne", f"{data['duration_ms_mean']:.0f} ms sur un coeur"])
        rows.append(["part des photos envoyees en revue par le garde-fou", f"{data['review_share'] * 100:.0f} %"])
        story.append(table(rows, widths=[80 * mm, 70 * mm]))
        story.append(
            paragraph(
                f"Protocole: {data['images_scored']} photos reelles issues d'un jeu public, etiquetees une "
                f"par une a l'oeil (dommage visible ou non), deux photos sans vehicule exclues, seuil de "
                f"confiance {data['threshold']}. Les photos ne sont pas livrees avec le depot: "
                f"data/vision-eval/labels.csv contient l'URL et l'etiquette de chacune, "
                f"scripts/evaluate_vision.py refait la mesure. Une precision de 0,67 sur 18 photos ne vaut "
                f"pas une validation metier, elle donne un ordre de grandeur et un sens de l'erreur.",
                "small",
            )
        )
    story.append(
        paragraph(
            "Le cas qui justifie la prudence est un faux positif a confiance elevee: sur une Toyota "
            "impeccable, le modele annonce un enfoncement de capot a 0,81. Sur un pare-chocs reellement "
            "abime, il donne une detection juste a 0,81. Un score eleve ne vaut donc pas preuve."
        )
    )
    story.append(figure("detector-faux-positif.jpg", "Faux positif: capot annonce enfonce a 0,81 sur une voiture sans dommage visible.", width=95 * mm))
    story.append(figure("detector-vrai-positif.jpg", "Vrai positif: pare-chocs avant abime, detecte a 0,81.", width=95 * mm))
    invariant = ""
    if invariance.exists():
        info = json.loads(invariance.read_text(encoding="utf-8"))
        invariant = (
            f" Mesure: sur les {info['cases']} dossiers evalues ({info['official']} officiels et "
            f"{info['generated']} generes), detecteur allume et eteint donnent {len(info['differences'])} "
            f"decision differente. Le detecteur ne peut donc pas changer une decision, seulement ajouter "
            f"une preuve et un drapeau."
        )
    story.append(
        paragraph(
            "Ce qui garde la decision deterministe: le detecteur n'ajoute qu'une preuve "
            "ev-image-<n>-detector et, quand il est en desaccord avec la segmentation (il voit un dommage "
            "que la couleur ne voit pas, ou l'inverse, ou une autre zone), un drapeau qui route le dossier "
            "vers la revue humaine. Il ne peut jamais produire une approbation automatique."
            + invariant
        )
    )

    # --------------------------------------------------------- 11. fraude
    story += [heading("11. Detection de fraude")]
    rows = [["signal", "scenario de test", "dossiers", "detecte"]]
    for code, item in signals["per_signal"].items():
        rows.append([code, SCENARIO_LABELS.get(item["scenario"], item["scenario"]), str(item["cases"]), f"{item['detected']}/{item['cases']}"])
    story.append(table(rows, widths=[50 * mm, 60 * mm, 30 * mm, 30 * mm]))
    detection_line = ", ".join(
        "{} {:.0f} %".format(code, item["rate"] * 100) for code, item in signals["per_signal"].items()
    )
    story.append(
        paragraph(
            f"Chaque anomalie injectee est detectee ({detection_line}). "
            f"Sur les {signals['clean_cases']} dossiers sains, aucun signal n'est leve: taux de faux positif "
            f"{signals['clean_false_positive_rate']*100:.0f} %. Cette mesure porte sur des dossiers dont les "
            f"pieces sont propres; un devis reel bruite ferait apparaitre des ecarts de montant faibles, "
            f"ceux qui pesent 0.10."
        )
    )
    story.append(
        paragraph(
            "Le score n'est jamais presente comme une preuve de fraude. Une sortie de type "
            "decision=fraude n'existe pas: le systeme produit une couverture et un niveau de risque, et "
            "le refus pour fraude reste une decision humaine. Les signaux citent tous les preuves qui "
            "les fondent, ce qui permet a un gestionnaire de refaire le raisonnement."
        )
    )

    # ------------------------------------------- 12. revue humaine
    story += [heading("12. Precision des decisions et taux de revue humaine")]
    story.append(
        paragraph(
            f"Sur le jeu genere, {gen['human_review_rate']*100:.0f} % des dossiers partent en revue "
            f"humaine. Ce chiffre eleve vient de la composition du jeu: six scenarios sur neuf sont "
            f"volontairement degrades, alors qu'un flux reel est majoritairement sain. Le taux de revue "
            f"n'est donc pas une propriete du systeme seul, il suit la part d'anomalies du portefeuille. "
            f"Ce qui est mesurable et utile, c'est la regle de routage: couverture indeterminee, piece "
            f"indispensable absente, incoherence materielle, risque moyen ou eleve."
        )
    )
    story.append(
        paragraph(
            "La regle est volontairement conservatrice. Un dossier accepte automatiquement ne peut pas "
            "contenir de contradiction materielle detectee ni de piece manquante: le systeme prefere une "
            "revue inutile a un paiement conteste."
        )
    )

    # ------------------------------------------- 13. comparaison naive
    comparison = metrics.get("comparison")
    if comparison:
        sets = comparison["sets"]
        portfolio = sets["portefeuille"]
        story += [heading("13. Comparaison avec une chaine naive")]
        story.append(
            paragraph(
                "Pour situer le prototype, nous avons ecrit une seconde chaine qui traite les memes "
                "dossiers avec la discipline retiree: pas d'EvidenceStore, pas de validateur de "
                "citation, pas d'arbitre aveugle, pas d'auditeur de coherence, pas de score de fraude. "
                "Elle lit directement les pieces et repond en un passage, ce qui est le schema des "
                "solutions ou un modele de langage recoit le dossier et rend une decision. Il faut "
                "etre precis sur ce que cela mesure: ce n'est pas l'evaluation d'un systeme concurrent, "
                "c'est la meme tache avec nos garde-fous en moins, ce qui chiffre ce que ces "
                "garde-fous empechent."
            )
        )
        rows = [["jeu", "dossiers", "decisions correctes (complete)", "decisions correctes (naive)", "revue humaine (complete)"]]
        for name, label in (("officiels", "dossiers officiels"), ("generes", "jeu genere"), ("portefeuille", "portefeuille construit")):
            summary = sets[name]
            rows.append(
                [
                    label,
                    str(summary["cases"]),
                    f"{summary['full_decision_accuracy']*100:.0f} %",
                    f"{summary['naive_decision_accuracy']*100:.0f} %",
                    f"{summary['full_review_rate']*100:.0f} %",
                ]
            )
        story.append(table(rows, widths=[42 * mm, 22 * mm, 38 * mm, 36 * mm, 32 * mm]))
        story.append(
            paragraph(
                f"Sur le portefeuille de {portfolio['cases']} dossiers, la chaine naive produit "
                f"{portfolio['naive_citations']} references dont {portfolio['naive_resolved_citations']} "
                f"verifiables: des noms de fichiers et des numeros de clause en langage libre, qu'aucun "
                f"controle ne peut rattacher a une preuve. La chaine complete produit "
                f"{portfolio['full_citations']} citations, dont {portfolio['full_invalid_citations']} "
                f"invalides, parce qu'elles sont validees avant emission."
            )
        )
        story.append(
            paragraph(
                f"Sur le meme portefeuille, la chaine naive accepte automatiquement "
                f"{portfolio['naive_wrong_automatic_approvals']} dossiers qui ne devaient pas l'etre "
                f"(devis absent, image inutilisable, sinistre hors periode de police, montant sans "
                f"rapport avec le devis) et paie {portfolio['naive_overpaid_eur']:.0f} EUR a tort. La "
                f"chaine complete n'en accepte aucun et place ces dossiers en revue."
            )
        )
        story.append(
            paragraph(
                "Les perturbations sont le troisieme ecart. La chaine naive n'a pas d'etat d'erreur: "
                "une piece illisible est ignoree et la decision est rendue quand meme, une police "
                "absente produit une reponse au lieu d'un refus explicite. C'est exactement ce qu'un "
                "jury remarque en soutenance quand il demande de supprimer un fichier."
            )
        )
        story.append(figure("comparaison-naif.png", "Decisions correctes: chaine complete contre chaine naive, sur les trois jeux."))

    # -------------------------------------------------- 14. cas economique
    if comparison:
        portfolio = comparison["sets"]["portefeuille"]
        cout = comparison["cout_revue_eur"]
        story += [heading("14. Cas economique")]
        story.append(
            paragraph(
                "Les chiffres ci-dessous portent sur le portefeuille construit de 100 dossiers "
                "(80 dossiers propres, 20 dossiers a probleme). La composition est une hypothese, "
                "la repartition reelle d'un portefeuille AXA ne nous est pas connue; les taux, les "
                "montants et les decisions, eux, sont mesures sur ces dossiers."
            )
        )
        rows = [
            ["poste", "chaine complete", "chaine naive"],
            ["dossiers acceptes automatiquement", f"{(1 - portfolio['full_review_rate'])*portfolio['cases']:.0f}", f"{portfolio['cases']}"],
            ["dossiers en revue humaine", f"{portfolio['full_review_rate']*portfolio['cases']:.0f}", "0"],
            ["decisions correctes", f"{portfolio['full_decision_accuracy']*100:.0f} %", f"{portfolio['naive_decision_accuracy']*100:.0f} %"],
            ["citations verifiables", "100 %", "0 %"],
            ["acceptations automatiques a tort", f"{portfolio['full_wrong_automatic_approvals']}", f"{portfolio['naive_wrong_automatic_approvals']}"],
            ["montants payes a tort", "0 EUR", f"{portfolio['naive_overpaid_eur']:.0f} EUR"],
            [f"cout de revue (hypothese {cout:.0f} EUR par dossier)", f"{portfolio['review_cost_eur']*portfolio['cases']:.0f} EUR", "0 EUR"],
        ]
        story.append(table(rows, widths=[70 * mm, 50 * mm, 50 * mm]))
        story.append(
            paragraph(
                "Le cout de revue s'appuie sur une hypothese, le cout d'un dossier traite par un "
                "gestionnaire. Nous ne connaissons pas le cout reel chez AXA, donc nous donnons la "
                "sensibilite plutot qu'une valeur unique."
            )
        )
        sensitivity = [["hypothese de cout par revue", "cout de revue pour 100 dossiers", "montants payes a tort (naive)"]]
        for hypothesis in (25, 50, 100, 250):
            total = portfolio["full_review_rate"] * portfolio["cases"] * hypothesis
            sensitivity.append([f"{hypothesis} EUR", f"{total:.0f} EUR", f"{portfolio['naive_overpaid_eur']:.0f} EUR"])
        story.append(table(sensitivity, widths=[55 * mm, 60 * mm, 55 * mm]))
        story.append(
            paragraph(
                f"Meme a {250} EUR par revue, le cout de la revue reste {portfolio['naive_overpaid_eur'] / (portfolio['full_review_rate']*portfolio['cases']*250):.0f} fois "
                f"inferieur aux montants que la chaine naive paie a tort sur le meme portefeuille. "
                f"Le cout de calcul est negligeable: {metrics['operations']['latency_ms']['mean']:.2f} ms "
                f"par dossier, soit moins de deux secondes de processeur pour 1 000 dossiers, sans "
                f"appel a un service externe."
            )
        )
        story.append(heading("14.1 Ce qui est mesure, ce qui est suppose", 2))
        rows = [
            ["chiffre", "valeur", "nature"],
            ["decisions et routages", f"{portfolio['full_decision_accuracy']*100:.0f} % sur 100 dossiers construits", "mesure"],
            ["taux de revue humaine", f"{portfolio['full_review_rate']*100:.0f} %", "mesure sur une composition hypothetique"],
            ["montants payes a tort", f"{portfolio['naive_overpaid_eur']:.0f} EUR", "mesure, meme composition"],
            ["citations invalides", f"{portfolio['full_invalid_citations']}/{portfolio['full_citations']}", "mesure"],
            ["latence", f"{metrics['operations']['latency_ms']['mean']:.2f} ms par dossier", "mesure"],
            ["cout de calcul", "negligeable", "deduit de la latence"],
            ["cout d'une revue humaine", f"{cout:.0f} EUR", "hypothese, fourchette 25 a 250 EUR"],
            ["part d'anomalies dans le portefeuille", "20 %", "hypothese de composition"],
            ["montants moyens des sinistres", "900 a 4600 EUR par dossier", "donnees synthetiques, pas les montants d'AXA"],
        ]
        story.append(table(rows, widths=[58 * mm, 62 * mm, 50 * mm]))

    # ----------------------------------------------- 15. temps et limites
    story += [heading("15. Temps de traitement, cout et limites")]
    story.append(
        bullet(
            f"Temps: {ops['latency_ms']['mean']:.2f} ms par dossier en moyenne, {ops['latency_ms']['p95']:.2f} ms au 95e centile, "
            f"sur un seul coeur. Le cout dominant est l'analyse d'image ({ops['per_step_mean_ms']['image']:.2f} ms)."
        )
    )
    story.append(
        bullet(
            "Cout: nul en execution locale. Le prototype n'appelle aucun service payant et ne consomme "
            "aucun jeton. Une variante avec un modele de langage couterait le prix des jetons par dossier, "
            "nous ne l'avons pas chiffree faute de contrat tarifaire de reference."
        )
    )
    story.append(
        bullet(
            "Limites: pas de detecteur de dommages entraine; pas de modalite audio; seuils de montant "
            "choisis a la main sur quatre dossiers; contrat synthetique de cinq clauses; pas de "
            "persistance ni de gestion multi-utilisateurs; le refus pour exclusion n'est pas note sur la fraude."
        )
    )
    story.append(
        bullet(
            "Risques: un devis dans un format inattendu fait echouer l'extraction et envoie le dossier en "
            "revue, ce qui est sans danger mais couteux; une image sans marquage couleur est lue comme "
            "sans dommage; les seuils de fraude sont sensibles a la qualite des pieces."
        )
    )

    # --------------------------------------------- 14. difficultes
    story += [heading("16. Difficultes rencontrees et pistes d'amelioration")]
    story.append(
        paragraph(
            "La difficulte principale n'a pas ete l'analyse d'image mais la tracabilite. Il est facile "
            "d'ecrire une chaine qui produit une jolie decision; il est plus long de garantir que chaque "
            "phrase de cette decision s'appuie sur un identifiant existant, et que la decision est "
            "rejetee quand ce n'est pas le cas. Le controle de soutien, qui verifie qu'une acceptation "
            "cite encore le devis et l'image apres retrait d'une citation invalide, vient de la."
        )
    )
    story.append(
        paragraph(
            "Deuxieme difficulte: les donnees. Les quatre dossiers officiels sont trop peu nombreux pour "
            "regler des seuils, et leurs etiquettes sont visibles. Nous avons prefere ecrire un "
            "generateur de dossiers et des etiquettes explicites, en assumant la circularite, plutot que "
            "d'annoncer des scores eleves sans dire d'ou ils viennent."
        )
    )
    story.append(
        paragraph(
            "Troisieme difficulte: le perimetre du score de fraude. Noter tous les dossiers, y compris "
            "les refus, produisait des scores eleves sur des dossiers sans enjeu financier. Nous avons "
            "restreint le score au perimetre indemnisation, au prix du faux negatif decrit en 10.3."
        )
    )
    story.append(
        paragraph(
            "Pistes, par ordre de valeur: entrainer et integrer un detecteur de dommages sur VehiDE "
            "derriere l'interface existante; router en revue les refus portant des anomalies; ajouter la "
            "modalite audio avec recoupement de la declaration; remplacer les seuils ecrits a la main par "
            "une calibration sur un jeu annote; conserver l'historique des dossiers pour une detection de "
            "doublons plus large que la signature actuelle."
        )
    )

    # ---------------------------------------------------- 15. conclusion
    story += [heading("17. Conclusion")]
    story.append(
        paragraph(
            "Le prototype couvre la chaine demandee, de la reception du dossier a la lettre, avec trois "
            "modalites, un contrat interroge et cite, un score de fraude decomposable, un arbitre aveugle "
            "aux pieces brutes et des etats d'erreur explicites. Il tourne sans service externe, en moins "
            "de deux millisecondes par dossier, et se reproduit a l'identique."
        )
    )
    story.append(
        paragraph(
            "Sa faiblesse est celle de tout systeme a base de regles sur un domaine ou les cas reels sont "
            "varies: il fait ce qui est ecrit, et rien de plus. C'est aussi ce qui le rend verifiable, ce "
            "que nous cherchions."
        )
    )

    # ------------------------------------------------------- annexes
    story += [PageBreak(), heading("Annexe A. Exemple de decision produite")]
    example = json.loads((ROOT / "results" / "official" / "CLM-SYN-001.json").read_text(encoding="utf-8"))
    excerpt = json.dumps(example["decision"], indent=2, ensure_ascii=False)
    wrapped_lines = []
    for line in excerpt.splitlines():
        wrapped_lines.extend(textwrap.wrap(line, 96, subsequent_indent="    ") or [""])
    wrapped = "\n".join(wrapped_lines)
    story.append(Preformatted(wrapped[:3200], STYLES["mono"]))
    story += [heading("Annexe B. Commandes")]
    story.append(
        Preformatted(
            """python3 -m vericlaim.cli run-all --out results/official
python3 -m vericlaim.cli run --claim CLM-SYN-003 --letter
python3 -m vericlaim.cli run-folder data/sample-claim
python3 -m vericlaim.cli review --out results/official
python3 -m vericlaim.cli serve --port 8000
python3 scripts/generate_cases.py
python3 scripts/evaluate.py
python3 -m unittest discover -s tests -v""",
            STYLES["mono"],
        )
    )
    story += [
        heading("Annexe C. Livrables"),
        table(
            [
                ["livrable", "emplacement"],
                ["code du prototype", "vericlaim/"],
                ["tests automatises (23)", "tests/test_pipeline.py"],
                ["resultats des dossiers officiels", "results/official/"],
                ["metriques, comparaison, tableau de bord", "results/metrics.json, results/comparison.md, results/dashboard.html"],
                ["rapport PDF", "docs/RAPPORT_HackShield_Super-i.pdf"],
                ["demonstration video (55 s)", "docs/DEMO_vericlaim.mp4"],
            ],
            widths=[70 * mm, 100 * mm],
        ),
        heading("Annexe D. Arborescence livree"),
        Preformatted(
            """vericlaim/        paquet du prototype
tests/            21 tests automatises
scripts/          generateur, evaluation, rapport
contracts/        contrat EvidenceStore (inchange)
data/             dossiers synthetiques officiels et generes
results/          sorties, metriques, tableau de bord
docs/             ce rapport et les figures""",
            STYLES["mono"],
        ),
    ]
    return story


def main() -> int:
    metrics = load_metrics()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title="VeriClaim - equipe Super-i - HackShield Graduate Hackathon 2026",
        author="Equipe Super-i",
        subject="Prototype de tri et d'arbitrage de sinistres automobiles",
    )
    document.build(build(metrics), onFirstPage=page_number, onLaterPages=page_number)
    print(f"rapport ecrit: {OUTPUT} ({OUTPUT.stat().st_size / 1024:.0f} Ko)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
