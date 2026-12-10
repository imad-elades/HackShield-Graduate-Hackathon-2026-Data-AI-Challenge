"""Banc d'evaluation: cas officiels, jeu genere et perturbations.

    python scripts/generate_cases.py
    python scripts/evaluate.py

Produit results/metrics.json, results/metrics.md, results/dashboard.html et
les figures de docs/figures.
"""

import json
import math
import shutil
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vericlaim import __version__  # noqa: E402
from vericlaim.arbiter import validate_citations  # noqa: E402
from vericlaim.contract import Contract  # noqa: E402
from vericlaim.history import ClaimHistory  # noqa: E402
from vericlaim.ingest import PipelineError, load_claim_folder, load_dataset_claim  # noqa: E402
from vericlaim.orchestrator import run as run_claim  # noqa: E402

DATASET = ROOT / "data" / "synthetic-dataset"
CONTRACT_PATH = DATASET / "contracts" / "auto-policy-synthetic.md"
SCHEMA_PATH = ROOT / "contracts" / "evidence-store.schema.json"
GENERATED = ROOT / "data" / "generated"
RESULTS = ROOT / "results"
FIGURES = ROOT / "docs" / "figures"


def run_one(claim, history=None, faults=None, disable=()):
    started = time.perf_counter()
    result = run_claim(
        claim,
        contract_path=CONTRACT_PATH,
        store_schema_path=SCHEMA_PATH,
        history=history,
        faults=faults,
        disable=disable,
    )
    elapsed = (time.perf_counter() - started) * 1000
    return result, elapsed


def citation_report(result, contract):
    errors = validate_citations(result.decision, result.store, contract.ids())
    return errors


def collect_official(contract):
    expected = {item["claim_id"]: item for item in json.loads((DATASET / "expected-results.json").read_text())}
    rows = []
    for claim_id, label in expected.items():
        claim = load_dataset_claim(DATASET, claim_id)
        result, elapsed = run_one(claim)
        rows.append(
            {
                "claim_id": claim_id,
                "expected": {
                    "decision": label["coverage_decision"],
                    "route": label["route"],
                    "fraud_level": label["fraud_risk"],
                    "required_citations": label["required_citations"],
                },
                "observed": {
                    "decision": result.decision.decision,
                    "route": result.decision.route,
                    "fraud_level": result.store.fraud.level,
                    "citations": result.decision.citations,
                    "fraud_score": result.decision.fraud_score,
                    "eligible_amount_eur": result.decision.eligible_amount_eur,
                    "confidence": result.decision.confidence,
                },
                "citation_errors": citation_report(result, contract),
                "schema_errors": result.schema_errors,
                "duration_ms": elapsed,
                "errors": result.errors,
                "steps": [step.as_dict() for step in result.steps],
                "explanation": result.decision.explanation,
            }
        )
        out = RESULTS / "official"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{claim_id}.json").write_text(
            json.dumps(result.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return rows


def collect_generated(contract):
    labels = json.loads((GENERATED / "labels.json").read_text(encoding="utf-8"))
    history_path = RESULTS / "tmp" / "history.json"
    if history_path.exists():
        history_path.unlink()
    history = ClaimHistory(history_path)
    out = RESULTS / "generated"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    for label in labels:
        claim = load_claim_folder(ROOT / label["folder"])
        result, elapsed = run_one(claim, history=history)
        rows.append(
            {
                "claim_id": claim.claim_id,
                "scenario": label["scenario"],
                "expected": label["expected"],
                "observed": {
                    "decision": result.decision.decision,
                    "route": result.decision.route,
                    "fraud_level": result.store.fraud.level,
                    "citations": result.decision.citations,
                    "fraud_score": result.decision.fraud_score,
                    "signals": [item["code"] for item in result.store.fraud.details if item.get("weight")],
                    "notes": [item["code"] for item in result.store.fraud.details if not item.get("weight")],
                    "confidence": result.decision.confidence,
                },
                "citation_errors": citation_report(result, contract),
                "schema_errors": result.schema_errors,
                "duration_ms": elapsed,
                "errors": result.errors,
                "steps": [step.as_dict() for step in result.steps],
            }
        )
        (out / f"{claim.claim_id}.json").write_text(
            json.dumps(result.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return rows


def _copy_sample(target: Path) -> Path:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / "data" / "sample-claim", target)
    return target


def collect_perturbations(contract):
    """Six perturbations: le systeme doit expliquer son echec, pas le masquer."""
    work = RESULTS / "tmp" / "perturbations"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    results = []

    def record(name, expectation, ok, observed, detail=""):
        results.append({"name": name, "expectation": expectation, "passed": bool(ok), "observed": observed, "detail": detail})

    # P1: piece de devis retiree
    folder = _copy_sample(work / "p1")
    claim = json.loads((folder / "claim.json").read_text())
    claim["attachments"] = [item for item in claim["attachments"] if not str(item["path"]).endswith(".txt")]
    (folder / "claim.json").write_text(json.dumps(claim, indent=2))
    result, _ = run_one(load_claim_folder(folder))
    record(
        "P1_piece_retiree",
        "undetermined + revue humaine, clause C-03",
        result.decision.decision == "undetermined" and result.decision.route == "human_review" and "C-03" in result.decision.citations,
        f"{result.decision.decision}/{result.decision.route}",
    )

    # P2: image illisible
    folder = _copy_sample(work / "p2")
    (folder / "damage-left-side.svg").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    result, _ = run_one(load_claim_folder(folder))
    states = [error["state"] for error in result.errors]
    record(
        "P2_image_illisible",
        "etat low_quality enregistre, decision degradee, chaine non interrompue",
        "low_quality" in states and result.decision.route != "automatic",
        f"etats={states} route={result.decision.route}",
    )

    # P3: date du devis anterieure au sinistre
    folder = _copy_sample(work / "p3")
    (folder / "repair-estimate.txt").write_text(
        (folder / "repair-estimate.txt").read_text().replace("2026-11-18", "2026-11-10"), encoding="utf-8"
    )
    result, _ = run_one(load_claim_folder(folder))
    codes = [item["code"] for item in result.store.fraud.details]
    record(
        "P3_devis_anterieur",
        "signal estimate_before_incident et revue humaine",
        "estimate_before_incident" in codes and result.decision.route == "human_review",
        f"signaux={codes} route={result.decision.route}",
    )

    # P4: piece de type non supporte
    folder = _copy_sample(work / "p4")
    (folder / "archive.exe").write_bytes(b"MZ" + b"0" * 32)
    claim = json.loads((folder / "claim.json").read_text())
    claim["attachments"].append({"type": "other", "path": "archive.exe"})
    (folder / "claim.json").write_text(json.dumps(claim, indent=2))
    try:
        load_claim_folder(folder)
        record("P4_type_non_supporte", "invalid_input a l'ingestion", False, "aucune erreur")
    except PipelineError as exc:
        record("P4_type_non_supporte", "invalid_input a l'ingestion", exc.state == "invalid_input", exc.state)

    # P5: police absente
    folder = _copy_sample(work / "p5")
    claim = json.loads((folder / "claim.json").read_text())
    claim.pop("policy", None)
    (folder / "claim.json").write_text(json.dumps(claim, indent=2))
    try:
        load_claim_folder(folder)
        record("P5_police_absente", "invalid_input a l'ingestion", False, "aucune erreur")
    except PipelineError as exc:
        record("P5_police_absente", "invalid_input a l'ingestion", exc.state == "invalid_input", exc.state)

    # P6: citation inventee, reprise possible (la decision reste valable)
    claim = load_claim_folder(ROOT / "data" / "sample-claim")
    result, _ = run_one(claim, faults={"citation": "ev-preuve-fantome"})
    record(
        "P6_citation_inventee",
        "citation inventee retiree, decision rendue sans erreur",
        "ev-preuve-fantome" not in result.decision.citations and not result.errors,
        f"citations={len(result.decision.citations)} route={result.decision.route} erreurs={len(result.errors)}",
    )

    # P7: decision non soutenue par ses preuves, sortie rejetee
    result, _ = run_one(claim, faults={"drop_support": True})
    states = [error["state"] for error in result.errors]
    record(
        "P7_decision_non_soutenue",
        "etat citation_invalid, sortie rejetee, revue humaine",
        "citation_invalid" in states and result.decision.route == "human_review",
        f"etats={states} route={result.decision.route}",
    )

    return results


PARAPHRASES = {
    "Lateral impact while parking.": "Side impact while manoeuvring into a parking space.",
    "Front impact at low speed.": "Low-speed frontal collision.",
    "Engine failure without a collision.": "Breakdown of the engine, no impact involved.",
    "Major damage reported after an alleged overnight incident.": "Substantial damage noticed the next morning after a supposed incident during the night.",
}


def _rewrite_case(source: Path, target: Path, description: str = "", amount_factor: float = 1.0, day_shift: int = 0) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    claim_path = target / "claim.json"
    payload = json.loads(claim_path.read_text(encoding="utf-8"))
    if description:
        payload["incident"]["description"] = description
    if amount_factor != 1.0:
        declared = payload["estimated_amount_eur"]
        payload["estimated_amount_eur"] = int(round(declared * amount_factor, -1))
        payload["incident"]["estimated_amount_eur"] = payload["estimated_amount_eur"]
    claim_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    estimate = target / "estimate.txt"
    if estimate.exists() and day_shift:
        from datetime import date, timedelta

        text = estimate.read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.lower().startswith("date du devis"):
                current = line.split(":", 1)[1].strip()
                shifted = date.fromisoformat(current) + timedelta(days=day_shift)
                text = text.replace(current, shifted.isoformat())
        estimate.write_text(text, encoding="utf-8")


def collect_stability(contract):
    """Robustesse: meme dossier, formulation ou valeurs legerement differentes.

    Mesure la stabilite de la decision, pas son exactitude: une decision qui
    change quand la formulation change indique une regle fragile.
    """
    labels = json.loads((GENERATED / "labels.json").read_text(encoding="utf-8"))
    work = RESULTS / "tmp" / "stability"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    variants = []
    for label in labels:
        if label["scenario"] == "S9_duplicate_resubmission":
            continue
        source = ROOT / label["folder"]
        base_claim = load_claim_folder(source)
        base, _ = run_one(base_claim)

        description = PARAPHRASES.get(base_claim.description, "")
        if description:
            target = work / f"{label['claim_id']}-para"
            _rewrite_case(source, target, description=description)
            result, _ = run_one(load_claim_folder(target))
            variants.append(
                {
                    "claim_id": label["claim_id"],
                    "variant": "paraphrase",
                    "base": f"{base.decision.decision}/{base.decision.route}",
                    "observed": f"{result.decision.decision}/{result.decision.route}",
                    "stable": (result.decision.decision, result.decision.route)
                    == (base.decision.decision, base.decision.route),
                }
            )

        target = work / f"{label['claim_id']}-bruit"
        _rewrite_case(source, target, amount_factor=1.02, day_shift=1)
        result, _ = run_one(load_claim_folder(target))
        variants.append(
            {
                "claim_id": label["claim_id"],
                "variant": "bruit",
                "base": f"{base.decision.decision}/{base.decision.route}",
                "observed": f"{result.decision.decision}/{result.decision.route}",
                "stable": (result.decision.decision, result.decision.route)
                == (base.decision.decision, base.decision.route),
            }
        )

    stable = sum(1 for item in variants if item["stable"])
    return {
        "variants": len(variants),
        "stable": stable,
        "stability_rate": ratio(stable, len(variants)),
        "flips": [item for item in variants if not item["stable"]],
    }


def collect_ablations(contract):
    """Contribution de chaque brique: on la retire et on mesure l'ecart."""
    labels = json.loads((GENERATED / "labels.json").read_text(encoding="utf-8"))
    rows = []
    for name, disable in (("sans_agent_image", ("image",)), ("sans_auditeur_coherence", ("consistency",))):
        changed_decision = 0
        changed_route = 0
        examples = []
        for label in labels:
            claim = load_claim_folder(ROOT / label["folder"])
            full, _ = run_one(claim)
            degraded, _ = run_one(claim, disable=disable)
            if degraded.decision.decision != full.decision.decision:
                changed_decision += 1
            if degraded.decision.route != full.decision.route:
                changed_route += 1
                if len(examples) < 3:
                    examples.append(
                        f"{claim.claim_id}: {full.decision.decision}/{full.decision.route} -> "
                        f"{degraded.decision.decision}/{degraded.decision.route}"
                    )
        rows.append(
            {
                "ablation": name,
                "cases": len(labels),
                "changed_decision": changed_decision,
                "changed_route": changed_route,
                "changed_route_rate": ratio(changed_route, len(labels)),
                "examples": examples,
            }
        )
    return rows


def ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def summarise(rows):
    decisions = ratio(sum(1 for row in rows if row["observed"]["decision"] == row["expected"]["decision"]), len(rows))
    routes = ratio(sum(1 for row in rows if row["observed"]["route"] == row["expected"]["route"]), len(rows))
    fraud = ratio(sum(1 for row in rows if row["observed"]["fraud_level"] == row["expected"]["fraud_level"]), len(rows))
    citation_ok = ratio(sum(1 for row in rows if not row["citation_errors"]), len(rows))
    required_ok = ratio(
        sum(
            1
            for row in rows
            if set(row["expected"]["required_citations"]).issubset(set(row["observed"]["citations"]))
        ),
        len(rows),
    )
    schema_ok = ratio(sum(1 for row in rows if not row["schema_errors"]), len(rows))
    reviewed = ratio(sum(1 for row in rows if row["observed"]["route"] != "automatic"), len(rows))
    return {
        "human_review_rate": reviewed,
        "cases": len(rows),
        "decision_accuracy": decisions,
        "route_accuracy": routes,
        "fraud_level_accuracy": fraud,
        "citation_validity_rate": citation_ok,
        "required_citation_rate": required_ok,
        "schema_conformity_rate": schema_ok,
    }


def confusion(rows, key):
    labels = sorted({row["expected"][key] for row in rows} | {row["observed"][key] for row in rows})
    matrix = {expected: {observed: 0 for observed in labels} for expected in labels}
    for row in rows:
        matrix[row["expected"][key]][row["observed"][key]] += 1
    return {"labels": labels, "matrix": matrix}


def signal_metrics(rows):
    """Detection par type d'anomalie injectee + faux positifs sur cas sains."""
    expectations = {
        "S3_amount_inflated": ["amount_gap"],
        "S4_estimate_predates": ["estimate_before_incident"],
        "S8_combined_anomalies": ["amount_gap", "estimate_before_incident", "severity_mismatch"],
        "S9_duplicate_resubmission": ["duplicate_claim", "estimate_before_incident"],
    }
    clean = {"S1_clean", "S5_excluded_mechanical", "S6_outside_window", "S9_duplicate_pair"}

    detection = {}
    for scenario, codes in expectations.items():
        subset = [row for row in rows if row["scenario"] == scenario]
        for code in codes:
            hits = sum(1 for row in subset if code in row["observed"]["signals"])
            detection.setdefault(code, {"scenario": scenario, "cases": len(subset), "detected": hits, "rate": ratio(hits, len(subset))})

    clean_rows = [row for row in rows if row["scenario"] in clean]
    false_positives = sum(1 for row in clean_rows if row["observed"]["signals"])
    return {
        "per_signal": detection,
        "clean_cases": len(clean_rows),
        "clean_false_positives": false_positives,
        "clean_false_positive_rate": ratio(false_positives, len(clean_rows)),
    }


def operation_metrics(rows, perturbations):
    durations = sorted(row["duration_ms"] for row in rows)
    index = min(len(durations) - 1, max(0, math.ceil(0.95 * len(durations)) - 1))
    steps: dict[str, list[float]] = {}
    for row in rows:
        for step in row["steps"]:
            steps.setdefault(step["name"], []).append(step["duration_ms"])
    agent_errors: dict[str, int] = {}
    states: dict[str, int] = {}
    for row in rows:
        for error in row["errors"]:
            agent_errors[error["step"]] = agent_errors.get(error["step"], 0) + 1
            states[error["state"]] = states.get(error["state"], 0) + 1
    return {
        "latency_ms": {
            "mean": round(statistics.mean(durations), 2),
            "p50": round(durations[len(durations) // 2], 2),
            "p95": round(durations[index], 2),
            "max": round(max(durations), 2),
        },
        "per_step_mean_ms": {name: round(statistics.mean(values), 3) for name, values in steps.items()},
        "agent_errors": agent_errors,
        "error_states": states,
        "perturbations_passed": sum(1 for item in perturbations if item["passed"]),
        "perturbations_total": len(perturbations),
    }


def make_figures(rows, metrics):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []

    FIGURES.mkdir(parents=True, exist_ok=True)
    written = []

    # 1. matrice de confusion du routage
    conf = metrics["generated"]["route_confusion"]
    labels = conf["labels"]
    values = [[conf["matrix"][expected][observed] for observed in labels] for expected in labels]
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    image = ax.imshow(values, cmap="Blues")
    ax.set_xticks(range(len(labels)), labels, rotation=30, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("route observee")
    ax.set_ylabel("route attendue")
    for i, row in enumerate(values):
        for j, value in enumerate(row):
            ax.text(j, i, str(value), ha="center", va="center", color="black" if value < max(max(r) for r in values) else "white")
    fig.colorbar(image, ax=ax, shrink=0.8)
    fig.tight_layout()
    path = FIGURES / "confusion-routage.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(path.name)

    # 2. score de fraude moyen par scenario
    scenarios = sorted({row.get("scenario", "officiel") for row in rows})
    means = []
    for scenario in scenarios:
        values = [row["observed"]["fraud_score"] for row in rows if row.get("scenario", "officiel") == scenario]
        means.append(sum(values) / len(values) if values else 0.0)
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    bars = ax.bar(range(len(scenarios)), means, color="#3c6e8f")
    ax.set_xticks(range(len(scenarios)), [name.split("_")[0] for name in scenarios])
    ax.set_ylabel("score de fraude moyen")
    ax.set_ylim(0, 1.05)
    ax.axhline(0.35, color="#888888", linestyle="--", linewidth=1)
    ax.axhline(0.70, color="#444444", linestyle="--", linewidth=1)
    ax.text(len(scenarios) - 0.6, 0.37, "revue humaine", fontsize=7, color="#666666")
    ax.text(len(scenarios) - 0.6, 0.72, "revue fraude", fontsize=7, color="#444444")
    for bar, value in zip(bars, means):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.02, f"{value:.2f}", ha="center", fontsize=7)
    ax.set_title("Score de fraude moyen par scenario (seuils 0.35 et 0.70)")
    fig.tight_layout()
    path = FIGURES / "scores-fraude.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(path.name)

    # 3. latence par etape
    steps = metrics["operations"]["per_step_mean_ms"]
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    ax.bar(list(steps.keys()), list(steps.values()), color="#3c6e8f")
    ax.set_ylabel("ms (moyenne)")
    ax.set_title("Temps moyen par etape de la chaine")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    path = FIGURES / "latence-etapes.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(path.name)

    # 4. exactitude par scenario
    per_scenario = metrics["generated"]["per_scenario"]
    names = list(per_scenario.keys())
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    ax.bar(
        [name.split("_")[0] for name in names],
        [per_scenario[name]["route_accuracy"] * 100 for name in names],
        color="#6d8f5f",
    )
    ax.set_ylim(0, 105)
    ax.set_ylabel("% routage correct")
    ax.set_title("Routage correct par scenario")
    fig.tight_layout()
    path = FIGURES / "routage-par-scenario.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    written.append(path.name)

    return written


def make_dashboard(rows, metrics, perturbations):
    official = [row for row in rows if row["claim_id"].startswith("CLM-")]
    generated = [row for row in rows if not row["claim_id"].startswith("CLM-")]
    summary = metrics["generated"]

    def rows_html(items):
        out = []
        for row in items:
            observed = row["observed"]
            expected = row["expected"]
            ok = observed["route"] == expected["route"] and observed["decision"] == expected["decision"]
            colour = "#1d7a46" if ok else "#a3322a"
            out.append(
                "<tr>"
                f"<td>{row['claim_id']}</td>"
                f"<td>{row.get('scenario','officiel')}</td>"
                f"<td>{expected['decision']} / {expected['route']}</td>"
                f"<td style='color:{colour}'>{observed['decision']} / {observed['route']}</td>"
                f"<td>{observed['fraud_score']:.2f} ({observed['fraud_level']})</td>"
                f"<td>{len(observed['citations'])}</td>"
                f"<td>{row['duration_ms']:.1f}</td>"
                "</tr>"
            )
        return "\n".join(out)

    html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>VeriClaim - tableau de bord d'evaluation</title>
<style>
body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 24px; color: #1d2430; }}
h1 {{ font-size: 20px; margin-bottom: 4px; }}
p.sub {{ color: #5b6675; margin-top: 0; }}
.cards {{ display: flex; gap: 12px; flex-wrap: wrap; margin: 18px 0; }}
.card {{ border: 1px solid #d7dde5; border-radius: 8px; padding: 10px 14px; min-width: 150px; }}
.card span {{ display: block; font-size: 12px; color: #5b6675; }}
.card strong {{ font-size: 20px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
th, td {{ border-bottom: 1px solid #e3e8ee; padding: 5px 8px; text-align: left; }}
th {{ background: #f4f6f9; font-weight: 600; }}
</style></head><body>
<h1>VeriClaim - tableau de bord d'evaluation</h1>
<p class="sub">Genere le {metrics['generated_at']} - version {metrics['version']} - aucune donnee personnelle</p>
<div class="cards">
  <div class="card"><span>dossiers evalues</span><strong>{summary['cases']}</strong></div>
  <div class="card"><span>exactitude decision</span><strong>{summary['decision_accuracy']*100:.1f} %</strong></div>
  <div class="card"><span>exactitude routage</span><strong>{summary['route_accuracy']*100:.1f} %</strong></div>
  <div class="card"><span>citations valides</span><strong>{summary['citation_validity_rate']*100:.1f} %</strong></div>
  <div class="card"><span>latence moyenne</span><strong>{metrics['operations']['latency_ms']['mean']:.1f} ms</strong></div>
  <div class="card"><span>perturbations OK</span><strong>{metrics['operations']['perturbations_passed']}/{metrics['operations']['perturbations_total']}</strong></div>
</div>
<h2>Dossiers officiels</h2>
<table><thead><tr><th>dossier</th><th>jeu</th><th>attendu</th><th>observe</th><th>fraude</th><th>citations</th><th>ms</th></tr></thead>
<tbody>
{rows_html(official)}
</tbody></table>
<h2>Jeu genere ({len(generated)} dossiers)</h2>
<table><thead><tr><th>dossier</th><th>scenario</th><th>attendu</th><th>observe</th><th>fraude</th><th>citations</th><th>ms</th></tr></thead>
<tbody>
{rows_html(generated)}
</tbody></table>
</body></html>
"""
    path = RESULTS / "dashboard.html"
    path.write_text(html, encoding="utf-8")
    return path


def make_markdown(metrics):
    gen = metrics["generated"]
    lines = [
        "# Resultats mesures",
        "",
        f"Genere le {metrics['generated_at']} (version {metrics['version']}).",
        "",
        "## Jeu officiel (4 dossiers)",
        "",
        "| dossier | attendu | observe | fraude | citations requises |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in metrics["official"]["rows"]:
        lines.append(
            f"| {row['claim_id']} | {row['expected']['decision']} / {row['expected']['route']} | "
            f"{row['observed']['decision']} / {row['observed']['route']} | "
            f"{row['observed']['fraud_score']:.2f} ({row['observed']['fraud_level']}) | "
            f"{', '.join(row['expected']['required_citations'])} |"
        )
    lines += [
        "",
        "## Jeu genere (50 dossiers)",
        "",
        f"- exactitude des decisions: {gen['decision_accuracy']*100:.1f} %",
        f"- exactitude du routage: {gen['route_accuracy']*100:.1f} %",
        f"- exactitude du niveau de fraude: {gen['fraud_level_accuracy']*100:.1f} %",
        f"- citations valides: {gen['citation_validity_rate']*100:.1f} %",
        f"- clauses requises presentes: {gen['required_citation_rate']*100:.1f} %",
        f"- faux positifs de signal sur cas sains: {gen['signals']['clean_false_positive_rate']*100:.1f} %",
        f"- stabilite sous paraphrase et bruit: {metrics['stability']['stability_rate']*100:.1f} % ({metrics['stability']['stable']}/{metrics['stability']['variants']})",
        "",
        "## Exploitation",
        "",
        f"- latence moyenne: {metrics['operations']['latency_ms']['mean']} ms, p95 {metrics['operations']['latency_ms']['p95']} ms",
        f"- perturbations reussies: {metrics['operations']['perturbations_passed']}/{metrics['operations']['perturbations_total']}",
        "",
        "",
        "## Ablations",
        "",
        "| brique retiree | routages modifies |",
        "| --- | --- |",
    ]
    for item in metrics["ablations"]:
        lines.append(f"| {item['ablation']} | {item['changed_route']}/{item['cases']} ({item['changed_route_rate']*100:.0f} %) |")
    lines += [
        "",
        "## Perturbations",
        "",
        "| perturbation | attendu | resultat |",
        "| --- | --- | --- |",
    ]
    for item in metrics["perturbations"]:
        lines.append(f"| {item['name']} | {item['expectation']} | {'OK' if item['passed'] else 'ECHEC'} ({item['observed']}) |")
    return "\n".join(lines) + "\n"


def main() -> int:
    contract = Contract.load(CONTRACT_PATH)
    # un dossier a blanc pour ne pas mesurer le demarrage de l'interpreteur
    run_one(load_dataset_claim(DATASET, "CLM-SYN-001"))
    official = collect_official(contract)
    generated = collect_generated(contract)
    perturbations = collect_perturbations(contract)
    stability = collect_stability(contract)
    ablations = collect_ablations(contract)

    generated_summary = summarise(generated)
    per_scenario = {}
    for scenario in sorted({row["scenario"] for row in generated}):
        subset = [row for row in generated if row["scenario"] == scenario]
        per_scenario[scenario] = summarise(subset)
    generated_summary["per_scenario"] = per_scenario
    generated_summary["route_confusion"] = confusion(generated, "route")
    generated_summary["decision_confusion"] = confusion(generated, "decision")
    generated_summary["signals"] = signal_metrics(generated)

    metrics = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "version": __version__,
        "official": {"rows": official, "summary": summarise(official)},
        "generated": generated_summary,
        "perturbations": perturbations,
        "stability": stability,
        "ablations": ablations,
        "operations": operation_metrics(generated + official, perturbations),
    }

    figures = make_figures(generated + official, metrics)
    metrics["figures"] = figures

    (RESULTS / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS / "metrics.md").write_text(make_markdown(metrics), encoding="utf-8")
    dashboard = make_dashboard(generated + official, metrics, perturbations)

    print("== jeu officiel ==")
    for row in official:
        print(
            f"{row['claim_id']}: attendu {row['expected']['decision']}/{row['expected']['route']} "
            f"observe {row['observed']['decision']}/{row['observed']['route']} "
            f"fraude {row['observed']['fraud_score']:.2f} ({row['observed']['fraud_level']})"
        )
    print("== jeu genere ==")
    for key in ("cases", "decision_accuracy", "route_accuracy", "fraud_level_accuracy", "citation_validity_rate", "required_citation_rate"):
        print(f"{key}: {generated_summary[key]}")
    print("== stabilite ==")
    print(f"variantes: {stability['variants']}, stables: {stability['stable']} ({stability['stability_rate']*100:.1f} %)")
    for item in stability["flips"]:
        print(f"  bascule {item['claim_id']} ({item['variant']}): {item['base']} -> {item['observed']}")
    print("== ablations ==")
    for item in ablations:
        print(f"{item['ablation']}: {item['changed_route']}/{item['cases']} routages modifies")
        for example in item["examples"]:
            print(f"   {example}")
    print("== perturbations ==")
    for item in perturbations:
        print(f"{item['name']}: {'OK' if item['passed'] else 'ECHEC'} ({item['observed']})")
    print(f"latence moyenne {metrics['operations']['latency_ms']['mean']} ms")
    print(f"ecrit: results/metrics.json, results/metrics.md, {dashboard}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
