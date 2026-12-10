"""Projet de lettre de sortie.

Modele textuel rempli a partir de la decision et du store. Aucune generation
libre: chaque phrase est un gabarit, ce qui garantit qu'aucune information
absente du dossier ne peut apparaitre dans la lettre.
"""

from .arbiter import Decision
from .ingest import ClaimInput
from .models import EvidenceStore

HEADER = "VeriClaim Mutual - Service indemnisation (prototype, donnees synthetiques)"


def _clause_ids(decision: Decision) -> list[str]:
    return [item for item in decision.citations if item.upper().startswith("C-")]


def render(claim: ClaimInput, store: EvidenceStore, decision: Decision) -> str:
    lines = [
        HEADER,
        "",
        f"Dossier: {claim.claim_id}",
        f"Police: {claim.policy_id}",
        f"Sinistre declare le: {claim.incident['date']} ({claim.incident_type})",
        "",
    ]

    if decision.decision == "covered":
        lines += [
            "Objet: prise en charge de votre sinistre",
            "",
            "Madame, Monsieur,",
            "",
            "Nous avons examine les pieces de votre dossier. Le dommage declare est couvert "
            f"par votre police {claim.policy_id}.",
            f"Montant du devis retenu: {store.attribute(_estimate_id(store), 'amount_eur', 0):.0f} EUR.",
            f"Franchise contractuelle appliquee: {claim.deductible_eur:.0f} EUR.",
            f"Montant eligible au reglement: {decision.eligible_amount_eur:.0f} EUR.",
        ]
        if decision.needs_human_review:
            lines += [
                "",
                "Ce dossier est transmis a un gestionnaire avant paiement (controle complementaire).",
            ]
        else:
            lines += ["", "Le reglement sera effectue sur le compte associe a votre contrat."]
    elif decision.decision == "not_covered":
        lines += [
            "Objet: refus de prise en charge",
            "",
            "Madame, Monsieur,",
            "",
            "Apres examen, votre declaration ne peut pas etre prise en charge au titre de votre "
            f"contrat {claim.policy_id}.",
            f"Motif: {decision.explanation}",
        ]
        clauses = _clause_ids(decision)
        if clauses:
            lines += [f"Clause(s) appliquee(s): {', '.join(clauses)}."]
        lines += ["", "Vous pouvez contester cette decision aupres du service reclamations."]
    else:
        lines += [
            "Objet: dossier en cours d'examen",
            "",
            "Madame, Monsieur,",
            "",
            "Votre dossier est complet sur le plan administratif mais une verification est "
            "necessaire avant toute decision.",
            f"Motif: {decision.explanation}",
        ]
        if decision.needs_human_review:
            lines += ["", "Un gestionnaire vous contactera si une piece complementaire est necessaire."]

    lines += [
        "",
        "Pieces et references utilisees:",
    ]
    for citation in decision.citations:
        evidence = store.find(citation)
        if evidence is not None:
            lines.append(f"- {evidence.evidence_id}: {evidence.claim}")
        else:
            lines.append(f"- {citation} (clause du contrat)")

    lines += [
        "",
        "Ce courrier est produit par un prototype de recherche. Les donnees du dossier sont "
        "synthetiques et aucune decision reelle d'assurance n'est prise.",
        "",
        "Service indemnisation VeriClaim",
    ]
    return "\n".join(lines)


def _estimate_id(store: EvidenceStore) -> str:
    for evidence in store.evidences:
        if evidence.evidence_id.startswith("ev-doc-") and evidence.evidence_id.endswith("-amount"):
            return evidence.evidence_id
    return ""
