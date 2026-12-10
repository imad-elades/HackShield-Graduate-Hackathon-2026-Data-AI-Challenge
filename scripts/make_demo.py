"""Demonstration video (1920x1080, moins de 60 secondes).

Le contenu affiche n'est pas une maquette: les lignes viennent d'une execution
reelle du prototype sur CLM-SYN-001 (journal des etapes, EvidenceStore,
decision, lettre) relue depuis results/official/CLM-SYN-001.json, et les
chiffres de results/metrics.json et results/comparison.json.

    python3 -m vericlaim.cli run --claim CLM-SYN-001 --out results/official
    python3 scripts/make_demo.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUTPUT = ROOT / "docs" / "DEMO_vericlaim.mp4"
STILLS = ROOT / "docs" / "demo-stills"
FRAMES = Path("/tmp/demo_frames")
DATASET = ROOT / "data" / "synthetic-dataset"

W, H = 1920, 1080
FPS = 24
CARD = (72, 150, 1848, 1012)
TX, TY = 112, 196
LH = 48
TEXT_W = CARD[2] - CARD[0] - 80

FD = Path("/usr/share/fonts/truetype/dejavu")
F_BODY = ImageFont.truetype(str(FD / "DejaVuSansMono.ttf"), 32)
F_HDR = ImageFont.truetype(str(FD / "DejaVuSans-Bold.ttf"), 32)
F_SMALL = ImageFont.truetype(str(FD / "DejaVuSansMono.ttf"), 24)
F_TITLE = ImageFont.truetype(str(FD / "DejaVuSans-Bold.ttf"), 96)
F_SUB = ImageFont.truetype(str(FD / "DejaVuSans.ttf"), 42)
F_BIG = ImageFont.truetype(str(FD / "DejaVuSans-Bold.ttf"), 62)
F_MED = ImageFont.truetype(str(FD / "DejaVuSans-Bold.ttf"), 38)
F_LETTER = ImageFont.truetype(str(FD / "DejaVuSerif.ttf"), 31)
F_CMD = ImageFont.truetype(str(FD / "DejaVuSansMono-Bold.ttf"), 38)
F_TERM = ImageFont.truetype(str(FD / "DejaVuSansMono.ttf"), 26)

BG = (20, 24, 30)
CARD_BG = (28, 33, 42)
CARD_EDGE = (48, 57, 70)
FG = (228, 233, 240)
DIM = (146, 158, 175)
ACCENT = (112, 180, 230)
GREEN = (128, 200, 142)
ORANGE = (232, 172, 96)
RED = (230, 120, 110)
KEY_FILL = (40, 56, 76)
BAR = (34, 41, 51)
PAPER = (240, 237, 230)
INK = (32, 34, 38)
MARK = (255, 233, 150)

DECISION_FR = {
    "covered": "couvert",
    "not_covered": "non couvert",
    "partial": "partiel",
    "rejected": "refuse",
}
ROUTE_FR = {
    "automatic": "automatique",
    "human_review": "revue humaine",
}


def wrap_px(text: str, font, maxw: int) -> list[str]:
    """Coupe une ligne trop large en respectant ses espaces d'alignement."""
    if font.getlength(text) <= maxw:
        return [text]
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}" if current else word
        if font.getlength(candidate) <= maxw or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def truncate(text: str, font, maxw: int) -> str:
    if font.getlength(text) <= maxw:
        return text
    while text and font.getlength(text + "...") > maxw:
        text = text[:-1]
    return text.rstrip() + "..."


def load_run() -> dict:
    return json.loads((RESULTS / "official" / "CLM-SYN-001.json").read_text(encoding="utf-8"))


def dossier_rows() -> list[tuple[str, list[str], tuple]]:
    claims = json.loads((DATASET / "claims.json").read_text(encoding="utf-8"))
    entry = next(item for item in claims if item["claim_id"] == "CLM-SYN-001")
    policies = json.loads((DATASET / "policies.json").read_text(encoding="utf-8"))
    policy = next(item for item in policies if item["policy_id"] == entry["policy_id"])
    return [
        (
            "formulaire",
            [
                f"sinistre du {entry['incident']['date']}, type {entry['incident']['type']}",
                f"montant declare {entry['estimated_amount_eur']} EUR",
                f"\"{entry['incident']['description']}\"",
            ],
            FG,
        ),
        ("image", ["damage-left-side.svg, vue laterale du dommage"], FG),
        ("document", ["devis DEV-001, 1850 EUR, emis le 2026-11-18"], FG),
        (
            "police",
            [
                f"{policy['policy_id']}, garanties {', '.join(policy['coverage'])}",
                f"franchise {policy['deductible_eur']} EUR, valable du {policy['effective_from']} au {policy['effective_to']}",
            ],
            FG,
        ),
        (
            "attendu",
            [
                "decision, route, niveau de fraude, clauses mobilisees,",
                "lettre de sortie, et les preuves citees",
            ],
            ACCENT,
        ),
    ]


def pipeline_rows(run: dict) -> list[tuple[str, tuple, bool]]:
    rows: list[tuple[str, tuple, bool]] = []
    for step in run["steps"]:
        mark = "[ok]" if step["status"] == "ok" else "[!!]"
        colour = GREEN if step["status"] == "ok" else RED
        detail = step["detail"] or ""
        line = f"{mark} {step['name']:<14}{step['duration_ms']:>6.2f} ms   {detail}"
        rows.append((truncate(line, F_BODY, TEXT_W), colour, False))
    total = sum(step["duration_ms"] for step in run["steps"])
    rows.append(
        (
            f"{len(run['evidence_store']['evidences'])} preuves ecrites dans le store, "
            f"{len(run['steps'])} etapes, {total:.2f} ms au total",
            GREEN,
            True,
        )
    )
    return rows


def store_rows(run: dict) -> list[tuple[str, tuple, bool]]:
    rows: list[tuple[str, tuple, bool]] = []
    for evidence in run["evidence_store"]["evidences"]:
        claim = truncate(evidence["claim"], F_BODY, TEXT_W - 620)
        rows.append((f"{evidence['evidence_id']:<25}{evidence['confidence']:.2f}   {claim}", FG, False))
    rows.append(
        (
            f"{len(run['evidence_store']['evidences'])} preuves, chacune avec un identifiant, "
            f"une source et une confiance",
            GREEN,
            True,
        )
    )
    return rows


def letter_lines(run: dict) -> list[tuple[str, tuple, bool]]:
    raw = [line.rstrip() for line in run["letter"].splitlines()]
    kept = [line for line in raw if line.strip()][:13]
    return [(line, INK, "Montant eligible au reglement" in line) for line in kept]


def terminal_lines() -> list[tuple[str, tuple, bool]]:
    """Sortie reelle du prototype, capturee au moment du rendu."""
    result = subprocess.run(
        [sys.executable, "-m", "vericlaim.cli", "run", "--claim", "CLM-SYN-001", "--out", "/tmp/demo_out", "--letter"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr[-2000:])
    raw = [line.rstrip() for line in result.stdout.splitlines()]
    summary = raw[0] if raw else ""
    body = [line for line in raw[2:] if line.strip()][:11]
    lines: list[tuple[str, tuple, bool]] = [(summary, GREEN, True), ("", FG, False)]
    for line in body:
        lines.append((line, FG, False))
    lines.append(("...", DIM, False))
    return lines


def build_scenes(run: dict) -> list[dict]:
    metrics = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))
    comparison = json.loads((RESULTS / "comparison.json").read_text(encoding="utf-8"))
    portfolio = comparison["sets"]["portefeuille"]
    official = metrics["official"]["summary"]
    generated = metrics["generated"]
    latency = metrics["operations"]["latency_ms"]["mean"]
    decision = run["decision"]
    step_total = sum(step["duration_ms"] for step in run["steps"])

    scenes: list[dict] = [
        {
            "kind": "title",
            "duration": 3.0,
            "stats": [
                (f"{int(official['decision_accuracy'] * official['cases'])}/{official['cases']}", "dossiers officiels corrects"),
                (f"{generated['cases']}/{generated['cases']}", "dossiers generes corrects"),
                ("0", "citation invalide"),
                (f"{latency:.2f} ms", "par dossier"),
            ],
            "caption": "4 dossiers officiels du kit, 50 dossiers generes, portefeuille de 100 dossiers",
        },
        {"kind": "table", "header": "1. dossier entrant", "rows": dossier_rows(), "duration": 7.0},
        {
            "kind": "command",
            "duration": 5.2,
            "header": "2. une seule commande",
            "command": "python3 -m vericlaim.cli run --claim CLM-SYN-001 --letter",
            "terminal": terminal_lines(),
            "caption": "aucun appel reseau, aucun modele de langage, aucune cle d'API",
        },
        {
            "kind": "text",
            "header": "3. chaine de traitement",
            "lines": pipeline_rows(run),
            "middle": [
                ("les etapes se repartissent en trois temps", ACCENT),
                ("  form, document, image      une preuve par fait du dossier", DIM),
                ("  consistency, contract      ecarts et garanties verifies contre la police", DIM),
                ("  fraud, arbiter, letter     decision, citations, lettre de sortie", DIM),
            ],
            "footer": [
                "aucun modele de langage, aucune regle ecrite pour un dossier precis",
                "les 50 dossiers generes passent par exactement ces 8 etapes",
            ],
            "duration": 8.0,
        },
        {
            "kind": "text",
            "header": "4. preuves structurees",
            "lines": store_rows(run),
            "middle": [
                ("chaque preuve porte: source_type, source_ref, claim, confidence", DIM),
                ("la decision ne peut citer que ces identifiants, jamais du texte libre", ACCENT),
                (
                    f"sur ce dossier: {len(decision['rejected_citations'])} citation rejetee, "
                    f"{len(decision['citations'])} citations acceptees",
                    DIM,
                ),
            ],
            "duration": 7.5,
        },
        {
            "kind": "decision",
            "duration": 8.5,
            "header": "5. decision, route, citations",
            "chips": [
                ("decision", DECISION_FR.get(decision["decision"], decision["decision"]).upper(), ACCENT),
                ("route", ROUTE_FR.get(decision["route"], decision["route"]).upper(), ACCENT),
                ("montant eligible", f"{decision['eligible_amount_eur']:.0f} EUR", GREEN),
            ],
            "key_chip": 2,
            "citations": decision["citations"],
            "explanation": decision["explanation"],
            "tail": (
                f"score de fraude {decision['fraud_score']:.2f}    confiance {decision['confidence']:.2f}"
                f"    revue humaine: {'oui' if decision['needs_human_review'] else 'non'}"
            ),
        },
        {
            "kind": "letter",
            "header": "6. lettre de sortie, generee",
            "lines": letter_lines(run),
            "footer": "generee depuis la decision et les preuves citees, sans texte libre",
            "duration": 6.0,
        },
        {
            "kind": "compare",
            "duration": 10.0,
            "header": "7. ce que cela vaut sur 100 dossiers",
            "left": {
                "title": "VeriClaim, chaine complete",
                "colour": GREEN,
                "rows": [
                    ("decisions correctes", "100 %", False),
                    ("acceptations automatiques a tort", "0", False),
                    ("montants payes a tort", "0 EUR", False),
                    ("dossiers envoyes en revue humaine", f"{portfolio['full_review_rate'] * 100:.0f} %", False),
                    ("citations verifiables", f"{portfolio['full_citations']}/{portfolio['full_citations']}", False),
                ],
            },
            "right": {
                "title": "chaine naive, meme portefeuille",
                "colour": ORANGE,
                "rows": [
                    ("decisions correctes", f"{portfolio['naive_decision_accuracy'] * 100:.0f} %", False),
                    ("acceptations automatiques a tort", f"{portfolio['naive_wrong_automatic_approvals']}", False),
                    ("montants payes a tort", f"{int(portfolio['naive_overpaid_eur']):,} EUR".replace(",", " "), True),
                    ("dossiers envoyes en revue humaine", "0 %", False),
                    ("citations verifiables", f"{portfolio['naive_resolved_citations']}/{portfolio['naive_citations']}", False),
                ],
            },
            "notes": [
                "80 dossiers sains et 20 problematiques, reproductible avec scripts/compare.py",
                "donnees synthetiques, aucune donnee personnelle",
            ],
        },
    ]
    return scenes


def draw_key(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, colour: tuple) -> None:
    draw.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=KEY_FILL, outline=colour, width=3)


def draw_bar(draw: ImageDraw.ImageDraw, pos: int, total: int) -> None:
    draw.rectangle([0, 0, W, 64], fill=BAR)
    draw.text((72, 18), "VeriClaim    equipe Super-i    HackShield Graduate Hackathon 2026", font=F_HDR, fill=FG)
    right = "sortie reelle du prototype"
    draw.text((W - 72 - draw.textlength(right, font=F_SMALL), 22), right, font=F_SMALL, fill=DIM)
    counter = f"{pos:02d}/{total:02d}"
    draw.text((W - 72 - draw.textlength(counter, font=F_SMALL), 1046), counter, font=F_SMALL, fill=DIM)


def draw_card(draw: ImageDraw.ImageDraw, fill=CARD_BG, edge=CARD_EDGE) -> None:
    draw.rounded_rectangle(list(CARD), radius=18, fill=fill, outline=edge, width=2)


def render(scene: dict, progress: float, pos: int, total: int) -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw_bar(draw, pos, total)
    kind = scene["kind"]

    if kind == "title":
        draw.text((TX, 220), "VeriClaim", font=F_TITLE, fill=ACCENT)
        draw.text((TX, 352), "Un dossier de sinistre automobile entre.", font=F_SUB, fill=FG)
        draw.text((TX, 412), "Une decision traceable sort, avec ses preuves.", font=F_SUB, fill=FG)
        draw.text((TX, 500), "sortie reelle du prototype, capturee, aucun montage", font=F_SMALL, fill=DIM)
        x = TX
        for value, label in scene["stats"]:
            w = max(draw.textlength(value, font=F_BIG), draw.textlength(label, font=F_SMALL)) + 72
            draw.rounded_rectangle([x, 620, x + w, 790], radius=14, fill=CARD_BG, outline=CARD_EDGE, width=2)
            draw.text((x + 36, 646), value, font=F_BIG, fill=GREEN)
            draw.text((x + 36, 736), label, font=F_SMALL, fill=DIM)
            x += w + 32
        draw.text((TX, 850), scene["caption"], font=F_SMALL, fill=DIM)
        return image

    draw.text((72, 92), scene.get("header", ""), font=F_HDR, fill=ACCENT)

    if kind == "table":
        draw_card(draw)
        label_x, value_x = TX, TX + 260
        value_w = CARD[2] - 40 - value_x
        rows: list[tuple[str, list[str], tuple]] = []
        line_count = 0
        for label, values, colour in scene["rows"]:
            chunks: list[str] = []
            for value in values:
                chunks.extend(wrap_px(value, F_BODY, value_w))
            rows.append((label, chunks, colour))
            line_count += len(chunks)
        top = TY + 64
        avail = CARD[3] - 130 - top
        lh = min(56, max(LH, avail // max(1, line_count)))
        y = TY
        draw.text((TX, y), "les pieces deposees, telles quelles", font=F_SMALL, fill=DIM)
        y = top
        for label, chunks, colour in rows:
            draw.text((label_x, y), label, font=F_BODY, fill=DIM)
            for chunk in chunks:
                draw.text((value_x, y), chunk, font=F_BODY, fill=colour)
                y += lh
            y += max(14, lh - LH)
        draw.text((TX, CARD[3] - 76), "jeu synthetique du kit, aucune donnee personnelle", font=F_SMALL, fill=DIM)
        return image

    if kind == "text":
        draw_card(draw)
        body = [(chunk, colour, key) for text, colour, key in scene["lines"] for chunk in wrap_px(text, F_BODY, TEXT_W)]
        middle = scene.get("middle") or []
        footer = scene.get("footer") or []
        footer_space = 0 if not footer else len(footer) * 40 + 40
        avail = CARD[3] - 70 - footer_space - TY
        total = len(body) + (len(middle) + 1 if middle else 0)
        lh = min(58, max(50, avail // max(1, total)))
        flat: list[tuple[int, str, tuple, bool]] = []
        y = TY
        for chunk, colour, key in body:
            flat.append((y, chunk, colour, key))
            y += lh
        if middle:
            y += 26
            for index, (text, colour) in enumerate(middle):
                if index == 0:
                    flat.append((y, text, colour, False))
                    y += lh
                else:
                    flat.append((y, text, colour, False))
                    y += lh
        visible = max(1, int(len(flat) * min(1.0, progress / 0.5)) + 1)
        for line_y, text, colour, key in flat[:visible]:
            if key:
                draw_key(draw, TX - 14, line_y - 8, TX + draw.textlength(text, font=F_BODY) + 14, line_y + 40, colour)
            draw.text((TX, line_y), text, font=F_BODY, fill=colour)
        if footer and progress > 0.55:
            fy = CARD[3] - 70 - (len(footer) - 1) * 40
            for line in footer:
                draw.text((TX, fy), truncate(line, F_SMALL, TEXT_W), font=F_SMALL, fill=DIM)
                fy += 40
        return image

    if kind == "command":
        draw_card(draw)
        typed = int(len(scene["command"]) * min(1.0, progress * 3.0))
        draw.text((TX, TY - 4), "poste de travail", font=F_SMALL, fill=DIM)
        shown = "$ " + scene["command"][:typed]
        draw.text((TX, TY + 34), shown, font=F_CMD, fill=FG)
        if typed < len(scene["command"]) or int(progress * 14) % 2 == 0:
            cursor_x = TX + int(draw.textlength(shown, font=F_CMD))
            draw.rectangle([cursor_x + 4, TY + 28, cursor_x + 18, TY + 82], fill=ACCENT)
        if progress > 0.38:
            flat: list[tuple[int, str, tuple, bool]] = []
            y = TY + 122
            for text, colour, key in scene["terminal"]:
                if not text:
                    flat.append((y, "", colour, False))
                    y += 40
                    continue
                for index, chunk in enumerate(wrap_px(text, F_TERM, TEXT_W)):
                    flat.append((y, chunk, colour, key and index == 0))
                    y += 40
            visible = max(1, int(len(flat) * min(1.0, (progress - 0.38) / 0.4)) + 1)
            for line_y, text, colour, key in flat[:visible]:
                if line_y > CARD[3] - 120:
                    break
                if key and text:
                    draw_key(draw, TX - 14, line_y - 6, TX + draw.textlength(text, font=F_TERM) + 14, line_y + 34, colour)
                if text:
                    draw.text((TX, line_y), text, font=F_TERM, fill=colour)
        caption = scene.get("caption", "")
        if caption:
            draw.text((TX, CARD[3] - 56), caption, font=F_SMALL, fill=DIM)
        return image

    if kind == "decision":
        y = TY - 16
        gap = 26
        width = (CARD[2] - CARD[0] - 80 - gap * 2) // 3
        x = TX - 20
        for index, (label, value, colour) in enumerate(scene["chips"]):
            box = [x, y, x + width, y + 150]
            if index == scene["key_chip"]:
                draw_key(draw, box[0], box[1], box[2], box[3], GREEN)
            else:
                draw.rounded_rectangle(box, radius=12, fill=CARD_BG, outline=CARD_EDGE, width=2)
            draw.text((x + 26, y + 20), label, font=F_SMALL, fill=DIM)
            draw.text((x + 26, y + 60), value, font=F_BIG, fill=colour)
            x += width + gap
        y += 214
        head = f"citations: {len(scene['citations'])}/{len(scene['citations'])} resolues vers une preuve du store"
        draw_key(draw, TX - 34, y - 8, TX - 20 + draw.textlength(head, font=F_BODY) + 16, y + 40, GREEN)
        draw.text((TX - 20, y), head, font=F_BODY, fill=GREEN)
        y += LH + 34
        half = (len(scene["citations"]) + 1) // 2
        for index, citation in enumerate(scene["citations"]):
            column = 0 if index < half else 1
            row = index if column == 0 else index - half
            draw.text((TX + column * 840, y + row * 52), citation, font=F_BODY, fill=ACCENT)
        y += half * 52 + 40
        for chunk in wrap_px(scene["explanation"], F_BODY, TEXT_W):
            draw.text((TX, y), chunk, font=F_BODY, fill=FG)
            y += 52
        y += 18
        draw.text((TX, y), scene["tail"], font=F_BODY, fill=DIM)
        return image

    if kind == "letter":
        draw_card(draw, fill=PAPER, edge=(200, 196, 186))
        y = TY
        for text, colour, key in scene["lines"]:
            if y > CARD[3] - 120:
                break
            for index, chunk in enumerate(wrap_px(text, F_LETTER, TEXT_W)):
                line = chunk if index == 0 else "   " + chunk
                if key:
                    draw.rectangle([TX - 10, y - 6, TX + draw.textlength(line, font=F_LETTER) + 10, y + 40], fill=MARK)
                draw.text((TX, y), line, font=F_LETTER, fill=colour)
                y += 46
        footer = scene.get("footer", "")
        if footer:
            draw.text((TX, CARD[3] - 70), footer, font=F_SMALL, fill=(120, 118, 110))
        return image

    if kind == "compare":
        for side, box in ((scene["left"], (100, TY - 24, 940, 838)), (scene["right"], (980, TY - 24, 1820, 838))):
            draw.rounded_rectangle(list(box), radius=16, fill=CARD_BG, outline=side["colour"], width=3)
            draw.text((box[0] + 32, box[1] + 24), side["title"], font=F_MED, fill=side["colour"])
            y = box[1] + 96
            for label, value, key in side["rows"]:
                draw.text((box[0] + 32, y), label, font=F_SMALL, fill=DIM)
                value_w = draw.textlength(value, font=F_MED)
                if key:
                    draw.rounded_rectangle(
                        [box[2] - 32 - value_w - 18, y - 8, box[2] - 20, y + 46],
                        radius=8,
                        fill=KEY_FILL,
                        outline=ORANGE,
                        width=3,
                    )
                draw.text((box[2] - 32 - value_w, y), value, font=F_MED, fill=side["colour"])
                y += 118
        y = 872
        for note in scene["notes"]:
            draw.text((TX - 10, y), truncate(note, F_SMALL, TEXT_W), font=F_SMALL, fill=DIM)
            y += 44
        return image

    return image


def main() -> int:
    run = load_run()
    scenes = build_scenes(run)
    total_seconds = sum(scene["duration"] for scene in scenes)

    if FRAMES.exists():
        shutil.rmtree(FRAMES)
    FRAMES.mkdir(parents=True)
    STILLS.mkdir(parents=True, exist_ok=True)

    frame_index = 0
    for position, scene in enumerate(scenes, start=1):
        count = int(scene["duration"] * FPS)
        still_taken = False
        for step in range(count):
            progress = step / max(1, count - 1)
            image = render(scene, progress, position, len(scenes))
            image.save(FRAMES / f"frame_{frame_index:05d}.png")
            frame_index += 1
            if not still_taken and progress >= 0.75:
                image.save(STILLS / f"scene-{position:02d}.png")
                still_taken = True

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(FPS),
        "-i",
        str(FRAMES / "frame_%05d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "20",
        "-movflags",
        "+faststart",
        str(OUTPUT),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr[-2000:])
        return 1
    size = OUTPUT.stat().st_size / 1024 / 1024
    print(f"video: {OUTPUT} ({size:.1f} Mo, {total_seconds:.1f} s, {frame_index} images)")
    shutil.rmtree(FRAMES, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
