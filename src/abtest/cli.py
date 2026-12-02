"""Command line: simulate both experiments, analyse them and write data, results and report."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from . import analysis, report, simulate
from . import config as C

log = logging.getLogger("abtest")


def run(out: Path = Path("."), seed: int = C.SEED, author: str = "") -> dict:
    out = Path(out)
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "reports").mkdir(parents=True, exist_ok=True)

    df1 = simulate.simulate_exp1(seed=seed)
    df2 = simulate.simulate_exp2(seed=seed + 1)
    df1.to_csv(out / "data" / "exp1_users.csv", index=False)
    df2.to_csv(out / "data" / "exp2_users.csv", index=False)

    r1, r2 = analysis.analyze_exp1(df1), analysis.analyze_exp2(df2)
    ins1, ins2 = analysis.insights_exp1(r1), analysis.insights_exp2(r2)
    validation = analysis.validate_against_truth(r1, r2, simulate.true_effects())

    results = {"seed": seed, "exp1": r1, "exp2": r2, "insights": {"exp1": ins1, "exp2": ins2},
               "validation": validation}
    (out / "reports" / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "reports" / "report.html").write_text(
        report.build_html(r1, r2, ins1, ins2, validation, author=author), encoding="utf-8")
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="abtest", description="Two A/B tests on a simulated store.")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("run", help="simulate, analyse and write reports/report.html")
    cmd.add_argument("--out", type=Path, default=Path("."), help="project folder (default: .)")
    cmd.add_argument("--seed", type=int, default=C.SEED, help=f"random seed (default: {C.SEED})")
    cmd.add_argument("--author", default="", help="name shown in the report header")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    results = run(args.out, args.seed, args.author)
    for key in ("exp1", "exp2"):
        r = results[key]
        log.info("%s: %s (p=%.4g)", r["short"], r["decision"]["label"], r["primary"]["p_value"])
    log.info("Report written to %s", args.out / "reports" / "report.html")
    return 0
