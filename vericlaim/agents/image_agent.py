"""Agent image: analyse des photos de dommages.

Deux backends deterministes:

- SVG (jeu synthetique): lecture du document XML, detection des formes
  marquees en rouge, calcul de la surface touchee par rapport a l'image et
  lecture des libelles de zone presents dans l'illustration.
- Raster (photo reelle): segmentation couleur de la meme maniere, plus une
  mesure de nettete pour refuser une piece inutilisable.

Aucun reseau de neurones n'est embarque: le backend `detector` decrit dans
l'interface n'est pas livre (voir la section limites du rapport). La
segmentation couleur est honnete sur les illustrations et sur des dommages
marques, elle ne remplace pas un detecteur entraine sur VehiDE.
"""

import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from ..ingest import Attachment, ClaimInput
from ..models import EXTRACTION_FAILED, LOW_QUALITY, Evidence, EvidenceStore, PipelineError

# Seuils de gravite exprimes en part de la surface de l'image.
SEVERITY_THRESHOLDS = ((0.002, "none"), (0.010, "minor"), (0.035, "moderate"))
SEVERITY_MAX = "severe"

VIEW_KEYWORDS = (
    ("lateral", ("lateral", "cote", "side")),
    ("rear", ("arriere", "rear")),
    ("front", ("avant", "front", "face")),
)


def _strip_accents(text: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFD", text) if unicodedata.category(char) != "Mn"
    )


def _tag(element) -> str:
    return element.tag.split("}")[-1]


def _parse_color(value: str) -> tuple[int, int, int] | None:
    value = (value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)
    if re.fullmatch(r"#[0-9a-fA-F]{3}", value):
        return tuple(int(char * 2, 16) for char in value[1:4])  # type: ignore[return-value]
    return None


def _is_damage_color(rgb: tuple[int, int, int] | None) -> bool:
    if rgb is None:
        return False
    red, green, blue = rgb
    return red >= 150 and red - green >= 60 and red - blue >= 60


def _numbers(text: str) -> list[float]:
    return [float(item) for item in re.findall(r"-?\d+(?:\.\d+)?", text or "")]


def _shape_bbox(element) -> tuple[float, float, float, float] | None:
    tag = _tag(element)
    if tag == "rect":
        try:
            x = float(element.get("x", 0))
            y = float(element.get("y", 0))
            width = float(element.get("width", 0))
            height = float(element.get("height", 0))
        except ValueError:
            return None
        return x, y, x + width, y + height
    if tag == "circle":
        try:
            cx = float(element.get("cx", 0))
            cy = float(element.get("cy", 0))
            radius = float(element.get("r", 0))
        except ValueError:
            return None
        return cx - radius, cy - radius, cx + radius, cy + radius
    if tag == "path":
        values = _numbers(element.get("d", ""))
        if len(values) < 4:
            return None
        xs = values[0::2]
        ys = values[1::2]
        return min(xs), min(ys), max(xs), max(ys)
    return None


def _bbox_area(bbox: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = bbox
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _view_from_text(text: str) -> str:
    flat = _strip_accents(text).lower()
    for view, keywords in VIEW_KEYWORDS:
        if any(keyword in flat for keyword in keywords):
            return view
    return "unknown"


def _zone_from_text(text: str) -> str:
    match = re.search(r"zone\s*(?:a analyser)?\s*:\s*(.+)", _strip_accents(text), re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _severity_from_ratio(ratio: float) -> str:
    for threshold, label in SEVERITY_THRESHOLDS:
        if ratio < threshold:
            return label
    return SEVERITY_MAX


def analyse_svg(path: Path) -> dict:
    try:
        root = ET.parse(str(path)).getroot()
    except (ET.ParseError, OSError) as exc:
        raise PipelineError(LOW_QUALITY, f"SVG illisible: {path.name}", source=str(path)) from exc

    width = float(root.get("width", 0) or 0)
    height = float(root.get("height", 0) or 0)
    if width <= 0 or height <= 0:
        viewbox = _numbers(root.get("viewBox", ""))
        if len(viewbox) == 4:
            width, height = viewbox[2], viewbox[3]
    if width <= 0 or height <= 0:
        raise PipelineError(LOW_QUALITY, f"SVG sans dimensions: {path.name}", source=str(path))

    texts: list[str] = []
    damage_area = 0.0
    damage_boxes: list[tuple[float, float, float, float]] = []

    for element in root.iter():
        tag = _tag(element)
        if tag in ("text", "title", "desc") and element.text:
            texts.append(element.text.strip())
        fill = element.get("fill", "")
        if _is_damage_color(_parse_color(fill)):
            bbox = _shape_bbox(element)
            if bbox is not None:
                damage_boxes.append(bbox)
                damage_area += _bbox_area(bbox)

    joined = " ".join(texts)
    ratio = damage_area / (width * height)
    view = _view_from_text(joined)
    zone = _zone_from_text(joined)

    return {
        "width": width,
        "height": height,
        "damaged_area_ratio": round(ratio, 5),
        "severity": _severity_from_ratio(ratio),
        "view": view,
        "zone": zone,
        "labels": joined[:400],
        "quality": 1.0,
        "backend": "svg-vector",
        "damage_regions": len(damage_boxes),
    }


def analyse_raster(path: Path) -> dict:
    try:
        from PIL import Image, ImageFilter  # dependance optionnelle
    except ImportError as exc:
        raise PipelineError(
            EXTRACTION_FAILED,
            "Pillow absent: analyse des images raster indisponible",
            source=str(path),
        ) from exc

    try:
        image = Image.open(path).convert("RGB")
    except Exception as exc:
        raise PipelineError(LOW_QUALITY, f"image illisible: {path.name}", source=str(path)) from exc

    width, height = image.size
    if width < 200 or height < 200:
        raise PipelineError(
            LOW_QUALITY,
            f"resolution insuffisante ({width}x{height}) pour {path.name}",
            source=str(path),
        )

    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    histogram = edges.histogram()
    total = sum(histogram) or 1
    sharpness = sum(value * count for value, count in enumerate(histogram)) / total

    pixels = image.load()
    step = max(1, min(width, height) // 300)
    damaged = 0
    sampled = 0
    for y in range(0, height, step):
        for x in range(0, width, step):
            sampled += 1
            red, green, blue = pixels[x, y]
            if red >= 150 and red - green >= 60 and red - blue >= 60:
                damaged += 1

    ratio = damaged / sampled if sampled else 0.0
    if sharpness < 6.0:
        raise PipelineError(
            LOW_QUALITY,
            f"image floue (nettete {sharpness:.1f}) : {path.name}",
            source=str(path),
            partial={"sharpness": round(sharpness, 2)},
        )

    quality = max(0.2, min(1.0, sharpness / 25.0))
    return {
        "width": width,
        "height": height,
        "damaged_area_ratio": round(ratio, 5),
        "severity": _severity_from_ratio(ratio),
        "view": "unknown",
        "zone": "",
        "labels": "",
        "quality": round(quality, 2),
        "backend": "raster-color",
        "damage_regions": 1 if ratio > 0 else 0,
        "sharpness": round(sharpness, 2),
    }


def analyse(path: Path) -> dict:
    if path.suffix.lower() == ".svg":
        return analyse_svg(path)
    return analyse_raster(path)


def run(claim: ClaimInput, store: EvidenceStore) -> list[str]:
    warnings: list[str] = []
    images = claim.images()
    if not images:
        return ["aucune image de dommage fournie"]

    for index, attachment in enumerate(images, start=1):
        result = analyse(attachment.path)
        view = result["view"]
        confidence = 0.9 if result["backend"] == "svg-vector" else 0.7 * result["quality"]
        if view == "unknown":
            confidence *= 0.9
        claim_text = (
            f"Image {attachment.name}: vue {view}, zone {result['zone'] or 'non libellee'}, "
            f"gravite {result['severity']} "
            f"({result['damaged_area_ratio'] * 100:.1f} % de la surface)."
        )
        store.add(
            Evidence(
                evidence_id=f"ev-image-{index}-{view}",
                source_type="image",
                source_ref=f"{attachment.name}#damage-region",
                claim=claim_text,
                confidence=round(min(0.98, max(0.3, confidence)), 3),
                attributes=result,
            )
        )
        if result["severity"] == "none":
            warnings.append(f"{attachment.name}: aucun dommage detecte")
    return warnings


def attachment_kind(path: Path) -> str:
    return "image" if path.suffix.lower() in {".svg", ".png", ".jpg", ".jpeg", ".webp"} else ""


__all__ = ["run", "analyse", "analyse_svg", "analyse_raster", "attachment_kind", "Attachment"]
