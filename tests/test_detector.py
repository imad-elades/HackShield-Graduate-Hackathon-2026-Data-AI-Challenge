"""Tests du detecteur optionnel (signal d'appui, jamais decisionnel).

Aucun modele n'est necessaire: `detector_agent.detect` est remplace par un
double. Les tests verifient trois choses: eteint par defaut, un desaccord route
le dossier en revue humaine, un accord ne change rien a la decision.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vericlaim.agents import detector_agent
from vericlaim.ingest import load_claim_folder
from vericlaim.orchestrator import run as run_claim

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = ROOT / "data" / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
SCHEMA_PATH = ROOT / "contracts" / "evidence-store.schema.json"
SAMPLE = ROOT / "data" / "sample-claim"


def make_raster_claim(folder: Path, damage_photo: bool = False) -> Path:
    """Dossier minimal avec une photo raster (pas de SVG)."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (400, 300), (210, 210, 210))
    draw = ImageDraw.Draw(image)
    for x in range(0, 400, 20):  # texture: evite l'image parfaitement plate
        draw.line([(x, 0), (x + 100, 300)], fill=(180, 180, 190), width=2)
    if damage_photo:
        draw.rectangle([120, 90, 260, 200], fill=(220, 40, 40))
    image.save(folder / "photo.png")

    payload = {
        "claim_id": folder.name,
        "domain": "auto",
        "incident": {
            "date": "2026-11-17",
            "description": "Choc lateral gauche lors d'une manoeuvre de stationnement.",
            "estimated_amount_eur": 1850,
        },
        "policy": {
            "policy_id": "POL-SYN-001",
            "coverage": "dommages collision",
            "deductible_eur": 300,
        },
        "attachments": [{"type": "image", "path": "photo.png"}],
    }
    (folder / "claim.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return folder


def run_folder(folder: Path, detector_on: bool):
    claim = load_claim_folder(folder)
    env = {"VERICLAIM_DETECTOR": "1"} if detector_on else {}
    with mock.patch.dict(os.environ, env, clear=False):
        if not detector_on:
            os.environ.pop("VERICLAIM_DETECTOR", None)
        return run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH)


def hits(*labels):
    return detector_agent.DetectorResult(
        available=True,
        image="photo.png",
        model="double.pt",
        hits=[
            detector_agent.Hit(
                label=label,
                confidence=confidence,
                zone=detector_agent.CLASS_ZONES.get(label, "unknown"),
                box=(10.0, 10.0, 100.0, 100.0),
            )
            for label, confidence in labels
        ],
        duration_ms=12.0,
    )


class DetectorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "CLM-RASTER-001"
        self.folder.mkdir()

    def tearDown(self):
        os.environ.pop("VERICLAIM_DETECTOR", None)
        self.tmp.cleanup()

    def _step(self, result, name):
        return next(step for step in result.steps if step.name == name)

    def test_eteint_par_defaut(self):
        make_raster_claim(self.folder)
        result = run_folder(self.folder, detector_on=False)
        self.assertEqual(self._step(result, "detecteur").status, "desactive")
        self.assertFalse(any(item.evidence_id.endswith("-detector") for item in result.store.evidences))
        self.assertEqual([flag for flag in result.decision.flags if flag.startswith("vision_")], [])

    def test_desaccord_route_en_revue_humaine(self):
        make_raster_claim(self.folder)
        with mock.patch.object(detector_agent, "detect", lambda path: hits(("front-bumper-dent", 0.81))):
            result = run_folder(self.folder, detector_on=True)
        self.assertEqual(self._step(result, "detecteur").status, "ok")
        self.assertTrue(any(item.evidence_id.endswith("-detector") for item in result.store.evidences))
        self.assertEqual(result.decision.route, "human_review")
        self.assertTrue(result.decision.needs_human_review)
        self.assertTrue(any(flag.startswith("vision_desaccord") for flag in result.decision.flags))
        self.assertIn("revue humaine", result.decision.explanation)

    def test_accord_ne_change_rien(self):
        make_raster_claim(self.folder, damage_photo=True)
        reference = run_folder(self.folder, detector_on=False)
        with mock.patch.object(detector_agent, "detect", lambda path: hits(("front-bumper-dent", 0.7))):
            result = run_folder(self.folder, detector_on=True)
        self.assertEqual(result.decision.route, reference.decision.route)
        self.assertEqual([flag for flag in result.decision.flags if flag.startswith("vision_")], [])

    def test_detecteur_indisponible_ne_casse_rien(self):
        make_raster_claim(self.folder)
        unavailable = detector_agent.DetectorResult(available=False, image="photo.png", reason="poids absents")
        with mock.patch.object(detector_agent, "detect", lambda path: unavailable):
            result = run_folder(self.folder, detector_on=True)
        self.assertTrue(any("detecteur indisponible" in warning for warning in self._step(result, "detecteur").warnings))
        self.assertFalse(any(item.evidence_id.endswith("-detector") for item in result.store.evidences))

    def test_svg_du_jeu_officiel_non_concernes(self):
        """Les cas officiels sont en SVG: le detecteur ne les touche pas, meme actif."""
        claim = load_claim_folder(SAMPLE)
        with mock.patch.dict(os.environ, {"VERICLAIM_DETECTOR": "1"}):
            with mock.patch.object(detector_agent, "detect", side_effect=AssertionError("ne doit pas tourner")):
                result = run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH)
        self.assertEqual(result.decision.route, "automatic")
        self.assertEqual([flag for flag in result.decision.flags if flag.startswith("vision_")], [])
        self.assertIn("aucune photo raster", self._step(result, "detecteur").warnings[0])


if __name__ == "__main__":
    unittest.main()
