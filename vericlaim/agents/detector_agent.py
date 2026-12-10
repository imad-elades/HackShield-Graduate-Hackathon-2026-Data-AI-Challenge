"""Agent image optionnel: detecteur pre-entraine, en signal d'appui.

Ce backend n'est pas le coeur de la decision. Il tourne sur les photos raster
(jamais sur les SVG du jeu synthetique), ajoute une preuve `ev-image-<n>-detector`
et, quand il est en desaccord avec la segmentation couleur, il route le dossier
vers la revue humaine. Il ne peut jamais produire une approbation automatique.

Activation explicite (par defaut le service est eteint):

    export VERICLAIM_DETECTOR=1
    export VERICLAIM_DETECTOR_WEIGHTS=/chemin/vers/yolov11n-car-damage.pt
    # optionnel: VERICLAIM_DETECTOR_CONF=0.5

Le fichier de poids n'est pas livre dans le depot: modele public
`vineetsarpal/yolov11n-car-damage` (Hugging Face, 5,5 Mo, licence Apache 2.0,
14 classes, mAP@0.5 annonce 79,7 % par son publieur). La bibliotheque
`ultralytics` qui l'execute est en AGPL-3.0: dependance optionnelle, jamais
importee si le detecteur est eteint. Voir la section limites du rapport.
"""

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..ingest import ClaimInput
from ..models import EXTRACTION_FAILED, Evidence, EvidenceStore, PipelineError

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_WEIGHTS = ROOT / "models" / "yolov11n-car-damage.pt"
RASTER_EXT = {".png", ".jpg", ".jpeg", ".webp"}

# Correspondance assumee entre les 14 classes du modele public et nos zones.
# C'est une table ecrite a la main: le modele ne connait pas nos categories.
CLASS_ZONES = {
    "front-bumper-dent": "front",
    "bonnet-dent": "front",
    "Headlight-damage": "front",
    "Front-windscreen-damage": "front",
    "rear-bumper-dent": "rear",
    "boot-dent": "rear",
    "Taillight-Damage": "rear",
    "Rear-windscreen-Damage": "rear",
    "doorouter-dent": "lateral",
    "fender-dent": "lateral",
    "quaterpanel-dent": "lateral",
    "Sidemirror-Damage": "lateral",
    "Runningboard-Damage": "lateral",
    "roof-dent": "roof",
}

_MODEL_CACHE: dict[str, object] = {}


@dataclass
class Hit:
    label: str
    confidence: float
    zone: str
    box: tuple[float, float, float, float]

    def as_dict(self) -> dict:
        return {
            "label": self.label,
            "confidence": round(float(self.confidence), 3),
            "zone": self.zone,
            "box": [round(float(value), 1) for value in self.box],
        }


@dataclass
class DetectorResult:
    available: bool
    image: str
    model: str = ""
    reason: str = ""
    hits: list[Hit] = field(default_factory=list)
    duration_ms: float = 0.0

    @property
    def max_confidence(self) -> float:
        return max((hit.confidence for hit in self.hits), default=0.0)

    @property
    def zones(self) -> list[str]:
        return sorted({hit.zone for hit in self.hits})

    def as_dict(self) -> dict:
        return {
            "available": self.available,
            "image": self.image,
            "model": self.model,
            "reason": self.reason,
            "hits": [hit.as_dict() for hit in self.hits],
            "max_confidence": round(self.max_confidence, 3),
            "duration_ms": round(self.duration_ms, 2),
        }


def is_enabled() -> bool:
    return str(os.environ.get("VERICLAIM_DETECTOR", "")).strip().lower() in {"1", "true", "oui", "yes", "on"}


def weights_path() -> Path:
    return Path(os.environ.get("VERICLAIM_DETECTOR_WEIGHTS", "") or DEFAULT_WEIGHTS)


def confidence_threshold() -> float:
    try:
        return float(os.environ.get("VERICLAIM_DETECTOR_CONF", "0.5"))
    except ValueError:
        return 0.5


def _load_model(path: Path):
    key = str(path)
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    # ultralytics tente d'installer ses propres dependances au premier appel:
    # on coupe ce comportement, un prototype ne modifie pas son environnement.
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    os.environ.setdefault("YOLO_VERBOSE", "false")
    try:
        from ultralytics import YOLO  # dependance optionnelle, AGPL-3.0
    except ImportError as exc:
        raise PipelineError(
            EXTRACTION_FAILED,
            "ultralytics absent: pip install ultralytics (dependance optionnelle, AGPL-3.0)",
        ) from exc
    if not path.exists():
        raise PipelineError(
            EXTRACTION_FAILED,
            f"poids du detecteur absents: {path} (modele non livre, voir README)",
            source=str(path),
        )
    model = YOLO(str(path))
    _MODEL_CACHE[key] = model
    return model


def detect(path: Path) -> DetectorResult:
    """Detecte les dommages sur une photo. Ne leve jamais: renvoie available=False."""
    path = Path(path)
    start = time.perf_counter()
    try:
        model = _load_model(weights_path())
    except PipelineError as exc:
        return DetectorResult(available=False, image=path.name, reason=exc.detail)

    try:  # verification prealable: ultralytics emet du bruit sur une image illisible
        from PIL import Image

        with Image.open(path) as image:
            image.verify()
    except Exception as exc:
        return DetectorResult(available=False, image=path.name, reason=f"image illisible: {exc}")

    try:
        prediction = model.predict(str(path), imgsz=640, conf=confidence_threshold(), verbose=False)[0]
    except Exception as exc:  # image illisible, poids incompatible
        return DetectorResult(available=False, image=path.name, reason=f"inference impossible: {exc}")

    names = model.names
    hits = []
    for class_id, score, box in zip(prediction.boxes.cls, prediction.boxes.conf, prediction.boxes.xyxy):
        label = str(names[int(class_id)])
        hits.append(
            Hit(
                label=label,
                confidence=float(score),
                zone=CLASS_ZONES.get(label, "unknown"),
                box=tuple(float(value) for value in box),
            )
        )
    hits.sort(key=lambda hit: hit.confidence, reverse=True)
    return DetectorResult(
        available=True,
        image=path.name,
        model=weights_path().name,
        hits=hits,
        duration_ms=(time.perf_counter() - start) * 1000,
    )


def run(claim: ClaimInput, store: EvidenceStore) -> tuple[list[str], list[str]]:
    """Ajoute une preuve par photo raster. Renvoie (avertissements, drapeaux)."""
    warnings: list[str] = []
    flags: list[str] = []
    images = claim.images()
    rasters = [item for item in images if item.path.suffix.lower() in RASTER_EXT]
    if not rasters:
        return ["detecteur: aucune photo raster, rien a corroborer"], flags

    for index, attachment in enumerate(images, start=1):
        if attachment.path.suffix.lower() not in RASTER_EXT:
            continue
        result = detect(attachment.path)
        if not result.available:
            warnings.append(f"detecteur indisponible pour {attachment.name}: {result.reason}")
            continue

        segment_evidence = next(
            (item for item in store.evidences if item.evidence_id.startswith(f"ev-image-{index}-")
             and not item.evidence_id.endswith("-detector")),
            None,
        )
        segment_zone = str((segment_evidence.attributes.get("zone", "") if segment_evidence else "") or "")
        segment_severity = str((segment_evidence.attributes.get("severity", "none") if segment_evidence else "none"))

        zones = result.zones
        store.add(
            Evidence(
                evidence_id=f"ev-image-{index}-detector",
                source_type="image",
                source_ref=f"{attachment.name}#detector",
                claim=(
                    f"Detecteur pre-entraine sur {attachment.name}: "
                    + (
                        f"{len(result.hits)} dommage(s) retenu(s), classes "
                        + ", ".join(f"{hit.label} ({hit.confidence:.2f})" for hit in result.hits[:4])
                        + f", zones {', '.join(zones)}."
                        if result.hits
                        else "aucun dommage au-dessus du seuil."
                    )
                ),
                confidence=round(min(0.95, max(0.2, result.max_confidence)), 3),
                attributes={
                    "backend": "detector-pretrained",
                    "model": result.model,
                    "threshold": confidence_threshold(),
                    "hits": [hit.as_dict() for hit in result.hits],
                    "max_confidence": round(result.max_confidence, 3),
                    "zones": zones,
                    "duration_ms": round(result.duration_ms, 2),
                    "severity": "detected" if result.hits else "none",
                },
            )
        )

        if result.hits and segment_severity == "none":
            flags.append(f"vision_desaccord_segmentation_muette:{attachment.name}")
        elif not result.hits and segment_severity not in ("none", ""):
            flags.append(f"vision_desaccord_detecteur_muet:{attachment.name}")
        elif result.hits and segment_zone and zones and segment_zone not in zones:
            flags.append(f"vision_desaccord_zone:{attachment.name}")
    return warnings, flags


__all__ = ["run", "detect", "is_enabled", "DetectorResult", "Hit", "CLASS_ZONES", "weights_path"]
