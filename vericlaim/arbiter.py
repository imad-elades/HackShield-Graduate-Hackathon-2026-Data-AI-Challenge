"""Arbitre aveugle.

Il ne recoit que le contenu de l'EvidenceStore et la liste des clauses du
contrat. Aucun chemin de fichier, aucune piece brute: la fonction `decide` ne
prend que des objets issus du store. Le test `test_traceability` verifie ce
point en rendant le dossier de donnees illisible avant l'arbitrage.
"""

from dataclasses import dataclass, field

from .contract import COVERAGE_LINE
from .models import EvidenceStore

DECISIONS = ("covered", "not_covered", "undetermined")
ROUTES = ("automatic", "human_review", "fraud_review")


@dataclass
class Decision:
    claim_id: str
    decision: str
    route: str
    fraud_score: float
    fraud_signals: list[str]
    eligible_amount_eur: float | None
    citations: list[str]
    confidence: float
    needs_human_review: bool
    explanation: str
    flags: list[str] = field(default_factory=list)
    rejected_citations: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "decision": self.decision,
            "route": self.route,
            "fraud_score": round(float(self.fraud_score), 4),
            "fraud_signals": list(self.fraud_signals),
            "eligible_amount_eur": None
            if self.eligible_amount_eur is None
            else round(float(self.eligible_amount_eur), 2),
            "citations": list(self.citations),
            "confidence": round(float(self.confidence), 4),
            "needs_human_review": self.needs_human_review,
            "explanation": self.explanation,
            "flags": list(self.flags),
            "rejected_citations": list(self.rejected_citations),
        }


def _amount(store: EvidenceStore, evidence_id: str, key: str = "amount_eur") -> float | None:
    value = store.attribute(evidence_id, key)
    return None if value is None else float(value)


def _estimate_amount(store: EvidenceStore) -> tuple[float | None, str]:
    for evidence in store.evidences:
        if evidence.evidence_id.startswith("ev-doc-") and evidence.evidence_id.endswith("-amount"):
            return float(evidence.attributes.get("amount_eur", 0.0)), evidence.evidence_id
    return None, ""


def _usable_image(store: EvidenceStore):
    for evidence in store.by_type("image"):
        if evidence.attributes.get("severity") != "none":
            return evidence
    return None


def decide(store: EvidenceStore, clause_ids: list[str], faults: dict | None = None, sanitize: bool = False) -> Decision:
    faults = faults or {}
    flags = [issue["code"] for issue in store.consistency.details]

    policy = store.find("ev-policy-terms")
    incident = store.find("ev-form-incident-type")
    declared = store.find("ev-form-declared-amount")

    if policy is None or incident is None or declared is None:
        return Decision(
            claim_id=store.claim_id,
            decision="undetermined",
            route="human_review",
            fraud_score=0.0,
            fraud_signals=[],
            eligible_amount_eur=None,
            citations=[],
            confidence=0.3,
            needs_human_review=True,
            explanation="Preuves insuffisantes dans l'EvidenceStore pour statuer: revue humaine.",
            flags=flags + ["missing_core_evidence"],
        )

    coverage = [str(item) for item in policy.attributes.get("coverage", [])]
    deductible = float(policy.attributes.get("deductible_eur", 0) or 0)
    incident_type = str(incident.attributes.get("incident_type", "other"))
    declared_amount = float(declared.attributes.get("amount_eur", 0) or 0)
    estimate, estimate_id = _estimate_amount(store)
    image = _usable_image(store)
    window_issue = next(
        (issue for issue in store.consistency.details if issue["code"] == "outside_policy_window"), None
    )

    citations: list[str] = ["ev-form-incident-type", "ev-policy-terms"]
    decision = "undetermined"
    eligible: float | None = None
    explanation = ""

    line = COVERAGE_LINE.get(incident_type)
    if window_issue is not None:
        decision = "not_covered"
        citations += ["ev-form-incident-date", "C-01"]
        explanation = (
            "Le sinistre est survenu hors de la periode de validite de la police "
            f"({policy.attributes.get('effective_from')} au {policy.attributes.get('effective_to')}). "
            "La clause C-01 exige que le sinistre survienne entre les dates d'effet."
        )
    elif line is None or incident_type == "mechanical_failure":
        decision = "not_covered"
        citations += ["C-02"]
        explanation = (
            f"Le sinistre declare est de type {incident_type}. La clause C-02 exclut la defaillance "
            "mecanique sans collision assuree de la garantie collision."
        )
    elif line not in coverage:
        decision = "not_covered"
        citations += ["C-02"] if "C-02" in clause_ids else ["C-01"]
        explanation = (
            f"La garantie {line} n'est pas souscrite dans la police {policy.attributes.get('policy_id')}."
        )
    elif estimate is None or image is None:
        decision = "undetermined"
        missing = []
        if estimate is None:
            missing.append("le devis de reparation")
        if image is None:
            missing.append("une image de dommage exploitable")
        citations += ["C-03"]
        explanation = (
            "Piece indispensable absente (" + " et ".join(missing) + "). La clause C-03 impose une "
            "description et des preuves raisonnables du dommage: le dossier part en revue humaine, "
            "sans conclusion sur la fraude."
        )
    elif store.consistency.status == "inconsistent":
        decision = "undetermined"
        citations += ["ev-form-incident-date", "ev-form-declared-amount", estimate_id, image.evidence_id, "C-01", "C-04"]
        explanation = (
            f"Le sinistre releve de la garantie {line}, mais le dossier presente des contradictions "
            "materielles entre les pieces. La clause C-04 impose une revue de fraude: aucun montant "
            "n'est calcule et aucune conclusion de couverture n'est rendue."
        )
    else:
        decision = "covered"
        base = min(declared_amount, estimate) if declared_amount else estimate
        eligible = max(0.0, base - deductible)
        citations += ["ev-form-incident-date", "ev-form-declared-amount", estimate_id, image.evidence_id, "C-01", "C-05"]
        explanation = (
            f"Collision couverte par la garantie {line}. Le montant eligible est le devis de "
            f"{estimate:.0f} EUR moins la franchise de {deductible:.0f} EUR, soit {eligible:.0f} EUR."
        )

    fraud = store.fraud
    if fraud.level == "high":
        route = "fraud_review"
    elif fraud.level in ("medium", "unknown"):
        route = "human_review"
    elif decision == "undetermined":
        route = "human_review"
    else:
        route = "automatic"

    if decision == "undetermined" and fraud.level == "high":
        route = "fraud_review"

    used_confidences = []
    for citation in citations:
        evidence = store.find(citation)
        if evidence is not None:
            used_confidences.append(evidence.confidence)
    confidence = sum(used_confidences) / len(used_confidences) if used_confidences else 0.4
    if store.consistency.status == "inconsistent":
        confidence -= 0.15
    elif store.consistency.status == "ambiguous":
        confidence -= 0.08
    if decision == "undetermined":
        confidence = min(confidence, 0.6)
    confidence = max(0.3, min(0.99, confidence))

    if decision == "covered" and fraud.level == "high":
        explanation += " Le risque de fraude est eleve: aucune indemnisation n'est declenchee avant revue."

    if faults.get("drop_support"):
        citations = [item for item in citations if not (item.startswith("ev-doc-") or item.startswith("ev-image-"))]

    injected = faults.get("citation")
    if injected and (not sanitize or faults.get("citation_persistent")):
        citations.append(injected)

    return Decision(
        claim_id=store.claim_id,
        decision=decision,
        route=route,
        fraud_score=fraud.score,
        fraud_signals=list(fraud.signals),
        eligible_amount_eur=eligible,
        citations=citations,
        confidence=confidence,
        needs_human_review=route != "automatic",
        explanation=explanation,
        flags=flags,
    )


def validate_citations(decision: Decision, store: EvidenceStore, clause_ids: list[str]) -> list[str]:
    """Chaque identifiant cite doit exister: preuve du store ou clause du contrat."""
    known_evidence = set(store.ids())
    known_clauses = {clause_id.upper() for clause_id in clause_ids}
    errors: list[str] = []
    for citation in decision.citations:
        if citation.startswith("ev-"):
            if citation not in known_evidence:
                errors.append(f"preuve citee absente du store: {citation}")
        elif citation.upper().startswith("C-"):
            if citation.upper() not in known_clauses:
                errors.append(f"clause citee absente du contrat: {citation}")
        else:
            errors.append(f"identifiant cite non reconnu: {citation}")
    return errors


def check_support(decision: Decision, store: EvidenceStore) -> list[str]:
    """Une decision doit rester appuyee sur les preuves qui la fondent.

    Retirer une citation invalide est acceptable tant que la decision garde sa
    base: un refus cite sa clause, une acceptation cite le devis et l'image.
    """
    errors: list[str] = []
    if decision.decision == "covered":
        if not any(item.startswith("ev-doc-") for item in decision.citations):
            errors.append("decision covered sans citation du devis")
        if not any(item.startswith("ev-image-") for item in decision.citations):
            errors.append("decision covered sans citation d'image")
    if decision.decision == "not_covered" and not any(item.upper().startswith("C-") for item in decision.citations):
        errors.append("decision not_covered sans citation de clause")
    return errors


def strip_invalid(decision: Decision, store: EvidenceStore, clause_ids: list[str]) -> Decision:
    """Deuxieme passe: on retire les citations invalides et on revalide."""
    known_evidence = set(store.ids())
    known_clauses = {clause_id.upper() for clause_id in clause_ids}
    kept: list[str] = []
    rejected: list[str] = []
    for citation in decision.citations:
        if citation.startswith("ev-"):
            (kept if citation in known_evidence else rejected).append(citation)
        elif citation.upper().startswith("C-"):
            (kept if citation.upper() in known_clauses else rejected).append(citation)
        else:
            rejected.append(citation)
    decision.citations = kept
    decision.rejected_citations = rejected
    return decision
