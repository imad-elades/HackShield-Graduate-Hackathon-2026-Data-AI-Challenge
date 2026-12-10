"""Interface en ligne de commande.

Exemples:
    python -m vericlaim.cli run --claim CLM-SYN-001
    python -m vericlaim.cli run-all --out results/official
    python -m vericlaim.cli run-folder data/sample-claim
    python -m vericlaim.cli serve --port 8000
"""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .history import ClaimHistory
from .ingest import ClaimInput, load_claim_folder, load_dataset_claim
from .models import PipelineError
from .orchestrator import run as run_claim

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "data" / "synthetic-dataset"
CONTRACT = DATASET / "contracts" / "auto-policy-synthetic.md"
SCHEMA = ROOT / "contracts" / "evidence-store.schema.json"


def execute(claim: ClaimInput, history: ClaimHistory | None = None, faults: dict | None = None):
    return run_claim(claim, contract_path=CONTRACT, store_schema_path=SCHEMA, history=history, faults=faults)


def write_result(result, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{result.claim_id}.json"
    path.write_text(json.dumps(result.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def print_summary(result) -> None:
    decision = result.decision
    amount = "n/a" if decision.eligible_amount_eur is None else f"{decision.eligible_amount_eur:.0f} EUR"
    print(
        f"{result.claim_id:<14} {decision.decision:<13} {decision.route:<13} "
        f"fraude={decision.fraud_score:.2f} ({result.store.fraud.level:<7}) "
        f"eligible={amount:<12} conf={decision.confidence:.2f} "
        f"citations={len(decision.citations)} {result.duration_ms:.0f} ms"
    )
    for error in result.errors:
        print(f"    erreur {error['step']}: {error['state']} - {error['detail']}")
    for warning in [item for step in result.steps for item in step.warnings]:
        print(f"    avertissement: {warning}")


def cmd_run(args) -> int:
    if getattr(args, "folder", ""):
        claim = load_claim_folder(args.folder)
    else:
        claim = load_dataset_claim(args.dataset, args.claim)
    history = ClaimHistory(args.history) if args.history else None
    result = execute(claim, history)
    print_summary(result)
    if args.out:
        path = write_result(result, Path(args.out))
        print(f"ecrit: {path}")
    if args.letter:
        print()
        print(result.letter_text)
    return 0 if not result.schema_errors else 2


def cmd_run_all(args) -> int:
    claims = json.loads((Path(args.dataset) / "claims.json").read_text(encoding="utf-8"))
    history = ClaimHistory(args.history) if args.history else None
    failures = 0
    for raw in claims:
        try:
            claim = load_dataset_claim(args.dataset, raw["claim_id"])
        except PipelineError as exc:
            print(f"{raw.get('claim_id')}: {exc.state} - {exc.detail}")
            failures += 1
            continue
        result = execute(claim, history)
        print_summary(result)
        if result.schema_errors:
            failures += 1
            print(f"    schema: {result.schema_errors[0]}")
        if args.out:
            write_result(result, Path(args.out))
    if args.out:
        print(f"resultats ecrits dans {args.out}")
    return 0 if failures == 0 else 1


def cmd_serve(args) -> int:
    from .api import serve

    serve(host=args.host, port=args.port, dataset=Path(args.dataset), out=Path(args.out))
    return 0


def cmd_review(args) -> int:
    out = Path(args.out)
    if not out.exists():
        print(f"aucun resultat dans {out}")
        return 1
    rows = []
    for path in sorted(out.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        decision = payload["decision"]
        if decision["route"] == "automatic" and not args.all:
            continue
        rows.append((decision["route"], payload["claim_id"], decision["decision"], decision["explanation"]))
    if not rows:
        print("aucun dossier en attente de revue")
        return 0
    for route, claim_id, verdict, explanation in sorted(rows):
        print(f"[{route}] {claim_id} -> {verdict}")
        print(f"    {explanation}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vericlaim", description="VeriClaim - prototype de tri de sinistres")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="traiter un dossier du jeu synthetique")
    run.add_argument("--claim", default="CLM-SYN-001")
    run.add_argument("--dataset", default=str(DATASET))
    run.add_argument("--out", default="")
    run.add_argument("--history", default="")
    run.add_argument("--letter", action="store_true")
    run.set_defaults(func=cmd_run)

    run_folder = sub.add_parser("run-folder", help="traiter un dossier autonome")
    run_folder.add_argument("folder")
    run_folder.add_argument("--out", default="")
    run_folder.add_argument("--history", default="")
    run_folder.add_argument("--letter", action="store_true")
    run_folder.add_argument("--dataset", default=str(DATASET))
    run_folder.add_argument("--claim", default="")
    run_folder.set_defaults(func=cmd_run, folder_required=True)

    run_all = sub.add_parser("run-all", help="traiter tous les dossiers du jeu synthetique")
    run_all.add_argument("--dataset", default=str(DATASET))
    run_all.add_argument("--out", default="results/official")
    run_all.add_argument("--history", default="")
    run_all.set_defaults(func=cmd_run_all)

    serve = sub.add_parser("serve", help="lancer l'API locale")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--dataset", default=str(DATASET))
    serve.add_argument("--out", default="results/api")
    serve.set_defaults(func=cmd_serve)

    review = sub.add_parser("review", help="lister les dossiers en revue")
    review.add_argument("--out", default="results/official")
    review.add_argument("--all", action="store_true")
    review.set_defaults(func=cmd_review)

    args = parser.parse_args(argv)
    if getattr(args, "folder_required", False) and not args.folder:
        parser.error("dossier requis")
    try:
        return args.func(args)
    except PipelineError as exc:
        print(f"{exc.state}: {exc.detail}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
