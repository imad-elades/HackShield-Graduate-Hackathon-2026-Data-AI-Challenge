"""Historique des dossiers deja traites.

Sert uniquement a la detection de doublons (meme police, meme date de sinistre,
meme montant). Le fichier est local et ne contient aucune donnee personnelle.
"""

import json
from pathlib import Path

from .ingest import ClaimInput


def signature(claim: ClaimInput) -> str:
    return f"{claim.policy_id}|{claim.incident['date']}|{round(claim.declared_amount_eur)}"


class ClaimHistory:
    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None
        self.entries: dict[str, str] = {}
        if self.path and self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.entries = {}

    def find(self, claim: ClaimInput) -> str:
        return self.entries.get(signature(claim), "")

    def record(self, claim: ClaimInput) -> None:
        if self.path is None:
            return
        key = signature(claim)
        if key in self.entries:
            return
        self.entries[key] = claim.claim_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, indent=2, sort_keys=True), encoding="utf-8")
