"""Orchestrateur deterministe.

Le coordinateur est du code: l'ordre des etapes, les etats d'erreur et les
reprises sont fixes. Un specialiste qui echoue n'interrompt pas la chaine: son
erreur est enregistree, le dossier continue avec les preuves disponibles, et
l'arbitre voit explicitement la lacune.
"""

import time
from dataclasses import dataclass, field
from pathlib import Path

from . import checks, consistency, contract as contract_module, fraud, letter, schema
from .agents import detector_agent, document_agent, form_agent, image_agent
from .arbiter import Decision, check_support, decide, strip_invalid, validate_citations
from .history import ClaimHistory
from .ingest import ClaimInput
from .models import CITATION_INVALID, EvidenceStore, PipelineError

DEFAULT_CONTRACT = Path(__file__).resolve().parent.parent / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"


@dataclass
class StepResult:
    name: str
    status: str
    duration_ms: float
    detail: str = ""
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "duration_ms": round(self.duration_ms, 2),
            "detail": self.detail,
            "warnings": list(self.warnings),
        }


@dataclass
class RunResult:
    claim_id: str
    store: EvidenceStore
    decision: Decision
    letter_text: str
    steps: list[StepResult]
    errors: list[dict]
    schema_errors: list[str]
    history_duplicate: str = ""

    @property
    def duration_ms(self) -> float:
        return round(sum(step.duration_ms for step in self.steps), 2)

    def as_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "decision": self.decision.as_dict(),
            "evidence_store": self.store.as_dict(),
            "letter": self.letter_text,
            "steps": [step.as_dict() for step in self.steps],
            "errors": list(self.errors),
            "schema_errors": list(self.schema_errors),
            "duration_ms": self.duration_ms,
        }


def _timed(steps: list[StepResult], name: str):
    class Timer:
        def __init__(self):
            self.start = time.perf_counter()
            self.warnings: list[str] = []
            self.detail = ""
            self.status = "ok"

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            duration = (time.perf_counter() - self.start) * 1000
            if exc_type is not None:
                self.status = "error"
                self.detail = str(exc)
            steps.append(StepResult(name, self.status, duration, self.detail, self.warnings))
            return False

    return Timer()


def run(
    claim: ClaimInput,
    contract_path: str | Path | None = None,
    store_schema_path: str | Path | None = None,
    history: ClaimHistory | None = None,
    faults: dict | None = None,
    disable: tuple[str, ...] = (),
) -> RunResult:
    steps: list[StepResult] = []
    errors: list[dict] = []
    store = EvidenceStore(claim_id=claim.claim_id, domain=claim.domain)
    contract_path = Path(contract_path) if contract_path else DEFAULT_CONTRACT
    contract = contract_module.Contract.load(contract_path)

    def record(step: str, exc: PipelineError) -> None:
        errors.append({"step": step, **exc.as_dict()})

    with _timed(steps, "form") as timer:
        try:
            timer.warnings = form_agent.run(claim, store)
        except PipelineError as exc:
            record("form", exc)
            raise

    with _timed(steps, "document") as timer:
        if "document" in disable:
            timer.status = "desactive"
        else:
            try:
                timer.warnings = document_agent.run(claim, store)
            except PipelineError as exc:
                record("document", exc)

    with _timed(steps, "image") as timer:
        if "image" in disable:
            timer.status = "desactive"
        else:
            try:
                timer.warnings = image_agent.run(claim, store)
            except PipelineError as exc:
                record("image", exc)

    vision_flags: list[str] = []
    with _timed(steps, "detecteur") as timer:
        if not detector_agent.is_enabled():
            timer.status = "desactive"
            timer.detail = "detecteur eteint (VERICLAIM_DETECTOR=1 pour l'activer)"
        else:
            try:
                timer.warnings, vision_flags = detector_agent.run(claim, store)
                timer.detail = (
                    f"{len(vision_flags)} desaccord(s) avec la segmentation"
                    if vision_flags
                    else "aucun desaccord avec la segmentation"
                )
            except PipelineError as exc:
                record("detecteur", exc)

    with _timed(steps, "consistency") as timer:
        if "consistency" in disable:
            issues = []
            store.consistency = consistency.ConsistencyReport()
            timer.status = "desactive"
            timer.detail = "auditeur desactive"
        else:
            issues = checks.all_issues(store, claim)
            report = consistency.run(claim, store, issues)
            timer.detail = f"statut {report.status}, {len(report.issues)} ecart(s)"

    with _timed(steps, "contract") as timer:
        try:
            timer.warnings = contract_module.run(claim, store, contract, issues)
        except PipelineError as exc:
            record("contract", exc)

    with _timed(steps, "fraud") as timer:
        duplicate = history.find(claim) if history is not None else ""
        store.fraud = fraud.assess(claim, store, issues, duplicate_of=duplicate)
        timer.detail = f"score {store.fraud.score:.2f} ({store.fraud.level})"

    citation_errors: list[str] = []
    with _timed(steps, "arbiter") as timer:
        decision = decide(store, contract.ids(), faults=faults)
        citation_errors = validate_citations(decision, store, contract.ids())
        if citation_errors:
            decision = decide(store, contract.ids(), faults=faults, sanitize=True)
            decision = strip_invalid(decision, store, contract.ids())
            citation_errors = validate_citations(decision, store, contract.ids())
        if not citation_errors:
            citation_errors = check_support(decision, store)
        if citation_errors:
            decision.route = "human_review"
            decision.needs_human_review = True
            decision.explanation += (
                " Sortie rejetee apres reprise: citation invalide, dossier transmis en revue humaine."
            )
            record(
                "arbiter",
                PipelineError(CITATION_INVALID, "; ".join(citation_errors), source="arbiter"),
            )
            timer.status = "error"
            timer.detail = "citation invalide apres reprise"
        else:
            timer.detail = f"{decision.decision} / {decision.route}"

    if vision_flags:
        decision.route = "human_review"
        decision.needs_human_review = True
        decision.flags = list(decision.flags) + vision_flags
        decision.explanation += (
            " Detecteur d'images pre-entraine en desaccord avec la segmentation: "
            "le dossier part en revue humaine, il ne peut pas etre approuve automatiquement."
        )

    with _timed(steps, "letter") as timer:
        letter_text = letter.render(claim, store, decision)
        timer.detail = f"{len(letter_text)} caracteres"

    schema_errors: list[str] = []
    if store_schema_path:
        try:
            schema.validate_store(store.as_dict(), schema.load_contract(store_schema_path))
        except Exception as exc:  # SchemaError ou fichier absent
            schema_errors.append(str(exc))

    if history is not None:
        history.record(claim)

    return RunResult(
        claim_id=claim.claim_id,
        store=store,
        decision=decision,
        letter_text=letter_text,
        steps=steps,
        errors=errors,
        schema_errors=schema_errors,
        history_duplicate=history.find(claim) if history is not None else "",
    )
