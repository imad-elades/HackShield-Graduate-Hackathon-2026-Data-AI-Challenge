"""Tests de la chaine VeriClaim (bibliotheque standard, compatible pytest).

    python -m unittest discover -s tests -v
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from vericlaim import schema
from vericlaim.arbiter import check_support, decide, validate_citations
from vericlaim.checks import all_issues
from vericlaim.contract import Contract
from vericlaim.history import ClaimHistory
from vericlaim.ingest import (
    PipelineError,
    infer_incident_type,
    load_claim_folder,
    load_dataset_claim,
)
from vericlaim.models import EvidenceStore
from vericlaim.orchestrator import run as run_claim

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "data" / "synthetic-dataset"
CONTRACT_PATH = DATASET / "contracts" / "auto-policy-synthetic.md"
SCHEMA_PATH = ROOT / "contracts" / "evidence-store.schema.json"
SAMPLE = ROOT / "data" / "sample-claim"


def run_case(claim_id, history=None, faults=None):
    claim = load_dataset_claim(DATASET, claim_id)
    return run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH, history=history, faults=faults)


class OfficialCasesTest(unittest.TestCase):
    """Les quatre cas du guide d'evaluation."""

    @classmethod
    def setUpClass(cls):
        cls.expected = {item["claim_id"]: item for item in json.loads((DATASET / "expected-results.json").read_text())}
        cls.results = {claim_id: run_case(claim_id) for claim_id in cls.expected}

    def test_decision_and_route(self):
        for claim_id, label in self.expected.items():
            result = self.results[claim_id]
            with self.subTest(claim=claim_id):
                self.assertEqual(result.decision.decision, label["coverage_decision"])
                self.assertEqual(result.decision.route, label["route"])
                self.assertEqual(result.store.fraud.level, label["fraud_risk"])

    def test_required_citations(self):
        for claim_id, label in self.expected.items():
            with self.subTest(claim=claim_id):
                cited = set(self.results[claim_id].decision.citations)
                self.assertTrue(set(label["required_citations"]).issubset(cited), f"citations: {sorted(cited)}")

    def test_every_citation_exists(self):
        contract = Contract.load(CONTRACT_PATH)
        for claim_id, result in self.results.items():
            with self.subTest(claim=claim_id):
                self.assertEqual(validate_citations(result.decision, result.store, contract.ids()), [])

    def test_store_conforms_to_contract(self):
        contract = schema.load_contract(SCHEMA_PATH)
        for claim_id, result in self.results.items():
            with self.subTest(claim=claim_id):
                self.assertEqual(result.schema_errors, [])
                schema.validate_store(result.store.as_dict(), contract)

    def test_eligible_amount(self):
        result = self.results["CLM-SYN-001"]
        self.assertEqual(result.decision.eligible_amount_eur, 1550.0)
        self.assertIsNone(self.results["CLM-SYN-003"].decision.eligible_amount_eur)


class TraceabilityTest(unittest.TestCase):
    def test_arbiter_runs_without_raw_files(self):
        """L'arbitre ne doit pas dependre des pieces: on les rend illisibles."""
        work = Path(tempfile.mkdtemp())
        try:
            folder = work / "claim"
            shutil.copytree(SAMPLE, folder)
            claim = load_claim_folder(folder)
            result = run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH)
            store_dict = result.store.as_dict()

            for path in folder.iterdir():
                path.chmod(0o000)
            folder.chmod(0o000)

            contract = Contract.load(CONTRACT_PATH)
            store = EvidenceStore(claim_id=store_dict["claim_id"])
            from vericlaim.models import ConsistencyReport, Evidence, FraudAssessment

            for item in store_dict["evidences"]:
                store.add(Evidence(**item))
            store.consistency = ConsistencyReport(**store_dict["consistency"])
            store.fraud = FraudAssessment(**store_dict["fraud"])
            blind = decide(store, contract.ids())
            self.assertEqual(blind.decision, result.decision.decision)
            self.assertEqual(blind.route, result.decision.route)
        finally:
            for path in work.rglob("*"):
                try:
                    path.chmod(0o755)
                except OSError:
                    pass
            shutil.rmtree(work, ignore_errors=True)

    def test_invented_citation_is_removed(self):
        claim = load_claim_folder(SAMPLE)
        result = run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH, faults={"citation": "ev-inexistant"})
        self.assertNotIn("ev-inexistant", result.decision.citations)
        self.assertEqual(result.errors, [])

    def test_unsupported_decision_is_rejected(self):
        claim = load_claim_folder(SAMPLE)
        result = run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH, faults={"drop_support": True})
        self.assertEqual([error["state"] for error in result.errors], ["citation_invalid"])
        self.assertEqual(result.decision.route, "human_review")
        self.assertTrue(result.decision.needs_human_review)

    def test_support_rules(self):
        store = EvidenceStore(claim_id="X")
        from vericlaim.arbiter import Decision

        covered = Decision("X", "covered", "automatic", 0.0, [], 100.0, ["C-01"], 0.9, False, "")
        self.assertTrue(check_support(covered, store))
        covered.citations = ["ev-doc-1-amount", "ev-image-1-lateral", "C-01"]
        self.assertEqual(check_support(covered, store), [])


class IngestTest(unittest.TestCase):
    def test_infer_incident_type(self):
        self.assertEqual(infer_incident_type("Choc lateral lors d'une manoeuvre"), "collision")
        self.assertEqual(infer_incident_type("Panne moteur sur autoroute"), "mechanical_failure")
        self.assertEqual(infer_incident_type("Bris de glace pare-brise"), "glass")
        self.assertEqual(infer_incident_type("Aucun libelle exploitable"), "other")

    def test_unsupported_attachment_rejected(self):
        work = Path(tempfile.mkdtemp())
        try:
            folder = work / "claim"
            shutil.copytree(SAMPLE, folder)
            (folder / "archive.exe").write_bytes(b"MZ")
            payload = json.loads((folder / "claim.json").read_text())
            payload["attachments"].append({"type": "other", "path": "archive.exe"})
            (folder / "claim.json").write_text(json.dumps(payload))
            with self.assertRaises(PipelineError) as context:
                load_claim_folder(folder)
            self.assertEqual(context.exception.state, "invalid_input")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def test_missing_policy_rejected(self):
        work = Path(tempfile.mkdtemp())
        try:
            folder = work / "claim"
            shutil.copytree(SAMPLE, folder)
            payload = json.loads((folder / "claim.json").read_text())
            payload.pop("policy")
            (folder / "claim.json").write_text(json.dumps(payload))
            with self.assertRaises(PipelineError) as context:
                load_claim_folder(folder)
            self.assertEqual(context.exception.state, "invalid_input")
        finally:
            shutil.rmtree(work, ignore_errors=True)


class CoherenceTest(unittest.TestCase):
    def test_missing_estimate_blocks_scoring(self):
        result = run_case("CLM-SYN-002")
        self.assertFalse(result.store.fraud.assessed)
        self.assertEqual(result.store.fraud.level, "unknown")
        self.assertEqual(result.store.consistency.status, "ambiguous")

    def test_contradictions_make_claim_inconsistent(self):
        result = run_case("CLM-SYN-003")
        codes = {issue["code"] for issue in result.store.consistency.details}
        self.assertIn("amount_gap", codes)
        self.assertIn("estimate_before_incident", codes)
        self.assertEqual(result.store.consistency.status, "inconsistent")
        self.assertEqual(result.store.fraud.level, "high")

    def test_declined_claim_is_not_scored(self):
        result = run_case("CLM-SYN-004")
        self.assertFalse(result.store.fraud.assessed)
        self.assertEqual(result.store.fraud.level, "low")
        self.assertEqual(result.decision.route, "automatic")

    def test_duplicate_detection(self):
        work = Path(tempfile.mkdtemp())
        try:
            history = ClaimHistory(Path(work) / "history.json")
            first = run_case("CLM-SYN-001", history=history)
            second = run_case("CLM-SYN-001", history=history)
            self.assertEqual(first.store.fraud.level, "low")
            self.assertIn("duplicate_claim", [item["code"] for item in second.store.fraud.details])
            # Un seul ecart materiel: revue humaine. Deux ecarts: revue fraude.
            self.assertEqual(second.decision.route, "human_review")
        finally:
            shutil.rmtree(work, ignore_errors=True)


class ContractTest(unittest.TestCase):
    def test_all_clauses_parsed(self):
        contract = Contract.load(CONTRACT_PATH)
        self.assertEqual(contract.ids(), ["C-01", "C-02", "C-03", "C-04", "C-05"])

    def test_bm25_ranks_exclusion_first(self):
        contract = Contract.load(CONTRACT_PATH)
        ranked = contract.search("mechanical failure excluded without collision damage")
        self.assertEqual(ranked[0][0].clause_id, "C-02")

    def test_deductible_clause_retrieved(self):
        contract = Contract.load(CONTRACT_PATH)
        ranked = [clause.clause_id for clause, _ in contract.search("deductible subtracted from repair amount")]
        self.assertIn("C-05", ranked)


class CliTest(unittest.TestCase):
    def test_run_command(self):
        from vericlaim.cli import main

        code = main(["run", "--claim", "CLM-SYN-001"])
        self.assertEqual(code, 0)

    def test_run_folder_command(self):
        from vericlaim.cli import main

        code = main(["run-folder", str(SAMPLE)])
        self.assertEqual(code, 0)


class SchemaTest(unittest.TestCase):
    def test_contract_rejects_bad_store(self):
        contract = schema.load_contract(SCHEMA_PATH)
        broken = {"claim_id": "X", "domain": "auto", "evidences": [{"evidence_id": "BAD_ID", "source_type": "form", "claim": "c", "confidence": 2}], "fraud": {"score": 0.1, "signals": []}, "consistency": {"status": "consistent", "issues": []}}
        with self.assertRaises(schema.SchemaError):
            schema.validate_store(broken, contract)

    def test_issues_helper_runs(self):
        result = run_case("CLM-SYN-001")
        self.assertEqual(all_issues(result.store, load_dataset_claim(DATASET, "CLM-SYN-001")), [])


if __name__ == "__main__":
    unittest.main()
