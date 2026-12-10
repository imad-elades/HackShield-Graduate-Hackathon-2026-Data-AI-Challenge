"""Modeles de donnees du prototype VeriClaim.

Le contrat d'echange entre agents est contracts/evidence-store.schema.json.
Ces dataclasses en sont la representation Python, sans dependance externe.
"""

from dataclasses import dataclass, field
from typing import Any

SOURCE_TYPES = ("form", "image", "pdf", "audio", "contract")
CONSISTENCY_STATUS = ("consistent", "ambiguous", "inconsistent")

# Etats d'erreur minimaux demandes par ARCHITECTURE.md.
INVALID_INPUT = "invalid_input"
LOW_QUALITY = "low_quality"
EXTRACTION_FAILED = "extraction_failed"
CITATION_INVALID = "citation_invalid"
NEEDS_HUMAN_REVIEW = "needs_human_review"


class PipelineError(Exception):
    """Erreur explicite d'une etape, conservee et observable en aval."""

    def __init__(self, state: str, detail: str, source: str = "", partial: Any = None):
        super().__init__(f"{state}: {detail}")
        self.state = state
        self.detail = detail
        self.source = source
        self.partial = partial

    def as_dict(self) -> dict:
        return {
            "state": self.state,
            "detail": self.detail,
            "source": self.source,
            "partial": self.partial,
        }


class SchemaError(Exception):
    """Sortie non conforme au contrat EvidenceStore."""


@dataclass
class Evidence:
    evidence_id: str
    source_type: str
    claim: str
    confidence: float
    source_ref: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict:
        data = {
            "evidence_id": self.evidence_id,
            "source_type": self.source_type,
            "claim": self.claim,
            "confidence": round(float(self.confidence), 4),
            "attributes": dict(self.attributes),
        }
        if self.source_ref:
            data["source_ref"] = self.source_ref
        return data


@dataclass
class FraudAssessment:
    """Score de fraude et signaux. `assessed` est faux quand le dossier
    n'entre pas dans le perimetre d'une indemnisation (voir fraud.py)."""

    score: float = 0.0
    signals: list[str] = field(default_factory=list)
    level: str = "low"
    assessed: bool = True
    details: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "score": round(float(self.score), 4),
            "signals": list(self.signals),
            "level": self.level,
            "assessed": self.assessed,
            "details": [dict(d) for d in self.details],
        }


@dataclass
class ConsistencyReport:
    status: str = "consistent"
    issues: list[str] = field(default_factory=list)
    details: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "issues": list(self.issues),
            "details": [dict(d) for d in self.details],
        }


@dataclass
class EvidenceStore:
    claim_id: str
    domain: str = "auto"
    evidences: list[Evidence] = field(default_factory=list)
    fraud: FraudAssessment = field(default_factory=FraudAssessment)
    consistency: ConsistencyReport = field(default_factory=ConsistencyReport)

    def add(self, evidence: Evidence) -> None:
        if self.find(evidence.evidence_id) is not None:
            raise SchemaError(f"evidence_id en double: {evidence.evidence_id}")
        if evidence.source_type not in SOURCE_TYPES:
            raise SchemaError(f"source_type inconnu: {evidence.source_type}")
        if not 0.0 <= float(evidence.confidence) <= 1.0:
            raise SchemaError(f"confidence hors bornes: {evidence.confidence}")
        self.evidences.append(evidence)

    def find(self, evidence_id: str) -> Evidence | None:
        for item in self.evidences:
            if item.evidence_id == evidence_id:
                return item
        return None

    def ids(self) -> list[str]:
        return [item.evidence_id for item in self.evidences]

    def by_type(self, source_type: str) -> list[Evidence]:
        return [item for item in self.evidences if item.source_type == source_type]

    def attribute(self, evidence_id: str, key: str, default: Any = None) -> Any:
        item = self.find(evidence_id)
        if item is None:
            return default
        return item.attributes.get(key, default)

    def as_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "domain": self.domain,
            "evidences": [item.as_dict() for item in self.evidences],
            "fraud": self.fraud.as_dict(),
            "consistency": self.consistency.as_dict(),
        }
