"""Agent formulaire.

Le formulaire est deja structure: l'agent ne fait que le convertir en preuves
avec un identifiant stable et une confiance de 1 (valeur declaree, non
interpretee). Les champs absents ne sont pas inventes: ils sont laisses vides
et l'auditeur de coherence les traitera comme une lacune.
"""

from ..ingest import ClaimInput
from ..models import Evidence, EvidenceStore


def run(claim: ClaimInput, store: EvidenceStore) -> list[str]:
    """Ecrit les preuves du formulaire dans le store. Retourne les warnings."""
    warnings: list[str] = []

    store.add(
        Evidence(
            evidence_id="ev-form-incident-date",
            source_type="form",
            source_ref="claim.json#/incident/date",
            claim=f"Le sinistre est declare le {claim.incident['date']}.",
            confidence=1.0,
            attributes={
                "incident_date": claim.incident["date"],
                "declared_at": claim.declared_at,
                "reported_by": claim.reported_by,
            },
        )
    )

    store.add(
        Evidence(
            evidence_id="ev-form-incident-type",
            source_type="form",
            source_ref="claim.json#/incident/type",
            claim=(
                f"Le sinistre declare est de type {claim.incident_type}"
                + (" (type deduit du libelle libre)." if claim.type_inferred else ".")
            ),
            confidence=1.0,
            attributes={
                "incident_type": claim.incident_type,
                "type_inferred": claim.type_inferred,
                "description": claim.description,
            },
        )
    )

    store.add(
        Evidence(
            evidence_id="ev-form-declared-amount",
            source_type="form",
            source_ref="claim.json#/estimated_amount_eur",
            claim=f"Le montant declare par l'assure est de {claim.declared_amount_eur:.0f} EUR.",
            confidence=1.0,
            attributes={"amount_eur": claim.declared_amount_eur},
        )
    )

    if not claim.description:
        warnings.append("description du sinistre absente du formulaire")

    # Les conditions de la police sont une donnee structuree, pas une piece
    # libre: l'arbitre en a besoin sans jamais lire le fichier de police.
    store.add(
        Evidence(
            evidence_id="ev-policy-terms",
            source_type="contract",
            source_ref="policies.json#" + claim.policy_id,
            claim=(
                f"La police {claim.policy_id} couvre {', '.join(claim.coverage)} "
                f"du {claim.policy['effective_from']} au {claim.policy['effective_to']}, "
                f"franchise {claim.deductible_eur:.0f} EUR."
            ),
            confidence=1.0,
            attributes={
                "policy_id": claim.policy_id,
                "coverage": claim.coverage,
                "deductible_eur": claim.deductible_eur,
                "effective_from": str(claim.policy["effective_from"]),
                "effective_to": str(claim.policy["effective_to"]),
                "product": str(claim.policy.get("product", "")),
            },
        )
    )

    return warnings
