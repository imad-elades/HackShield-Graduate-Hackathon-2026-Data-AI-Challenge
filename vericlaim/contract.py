"""Raisonneur de contrat.

Le contrat synthetique ne compte que cinq clauses. Une recherche vectorielle
n'apporterait rien a cette echelle: la selection des clauses est pilotee par
des regles de garantie explicites (matrice type de sinistre -> clause), et une
recherche lexicale BM25 vient verifier que la clause retenue est bien celle
que le vocabulaire du dossier designe. Un ecart entre les deux est journalise
dans les attributs de la preuve, ce qui rend la selection auditable.
"""

import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import checks
from .ingest import ClaimInput
from .models import Evidence, EvidenceStore

CLAUSE_HEADER = re.compile(r"^##\s*Clause\s+(C-\d+)\s*-\s*(.+)$", re.IGNORECASE)
TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS = {
    "the", "a", "an", "of", "is", "are", "and", "or", "to", "in", "on", "for", "with",
    "de", "la", "le", "les", "des", "du", "un", "une", "et", "ou", "au", "aux", "en",
    "est", "sont", "par", "sur", "dans", "pour", "que", "qui", "ne", "pas", "se",
}

COVERAGE_LINE = {
    "collision": "collision_damage",
    "theft": "theft",
    "glass": "glass",
    "mechanical_failure": None,
    "fire": None,
    "vandalism": None,
    "weather": None,
    "other": None,
}


def tokenize(text: str) -> list[str]:
    flat = "".join(
        char for char in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(char) != "Mn"
    )
    return [token for token in TOKEN_RE.findall(flat) if token not in STOPWORDS and len(token) > 1]


@dataclass
class Clause:
    clause_id: str
    title: str
    text: str
    tokens: list[str] = field(default_factory=list)


class Contract:
    def __init__(self, clauses: list[Clause], source: str = ""):
        self.clauses = clauses
        self.source = source
        self.by_id = {clause.clause_id: clause for clause in clauses}

    @classmethod
    def load(cls, path: str | Path) -> "Contract":
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        clauses: list[Clause] = []
        current: Clause | None = None
        body: list[str] = []

        for line in text.splitlines():
            match = CLAUSE_HEADER.match(line.strip())
            if match:
                if current is not None:
                    current.text = " ".join(body).strip()
                    current.tokens = tokenize(current.title + " " + current.text)
                    clauses.append(current)
                current = Clause(clause_id=match.group(1).upper(), title=match.group(2).strip(), text="")
                body = []
            elif current is not None:
                body.append(line.strip())

        if current is not None:
            current.text = " ".join(body).strip()
            current.tokens = tokenize(current.title + " " + current.text)
            clauses.append(current)

        if not clauses:
            raise ValueError(f"aucune clause reconnue dans {path}")
        return cls(clauses, source=str(path))

    def ids(self) -> list[str]:
        return [clause.clause_id for clause in self.clauses]

    def clause(self, clause_id: str) -> Clause | None:
        return self.by_id.get(clause_id.upper())

    def search(self, query: str, limit: int = 3) -> list[tuple[Clause, float]]:
        """BM25 sur les sections du contrat."""
        terms = tokenize(query)
        if not terms or not self.clauses:
            return []
        total = len(self.clauses)
        lengths = [len(clause.tokens) or 1 for clause in self.clauses]
        average = sum(lengths) / total
        scores: list[tuple[Clause, float]] = []
        k1, b = 1.5, 0.75

        for clause, length in zip(self.clauses, lengths):
            score = 0.0
            for term in terms:
                frequency = clause.tokens.count(term)
                if not frequency:
                    continue
                containing = sum(1 for other in self.clauses if term in other.tokens)
                idf = math.log(1 + (total - containing + 0.5) / (containing + 0.5))
                denominator = frequency + k1 * (1 - b + b * length / average)
                score += idf * frequency * (k1 + 1) / denominator
            if score > 0:
                scores.append((clause, round(score, 3)))
        scores.sort(key=lambda item: (-item[1], item[0].clause_id))
        return scores[:limit]


def required_clauses(claim: ClaimInput, store: EvidenceStore, issues: list[dict]) -> list[str]:
    """Matrice de garantie: quelles clauses doivent etre citees."""
    selected: list[str] = []
    incident = claim.incident_type
    codes = {issue["code"] for issue in issues}
    declined = incident == "mechanical_failure" or checks.policy_window(store, claim) is not None

    if incident == "collision":
        selected.append("C-01")
    if incident == "mechanical_failure":
        selected.append("C-02")
    if checks.policy_window(store, claim) is not None:
        selected.append("C-01")
    # Une piece manquante n'appelle la clause C-03 que si le dossier n'est pas
    # deja tranche sur la couverture: inutile d'exiger des preuves pour un
    # sinistre exclu.
    if ("missing_repair_estimate" in codes or "missing_damage_image" in codes) and not declined:
        selected.append("C-03")
    if codes & {"amount_gap", "estimate_before_incident", "declaration_before_incident"}:
        if any(issue["severity"] == checks.MAJOR for issue in issues):
            selected.append("C-04")

    ordered: list[str] = []
    for clause_id in selected:
        if clause_id not in ordered:
            ordered.append(clause_id)
    return ordered


def build_query(claim: ClaimInput, store: EvidenceStore) -> str:
    parts = [claim.description, claim.incident_type]
    for evidence in store.evidences:
        parts.append(evidence.claim)
    return " ".join(part for part in parts if part)


def run(claim: ClaimInput, store: EvidenceStore, contract: Contract, issues: list[dict]) -> list[str]:
    """Ecrit les preuves de clauses dans le store. Retourne les warnings."""
    warnings: list[str] = []
    query = build_query(claim, store)
    ranked = contract.search(query, limit=3)
    rank_of = {clause.clause_id: (position + 1, score) for position, (clause, score) in enumerate(ranked)}

    for clause_id in required_clauses(claim, store, issues):
        clause = contract.clause(clause_id)
        if clause is None:
            warnings.append(f"clause {clause_id} absente du contrat fourni")
            continue
        rank, score = rank_of.get(clause.clause_id, (0, 0.0))
        if rank == 0:
            warnings.append(f"clause {clause.clause_id} retenue par les regles mais absente du top BM25")
        store.add(
            Evidence(
                evidence_id=f"ev-clause-{clause.clause_id.lower()}",
                source_type="contract",
                source_ref=f"{Path(contract.source).name}#{clause.clause_id}",
                claim=f"{clause.clause_id} - {clause.title}: {clause.text}",
                confidence=0.98,
                attributes={
                    "clause_id": clause.clause_id,
                    "title": clause.title,
                    "bm25_rank": rank,
                    "bm25_score": score,
                    "selection": "regle" if rank else "regle-hors-top",
                },
            )
        )
    return warnings
