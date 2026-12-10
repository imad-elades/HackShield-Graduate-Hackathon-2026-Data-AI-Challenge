"""Agregateur de fraude.

Le score est une somme de signaux explicables, chacun rattache a des
identifiants de preuves existants. Aucune accusation automatique: un score
eleve declenche une revue, jamais un refus pour fraude.

Perimetre: le score estime le risque d'une indemnisation indue. Il n'est donc
calcule que si le dossier entre dans le perimetre d'une garantie et si les
pieces necessaires sont exploitables. Hors de ce perimetre, le score n'est pas
calcule et la raison est consignee, ce qui evite d'afficher un chiffre qui ne
veut rien dire.
"""

from . import checks
from .contract import COVERAGE_LINE
from .ingest import ClaimInput
from .models import EvidenceStore, FraudAssessment

# Poids des signaux. Un ecart materiel isole place le dossier en revue humaine
# (niveau medium); deux ecarts materiels ou plus declenchent une revue fraude.
SIGNAL_WEIGHTS = {
    "amount_gap_major": 0.45,
    "amount_gap_minor": 0.10,
    "estimate_before_incident": 0.45,
    "declaration_before_incident": 0.40,
    "severity_mismatch": 0.25,
    "duplicate_claim": 0.45,
}

BANDS = ((0.35, "low"), (0.70, "medium"), (1.01, "high"))


def level_from_score(score: float) -> str:
    for threshold, label in BANDS:
        if score < threshold:
            return label
    return "high"


def payment_path(claim: ClaimInput, store: EvidenceStore) -> tuple[bool, str]:
    """Le dossier peut-il donner lieu a une indemnisation ?"""
    line = COVERAGE_LINE.get(claim.incident_type)
    if line is None:
        return False, f"type de sinistre {claim.incident_type} hors des garanties du contrat"
    if line not in claim.coverage:
        return False, f"garantie {line} absente de la police {claim.policy_id}"
    if checks.policy_window(store, claim) is not None:
        return False, "sinistre hors periode de validite de la police"
    return True, ""


def assess(
    claim: ClaimInput,
    store: EvidenceStore,
    issues: list[dict],
    duplicate_of: str = "",
) -> FraudAssessment:
    eligible, reason = payment_path(claim, store)
    if not eligible:
        return FraudAssessment(
            score=0.0,
            signals=[],
            level="low",
            assessed=False,
            details=[{"code": "out_of_scope", "label": f"score non calcule: {reason}", "evidence_ids": []}],
        )

    if any(issue["severity"] == checks.BLOCKING for issue in issues):
        return FraudAssessment(
            score=0.0,
            signals=[],
            level="unknown",
            assessed=False,
            details=[
                {
                    "code": "insufficient_evidence",
                    "label": "pieces indispensables absentes: risque de fraude non evaluable",
                    "evidence_ids": [],
                }
            ],
        )

    details: list[dict] = []
    for issue in issues:
        code = issue["code"]
        weight = 0.0
        if code == "amount_gap":
            weight = SIGNAL_WEIGHTS["amount_gap_major"] if issue["severity"] == checks.MAJOR else SIGNAL_WEIGHTS["amount_gap_minor"]
        elif code in SIGNAL_WEIGHTS:
            weight = SIGNAL_WEIGHTS[code]
        if weight:
            details.append(
                {
                    "code": code,
                    "weight": weight,
                    "label": issue["label"],
                    "evidence_ids": issue["evidence_ids"],
                }
            )

    if duplicate_of:
        details.append(
            {
                "code": "duplicate_claim",
                "weight": SIGNAL_WEIGHTS["duplicate_claim"],
                "label": f"Declaration deja enregistree sous {duplicate_of} (meme police, meme date, meme montant).",
                "evidence_ids": ["ev-form-incident-date", "ev-form-declared-amount"],
            }
        )

    score = min(1.0, round(sum(item["weight"] for item in details), 4))
    signals = [
        f"{item['code']} ({item['weight']:.2f}): {item['label']} "
        f"[{', '.join(item['evidence_ids']) if item['evidence_ids'] else 'sans piece'}]"
        for item in details
    ]
    return FraudAssessment(
        score=score,
        signals=signals,
        level=level_from_score(score),
        assessed=True,
        details=details,
    )
