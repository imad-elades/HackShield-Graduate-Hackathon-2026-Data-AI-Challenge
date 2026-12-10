"""Serveur web local autonome pour l'interface HTML de test VeriClaim.

Lance une interface web sans dependance externe sur http://127.0.0.1:8000
en appelant directement le coeur deterministe vericlaim.orchestrator.run.
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UI_DIR = Path(__file__).resolve().parent
REPO_DIR = UI_DIR.parent

if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from vericlaim.ingest import load_claim_folder, load_dataset_claim  # noqa: E402
from vericlaim.models import PipelineError  # noqa: E402
from vericlaim.orchestrator import run as run_claim  # noqa: E402

DATASET_DIR = REPO_DIR / "data" / "synthetic-dataset"
SAMPLE_DIR = REPO_DIR / "data" / "sample-claim"
CONTRACT_PATH = DATASET_DIR / "contracts" / "auto-policy-synthetic.md"
SCHEMA_PATH = REPO_DIR / "contracts" / "evidence-store.schema.json"


def list_presets() -> dict:
    """Retourne les dossiers synthetiques disponibles et les SVG de demonstration."""
    claims_raw = json.loads((DATASET_DIR / "claims.json").read_text(encoding="utf-8"))
    presets = []
    for raw in claims_raw:
        cid = raw.get("claim_id", "")
        inc = raw.get("incident") or {}
        presets.append(
            {
                "id": cid,
                "label": cid,
                "source": "dataset",
                "type": inc.get("type", ""),
                "amount": raw.get("estimated_amount_eur", inc.get("estimated_amount_eur")),
                "description": inc.get("description", ""),
            }
        )
    sample_raw = json.loads((SAMPLE_DIR / "claim.json").read_text(encoding="utf-8"))
    sample_inc = sample_raw.get("incident") or {}
    presets.append(
        {
            "id": "sample-claim",
            "label": f"{sample_raw.get('claim_id', 'CLM-DEMO-001')} (sample-claim)",
            "source": "folder",
            "type": sample_inc.get("type", "collision (infere)"),
            "amount": sample_inc.get("estimated_amount_eur"),
            "description": sample_inc.get("description", ""),
        }
    )
    sample_images = sorted(p.name for p in SAMPLE_DIR.glob("*.svg"))
    return {"presets": presets, "sample_images": sample_images}


def _summarize_claim(claim) -> dict:
    return {
        "claim_id": claim.claim_id,
        "policy_id": claim.policy_id,
        "coverage": claim.coverage,
        "deductible_eur": claim.deductible_eur,
        "incident_date": claim.incident.get("date", ""),
        "incident_type": claim.incident_type,
        "declared_amount_eur": claim.declared_amount_eur,
        "description": claim.description,
        "attachments": [att.name for att in claim.attachments],
    }


def analyze_preset(preset_id: str) -> dict:
    """Execute la chaine VeriClaim sur un dossier officiel ou sample-claim."""
    if preset_id == "sample-claim":
        claim = load_claim_folder(SAMPLE_DIR)
    else:
        claim = load_dataset_claim(DATASET_DIR, preset_id)
    result = run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH)
    payload = result.as_dict()
    payload["input_summary"] = _summarize_claim(claim)
    return payload


def analyze_custom(body: dict) -> dict:
    """Construit un dossier temporaire a partir du formulaire web et lance l'analyse."""
    with tempfile.TemporaryDirectory(prefix="vericlaim-ui-") as tmp:
        folder = Path(tmp)
        attachments: list[dict] = []

        estimate_text = str(body.get("estimate_text") or "").strip()
        if estimate_text:
            (folder / "repair-estimate.txt").write_text(estimate_text, encoding="utf-8")
            attachments.append({"type": "pdf", "path": "repair-estimate.txt"})

        sample_image = str(body.get("sample_image") or "").strip()
        if sample_image:
            src_img = (SAMPLE_DIR / Path(sample_image).name).resolve()
            if src_img.parent == SAMPLE_DIR.resolve() and src_img.is_file():
                shutil.copy2(src_img, folder / src_img.name)
                attachments.append({"type": "image", "path": src_img.name})

        for idx, item in enumerate(body.get("uploaded_images") or [], start=1):
            raw_name = Path(str(item.get("name") or f"image-{idx}.png")).name
            data_b64 = str(item.get("data_base64") or "")
            if "," in data_b64:
                data_b64 = data_b64.split(",", 1)[1]
            if not data_b64:
                continue
            (folder / raw_name).write_bytes(base64.b64decode(data_b64))
            attachments.append({"type": "image", "path": raw_name})

        coverage_raw = body.get("coverage") or ["collision_damage"]
        if isinstance(coverage_raw, str):
            coverage = [c.strip() for c in coverage_raw.split(",") if c.strip()]
        else:
            coverage = [str(c).strip() for c in coverage_raw if str(c).strip()]

        claim_payload = {
            "claim_id": str(body.get("claim_id") or "CLM-CUSTOM-001").strip(),
            "domain": "auto",
            "declared_at": str(body.get("declared_at") or "").strip(),
            "incident": {
                "date": str(body.get("incident_date") or "").strip(),
                "type": str(body.get("incident_type") or "").strip(),
                "location": str(body.get("location") or "Non precise").strip(),
                "description": str(body.get("description") or "").strip(),
                "estimated_amount_eur": float(body.get("declared_amount_eur") or 0),
            },
            "policy": {
                "policy_id": str(body.get("policy_id") or "POL-CUSTOM-001").strip(),
                "coverage": coverage,
                "deductible_eur": float(body.get("deductible_eur") or 0),
                "effective_from": str(body.get("effective_from") or "").strip(),
                "effective_to": str(body.get("effective_to") or "").strip(),
            },
            "attachments": attachments,
        }
        (folder / "claim.json").write_text(
            json.dumps(claim_payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        claim = load_claim_folder(folder)
        result = run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH)
        payload = result.as_dict()
        payload["input_summary"] = _summarize_claim(claim)
        return payload


class UIHandler(BaseHTTPRequestHandler):
    """Gestionnaire HTTP minimal servant index.html et les routes JSON locales."""

    def log_message(self, fmt: str, *args) -> None:
        return

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_html(self, status: int, html: str) -> None:
        data = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html", "/docs"):
            html = (UI_DIR / "index.html").read_text(encoding="utf-8")
            self._send_html(200, html)
            return
        if path == "/api/presets":
            self._send_json(200, list_presets())
            return
        if path == "/health":
            self._send_json(200, {"status": "ok", "ui": True})
            return
        self._send_json(404, {"error": "route inconnue"})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", 0) or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._send_json(400, {"error": "JSON invalide"})
            return

        try:
            if path == "/api/analyze-preset":
                preset_id = str(body.get("preset") or "CLM-SYN-001")
                self._send_json(200, analyze_preset(preset_id))
                return
            if path == "/api/analyze-custom":
                self._send_json(200, analyze_custom(body))
                return
        except PipelineError as exc:
            self._send_json(422, {"error": exc.state, "detail": exc.detail})
            return
        except Exception as exc:
            self._send_json(500, {"error": "internal_error", "detail": str(exc)})
            return

        self._send_json(404, {"error": "route inconnue"})


def main() -> None:
    parser = argparse.ArgumentParser(description="Interface HTML locale de test VeriClaim")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    httpd = ThreadingHTTPServer((args.host, args.port), UIHandler)
    print(f"VeriClaim UI disponible sur http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
