"""Comparaison chiffree avec une chaine naive, et cas economique.

    python3 scripts/compare.py

Produit results/comparison.json, results/comparison.md et la figure
docs/figures/comparaison-naif.png.

Trois jeux:
- les 4 dossiers officiels;
- les 50 dossiers generes avec leurs etiquettes;
- un portefeuille de 100 dossiers construits pour ressembler a un flux reel
  (80 % de dossiers propres, 20 % d'anomalies). La composition est une
  hypothese explicite: la vraie repartition d'un portefeuille AXA n'est pas
  connue de nous.
"""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vericlaim import naive  # noqa: E402
from vericlaim.arbiter import validate_citations  # noqa: E402
from vericlaim.contract import Contract  # noqa: E402
from vericlaim.history import ClaimHistory  # noqa: E402
from vericlaim.ingest import load_claim_folder, load_dataset_claim  # noqa: E402
from vericlaim.orchestrator import run as run_claim  # noqa: E402

DATASET = ROOT / "data" / "synthetic-dataset"
CONTRACT_PATH = DATASET / "contracts" / "auto-policy-synthetic.md"
SCHEMA_PATH = ROOT / "contracts" / "evidence-store.schema.json"
GENERATED = ROOT / "data" / "generated"
RESULTS = ROOT / "results"
FIGURES = ROOT / "docs" / "figures"

# Hypothese de cout, seule valeur non mesuree de ce document.
COUT_REVUE_HUMAINE_EUR = 25.0


def full_chain(claim, history=None):
    return run_claim(claim, contract_path=CONTRACT_PATH, store_schema_path=SCHEMA_PATH, history=history)


def compare_case(claim, expected, contract, history=None):
    result = full_chain(claim, history)
    baseline = naive.run(claim)

    full_ok = result.decision.decision == expected["decision"] and result.decision.route == expected["route"]
    naive_ok = baseline["decision"] == expected["decision"]

    # citations du baseline: verifiables ou non
    known = set(result.store.ids()) | set(contract.ids())
    baseline_resolved = sum(1 for item in baseline["citations"] if item in known)

    overpaid = 0.0
    if baseline["decision"] == "covered" and expected["decision"] != "covered":
        overpaid = float(baseline["eligible_amount_eur"] or 0.0)

    return {
        "claim_id": claim.claim_id,
        "expected": expected,
        "full": {
            "decision": result.decision.decision,
            "route": result.decision.route,
            "eligible": result.decision.eligible_amount_eur,
            "correct": full_ok,
            "citations": result.decision.citations,
            "citation_errors": validate_citations(result.decision, result.store, contract.ids()),
            "errors": [error["state"] for error in result.errors],
        },
        "naive": {
            "decision": baseline["decision"],
            "route": baseline["route"],
            "eligible": baseline["eligible_amount_eur"],
            "correct": naive_ok,
            "citations": baseline["citations"],
            "resolved_citations": baseline_resolved,
            "total_citations": len(baseline["citations"]),
            "overpaid": overpaid,
        },
    }


def official_rows(contract):
    expected = {item["claim_id"]: item for item in json.loads((DATASET / "expected-results.json").read_text())}
    rows = []
    for claim_id, label in expected.items():
        claim = load_dataset_claim(DATASET, claim_id)
        rows.append(
            compare_case(
                claim,
                {"decision": label["coverage_decision"], "route": label["route"]},
                contract,
            )
        )
    return rows


def generated_rows(contract):
    labels = json.loads((GENERATED / "labels.json").read_text(encoding="utf-8"))
    work = RESULTS / "tmp" / "history_compare.json"
    if work.exists():
        work.unlink()
    history = ClaimHistory(work)
    rows = []
    for label in labels:
        claim = load_claim_folder(ROOT / label["folder"])
        rows.append(compare_case(claim, label["expected"], contract, history))
    return rows


# Composition du portefeuille: 80 dossiers propres, 20 dossiers a probleme.
PORTFOLIO_PLAN = [
    ("S1_clean", 75),
    ("S9_duplicate_pair", 5),
    ("S3_amount_inflated", 5),
    ("S4_estimate_predates", 5),
    ("S8_combined_anomalies", 5),
    ("S7_low_quality_image", 5),
]


def build_portfolio() -> list[dict]:
    """100 dossiers: 80 propres et 20 anomalies, copies des cas generes."""
    labels = {item["scenario"]: [] for item in json.loads((GENERATED / "labels.json").read_text(encoding="utf-8"))}
    for item in json.loads((GENERATED / "labels.json").read_text(encoding="utf-8")):
        labels[item["scenario"]].append(item)

    work = RESULTS / "tmp" / "portfolio"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    entries = []
    counter = 0
    for scenario, count in PORTFOLIO_PLAN:
        source_labels = labels.get(scenario) or labels["S1_clean"]
        for index in range(count):
            counter += 1
            source = ROOT / source_labels[index % len(source_labels)]["folder"]
            target = work / f"PORT-{counter:03d}"
            shutil.copytree(source, target)
            payload = json.loads((target / "claim.json").read_text(encoding="utf-8"))
            payload["claim_id"] = f"PORT-{counter:03d}"
            payload["policy"]["policy_id"] = f"POL-PORT-{counter:03d}"
            entries.append(
                {
                    "claim_id": payload["claim_id"],
                    "folder": str(target),
                    "scenario": scenario,
                    "expected": source_labels[index % len(source_labels)]["expected"],
                }
            )
            (target / "claim.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return entries


def portfolio_rows(contract):
    entries = build_portfolio()
    work = RESULTS / "tmp" / "history_portfolio.json"
    if work.exists():
        work.unlink()
    history = ClaimHistory(work)
    rows = []
    for entry in entries:
        claim = load_claim_folder(Path(entry["folder"]))
        rows.append(compare_case(claim, entry["expected"], contract, history))
    return rows


def summarise(rows):
    total = len(rows)
    full_correct = sum(1 for row in rows if row["full"]["correct"])
    naive_correct = sum(1 for row in rows if row["naive"]["correct"])
    full_auto = sum(1 for row in rows if row["full"]["route"] == "automatic")
    full_review = total - full_auto
    full_fraud_review = sum(1 for row in rows if row["full"]["route"] == "fraud_review")
    review_ratio = full_review / total
    baseline_citations = sum(row["naive"]["total_citations"] for row in rows)
    baseline_resolved = sum(row["naive"]["resolved_citations"] for row in rows)
    full_citations = sum(len(row["full"]["citations"]) for row in rows)
    full_invalid = sum(len(row["full"]["citation_errors"]) for row in rows)
    overpaid = sum(row["naive"]["overpaid"] for row in rows)
    return {
        "cases": total,
        "full_decision_accuracy": round(full_correct / total, 4),
        "naive_decision_accuracy": round(naive_correct / total, 4),
        "full_automatic_rate": round(full_auto / total, 4),
        "full_review_rate": round(full_review / total, 4),
        "full_fraud_review_rate": round(full_fraud_review / total, 4),
        "full_citations": full_citations,
        "full_invalid_citations": full_invalid,
        "naive_citations": baseline_citations,
        "naive_resolved_citations": baseline_resolved,
        "naive_overpaid_eur": round(overpaid, 2),
        "naive_overpaid_per_case_eur": round(overpaid / total, 2),
        "review_cost_eur": round(review_ratio * COUT_REVUE_HUMAINE_EUR, 2),
        "full_wrong_automatic_approvals": sum(
            1 for row in rows if row["full"]["route"] == "automatic" and not row["full"]["correct"]
        ),
        "naive_wrong_automatic_approvals": sum(1 for row in rows if row["naive"]["decision"] == "covered" and not row["naive"]["correct"]),
    }


def make_figure(summary_official, summary_generated, summary_portfolio):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return ""

    FIGURES.mkdir(parents=True, exist_ok=True)
    sets = ["officiels (4)", "générés (50)", "portefeuille (100)"]
    full = [
        summary_official["full_decision_accuracy"] * 100,
        summary_generated["full_decision_accuracy"] * 100,
        summary_portfolio["full_decision_accuracy"] * 100,
    ]
    baseline = [
        summary_official["naive_decision_accuracy"] * 100,
        summary_generated["naive_decision_accuracy"] * 100,
        summary_portfolio["naive_decision_accuracy"] * 100,
    ]
    positions = range(len(sets))
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    ax.bar([pos - 0.19 for pos in positions], full, width=0.38, label="chaîne complète", color="#3c6e8f")
    ax.bar([pos + 0.19 for pos in positions], baseline, width=0.38, label="chaîne naïve", color="#b0632f")
    ax.set_xticks(list(positions), sets)
    ax.set_ylim(0, 108)
    ax.set_ylabel("% de décisions correctes")
    for pos, value in zip(positions, full):
        ax.text(pos - 0.19, value + 1.5, f"{value:.0f}", ha="center", fontsize=7)
    for pos, value in zip(positions, baseline):
        ax.text(pos + 0.19, value + 1.5, f"{value:.0f}", ha="center", fontsize=7)
    ax.legend(frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    fig.tight_layout()
    path = FIGURES / "comparaison-naif.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path.name


def markdown(metrics):
    lines = ["# Comparaison avec une chaine naive", ""]
    lines.append(
        "Chaine complete = EvidenceStore, arbitre aveugle, validateur de citations, "
        "auditeur de coherence, score de fraude. Chaine naive = meme tache sans ces garde-fous."
    )
    lines.append("")
    lines.append("| jeu | dossiers | decisions correctes (complete) | decisions correctes (naive) | revue humaine (complete) |")
    lines.append("| --- | --- | --- | --- | --- |")
    for name, summary in metrics["sets"].items():
        lines.append(
            f"| {name} | {summary['cases']} | {summary['full_decision_accuracy']*100:.0f} % | "
            f"{summary['naive_decision_accuracy']*100:.0f} % | {summary['full_review_rate']*100:.0f} % |"
        )
    portfolio = metrics["sets"]["portefeuille"]
    lines += [
        "",
        "## Portefeuille de 100 dossiers",
        "",
        f"- citations produites par la chaine complete: {portfolio['full_citations']}, dont invalides: {portfolio['full_invalid_citations']}",
        f"- citations produites par la chaine naive: {portfolio['naive_citations']}, dont verifiables dans un store: {portfolio['naive_resolved_citations']}",
        f"- montants payes a tort par la chaine naive: {portfolio['naive_overpaid_eur']:.0f} EUR",
        f"- cout de revue a {metrics['cout_revue_eur']:.0f} EUR par dossier: {portfolio['review_cost_eur']:.2f} EUR par dossier traite",
        f"- acceptations automatiques erronees: complete {portfolio['full_wrong_automatic_approvals']}, naive {portfolio['naive_wrong_automatic_approvals']}",
        "",
        f"Hypothese de cout utilisee pour la revue humaine: {metrics['cout_revue_eur']:.0f} EUR par dossier.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    contract = Contract.load(CONTRACT_PATH)
    rows_official = official_rows(contract)
    rows_generated = generated_rows(contract)
    rows_portfolio = portfolio_rows(contract)

    summary_official = summarise(rows_official)
    summary_generated = summarise(rows_generated)
    summary_portfolio = summarise(rows_portfolio)

    figure = make_figure(summary_official, summary_generated, summary_portfolio)
    metrics = {
        "sets": {
            "officiels": summary_official,
            "generes": summary_generated,
            "portefeuille": summary_portfolio,
        },
        "cout_revue_eur": COUT_REVUE_HUMAINE_EUR,
        "portfolio_composition": {scenario: count for scenario, count in PORTFOLIO_PLAN},
        "figure": figure,
        "rows": {"portefeuille": rows_portfolio},
    }
    (RESULTS / "comparison.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS / "comparison.md").write_text(markdown(metrics), encoding="utf-8")

    print("jeu                  n   complete  naive   revue   paye a tort")
    for name, summary in metrics["sets"].items():
        print(
            f"{name:<18} {summary['cases']:>3}   {summary['full_decision_accuracy']*100:>6.0f} %  "
            f"{summary['naive_decision_accuracy']*100:>4.0f} %  {summary['full_review_rate']*100:>4.0f} %  "
            f"{summary['naive_overpaid_eur']:>9.0f} EUR"
        )
    print()
    print(f"citations naives verifiables: {summary_portfolio['naive_resolved_citations']}/{summary_portfolio['naive_citations']}")
    print(f"citations completes invalides: {summary_portfolio['full_invalid_citations']}/{summary_portfolio['full_citations']}")
    print(f"acceptations automatiques erronees: complete {summary_portfolio['full_wrong_automatic_approvals']}, naive {summary_portfolio['naive_wrong_automatic_approvals']}")
    print(f"cout de revue par dossier: {summary_portfolio['review_cost_eur']:.2f} EUR")
    print(f"cout de la revue a {COUT_REVUE_HUMAINE_EUR:.0f} EUR par dossier: {summary_portfolio['full_review_rate']*100:.0f} % x {COUT_REVUE_HUMAINE_EUR:.0f} EUR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
