"""Telecharge le detecteur pre-entraine optionnel (non livre dans le depot).

    python3 scripts/fetch_detector.py            # ecrit models/yolov11n-car-damage.pt
    export VERICLAIM_DETECTOR=1                  # active le backend
    export VERICLAIM_DETECTOR_WEIGHTS=models/yolov11n-car-damage.pt

Modele public: vineetsarpal/yolov11n-car-damage (Hugging Face, licence Apache 2.0,
14 classes de dommages). La bibliotheque qui l'execute, ultralytics, est en
AGPL-3.0: elle reste une dependance optionnelle, jamais importee quand le
detecteur est eteint.
"""

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://huggingface.co/vineetsarpal/yolov11n-car-damage/resolve/main/best.pt"
TARGET = ROOT / "models" / "yolov11n-car-damage.pt"


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    if TARGET.exists() and TARGET.stat().st_size > 1_000_000:
        print(f"deja present: {TARGET} ({TARGET.stat().st_size} octets)")
        return 0
    print(f"telechargement {URL}")
    request = urllib.request.Request(URL, headers={"User-Agent": "vericlaim-fetch/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        TARGET.write_bytes(response.read())
    print(f"ecrit: {TARGET} ({TARGET.stat().st_size} octets)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
