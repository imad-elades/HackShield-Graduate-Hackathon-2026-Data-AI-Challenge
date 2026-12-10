"""API locale minimale (bibliotheque standard uniquement).

    python -m vericlaim.cli serve --port 8000

    curl -s localhost:8000/health
    curl -s -X POST localhost:8000/claims -d '{"claim_id":"CLM-SYN-001"}'
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from .ingest import PipelineError, load_dataset_claim, load_claim_folder
from .orchestrator import run as run_claim

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
SCHEMA = ROOT / "contracts" / "evidence-store.schema.json"

_LOCK = threading.Lock()
_RESULTS: dict[str, dict] = {}


def _make_handler(dataset: Path, out: Path):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"VeriClaim/{__version__}"

        def log_message(self, fmt, *args):  # silence par defaut
            return

        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"status": "ok", "version": __version__, "claims_processed": len(_RESULTS)})
                return
            if self.path.startswith("/claims/"):
                claim_id = self.path.split("/", 2)[2]
                with _LOCK:
                    payload = _RESULTS.get(claim_id)
                if payload is None:
                    self._send(404, {"error": "dossier inconnu", "claim_id": claim_id})
                    return
                self._send(200, payload)
                return
            self._send(404, {"error": "route inconnue"})

        def do_POST(self):
            if self.path != "/claims":
                self._send(404, {"error": "route inconnue"})
                return
            length = int(self.headers.get("Content-Length", 0) or 0)
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                self._send(400, {"error": "corps JSON invalide"})
                return
            try:
                if payload.get("folder"):
                    claim = load_claim_folder(payload["folder"])
                else:
                    claim = load_dataset_claim(dataset, payload.get("claim_id", "CLM-SYN-001"))
            except PipelineError as exc:
                self._send(422, {"error": exc.state, "detail": exc.detail})
                return
            result = run_claim(claim, contract_path=CONTRACT, store_schema_path=SCHEMA)
            body = result.as_dict()
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{claim.claim_id}.json").write_text(
                json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            with _LOCK:
                _RESULTS[claim.claim_id] = body
            self._send(200, {"decision": body["decision"], "evidence_store": body["evidence_store"]})

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8000, dataset: Path | None = None, out: Path | None = None) -> None:
    handler = _make_handler(dataset or (ROOT / "data" / "synthetic-dataset"), out or (ROOT / "results" / "api"))
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"VeriClaim API sur http://{host}:{port} (Ctrl+C pour arreter)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
