"""Controles de coherence, partages par l'auditeur et le raisonneur de contrat.

Chaque controle retourne un dict {code, severity, label, evidence_ids}:
- severity "major": contradiction materielle entre deux pieces;
- severity "minor": ecart faible, consigne mais non bloquant;
- severity "blocking": piece indispensable absente ou inutilisable.
"""

from datetime import date

from .ingest import ClaimInput, parse_date
from .models import EvidenceStore

MAJOR = "major"
MINOR = "minor"
BLOCKING = "blocking"

ZONE_WORDS = (
    ("lateral", ("lateral", "cote", "porte", "aile")),
    ("front", ("avant", "front", "pare-chocs", "face")),
    ("rear", ("arriere", "rear", "coffre")),
)
SEVERITY_WORDS = (
    ("severe", ("major", "severe", "grave", "important", "total", "important")),
    ("minor", ("minor", "leger", "petit", "superficiel")),
)


def _issue(code: str, severity: str, label: str, evidence_ids: list[str]) -> dict:
    return {"code": code, "severity": severity, "label": label, "evidence_ids": list(evidence_ids)}


def amount_evidence(store: EvidenceStore) -> list:
    return [item for item in store.evidences if item.evidence_id.startswith("ev-doc-") and item.evidence_id.endswith("-amount")]


def date_evidence(store: EvidenceStore) -> list:
    return [item for item in store.evidences if item.evidence_id.startswith("ev-doc-") and item.evidence_id.endswith("-date")]


def image_evidence(store: EvidenceStore) -> list:
    return store.by_type("image")


def usable_image(store: EvidenceStore) -> list:
    return [item for item in image_evidence(store) if item.attributes.get("severity") != "none"]


def check_evidence_gaps(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    issues: list[dict] = []
    if not amount_evidence(store):
        issues.append(
            _issue(
                "missing_repair_estimate",
                BLOCKING,
                "Aucun devis de reparation exploitable: le montant du dommage n'est pas etabli.",
                ["ev-form-declared-amount"],
            )
        )
    if not usable_image(store):
        issues.append(
            _issue(
                "missing_damage_image",
                BLOCKING,
                "Aucune image montrant un dommage exploitable.",
                ["ev-form-incident-type"],
            )
        )
    return issues


def check_amount(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    amounts = amount_evidence(store)
    if not amounts:
        return []
    estimate = float(amounts[0].attributes.get("amount_eur", 0))
    if estimate <= 0:
        return []
    declared = claim.declared_amount_eur
    ratio = declared / estimate
    ids = ["ev-form-declared-amount", amounts[0].evidence_id]
    if ratio < 1.2:
        return []
    severity = MINOR if ratio < 2.0 else MAJOR
    return [
        _issue(
            "amount_gap",
            severity,
            f"Montant declare {declared:.0f} EUR contre {estimate:.0f} EUR sur le devis (facteur {ratio:.2f}).",
            ids,
        )
    ]


def check_document_dates(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    issues: list[dict] = []
    incident = claim.incident_date
    for item in date_evidence(store):
        try:
            document_date = parse_date(item.attributes.get("document_date", ""))
        except Exception:
            continue
        if document_date < incident:
            issues.append(
                _issue(
                    "estimate_before_incident",
                    MAJOR,
                    f"Le devis est date du {document_date.isoformat()}, avant le sinistre du {incident.isoformat()}.",
                    ["ev-form-incident-date", item.evidence_id],
                )
            )
    return issues


def check_declaration_date(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    if not claim.declared_at:
        return []
    try:
        declared = parse_date(claim.declared_at)
    except Exception:
        return []
    if declared < claim.incident_date:
        return [
            _issue(
                "declaration_before_incident",
                MAJOR,
                f"Declaration enregistree le {declared.isoformat()}, avant le sinistre declare.",
                ["ev-form-incident-date"],
            )
        ]
    return []


def _declared_severity(text: str) -> str:
    flat = text.lower()
    for label, words in SEVERITY_WORDS:
        if any(word in flat for word in words):
            return label
    return ""


def _declared_zone(text: str) -> str:
    flat = text.lower()
    for zone, words in ZONE_WORDS:
        if any(word in flat for word in words):
            return zone
    return ""


def check_severity(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    images = usable_image(store)
    if not images:
        return []
    declared = _declared_severity(claim.description)
    if not declared:
        return []
    observed = str(images[0].attributes.get("severity", ""))
    if declared == "severe" and observed in ("none", "minor", "moderate"):
        return [
            _issue(
                "severity_mismatch",
                MINOR,
                f"Le formulaire annonce un dommage {declared}, l'image montre une gravite {observed}.",
                ["ev-form-incident-type", images[0].evidence_id],
            )
        ]
    if declared == "minor" and observed in ("moderate", "severe"):
        return [
            _issue(
                "severity_mismatch",
                MINOR,
                f"Le formulaire annonce un dommage {declared}, l'image montre une gravite {observed}.",
                ["ev-form-incident-type", images[0].evidence_id],
            )
        ]
    return []


def check_zone(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    images = [item for item in image_evidence(store) if item.attributes.get("view") not in ("", "unknown")]
    if not images:
        return []
    declared = _declared_zone(claim.description)
    if not declared:
        return []
    observed = str(images[0].attributes.get("view", ""))
    if observed != declared:
        return [
            _issue(
                "zone_mismatch",
                MINOR,
                f"Le formulaire decrit une zone {declared}, l'image montre une vue {observed}.",
                ["ev-form-incident-type", images[0].evidence_id],
            )
        ]
    return []


def policy_window(store: EvidenceStore, claim: ClaimInput) -> dict | None:
    """Le sinistre est-il dans la periode de validite de la police ?"""
    policy = store.find("ev-policy-terms")
    if policy is None:
        return None
    try:
        start = parse_date(policy.attributes.get("effective_from", ""))
        end = parse_date(policy.attributes.get("effective_to", ""))
    except Exception:
        return None
    incident = claim.incident_date
    if incident < start or incident > end:
        return _issue(
            "outside_policy_window",
            MAJOR,
            f"Le sinistre du {incident.isoformat()} sort de la periode couverte "
            f"({start.isoformat()} au {end.isoformat()}).",
            ["ev-form-incident-date", "ev-policy-terms"],
        )
    return None


def all_issues(store: EvidenceStore, claim: ClaimInput) -> list[dict]:
    issues: list[dict] = []
    issues.extend(check_evidence_gaps(store, claim))
    issues.extend(check_amount(store, claim))
    issues.extend(check_document_dates(store, claim))
    issues.extend(check_declaration_date(store, claim))
    issues.extend(check_severity(store, claim))
    issues.extend(check_zone(store, claim))
    return issues


def today() -> date:
    return date.today()
