"""Reception et validation du dossier entrant.

Deux points d'entree: un cas du jeu synthetique fourni (claims.json +
policies.json) et un dossier autonome du type data/sample-claim.
Tout probleme structurel leve PipelineError(invalid_input).
"""

import json
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .models import INVALID_INPUT, PipelineError

IMAGE_EXT = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
DOCUMENT_EXT = {".txt", ".md", ".pdf"}
SUPPORTED_EXT = IMAGE_EXT | DOCUMENT_EXT

# Les libelles de garantie varient selon la source (codes de la police du jeu
# de donnees, libelles en clair du dossier de demonstration). On les ramene a
# des codes uniques pour que l'arbitre compare toujours la meme chose.
COVERAGE_ALIASES = {
    "dommages collision": "collision_damage",
    "collision": "collision_damage",
    "collision_damage": "collision_damage",
    "vol": "theft",
    "theft": "theft",
    "bris de glace": "glass",
    "glass": "glass",
    "responsabilite civile": "third_party_liability",
    "third_party_liability": "third_party_liability",
    "incendie": "fire",
    "fire": "fire",
}


def normalize_coverage(value: str) -> str:
    flat = "".join(
        char
        for char in unicodedata.normalize("NFD", str(value).lower())
        if unicodedata.category(char) != "Mn"
    )
    return COVERAGE_ALIASES.get(flat.strip(), str(value))


# Classification sans exemple du dossier entrant: le type de sinistre est lu
# dans le formulaire quand il est fourni, sinon deduit du libelle libre. Regles
# lexicales explicites, verifiables; un libelle inconnu reste "other" et part
# en revue humaine plutot que d'etre force dans une garantie.
TYPE_KEYWORDS = (
    ("collision", ("choc", "collision", "impact", "accident", "heurt", "accrochage")),
    ("mechanical_failure", ("panne", "moteur", "engine", "mechanical", "mecanique", "boite de vitesse")),
    ("theft", ("vol", "vole", "theft", "stolen", "cambriolage")),
    ("glass", ("pare-brise", "pare brise", "vitre", "bris de glace", "windshield")),
    ("fire", ("incendie", "feu", "fire", "brule")),
    ("vandalism", ("vandalisme", "rayure", "vandalism", "degradation volontaire")),
    ("weather", ("grele", "tempete", "inondation", "hail", "storm", "flood", "intemperie")),
)


def infer_incident_type(description: str) -> str:
    flat = "".join(
        char
        for char in unicodedata.normalize("NFD", str(description).lower())
        if unicodedata.category(char) != "Mn"
    )
    for incident_type, keywords in TYPE_KEYWORDS:
        if any(keyword in flat for keyword in keywords):
            return incident_type
    return "other"


INCIDENT_TYPES = {
    "collision",
    "mechanical_failure",
    "theft",
    "glass",
    "fire",
    "vandalism",
    "weather",
    "other",
}


@dataclass
class Attachment:
    path: Path
    kind: str  # "image" ou "document"
    declared_type: str = ""

    @property
    def name(self) -> str:
        return self.path.name


@dataclass
class ClaimInput:
    claim_id: str
    policy: dict
    incident: dict
    declared_amount_eur: float
    attachments: list[Attachment] = field(default_factory=list)
    declared_at: str = ""
    reported_by: str = "policyholder"
    source_label: str = ""
    domain: str = "auto"
    type_inferred: bool = False

    @property
    def incident_date(self) -> date:
        return parse_date(self.incident["date"])

    @property
    def incident_type(self) -> str:
        return str(self.incident.get("type", "other")).strip().lower()

    @property
    def description(self) -> str:
        return str(self.incident.get("description", ""))

    @property
    def policy_id(self) -> str:
        return str(self.policy.get("policy_id", ""))

    @property
    def deductible_eur(self) -> float:
        return float(self.policy.get("deductible_eur", 0) or 0)

    @property
    def coverage(self) -> list[str]:
        return [str(item) for item in self.policy.get("coverage", [])]

    def images(self) -> list[Attachment]:
        return [item for item in self.attachments if item.kind == "image"]

    def documents(self) -> list[Attachment]:
        return [item for item in self.attachments if item.kind == "document"]


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise PipelineError(INVALID_INPUT, f"date illisible: {value!r}") from exc


def _read_json(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise PipelineError(INVALID_INPUT, f"fichier absent: {path}") from exc
    except json.JSONDecodeError as exc:
        raise PipelineError(INVALID_INPUT, f"JSON invalide dans {path}: {exc}") from exc


def _classify(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGE_EXT:
        return "image"
    if suffix in DOCUMENT_EXT:
        return "document"
    raise PipelineError(
        INVALID_INPUT,
        f"type de piece non supporte: {path.name} ({suffix or 'sans extension'})",
        source=str(path),
    )


def _check_attachment(path: Path) -> None:
    if not path.exists():
        raise PipelineError(INVALID_INPUT, f"piece declaree introuvable: {path.name}", source=str(path))
    if not path.is_file():
        raise PipelineError(INVALID_INPUT, f"piece non lisible: {path.name}", source=str(path))
    if path.stat().st_size == 0:
        raise PipelineError(INVALID_INPUT, f"piece vide: {path.name}", source=str(path))


def validate_policy(policy: dict) -> None:
    for key in ("policy_id", "coverage", "deductible_eur", "effective_from", "effective_to"):
        if key not in policy:
            raise PipelineError(INVALID_INPUT, f"police incomplete: champ {key!r} manquant")
    if not isinstance(policy["coverage"], list):
        raise PipelineError(INVALID_INPUT, "police invalide: coverage doit etre une liste")
    policy["coverage"] = [normalize_coverage(item) for item in policy["coverage"]]
    if float(policy["deductible_eur"]) < 0:
        raise PipelineError(INVALID_INPUT, "police invalide: franchise negative")
    start = parse_date(policy["effective_from"])
    end = parse_date(policy["effective_to"])
    if end < start:
        raise PipelineError(INVALID_INPUT, "police invalide: dates d'effet inversees")


def load_policy(policies_path: str | Path, policy_id: str) -> dict:
    policies = _read_json(Path(policies_path))
    for policy in policies:
        if str(policy.get("policy_id")) == str(policy_id):
            validate_policy(policy)
            return policy
    raise PipelineError(INVALID_INPUT, f"police inconnue: {policy_id}")


def load_dataset_claim(dataset_dir: str | Path, claim_id: str) -> ClaimInput:
    dataset_dir = Path(dataset_dir)
    claims = _read_json(dataset_dir / "claims.json")
    raw = None
    for claim in claims:
        if str(claim.get("claim_id")) == str(claim_id):
            raw = claim
            break
    if raw is None:
        raise PipelineError(INVALID_INPUT, f"dossier inconnu: {claim_id}")

    policy = load_policy(dataset_dir / "policies.json", raw.get("policy_id", ""))
    return _build(raw, policy, base_dir=dataset_dir, source_label=f"dataset:{claim_id}")


def load_claim_folder(folder: str | Path) -> ClaimInput:
    """Dossier autonome: claim.json embarque sa propre police."""
    folder = Path(folder)
    raw = _read_json(folder / "claim.json")
    policy = raw.get("policy", {})
    policy = dict(policy)
    policy.setdefault("effective_from", raw.get("incident", {}).get("date", ""))
    policy.setdefault("effective_to", raw.get("incident", {}).get("date", ""))
    if "coverage" in policy and isinstance(policy["coverage"], str):
        # data/sample-claim exprime la garantie en clair, pas en liste de codes.
        policy["coverage"] = [policy["coverage"]]
    return _build(raw, policy, base_dir=folder, source_label=f"folder:{folder.name}")


def _build(raw: dict, policy: dict, base_dir: Path, source_label: str) -> ClaimInput:
    claim_id = str(raw.get("claim_id", "")).strip()
    if not claim_id:
        raise PipelineError(INVALID_INPUT, "claim_id absent")

    incident = raw.get("incident") or {}
    if not isinstance(incident, dict) or "date" not in incident:
        raise PipelineError(INVALID_INPUT, f"{claim_id}: bloc incident incomplet")
    parse_date(incident["date"])

    amount = raw.get("estimated_amount_eur", incident.get("estimated_amount_eur"))
    if amount is None:
        raise PipelineError(INVALID_INPUT, f"{claim_id}: montant declare absent")
    try:
        amount = float(amount)
    except (TypeError, ValueError) as exc:
        raise PipelineError(INVALID_INPUT, f"{claim_id}: montant non numerique") from exc
    if amount <= 0:
        raise PipelineError(INVALID_INPUT, f"{claim_id}: montant declare non positif")

    validate_policy(policy)

    attachments: list[Attachment] = []
    for item in raw.get("attachments", []):
        if isinstance(item, dict):
            declared_type = str(item.get("type", ""))
            path = base_dir / str(item.get("path", ""))
        else:
            declared_type = ""
            path = base_dir / str(item)
        _check_attachment(path)
        attachments.append(Attachment(path=path, kind=_classify(path), declared_type=declared_type))

    declared_type = str(incident.get("type", "")).strip().lower()
    if declared_type in INCIDENT_TYPES and declared_type != "other":
        incident_type = declared_type
        type_inferred = False
    else:
        incident_type = infer_incident_type(str(incident.get("description", "")))
        type_inferred = incident_type != "other"
    incident = dict(incident, type=incident_type)

    return ClaimInput(
        claim_id=claim_id,
        policy=policy,
        incident=incident,
        declared_amount_eur=amount,
        attachments=attachments,
        declared_at=str(raw.get("declared_at", "")),
        reported_by=str(raw.get("reported_by", "policyholder")),
        source_label=source_label,
        domain=str(raw.get("domain", "auto")),
        type_inferred=type_inferred,
    )
