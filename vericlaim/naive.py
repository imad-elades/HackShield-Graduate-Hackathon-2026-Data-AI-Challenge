"""Chaine naive de reference, pour la comparaison chiffree.

Elle traite le meme dossier avec la discipline retiree:
- un seul passage sur les pieces, pas d'EvidenceStore;
- pas de validateur de citation: les references citees sont des noms de
  fichiers et des numeros de clause en langage libre, invérifiables;
- pas d'arbitre aveugle: la decision est prise en lisant directement les
  pieces et le formulaire;
- pas d'auditeur de coherence: un montant declare superieur au devis est paye
  tel quel, une date incoherente n'est pas vue;
- pas de score de fraude;
- pas d'etat d'erreur: une piece illisible est ignoree, une police absente
  produit une decision quand meme.

Ce n'est pas la mesure d'une solution LLM commerciale: c'est la meme tache
avec les garde-fous de notre chaine retires, ce qui permet de chiffrer ce que
ces garde-fous empechent.
"""

from .agents.document_agent import find_amount, read_document
from .contract import COVERAGE_LINE
from .ingest import ClaimInput


def run(claim: ClaimInput) -> dict:
    citations = [attachment.name for attachment in claim.attachments]

    amount = None
    for attachment in claim.documents():
        try:
            text = read_document(attachment.path)
        except Exception:
            continue
        value, _ = find_amount(text)
        if value:
            amount = value
            break

    line = COVERAGE_LINE.get(claim.incident_type)
    if line and line in claim.coverage:
        decision = "covered"
        # le montant declare est paye tel quel, sans le confronter au devis
        eligible = max(0.0, claim.declared_amount_eur - claim.deductible_eur)
        citations += ["clause C-01", "clause C-05"]
        explanation = (
            f"Le sinistre de type {claim.incident_type} est couvert par la police "
            f"{claim.policy_id}. Montant indemnise: {eligible:.0f} EUR."
        )
    else:
        decision = "not_covered"
        eligible = None
        citations.append("clause C-02")
        explanation = f"Le sinistre de type {claim.incident_type} n'est pas couvert."

    return {
        "claim_id": claim.claim_id,
        "decision": decision,
        "route": "automatic",
        "fraud_score": None,
        "fraud_level": "non_evalue",
        "eligible_amount_eur": eligible,
        "citations": citations,
        "confidence": 0.8,
        "needs_human_review": False,
        "explanation": explanation,
    }
