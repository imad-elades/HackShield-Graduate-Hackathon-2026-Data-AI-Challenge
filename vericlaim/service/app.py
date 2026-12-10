"""Service HTTP VeriClaim (FastAPI).

Enveloppe fine autour du coeur deterministe: le service ne decide rien, il
depose les pieces, lance la chaine existante (`orchestrator.run`) et rend le
resultat. Aucun appel reseau, aucun modele: la decision reste reproductible a
partir des pieces et du contrat.

    pip install -r requirements-api.txt
    uvicorn vericlaim.service.app:app --port 8000
    # ou
    python -m vericlaim.service --port 8000

Les sept routes de l'enonce:

    POST /claims                      creer un dossier
    POST /claims/{id}/documents       deposer une ou plusieurs pieces
    POST /claims/{id}/analyze         lancer la chaine complete
    GET  /claims/{id}                 etat du dossier
    GET  /claims/{id}/evidence        EvidenceStore complet
    GET  /claims/{id}/decision        decision, lettre, revue humaine
    POST /claims/{id}/review          enregistrer la revue humaine
"""

from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from .. import __version__
from ..ingest import PipelineError
from ..models import INVALID_INPUT
from .store import ClaimStore

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONTRACT = ROOT / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
DEFAULT_SCHEMA = ROOT / "contracts" / "evidence-store.schema.json"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _claim_payload(record) -> dict:
    return {
        "claim_id": record.claim_id,
        "status": record.status,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "documents": list(record.documents),
        "analyzed": record.result is not None,
        "review": record.review,
    }


def _decision_payload(record) -> dict:
    decision = record.result.decision.as_dict()
    final = decision["decision"]
    source = "machine"
    if record.review is not None:
        final = record.review["decision"]
        source = "human"
    return {
        "claim_id": record.claim_id,
        "machine": decision,
        "human_review": record.review,
        "final_decision": final,
        "final_source": source,
        "letter": record.result.letter_text,
    }


def create_app(workdir: Path | None = None, contract_path: Path | None = None,
               store_schema_path: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="VeriClaim API",
        version=__version__,
        description="Tri et arbitrage de sinistres automobiles. Coeur deterministe, aucune IA generative.",
    )
    app.state.store = ClaimStore(
        root=Path(workdir or ROOT / "results" / "service"),
        contract_path=Path(contract_path or DEFAULT_CONTRACT),
        store_schema_path=Path(store_schema_path or DEFAULT_SCHEMA),
    )

    @app.exception_handler(PipelineError)
    async def _pipeline_error(request: Request, exc: PipelineError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": exc.state, "detail": exc.detail, "source": exc.source},
        )

    def store(request: Request) -> ClaimStore:
        return request.app.state.store

    def record_or_404(request: Request, claim_id: str):
        try:
            return store(request).get(claim_id)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"dossier inconnu: {claim_id}") from None

    @app.get("/health")
    def health(request: Request) -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "claims": len(store(request).records),
        }

    @app.post("/claims", status_code=201)
    def create_claim(request: Request, payload: dict = Body(...)) -> dict:
        return _claim_payload(store(request).create(payload))

    @app.post("/claims/{claim_id}/documents", status_code=201)
    async def add_documents(request: Request, claim_id: str, files: list[UploadFile] = File(...)) -> dict:
        record_or_404(request, claim_id)
        added: list[str] = []
        for upload in files:
            content = await upload.read()
            if len(content) > MAX_UPLOAD_BYTES:
                raise PipelineError(
                    INVALID_INPUT,
                    f"piece trop volumineuse: {upload.filename} ({len(content)} octets, max {MAX_UPLOAD_BYTES})",
                )
            record = store(request).add_document(claim_id, upload.filename or "piece", content)
            added.append(record.documents[-1])
        return {"claim_id": claim_id, "added": added, "status": store(request).get(claim_id).status}

    @app.post("/claims/{claim_id}/analyze")
    def analyze_claim(request: Request, claim_id: str) -> dict:
        record_or_404(request, claim_id)
        record = store(request).analyze(claim_id)
        return {
            "claim_id": claim_id,
            "status": record.status,
            "decision": record.result.decision.as_dict(),
            "steps": [step.as_dict() for step in record.result.steps],
            "errors": list(record.result.errors),
            "schema_errors": list(record.result.schema_errors),
            "duration_ms": record.result.duration_ms,
        }

    @app.get("/claims/{claim_id}")
    def get_claim(request: Request, claim_id: str) -> dict:
        return _claim_payload(record_or_404(request, claim_id))

    @app.get("/claims/{claim_id}/evidence")
    def get_evidence(request: Request, claim_id: str) -> dict:
        record = record_or_404(request, claim_id)
        if record.result is None:
            raise HTTPException(status_code=409, detail="dossier non analyse: lancez /analyze")
        return {
            "claim_id": claim_id,
            "evidence_store": record.result.store.as_dict(),
            "schema_errors": list(record.result.schema_errors),
        }

    @app.get("/claims/{claim_id}/decision")
    def get_decision(request: Request, claim_id: str) -> dict:
        record = record_or_404(request, claim_id)
        if record.result is None:
            raise HTTPException(status_code=409, detail="dossier non analyse: lancez /analyze")
        return _decision_payload(record)

    @app.post("/claims/{claim_id}/review", status_code=201)
    def submit_review(request: Request, claim_id: str, payload: dict = Body(...)) -> dict:
        record_or_404(request, claim_id)
        record = store(request).submit_review(claim_id, payload)
        return _decision_payload(record)

    return app


app = create_app()
