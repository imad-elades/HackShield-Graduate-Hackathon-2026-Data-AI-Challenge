"""Auditeur de coherence.

Il lit l'EvidenceStore complet et rend un statut:
- consistent: aucun ecart;
- ambiguous: une piece manque ou un ecart faible subsiste;
- inconsistent: au moins une contradiction materielle.
"""

from . import checks
from .ingest import ClaimInput
from .models import ConsistencyReport, EvidenceStore


def run(claim: ClaimInput, store: EvidenceStore, issues: list[dict]) -> ConsistencyReport:
    severities = {issue["severity"] for issue in issues}
    if checks.MAJOR in severities:
        status = "inconsistent"
    elif checks.BLOCKING in severities or checks.MINOR in severities:
        status = "ambiguous"
    else:
        status = "consistent"

    window = checks.policy_window(store, claim)
    details = list(issues)
    if window is not None:
        details.append(window)

    report = ConsistencyReport(
        status=status,
        issues=[issue["label"] for issue in details],
        details=details,
    )
    store.consistency = report
    return report
