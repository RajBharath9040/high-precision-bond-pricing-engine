from __future__ import annotations

import argparse
import pathlib
import sys
import time
from datetime import date
from decimal import Decimal
from typing import Callable, Sequence

from .io_loader import (
    BondEvaluationInput,
    BondInputError,
    collect_bonds_interactive,
    load_bonds_from_json,
)
from .models import BondSpec, DayCountConvention
from .pricer import BondPricer


def evaluate_and_display(
    pricer: BondPricer,
    items: list[BondEvaluationInput],
    print_fn: Callable[[str], None] = print,
) -> None:
    print_fn("\n==========================================================================================================")
    print_fn("                         YUBI HIGH-PRECISION BOND PRICING ENGINE — VALUATION REPORT                       ")
    print_fn("==========================================================================================================")
    header = (
        f"{'Bond ID':<14} | {'Dirty':>11} | {'Clean':>11} | {'Accrued':>9} | "
        f"{'MacDur':>8} | {'ModDur':>8} | {'Convex':>8} | {'DV01':>8} | {'PED':>9} | {'Solved YTM':>10}"
    )
    print_fn(header)
    print_fn("-" * len(header))

    for item in items:
        res = pricer.price(item.bond, item.settlement_date, item.ytm, round_places=6)
        solved = pricer.solve_ytm(item.bond, item.settlement_date, res.clean_price)
        tag = f"[{res.isin}]"
        row = (
            f"{tag:<14} | {res.dirty_price:>11} | {res.clean_price:>11} | {res.accrued_interest:>9} | "
            f"{res.macaulay_duration:>8} | {res.modified_duration:>8} | {res.convexity:>8} | "
            f"{res.dv01:>8} | {res.price_elasticity_of_demand:>9} | {solved:>9.6%}"
        )
        print_fn(row)

    print_fn("==========================================================================================================")


def run_benchmark(pricer: BondPricer, print_fn: Callable[[str], None] = print) -> None:
    bench_bond = BondSpec(
        isin="IN0020240019",
        face_value=Decimal("1000.00"),
        coupon_rate=Decimal("0.0725"),
        frequency=2,
        issue_date=date(2024, 1, 15),
        maturity_date=date(2034, 1, 15),
        day_count=DayCountConvention.ACT_ACT_ICMA,
    )
    settle = date(2026, 12, 5)
    base_ytm = Decimal("0.0695")

    iterations = 10_000
    t0 = time.perf_counter()
    for i in range(iterations):
        shocked_y = base_ytm + Decimal(i % 50) * Decimal("0.0001")
        pricer.price(bench_bond, settle, shocked_y)
    elapsed = time.perf_counter() - t0
    throughput = iterations / elapsed
    latency_us = (elapsed / iterations) * 1_000_000

    print_fn("\n--------------------------------------")
    print_fn("   THROUGHPUT & LATENCY BENCHMARK     ")
    print_fn("--------------------------------------")
    print_fn(f"  Total Valuations : {iterations:,}")
    print_fn(f"  Elapsed Time     : {elapsed:.4f} s")
    print_fn(f"  Throughput       : {throughput:,.0f} valuations/sec")
    print_fn(f"  Mean Latency     : {latency_us:.2f} us/valuation")
    print_fn("--------------------------------------\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bond_engine.cli",
        description="High-Precision Deterministic Bond Pricing Engine",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--input",
        type=str,
        metavar="PATH",
        help="Path to a custom JSON file containing one or multiple bond specifications.",
    )
    mode_group.add_argument(
        "--interactive",
        action="store_true",
        help="Enter bond specifications interactively via terminal prompts.",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    pricer = BondPricer(precision=28)

    try:
        if args.input:
            items = load_bonds_from_json(args.input)
            evaluate_and_display(pricer, items, print_fn=print_fn)
            return 0

        if args.interactive:
            items = collect_bonds_interactive(input_fn=input_fn, print_fn=print_fn)
            evaluate_and_display(pricer, items, print_fn=print_fn)
            return 0

        default_path = pathlib.Path(__file__).resolve().parents[2] / "data" / "sample_portfolio.json"
        items = load_bonds_from_json(default_path)
        evaluate_and_display(pricer, items, print_fn=print_fn)
        run_benchmark(pricer, print_fn=print_fn)
        return 0
    except BondInputError as exc:
        print_fn(f"Error: {exc}")
        return 1


def run_benchmark_and_demo() -> None:
    sys.exit(main())


if __name__ == "__main__":
    run_benchmark_and_demo()
