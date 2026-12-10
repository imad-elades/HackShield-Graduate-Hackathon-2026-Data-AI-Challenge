"""Generateur de cas synthetiques pour l'evaluation.

Le pack officiel ne contient que quatre dossiers et leurs etiquettes sont
visibles: regler le prototype dessus puis mesurer dessus ne prouve rien. Ce
script produit un jeu de 50 dossiers (9 scenarios) avec leurs etiquettes,
reproductibles a partir de la graine fixe ci-dessous.

Les etiquettes decrivent le comportement attendu du cahier des charges
(couverture, routage, niveau de risque), pas la sortie du prototype: elles
sont ecrites a la main par scenario dans EXPECTED.
"""

import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "generated"
SOURCE_IMAGE = ROOT / "data" / "sample-claim" / "damage-left-side.svg"
SEED = 20261209

# (scenario, description du sinistre, type, variante du devis)
SCENARIOS = [
    ("S1_clean", "Lateral impact while parking.", "collision", "normal"),
    ("S2_missing_estimate", "Lateral impact while parking.", "collision", "absent"),
    ("S3_amount_inflated", "Lateral impact while parking.", "collision", "normal"),
    ("S4_estimate_predates", "Lateral impact while parking.", "collision", "predate"),
    ("S5_excluded_mechanical", "Engine failure without a collision.", "mechanical_failure", "normal"),
    ("S6_outside_window", "Lateral impact while parking.", "collision", "normal"),
    ("S7_low_quality_image", "Lateral impact while parking.", "collision", "normal"),
    ("S8_combined_anomalies", "Major damage reported after an alleged overnight incident.", "collision", "predate"),
    ("S9_duplicate_pair", "Lateral impact while parking.", "collision", "normal"),
]

EXPECTED = {
    "S1_clean": {"decision": "covered", "route": "automatic", "fraud_level": "low", "required_citations": ["C-01", "C-05"]},
    "S2_missing_estimate": {"decision": "undetermined", "route": "human_review", "fraud_level": "unknown", "required_citations": ["C-03"]},
    "S3_amount_inflated": {"decision": "undetermined", "route": "human_review", "fraud_level": "medium", "required_citations": ["C-01", "C-04"]},
    "S4_estimate_predates": {"decision": "undetermined", "route": "human_review", "fraud_level": "medium", "required_citations": ["C-01", "C-04"]},
    "S5_excluded_mechanical": {"decision": "not_covered", "route": "automatic", "fraud_level": "low", "required_citations": ["C-02"]},
    "S6_outside_window": {"decision": "not_covered", "route": "automatic", "fraud_level": "low", "required_citations": ["C-01"]},
    "S7_low_quality_image": {"decision": "undetermined", "route": "human_review", "fraud_level": "unknown", "required_citations": ["C-03"]},
    "S8_combined_anomalies": {"decision": "undetermined", "route": "fraud_review", "fraud_level": "high", "required_citations": ["C-01", "C-04"]},
    "S9_duplicate_pair": {"decision": "covered", "route": "automatic", "fraud_level": "low", "required_citations": ["C-01", "C-05"]},
}

EXPECTED_DUPLICATE = {"decision": "undetermined", "route": "fraud_review", "fraud_level": "high", "required_citations": ["C-01", "C-04"]}


def estimate_text(reference: str, amount: int, document_date: date) -> str:
    return "\n".join(
        [
            "DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION",
            f"Reference: {reference}",
            "Vehicule: modele fictif VC-01",
            "Zone: aile avant gauche et portiere avant gauche",
            f"Montant total TTC: {amount} EUR",
            f"Date du devis: {document_date.isoformat()}",
            "",
        ]
    )


def build_case(rng: random.Random, scenario: str, index: int, incident: date, variant: str) -> dict:
    claim_id = f"GEN-{scenario[:2]}-{index:02d}"
    folder = OUT / "cases" / claim_id
    folder.mkdir(parents=True, exist_ok=True)

    estimate_amount = rng.randrange(900, 4600, 50)
    deductible = rng.choice([300, 500, 750])
    incident_type = next(item[2] for item in SCENARIOS if item[0] == scenario)
    description = next(item[1] for item in SCENARIOS if item[0] == scenario)

    declared = estimate_amount
    if scenario == "S3_amount_inflated":
        declared = int(round(estimate_amount * 3.5, -1))
    elif scenario == "S8_combined_anomalies":
        declared = int(round(estimate_amount * 3.2, -1))

    effective_from = date(2026, 1, 1)
    effective_to = date(2026, 12, 31)
    if scenario == "S6_outside_window":
        effective_from = date(2026, 1, 1)
        effective_to = date(2026, 12, 31)

    document_date = incident + timedelta(days=1)
    if variant == "predate":
        document_date = incident - timedelta(days=rng.choice([5, 7, 10]))

    attachments = []
    if scenario != "S5_excluded_mechanical":
        if scenario == "S7_low_quality_image":
            image_path = folder / "damage.png"
            image_path.write_bytes(bytes(rng.randrange(0, 256) for _ in range(512)))
        else:
            image_path = folder / "damage-lateral.svg"
            shutil.copyfile(SOURCE_IMAGE, image_path)
        attachments.append({"type": "image", "path": image_path.name})

    if variant != "absent":
        estimate_path = folder / "estimate.txt"
        estimate_path.write_text(
            estimate_text(f"DEV-{claim_id[-5:]}", estimate_amount, document_date), encoding="utf-8"
        )
        attachments.append({"type": "pdf", "path": estimate_path.name})

    claim = {
        "claim_id": claim_id,
        "domain": "auto",
        "declared_at": f"{(incident + timedelta(days=1)).isoformat()}T09:30:00Z",
        "estimated_amount_eur": declared,
        "incident": {
            "date": incident.isoformat(),
            "type": incident_type,
            "description": description,
            "estimated_amount_eur": declared,
        },
        "policy": {
            "policy_id": f"POL-GEN-{index:03d}",
            "coverage": ["collision_damage"] if incident_type == "collision" else ["third_party_liability"],
            "deductible_eur": deductible,
            "effective_from": effective_from.isoformat(),
            "effective_to": effective_to.isoformat(),
        },
        "attachments": attachments,
        "_estimate_amount": estimate_amount,
    }
    return claim


def write_claim(folder: Path, claim: dict) -> None:
    payload = {key: value for key, value in claim.items() if not key.startswith("_")}
    (folder / "claim.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> int:
    rng = random.Random(SEED)
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "cases").mkdir(parents=True)

    labels = []
    start = date(2026, 3, 2)
    counter = 0

    for scenario, _, incident_type, variant in SCENARIOS:
        for index in range(1, 6):
            counter += 1
            incident = start + timedelta(days=counter * 5)
            if scenario == "S6_outside_window":
                incident = date(2025, 12, 15)
            claim = build_case(rng, scenario, index, incident, variant)
            folder = OUT / "cases" / claim["claim_id"]
            write_claim(folder, claim)
            labels.append(
                {
                    "claim_id": claim["claim_id"],
                    "folder": str(folder.relative_to(ROOT)),
                    "scenario": scenario,
                    "expected": EXPECTED[scenario],
                }
            )

            if scenario == "S9_duplicate_pair":
                # Meme police, meme date, meme montant: resoumission avec un
                # devis date avant le sinistre.
                duplicate = dict(claim)
                duplicate["claim_id"] = claim["claim_id"] + "B"
                duplicate_folder = OUT / "cases" / duplicate["claim_id"]
                duplicate_folder.mkdir(parents=True, exist_ok=True)
                estimate_path = duplicate_folder / "estimate.txt"
                estimate_path.write_text(
                    estimate_text(
                        f"DEV-{duplicate['claim_id'][-5:]}",
                        claim["_estimate_amount"],
                        incident - timedelta(days=5),
                    ),
                    encoding="utf-8",
                )
                shutil.copyfile(SOURCE_IMAGE, duplicate_folder / "damage-lateral.svg")
                duplicate["attachments"] = [
                    {"type": "image", "path": "damage-lateral.svg"},
                    {"type": "pdf", "path": "estimate.txt"},
                ]
                write_claim(duplicate_folder, duplicate)
                labels.append(
                    {
                        "claim_id": duplicate["claim_id"],
                        "folder": str(duplicate_folder.relative_to(ROOT)),
                        "scenario": "S9_duplicate_resubmission",
                        "expected": EXPECTED_DUPLICATE,
                    }
                )

    (OUT / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    print(f"{len(labels)} dossiers generes dans {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
