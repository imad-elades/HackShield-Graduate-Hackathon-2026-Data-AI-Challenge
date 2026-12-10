"""Agent documents (devis de reparation, rapports).

Extraction deterministe par expressions regulieres sur le texte des pieces
.txt, .md et .pdf. Aucun modele de langage: le format des devis du jeu de
donnees est stable, et une extraction par motif est verifiable ligne a ligne.
Le champ `source_ref` pointe la ligne exacte utilisee, ce qui permet a un
relecteur de controler chaque valeur.
"""

import re
import subprocess
import unicodedata
from pathlib import Path

from ..ingest import Attachment, ClaimInput
from ..models import EXTRACTION_FAILED, LOW_QUALITY, Evidence, EvidenceStore, PipelineError

AMOUNT_RE = re.compile(r"(\d[\d\s.,]*)\s*(?:EUR|EUROS?|€)", re.IGNORECASE)
DATE_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DATE_FR_RE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
REF_RE = re.compile(r"^\s*(?:reference|référence|ref)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
ZONE_RE = re.compile(r"^\s*zone\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
TOTAL_HINT = ("montant total", "total ttc", "total", "amount due", "montant")


def _strip_accents(text: str) -> str:
    return "".join(
        char for char in unicodedata.normalize("NFD", text) if unicodedata.category(char) != "Mn"
    )


def read_document(path: Path) -> str:
    """Texte brut d'une piece. Les PDF passent par pypdf, sinon pdftotext."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader  # dependance optionnelle

            reader = PdfReader(str(path))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
            if text.strip():
                return text
        except Exception:
            pass
        try:
            result = subprocess.run(
                ["pdftotext", "-layout", str(path), "-"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if result.stdout.strip():
                return result.stdout
        except (OSError, subprocess.SubprocessError):
            pass
        raise PipelineError(
            LOW_QUALITY, f"PDF illisible ou sans couche texte: {path.name}", source=str(path)
        )

    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            return path.read_text(encoding="latin-1")
        except OSError as exc:
            raise PipelineError(
                EXTRACTION_FAILED, f"lecture impossible: {path.name}", source=str(path)
            ) from exc
    except OSError as exc:
        raise PipelineError(
            EXTRACTION_FAILED, f"lecture impossible: {path.name}", source=str(path)
        ) from exc


def parse_amount(raw: str) -> float:
    cleaned = raw.replace(" ", "").replace("\u00a0", "")
    if cleaned.count(",") == 1 and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(",") == 1 and cleaned.count(".") >= 1:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    return float(cleaned)


def find_amount(text: str) -> tuple[float, str] | tuple[None, str]:
    """Montant total si la ligne le nomme, sinon le plus grand montant trouve."""
    best: tuple[float, str] | None = None
    for line in text.splitlines():
        match = AMOUNT_RE.search(line)
        if not match:
            continue
        try:
            value = parse_amount(match.group(1))
        except ValueError:
            continue
        lowered = _strip_accents(line).lower()
        if any(hint in lowered for hint in TOTAL_HINT):
            return value, line.strip()
        if best is None or value > best[0]:
            best = (value, line.strip())
    if best is None:
        return None, ""
    return best


def find_date(text: str) -> tuple[str, str]:
    match = DATE_ISO_RE.search(text)
    if match:
        return match.group(0), match.group(0)
    match = DATE_FR_RE.search(text)
    if match:
        day, month, year = match.groups()
        return f"{year}-{month}-{day}", match.group(0)
    return "", ""


def run(claim: ClaimInput, store: EvidenceStore) -> list[str]:
    warnings: list[str] = []
    documents = claim.documents()

    if not documents:
        return ["aucune piece documentaire fournie"]

    for index, attachment in enumerate(documents, start=1):
        evidence = _process(index, attachment, warnings)
        for item in evidence:
            store.add(item)

    return warnings


def _process(index: int, attachment: Attachment, warnings: list[str]) -> list[Evidence]:
    text = read_document(attachment.path)
    flat = _strip_accents(text)
    produced: list[Evidence] = []

    amount, amount_line = find_amount(text)
    if amount is None:
        raise PipelineError(
            EXTRACTION_FAILED,
            f"aucun montant exploitable dans {attachment.name}",
            source=str(attachment.path),
            partial={"text_chars": len(text)},
        )
    produced.append(
        Evidence(
            evidence_id=f"ev-doc-{index}-amount",
            source_type="pdf",
            source_ref=f"{attachment.name}#{amount_line}",
            claim=f"Le devis {attachment.name} indique un montant de {amount:.0f} EUR.",
            confidence=0.99,
            attributes={"amount_eur": amount, "line": amount_line},
        )
    )

    doc_date, raw_date = find_date(text)
    if doc_date:
        produced.append(
            Evidence(
                evidence_id=f"ev-doc-{index}-date",
                source_type="pdf",
                source_ref=f"{attachment.name}#{raw_date}",
                claim=f"Le devis {attachment.name} est date du {doc_date}.",
                confidence=0.97,
                attributes={"document_date": doc_date},
            )
        )
    else:
        warnings.append(f"{attachment.name}: date du document non trouvee")

    reference = REF_RE.search(flat)
    if reference:
        produced.append(
            Evidence(
                evidence_id=f"ev-doc-{index}-reference",
                source_type="pdf",
                source_ref=f"{attachment.name}#Reference",
                claim=f"Le devis porte la reference {reference.group(1).strip()}.",
                confidence=0.95,
                attributes={"reference": reference.group(1).strip()},
            )
        )

    zone = ZONE_RE.search(flat)
    if zone:
        produced.append(
            Evidence(
                evidence_id=f"ev-doc-{index}-zone",
                source_type="pdf",
                source_ref=f"{attachment.name}#Zone",
                claim=f"Le devis concerne la zone: {zone.group(1).strip()}.",
                confidence=0.93,
                attributes={"zone": zone.group(1).strip()},
            )
        )

    return produced
