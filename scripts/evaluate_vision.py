"""Mesure du detecteur d'images optionnel sur un jeu reel annote a la main.

Les photos ne sont pas livrees avec le depot (droits du jeu d'origine). Le
fichier `data/vision-eval/labels.csv` contient l'URL de chaque photo et son
etiquette, verifiee visuellement une par une. Le script les telecharge dans un
cache local, lance le detecteur, puis la segmentation couleur du prototype sur
les memes images, et ecrit les mesures.

    export VERICLAIM_DETECTOR_WEIGHTS=models/yolov11n-car-damage.pt
    python3 scripts/evaluate_vision.py

Sorties: results/vision-metrics.json, results/vision-metrics.md
"""

import csv
import json
import os
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vericlaim.agents import detector_agent, image_agent  # noqa: E402

LABELS = ROOT / "data" / "vision-eval" / "labels.csv"
CACHE = Path(os.environ.get("VERICLAIM_VISION_CACHE", "/tmp/vericlaim-vision-photos"))
RESULTS = ROOT / "results"
THRESHOLD = float(os.environ.get("VERICLAIM_DETECTOR_CONF", "0.5"))


def fetch(url: str, target: Path) -> Path:
    if target.exists() and target.stat().st_size > 1000:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "vericlaim-eval/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        target.write_bytes(response.read())
    return target


def main() -> int:
    if not detector_agent.is_enabled():
        print("VERICLAIM_DETECTOR=1 est necessaire pour mesurer le detecteur.")
        return 2
    if not detector_agent.weights_path().exists():
        print(f"poids absents: {detector_agent.weights_path()} (voir README, modele non livre)")
        return 2

    rows = list(csv.DictReader(LABELS.open(encoding="utf-8")))
    per_image = []
    for row in rows:
        path = fetch(row["url"], CACHE / row["file"])
        result = detector_agent.detect(path)
        if not result.available:
            print(f"detecteur indisponible: {result.reason}")
            return 2
        try:
            segmentation = image_agent.analyse_raster(path)
            seg_severity = segmentation["severity"]
        except Exception as exc:  # image refusee par la segmentation
            seg_severity = f"refusee: {exc}"
        flagged = bool(result.hits) != (seg_severity not in ("none",)) if not str(seg_severity).startswith("refusee") else True
        per_image.append(
            {
                "file": row["file"],
                "label": row["label"],
                "predicted": "present" if result.hits else "absent",
                "max_confidence": round(result.max_confidence, 3),
                "hits": [hit.as_dict() for hit in result.hits],
                "duration_ms": round(result.duration_ms, 2),
                "segmentation_severity": seg_severity,
                "routed_to_review": flagged,
            }
        )

    scored = [item for item in per_image if item["label"] in ("present", "absent")]
    tp = sum(1 for item in scored if item["label"] == "present" and item["predicted"] == "present")
    fn = sum(1 for item in scored if item["label"] == "present" and item["predicted"] == "absent")
    fp = sum(1 for item in scored if item["label"] == "absent" and item["predicted"] == "present")
    tn = sum(1 for item in scored if item["label"] == "absent" and item["predicted"] == "absent")
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    durations = [item["duration_ms"] for item in per_image]
    review_share = sum(1 for item in per_image if item["routed_to_review"]) / len(per_image)

    payload = {
        "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": detector_agent.weights_path().name,
        "threshold": THRESHOLD,
        "images_total": len(per_image),
        "images_scored": len(scored),
        "images_excluded": [item["file"] for item in per_image if item["label"] == "no_car"],
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "specificity": round(specificity, 3),
        "false_positive_rate": round(fp / (fp + tn), 3) if (fp + tn) else 0.0,
        "duration_ms_mean": round(statistics.fmean(durations), 1),
        "duration_ms_max": round(max(durations), 1),
        "review_share": round(review_share, 3),
        "per_image": per_image,
    }

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "vision-metrics.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# Detecteur d'images optionnel, mesures sur photos reelles",
        "",
        f"Modele: `{payload['model']}` (public, non livre), seuil de confiance {THRESHOLD}.",
        f"Jeu: {len(scored)} photos annotees a la main ({tp + fn} avec dommage, {tn + fp} sans), "
        f"{len(payload['images_excluded'])} exclue(s) (photo sans vehicule).",
        "",
        "| mesure | valeur |",
        "| --- | --- |",
        f"| vrais positifs / faux negatifs | {tp} / {fn} |",
        f"| faux positifs / vrais negatifs | {fp} / {tn} |",
        f"| precision | {payload['precision']:.2f} |",
        f"| rappel | {payload['recall']:.2f} |",
        f"| specificite | {payload['specificity']:.2f} |",
        f"| taux de faux positifs sur les voitures saines | {payload['false_positive_rate']:.2f} |",
        f"| temps par image, moyenne | {payload['duration_ms_mean']:.0f} ms |",
        f"| temps par image, maximum | {payload['duration_ms_max']:.0f} ms |",
        f"| part des dossiers routes en revue par le garde-fou | {payload['review_share'] * 100:.0f} % |",
        "",
        "| photo | etiquette | detection | confiance max | segmentation | revue |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in per_image:
        lines.append(
            f"| {item['file']} | {item['label']} | {item['predicted']} | {item['max_confidence']:.2f} | "
            f"{item['segmentation_severity']} | {'oui' if item['routed_to_review'] else 'non'} |"
        )
    (RESULTS / "vision-metrics.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"precision {payload['precision']:.2f} rappel {payload['recall']:.2f} "
          f"FP {fp} TN {tn} temps moyen {payload['duration_ms_mean']:.0f} ms "
          f"revue {payload['review_share'] * 100:.0f} %")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
