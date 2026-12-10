"""Magasin de dossiers pour le service HTTP.

Chaque dossier vit dans un repertoire de travail: un `claim.json` (le meme
format que data/sample-claim) et les pieces deposees. Le magasin garde en
memoire l'etat d'avancement et le dernier resultat d'analyse; le disque reste
la source de verite, ce qui permet de relancer une analyse sans perdre les
pieces deja recues.
"""

import json
import re
import shutil
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..ingest import SUPPORTED_EXT, PipelineError, load_claim_folder
from ..models import INVALID_INPUT
from ..orchestrator import RunResult, run as run_claim

STATUSES = ("created", "documents_added", "analyzed", "reviewed")
VERDICTS = ("confirm", "override")
DECISIONS = ("covered", "not_covered", "undetermined")

_CLAIM_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def check_claim_id(claim_id: str) -> str:
    if not _CLAIM_ID.match(claim_id or ""):
        raise PipelineError(
            INVALID_INPUT,
            "claim_id invalide: lettres, chiffres, point, tiret et souligne uniquement (64 caracteres max)",
        )
    return claim_id


def safe_filename(name: str) -> str:
    """Nom de fichier sans chemin, sans accent, sans separateur exotique."""
    base = Path(str(name)).name
    flat = "".join(
        char
        for char in unicodedata.normalize("NFKD", base)
        if unicodedata.category(char) != "Mn"
    )
    flat = re.sub(r"[^A-Za-z0-9._-]+", "-", flat).strip(".-")
    if not flat:
        raise PipelineError(INVALID_INPUT, f"nom de piece inutilisable: {name!r}")
    return flat


@dataclass
class ClaimRecord:
    claim_id: str
    folder: Path
    status: str = "created"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    result: RunResult | None = None
    review: dict | None = None
    documents: list[str] = field(default_factory=list)

    def touch(self) -> None:
        self.updated_at = utc_now()


class ClaimStore:
    """Dossiers en cours, sur disque et en memoire."""

    def __init__(self, root: Path, contract_path: Path, store_schema_path: Path):
        self.root = Path(root)
        self.contract_path = Path(contract_path)
        self.store_schema_path = Path(store_schema_path)
        self.records: dict[str, ClaimRecord] = {}
        self.root.mkdir(parents=True, exist_ok=True)

    # -- creation ---------------------------------------------------------
    def create(self, payload: dict) -> ClaimRecord:
        claim_id = check_claim_id(str(payload.get("claim_id", "")).strip())
        if claim_id in self.records:
            raise PipelineError(INVALID_INPUT, f"dossier deja existant: {claim_id}")
        raw = {key: value for key, value in payload.items() if key != "claim_id"}
        raw["claim_id"] = claim_id
        raw.setdefault("domain", "auto")
        raw.setdefault("declared_at", utc_now())
        raw.setdefault("attachments", [])
        if not isinstance(raw.get("attachments"), list):
            raise PipelineError(INVALID_INPUT, "attachments doit etre une liste")

        folder = self.root / claim_id
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        self._write_claim_json(folder, raw)
        record = ClaimRecord(claim_id=claim_id, folder=folder)
        self.records[claim_id] = record
        return record

    # -- pieces -----------------------------------------------------------
    def add_document(self, claim_id: str, filename: str, content: bytes) -> ClaimRecord:
        record = self.get(claim_id)
        name = safe_filename(filename)
        if Path(name).suffix.lower() not in SUPPORTED_EXT:
            raise PipelineError(
                INVALID_INPUT,
                f"extension non supportee: {Path(name).suffix or 'aucune'}",
                source=name,
            )
        if not content:
            raise PipelineError(INVALID_INPUT, f"piece vide: {name}", source=name)
        (record.folder / name).write_bytes(content)

        raw = self._read_claim_json(record.folder)
        entries = [item for item in raw.get("attachments", []) if self._path_of(item) != name]
        entries.append({"path": name})
        raw["attachments"] = entries
        self._write_claim_json(record.folder, raw)
        record.documents = [self._path_of(item) for item in entries]
        record.status = "documents_added"
        record.touch()
        return record

    # -- analyse ----------------------------------------------------------
    def analyze(self, claim_id: str) -> ClaimRecord:
        record = self.get(claim_id)
        raw = self._read_claim_json(record.folder)
        if not raw.get("attachments"):
            raise PipelineError(INVALID_INPUT, "aucune piece deposee: ajoutez au moins un document")
        claim = load_claim_folder(record.folder)
        record.result = run_claim(
            claim,
            contract_path=self.contract_path,
            store_schema_path=self.store_schema_path,
        )
        record.status = "analyzed"
        record.review = None
        record.touch()
        (record.folder / "result.json").write_text(
            json.dumps(record.result.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return record

    # -- revue humaine ----------------------------------------------------
    def submit_review(self, claim_id: str, payload: dict) -> ClaimRecord:
        record = self.get(claim_id)
        if record.result is None:
            raise PipelineError(INVALID_INPUT, "dossier non analyse: lancez /analyze avant la revue")
        reviewer = str(payload.get("reviewer", "")).strip()
        if not reviewer:
            raise PipelineError(INVALID_INPUT, "reviewer obligatoire")
        verdict = str(payload.get("verdict", "")).strip().lower()
        if verdict not in VERDICTS:
            raise PipelineError(INVALID_INPUT, f"verdict invalide: attendu {VERDICTS}")
        decision = payload.get("decision")
        if verdict == "override":
            if decision not in DECISIONS:
                raise PipelineError(INVALID_INPUT, f"decision invalide: attendu {DECISIONS}")
        record.review = {
            "reviewer": reviewer,
            "verdict": verdict,
            "decision": decision if verdict == "override" else record.result.decision.decision,
            "comment": str(payload.get("comment", "")),
            "reviewed_at": utc_now(),
            "machine_decision": record.result.decision.decision,
            "machine_route": record.result.decision.route,
        }
        record.status = "reviewed"
        record.touch()
        return record

    # -- lecture ----------------------------------------------------------
    def get(self, claim_id: str) -> ClaimRecord:
        record = self.records.get(claim_id)
        if record is None:
            raise KeyError(claim_id)
        return record

    def exists(self, claim_id: str) -> bool:
        return claim_id in self.records

    # -- interne ----------------------------------------------------------
    @staticmethod
    def _path_of(item) -> str:
        return str(item.get("path", "")) if isinstance(item, dict) else str(item)

    @staticmethod
    def _read_claim_json(folder: Path) -> dict:
        return json.loads((folder / "claim.json").read_text(encoding="utf-8"))

    @staticmethod
    def _write_claim_json(folder: Path, raw: dict) -> None:
        (folder / "claim.json").write_text(
            json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8"
        )
