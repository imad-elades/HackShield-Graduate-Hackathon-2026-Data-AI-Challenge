"""Tests du service HTTP (optionnel: FastAPI + httpx).

    pip install -r requirements-api.txt
    python -m unittest tests.test_service -v

Le service n'est qu'une enveloppe: ces tests verifient le contrat des routes et
que la decision rendue par HTTP est identique a celle du coeur en ligne de
commande.
"""

import tempfile
import unittest
from pathlib import Path

try:  # le service est une dependance optionnelle
    from fastapi.testclient import TestClient

    HAVE_FASTAPI = True
except Exception:  # pragma: no cover - environnement sans FastAPI
    HAVE_FASTAPI = False

from vericlaim.ingest import load_claim_folder
from vericlaim.orchestrator import run as run_claim

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "sample-claim"
CONTRACT_PATH = ROOT / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
SCHEMA_PATH = ROOT / "contracts" / "evidence-store.schema.json"

CREATE_BODY = {
    "claim_id": "CLM-API-001",
    "domain": "auto",
    "incident": {
        "date": "2026-11-17",
        "location": "Parking public - zone A",
        "description": "Choc lateral gauche lors d'une manoeuvre de stationnement.",
        "estimated_amount_eur": 1850,
    },
    "policy": {
        "policy_id": "POL-SYN-001",
        "coverage": "dommages collision",
        "deductible_eur": 300,
    },
}


@unittest.skipUnless(HAVE_FASTAPI, "FastAPI non installe (pip install -r requirements-api.txt)")
class ServiceTest(unittest.TestCase):
    def setUp(self):
        from vericlaim.service.app import create_app

        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(create_app(workdir=Path(self.tmp.name)))

    def tearDown(self):
        self.tmp.cleanup()

    # -- helpers ----------------------------------------------------------
    def _create(self, body=None):
        response = self.client.post("/claims", json=body or CREATE_BODY)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def _upload_sample_documents(self, claim_id="CLM-API-001"):
        files = []
        for name in ("damage-left-side.svg", "damage-front-bumper.svg", "damage-rear-view.svg", "repair-estimate.txt"):
            files.append(("files", (name, (SAMPLE / name).read_bytes(), "application/octet-stream")))
        response = self.client.post(f"/claims/{claim_id}/documents", files=files)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    # -- routes -----------------------------------------------------------
    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_full_chain_sept_routes(self):
        created = self._create()
        self.assertEqual(created["status"], "created")
        self.assertFalse(created["analyzed"])

        uploaded = self._upload_sample_documents()
        self.assertEqual(uploaded["status"], "documents_added")
        self.assertEqual(len(uploaded["added"]), 4)

        analyzed = self.client.post("/claims/CLM-API-001/analyze")
        self.assertEqual(analyzed.status_code, 200, analyzed.text)
        body = analyzed.json()
        self.assertEqual(body["decision"]["decision"], "covered")
        self.assertEqual(body["status"], "analyzed")
        self.assertTrue(body["steps"])

        claim = self.client.get("/claims/CLM-API-001").json()
        self.assertEqual(claim["status"], "analyzed")
        self.assertTrue(claim["analyzed"])

        evidence = self.client.get("/claims/CLM-API-001/evidence")
        self.assertEqual(evidence.status_code, 200)
        self.assertIn("evidences", evidence.json()["evidence_store"])

        decision = self.client.get("/claims/CLM-API-001/decision")
        self.assertEqual(decision.status_code, 200)
        payload = decision.json()
        self.assertEqual(payload["final_source"], "machine")
        self.assertEqual(payload["final_decision"], payload["machine"]["decision"])
        self.assertIn("Madame, Monsieur", payload["letter"])

        reviewed = self.client.post(
            "/claims/CLM-API-001/review",
            json={"reviewer": "gestionnaire.test", "verdict": "confirm", "comment": "Pieces coherentes."},
        )
        self.assertEqual(reviewed.status_code, 201, reviewed.text)
        review_payload = reviewed.json()
        self.assertEqual(review_payload["final_source"], "human")
        self.assertEqual(review_payload["final_decision"], review_payload["machine"]["decision"])
        self.assertEqual(review_payload["human_review"]["reviewer"], "gestionnaire.test")

    def test_decision_identiques_au_coeur(self):
        """La route /analyze rend exactement la decision de l'orchestrateur."""
        self._create()
        self._upload_sample_documents()
        via_api = self.client.post("/claims/CLM-API-001/analyze").json()["decision"]
        direct = run_claim(
            load_claim_folder(SAMPLE),
            contract_path=CONTRACT_PATH,
            store_schema_path=SCHEMA_PATH,
        ).decision.as_dict()
        for key in ("decision", "route", "eligible_amount_eur", "citations", "confidence", "needs_human_review"):
            self.assertEqual(via_api[key], direct[key], key)

    def test_analyse_deux_fois_meme_resultat(self):
        self._create()
        self._upload_sample_documents()
        first = self.client.post("/claims/CLM-API-001/analyze").json()["decision"]
        second = self.client.post("/claims/CLM-API-001/analyze").json()["decision"]
        self.assertEqual(first, second)

    def test_revue_override_garde_la_decision_machine(self):
        self._create()
        self._upload_sample_documents()
        self.client.post("/claims/CLM-API-001/analyze")
        response = self.client.post(
            "/claims/CLM-API-001/review",
            json={
                "reviewer": "gestionnaire.test",
                "verdict": "override",
                "decision": "undetermined",
                "comment": "Expertise complementaire demandee.",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        payload = response.json()
        self.assertEqual(payload["final_decision"], "undetermined")
        self.assertEqual(payload["final_source"], "human")
        self.assertEqual(payload["machine"]["decision"], "covered")

    # -- erreurs ----------------------------------------------------------
    def test_dossier_inconnu_404(self):
        for path in ("/claims/CLM-INCONNU", "/claims/CLM-INCONNU/evidence", "/claims/CLM-INCONNU/decision"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        self.assertEqual(self.client.post("/claims/CLM-INCONNU/analyze").status_code, 404)

    def test_analyse_sans_piece_422(self):
        self._create()
        response = self.client.post("/claims/CLM-API-001/analyze")
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIn("aucune piece", response.json()["detail"])

    def test_preuves_avant_analyse_409(self):
        self._create()
        self.assertEqual(self.client.get("/claims/CLM-API-001/evidence").status_code, 409)
        self.assertEqual(self.client.get("/claims/CLM-API-001/decision").status_code, 409)

    def test_claim_id_invalide_422(self):
        response = self.client.post("/claims", json=dict(CREATE_BODY, claim_id="../evasion"))
        self.assertEqual(response.status_code, 422, response.text)

    def test_extension_refusee_422(self):
        self._create()
        response = self.client.post(
            "/claims/CLM-API-001/documents",
            files=[("files", ("charge.exe", b"MZ...", "application/octet-stream"))],
        )
        self.assertEqual(response.status_code, 422, response.text)

    def test_revue_sans_analyse_422(self):
        self._create()
        response = self.client.post(
            "/claims/CLM-API-001/review", json={"reviewer": "x", "verdict": "confirm"}
        )
        self.assertEqual(response.status_code, 422, response.text)

    def test_revue_invalide_422(self):
        self._create()
        self._upload_sample_documents()
        self.client.post("/claims/CLM-API-001/analyze")
        missing_reviewer = self.client.post(
            "/claims/CLM-API-001/review", json={"verdict": "confirm"}
        )
        self.assertEqual(missing_reviewer.status_code, 422)
        bad_verdict = self.client.post(
            "/claims/CLM-API-001/review", json={"reviewer": "x", "verdict": "peut-etre"}
        )
        self.assertEqual(bad_verdict.status_code, 422)
        override_without_decision = self.client.post(
            "/claims/CLM-API-001/review", json={"reviewer": "x", "verdict": "override"}
        )
        self.assertEqual(override_without_decision.status_code, 422)


if __name__ == "__main__":
    unittest.main()
