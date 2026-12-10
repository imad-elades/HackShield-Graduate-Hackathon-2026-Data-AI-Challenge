"""Tests pour l'interface HTML locale (vericlaim-ui/server.py)."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER_PATH = ROOT / "vericlaim-ui" / "server.py"
INDEX_PATH = ROOT / "vericlaim-ui" / "index.html"


def _load_ui_server():
    spec = importlib.util.spec_from_file_location("vericlaim_ui_server", SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class WebUITest(unittest.TestCase):
    def test_index_html_exists(self):
        self.assertTrue(INDEX_PATH.is_file())
        content = INDEX_PATH.read_text(encoding="utf-8")
        self.assertIn("VeriClaim", content)

    def test_list_presets_includes_official_and_sample(self):
        ui = _load_ui_server()
        data = ui.list_presets()
        ids = [item["id"] for item in data["presets"]]
        for expected in ("CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004", "sample-claim"):
            self.assertIn(expected, ids)

    def test_analyze_preset_and_custom(self):
        ui = _load_ui_server()
        res_preset = ui.analyze_preset("CLM-SYN-003")
        self.assertEqual(res_preset["decision"]["decision"], "undetermined")
        self.assertEqual(res_preset["decision"]["route"], "fraud_review")

        res_custom = ui.analyze_custom(
            {
                "claim_id": "CLM-UI-TEST",
                "policy_id": "POL-UI-TEST",
                "coverage": "collision_damage",
                "deductible_eur": 300,
                "effective_from": "2026-01-01",
                "effective_to": "2026-12-31",
                "incident_date": "2026-11-17",
                "incident_type": "collision",
                "declared_amount_eur": 1850,
                "description": "Choc lateral gauche",
                "estimate_text": "Reference: DEV-1\nMontant total TTC: 1850 EUR\nDate du devis: 2026-11-18",
                "sample_image": "damage-left-side.svg",
            }
        )
        self.assertEqual(res_custom["decision"]["decision"], "covered")
        self.assertEqual(res_custom["decision"]["eligible_amount_eur"], 1550.0)


if __name__ == "__main__":
    unittest.main()
